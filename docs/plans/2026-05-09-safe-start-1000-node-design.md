# Safe-start design for large Surfshark + worker farms

## Problem

Starting many Surfshark/OpenVPN containers at the same time can create an auth burst. In live TraffMonetizer rollout, several nodes exited or restarted with Surfshark `AUTH_FAILED`. The working assumption is provider-side session/auth pressure, not TraffMonetizer itself.

## Design

Use a gate-based starter:

1. Start exactly one Surfshark node container.
2. Wait until Docker says the container is running and not restarting.
3. Probe the local HTTP proxy port, e.g. `127.0.0.1:31024`, until it returns an external IP.
4. Apply a cooldown.
5. Start the next node only after the current one is proven connected or has exhausted retries.
6. Persist progress to `state/safe-start-status.json` so the dashboard can monitor it.

The dashboard exposes:

- `GET /safe-start/status`
- `POST /safe-start/run?start=1&end=57&cooldown_seconds=12&retries=1`

The `/studio` UI now has a Safe Surfshark Starter card with range, cooldown, dry-run, and live progress display.

## 1000-node feasibility

A 1000-node farm is architecturally possible only if these are all solved:

- Enough distinct Surfshark/OpenVPN profiles or endpoints. Reusing the same small city/server pool creates duplicate exits and auth pressure.
- Provider account/session limits. If Surfshark caps simultaneous sessions for one account, 1000 nodes needs account sharding or another provider mix.
- Host limits: file descriptors, Docker overhead, memory, conntrack, NAT, DNS, and CPU. A single VPS probably should be sharded across multiple machines for 1000 nodes.
- Worker app limits. One worker per node is clean, but each worker must attach after the Surfshark node is healthy, preferably using network namespace mode.

Recommended scaler shape:

- Shard size: 50-100 nodes per host initially.
- Start concurrency: 1 per Surfshark account shard, not 1000 global parallel.
- Cooldown: 10-30 seconds between starts per shard.
- Health gate: external IP returned, no Docker restarting, optional worker connected oracle.
- Dashboard: show total target, connected, failed, current node, last results, and failed reason.

## TraffMonetizer worker coupling

The proven lane for TraffMonetizer is not `PROXY=127.0.0.1:320xx` inside the worker container. That points to the TraffMonetizer container itself. The working lane is:

```yaml
network_mode: container:surfshark-proxy-studio_surfshark-node-024_1
```

This makes the worker share the Surfshark node network namespace. For a larger farm, the safe starter should start Surfshark first, then start or reconcile the worker attached to that node.

## Current implementation state

Implemented in:

- `src/proxy_studio/services/safe_start.py`
- `src/proxy_studio/api.py`
- `src/proxy_studio/cli.py`
- Dashboard `/studio`

Current implementation starts Surfshark nodes safely. Worker auto-coupling can be added next so each healthy Surfshark node automatically starts its matching TraffMonetizer worker.

## 2026-05-09 TM expansion batch 43-57

- Generated `configs/nodes.tm-extra-43-60.yaml` from Surfshark catalog with diverse country profiles for TraffMonetizer expansion.
- Created corresponding OVPN profile files under `configs/surfshark/tm-node-043-*` through `tm-node-057-*`.
- Started nodes 43-57 sequentially using the existing safe Docker starter lane, not a blast start.
- Live result: only nodes `44`, `47`, `48`, and `51` reached usable proxy state. Most other new nodes exited with code `1`, matching the same Surfshark/OpenVPN auth/session failure pattern observed on existing failed nodes.
- After TM reconcile + guard, TM farm reached `27/27` running, `27/27` connected, `0` warnings, and `27` unique egress IPs.
- Operational lesson: adding compose entries alone does not increase usable pool. The hard bottleneck is Surfshark/OpenVPN accepting and sustaining additional simultaneous sessions.

## 2026-05-09 global single-flight scheduler patch + 1-60 live test

