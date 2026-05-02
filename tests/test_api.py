from fastapi.testclient import TestClient

from proxy_studio.api import create_app
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score


def test_health():
    client = TestClient(create_app("sqlite:///:memory:"))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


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
                    country="ID",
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
