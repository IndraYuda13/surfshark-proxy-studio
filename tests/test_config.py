from pathlib import Path

import pytest
import yaml

from proxy_studio.config import load_config


def test_load_example_config_has_five_nodes():
    config = load_config(Path("configs/nodes.example.yaml"))

    assert len(config.nodes) == 5
    assert config.nodes[0].id == "surfshark-node-01"
    assert config.manager.bind_host == "127.0.0.1"


def test_load_config_rejects_duplicate_node_ids(tmp_path):
    source = yaml.safe_load(Path("configs/nodes.example.yaml").read_text())
    source["nodes"][1]["id"] = source["nodes"][0]["id"]
    config_path = tmp_path / "nodes.yaml"
    config_path.write_text(yaml.safe_dump(source))

    with pytest.raises(ValueError, match="duplicate node id: surfshark-node-01"):
        load_config(config_path)
