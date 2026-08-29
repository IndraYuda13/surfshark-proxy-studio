#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

CONFIG_URL = "https://my.surfshark.com/vpn/api/v1/server/configurations"
CLUSTERS_URL = "https://api.surfshark.com/v1/server/clusters"

COUNTRY_HINTS = {
    "id": "Indonesia", "sg": "Singapore", "my": "Malaysia", "th": "Thailand", "ph": "Philippines",
    "us": "United States", "gb": "United Kingdom", "de": "Germany", "nl": "Netherlands", "jp": "Japan",
    "kr": "South Korea", "hk": "Hong Kong", "tw": "Taiwan", "vn": "Vietnam", "au": "Australia",
    "ca": "Canada", "fr": "France", "it": "Italy", "es": "Spain", "br": "Brazil", "in": "India",
}


def fetch_clusters_metadata(url: str = CLUSTERS_URL) -> dict[str, dict[str, Any]]:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SurfsharkProxyStudio/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, list):
                return {
                    str(c.get("connectionName")): c
                    for c in data
                    if c.get("connectionName")
                }
    except Exception as exc:
        print(f"warning: failed to fetch clusters from {url}: {exc}")
    return {}


def parse_profile(path: Path, clusters_map: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    name = path.name
    m = re.match(r"(?P<country>[a-z]{2})-(?P<city>[a-z0-9]+).*_(?P<proto>udp|tcp)\.ovpn$", name)
    country_code = (m.group("country") if m else name[:2]).upper()
    city_code = m.group("city") if m else "unknown"
    proto = m.group("proto") if m else ("udp" if "_udp" in name else "tcp")
    remote = ""
    for line in path.read_text(errors="ignore").splitlines():
        if line.startswith("remote "):
            remote = line
            break

    # Cluster matching via connectionName
    # e.g. al-tia.prod.surfshark.com_udp.ovpn -> connectionName: al-tia.prod.surfshark.com
    connection_name = name.split("_")[0] if "_" in name else name.replace(".ovpn", "")
    cluster_meta = (clusters_map or {}).get(connection_name, {})
    tags = list(cluster_meta.get("tags") or [])
    is_virtual = "virtual" in tags
    country_name = cluster_meta.get("country") or COUNTRY_HINTS.get(country_code.lower(), country_code)
    location_name = cluster_meta.get("location")

    return {
        "id": name.replace(".prod.surfshark.com_", "-").replace(".ovpn", ""),
        "filename": name,
        "connection_name": connection_name,
        "country_code": country_code,
        "country": country_name,
        "city_code": city_code,
        "location": location_name,
        "protocol": proto,
        "remote": remote,
        "is_virtual": is_virtual,
        "tags": tags,
        "enabled_default": country_code == "ID" and proto == "udp",
    }


def main() -> None:
    out = Path("configs/surfshark-locations.json")
    print(f"Fetching clusters metadata from {CLUSTERS_URL}...")
    clusters_map = fetch_clusters_metadata()
    print(f"Fetched {len(clusters_map)} clusters metadata.")

    print(f"Downloading OpenVPN configurations from {CONFIG_URL}...")
    with tempfile.TemporaryDirectory() as td:
        archive = Path(td) / "configurations.zip"
        urllib.request.urlretrieve(CONFIG_URL, archive)
        extract = Path(td) / "profiles"
        extract.mkdir()
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(extract)
        profiles = [
            parse_profile(p, clusters_map=clusters_map)
            for p in sorted(extract.rglob("*.ovpn"))
            if p.name.endswith("_udp.ovpn")
        ]

    countries: dict[str, dict[str, Any]] = {}
    virtual_count = 0
    physical_count = 0

    for profile in profiles:
        code = profile["country_code"]
        if profile["is_virtual"]:
            virtual_count += 1
        else:
            physical_count += 1

        if code not in countries:
            countries[code] = {
                "country_code": code,
                "country": profile["country"],
                "profile_count": 0,
                "physical_count": 0,
                "virtual_count": 0,
                "enabled_default": code == "ID",
            }
        countries[code]["profile_count"] += 1
        if profile["is_virtual"]:
            countries[code]["virtual_count"] += 1
        else:
            countries[code]["physical_count"] += 1

    payload = {
        "source_url": CONFIG_URL,
        "clusters_url": CLUSTERS_URL,
        "default_enabled_country": "ID",
        "profile_count": len(profiles),
        "physical_count": physical_count,
        "virtual_count": virtual_count,
        "country_count": len(countries),
        "profiles": profiles,
        "countries": [
            countries[code] for code in sorted(countries.keys())
        ],
    }
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(
        f"wrote {out} with {len(profiles)} UDP profiles ({physical_count} physical, {virtual_count} virtual) "
        f"across {len(countries)} countries"
    )


if __name__ == "__main__":
    main()
