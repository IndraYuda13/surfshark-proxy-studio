# Change Notes

## 2026-05-03

- Created Surfshark Proxy Studio MVP plan.
- Core scope: 5 Surfshark OpenVPN Docker nodes, generic IP quality scoring, reCAPTCHA readiness probe, API/CLI export, and leak-safe node behavior.
- Explicitly excluded target-specific score names from MVP so the project remains general-purpose.
- Added optional rotation mode concept for future Surfshark app-native Rotating IP support, but MVP uses OpenVPN reconnect/profile switching.
- Implemented config loading and safe example config for five local Surfshark nodes.
- Implemented SQLite persistence for nodes, observations, captcha checks, scores, and operational events.
- Implemented generic scoring for IP quality, proxy/hosting risk, latency, mobile signal, and reCAPTCHA readiness.
- Implemented probe clients/parsers for ip-api, proxycheck, and reCAPTCHA anchor readiness.
- Implemented scanner, query, export, CLI, and FastAPI manager controls.
- Implemented Docker Compose node layout with local HTTP ports `31001-31005` and SOCKS5 ports `32001-32005`.
- Hardened node containers by replacing unavailable `3proxy` with `tinyproxy` plus `dante-server`, blocking Docker embedded DNS, rewriting DNS after tunnel-up, supervising OpenVPN/tun0, and disabling/dropping IPv6 egress.
- Added README operator guide and live setup checklist.

## Verification notes

- Last known local test suite before docs task: `42 passed`.
- Last known Docker checks before docs task: node image build passed, `bash -n docker/node/entrypoint.sh` passed, and `docker-compose config` passed.
- This host has `docker-compose` v1. `docker compose` may fail unless the Compose v2 plugin is installed.
- 2026-05-05: Added per-node self-heal watchdog for Surfshark containers. Each node can now run `AUTO_RECONNECT=1` and periodically curl `HEALTHCHECK_URL` through its own local HTTP proxy; after `HEALTHCHECK_FAILS` consecutive failures it exits so Docker `restart: unless-stopped` reconnects the node. Compose now applies defaults to all 16 static nodes.
