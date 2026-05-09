from __future__ import annotations

import fcntl
import json
import re
import subprocess
import threading
import time
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

STATE_PATH = Path("state/safe-start-status.json")
FILE_LOCK_PATH = Path("state/surfshark-connect.lock")
CONNECT_CLOCK_PATH = Path("state/surfshark-connect-clock.json")
_NODE_RE = re.compile(r"surfshark-proxy-studio_surfshark-node-(0*\d+)_1$")
_LOCK = threading.Lock()
_RUNNING_THREAD: threading.Thread | None = None


@dataclass
class NodeStartResult:
    node_num: int
    container: str
    status: str
    ip: str | None = None
    attempts: int = 0
    error: str | None = None
    elapsed_seconds: float = 0.0


@dataclass
class SafeStartState:
    running: bool = False
    started_at: float | None = None
    finished_at: float | None = None
    target_start: int = 1
    target_end: int = 57
    total_targets: int = 0
    current_container: str | None = None
    summary: dict[str, int] = field(default_factory=dict)
    results: list[dict[str, Any]] = field(default_factory=list)
    last_error: str | None = None
    design_note: str = (
        "Global single-flight starter: only one Surfshark/OpenVPN container is allowed to enter the connect phase at a time. "
        "The worker waits for proxy IP or failure, records the start clock, then cooldowns before the next node. "
        "This avoids Surfshark/OpenVPN auth bursts and also coordinates API/CLI callers through a file lock."
    )


def _run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def _write_state(state: SafeStartState) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(asdict(state), indent=2) + "\n")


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
        return json.loads(STATE_PATH.read_text())
    state = SafeStartState()
    return asdict(state)


def _docker_names(all_containers: bool = True) -> list[str]:
    args = ["docker", "ps", "-a" if all_containers else "", "--format", "{{.Names}}"]
    args = [x for x in args if x]
    p = _run(args)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout).strip())
    return [x.strip() for x in p.stdout.splitlines() if x.strip()]


def discover_node_containers(start: int = 1, end: int = 60) -> list[tuple[int, str]]:
    rows: list[tuple[int, str]] = []
    for name in _docker_names(all_containers=True):
        m = _NODE_RE.match(name)
        if not m:
            continue
        node_num = int(m.group(1))
        if start <= node_num <= end:
            rows.append((node_num, name))
    return sorted(rows)


def _inspect_state(container: str) -> dict[str, Any] | None:
    p = _run(["docker", "inspect", "-f", "{{json .State}}", container], timeout=15)
    if p.returncode != 0:
        return None
    return json.loads(p.stdout)


def _proxy_ip(node_num: int, timeout: int = 10) -> str | None:
    port = 31000 + node_num
    p = _run(["curl", "-fsS", "--max-time", str(timeout), "-x", f"http://127.0.0.1:{port}", "https://api.ipify.org"], timeout=timeout + 3)
    ip = p.stdout.strip()
    return ip if p.returncode == 0 and ip else None


def wait_connected(node_num: int, container: str, timeout_seconds: int = 180, poll_seconds: int = 5) -> tuple[str, str | None, str | None]:
    deadline = time.time() + timeout_seconds
    last_error: str | None = None
    while time.time() < deadline:
        state = _inspect_state(container)
        if not state:
            return "missing", None, "docker inspect failed"
        if state.get("Restarting"):
            last_error = "container restarting"
        elif not state.get("Running"):
            last_error = f"container {state.get('Status')} exit={state.get('ExitCode')}"
            if state.get("Status") == "exited":
                return "exited", None, last_error
        else:
            ip = _proxy_ip(node_num, timeout=min(10, max(3, poll_seconds)))
            if ip:
                return "connected", ip, None
            last_error = "proxy not ready"
        time.sleep(poll_seconds)
    return "timeout", None, last_error or "connect timeout"


def _start_one(
    node_num: int,
    container: str,
    *,
    wait_timeout_seconds: int,
    poll_seconds: int,
    retries: int,
    dry_run: bool,
    min_start_gap_seconds: int,
) -> NodeStartResult:
    started = time.time()
    if dry_run:
        return NodeStartResult(node_num=node_num, container=container, status="dry_run")
    state = _inspect_state(container)
    if state and state.get("Running") and not state.get("Restarting"):
        existing_ip = _proxy_ip(node_num, timeout=5)
        if existing_ip:
            return NodeStartResult(
                node_num=node_num,
                container=container,
                status="already_connected",
                ip=existing_ip,
                attempts=0,
                elapsed_seconds=round(time.time() - started, 2),
            )
    last_error: str | None = None
    for attempt in range(1, retries + 2):
        _respect_min_start_gap(min_start_gap_seconds)
        p = _run(["docker", "start", container], timeout=60)
        _record_connect_start(node_num, container)
        if p.returncode != 0:
            last_error = (p.stderr or p.stdout).strip()[-500:]
            status = "start_failed"
        else:
            status, ip, err = wait_connected(node_num, container, wait_timeout_seconds, poll_seconds)
            if status == "connected":
                return NodeStartResult(
                    node_num=node_num,
                    container=container,
                    status="connected",
                    ip=ip,
                    attempts=attempt,
                    elapsed_seconds=round(time.time() - started, 2),
                )
            last_error = err
        if attempt <= retries:
            _run(["docker", "stop", "--time", "8", container], timeout=30)
            time.sleep(max(5, poll_seconds))
    return NodeStartResult(
        node_num=node_num,
        container=container,
        status=status,
        attempts=retries + 1,
        error=last_error,
        elapsed_seconds=round(time.time() - started, 2),
    )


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
) -> None:
    state = SafeStartState(
        running=True,
        started_at=time.time(),
        target_start=start,
        target_end=end,
        summary={"already_connected": 0, "connected": 0, "failed": 0, "dry_run": 0},
    )
    try:
        nodes = discover_node_containers(start, end)
        state.total_targets = len(nodes)
        _write_state(state)
        for node_num, container in nodes:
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
            )
            row = asdict(result)
            state.results.append(row)
            if result.status in state.summary:
                state.summary[result.status] += 1
            elif result.status == "connected":
                state.summary["connected"] = state.summary.get("connected", 0) + 1
            else:
                state.summary["failed"] = state.summary.get("failed", 0) + 1
            _write_state(state)
            if cooldown_seconds > 0 and node_num != nodes[-1][0]:
                time.sleep(cooldown_seconds)
    except Exception as exc:  # pragma: no cover - surfaced through state
        state.last_error = str(exc)
    finally:
        state.running = False
        state.current_container = None
        state.finished_at = time.time()
        _write_state(state)


def start_safe_start_job(
    *,
    start: int = 1,
    end: int = 57,
    wait_timeout_seconds: int = 180,
    poll_seconds: int = 5,
    cooldown_seconds: int = 12,
    retries: int = 1,
    dry_run: bool = False,
    min_start_gap_seconds: int = 10,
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
                )

        _RUNNING_THREAD = threading.Thread(target=locked_runner, daemon=True)
        _RUNNING_THREAD.start()
    return {"accepted": True, "state": read_state()}
