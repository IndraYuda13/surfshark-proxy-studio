from __future__ import annotations

import fcntl
import json
import re
import subprocess
import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from proxy_studio.services.profile_rotation import apply_pinned_profile, read_pins, record_pin_failure, rotate_node_profile, save_success_pin

STATE_PATH = Path("state/safe-start-status.json")
EVENT_LOG_PATH = Path("logs/safe-start-events.jsonl")
FILE_LOCK_PATH = Path("state/surfshark-connect.lock")
CONNECT_CLOCK_PATH = Path("state/surfshark-connect-clock.json")
_NODE_RE = re.compile(r"surfshark-proxy-studio_surfshark-node-(0*\d+)_1$")
_LOCK = threading.Lock()
_RUNNING_THREAD: threading.Thread | None = None
AUTH_FAILED_RE = re.compile(r"AUTH_FAILED", re.I)
MAX_EVENT_LOG_BYTES = 5_000_000
KEEP_EVENT_LOG_LINES = 3000


@dataclass
class NodeStartResult:
    node_num: int
    container: str
    status: str
    ip: str | None = None
    attempts: int = 0
    error: str | None = None
    elapsed_seconds: float = 0.0
    auth_failures: int = 0
    profile_id: str | None = None
    country_code: str | None = None
    deferred: bool = False


@dataclass
class SafeStartState:
    running: bool = False
    started_at: float | None = None
    finished_at: float | None = None
    target_start: int = 1
    target_end: int = 60
    total_targets: int = 0
    current_container: str | None = None
    summary: dict[str, int] = field(default_factory=dict)
    results: list[dict[str, Any]] = field(default_factory=list)
    last_error: str | None = None
    design_note: str = (
        "Adaptive global single-flight starter: only one Surfshark/OpenVPN container enters connect at a time, "
        "AUTH_FAILED rotates to a random Surfshark profile, retries after delay, and defers after repeated auth failures."
    )


def _run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def _write_state(state: SafeStartState) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(asdict(state), indent=2) + "\n")


def _trim_event_log() -> None:
    if not EVENT_LOG_PATH.exists() or EVENT_LOG_PATH.stat().st_size <= MAX_EVENT_LOG_BYTES:
        return
    lines = EVENT_LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()[-KEEP_EVENT_LOG_LINES:]
    EVENT_LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def log_event(**event: Any) -> None:
    EVENT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    _trim_event_log()
    event["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with EVENT_LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")


@contextmanager
def connect_lock():
    FILE_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with FILE_LOCK_PATH.open("a+") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _read_connect_clock() -> dict[str, Any]:
    if not CONNECT_CLOCK_PATH.exists():
        return {}
    try:
        return json.loads(CONNECT_CLOCK_PATH.read_text())
    except Exception:
        return {}


def _write_connect_clock(data: dict[str, Any]) -> None:
    CONNECT_CLOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONNECT_CLOCK_PATH.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def _respect_min_start_gap(min_start_gap_seconds: int) -> None:
    if min_start_gap_seconds <= 0:
        return
    clock = _read_connect_clock()
    last_started_at = float(clock.get("last_started_at") or 0)
    wait_left = min_start_gap_seconds - (time.time() - last_started_at)
    if wait_left > 0:
        time.sleep(wait_left)


def _record_connect_start(node_num: int, container: str) -> None:
    _write_connect_clock({"last_started_at": time.time(), "last_node": node_num, "last_container": container})


def read_state() -> dict[str, Any]:
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text())
    else:
        state = asdict(SafeStartState())
    pins = read_pins()
    state["profile_pins"] = pins
    state["profile_pin_count"] = len(pins.get("nodes", {}))
    return state


def read_recent_events(limit: int = 200) -> list[dict[str, Any]]:
    if not EVENT_LOG_PATH.exists():
        return []
    lines = EVENT_LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()[-limit:]
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def _docker_names(all_containers: bool = True) -> list[str]:
    args = ["docker", "ps", "-a" if all_containers else "", "--format", "{{.Names}}"]
    p = _run([x for x in args if x])
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip())
    return [x.strip() for x in p.stdout.splitlines() if x.strip()]


