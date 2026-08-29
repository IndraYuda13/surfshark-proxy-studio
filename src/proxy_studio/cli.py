from pathlib import Path
from typing import Any

import typer
import uvicorn

from proxy_studio.api import create_app
from proxy_studio.config import load_config
from proxy_studio.db import init_db
from proxy_studio.services.nodes import restart_node, rotate_node
from proxy_studio.services.query import export_txt, list_proxies
from proxy_studio.services.scanner import scan_all, upsert_nodes
from proxy_studio.services.safe_start import read_state as read_safe_start_state
from proxy_studio.services.safe_start import start_safe_start_job

app = typer.Typer(
    name="proxy-studio",
    help="Surfshark Proxy Studio manager.",
    add_completion=False,
)


def _load(path: Path):
    return load_config(path)


def _compose_cwd_for_config(path: Path) -> Path:
    resolved = path.resolve()
    if resolved.parent.name == "configs":
        return resolved.parent.parent
    return resolved.parent


@app.callback(invoke_without_command=True)
def main() -> None:
    """Surfshark Proxy Studio manager."""


@app.command()
def init(config: Path = Path("configs/nodes.yaml")) -> None:
    cfg = _load(config)
    init_db(cfg.manager.database_url)
    upsert_nodes(cfg)
    typer.echo("initialized")


@app.command()
def scan(config: Path = Path("configs/nodes.yaml")) -> None:
    cfg = _load(config)
    for result in scan_all(cfg):
        typer.echo(result)


@app.command()
def status(config: Path = Path("configs/nodes.yaml")) -> None:
    cfg = _load(config)
    for row in list_proxies(cfg.manager.database_url):
        typer.echo(
            f"{row['grade']} {row['node_id']} {row['proxy']} "
            f"ip={row['ip']} risk={row['risk']} score={row['overall_score']}"
        )


@app.command()
def best(config: Path = Path("configs/nodes.yaml")) -> None:
    cfg = _load(config)
    rows = list_proxies(cfg.manager.database_url)
    if not rows:
        typer.echo("no scored proxies")
        return
    typer.echo(rows[0])


@app.command("export")
def export_cmd(
    config: Path = Path("configs/nodes.yaml"),
    grade: str | None = None,
    risk_max: int | None = None,
) -> None:
    cfg = _load(config)
    typer.echo(
        export_txt(cfg.manager.database_url, grade=grade, risk_max=risk_max),
        nl=False,
    )


@app.command()
def restart(node_id: str, config: Path = Path("configs/nodes.yaml")) -> None:
    cfg = _load(config)
    typer.echo(
        restart_node(
            cfg.manager.database_url,
            node_id,
            compose_cwd=_compose_cwd_for_config(config),
        )
    )


@app.command()
def rotate(
    node_id: str,
    config: Path = Path("configs/nodes.yaml"),
    server_type: str = "any",
    country: str | None = None,
) -> None:
    cfg = _load(config)
    kwargs: dict[str, Any] = {"compose_cwd": _compose_cwd_for_config(config)}
    if server_type != "any":
        kwargs["server_type"] = server_type
    if country is not None:
        kwargs["country"] = country
    try:
        typer.echo(rotate_node(cfg.manager.database_url, node_id, **kwargs))
    except TypeError:
        # Backward compatibility for mocked/custom rotate_node signatures
        typer.echo(rotate_node(cfg.manager.database_url, node_id, compose_cwd=_compose_cwd_for_config(config)))


@app.command("safe-start")
def safe_start(
    start: int = 1,
    end: int = 57,
    wait_timeout_seconds: int = 180,
    poll_seconds: int = 5,
    cooldown_seconds: int = 12,
    retries: int = 1,
    dry_run: bool = False,
    min_start_gap_seconds: int = 10,
    auth_retry_seconds: int = 30,
    max_auth_failures: int = 3,
    rotate_profiles: bool = True,
    prefer_pinned_profiles: bool = True,
    server_type: str = "any",
    country: str | None = None,
) -> None:
    result = start_safe_start_job(
        start=start,
        end=end,
        wait_timeout_seconds=wait_timeout_seconds,
        poll_seconds=poll_seconds,
        cooldown_seconds=cooldown_seconds,
        retries=retries,
        dry_run=dry_run,
        min_start_gap_seconds=min_start_gap_seconds,
        auth_retry_seconds=auth_retry_seconds,
        max_auth_failures=max_auth_failures,
        rotate_profiles=rotate_profiles,
        prefer_pinned_profiles=prefer_pinned_profiles,
        server_type=server_type,
        country=country,
    )
    typer.echo(result)


@app.command("safe-start-status")
def safe_start_status() -> None:
    typer.echo(read_safe_start_state())


@app.command()
def serve(config: Path = Path("configs/nodes.yaml")) -> None:
    cfg = _load(config)
    uvicorn.run(
        create_app(
            cfg.manager.database_url,
            compose_cwd=_compose_cwd_for_config(config),
            config_path=config,
        ),
        host=cfg.manager.bind_host,
        port=cfg.manager.bind_port,
    )
