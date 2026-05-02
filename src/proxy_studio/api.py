from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import Response

from proxy_studio.services.nodes import restart_node, rotate_node, set_node_enabled
from proxy_studio.services.query import export_txt, list_proxies

DEFAULT_DATABASE_URL = "sqlite:///data/proxy-studio.sqlite"


def create_app(database_url: str = DEFAULT_DATABASE_URL) -> FastAPI:
    app = FastAPI(title="Surfshark Proxy Studio")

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
        return restart_node(database_url, node_id)

    @app.post("/nodes/{node_id}/rotate")
    def rotate(node_id: str) -> dict[str, str]:
        return rotate_node(database_url, node_id)

    @app.post("/nodes/{node_id}/enable")
    def enable(node_id: str) -> dict[str, str | bool]:
        return set_node_enabled(database_url, node_id, True)

    @app.post("/nodes/{node_id}/disable")
    def disable(node_id: str) -> dict[str, str | bool]:
        return set_node_enabled(database_url, node_id, False)

    return app


app = create_app()