def discover_node_containers(start: int = 1, end: int = 60) -> list[tuple[int, str]]:
    rows = []
    seen: set[int] = set()
    for name in _docker_names(all_containers=True):
        m = _NODE_RE.match(name)
        if not m:
            continue
        node_num = int(m.group(1))
        if start <= node_num <= end and node_num not in seen:
            seen.add(node_num)
            rows.append((node_num, name))
    return sorted(rows)


def _inspect_state(container: str) -> dict[str, Any] | None:
    p = _run(["docker", "inspect", "-f", "{{json .State}}", container], timeout=15)
    if p.returncode != 0:
        return None
    return json.loads(p.stdout)


def _set_restart_policy(container: str, policy: str) -> None:
    _run(["docker", "update", "--restart", policy, container], timeout=30)


def _proxy_ip(node_num: int, timeout: int = 10) -> str | None:
    port = 31000 + node_num
    p = _run(["curl", "-fsS", "--max-time", str(timeout), "-x", f"http://127.0.0.1:{port}", "https://api.ipify.org"], timeout=timeout + 3)
    ip = p.stdout.strip()
    return ip if p.returncode == 0 and ip else None


def _tail_logs(container: str, lines: int = 120, since: str | None = None) -> str:
    cmd = ["docker", "logs"]
    if since:
        cmd.extend(["--since", since])
    cmd.extend(["--tail", str(lines), container])
    p = _run(cmd, timeout=20)
    return (p.stdout + p.stderr)[-4000:]


def _state_started_at(state: dict[str, Any]) -> str | None:
    started_at = str(state.get("StartedAt") or "")
    if not started_at or started_at.startswith("0001-"):
        return None
    return started_at


def wait_connected(node_num: int, container: str, timeout_seconds: int = 180, poll_seconds: int = 5) -> tuple[str, str | None, str | None]:
    deadline = time.time() + timeout_seconds
    last_error: str | None = None
    attempt_started_at: str | None = None
    while time.time() < deadline:
        state = _inspect_state(container)
        if not state:
            return "missing", None, "docker inspect failed"
        attempt_started_at = attempt_started_at or _state_started_at(state)
        if state.get("Restarting"):
            last_error = "container restarting"
        elif not state.get("Running"):
            logs = _tail_logs(container, since=attempt_started_at)
            if AUTH_FAILED_RE.search(logs):
                return "auth_failed", None, "AUTH_FAILED"
            last_error = f"container {state.get('Status')} exit={state.get('ExitCode')}"
            if state.get("Status") == "exited":
                return "exited", None, last_error
        else:
            ip = _proxy_ip(node_num, timeout=min(10, max(3, poll_seconds)))
            if ip:
                return "connected", ip, None
            logs = _tail_logs(container, lines=60, since=attempt_started_at)
            if AUTH_FAILED_RE.search(logs):
                return "auth_failed", None, "AUTH_FAILED"
            last_error = "proxy not ready"
        time.sleep(poll_seconds)
    return "timeout", None, last_error or "connect timeout"


def _apply_pinned_profile(node_num: int, exclude_ids: set[str]) -> tuple[str | None, str | None, Any | None]:
    choice = apply_pinned_profile(node_num)
    if not choice:
        return None, None, None
    exclude_ids.add(choice.catalog_id)
    log_event(event="profile_pinned_applied", node=node_num, profile=choice.catalog_id, country=choice.country_code, ovpn=choice.ovpn_path)
    return choice.catalog_id, choice.country_code, choice


def _rotate_profile(node_num: int, exclude_ids: set[str], server_type: str = "any", country: str | None = None) -> tuple[str | None, str | None, Any | None]:
    choice = rotate_node_profile(node_num, server_type=server_type, country=country, exclude_ids=exclude_ids)
    if not choice:
        return None, None, None
    exclude_ids.add(choice.catalog_id)
    log_event(event="profile_rotated", node=node_num, profile=choice.catalog_id, country=choice.country_code, ovpn=choice.ovpn_path, is_virtual=choice.is_virtual)
    return choice.catalog_id, choice.country_code, choice


