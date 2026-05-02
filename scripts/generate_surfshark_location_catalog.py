#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import tempfile
import urllib.request
import zipfile
from pathlib import Path

CONFIG_URL = "https://my.surfshark.com/vpn/api/v1/server/configurations"
COUNTRY_HINTS = {
    "id": "Indonesia", "sg": "Singapore", "my": "Malaysia", "th": "Thailand", "ph": "Philippines",
    "us": "United States", "gb": "United Kingdom", "de": "Germany", "nl": "Netherlands", "jp": "Japan",
    "kr": "South Korea", "hk": "Hong Kong", "tw": "Taiwan", "vn": "Vietnam", "au": "Australia",
    "ca": "Canada", "fr": "France", "it": "Italy", "es": "Spain", "br": "Brazil", "in": "India",
}

def parse_profile(path: Path) -> dict:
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
    return {
        "id": name.replace(".prod.surfshark.com_", "-").replace(".ovpn", ""),
        "filename": name,
        "country_code": country_code,
        "country": COUNTRY_HINTS.get(country_code.lower(), country_code),
        "city_code": city_code,
        "protocol": proto,
        "remote": remote,
        "enabled_default": country_code == "ID" and proto == "udp",
    }

def main() -> None:
    out = Path("configs/surfshark-locations.json")
    with tempfile.TemporaryDirectory() as td:
        archive = Path(td) / "configurations.zip"
        urllib.request.urlretrieve(CONFIG_URL, archive)
        extract = Path(td) / "profiles"
        extract.mkdir()
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(extract)
        profiles = [parse_profile(p) for p in sorted(extract.rglob("*.ovpn")) if p.name.endswith("_udp.ovpn")]
    countries: dict[str, int] = {}
    for profile in profiles:
        countries[profile["country_code"]] = countries.get(profile["country_code"], 0) + 1
    payload = {
        "source_url": CONFIG_URL,
        "default_enabled_country": "ID",
        "profile_count": len(profiles),
        "country_count": len(countries),
        "profiles": profiles,
        "countries": [
            {"country_code": code, "country": COUNTRY_HINTS.get(code.lower(), code), "profile_count": count, "enabled_default": code == "ID"}
            for code, count in sorted(countries.items())
        ],
    }
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(f"wrote {out} with {len(profiles)} UDP profiles across {len(countries)} countries")

if __name__ == "__main__":
    main()
