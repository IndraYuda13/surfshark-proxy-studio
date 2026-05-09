from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

STATE_PATH = Path("state/safe-start-status.json")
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
        "Sequential starter: start one Surfshark container, wait until its local proxy returns an IP, "
        "then wait a cooldown before starting the next node. This avoids OpenVPN/Surfshark auth bursts."
    )


def _run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def _write_state(state: SafeStartState) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(asdict(state), indent=2) + "\n")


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


def discover_node_containers(start: int = 1, end: int = 57) -> list[tuple[int, str]]:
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
) -> NodeStartResult:
    started = time.time()
    if dry_run:
        return NodeStartResult(node_num=node_num, container=container, status="dry_run")
    last_error: str | None = None
    for attempt in range(1, retries + 2):
        p = _run(["docker", "start", container], timeout=60)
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
) -> None:
    state = SafeStartState(
        running=True,
        started_at=time.time(),
        target_start=start,
        target_end=end,
        summary={"connected": 0, "failed": 0, "dry_run": 0},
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
) -> dict[str, Any]:
    global _RUNNING_THREAD
    with _LOCK:
        if _RUNNING_THREAD is not None and _RUNNING_THREAD.is_alive():
            return {"accepted": False, "reason": "safe-start already running", "state": read_state()}
        _RUNNING_THREAD = threading.Thread(
            target=_run_safe_start,
            kwargs={
                "start": start,
                "end": end,
                "wait_timeout_seconds": wait_timeout_seconds,
                "poll_seconds": poll_seconds,
                "cooldown_seconds": cooldown_seconds,
                "retries": retries,
                "dry_run": dry_run,
            },
            daemon=True,
        )
        _RUNNING_THREAD.start()
    return {"accepted": True, "state": read_state()}
