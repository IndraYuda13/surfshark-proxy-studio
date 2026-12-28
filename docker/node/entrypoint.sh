#!/usr/bin/env bash
set -euo pipefail

: "${OVPN_PROFILE:?OVPN_PROFILE is required}"
SURFSHARK_AUTH_FILE="${SURFSHARK_AUTH_FILE:-/run/secrets/surfshark_auth}"
HTTP_PORT="${HTTP_PORT:-8080}"
SOCKS_PORT="${SOCKS_PORT:-1080}"
VPN_IFACE="${VPN_IFACE:-tun0}"
VPN_DNS_PRIMARY="${VPN_DNS_PRIMARY:-1.1.1.1}"
VPN_DNS_SECONDARY="${VPN_DNS_SECONDARY:-9.9.9.9}"
AUTO_RECONNECT="${AUTO_RECONNECT:-1}"
HEALTHCHECK_URL="${HEALTHCHECK_URL:-https://api.ipify.org}"
HEALTHCHECK_INTERVAL="${HEALTHCHECK_INTERVAL:-30}"
HEALTHCHECK_FAILS="${HEALTHCHECK_FAILS:-3}"
HEALTHCHECK_TIMEOUT="${HEALTHCHECK_TIMEOUT:-10}"
OPENVPN_LOG_FILE="/tmp/openvpn.log"
TINYPROXY_CONFIG="/tmp/tinyproxy.conf"
SOCKD_CONFIG="/tmp/sockd.conf"
OPENVPN_PID=""
TINYPROXY_PID=""
SOCKD_PID=""
WATCHDOG_PID=""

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

