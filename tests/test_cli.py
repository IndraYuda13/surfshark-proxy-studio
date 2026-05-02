import subprocess
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from proxy_studio.cli import app
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score


def test_serve_uses_configured_database_url(tmp_path, monkeypatch):
    database_path = tmp_path / "configured.db"
    database_url = f"sqlite:///{database_path}"
    init_db(database_url)
    with session_scope(database_url) as session:
        session.add_all(
            [
                Node(
                    node_id="configured-node",
                    provider="surfshark",
                    http_proxy="http://127.0.0.1:31999",
                    enabled=True,
                ),
                Observation(
                    node_id="configured-node",
                    ip="3.3.3.3",
                    country="ID",
                    country_code="ID",
                    proxy_flag=False,
                    hosting_flag=False,
                    mobile_flag=False,
                    proxycheck_risk=1,
                ),
                Score(
                    node_id="configured-node",
                    ip="3.3.3.3",
                    ip_quality_score=90,
                    captcha_readiness_score=90,
                    overall_score=90,
                    grade="✅ usable",
                    reason="ok",
                ),
            ]
        )
    config_path = tmp_path / "nodes.yaml"
    config_path.write_text(
        f"""
manager:
  bind_host: 127.0.0.1
  bind_port: 8808
  database_url: {database_url}
  scan_timeout_seconds: 30
  recaptcha_sitekey: test-sitekey
  recaptcha_page_url: https://example.test
nodes: []
""".strip()
    )
    seen = {}

    def fake_run(asgi_app, **kwargs):
        seen["text"] = TestClient(asgi_app).get("/export.txt").text
        seen["kwargs"] = kwargs

    monkeypatch.setattr("proxy_studio.cli.uvicorn.run", fake_run)

    result = CliRunner().invoke(app, ["serve", "--config", str(config_path)])

    assert result.exit_code == 0, result.output
    assert seen["text"] == "http://127.0.0.1:31999\n"
    assert seen["kwargs"]["host"] == "127.0.0.1"
    assert seen["kwargs"]["port"] == 8808


def test_proxy_studio_help_imports_cleanly():
    repo_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [str(repo_root / ".venv" / "bin" / "proxy-studio"), "--help"],
        cwd=repo_root,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert result.returncode == 0, result.stderr
    assert "Surfshark Proxy Studio" in result.stdout
