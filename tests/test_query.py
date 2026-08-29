from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score
from proxy_studio.services.query import export_txt, list_proxies


def seed_proxy_rows(database_url):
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
                Node(
                    node_id="n2",
                    provider="surfshark",
                    http_proxy="http://127.0.0.1:31002",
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
                Observation(
                    node_id="n2",
                    ip="2.2.2.2",
                    country="SG",
                    country_code="SG",
                    proxy_flag=True,
                    hosting_flag=True,
                    mobile_flag=False,
                    proxycheck_risk=66,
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
                Score(
                    node_id="n2",
                    ip="2.2.2.2",
                    ip_quality_score=10,
                    captcha_readiness_score=100,
                    overall_score=37,
                    grade="⚠️ risky",
                    reason="vpn",
                ),
            ]
        )


def test_list_proxies_filters_risk(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    seed_proxy_rows(database_url)

    rows = list_proxies(database_url, risk_max=30)

    assert [row["node_id"] for row in rows] == ["n1"]
    assert rows[0]["proxy"] == "http://127.0.0.1:31001"
    assert rows[0]["risk"] == 12


def test_list_proxies_filters_server_type(tmp_path):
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
                    country="ID",
                    country_code="ID",
                    proxy_flag=False,
                    hosting_flag=False,
                    mobile_flag=False,
                    proxycheck_risk=10,
                ),
                Observation(
                    node_id="n2",
                    ip="2.2.2.2",
                    country="VN",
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

    # Filter physical
    phys = list_proxies(database_url, server_type="physical")
    assert [r["node_id"] for r in phys] == ["n1"]
    assert phys[0]["is_virtual"] is False
    assert phys[0]["server_type"] == "physical"

    # Filter virtual
    virt = list_proxies(database_url, server_type="virtual")
    assert [r["node_id"] for r in virt] == ["n2"]
    assert virt[0]["is_virtual"] is True

    # Filter any
    all_proxies = list_proxies(database_url, server_type="any")
    assert len(all_proxies) == 2


def test_export_txt_returns_proxy_lines(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    seed_proxy_rows(database_url)

    text = export_txt(database_url, grade="✅ usable")

    assert text == "http://127.0.0.1:31001\n"
