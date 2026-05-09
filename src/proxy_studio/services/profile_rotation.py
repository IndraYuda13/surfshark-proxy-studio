from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(".")
CATALOG_PATH = Path("configs/surfshark-locations.json")
PIN_PATH = Path("state/surfshark-profile-pins.json")
CONFIG_GLOBS = ("configs/nodes*.yaml", "configs/nodes*.yml")
TEMPLATE_CANDIDATES = (
    Path("configs/surfshark/node-10.ovpn"),
    Path("configs/surfshark/node-01.ovpn"),
)


@dataclass(frozen=True)
class ProfileChoice:
    catalog_id: str
    country_code: str | None
    city_code: str | None
    remote: str
    ovpn_path: str


def _node_num(node_id: str) -> int:
    return int(str(node_id).rsplit("-", 1)[-1])


def load_catalog(root: Path = ROOT) -> list[dict[str, Any]]:
    path = root / CATALOG_PATH
    if not path.exists():
        return []
    data = json.loads(path.read_text())
    profiles = data.get("profiles", []) if isinstance(data, dict) else []
    return [p for p in profiles if p.get("remote") and p.get("id")]


def catalog_by_id(root: Path = ROOT) -> dict[str, dict[str, Any]]:
    return {str(p.get("id")): p for p in load_catalog(root)}


def read_pins(root: Path = ROOT) -> dict[str, Any]:
    path = root / PIN_PATH
    if not path.exists():
        return {"version": 1, "nodes": {}}
    try:
        data = json.loads(path.read_text())
        if isinstance(data, dict):
            data.setdefault("version", 1)
            data.setdefault("nodes", {})
            return data
    except Exception:
        pass
    return {"version": 1, "nodes": {}}


def write_pins(data: dict[str, Any], root: Path = ROOT) -> None:
    path = root / PIN_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def get_pinned_profile(node_num: int, root: Path = ROOT) -> dict[str, Any] | None:
    pins = read_pins(root).get("nodes", {})
    row = pins.get(str(node_num))
    if not isinstance(row, dict):
        return None
    profile_id = row.get("catalog_id")
    if not profile_id:
        return None
    profile = catalog_by_id(root).get(str(profile_id))
    return profile


def save_success_pin(node_num: int, choice: ProfileChoice, *, ip: str | None = None, root: Path = ROOT) -> None:
    pins = read_pins(root)
    nodes = pins.setdefault("nodes", {})
    prev = nodes.get(str(node_num), {}) if isinstance(nodes.get(str(node_num)), dict) else {}
    successes = int(prev.get("successes") or 0) + 1
    nodes[str(node_num)] = {
        **prev,
        "node": node_num,
        "catalog_id": choice.catalog_id,
        "country_code": choice.country_code,
        "city_code": choice.city_code,
        "remote": choice.remote,
        "ovpn_path": choice.ovpn_path,
        "last_ip": ip,
        "last_success_at": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "successes": successes,
        "consecutive_failures": 0,
    }
    write_pins(pins, root)


def record_pin_failure(node_num: int, *, root: Path = ROOT) -> None:
    pins = read_pins(root)
    nodes = pins.setdefault("nodes", {})
    prev = nodes.get(str(node_num), {}) if isinstance(nodes.get(str(node_num)), dict) else {"node": node_num}
    prev["consecutive_failures"] = int(prev.get("consecutive_failures") or 0) + 1
    prev["last_failure_at"] = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
    nodes[str(node_num)] = prev
    write_pins(pins, root)


def node_ovpn_path(node_num: int, root: Path = ROOT) -> Path | None:
    node_id = f"surfshark-node-{node_num:03d}"
    alt_id = f"surfshark-node-{node_num:02d}"
    for pattern in CONFIG_GLOBS:
        for cfg_path in sorted((root).glob(pattern)):
            try:
                cfg = yaml.safe_load(cfg_path.read_text()) or {}
            except Exception:
                continue
            for node in cfg.get("nodes", []) or []:
                if node.get("id") in {node_id, alt_id} and node.get("ovpn_profile"):
                    return root / str(node["ovpn_profile"])
    candidates = []
    if node_num < 18:
        candidates.append(root / "configs" / "surfshark" / f"node-{node_num:02d}.ovpn")
    candidates.extend(sorted((root / "configs" / "surfshark").glob(f"*node-{node_num:03d}-*.ovpn")))
    for path in candidates:
        if path.exists():
            return path
    return candidates[0] if candidates else None


def template_text(root: Path = ROOT) -> str:
    for path in TEMPLATE_CANDIDATES:
        full = root / path
        if full.exists():
            return full.read_text()
    surf = root / "configs" / "surfshark"
    for path in sorted(surf.glob("*.ovpn")):
        return path.read_text()
    raise FileNotFoundError("no Surfshark OVPN template found")


def render_ovpn(template: str, remote: str) -> str:
    if re.search(r"^remote\s+\S+\s+\d+", template, flags=re.M):
        return re.sub(r"^remote\s+\S+\s+\d+", remote, template, flags=re.M)
    return remote + "\n" + template


def apply_profile(node_num: int, profile: dict[str, Any], *, root: Path = ROOT) -> ProfileChoice | None:
    path = node_ovpn_path(node_num, root=root)
    if path is None:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    rendered = render_ovpn(template_text(root), str(profile["remote"]))
    path.write_text(rendered)
    return ProfileChoice(
        catalog_id=str(profile.get("id")),
        country_code=profile.get("country_code"),
        city_code=profile.get("city_code"),
        remote=str(profile.get("remote")),
        ovpn_path=str(path),
    )


def choose_profile(*, exclude_ids: set[str] | None = None, root: Path = ROOT, rng: random.Random | None = None) -> dict[str, Any] | None:
    rng = rng or random.Random()
    exclude_ids = exclude_ids or set()
    profiles = [p for p in load_catalog(root) if p.get("id") not in exclude_ids]
    if not profiles:
        profiles = load_catalog(root)
    if not profiles:
        return None
    return rng.choice(profiles)


def rotate_node_profile(
    node_num: int,
    *,
    exclude_ids: set[str] | None = None,
    root: Path = ROOT,
    rng: random.Random | None = None,
) -> ProfileChoice | None:
    profile = choose_profile(exclude_ids=exclude_ids, root=root, rng=rng)
    if profile is None:
        return None
    return apply_profile(node_num, profile, root=root)


def apply_pinned_profile(node_num: int, *, root: Path = ROOT) -> ProfileChoice | None:
    profile = get_pinned_profile(node_num, root=root)
    if not profile:
        return None
    return apply_profile(node_num, profile, root=root)
