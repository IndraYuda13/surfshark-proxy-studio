import subprocess

import pytest

from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node
from proxy_studio.services.nodes import restart_node


def test_restart_unknown_node_does_not_call_subprocess(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    init_db(database_url)
    called = False

    def fake_run(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(subprocess, "run", fake_run)

    with pytest.raises(ValueError, match="unknown node: missing"):
        restart_node(database_url, "missing")

    assert called is False


def test_restart_uses_explicit_cwd_and_timeout(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'proxy_studio.db'}"
    init_db(database_url)
    with session_scope(database_url) as session:
        session.add(
            Node(
                node_id="n1",
                provider="surfshark",
                http_proxy="http://127.0.0.1:31001",
                enabled=True,
            )
        )
    calls = []

    def fake_run(*args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args[0], 0)

    monkeypatch.setattr(subprocess, "run", fake_run)

    monkeypatch.setattr("proxy_studio.services.nodes.shutil.which", lambda name: "/usr/bin/docker-compose" if name == "docker-compose" else None)

    result = restart_node(database_url, "n1", compose_cwd=tmp_path)

    assert result == {"node_id": "n1", "status": "restart_requested"}
    assert calls == [
        (
            (["docker-compose", "stop", "-t", "8", "n1"],),
            {"cwd": tmp_path, "timeout": 60, "check": False},
        ),
        (
            (["docker-compose", "start", "n1"],),
            {"cwd": tmp_path, "timeout": 60, "check": True},
        ),
    ]
