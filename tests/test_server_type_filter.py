import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from proxy_studio.api import create_app
from proxy_studio.config import AppConfig, load_config
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score
from proxy_studio.services.profile_rotation import (
    choose_profile,
    filter_profiles,
    rotate_node_profile,
)
from proxy_studio.services.query import list_proxies
from proxy_studio.services.scanner import upsert_nodes


SAMPLE_PROFILES = [
    {
        "id": "al-tia-udp",
        "country_code": "AL",
        "country": "Albania",
        "city_code": "tia",
        "remote": "remote al-tia.prod.surfshark.com 1194",
        "is_virtual": True,
        "tags": ["virtual", "p2p"],
    },
    {
        "id": "id-jak-udp",
        "country_code": "ID",
        "country": "Indonesia",
        "city_code": "jak",
        "remote": "remote id-jak.prod.surfshark.com 1194",
        "is_virtual": False,
        "tags": ["p2p"],
    },
    {
        "id": "sg-sng-udp",
        "country_code": "SG",
        "country": "Singapore",
        "city_code": "sng",
        "remote": "remote sg-sng.prod.surfshark.com 1194",
        "is_virtual": False,
        "tags": [],
    },
    {
        "id": "ad-leu-udp",
        "country_code": "AD",
        "country": "Andorra",
        "city_code": "leu",
        "remote": "remote ad-leu.prod.surfshark.com 1194",
        "is_virtual": True,
        "tags": ["virtual", "p2p"],
    },
]


def test_filter_profiles():
    # Any
    res_any = filter_profiles(SAMPLE_PROFILES, server_type="any")
    assert len(res_any) == 4

    # Physical only
    res_phy = filter_profiles(SAMPLE_PROFILES, server_type="physical")
    assert len(res_phy) == 2
    assert all(not p["is_virtual"] for p in res_phy)
    assert {p["id"] for p in res_phy} == {"id-jak-udp", "sg-sng-udp"}

    # Virtual only
    res_vir = filter_profiles(SAMPLE_PROFILES, server_type="virtual")
    assert len(res_vir) == 2
    assert all(p["is_virtual"] for p in res_vir)
    assert {p["id"] for p in res_vir} == {"al-tia-udp", "ad-leu-udp"}

    # Country filter + physical
    res_id_phy = filter_profiles(SAMPLE_PROFILES, server_type="physical", country="ID")
    assert len(res_id_phy) == 1
    assert res_id_phy[0]["id"] == "id-jak-udp"

    # Country filter + virtual on physical country -> 0 match
    res_id_vir = filter_profiles(SAMPLE_PROFILES, server_type="virtual", country="ID")
    assert len(res_id_vir) == 0

    # Exclude IDs
    res_exc = filter_profiles(SAMPLE_PROFILES, server_type="any", exclude_ids={"id-jak-udp", "sg-sng-udp"})
    assert len(res_exc) == 2
    assert {p["id"] for p in res_exc} == {"al-tia-udp", "ad-leu-udp"}


def test_choose_profile_distribution(tmp_path):
    cat_path = tmp_path / "configs" / "surfshark-locations.json"
    cat_path.parent.mkdir(parents=True)
    cat_path.write_text(json.dumps({"profiles": SAMPLE_PROFILES}))

    # 100 iterations of physical
    for _ in range(100):
        p = choose_profile(server_type="physical", root=tmp_path)
        assert p is not None
        assert p["is_virtual"] is False
        assert p["id"] in {"id-jak-udp", "sg-sng-udp"}

    # 100 iterations of virtual
    for _ in range(100):
        p = choose_profile(server_type="virtual", root=tmp_path)
        assert p is not None
        assert p["is_virtual"] is True
        assert p["id"] in {"al-tia-udp", "ad-leu-udp"}