cleanup() {
  set +e
  [[ -n "${WATCHDOG_PID}" ]] && kill "${WATCHDOG_PID}" 2>/dev/null || true
  [[ -n "${TINYPROXY_PID}" ]] && kill "${TINYPROXY_PID}" 2>/dev/null || true
  [[ -n "${SOCKD_PID}" ]] && kill "${SOCKD_PID}" 2>/dev/null || true
  [[ -n "${OPENVPN_PID}" ]] && kill "${OPENVPN_PID}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

OPENVPN_AUTH_ARGS=()
if ! grep -q '<auth-user-pass>' "${OVPN_PROFILE}"; then
  OPENVPN_AUTH_ARGS=("--auth-user-pass" "${SURFSHARK_AUTH_FILE}")
fi

openvpn \
  --config "${OVPN_PROFILE}" \
  "${OPENVPN_AUTH_ARGS[@]}" \
  --log "${OPENVPN_LOG_FILE}" &
OPENVPN_PID="$!"

for _ in $(seq 1 60); do
  if ip link show "${VPN_IFACE}" >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "${OPENVPN_PID}" 2>/dev/null; then
    cat "${OPENVPN_LOG_FILE}" >&2 || true
    if [[ -f "${OPENVPN_LOG_FILE}" ]] && grep -Eiq 'auth_failed' "${OPENVPN_LOG_FILE}"; then
      # AUTH_FAILED is a provider/account-side rejection, not a crash. Exit cleanly so
      # Docker restart policy does not hammer Surfshark with immediate retries.
      exit 0
    fi
    exit 1
  fi
  if [[ -f "${OPENVPN_LOG_FILE}" ]] && grep -Eiq 'auth_failed' "${OPENVPN_LOG_FILE}"; then
    cat "${OPENVPN_LOG_FILE}" >&2
    # Let the safe-start manager rotate/back off. Do not let Docker auto-restart this.
    exit 0
  fi
  if [[ -f "${OPENVPN_LOG_FILE}" ]] && grep -Eiq 'fatal|error' "${OPENVPN_LOG_FILE}"; then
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

rewrite_resolv_conf_for_vpn_dns() {
  cp /etc/resolv.conf /tmp/resolv.conf.before-vpn 2>/dev/null || true
  cat > /etc/resolv.conf <<EOF_RESOLV
nameserver ${VPN_DNS_PRIMARY}
nameserver ${VPN_DNS_SECONDARY}
options timeout:2 attempts:2
EOF_RESOLV
}

iptables_add() {
  iptables -C OUTPUT "$@" 2>/dev/null || iptables -A OUTPUT "$@"
}

ip6tables_drop_all_output() {
  if command -v ip6tables >/dev/null 2>&1; then
    ip6tables -F OUTPUT 2>/dev/null || true
    ip6tables -P OUTPUT DROP 2>/dev/null || true
  fi
}

install_ipv4_kill_switch() {
  iptables -P OUTPUT ACCEPT
  iptables -F OUTPUT
  iptables_add -p udp -d 127.0.0.11 --dport 53 -j REJECT
  iptables_add -p tcp -d 127.0.0.11 --dport 53 -j REJECT
  iptables_add -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
  iptables_add -o lo -j ACCEPT

  while read -r remote_ip remote_port remote_proto; do
    [[ -n "${remote_ip:-}" ]] || continue
    if [[ -n "${ORIGINAL_DEFAULT_IFACE}" ]]; then
      iptables_add -o "${ORIGINAL_DEFAULT_IFACE}" -p "${remote_proto}" -d "${remote_ip}" --dport "${remote_port}" -j ACCEPT
    else
      iptables_add -p "${remote_proto}" -d "${remote_ip}" --dport "${remote_port}" -j ACCEPT
    fi
  done <<< "${OPENVPN_ENDPOINTS}"

  iptables_add -o "${VPN_IFACE}" -p udp --dport 53 -j ACCEPT
  iptables_add -o "${VPN_IFACE}" -p tcp --dport 53 -j ACCEPT
  iptables_add -o "${VPN_IFACE}" -j ACCEPT
  iptables -P OUTPUT DROP
}

rewrite_resolv_conf_for_vpn_dns
install_ipv4_kill_switch
ip6tables_drop_all_output

export VPN_IFACE VPN_IFACE_IP HTTP_PORT SOCKS_PORT
envsubst '${VPN_IFACE_IP} ${HTTP_PORT}' < /tinyproxy.conf.template > "${TINYPROXY_CONFIG}"
envsubst '${VPN_IFACE} ${SOCKS_PORT}' < /sockd.conf.template > "${SOCKD_CONFIG}"

tinyproxy -d -c "${TINYPROXY_CONFIG}" &
TINYPROXY_PID="$!"
/usr/sbin/danted -f "${SOCKD_CONFIG}" &
SOCKD_PID="$!"

proxy_healthcheck() {
  curl     --silent     --show-error     --fail     --max-time "${HEALTHCHECK_TIMEOUT}"     --proxy "http://127.0.0.1:${HTTP_PORT}"     "${HEALTHCHECK_URL}" >/dev/null
}

watchdog() {
  local proxy_failures=0
  local tick=0
  while true; do
    if ! kill -0 "${OPENVPN_PID}" 2>/dev/null; then
      echo "ERROR: OpenVPN process exited; stopping container for restart policy." >&2
      exit 1
    fi
    if ! ip link show "${VPN_IFACE}" >/dev/null 2>&1; then
      echo "ERROR: ${VPN_IFACE} disappeared; stopping container for restart policy." >&2
      exit 1
    fi
    if [[ "${AUTO_RECONNECT}" == "1" ]]; then
      tick=$((tick + 5))
      if (( tick >= HEALTHCHECK_INTERVAL )); then
        tick=0
        if proxy_healthcheck; then
          if (( proxy_failures > 0 )); then
            echo "INFO: proxy healthcheck recovered after ${proxy_failures} failure(s)." >&2
          fi
          proxy_failures=0
        else
          proxy_failures=$((proxy_failures + 1))
          echo "WARN: proxy healthcheck failed ${proxy_failures}/${HEALTHCHECK_FAILS}; url=${HEALTHCHECK_URL}; proxy=http://127.0.0.1:${HTTP_PORT}" >&2
          if (( proxy_failures >= HEALTHCHECK_FAILS )); then
            echo "ERROR: proxy healthcheck failed ${proxy_failures} consecutive times; stopping container for Docker restart policy." >&2
            exit 1
          fi
        fi
      fi
    fi
    sleep 5
  done
}
watchdog &
WATCHDOG_PID="$!"

wait -n "${OPENVPN_PID}" "${TINYPROXY_PID}" "${SOCKD_PID}" "${WATCHDOG_PID}"
exit_code="$?"
exit "${exit_code}"
