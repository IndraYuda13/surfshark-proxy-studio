from __future__ import annotations

import subprocess
import shutil
from pathlib import Path

from sqlalchemy import select

from proxy_studio.db import session_scope
from proxy_studio.models import Event, Node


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
) -> dict[str, str]:
    with session_scope(database_url) as session:
        node = session.scalar(select(Node).where(Node.node_id == node_id))
        if node is None:
            raise ValueError(f"unknown node: {node_id}")

    service = _compose_service(node_id)
    subprocess.run(
        [*_compose_command(), "restart", service],
        cwd=compose_cwd,
        timeout=60,
        check=True,
    )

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
) -> dict[str, str]:
    result = restart_node(database_url, node_id, compose_cwd=compose_cwd)
    result["rotation_mode"] = "reconnect_profile"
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
