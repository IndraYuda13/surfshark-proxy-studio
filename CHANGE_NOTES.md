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

## 2026-05-08

- Reserved existing `surfshark-node-01..17` for OpenEarn and legacy workloads. They must not be deleted or changed for the Grass catalog experiment.
- Generated a new Grass-only catalog range from `configs/surfshark-locations.json`: `surfshark-node-018..159`, HTTP ports `31018..31159`, SOCKS ports `32018..32159`.
- Added `docker-compose.grass-catalog.yml` as an overlay that contains only the Grass catalog nodes, preserving the old compose file and existing node `1..17` containers.
- Added `configs/nodes.grass-catalog.yaml` and updated runtime `configs/nodes.yaml` to include 159 total node entries while keeping `1..17` intact.
- Added helper scripts:
  - `scripts/generate_grass_catalog_nodes.py` regenerates OVPN files, compose overlay, and YAML node entries from the Surfshark catalog.
  - `scripts/start_grass_catalog_nodes.py` starts Grass catalog nodes sequentially and verifies each local HTTP proxy with `api.ipify.org` to avoid the OpenVPN `AUTH_FAILED` storm observed during parallel startup.
- Live evidence: starting many new OpenVPN containers in one docker-compose burst caused repeated OpenVPN `AUTH_FAILED` exits on some new nodes. Starting a single new catalog node later succeeded and returned an IP through its local proxy, so the immediate issue is the parallel auth/startup burst, not missing OVPN generation.

## Verification notes

- Last known local test suite before docs task: `42 passed`.
- Last known Docker checks before docs task: node image build passed, `bash -n docker/node/entrypoint.sh` passed, and `docker-compose config` passed.
- This host has `docker-compose` v1. `docker compose` may fail unless the Compose v2 plugin is installed.
- 2026-05-05: Added per-node self-heal watchdog for Surfshark containers. Each node can now run `AUTO_RECONNECT=1` and periodically curl `HEALTHCHECK_URL` through its own local HTTP proxy; after `HEALTHCHECK_FAILS` consecutive failures it exits so Docker `restart: unless-stopped` reconnects the node. Compose now applies defaults to all 16 static nodes.
