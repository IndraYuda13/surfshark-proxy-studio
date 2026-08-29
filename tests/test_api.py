import subprocess

from fastapi.testclient import TestClient

from proxy_studio.api import create_app
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score


def test_health():
    client = TestClient(create_app("sqlite:///:memory:"))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_studio_page_loads():
    client = TestClient(create_app("sqlite:///:memory:"))

    response = client.get("/studio")

    assert response.status_code == 200
    assert "Surfshark Proxy Studio" in response.text
    assert "Proxy pool control room" in response.text


def seed_node(database_url: str, node_id: str = "n1") -> None:
    init_db(database_url)
    with session_scope(database_url) as session:
        session.add(
            Node(
                node_id=node_id,
                provider="surfshark",
                http_proxy="http://127.0.0.1:31001",
                enabled=True,
            )
        )


def test_export_txt(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    init_db(database_url)
    with session_scope(database_url) as session:
        session.add_all(
            [
                Node(
                    node_id="n1",
                    provider="surfshark",
                    http_proxy="http://127.0.0.1:31001",
                    enabled=True,
                ),
                Observation(
                    node_id="n1",
                    ip="1.1.1.1",
                    country="Indonesia",
                    country_code="ID",
                    proxy_flag=False,
                    hosting_flag=False,
                    mobile_flag=False,
                    proxycheck_risk=12,
                ),
                Score(
                    node_id="n1",
                    ip="1.1.1.1",
                    ip_quality_score=72,
                    captcha_readiness_score=90,
                    overall_score=77,
                    grade="✅ usable",
                    reason="ok",
                ),
            ]
        )

    client = TestClient(create_app(database_url))

    response = client.get("/export.txt")

    assert response.status_code == 200
    assert response.text == "http://127.0.0.1:31001\n"

    catalog = client.get("/catalog")
    assert catalog.status_code == 200
    assert catalog.json()["total_nodes"] == 1
    assert catalog.json()["locations"][0]["country_code"] == "ID"
    assert catalog.json()["best"]["node_id"] == "n1"


def test_enable_unknown_node_returns_404(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    init_db(database_url)
    client = TestClient(create_app(database_url))

    response = client.post("/nodes/missing/enable")

    assert response.status_code == 404
    assert response.json() == {"detail": "unknown node: missing"}


def test_disable_unknown_node_returns_404(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    init_db(database_url)
    client = TestClient(create_app(database_url))

    response = client.post("/nodes/missing/disable")

    assert response.status_code == 404
    assert response.json() == {"detail": "unknown node: missing"}


def test_restart_docker_failure_returns_503(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    seed_node(database_url)

    def fake_restart(*args, **kwargs):
        raise subprocess.CalledProcessError(1, ["docker", "compose", "restart", "n1"])

    monkeypatch.setattr(subprocess, "run", fake_restart)
    client = TestClient(create_app(database_url))

    response = client.post("/nodes/n1/restart")

    assert response.status_code == 503
    assert response.json() == {"detail": "docker compose restart failed for n1"}


def test_safe_start_endpoints(monkeypatch):
    monkeypatch.setattr("proxy_studio.api.read_safe_start_state", lambda: {"running": False, "summary": {}})
    monkeypatch.setattr("proxy_studio.api.read_safe_start_events", lambda limit=50: [{"event": "x"}])
    calls = []

    def fake_start(**kwargs):
        calls.append(kwargs)
        return {"accepted": True, "state": {"running": True}}

    monkeypatch.setattr("proxy_studio.api.start_safe_start_job", fake_start)
    client = TestClient(create_app("sqlite:///:memory:"))

    status = client.get("/safe-start/status")
    run = client.post("/safe-start/run?start=2&end=5&cooldown_seconds=9&min_start_gap_seconds=10&auth_retry_seconds=30&max_auth_failures=3&rotate_profiles=true&dry_run=true")

    assert status.status_code == 200
    assert status.json() == {"running": False, "summary": {}, "recent_events": [{"event": "x"}]}
    assert run.status_code == 200
    assert run.json()["accepted"] is True
    assert calls[0]["start"] == 2
    assert calls[0]["end"] == 5
    assert calls[0]["cooldown_seconds"] == 9
    assert calls[0]["dry_run"] is True
    assert calls[0]["min_start_gap_seconds"] == 10
    assert calls[0]["auth_retry_seconds"] == 30
    assert calls[0]["max_auth_failures"] == 3
    assert calls[0]["rotate_profiles"] is True


def test_restart_uses_app_compose_cwd(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    compose_cwd = tmp_path / "project-root"
    compose_cwd.mkdir()
    seed_node(database_url)
    calls = []

    def fake_restart(*args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args[0], 0)

    monkeypatch.setattr(subprocess, "run", fake_restart)
    client = TestClient(create_app(database_url, compose_cwd=compose_cwd))

    response = client.post("/nodes/n1/restart")

    assert response.status_code == 200
    assert calls[0][1]["cwd"] == compose_cwd


def test_api_nodes_endpoint_and_server_type_filters(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    init_db(database_url)
    with session_scope(database_url) as session:
        session.add_all(
            [
                Node(
                    node_id="n1",
                    provider="surfshark",
                    http_proxy="http://127.0.0.1:31001",
                    server_type="physical",
                    is_virtual=False,
                    enabled=True,
                ),
                Node(
                    node_id="n2",
                    provider="surfshark",
                    http_proxy="http://127.0.0.1:31002",
                    server_type="virtual",
                    is_virtual=True,
                    enabled=True,
                ),
                Observation(
                    node_id="n1",
                    ip="1.1.1.1",
                    country="Indonesia",
                    country_code="ID",
                    proxy_flag=False,
                    hosting_flag=False,
                    mobile_flag=False,
                    proxycheck_risk=10,
                ),
                Observation(
                    node_id="n2",
                    ip="2.2.2.2",
                    country="Vietnam",
                    country_code="VN",
                    proxy_flag=False,
                    hosting_flag=False,
                    mobile_flag=False,
                    proxycheck_risk=15,
                ),
                Score(
                    node_id="n1",
                    ip="1.1.1.1",
                    ip_quality_score=80,
                    captcha_readiness_score=90,
                    overall_score=85,
                    grade="✅ usable",
                    reason="ok",
                ),
                Score(
                    node_id="n2",
                    ip="2.2.2.2",
                    ip_quality_score=80,
                    captcha_readiness_score=90,
                    overall_score=85,
                    grade="✅ usable",
                    reason="ok",
                ),
            ]
        )

    client = TestClient(create_app(database_url))

    # /nodes endpoint
    all_nodes = client.get("/nodes").json()
    assert len(all_nodes) == 2
    assert all_nodes[0]["is_virtual"] is False
    assert all_nodes[1]["is_virtual"] is True

    # /nodes?server_type=physical
    phys_nodes = client.get("/nodes?server_type=physical").json()
    assert len(phys_nodes) == 1
    assert phys_nodes[0]["node_id"] == "n1"

    # /nodes?server_type=virtual
    virt_nodes = client.get("/nodes?server_type=virtual").json()
    assert len(virt_nodes) == 1
    assert virt_nodes[0]["node_id"] == "n2"

    # /proxies?server_type=physical
    phys_proxies = client.get("/proxies?server_type=physical").json()
    assert len(phys_proxies) == 1
    assert phys_proxies[0]["node_id"] == "n1"
    assert phys_proxies[0]["is_virtual"] is False

    # /proxies?server_type=virtual
    virt_proxies = client.get("/proxies?server_type=virtual").json()
    assert len(virt_proxies) == 1
    assert virt_proxies[0]["node_id"] == "n2"
    assert virt_proxies[0]["is_virtual"] is True


def test_studio_page_contract_elements():
    client = TestClient(create_app("sqlite:///:memory:"))
    resp = client.get("/studio")
    assert resp.status_code == 200
    html = resp.text

    # Required contract test IDs
    required_test_ids = [
        'data-testid="telemetry-header"',
        'data-testid="safe-start-status"',
        'data-testid="telemetry-total-nodes"',
        'data-testid="telemetry-active-nodes"',
        'data-testid="telemetry-physical-nodes"',
        'data-testid="telemetry-virtual-nodes"',
        'data-testid="telemetry-avg-latency"',
        'data-testid="telemetry-health-score"',
        'data-testid="btn-global-refresh"',
        'data-testid="filter-toolbar"',
        'data-testid="filter-search"',
        'data-testid="filter-country-select"',
        'data-testid="filter-type-segmented"',
        'data-testid="tab-type-all"',
        'data-testid="tab-type-physical"',
        'data-testid="tab-type-virtual"',
        'data-testid="filter-risk-slider"',
        'data-testid="filter-sort-select"',
        'data-testid="btn-view-cards"',
        'data-testid="btn-view-table"',
        'data-testid="node-grid-view"',
        'data-testid="node-table-view"',
        'data-testid="empty-state"',
        'data-testid="drawer-egress"',
        'data-testid="btn-close-egress"',
        'data-testid="btn-run-egress-test"',
        'data-testid="btn-copy-egress-curl"',
        'data-testid="egress-result-pane"',
    ]
    for tid in required_test_ids:
        assert tid in html, f"Missing required test-id in /studio HTML: {tid}"

    # Verify CSS tokens and styling
    assert "--bg-canvas: #0B0F17" in html
    assert "--physical-text: #34D399" in html
    assert "--virtual-text: #38BDF8" in html
    assert "tabular-nums" in html


def test_probe_egress_endpoint(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    seed_node(database_url, "n1")

    class MockResponse:
        status_code = 200
        text = '{"ip": "103.145.24.12", "country": "ID"}'
        def json(self):
            return {"ip": "103.145.24.12", "country": "ID"}

    import requests
    monkeypatch.setattr(requests, "get", lambda *args, **kwargs: MockResponse())

    client = TestClient(create_app(database_url))
    resp = client.post("/nodes/n1/probe?target=https://api.ipify.org?format=json")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["node_id"] == "n1"
    assert data["status_code"] == 200
    assert data["detected_ip"] == "103.145.24.12"

