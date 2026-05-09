# Change Log

## 2026-05-03

- Added SQLAlchemy 2 ORM database models in `src/proxy_studio/models.py` for nodes, observations, captcha checks, scores, and events.
- Added SQLite-aware database helpers in `src/proxy_studio/db.py` for engine creation, schema initialization, and scoped sessions.
- Added DB persistence tests in `tests/test_db.py` covering node defaults plus observation and score persistence.
- Fixed SQLite parent-directory creation for nested relative URLs such as `sqlite:///data/proxy-studio.sqlite`, while preserving absolute URL and `:memory:` handling.
- Added generic IP/captcha scoring engine in `src/proxy_studio/scoring.py`, with tests covering clean low-risk, VPN/high-risk, and reCAPTCHA sorry-block outcomes.
- Tightened scoring edge cases: anchor blocks now produce zero captcha readiness, proxy type matching is normalized, latency penalties are tested, and grade thresholds are covered.
- Added Docker packaging for the manager and five Surfshark OpenVPN proxy node containers.
- Replaced unavailable `3proxy` packaging with Debian `tinyproxy` HTTP plus `dante-server` SOCKS, rewrote node DNS to VPN-bound resolvers after tunnel-up, blocked Docker embedded DNS, added OpenVPN/tunnel supervision, and disabled/dropped IPv6 egress for node containers.
- Added operator README coverage for secret setup, Docker Compose v1/v2 usage, node startup, proxy smoke checks, CLI/API usage, rotation boundaries, and a live setup checklist.
- Added `CHANGE_NOTES.md` as the project-facing implementation change note required by the plan, while keeping this `CHANGELOG.md` as the detailed engineering log.
- Added a built-in web studio at `/studio` plus `/catalog` metadata so the pool can be viewed as a provider-style dashboard with fixed-node, location-filter, and rotate/restart controls.
- Fixed restart/rotate controls to use the installed `docker-compose` binary when Docker Compose v2 is unavailable, then rescan the node so dashboard IPs update after reconnect.
- Added an authenticated public proxy relay command that can expose each local node as provider-style HTTP proxy URLs such as `http://user:pass@host:33101`.

## 2026-05-08

- Added experimental duplicate Taiwan Surfshark node `surfshark-node-17` on local ports `31017`/`32017`, using the Taiwan OpenVPN profile lane for Grass score testing.
- Runtime test: node-17 started successfully and returned Taiwan egresses different from node-10. Grass WSS connected, but Grass score stayed `None` across tested rotations, so it is not yet a usable Grass runner node.

## 2026-05-09 safe sequential starter

- Added safe-start service for Surfshark node containers.
- The starter launches one node at a time, waits until the node's local HTTP proxy returns an external IP, then applies a cooldown before starting the next node.
- Added dashboard controls and API endpoints:
  - `GET /safe-start/status`
  - `POST /safe-start/run`
- Added CLI commands:
  - `proxy-studio safe-start`
  - `proxy-studio safe-start-status`
- Reason: live TraffMonetizer scaling showed Surfshark nodes can hit `AUTH_FAILED` / restart instability when many OpenVPN containers connect together.
- Added 1000-node design notes in `docs/plans/2026-05-09-safe-start-1000-node-design.md`.
