# Node Self-Heal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add per-node proxy health checking so each Surfshark node exits and lets Docker restart it when the local proxy can no longer reach the internet through VPN.

**Architecture:** Extend the node container entrypoint watchdog. Existing watchdog already exits on OpenVPN death or missing VPN interface. New checks use the local HTTP proxy endpoint inside the container and fail after a configurable consecutive failure threshold. Docker `restart: unless-stopped` remains the reconnect mechanism.

**Tech Stack:** Bash entrypoint, Docker Compose, pytest static tests.

---

### Task 1: Add self-health env defaults and watchdog probe

**Files:**
- Modify: `docker/node/entrypoint.sh`
- Test: `tests/test_docker_node.py`

- [x] Add env knobs: `AUTO_RECONNECT`, `HEALTHCHECK_URL`, `HEALTHCHECK_INTERVAL`, `HEALTHCHECK_FAILS`, `HEALTHCHECK_TIMEOUT`.
- [x] Add a local proxy curl probe using `http://127.0.0.1:${HTTP_PORT}`.
- [x] Exit container after consecutive probe failures so Docker restarts it.

### Task 2: Expose defaults in compose

**Files:**
- Modify: `docker-compose.yml`
- Test: `tests/test_docker_node.py`

- [x] Add reusable compose environment defaults through YAML anchor.
- [x] Apply self-heal defaults to all Surfshark node services.

### Task 3: Verify and deploy

**Files:**
- Modify: docs/change notes as needed.

- [x] Run `bash -n docker/node/entrypoint.sh`.
- [x] Run project tests.
- [x] Rebuild/recreate affected node containers.
- [x] Verify 31012/31016 recover or at least exit/restart on health failure.
