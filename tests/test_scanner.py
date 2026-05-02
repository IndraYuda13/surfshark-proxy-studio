from proxy_studio.config import AppConfig
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import CaptchaCheck, Event, Node, Observation, Score
from proxy_studio.probes.ip_api import IpApiResult
from proxy_studio.probes.proxycheck import ProxycheckResult
from proxy_studio.probes.recaptcha import RecaptchaReadinessResult
from proxy_studio.services.scanner import scan_all, scan_node, upsert_nodes


def app_config(database_url, enabled=True):
    return AppConfig.model_validate(
        {
            "manager": {
                "bind_host": "127.0.0.1",
                "bind_port": 8808,
                "database_url": database_url,
                "scan_timeout_seconds": 5,
                "recaptcha_sitekey": "sitekey",
                "recaptcha_page_url": "https://example.test/faucet",
            },
            "nodes": [
                {
                    "id": "n1",
                    "provider": "surfshark",
                    "http_proxy_port": 31001,
                    "socks_proxy_port": 32001,
                    "ovpn_profile": "configs/node-01.ovpn",
                    "rotation_mode": "reconnect_profile",
                    "rotation_range": "country",
                    "rotation_interval_seconds": 300,
                    "enabled": enabled,
                }
            ],
        }
    )


def test_upsert_nodes_creates_configured_node(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    config = app_config(database_url)

    upsert_nodes(config)

    with session_scope(database_url) as session:
        node = session.query(Node).filter_by(node_id="n1").one()
        assert node.http_proxy == "http://127.0.0.1:31001"
        assert node.socks_proxy == "socks5://127.0.0.1:32001"
        assert node.ovpn_profile == "configs/node-01.ovpn"
        assert node.enabled is True


def test_scan_node_persists_structured_proxycheck_failure(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    config = app_config(database_url)
    upsert_nodes(config)

    monkeypatch.setattr(
        "proxy_studio.services.scanner.probe_ip_api",
        lambda proxy_url, timeout: IpApiResult(
            ip="1.1.1.1",
            country="Indonesia",
            country_code="ID",
            region="West Java",
            city="Bandung",
            isp="Example ISP",
            org="Example Org",
            asn="AS123",
            proxy=False,
            hosting=False,
            mobile=False,
            latency_ms=100,
        ),
    )
    monkeypatch.setattr(
        "proxy_studio.services.scanner.probe_proxycheck",
        lambda ip, timeout: ProxycheckResult(
            proxy=None,
            proxy_type=None,
            risk=None,
            provider=None,
            organisation=None,
            asn=None,
            latency_ms=50,
            failure_reason="denied: rate limited",
        ),
    )
    monkeypatch.setattr(
        "proxy_studio.services.scanner.probe_recaptcha",
        lambda proxy_url, sitekey, page_url, timeout: RecaptchaReadinessResult(
            api_js_ok=True,
            anchor_ok=True,
            sorry_block=False,
            unusual_traffic=False,
            token_field=True,
            latency_ms=200,
        ),
    )

    result = scan_node(config, config.nodes[0])

    assert result["node_id"] == "n1"
    assert result["ip"] == "1.1.1.1"
    assert "proxycheck_failure=denied: rate limited" in result["reason"]
    with session_scope(database_url) as session:
        assert session.query(Observation).count() == 1
        assert session.query(CaptchaCheck).count() == 1
        score = session.query(Score).one()
        assert "proxycheck_failure=denied: rate limited" in score.reason
        event = session.query(Event).one()
        assert event.event_type == "scan_complete"


def test_scan_all_persists_error_and_continues(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    config = app_config(database_url)

    monkeypatch.setattr(
        "proxy_studio.services.scanner.probe_ip_api",
        lambda proxy_url, timeout: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    results = scan_all(config)

    assert results == [{"node_id": "n1", "error": "boom"}]
    with session_scope(database_url) as session:
        event = session.query(Event).filter_by(node_id="n1", event_type="scan_error").one()
        assert event.message == "boom"
