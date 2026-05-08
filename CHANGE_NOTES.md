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

## 2026-05-08 focused Grass region reset

- Per user result from 142-node Grass run, reset the Grass node range to focus only on four regions: AU, TW, JP, BR.
- Removed generated 3-digit Grass containers and preserved `surfshark-node-01..17` for OpenEarn.
- Replaced broad catalog range with 40 focused Grass nodes:
  - `surfshark-node-018..027`: AU, `au-syd-udp`, 10 replicas
  - `surfshark-node-028..037`: TW, `tw-tai-udp`, 10 replicas
  - `surfshark-node-038..047`: JP, `jp-tok-udp`, 10 replicas
  - `surfshark-node-048..057`: BR, `br-sao-udp`, 10 replicas
- Updated `configs/nodes.yaml`, `configs/nodes.grass-regions.yaml`, and `configs/nodes.grass-catalog.yaml` to contain only node `1..17` plus the focused `18..57` Grass range.
- Added `scripts/start_grass_region_nodes_docker.py` because Docker Compose v1 repeatedly hit `KeyError: ContainerConfig`; direct `docker run` with the same image, volumes, ports, restart policy, and log caps avoids that compose bug.
- Log limits remain capped at 5 MB x 2 files for generated node containers and starter logs.

## Verification notes

- Last known local test suite before docs task: `42 passed`.
- Last known Docker checks before docs task: node image build passed, `bash -n docker/node/entrypoint.sh` passed, and `docker-compose config` passed.
- This host has `docker-compose` v1. `docker compose` may fail unless the Compose v2 plugin is installed.
- 2026-05-05: Added per-node self-heal watchdog for Surfshark containers. Each node can now run `AUTO_RECONNECT=1` and periodically curl `HEALTHCHECK_URL` through its own local HTTP proxy; after `HEALTHCHECK_FAILS` consecutive failures it exits so Docker `restart: unless-stopped` reconnects the node. Compose now applies defaults to all 16 static nodes.

## 2026-05-08 critical networking lesson

- Live bug: generated Grass node containers were initially created on Docker default bridge instead of `surfshark-proxy-studio_default`.
- This caused misleading partial-connect state: OpenVPN `tun0` was UP and tinyproxy listened, but outbound proxy traffic failed with `500 Unable to connect` or timeout.
- Fix: generated node helpers must include `--network surfshark-proxy-studio_default` and must be verified against a known-good legacy node such as node10.
- New docs: `docs/operations/docker-node-pool-networking.md`.

## 2026-05-08 Grass TW node expansion
- Generated/probed Grass TW nodes `surfshark-node-023..042` without touching reserved OpenEarn nodes `1..17`.
- Added `scripts/grass_tw_incremental_probe.py` to probe node starts in batches of 3, seed accepted IPs from existing Grass nodes, reject duplicate public IPs, and save results to `state/grass-tw-incremental-result.json`.
- Probe found 14 locally unique proxy-IP candidates, but Grass API score/active-device oracle later filtered the usable live pool down to fewer good nodes. Keep proxy-IP uniqueness as a prerequisite, not the final success condition.