def test_node_config_server_type(tmp_path):
    cfg_file = tmp_path / "nodes.yaml"
    cfg_file.write_text(
        """
manager:
  bind_host: 127.0.0.1
  bind_port: 8808
  database_url: sqlite:///data/proxy-studio.sqlite
  scan_timeout_seconds: 30
  recaptcha_sitekey: test-key
  recaptcha_page_url: https://example.test
nodes:
  - id: surfshark-node-01
    provider: surfshark
    http_proxy_port: 31001
    socks_proxy_port: 32001
    ovpn_profile: configs/surfshark/node-01.ovpn
    rotation_mode: reconnect_profile
    rotation_range: country
    rotation_interval_seconds: 300
    enabled: true
    server_type: physical
  - id: surfshark-node-02
    provider: surfshark
    http_proxy_port: 31002
    socks_proxy_port: 32002
    ovpn_profile: configs/surfshark/node-02.ovpn
    rotation_mode: reconnect_profile
    rotation_range: country
    rotation_interval_seconds: 300
    enabled: true
    server_type: virtual
  - id: surfshark-node-03
    provider: surfshark
    http_proxy_port: 31003
    socks_proxy_port: 32003
    ovpn_profile: configs/surfshark/node-03.ovpn
    rotation_mode: reconnect_profile
    rotation_range: country
    rotation_interval_seconds: 300
    enabled: true
""".strip()
    )
    app_cfg = load_config(cfg_file)
    assert len(app_cfg.nodes) == 3
    assert app_cfg.nodes[0].server_type == "physical"
    assert app_cfg.nodes[1].server_type == "virtual"
    assert app_cfg.nodes[2].server_type == "any"  # default


def test_api_proxies_and_nodes_server_type_filter(tmp_path):
    db_path = tmp_path / "test.sqlite"
    database_url = f"sqlite:///{db_path}"
    init_db(database_url)

    with session_scope(database_url) as session:
        session.add_all([
            Node(
                node_id="surfshark-node-01",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31001",
                socks_proxy="socks5://127.0.0.1:32001",
                server_type="physical",
                is_virtual=False,
                enabled=True,
            ),
            Node(
                node_id="surfshark-node-02",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31002",
                socks_proxy="socks5://127.0.0.1:32002",
                server_type="virtual",
                is_virtual=True,
                enabled=True,
            ),
            Observation(
                node_id="surfshark-node-01",
                ip="103.1.1.1",
                country="Indonesia",
                country_code="ID",
                proxy_flag=False,
                hosting_flag=False,
                mobile_flag=False,
                proxycheck_risk=0,
            ),
            Observation(
                node_id="surfshark-node-02",
                ip="185.1.1.1",
                country="Albania",
                country_code="AL",
                proxy_flag=False,
                hosting_flag=False,
                mobile_flag=False,
                proxycheck_risk=5,
            ),
            Score(
                node_id="surfshark-node-01",
                ip="103.1.1.1",
                ip_quality_score=95,
                captcha_readiness_score=90,
                overall_score=92,
                grade="✅ usable",
                reason="clean",
            ),
            Score(
                node_id="surfshark-node-02",
                ip="185.1.1.1",
                ip_quality_score=80,
                captcha_readiness_score=85,
                overall_score=82,
                grade="✅ usable",
                reason="good",
            ),
        ])

    client = TestClient(create_app(database_url))

    # /proxies with ?server_type=physical
    resp_phy = client.get("/proxies?server_type=physical")
    assert resp_phy.status_code == 200
    data_phy = resp_phy.json()
    assert len(data_phy) == 1
    assert data_phy[0]["node_id"] == "surfshark-node-01"
    assert data_phy[0]["is_virtual"] is False
    assert data_phy[0]["server_type"] == "physical"

    # /proxies with ?server_type=virtual
    resp_vir = client.get("/proxies?server_type=virtual")
    assert resp_vir.status_code == 200
    data_vir = resp_vir.json()
    assert len(data_vir) == 1
    assert data_vir[0]["node_id"] == "surfshark-node-02"
    assert data_vir[0]["is_virtual"] is True
    assert data_vir[0]["server_type"] == "virtual"

    # /nodes endpoint
    resp_nodes = client.get("/nodes")
    assert resp_nodes.status_code == 200
    nodes_data = resp_nodes.json()
    assert len(nodes_data) == 2
    assert {n["node_id"] for n in nodes_data} == {"surfshark-node-01", "surfshark-node-02"}

    # /nodes with server_type filter
    resp_nodes_phy = client.get("/nodes?server_type=physical")
    assert resp_nodes_phy.status_code == 200
    assert len(resp_nodes_phy.json()) == 1
    assert resp_nodes_phy.json()[0]["node_id"] == "surfshark-node-01"
