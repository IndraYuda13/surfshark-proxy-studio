from pathlib import Path

from proxy_studio.db import _sqlite_path_from_url, init_db, session_scope
from proxy_studio.models import Node, Observation, Score


def test_init_db_creates_and_persists_node(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"

    init_db(database_url)
    with session_scope(database_url) as session:
        session.add(
            Node(
                node_id="surfshark-node-01",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31001",
            )
        )

    with session_scope(database_url) as session:
        node = session.query(Node).filter_by(node_id="surfshark-node-01").one()
        assert node.provider == "surfshark"
        assert node.status == "unknown"


def test_init_db_creates_nested_relative_sqlite_parent(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    database_url = "sqlite:///nested/proxy_studio.db"

    init_db(database_url)

    assert (tmp_path / "nested" / "proxy_studio.db").exists()


def test_sqlite_path_mapping_handles_relative_absolute_and_memory_urls():
    assert _sqlite_path_from_url("sqlite:///data/proxy-studio.sqlite") == Path(
        "data/proxy-studio.sqlite"
    )
    assert _sqlite_path_from_url("sqlite:////tmp/proxy-studio.sqlite") == Path(
        "/tmp/proxy-studio.sqlite"
    )
    assert _sqlite_path_from_url("sqlite:///:memory:") is None


def test_observation_and_score_persistence(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"

    init_db(database_url)
    with session_scope(database_url) as session:
        session.add(
            Node(
                node_id="surfshark-node-01",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31001",
            )
        )
        session.add(
            Observation(
                node_id="surfshark-node-01",
                ip="1.2.3.4",
                country="ID",
                proxy_flag=False,
                hosting_flag=False,
                mobile_flag=False,
                proxycheck_risk=12,
            )
        )
        session.add(
            Score(
                node_id="surfshark-node-01",
                ip_quality_score=72,
                captcha_readiness_score=90,
                overall_score=77,
                grade="✅ usable",
                reason="ok",
            )
        )

    with session_scope(database_url) as session:
        assert session.query(Observation).count() == 1
        score = session.query(Score).filter_by(node_id="surfshark-node-01").one()
        assert score.grade == "✅ usable"
