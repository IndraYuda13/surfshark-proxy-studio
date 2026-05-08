#!/usr/bin/env python3
"""Generate the Grass-only Surfshark catalog node range.

Reserved range:
- surfshark-node-01..17 stay untouched for OpenEarn/legacy workloads.
- surfshark-node-018..159 are generated from the Surfshark location catalog.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def build_ovpn(template: str, remote: str) -> str:
    return re.sub(r"^remote\s+\S+\s+\d+", remote, template, flags=re.M)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, default=18)
    parser.add_argument("--catalog", default="configs/surfshark-locations.json")
    parser.add_argument("--base-nodes", default="configs/nodes.yaml")
    parser.add_argument("--template", default="configs/surfshark/node-10.ovpn")
    parser.add_argument("--compose-out", default="docker-compose.grass-catalog.yml")
    parser.add_argument("--nodes-out", default="configs/nodes.grass-catalog.yaml")
    parser.add_argument("--runtime-nodes-out", default="configs/nodes.yaml")
    parser.add_argument("--image", default="surfshark-proxy-studio_surfshark-node-17:latest")
    args = parser.parse_args()

    catalog = json.loads((ROOT / args.catalog).read_text(encoding="utf-8"))
    profiles = catalog["profiles"]
    template = (ROOT / args.template).read_text(encoding="utf-8")
    base = yaml.safe_load((ROOT / args.base_nodes).read_text(encoding="utf-8"))
    preserved = [n for n in base.get("nodes", []) if int(str(n["id"]).rsplit("-", 1)[-1]) < args.start]

    services: list[str] = []
    generated_nodes: list[dict] = []
    for idx, profile in enumerate(profiles, args.start):
        node_id = f"surfshark-node-{idx:03d}"
        ovpn_name = f"grass-node-{idx:03d}-{profile['id']}.ovpn"
        ovpn_path = ROOT / "configs" / "surfshark" / ovpn_name
        ovpn_path.write_text(build_ovpn(template, profile["remote"]), encoding="utf-8")

        http_port = 31000 + idx
        socks_port = 32000 + idx
        services.append(
            f'''
  {node_id}:
    image: {args.image}
    cap_add:
      - NET_ADMIN
    sysctls:
      net.ipv6.conf.all.disable_ipv6: "1"
      net.ipv6.conf.default.disable_ipv6: "1"
    devices:
      - /dev/net/tun:/dev/net/tun
    volumes:
      - ./configs/surfshark:/vpn:ro
      - ./secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
    environment:
      <<: *node-self-heal-env
      OVPN_PROFILE: /vpn/{ovpn_name}
      HTTP_PORT: 8080
      SOCKS_PORT: 1080
    ports:
      - "127.0.0.1:{http_port}:8080"
      - "127.0.0.1:{socks_port}:1080"
    logging:
      driver: json-file
      options:
        max-size: "5m"
        max-file: "2"
    restart: unless-stopped
'''
        )
        generated_nodes.append(
            {
                "id": node_id,
                "provider": "surfshark",
                "http_proxy_port": http_port,
                "socks_proxy_port": socks_port,
                "ovpn_profile": f"configs/surfshark/{ovpn_name}",
                "rotation_mode": "reconnect_profile",
                "rotation_range": "city",
                "rotation_interval_seconds": 300,
                "enabled": True,
                "catalog_id": profile["id"],
                "country_code": profile.get("country_code"),
                "city_code": profile.get("city_code"),
            }
        )

    compose = """x-node-self-heal-env: &node-self-heal-env
  AUTO_RECONNECT: "1"
  HEALTHCHECK_URL: "https://api.ipify.org"
  HEALTHCHECK_INTERVAL: "30"
  HEALTHCHECK_FAILS: "3"
  HEALTHCHECK_TIMEOUT: "10"

services:
""" + "".join(services)
    (ROOT / args.compose_out).write_text(compose, encoding="utf-8")

    merged = {**base, "nodes": preserved + generated_nodes}
    (ROOT / args.nodes_out).write_text(yaml.safe_dump(merged, sort_keys=False, allow_unicode=True), encoding="utf-8")
    (ROOT / args.runtime_nodes_out).write_text(yaml.safe_dump(merged, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"generated {len(generated_nodes)} grass nodes: surfshark-node-{args.start:03d}..surfshark-node-{args.start + len(generated_nodes) - 1:03d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
