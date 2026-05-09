#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "logs" / "tm-pool-stabilizer.jsonl"
MAX_LOG_BYTES = 5_000_000
KEEP_LOG_LINES = 3000
TM_PROJECT = Path("/root/.openclaw/workspace/projects/traffmonetizer-surfshark-farm")


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)


def trim_log() -> None:
    if not LOG_PATH.exists() or LOG_PATH.stat().st_size <= MAX_LOG_BYTES:
        return
    lines = LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()[-KEEP_LOG_LINES:]
    LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def log_event(**event: Any) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    trim_log()
    event["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps(event, ensure_ascii=False, sort_keys=True), flush=True)


def http_json(url: str, method: str = "GET", timeout: int = 30) -> dict[str, Any]:
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def start_safe_start(base_url: str, args: argparse.Namespace) -> dict[str, Any]:
    params = {
        "start": args.start,
        "end": args.end,
        "wait_timeout_seconds": args.wait_timeout_seconds,
        "poll_seconds": args.poll_seconds,
        "cooldown_seconds": args.cooldown_seconds,
        "min_start_gap_seconds": args.min_start_gap_seconds,
        "auth_retry_seconds": args.auth_retry_seconds,
        "max_auth_failures": args.max_auth_failures,
        "rotate_profiles": "true",
        "prefer_pinned_profiles": "true",
        "retries": args.retries,
    }
    url = base_url.rstrip("/") + "/safe-start/run?" + urllib.parse.urlencode(params)
    return http_json(url, method="POST", timeout=30)


def wait_safe_start(base_url: str, timeout_seconds: int) -> dict[str, Any]:
    deadline = time.time() + timeout_seconds
    last: dict[str, Any] = {}
    while time.time() < deadline:
        last = http_json(base_url.rstrip("/") + "/safe-start/status?events=5", timeout=20)
        log_event(event="safe_start_progress", running=last.get("running"), current=last.get("current_container"), summary=last.get("summary"), results=len(last.get("results") or []))
        if not last.get("running"):
            return last
        time.sleep(60)
    return last


def tm_reconcile_and_guard() -> dict[str, Any]:
    rec = run(["python3", "scripts/reconcile_tm.py", "--start", "1", "--end", "1000", "--remove-orphans", "--up", "--wait", "45"], cwd=TM_PROJECT, timeout=480)
    guard = run(["python3", "scripts/tm_guard.py", "--wait-after-restart", "45"], cwd=TM_PROJECT, timeout=240)
    health = run(["python3", "scripts/health_report.py", "--json"], cwd=TM_PROJECT, timeout=180)
    parsed: dict[str, Any] = {}
    if health.returncode == 0:
        try:
            h = json.loads(health.stdout)
            ips = {row.get("proxy_egress_ip") for row in h.get("results", []) if row.get("proxy_egress_ip")}
            parsed = {"tm_total": h.get("total"), "tm_running": h.get("running"), "tm_warnings": h.get("warnings"), "unique_ips": len(ips)}
        except Exception as exc:
            parsed = {"parse_error": str(exc)}
    return {"reconcile_rc": rec.returncode, "guard_rc": guard.returncode, "health_rc": health.returncode, **parsed}


def main() -> None:
    ap = argparse.ArgumentParser(description="Stabilize TM Surfshark proxy pool using adaptive safe-start + pinned profiles")
    ap.add_argument("--base-url", default="http://127.0.0.1:8808")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int, default=60)
    ap.add_argument("--cycles", type=int, default=1)
    ap.add_argument("--cycle-sleep", type=int, default=180)
    ap.add_argument("--wait-timeout-seconds", type=int, default=120)
    ap.add_argument("--poll-seconds", type=int, default=5)
    ap.add_argument("--cooldown-seconds", type=int, default=8)
    ap.add_argument("--min-start-gap-seconds", type=int, default=10)
    ap.add_argument("--auth-retry-seconds", type=int, default=30)
    ap.add_argument("--max-auth-failures", type=int, default=3)
    ap.add_argument("--retries", type=int, default=0)
    ap.add_argument("--safe-start-timeout", type=int, default=7200)
    args = ap.parse_args()

    for cycle in range(1, args.cycles + 1):
        state = http_json(args.base_url.rstrip("/") + "/safe-start/status?events=1", timeout=20)
        if state.get("running"):
            log_event(event="cycle_skip_safe_start_already_running", cycle=cycle, summary=state.get("summary"))
            final_state = wait_safe_start(args.base_url, args.safe_start_timeout)
        else:
            accepted = start_safe_start(args.base_url, args)
            log_event(event="cycle_safe_start_submitted", cycle=cycle, accepted=accepted.get("accepted"), reason=accepted.get("reason"))
            final_state = wait_safe_start(args.base_url, args.safe_start_timeout)
        tm = tm_reconcile_and_guard()
        log_event(event="cycle_complete", cycle=cycle, safe_summary=final_state.get("summary"), tm=tm)
        if cycle < args.cycles:
            time.sleep(args.cycle_sleep)


if __name__ == "__main__":
    main()
