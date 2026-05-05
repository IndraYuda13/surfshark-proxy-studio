from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
ENTRYPOINT = (REPO_ROOT / "docker" / "node" / "entrypoint.sh").read_text()
DOCKERFILE = (REPO_ROOT / "docker" / "node" / "Dockerfile").read_text()
COMPOSE = (REPO_ROOT / "docker-compose.yml").read_text()


def test_node_image_uses_available_http_and_socks_daemons():
    assert "tinyproxy" in DOCKERFILE
    assert "dante-server" in DOCKERFILE
    assert "3proxy" not in DOCKERFILE


def test_entrypoint_rewrites_dns_and_blocks_docker_embedded_resolver():
    assert "rewrite_resolv_conf_for_vpn_dns" in ENTRYPOINT
    assert "nameserver ${VPN_DNS_PRIMARY}" in ENTRYPOINT
    assert "127.0.0.11" in ENTRYPOINT
    assert "--dport 53 -j REJECT" in ENTRYPOINT
    assert '-o "${VPN_IFACE}" -p udp --dport 53 -j ACCEPT' in ENTRYPOINT
    assert '-o "${VPN_IFACE}" -p tcp --dport 53 -j ACCEPT' in ENTRYPOINT


def test_entrypoint_supervises_openvpn_and_proxy_processes():
    assert "openvpn \\" in ENTRYPOINT
    assert "OPENVPN_PID=\"$!\"" in ENTRYPOINT
    assert "watchdog()" in ENTRYPOINT
    assert "OpenVPN process exited" in ENTRYPOINT
    assert "${VPN_IFACE} disappeared" in ENTRYPOINT
    assert 'wait -n "${OPENVPN_PID}" "${TINYPROXY_PID}" "${SOCKD_PID}" "${WATCHDOG_PID}"' in ENTRYPOINT


def test_entrypoint_drops_ipv6_and_compose_disables_ipv6():
    assert "ip6tables_drop_all_output" in ENTRYPOINT
    assert "ip6tables -P OUTPUT DROP" in ENTRYPOINT
    assert "net.ipv6.conf.all.disable_ipv6" in COMPOSE
    assert "net.ipv6.conf.default.disable_ipv6" in COMPOSE


def test_entrypoint_self_heals_proxy_connectivity():
    assert 'AUTO_RECONNECT="${AUTO_RECONNECT:-1}"' in ENTRYPOINT
    assert 'HEALTHCHECK_URL="${HEALTHCHECK_URL:-https://api.ipify.org}"' in ENTRYPOINT
    assert 'proxy_healthcheck()' in ENTRYPOINT
    assert '--proxy "http://127.0.0.1:${HTTP_PORT}"' in ENTRYPOINT
    assert 'proxy healthcheck failed ${proxy_failures} consecutive times' in ENTRYPOINT


def test_compose_enables_node_self_heal_defaults():
    assert 'x-node-self-heal-env: &node-self-heal-env' in COMPOSE
    assert 'AUTO_RECONNECT: "1"' in COMPOSE
    assert 'HEALTHCHECK_URL: "https://api.ipify.org"' in COMPOSE
    assert COMPOSE.count('<<: *node-self-heal-env') >= 16
