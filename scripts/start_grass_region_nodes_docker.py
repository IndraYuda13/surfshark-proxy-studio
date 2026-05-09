#!/usr/bin/env python3
"""Start focused Grass region nodes with raw docker run.

Docker Compose v1 can fail with KeyError: ContainerConfig on newer image metadata.
This helper bypasses compose for generated Grass nodes while preserving node 01..17.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = ROOT / "logs" / "grass-region-node-start.jsonl"
LOCK_PATH = ROOT / "state" / "surfshark-connect.lock"
CLOCK_PATH = ROOT / "state" / "surfshark-connect-clock.json"
IMAGE = "surfshark-proxy-studio_surfshark-node-17:latest"
PROJECT = "surfshark-proxy-studio"


def run(cmd: list[str], timeout: int = 180, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=timeout, check=check)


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


@contextmanager
def connect_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LOCK_PATH.open("a+") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def respect_min_start_gap(seconds: int) -> None:
    if seconds <= 0 or not CLOCK_PATH.exists():
        return
    try:
        clock = json.loads(CLOCK_PATH.read_text())
        last = float(clock.get("last_started_at") or 0)
    except Exception:
        return
    wait_left = seconds - (time.time() - last)
    if wait_left > 0:
        time.sleep(wait_left)


def record_connect_start(node_id: str) -> None:
    CLOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    CLOCK_PATH.write_text(json.dumps({"last_started_at": time.time(), "last_container": f"{PROJECT}_{node_id}_1", "last_node": int(str(node_id).rsplit("-", 1)[-1])}, indent=2) + "\n")


def curl_ip(port: int, timeout: int = 12) -> str | None:
    proxy = urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{port}", "https": f"http://127.0.0.1:{port}"})
    opener = urllib.request.build_opener(proxy)
    try:
        return opener.open("https://api.ipify.org", timeout=timeout).read().decode().strip()
    except Exception:
        return None


def start_node(node: dict, wait: int, min_start_gap: int) -> bool:
    node_id = node["id"]
    num = int(str(node_id).rsplit("-", 1)[-1])
    name = f"{PROJECT}_{node_id}_1"
    ovpn_name = Path(node["ovpn_profile"]).name
    http_port = int(node["http_proxy_port"])
    socks_port = int(node["socks_proxy_port"])
    run(["docker", "rm", "-f", name], timeout=60)
    cmd = [
        "docker", "run", "-d",
        "--name", name,
        "--restart", "unless-stopped",
        "--network", "surfshark-proxy-studio_default",
        "--cap-add", "NET_ADMIN",
        "--sysctl", "net.ipv6.conf.all.disable_ipv6=1",
        "--sysctl", "net.ipv6.conf.default.disable_ipv6=1",
        "--device", "/dev/net/tun:/dev/net/tun",
        "-v", f"{ROOT / 'configs' / 'surfshark'}:/vpn:ro",
        "-v", f"{ROOT / 'secrets' / 'surfshark.auth'}:/run/secrets/surfshark_auth:ro",
        "-e", "AUTO_RECONNECT=1",
        "-e", "HEALTHCHECK_URL=https://api.ipify.org",
        "-e", "HEALTHCHECK_INTERVAL=30",
        "-e", "HEALTHCHECK_FAILS=3",
        "-e", "HEALTHCHECK_TIMEOUT=10",
        "-e", f"OVPN_PROFILE=/vpn/{ovpn_name}",
        "-e", "HTTP_PORT=8080",
        "-e", "SOCKS_PORT=1080",
        "-p", f"127.0.0.1:{http_port}:8080",
        "-p", f"127.0.0.1:{socks_port}:1080",
        "--log-driver", "json-file",
        "--log-opt", "max-size=5m",
        "--log-opt", "max-file=2",
        "--label", f"com.docker.compose.project={PROJECT}",
        "--label", f"com.docker.compose.service={node_id}",
        IMAGE,
    ]
    with connect_lock():
        respect_min_start_gap(min_start_gap)
        proc = run(cmd, timeout=120)
        record_connect_start(node_id)
    if proc.returncode != 0:
        log_event(event="docker_run_error", node_id=node_id, port=http_port, stderr=proc.stderr[-800:])
        return False
    ip = None
    deadline = time.time() + wait
    while time.time() < deadline:
        ip = curl_ip(http_port)
        if ip:
            break
        time.sleep(5)
    if ip:
        log_event(event="node_ready", node_id=node_id, port=http_port, ip=ip, group=node.get("grass_region_group"), replica=node.get("replica"))
        return True
    logs = run(["docker", "logs", "--tail", "40", name], timeout=20)
    log_event(event="node_not_ready", node_id=node_id, port=http_port, group=node.get("grass_region_group"), logs=(logs.stdout + logs.stderr)[-900:])
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nodes", default="configs/nodes.grass-regions.yaml")
    parser.add_argument("--start", type=int, default=18)
    parser.add_argument("--end", type=int, default=57)
    parser.add_argument("--delay", type=int, default=15)
    parser.add_argument("--wait", type=int, default=70)
    parser.add_argument("--min-start-gap", type=int, default=10)
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / args.nodes).read_text(encoding="utf-8"))
    nodes = []
    for node in cfg.get("nodes", []):
        num = int(str(node["id"]).rsplit("-", 1)[-1])
        if args.start <= num <= args.end:
            nodes.append(node)
    ok = failed = 0
    for node in nodes:
        if start_node(node, args.wait, args.min_start_gap): ok += 1
        else: failed += 1
        time.sleep(args.delay)
    log_event(event="summary", total=len(nodes), ok=ok, failed=failed)
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