def _start_one(
    node_num: int,
    container: str,
    *,
    wait_timeout_seconds: int,
    poll_seconds: int,
    retries: int,
    dry_run: bool,
    min_start_gap_seconds: int,
    auth_retry_seconds: int,
    max_auth_failures: int,
    rotate_profiles: bool,
    used_profiles: set[str],
    prefer_pinned_profiles: bool,
    server_type: str = "any",
    country: str | None = None,
) -> NodeStartResult:
    started = time.time()
    if dry_run:
        return NodeStartResult(node_num=node_num, container=container, status="dry_run")
    state = _inspect_state(container)
    if state and state.get("Running") and not state.get("Restarting"):
        existing_ip = _proxy_ip(node_num, timeout=5)
        if existing_ip:
            _set_restart_policy(container, "unless-stopped")
            return NodeStartResult(node_num=node_num, container=container, status="already_connected", ip=existing_ip, elapsed_seconds=round(time.time() - started, 2))

    auth_failures = 0
    last_error: str | None = None
    last_status = "failed"
    last_profile: str | None = None
    last_country: str | None = None
    last_choice = None
    attempt = 0
    max_attempts = max(retries + 1, max_auth_failures)
    while attempt < max_attempts:
        attempt += 1
        if rotate_profiles:
            if attempt == 1 and prefer_pinned_profiles:
                profile, country_val, choice = _apply_pinned_profile(node_num, used_profiles)
                if not profile:
                    profile, country_val, choice = _rotate_profile(node_num, used_profiles, server_type=server_type, country=country)
            else:
                profile, country_val, choice = _rotate_profile(node_num, used_profiles, server_type=server_type, country=country)
            last_profile = profile or last_profile
            last_country = country_val or last_country
            last_choice = choice or last_choice
        _respect_min_start_gap(min_start_gap_seconds)
        _set_restart_policy(container, "no")
        log_event(event="node_start", node=node_num, container=container, attempt=attempt, profile=last_profile, country=last_country)
        p = _run(["docker", "start", container], timeout=60)
        _record_connect_start(node_num, container)
        if p.returncode != 0:
            last_status = "start_failed"
            last_error = (p.stderr or p.stdout).strip()[-500:]
        else:
            last_status, ip, err = wait_connected(node_num, container, wait_timeout_seconds, poll_seconds)
            if last_status == "connected":
                _set_restart_policy(container, "unless-stopped")
                if last_choice is not None:
                    save_success_pin(node_num, last_choice, ip=ip)
                log_event(event="node_connected", node=node_num, container=container, ip=ip, attempt=attempt, profile=last_profile, country=last_country, pinned=last_choice is not None)
                return NodeStartResult(node_num=node_num, container=container, status="connected", ip=ip, attempts=attempt, elapsed_seconds=round(time.time() - started, 2), auth_failures=auth_failures, profile_id=last_profile, country_code=last_country)
            last_error = err
        if last_status == "auth_failed":
            auth_failures += 1
            log_event(event="auth_failed", node=node_num, container=container, attempt=attempt, auth_failures=auth_failures, profile=last_profile, country=last_country)
            record_pin_failure(node_num)
            _run(["docker", "stop", "--time", "8", container], timeout=30)
            if auth_failures >= max_auth_failures:
                break
            time.sleep(auth_retry_seconds)
            continue
        if attempt <= retries:
            _run(["docker", "stop", "--time", "8", container], timeout=30)
            time.sleep(max(5, poll_seconds))
        else:
            break

    status = "auth_failed" if auth_failures >= max_auth_failures else last_status
    log_event(event="node_failed", node=node_num, container=container, status=status, error=last_error, auth_failures=auth_failures)
    return NodeStartResult(node_num=node_num, container=container, status=status, attempts=attempt, error=last_error, elapsed_seconds=round(time.time() - started, 2), auth_failures=auth_failures, profile_id=last_profile, country_code=last_country)


def _summary_inc(summary: dict[str, int], status: str) -> None:
    if status in summary:
        summary[status] += 1
    elif status in {"connected", "already_connected", "dry_run", "auth_failed", "deferred_auth_failed"}:
        summary[status] = summary.get(status, 0) + 1
    else:
        summary["failed"] = summary.get("failed", 0) + 1