- Patched Proxy Studio safe-start into a true global single-flight Surfshark/OpenVPN connector:
  - `state/surfshark-connect.lock` file lock serializes API, CLI, and raw Docker helper starts.
  - `state/surfshark-connect-clock.json` records last connect start.
  - `min_start_gap_seconds` defaults to 10 seconds and prevents more than one VPN connect phase per 10 seconds.
  - Already-connected nodes are detected and skipped without restart, so full-range recovery does not churn healthy nodes.
  - `/safe-start/run` and `proxy-studio safe-start` accept `min_start_gap_seconds`.
  - `/nodes/{node_id}/restart` now uses stop + locked start instead of `docker-compose restart`, preventing UI/API restart bursts.
  - Raw Docker region/TM expansion starter also respects the same lock/clock.
- Generated TM expansion node definitions through node 60 and local OVPN profiles for 58-60.
- Live test target range `1-60`:
  - safe-start processed 60 targets with summary `already_connected=29`, `connected=6`, `failed=25`.
  - This proves single-flight improves recovery, but does not eliminate real Surfshark server/account-side `AUTH_FAILED` exits.
  - After reconcile + TM guard, live TM farm stabilized at `29/29` running, `29` unique IPs, `0` warnings.
  - Surfshark live count after test: `30` up within `1-60`; node `39` is up but excluded from TM by `state/pruned_nodes.json`, leaving 29 TM workers.
- Practical conclusion: serialized connect is now the canonical method. The remaining blocker to 60 is not startup burst anymore; it is per-profile/server auth acceptance and session stability. Next expansion should rotate failed profile countries/servers and re-run through this scheduler.

## 2026-05-09 adaptive random profile rotation

- Added adaptive random profile rotation for Surfshark safe-start.
- Behavior now matches the requested operator lane:
  - before a start attempt, the node OVPN file can be rewritten to a random Surfshark catalog profile from all countries
  - if OpenVPN logs show `AUTH_FAILED`, the starter waits `auth_retry_seconds` (default 30s), rotates to another random profile, and retries
  - after `max_auth_failures` (default 3), the node is marked `deferred_auth_failed` and moved to the back of the queue once
  - after the deferred retry, persistent auth failures become final `auth_failed` and the queue continues
  - connect attempts remain protected by the global file lock and `min_start_gap_seconds`
- Added bounded JSONL event logging at `logs/safe-start-events.jsonl`, trimmed to 5MB / last 3000 lines.
- Added `/safe-start/status?events=N` to include recent adaptive events for dashboards.
- Live adaptive test on range `1-60` finished with safe-start summary approximately: `already_connected=23`, `connected=11`, `deferred_auth_failed=22`, `auth_failed=12`, `failed=14`. This means 34 total successful connect observations during the run, but several nodes later exited before TM reconcile.
- After reconcile + TM guard, live TM was `29/29` running, `29` unique IP, `0` warnings. Live Surfshark within 1-60 was still below target 60 because many profiles continue to exit or AUTH_FAIL even after random rotation.
- Important operational note: random rotation improves discovery but some profiles are short-lived; a future stabilizer should track successful profile per node and pin it until it degrades instead of rotating that node again.

## 2026-05-10 pinned-profile stabilizer result

- Added successful-profile pin storage in `state/surfshark-profile-pins.json` and a TM pool stabilizer script/timer.
- Stabilizer behavior: prefer pinned known-good profile per node first, then random-rotate all countries on failure, keep global single-flight lock, retry `AUTH_FAILED` with 30s delay, defer after 3 auth failures, then continue queue.
- Added `deploy/tm-pool-stabilizer.service` and `.timer`, installed live with a 30-minute cadence.
- Live 1-60 stabilizer cycle completed with safe-start summary: `already_connected=28`, `connected=8`, `deferred_auth_failed=28`, `auth_failed=20`, `failed=4`.
- Post-reconcile live result: Surfshark up in 1-60 was 28, TM was `27/27` connected with 0 warnings and 27 unique IPs. This showed the stabilizer can discover additional temporary successes but many nodes still drop before/after reconcile.
- Next improvement should separate "connect success" from "sustained stability": run shorter repeated cycles, pin only profiles that survive a hold window, and possibly blacklist profiles/nodes that repeatedly auth-fail or exit quickly.
