#!/usr/bin/env bash
set -euo pipefail

: "${OVPN_PROFILE:?OVPN_PROFILE is required}"
SURFSHARK_AUTH_FILE="${SURFSHARK_AUTH_FILE:-/run/secrets/surfshark_auth}"
HTTP_PORT="${HTTP_PORT:-8080}"
SOCKS_PORT="${SOCKS_PORT:-1080}"
VPN_IFACE="${VPN_IFACE:-tun0}"
OPENVPN_PID_FILE="/tmp/openvpn.pid"
OPENVPN_LOG_FILE="/tmp/openvpn.log"
THREEPROXY_CONFIG="/tmp/3proxy.cfg"

if [[ ! -e /dev/net/tun ]]; then
  echo "ERROR: /dev/net/tun is missing. Run the container with --device /dev/net/tun:/dev/net/tun." >&2
  exit 1
fi

if [[ ! -r "${OVPN_PROFILE}" ]]; then
  echo "ERROR: OVPN_PROFILE is not readable: ${OVPN_PROFILE}" >&2
  exit 1
fi

if [[ ! -r "${SURFSHARK_AUTH_FILE}" ]]; then
  echo "ERROR: Surfshark auth file is not readable: ${SURFSHARK_AUTH_FILE}" >&2
  exit 1
fi

ORIGINAL_DEFAULT_IFACE="$(ip route show default 2>/dev/null | awk 'NR==1 { for (i=1; i<=NF; i++) if ($i == "dev") { print $(i+1); exit } }')"

normalize_proto() {
  local proto="${1:-udp}"
  case "${proto}" in
    tcp|tcp-client|tcp4|tcp4-client|tcp6|tcp6-client) echo "tcp" ;;
    udp|udp4|udp6|'') echo "udp" ;;
    *) echo "${proto}" ;;
  esac
}

collect_openvpn_endpoints() {
  local global_proto
  global_proto="$(awk '$1 == "proto" { print $2; exit }' "${OVPN_PROFILE}" 2>/dev/null || true)"
  awk '
    /^[[:space:]]*(#|;|$)/ { next }
    $1 == "remote" {
      host=$2
      port=($3 == "" ? "1194" : $3)
      proto=($4 == "" ? default_proto : $4)
      print host, port, proto
    }
  ' default_proto="${global_proto:-udp}" "${OVPN_PROFILE}" |
  while read -r host port proto; do
    [[ -n "${host:-}" ]] || continue
    proto="$(normalize_proto "${proto}")"
    if getent ahostsv4 "${host}" >/tmp/openvpn_resolve.$$ 2>/dev/null; then
      awk '{ print $1 }' /tmp/openvpn_resolve.$$ | sort -u | while read -r ip; do
        [[ -n "${ip}" ]] && printf '%s %s %s\n' "${ip}" "${port}" "${proto}"
      done
      rm -f /tmp/openvpn_resolve.$$
    elif [[ "${host}" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
      printf '%s %s %s\n' "${host}" "${port}" "${proto}"
    else
      echo "WARN: could not resolve OpenVPN remote host before tunnel starts: ${host}" >&2
    fi
  done | sort -u
}

OPENVPN_ENDPOINTS="$(collect_openvpn_endpoints || true)"

if [[ -z "${OPENVPN_ENDPOINTS}" ]]; then
  echo "ERROR: could not determine OpenVPN remote endpoint from ${OVPN_PROFILE}; refusing to install a kill-switch that may break the control channel." >&2
  exit 1
fi

openvpn \
  --config "${OVPN_PROFILE}" \
  --auth-user-pass "${SURFSHARK_AUTH_FILE}" \
  --daemon \
  --writepid "${OPENVPN_PID_FILE}" \
  --log "${OPENVPN_LOG_FILE}"

cleanup() {
  if [[ -f "${OPENVPN_PID_FILE}" ]]; then
    kill "$(cat "${OPENVPN_PID_FILE}")" 2>/dev/null || true
  fi
}
trap cleanup EXIT

for _ in $(seq 1 60); do
  if ip link show "${VPN_IFACE}" >/dev/null 2>&1; then
    break
  fi
  if [[ -f "${OPENVPN_LOG_FILE}" ]] && grep -Eiq 'auth_failed|exiting|fatal|error' "${OPENVPN_LOG_FILE}"; then
    cat "${OPENVPN_LOG_FILE}" >&2
    exit 1
  fi
  sleep 1
done

if ! ip link show "${VPN_IFACE}" >/dev/null 2>&1; then
  echo "ERROR: ${VPN_IFACE} did not appear within 60 seconds." >&2
  cat "${OPENVPN_LOG_FILE}" >&2 || true
  exit 1
fi

VPN_IFACE_IP="$(ip -4 addr show dev "${VPN_IFACE}" | awk '/inet / { sub(/\/.*/, "", $2); print $2; exit }')"
if [[ -z "${VPN_IFACE_IP}" ]]; then
  echo "ERROR: could not determine IPv4 address for ${VPN_IFACE}." >&2
  exit 1
fi

iptables_add() {
  iptables -C OUTPUT "$@" 2>/dev/null || iptables -A OUTPUT "$@"
}

iptables -P OUTPUT ACCEPT
iptables_add -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables_add -o lo -j ACCEPT
iptables_add -o "${VPN_IFACE}" -j ACCEPT
iptables_add -o "${VPN_IFACE}" -p udp --dport 53 -j ACCEPT
iptables_add -o "${VPN_IFACE}" -p tcp --dport 53 -j ACCEPT

while read -r remote_ip remote_port remote_proto; do
  [[ -n "${remote_ip:-}" ]] || continue
  if [[ -n "${ORIGINAL_DEFAULT_IFACE}" ]]; then
    iptables_add -o "${ORIGINAL_DEFAULT_IFACE}" -p "${remote_proto}" -d "${remote_ip}" --dport "${remote_port}" -j ACCEPT
  else
    iptables_add -p "${remote_proto}" -d "${remote_ip}" --dport "${remote_port}" -j ACCEPT
  fi
done <<< "${OPENVPN_ENDPOINTS}"
iptables -P OUTPUT DROP

export VPN_IFACE_IP HTTP_PORT SOCKS_PORT
envsubst '${VPN_IFACE_IP} ${HTTP_PORT} ${SOCKS_PORT}' < /3proxy.cfg.template > "${THREEPROXY_CONFIG}"

trap - EXIT
exec 3proxy "${THREEPROXY_CONFIG}"