def _run_safe_start(
    *,
    start: int,
    end: int,
    wait_timeout_seconds: int,
    poll_seconds: int,
    cooldown_seconds: int,
    retries: int,
    dry_run: bool,
    min_start_gap_seconds: int,
    auth_retry_seconds: int,
    max_auth_failures: int,
    rotate_profiles: bool,
    prefer_pinned_profiles: bool,
    server_type: str = "any",
    country: str | None = None,
) -> None:
    state = SafeStartState(running=True, started_at=time.time(), target_start=start, target_end=end, summary={"already_connected": 0, "connected": 0, "deferred_auth_failed": 0, "auth_failed": 0, "failed": 0, "dry_run": 0})
    try:
        initial_nodes = discover_node_containers(start, end)
        state.total_targets = len(initial_nodes)
        queue = deque((n, c, False) for n, c in initial_nodes)
        used_profiles: set[str] = set()
        _write_state(state)
        log_event(event="safe_start_begin", start=start, end=end, total=len(initial_nodes), rotate_profiles=rotate_profiles, max_auth_failures=max_auth_failures, server_type=server_type, country=country)
        while queue:
            node_num, container, deferred_once = queue.popleft()
            state.current_container = container
            _write_state(state)
            result = _start_one(
                node_num,
                container,
                wait_timeout_seconds=wait_timeout_seconds,
                poll_seconds=poll_seconds,
                retries=retries,
                dry_run=dry_run,
                min_start_gap_seconds=min_start_gap_seconds,
                auth_retry_seconds=auth_retry_seconds,
                max_auth_failures=max_auth_failures,
                rotate_profiles=rotate_profiles,
                used_profiles=used_profiles,
                prefer_pinned_profiles=prefer_pinned_profiles,
                server_type=server_type,
                country=country,
            )
            if result.status == "auth_failed" and not deferred_once:
                result.status = "deferred_auth_failed"
                result.deferred = True
                queue.append((node_num, container, True))
            row = asdict(result)
            state.results.append(row)
            _summary_inc(state.summary, result.status)
            _write_state(state)
            if cooldown_seconds > 0 and queue:
                time.sleep(cooldown_seconds)
    except Exception as exc:  # pragma: no cover
        state.last_error = str(exc)
        log_event(event="safe_start_error", error=str(exc))
    finally:
        state.running = False
        state.current_container = None
        state.finished_at = time.time()
        _write_state(state)
        log_event(event="safe_start_finished", summary=state.summary, results=len(state.results), last_error=state.last_error)


def start_safe_start_job(
    *,
    start: int = 1,
    end: int = 60,
    wait_timeout_seconds: int = 180,
    poll_seconds: int = 5,
    cooldown_seconds: int = 12,
    retries: int = 1,
    dry_run: bool = False,
    min_start_gap_seconds: int = 10,
    auth_retry_seconds: int = 30,
    max_auth_failures: int = 3,
    rotate_profiles: bool = True,
    prefer_pinned_profiles: bool = True,
    server_type: str = "any",
    country: str | None = None,
) -> dict[str, Any]:
    global _RUNNING_THREAD
    with _LOCK:
        if _RUNNING_THREAD is not None and _RUNNING_THREAD.is_alive():
            return {"accepted": False, "reason": "safe-start already running", "state": read_state()}

        def locked_runner() -> None:
            with connect_lock():
                _run_safe_start(
                    start=start,
                    end=end,
                    wait_timeout_seconds=wait_timeout_seconds,
                    poll_seconds=poll_seconds,
                    cooldown_seconds=cooldown_seconds,
                    retries=retries,
                    dry_run=dry_run,
                    min_start_gap_seconds=min_start_gap_seconds,
                    auth_retry_seconds=auth_retry_seconds,
                    max_auth_failures=max_auth_failures,
                    rotate_profiles=rotate_profiles,
                    prefer_pinned_profiles=prefer_pinned_profiles,
                    server_type=server_type,
                    country=country,
                )

        _RUNNING_THREAD = threading.Thread(target=locked_runner, daemon=True)
        _RUNNING_THREAD.start()
    return {"accepted": True, "state": read_state()}
