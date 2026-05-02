from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from proxy_studio.services.nodes import restart_node, rotate_node, set_node_enabled
from proxy_studio.services.query import export_txt, list_proxies

DEFAULT_DATABASE_URL = "sqlite:///data/proxy-studio.sqlite"


def _service_error(exc: Exception, node_id: str) -> HTTPException:
    if isinstance(exc, ValueError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
        return HTTPException(
            status_code=503,
            detail=f"docker compose restart failed for {node_id}",
        )
    return HTTPException(status_code=500, detail="internal error")


def create_app(
    database_url: str = DEFAULT_DATABASE_URL,
    compose_cwd: str | Path = ".",
) -> FastAPI:
    app = FastAPI(title="Surfshark Proxy Studio")
    app.state.compose_cwd = compose_cwd

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/proxies")
    def proxies(
        grade: str | None = None,
        risk_max: int | None = None,
        country: str | None = None,
        hosting: bool | None = None,
        proxy: bool | None = None,
    ) -> list[dict]:
        return list_proxies(
            database_url,
            grade=grade,
            risk_max=risk_max,
            country=country,
            hosting=hosting,
            proxy=proxy,
        )

    @app.get("/proxies/best")
    def best_proxy() -> dict:
        rows = list_proxies(database_url)
        if not rows:
            return {"error": "no scored proxies"}
        return rows[0]

    @app.get("/export.txt")
    def export(
        grade: str | None = None,
        risk_max: int | None = None,
        country: str | None = None,
        hosting: bool | None = None,
        proxy: bool | None = None,
    ) -> Response:
        return Response(
            export_txt(
                database_url,
                grade=grade,
                risk_max=risk_max,
                country=country,
                hosting=hosting,
                proxy=proxy,
            ),
            media_type="text/plain",
        )

    @app.post("/nodes/{node_id}/restart")
    def restart(node_id: str) -> dict[str, str]:
        try:
            return restart_node(database_url, node_id, compose_cwd=compose_cwd)
        except (ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise _service_error(exc, node_id) from exc

    @app.post("/nodes/{node_id}/rotate")
    def rotate(node_id: str) -> dict[str, str]:
        try:
            return rotate_node(database_url, node_id, compose_cwd=compose_cwd)
        except (ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise _service_error(exc, node_id) from exc

    @app.post("/nodes/{node_id}/enable")
    def enable(node_id: str) -> dict[str, str | bool]:
        try:
            return set_node_enabled(database_url, node_id, True)
        except ValueError as exc:
            raise _service_error(exc, node_id) from exc

    @app.post("/nodes/{node_id}/disable")
    def disable(node_id: str) -> dict[str, str | bool]:
        try:
            return set_node_enabled(database_url, node_id, False)
        except ValueError as exc:
            raise _service_error(exc, node_id) from exc

    return app


app = create_app()
