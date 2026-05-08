#!/usr/bin/env python3
"""Start Grass-only Surfshark catalog nodes safely, one service at a time.

This avoids the AUTH_FAILED storm seen when 100+ OpenVPN sessions are created in one
parallel docker-compose burst. It does not touch reserved nodes 01..17.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "logs" / "grass-catalog-node-start.jsonl"


def run(cmd: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=timeout)


def curl_ip(port: int, timeout: int = 12) -> str | None:
    proxy = urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{port}", "https": f"http://127.0.0.1:{port}"})
    opener = urllib.request.build_opener(proxy)
    try:
        return opener.open("https://api.ipify.org", timeout=timeout).read().decode().strip()
    except Exception:
        return None


def log_event(**event) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if LOG_PATH.exists() and LOG_PATH.stat().st_size > 5_000_000:
        lines = LOG_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()[-2000:]
        LOG_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    event["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
    line = json.dumps(event, ensure_ascii=False)
    print(line, flush=True)
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nodes", default="configs/nodes.grass-catalog.yaml")
    parser.add_argument("--compose", default="docker-compose.grass-catalog.yml")
    parser.add_argument("--start", type=int, default=18)
    parser.add_argument("--end", type=int, default=159)
    parser.add_argument("--delay", type=int, default=8)
    parser.add_argument("--wait", type=int, default=75)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    cfg = yaml.safe_load((ROOT / args.nodes).read_text(encoding="utf-8"))
    candidates = []
    for node in cfg.get("nodes", []):
        node_id = node["id"]
        num = int(str(node_id).rsplit("-", 1)[-1])
        if args.start <= num <= args.end:
            candidates.append(node)
    if args.limit:
        candidates = candidates[: args.limit]

    ok = 0
    failed = 0
    for node in candidates:
        node_id = node["id"]
        port = int(node["http_proxy_port"])
        proc = run(["docker-compose", "-f", args.compose, "up", "-d", node_id], timeout=240)
        if proc.returncode != 0:
            failed += 1
            log_event(event="compose_error", node_id=node_id, port=port, stderr=proc.stderr[-500:])
            time.sleep(args.delay)
            continue

        ip = None
        deadline = time.time() + args.wait
        while time.time() < deadline:
            ip = curl_ip(port)
            if ip:
                break
            time.sleep(5)

        if ip:
            ok += 1
            log_event(event="node_ready", node_id=node_id, port=port, ip=ip)
        else:
            failed += 1
            logs = run(["docker", "logs", "--tail", "40", f"surfshark-proxy-studio_{node_id}_1"], timeout=20)
            log_event(event="node_not_ready", node_id=node_id, port=port, logs=(logs.stdout + logs.stderr)[-900:])
        time.sleep(args.delay)

    log_event(event="summary", total=len(candidates), ok=ok, failed=failed)
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
