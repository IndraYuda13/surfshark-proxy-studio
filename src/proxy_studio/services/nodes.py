from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from sqlalchemy import select

from proxy_studio.db import session_scope
from proxy_studio.models import Event, Node
from proxy_studio.services.profile_rotation import rotate_node_profile
from proxy_studio.services.safe_start import _record_connect_start, _respect_min_start_gap, connect_lock


def _compose_service(node_id: str) -> str:
    return node_id


def _compose_command() -> list[str]:
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    return ["docker", "compose"]


def restart_node(
    database_url: str,
    node_id: str,
    compose_cwd: str | Path = ".",
) -> dict[str, Any]:
    with session_scope(database_url) as session:
        node = session.scalar(select(Node).where(Node.node_id == node_id))
        if node is None:
            raise ValueError(f"unknown node: {node_id}")

    service = _compose_service(node_id)
    # Avoid Surfshark/OpenVPN auth bursts even when restarts are requested through the API/UI.
    # docker-compose restart performs stop+start in one command, so split it and protect the start phase.
    node_match = re.search(r"(\d+)$", node_id)
    node_num = int(node_match.group(1)) if node_match else None
    with connect_lock():
        subprocess.run(
            [*_compose_command(), "stop", "-t", "8", service],
            cwd=compose_cwd,
            timeout=60,
            check=False,
        )
        _respect_min_start_gap(10)
        subprocess.run(
            [*_compose_command(), "start", service],
            cwd=compose_cwd,
            timeout=60,
            check=True,
        )
        if node_num is not None:
            _record_connect_start(node_num, service)

    with session_scope(database_url) as session:
        node = session.scalar(select(Node).where(Node.node_id == node_id))
        if node is not None:
            node.status = "restarting"
        session.add(
            Event(
                node_id=node_id,
                event_type="restart",
                message=f"restart requested for {node_id}",
            )
        )

    return {"node_id": node_id, "status": "restart_requested"}


def rotate_node(
    database_url: str,
    node_id: str,
    compose_cwd: str | Path = ".",
    server_type: str = "any",
    country: str | None = None,
) -> dict[str, Any]:
    node_match = re.search(r"(\d+)$", node_id)
    node_num = int(node_match.group(1)) if node_match else None
    rotated_choice = None
    if node_num is not None:
        rotated_choice = rotate_node_profile(
            node_num,
            server_type=server_type,
            country=country,
            root=Path(compose_cwd),
        )

    result = restart_node(database_url, node_id, compose_cwd=compose_cwd)
    result["rotation_mode"] = "reconnect_profile"
    result["server_type"] = server_type
    if country:
        result["country"] = country
    if rotated_choice:
        result["catalog_id"] = rotated_choice.catalog_id
        result["country_code"] = rotated_choice.country_code
        result["is_virtual"] = rotated_choice.is_virtual

    # update database node is_virtual & server_type if rotated
    if rotated_choice:
        with session_scope(database_url) as session:
            node = session.scalar(select(Node).where(Node.node_id == node_id))
            if node is not None:
                node.is_virtual = rotated_choice.is_virtual
                node.server_type = server_type

    return result


def set_node_enabled(database_url: str, node_id: str, enabled: bool) -> dict[str, str | bool]:
    with session_scope(database_url) as session:
        node = session.scalar(select(Node).where(Node.node_id == node_id))
        if node is None:
            raise ValueError(f"unknown node: {node_id}")

        node.enabled = enabled
        event_type = "enable" if enabled else "disable"
        session.add(
            Event(
                node_id=node_id,
                event_type=event_type,
                message=f"node {event_type} requested for {node_id}",
            )
        )

    return {"node_id": node_id, "enabled": enabled}
