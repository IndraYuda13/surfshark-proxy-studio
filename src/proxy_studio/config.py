from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel

RotationMode = Literal["none", "reconnect_same_profile", "reconnect_profile", "app_native"]
RotationRange = Literal["city", "country", "region", "worldwide"]
ServerType = Literal["any", "physical", "virtual"]


class ManagerConfig(BaseModel):
    bind_host: str
    bind_port: int
    database_url: str
    scan_timeout_seconds: int
    recaptcha_sitekey: str
    recaptcha_page_url: str


class NodeConfig(BaseModel):
    id: str
    provider: str
    http_proxy_port: int
    socks_proxy_port: int
    ovpn_profile: str
    rotation_mode: RotationMode
    rotation_range: RotationRange
    rotation_interval_seconds: int
    enabled: bool
    server_type: ServerType = "any"


class AppConfig(BaseModel):
    manager: ManagerConfig
    nodes: list[NodeConfig]


def load_config(path: Path) -> AppConfig:
    raw_config = yaml.safe_load(path.read_text())
    node_ids: set[str] = set()

    for node in raw_config.get("nodes", []):
        node_id = node.get("id")
        if node_id in node_ids:
            raise ValueError(f"duplicate node id: {node_id}")
        node_ids.add(node_id)

    return AppConfig.model_validate(raw_config)
