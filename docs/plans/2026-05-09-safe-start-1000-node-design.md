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

- Generated `configs/nodes.tm-extra-43-57.yaml` from Surfshark catalog with diverse country profiles for TraffMonetizer expansion.
- Created corresponding OVPN profile files under `configs/surfshark/tm-node-043-*` through `tm-node-057-*`.
- Started nodes 43-57 sequentially using the existing safe Docker starter lane, not a blast start.
- Live result: only nodes `44`, `47`, `48`, and `51` reached usable proxy state. Most other new nodes exited with code `1`, matching the same Surfshark/OpenVPN auth/session failure pattern observed on existing failed nodes.
- After TM reconcile + guard, TM farm reached `27/27` running, `27/27` connected, `0` warnings, and `27` unique egress IPs.
- Operational lesson: adding compose entries alone does not increase usable pool. The hard bottleneck is Surfshark/OpenVPN accepting and sustaining additional simultaneous sessions.
