import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from proxy_studio.api import create_app
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score
from proxy_studio.services.profile_rotation import choose_profile, filter_profiles


def test_audit_catalog_generation_and_virtual_tags():
    """Audit catalog: verify all 142 profiles match clusters metadata."""
    catalog_path = Path("configs/surfshark-locations.json")
    assert catalog_path.exists(), "configs/surfshark-locations.json must exist"
    
    catalog = json.loads(catalog_path.read_text())
    profiles = catalog.get("profiles", [])
    
    assert len(profiles) == 142, f"Expected 142 profiles, got {len(profiles)}"
    assert catalog.get("profile_count") == 142
    assert catalog.get("physical_count") == 95
    assert catalog.get("virtual_count") == 47
    
    # Audit each profile for required schema and consistency
    for p in profiles:
        assert "id" in p and p["id"]
        assert "country_code" in p and len(p["country_code"]) == 2
        assert "is_virtual" in p and isinstance(p["is_virtual"], bool)
        assert "tags" in p and isinstance(p["tags"], list)
        
        # Invariant: is_virtual iff "virtual" in tags
        if "virtual" in p["tags"]:
            assert p["is_virtual"] is True
        else:
            assert p["is_virtual"] is False


def test_rotation_logic_strict_assertions(tmp_path):
    """
    Test rotation logic with strict assertions:
    - server_type='physical' -> 0% virtual profiles chosen across 100 iterations.
    - server_type='virtual' -> 100% virtual profiles chosen across 100 iterations.
    - server_type='any' -> distribution includes both physical and virtual.
    """
    root = Path(".")
    
    # 1. 100 iterations of physical
    phys_picks = [choose_profile(server_type="physical", root=root) for _ in range(100)]
    assert len(phys_picks) == 100
    assert all(p is not None and p["is_virtual"] is False for p in phys_picks)
    phys_virt_count = sum(1 for p in phys_picks if p is not None and p["is_virtual"])
    assert phys_virt_count == 0, f"Expected 0 virtual profiles, got {phys_virt_count}"

    # 2. 100 iterations of virtual
    virt_picks = [choose_profile(server_type="virtual", root=root) for _ in range(100)]
    assert len(virt_picks) == 100
    assert all(p is not None and p["is_virtual"] is True for p in virt_picks)
    virt_non_virt_count = sum(1 for p in virt_picks if p is not None and not p["is_virtual"])
    assert virt_non_virt_count == 0, f"Expected 0 non-virtual profiles, got {virt_non_virt_count}"

    # 3. 100 iterations of any
    any_picks = [choose_profile(server_type="any", root=root) for _ in range(100)]
    assert len(any_picks) == 100
    any_virt_count = sum(1 for p in any_picks if p is not None and p["is_virtual"])
    any_phys_count = sum(1 for p in any_picks if p is not None and not p["is_virtual"])
    assert any_virt_count > 0, "Any distribution should contain virtual profiles"
    assert any_phys_count > 0, "Any distribution should contain physical profiles"


def test_rest_api_query_parameters_matrix(tmp_path):
    """
    Verify REST API query parameters (?server_type=physical, ?country=ID, ?min_quality=..., etc.)
    and response payloads across /proxies and /nodes.
    """
    db_path = tmp_path / "matrix_test.sqlite"
    database_url = f"sqlite:///{db_path}"
    init_db(database_url)

    with session_scope(database_url) as session:
        session.add_all([
            Node(
                node_id="surfshark-id-01",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31001",
                socks_proxy="socks5://127.0.0.1:32001",
                server_type="physical",
                is_virtual=False,
                enabled=True,
            ),
            Node(
                node_id="surfshark-al-02",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31002",
                socks_proxy="socks5://127.0.0.1:32002",
                server_type="virtual",
                is_virtual=True,
                enabled=True,
            ),
            Node(
                node_id="surfshark-sg-03",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31003",
                socks_proxy="socks5://127.0.0.1:32003",
                server_type="physical",
                is_virtual=False,
                enabled=True,
            ),
            Observation(
                node_id="surfshark-id-01",
                ip="103.145.24.1",
                country="Indonesia",
                country_code="ID",
                proxy_flag=False,
                hosting_flag=False,
                mobile_flag=False,
                proxycheck_risk=0,
                latency_ms=120,
            ),
            Observation(
                node_id="surfshark-al-02",
                ip="185.100.1.1",
                country="Albania",
                country_code="AL",
                proxy_flag=False,
                hosting_flag=False,
                mobile_flag=False,
                proxycheck_risk=10,
                latency_ms=350,
            ),
            Observation(
                node_id="surfshark-sg-03",
                ip="128.1.1.1",
                country="Singapore",
                country_code="SG",
                proxy_flag=False,
                hosting_flag=False,
                mobile_flag=False,
                proxycheck_risk=30,
                latency_ms=80,
            ),
            Score(
                node_id="surfshark-id-01",
                ip="103.145.24.1",
                ip_quality_score=95,
                captcha_readiness_score=90,
                overall_score=92,
                grade="✅ usable",
                reason="clean",
            ),
            Score(
                node_id="surfshark-al-02",
                ip="185.100.1.1",
                ip_quality_score=80,
                captcha_readiness_score=85,
                overall_score=82,
                grade="✅ usable",
                reason="good",
            ),
            Score(
                node_id="surfshark-sg-03",
                ip="128.1.1.1",
                ip_quality_score=60,
                captcha_readiness_score=50,
                overall_score=55,
                grade="⚠️ risky",
                reason="high risk score",
            ),
        ])

    client = TestClient(create_app(database_url))

    # 1. Filter by country=ID
    r_id = client.get("/proxies?country=ID")
    assert r_id.status_code == 200
    data_id = r_id.json()
    assert len(data_id) == 1
    assert data_id[0]["node_id"] == "surfshark-id-01"
    assert data_id[0]["country_code"] == "ID"
    assert data_id[0]["is_virtual"] is False

    # 2. Filter by server_type=virtual
    r_vir = client.get("/proxies?server_type=virtual")
    assert r_vir.status_code == 200
    data_vir = r_vir.json()
    assert len(data_vir) == 1
    assert data_vir[0]["node_id"] == "surfshark-al-02"
    assert data_vir[0]["is_virtual"] is True

    # 3. Filter by server_type=physical & risk_max=5
    r_phy_lowrisk = client.get("/proxies?server_type=physical&risk_max=5")
    assert r_phy_lowrisk.status_code == 200
    data_phy_lowrisk = r_phy_lowrisk.json()
    assert len(data_phy_lowrisk) == 1
    assert data_phy_lowrisk[0]["node_id"] == "surfshark-id-01"

    # 4. Filter by grade='✅ usable'
    r_usable = client.get("/proxies?grade=%E2%9C%85%20usable")
    assert r_usable.status_code == 200
    data_usable = r_usable.json()
    assert len(data_usable) == 2
    assert {d["node_id"] for d in data_usable} == {"surfshark-id-01", "surfshark-al-02"}

    # 5. Nodes query with server_type
    r_nodes_vir = client.get("/nodes?server_type=virtual")
    assert r_nodes_vir.status_code == 200
    data_nodes_vir = r_nodes_vir.json()
    assert len(data_nodes_vir) == 1
    assert data_nodes_vir[0]["node_id"] == "surfshark-al-02"
    assert data_nodes_vir[0]["is_virtual"] is True
