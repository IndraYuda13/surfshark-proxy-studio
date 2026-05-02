from proxy_studio.db import init_db, session_scope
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


def test_observation_and_score_relationship(tmp_path):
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
