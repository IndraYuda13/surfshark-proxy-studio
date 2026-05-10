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

## 2026-05-10 safe-start auth-loop fixes

- Fixed safe-start `AUTH_FAILED` detection to read Docker logs only from the current container start attempt via `docker logs --since <StartedAt>`, preventing stale `AUTH_FAILED` lines from poisoning later attempts and causing premature hard stops.
- Changed safe-start to set node restart policy to `no` before a managed connect attempt, then back to `unless-stopped` only after the proxy is actually verified connected. This prevents Docker restart policy from hammering Surfshark on provider-side auth rejection while preserving auto-restart for healthy connected nodes.
- Updated raw Grass node creation/start helpers to create future node containers with `AUTO_RECONNECT=1` and `restart=unless-stopped`; safe-start now temporarily overrides restart policy during connect attempts.
- Updated the node entrypoint so startup-phase `AUTH_FAILED` exits cleanly instead of being treated as a crash. Live evidence showed failed auth attempts were otherwise auto-restarted immediately and created extra auth bursts.
- Live investigation note: the 60-node push exposed real Surfshark `AUTH_FAILED` responses after TLS/PUSH_REQUEST, not only local port failures. Phone success is not a matching test because it is a single connection, while the VPS pool keeps many active sessions and was also retrying too aggressively before these fixes.
- Live verification after the fixes: batch `18..30` recovered cleanly, producing 30 working nodes total (`1..30`). Batch `31..45` mostly returned real Surfshark `AUTH_FAILED`; stopping node 31 and retrying node 32 still failed, and node 31 itself failed to reconnect immediately after being stopped. This indicates an account/provider-side active-session or short-term auth gate after the VPS pool reaches roughly 30 active nodes, not only a local concurrency bug. Timers `tm-pool-stabilizer`, `tm-reconcile`, and `tm-guard` were left inactive to avoid hammering Surfshark while the pool is at 30 healthy nodes.
- 2026-05-10 follow-up expansion test toward 100-node target: after a short wait and with 32 working nodes, a tiny serial batch `38..40` with `min_start_gap=30s`, `cooldown=20s`, and `max_auth_failures=3` added two more working nodes. Node 38 connected via `us-hou-udp` with egress `149.40.56.23`; node 39 connected via `li-qvu-udp` with egress `62.197.150.54`; node 40 failed both deferred and final retries with `AUTH_FAILED` on `us-ash-udp` and `us-buf-udp`. Final scan: `34/60 OK` (`1,3..31,34,37,38,39`). New scaling lesson: tiny batches can still add capacity after prior auth failures; US profiles are mixed, so do not blacklist all US, but repeated US failures on node 40 suggest per-profile/proxy-window selection matters more than country alone.
- 2026-05-10 next tiny batch `41..43`: no additional capacity was added. Node 41 failed `AUTH_FAILED` on `us-hou-udp` then `cy-nic-udp`; node 42 exited cleanly without becoming proxy-healthy on `la-vte-udp`; node 43 failed `AUTH_FAILED` on `bd-dac-udp`, `dk-cph-udp`, `me-tgd-udp`, and `az-bak-udp`. During/after this batch node 4 also dropped and failed restore attempts on `nl-ams-udp` and `fr-mrs-udp`, leaving `33/60 OK`. New scaling lesson: a profile that succeeded earlier (`us-hou-udp` on node 38) can fail shortly after on another node, so success is not globally reusable without cooldown/session accounting. Track profile+time+active-count, not only profile ID.
- 2026-05-10 Indonesia-specific probe after user reported phone app connects Indonesia easily: manual node 40 with `id-jak.prod.surfshark.com` connected in ~4s through backend `id-jak-v024` and egress `93.185.162.142`, proving Indonesia can work from the VPS. A second concurrent node 41 using `id-jak` failed with `AUTH_FAILED` on backend `id-jak-v020`; pinning node 41 to the exact successful node-40 backend IP `93.185.162.141` also failed. After stopping node 40, node 41 still failed on `id-jak-v024`; immediate node-40 restore then failed on `id-jak-v027`. New lesson: the phone app single-session success is real, but the VPS multi-tunnel pool is hitting Surfshark auth/session gating. Even Indonesia needs cooldown/session-release accounting; exact country/backend success cannot be duplicated immediately.
