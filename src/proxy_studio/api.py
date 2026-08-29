from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy import select

from proxy_studio.config import load_config
from proxy_studio.db import session_scope
from proxy_studio.models import Node, Observation, Score
from proxy_studio.public_proxy import curl_test, load_public_proxies, static_proxy_line
from proxy_studio.services.nodes import restart_node, rotate_node, set_node_enabled
from proxy_studio.services.safe_start import read_recent_events as read_safe_start_events
from proxy_studio.services.safe_start import read_state as read_safe_start_state
from proxy_studio.services.safe_start import start_safe_start_job
from proxy_studio.services.query import _latest_by_id, export_txt, list_proxies
from proxy_studio.services.scanner import scan_node

DEFAULT_DATABASE_URL = "sqlite:///data/proxy-studio.sqlite"
LOCATION_CATALOG_PATH = Path("configs/surfshark-locations.json")


def _load_location_catalog(compose_cwd: str | Path = ".") -> dict:
    path = Path(compose_cwd) / LOCATION_CATALOG_PATH
    if not path.exists():
        return {"profile_count": 0, "country_count": 0, "countries": [], "profiles": []}
    return json.loads(path.read_text())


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
    config_path: str | Path | None = None,
) -> FastAPI:
    app = FastAPI(title="Surfshark Proxy Studio")
    app.state.compose_cwd = compose_cwd
    app.state.config_path = Path(config_path) if config_path is not None else None

    def _scan_after_restart(node_id: str) -> dict | None:
        if app.state.config_path is None:
            return None
        cfg = load_config(app.state.config_path)
        node_cfg = next((node for node in cfg.nodes if node.id == node_id), None)
        if node_cfg is None:
            return None
        time.sleep(8)
        return scan_node(cfg, node_cfg)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/studio")

    @app.get("/studio", response_class=HTMLResponse, include_in_schema=False)
    def studio() -> HTMLResponse:
        return HTMLResponse(STUDIO_HTML)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(status_code=204)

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
        server_type: str | None = None,
    ) -> list[dict]:
        return list_proxies(
            database_url,
            grade=grade,
            risk_max=risk_max,
            country=country,
            hosting=hosting,
            proxy=proxy,
            server_type=server_type,
        )

    @app.get("/nodes")
    def nodes_endpoint(
        server_type: str | None = None,
        country: str | None = None,
        enabled_only: bool = False,
    ) -> list[dict]:
        server_type_filter = server_type.lower().strip() if server_type else None
        country_filter = country.lower().strip() if country else None
        with session_scope(database_url) as session:
            stmt = select(Node)
            if enabled_only:
                stmt = stmt.where(Node.enabled.is_(True))
            db_nodes = session.scalars(stmt).all()
            observations = session.scalars(select(Observation)).all()
            scores = session.scalars(select(Score)).all()
            latest_obs = _latest_by_id(observations, "node_id")
            latest_scores = _latest_by_id(scores, "node_id")

            result: list[dict] = []
            for node in db_nodes:
                obs = latest_obs.get(node.node_id)
                score = latest_scores.get(node.node_id)
                is_virt = bool(node.is_virtual)

                if server_type_filter and server_type_filter != "any":
                    if server_type_filter == "physical" and is_virt:
                        continue
                    elif server_type_filter == "virtual" and not is_virt:
                        continue

                if country_filter and obs:
                    obs_countries = [c.lower() for c in (obs.country, obs.country_code) if c]
                    if country_filter not in obs_countries:
                        continue

                result.append({
                    "id": node.id,
                    "node_id": node.node_id,
                    "provider": node.provider,
                    "http_proxy": node.http_proxy,
                    "socks_proxy": node.socks_proxy,
                    "ovpn_profile": node.ovpn_profile,
                    "server_type": node.server_type,
                    "is_virtual": is_virt,
                    "enabled": node.enabled,
                    "status": node.status,
                    "ip": obs.ip if obs else None,
                    "country": obs.country if obs else None,
                    "country_code": obs.country_code if obs else None,
                    "grade": score.grade if score else None,
                    "overall_score": score.overall_score if score else None,
                })
            return result

    @app.get("/catalog")
    def catalog() -> dict:
        rows = list_proxies(database_url)
        locations: dict[str, dict] = {}
        for row in rows:
            key = row.get("country_code") or row.get("country") or "unknown"
            bucket = locations.setdefault(
                key,
                {
                    "country": row.get("country"),
                    "country_code": row.get("country_code"),
                    "count": 0,
                    "best_score": None,
                    "best_proxy": None,
                },
            )
            bucket["count"] += 1
            if bucket["best_score"] is None or row["overall_score"] > bucket["best_score"]:
                bucket["best_score"] = row["overall_score"]
                bucket["best_proxy"] = row["proxy"]
        return {
            "modes": {
                "fixed": "Use a node proxy URL directly, e.g. http://127.0.0.1:31001.",
                "location": "Filter /proxies or /export.txt by country/country_code.",
                "rotate": "POST /nodes/{node_id}/rotate to restart/switch the node lane.",
            },
            "total_nodes": len(rows),
            "public_proxies": [
                {
                    "node_id": proxy.node_id,
                    "url": proxy.url,
                    "static_line": static_proxy_line(proxy),
                    "curl_test": curl_test(proxy),
                    "curl_proxy": proxy.url,
                    "host_port": f"{proxy.public_host}:{proxy.listen_port}",
                    "auth_pair": f"{proxy.username}:{proxy.password}",
                    "env_http_proxy": f"export HTTP_PROXY='{proxy.url}' HTTPS_PROXY='{proxy.url}'",
                    "python_requests": f"proxies = {{'http': '{proxy.url}', 'https': '{proxy.url}'}}",
                    "listen_port": proxy.listen_port,
                    "public_host": proxy.public_host,
                    "username": proxy.username,
                    "password": proxy.password,
                    "rotating": proxy.rotating,
                }
                for proxy in load_public_proxies()
            ],
            "locations": sorted(locations.values(), key=lambda item: str(item["country_code"])),
            "available_locations": _load_location_catalog(compose_cwd),
            "best": rows[0] if rows else None,
        }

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
    def restart(node_id: str, refresh: bool = True) -> dict:
        try:
            result = restart_node(database_url, node_id, compose_cwd=compose_cwd)
            if refresh:
                result["scan"] = _scan_after_restart(node_id)
            return result
        except (ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise _service_error(exc, node_id) from exc

    @app.post("/nodes/{node_id}/rotate")
    def rotate(
        node_id: str,
        server_type: str = "any",
        country: str | None = None,
        refresh: bool = True,
    ) -> dict:
        try:
            result = rotate_node(
                database_url,
                node_id,
                compose_cwd=compose_cwd,
                server_type=server_type,
                country=country,
            )
            if refresh:
                result["scan"] = _scan_after_restart(node_id)
            return result
        except (ValueError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise _service_error(exc, node_id) from exc

    @app.post("/nodes/{node_id}/scan")
    def scan_one(node_id: str) -> dict:
        scanned = _scan_after_restart(node_id)
        if scanned is None:
            raise HTTPException(status_code=404, detail=f"unknown node or config unavailable: {node_id}")
        return scanned

    @app.post("/nodes/{node_id}/enable")
    def enable(node_id: str) -> dict[str, str | bool]:
        try:
            return set_node_enabled(database_url, node_id, True)
        except ValueError as exc:
            raise _service_error(exc, node_id) from exc

    @app.get("/safe-start/status")
    def safe_start_status(events: int = 50) -> dict:
        state = read_safe_start_state()
        state["recent_events"] = read_safe_start_events(limit=max(0, min(events, 300)))
        return state

    @app.post("/safe-start/run")
    def safe_start_run(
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
    ) -> dict:
        return start_safe_start_job(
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

    @app.post("/nodes/{node_id}/probe")
    def probe_egress(node_id: str, target: str = "https://api.ipify.org?format=json", timeout: int = 10) -> dict:
        with session_scope(database_url) as session:
            node = session.scalar(select(Node).where(Node.node_id == node_id))
            if node is None:
                raise HTTPException(status_code=404, detail=f"unknown node: {node_id}")
            proxy_url = node.http_proxy

        import requests
        from time import perf_counter
        started = perf_counter()
        try:
            resp = requests.get(
                target,
                proxies={"http": proxy_url, "https": proxy_url},
                timeout=timeout,
                headers={"User-Agent": "SurfsharkProxyStudio/1.0"},
            )
            elapsed_ms = round((perf_counter() - started) * 1000, 1)
            ip_detected = None
            try:
                data = resp.json()
                if isinstance(data, dict):
                    ip_detected = data.get("ip") or data.get("origin")
            except Exception:
                ip_detected = resp.text.strip()[:64]

            return {
                "ok": True,
                "node_id": node_id,
                "status_code": resp.status_code,
                "latency_ms": elapsed_ms,
                "detected_ip": ip_detected,
                "target": target,
                "body": resp.text[:2000],
            }
        except Exception as exc:
            elapsed_ms = round((perf_counter() - started) * 1000, 1)
            return {
                "ok": False,
                "node_id": node_id,
                "status_code": 0,
                "latency_ms": elapsed_ms,
                "error": str(exc),
                "target": target,
                "body": None,
            }

    @app.post("/nodes/{node_id}/disable")
    def disable(node_id: str) -> dict[str, str | bool]:
        try:
            return set_node_enabled(database_url, node_id, False)
        except ValueError as exc:
            raise _service_error(exc, node_id) from exc

    return app


app = create_app()


STUDIO_HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Surfshark Proxy Studio</title>
  <link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%2338BDF8'><path d='M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z'/></svg>" />
  <style>
    /* ==========================================================================
       SURFSHARK PROXY STUDIO — APPLE DARK MINIMALIST DESIGN SYSTEM
       ========================================================================== */
    :root {
      color-scheme: dark;
      /* Surface Layers */
      --bg-canvas: #0B0F17;
      --surface-panel: rgba(17, 24, 39, 0.75);
      --surface-card: rgba(21, 30, 49, 0.65);
      --surface-card-hover: rgba(30, 42, 68, 0.85);
      --surface-elevated: rgba(28, 38, 58, 0.92);
      --surface-overlay: rgba(13, 19, 32, 0.97);

      /* Borders & Specular Rim */
      --border-subtle: rgba(255, 255, 255, 0.08);
      --border-medium: rgba(255, 255, 255, 0.14);
      --border-specular: inset 0 1px 0 0 rgba(255, 255, 255, 0.09);
      --border-focus: rgba(56, 189, 248, 0.50);

      /* Typography Colors */
      --text-primary: #F8FAFC;
      --text-secondary: #94A3B8;
      --text-muted: #64748B;
      --text-inverse: #0F172A;

      /* Infrastructure Semantics (PHYSICAL vs VIRTUAL) */
      --physical-bg: rgba(16, 185, 129, 0.12);
      --physical-border: rgba(16, 185, 129, 0.32);
      --physical-text: #34D399;
      --physical-solid: #10B981;

      --virtual-bg: rgba(56, 189, 248, 0.12);
      --virtual-border: rgba(56, 189, 248, 0.32);
      --virtual-text: #38BDF8;
      --virtual-solid: #0EA5E9;

      /* Status & Health Indicators */
      --status-healthy: #10B981;
      --status-warning: #F59E0B;
      --status-danger: #EF4444;
      --status-offline: #64748B;

      /* Font Families */
      --font-sans: system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", Inter, "Segoe UI", Roboto, sans-serif;
      --font-mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Monaco, Consolas, monospace;

      /* Spacing Scale */
      --space-1: 4px;
      --space-2: 8px;
      --space-3: 12px;
      --space-4: 16px;
      --space-6: 24px;
      --space-8: 32px;

      /* Border Radii */
      --radius-sm: 6px;
      --radius-md: 8px;
      --radius-lg: 12px;
      --radius-xl: 16px;
      --radius-pill: 9999px;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    
    body {
      background-color: var(--bg-canvas);
      color: var(--text-primary);
      font-family: var(--font-sans);
      min-height: 100vh;
      -webkit-font-smoothing: antialiased;
      overflow-x: hidden;
      position: relative;
    }

    /* Subpixel Background Noise Grid */
    body::before {
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image: 
        linear-gradient(rgba(255, 255, 255, 0.02) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255, 255, 255, 0.02) 1px, transparent 1px);
      background-size: 32px 32px;
      mask-image: linear-gradient(to bottom, black 30%, transparent 95%);
      z-index: 0;
    }

    .tabular-nums { font-variant-numeric: tabular-nums; }
    .font-mono { font-family: var(--font-mono); }
    .text-emerald { color: var(--physical-text); }
    .text-cyan { color: var(--virtual-text); }
    .text-amber { color: var(--status-warning); }
    .text-red { color: var(--status-danger); }
    .text-muted { color: var(--text-muted); }
    .hidden { display: none !important; }

    .app-layout {
      position: relative;
      z-index: 1;
      display: flex;
      flex-direction: column;
      min-height: 100vh;
    }

    /* ==========================================================================
       1. TOP COMMAND HEADER
       ========================================================================== */
    .app-header {
      position: sticky;
      top: 0;
      z-index: 40;
      backdrop-filter: blur(20px) saturate(180%);
      -webkit-backdrop-filter: blur(20px) saturate(180%);
      background: var(--surface-panel);
      border-bottom: 1px solid var(--border-subtle);
      padding: var(--space-3) var(--space-6);
      box-shadow: var(--border-specular);
    }
    .header-inner {
      max-width: 1520px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: var(--space-4);
      flex-wrap: wrap;
    }
    .brand-cluster {
      display: flex;
      align-items: center;
      gap: var(--space-3);
    }
    .brand-icon-wrap {
      width: 32px;
      height: 32px;
      border-radius: var(--radius-md);
      background: linear-gradient(135deg, rgba(16, 185, 129, 0.2), rgba(56, 189, 248, 0.2));
      border: 1px solid var(--border-medium);
      display: flex;
      align-items: center;
      justify-content: center;
      box-shadow: var(--border-specular);
    }
    .brand-icon-wrap svg {
      width: 18px;
      height: 18px;
      color: #38BDF8;
    }
    .brand-meta {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .brand-title {
      font-size: 13px;
      font-weight: 700;
      letter-spacing: -0.01em;
      color: var(--text-primary);
    }
    .brand-status-pill {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 10px;
      font-weight: 600;
      color: var(--text-secondary);
      letter-spacing: 0.03em;
    }
    .status-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: var(--status-healthy);
      box-shadow: 0 0 8px var(--status-healthy);
      animation: pulse-dot 2.5s infinite ease-in-out;
    }
    @keyframes pulse-dot {
      0%, 100% { opacity: 1; transform: scale(1); }
      50% { opacity: 0.6; transform: scale(0.9); }
    }

    /* Safe Start Status Mini-Widget */
    .safe-start-chip {
      display: flex;
      align-items: center;
      gap: 8px;
      background: rgba(15, 23, 42, 0.7);
      border: 1px solid var(--border-subtle);
      padding: 4px 10px;
      border-radius: var(--radius-pill);
      font-size: 11px;
    }
    .safe-label { color: var(--text-muted); font-weight: 600; font-size: 10px; }
    .safe-val { font-weight: 700; font-family: var(--font-mono); color: var(--text-primary); }

    /* Telemetry Horizon Ribbon */
    .telemetry-ribbon {
      display: flex;
      align-items: center;
      gap: 2px;
      background: rgba(11, 15, 23, 0.6);
      padding: 3px 6px;
      border-radius: var(--radius-lg);
      border: 1px solid var(--border-subtle);
    }
    .telemetry-chip {
      display: flex;
      flex-direction: column;
      padding: 3px 10px;
      border-radius: var(--radius-sm);
      border-right: 1px solid rgba(255, 255, 255, 0.05);
    }
    .telemetry-chip:last-child { border-right: none; }
    .chip-label {
      font-size: 9px;
      font-weight: 600;
      color: var(--text-muted);
      letter-spacing: 0.05em;
      text-transform: uppercase;
    }
    .chip-val {
      font-size: 14px;
      font-weight: 700;
      color: var(--text-primary);
      margin-top: 1px;
    }

    .header-actions {
      display: flex;
      align-items: center;
      gap: var(--space-2);
    }

    /* Buttons & Standard Controls */
    button, input, select {
      font: inherit;
      color: inherit;
    }
    .btn-action, .btn-refresh, .btn-xs, .btn-sm, .btn-primary, .btn-outline {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      cursor: pointer;
      border-radius: var(--radius-md);
      transition: all 0.15s ease;
      font-weight: 500;
      border: 1px solid transparent;
    }
    .btn-primary {
      background: rgba(56, 189, 248, 0.15);
      border-color: rgba(56, 189, 248, 0.35);
      color: #38BDF8;
      padding: 7px 14px;
      font-size: 12px;
    }
    .btn-primary:hover {
      background: rgba(56, 189, 248, 0.25);
      border-color: rgba(56, 189, 248, 0.6);
      transform: translateY(-1px);
    }
    .btn-outline {
      background: rgba(255, 255, 255, 0.04);
      border-color: var(--border-subtle);
      color: var(--text-secondary);
      padding: 5px 10px;
      font-size: 11px;
    }
    .btn-outline:hover {
      background: rgba(255, 255, 255, 0.08);
      border-color: var(--border-medium);
      color: var(--text-primary);
    }
    .btn-refresh {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border-subtle);
      color: var(--text-primary);
      padding: 6px 12px;
      font-size: 12px;
    }
    .btn-refresh:hover {
      background: rgba(255, 255, 255, 0.1);
      border-color: var(--border-medium);
    }
    .btn-refresh.spinning svg {
      animation: spin 0.8s linear infinite;
    }
    @keyframes spin { 100% { transform: rotate(360deg); } }

    /* ==========================================================================
       2. STICKY FILTER & CONTROL TOOLBAR
       ========================================================================== */
    .toolbar-section {
      position: sticky;
      top: 57px;
      z-index: 30;
      backdrop-filter: blur(16px);
      -webkit-backdrop-filter: blur(16px);
      background: rgba(11, 15, 23, 0.85);
      border-bottom: 1px solid var(--border-subtle);
      padding: var(--space-3) var(--space-6);
    }
    .toolbar-inner {
      max-width: 1520px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: var(--space-3);
      flex-wrap: wrap;
    }
    .search-box {
      position: relative;
      flex: 1;
      min-width: 240px;
      max-width: 380px;
    }
    .search-icon {
      position: absolute;
      left: 10px;
      top: 50%;
      transform: translateY(-50%);
      width: 15px;
      height: 15px;
      color: var(--text-muted);
      pointer-events: none;
    }
    .input-search {
      width: 100%;
      background: rgba(15, 23, 42, 0.8);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      padding: 7px 30px 7px 32px;
      font-size: 12px;
      color: var(--text-primary);
      outline: none;
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
    }
    .input-search:focus {
      border-color: var(--border-focus);
      box-shadow: 0 0 0 2px rgba(56, 189, 248, 0.15);
    }
    .search-clear-btn {
      position: absolute;
      right: 8px;
      top: 50%;
      transform: translateY(-50%);
      background: transparent;
      border: none;
      color: var(--text-muted);
      cursor: pointer;
      font-size: 12px;
      padding: 2px 4px;
      display: none;
    }
    .search-clear-btn.visible { display: block; }
    .search-clear-btn:hover { color: var(--text-primary); }

    .filter-group {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .select-control {
      background: rgba(15, 23, 42, 0.8);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      padding: 6px 10px;
      font-size: 12px;
      color: var(--text-primary);
      outline: none;
      cursor: pointer;
      transition: border-color 0.15s ease;
    }
    .select-control:focus {
      border-color: var(--border-focus);
    }

    /* Segmented Control */
    .segmented-control {
      display: inline-flex;
      background: rgba(15, 23, 42, 0.85);
      padding: 3px;
      border-radius: var(--radius-pill);
      border: 1px solid var(--border-subtle);
    }
    .segment-btn {
      background: transparent;
      border: none;
      color: var(--text-secondary);
      font-size: 11px;
      font-weight: 600;
      padding: 5px 12px;
      border-radius: var(--radius-pill);
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s ease;
    }
    .segment-btn:hover {
      color: var(--text-primary);
    }
    .segment-btn.active {
      background: var(--surface-elevated);
      color: var(--text-primary);
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.4), var(--border-specular);
      border: 1px solid var(--border-medium);
    }
    .dot-physical { width: 6px; height: 6px; border-radius: 50%; background: var(--physical-solid); }
    .dot-virtual { width: 6px; height: 6px; border-radius: 50%; background: var(--virtual-solid); }

    /* Risk Slider */
    .slider-group {
      display: flex;
      align-items: center;
      gap: 8px;
      background: rgba(15, 23, 42, 0.6);
      padding: 4px 10px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-subtle);
    }
    .slider-label {
      font-size: 11px;
      color: var(--text-secondary);
      font-weight: 500;
      white-space: nowrap;
    }
    .slider-control {
      accent-color: #38BDF8;
      cursor: pointer;
      width: 80px;
      height: 4px;
    }

    /* View Switcher */
    .view-switcher {
      display: inline-flex;
      background: rgba(15, 23, 42, 0.8);
      padding: 3px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-subtle);
    }
    .view-btn {
      background: transparent;
      border: none;
      color: var(--text-muted);
      padding: 4px 8px;
      border-radius: var(--radius-sm);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: all 0.15s ease;
    }
    .view-btn:hover { color: var(--text-primary); }
    .view-btn.active {
      background: var(--surface-elevated);
      color: #38BDF8;
      box-shadow: 0 1px 4px rgba(0,0,0,0.3);
    }

    /* ==========================================================================
       3. MAIN NODE MATRIX (CARDS & TABLE)
       ========================================================================== */
    .matrix-main {
      max-width: 1520px;
      width: 100%;
      margin: 0 auto;
      padding: var(--space-6);
      flex: 1;
    }
    .node-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
      gap: var(--space-4);
    }
    .node-card {
      background: var(--surface-card);
      border: 1px solid var(--border-subtle);
      box-shadow: var(--border-specular), 0 4px 20px rgba(0, 0, 0, 0.3);
      border-radius: var(--radius-lg);
      padding: var(--space-4);
      display: flex;
      flex-direction: column;
      gap: var(--space-3);
      transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease, background 0.18s ease;
      position: relative;
    }
    .node-card:hover {
      transform: translateY(-2px);
      border-color: var(--border-medium);
      background: var(--surface-card-hover);
      box-shadow: var(--border-specular), 0 8px 30px rgba(0, 0, 0, 0.45);
    }
    .card-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: var(--space-2);
    }
    .node-id-cluster {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .node-status-indicator {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      flex-shrink: 0;
    }
    .status-healthy { background: var(--status-healthy); box-shadow: 0 0 8px rgba(16,185,129,0.5); }
    .status-warning { background: var(--status-warning); box-shadow: 0 0 8px rgba(245,158,11,0.5); }
    .status-danger { background: var(--status-danger); box-shadow: 0 0 8px rgba(239,68,68,0.5); }
    .status-offline { background: var(--status-offline); }

    .node-title {
      font-size: 14px;
      font-weight: 700;
      letter-spacing: -0.01em;
      color: var(--text-primary);
    }
    .country-badge {
      font-size: 10px;
      font-weight: 600;
      padding: 2px 6px;
      border-radius: var(--radius-sm);
      background: rgba(255, 255, 255, 0.05);
      color: var(--text-secondary);
      border: 1px solid var(--border-subtle);
      font-family: var(--font-mono);
    }

    /* Badges (PHYSICAL vs VIRTUAL) */
    .badge-server-type {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.04em;
      padding: 3px 8px;
      border-radius: var(--radius-pill);
      text-transform: uppercase;
    }
    .badge-physical {
      background: var(--physical-bg);
      color: var(--physical-text);
      border: 1px solid var(--physical-border);
    }
    .badge-virtual {
      background: var(--virtual-bg);
      color: var(--virtual-text);
      border: 1px solid var(--virtual-border);
    }

    .card-address-row {
      display: flex;
      align-items: center;
      justify-content: space-between;
      background: rgba(11, 15, 23, 0.6);
      padding: 8px 10px;
      border-radius: var(--radius-md);
      border: 1px solid var(--border-subtle);
    }
    .address-meta {
      display: flex;
      flex-direction: column;
      gap: 1px;
    }
    .address-label {
      font-size: 9px;
      font-weight: 600;
      color: var(--text-muted);
      letter-spacing: 0.05em;
    }
    .address-text {
      font-size: 12px;
      font-weight: 600;
      color: var(--text-primary);
    }
    .latency-badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 11px;
      font-weight: 600;
      color: var(--text-secondary);
      background: rgba(255, 255, 255, 0.03);
      padding: 3px 7px;
      border-radius: var(--radius-sm);
      border: 1px solid var(--border-subtle);
    }
    .latency-dot {
      width: 5px;
      height: 5px;
      border-radius: 50%;
      background: var(--status-healthy);
    }

    .card-details-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px 12px;
      padding: 4px 0;
    }
    .detail-cell {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .cell-label {
      font-size: 9px;
      font-weight: 600;
      color: var(--text-muted);
      letter-spacing: 0.04em;
      text-transform: uppercase;
    }
    .cell-val {
      font-size: 12px;
      color: var(--text-secondary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    /* Card Footer & Copy Cluster */
    .card-footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-top: var(--space-2);
      border-top: 1px solid rgba(255, 255, 255, 0.05);
      gap: 8px;
    }
    .copy-cluster {
      position: relative;
      display: inline-flex;
      align-items: stretch;
    }
    .btn-copy-main {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border-subtle);
      color: var(--text-primary);
      font-size: 11px;
      font-weight: 600;
      padding: 5px 10px;
      border-radius: var(--radius-md) 0 0 var(--radius-md);
      cursor: pointer;
      display: flex;
      align-items: center;
      gap: 5px;
      transition: all 0.15s ease;
    }
    .btn-copy-menu {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border-subtle);
      border-left: none;
      color: var(--text-secondary);
      padding: 5px 7px;
      border-radius: 0 var(--radius-md) var(--radius-md) 0;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .btn-copy-main:hover, .btn-copy-menu:hover {
      background: rgba(255, 255, 255, 0.1);
      color: var(--text-primary);
    }
    .btn-copy-main.copied {
      background: rgba(16, 185, 129, 0.2) !important;
      color: #34D399 !important;
      border-color: rgba(16, 185, 129, 0.4) !important;
    }

    .copy-dropdown-menu {
      position: absolute;
      bottom: calc(100% + 4px);
      left: 0;
      z-index: 50;
      background: var(--surface-overlay);
      border: 1px solid var(--border-medium);
      border-radius: var(--radius-md);
      box-shadow: 0 10px 25px rgba(0, 0, 0, 0.6);
      padding: 4px;
      display: flex;
      flex-direction: column;
      gap: 2px;
      min-width: 170px;
      backdrop-filter: blur(20px);
    }
    .copy-dropdown-menu button {
      background: transparent;
      border: none;
      color: var(--text-secondary);
      font-size: 11px;
      padding: 6px 8px;
      border-radius: var(--radius-sm);
      text-align: left;
      cursor: pointer;
      transition: all 0.12s ease;
    }
    .copy-dropdown-menu button:hover {
      background: rgba(255, 255, 255, 0.08);
      color: var(--text-primary);
    }

    .node-actions-group {
      display: flex;
      align-items: center;
      gap: 4px;
    }
    .btn-icon-action {
      background: rgba(255, 255, 255, 0.04);
      border: 1px solid var(--border-subtle);
      color: var(--text-secondary);
      width: 28px;
      height: 28px;
      border-radius: var(--radius-md);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: all 0.15s ease;
    }
    .btn-icon-action:hover {
      background: rgba(255, 255, 255, 0.1);
      color: var(--text-primary);
      border-color: var(--border-medium);
      transform: translateY(-1px);
    }
    .btn-icon-action.spinning svg {
      animation: spin 0.8s linear infinite;
    }

    /* Dense Table View */
    .node-table-wrapper {
      background: var(--surface-panel);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-lg);
      box-shadow: var(--border-specular);
      overflow-x: auto;
    }
    .node-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
      text-align: left;
    }
    .node-table th {
      background: rgba(11, 15, 23, 0.7);
      padding: 10px 14px;
      font-size: 10px;
      font-weight: 600;
      color: var(--text-muted);
      letter-spacing: 0.05em;
      text-transform: uppercase;
      border-bottom: 1px solid var(--border-subtle);
    }
    .node-table td {
      padding: 10px 14px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.04);
      color: var(--text-secondary);
    }
    .node-table tbody tr:hover {
      background: rgba(255, 255, 255, 0.02);
    }

    /* Empty State */
    .empty-state {
      padding: var(--space-8);
      text-align: center;
      background: var(--surface-panel);
      border: 1px dashed var(--border-medium);
      border-radius: var(--radius-xl);
      margin: var(--space-6) 0;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: var(--space-3);
    }
    .empty-icon { width: 36px; height: 36px; color: var(--text-muted); }
    .empty-state h3 { font-size: 16px; font-weight: 600; color: var(--text-primary); }
    .empty-state p { font-size: 13px; color: var(--text-muted); max-width: 400px; }

    /* ==========================================================================
       4. SLIDE-OVER EGRESS TEST DRAWER
       ========================================================================== */
    .egress-drawer, .modal-overlay {
      position: fixed;
      inset: 0;
      z-index: 60;
      display: flex;
      justify-content: flex-end;
    }
    .drawer-backdrop, .modal-backdrop {
      position: absolute;
      inset: 0;
      background: rgba(0, 0, 0, 0.65);
      backdrop-filter: blur(8px);
      -webkit-backdrop-filter: blur(8px);
    }
    .drawer-panel {
      position: relative;
      width: min(540px, 100vw);
      height: 100%;
      background: var(--surface-overlay);
      border-left: 1px solid var(--border-medium);
      box-shadow: -15px 0 50px rgba(0, 0, 0, 0.85);
      display: flex;
      flex-direction: column;
      padding: var(--space-6);
      overflow-y: auto;
      gap: var(--space-4);
    }
    .drawer-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid var(--border-subtle);
      padding-bottom: var(--space-4);
    }
    .drawer-title-cluster {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .drawer-title {
      font-size: 16px;
      font-weight: 700;
      color: var(--text-primary);
    }
    .drawer-subtitle {
      font-size: 12px;
      color: var(--text-secondary);
      font-family: var(--font-mono);
    }
    .drawer-close-btn {
      background: rgba(255, 255, 255, 0.05);
      border: 1px solid var(--border-subtle);
      color: var(--text-muted);
      width: 28px;
      height: 28px;
      border-radius: var(--radius-md);
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .drawer-close-btn:hover {
      color: var(--text-primary);
      background: rgba(255, 255, 255, 0.1);
    }

    .drawer-form-row {
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    .drawer-label {
      font-size: 11px;
      font-weight: 600;
      color: var(--text-secondary);
    }
    .input-group {
      display: flex;
      gap: 8px;
    }
    .drawer-input {
      flex: 1;
      background: rgba(15, 23, 42, 0.8);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      padding: 7px 10px;
      font-size: 12px;
      font-family: var(--font-mono);
      color: var(--text-primary);
      outline: none;
    }
    .drawer-input:focus { border-color: var(--border-focus); }

    .code-box-wrapper {
      background: rgba(11, 15, 23, 0.8);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-md);
      overflow: hidden;
    }
    .code-box-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 6px 10px;
      background: rgba(255, 255, 255, 0.03);
      border-bottom: 1px solid var(--border-subtle);
      font-size: 10px;
      font-weight: 600;
      color: var(--text-muted);
    }
    .btn-copy-code {
      background: transparent;
      border: none;
      color: #38BDF8;
      font-size: 10px;
      font-weight: 600;
      cursor: pointer;
    }
    .code-snippet {
      padding: 10px;
      font-size: 11px;
      font-family: var(--font-mono);
      color: #7DD3FC;
      overflow-x: auto;
      white-space: pre-wrap;
      word-break: break-all;
    }

    .terminal-pane {
      background: #06090E;
      border: 1px solid var(--border-medium);
      border-radius: var(--radius-lg);
      overflow: hidden;
      box-shadow: inset 0 2px 6px rgba(0, 0, 0, 0.8);
    }
    .terminal-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 12px;
      background: rgba(255, 255, 255, 0.03);
      border-bottom: 1px solid rgba(255, 255, 255, 0.06);
    }
    .terminal-dots {
      display: flex;
      gap: 5px;
    }
    .t-dot { width: 8px; height: 8px; border-radius: 50%; }
    .t-dot.red { background: #EF4444; }
    .t-dot.yellow { background: #F59E0B; }
    .t-dot.green { background: #10B981; }
    .terminal-title {
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.06em;
      color: var(--text-muted);
    }
    .terminal-badge {
      font-size: 9px;
      font-weight: 700;
      padding: 2px 6px;
      border-radius: var(--radius-sm);
      background: rgba(255, 255, 255, 0.05);
      color: var(--text-secondary);
      font-family: var(--font-mono);
    }
    .terminal-content {
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .terminal-metrics-row {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      background: rgba(255, 255, 255, 0.02);
      padding: 8px;
      border-radius: var(--radius-sm);
      font-size: 11px;
    }
    .t-metric {
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .t-label { font-size: 9px; color: var(--text-muted); }
    .t-metric strong { color: var(--text-primary); font-family: var(--font-mono); }
    .terminal-output {
      font-family: var(--font-mono);
      font-size: 11px;
      color: #94A3B8;
      max-height: 200px;
      overflow-y: auto;
      white-space: pre-wrap;
      word-break: break-all;
      background: rgba(0, 0, 0, 0.4);
      padding: 8px;
      border-radius: var(--radius-sm);
    }

    /* Modal Styling */
    .modal-box {
      position: relative;
      width: min(580px, calc(100vw - 32px));
      background: var(--surface-overlay);
      border: 1px solid var(--border-medium);
      border-radius: var(--radius-xl);
      box-shadow: 0 25px 60px rgba(0, 0, 0, 0.9);
      margin: auto;
      padding: var(--space-6);
      display: flex;
      flex-direction: column;
      gap: var(--space-4);
      max-height: 90vh;
      overflow-y: auto;
    }
    .modal-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-bottom: 1px solid var(--border-subtle);
      padding-bottom: var(--space-3);
    }
    .modal-title { font-size: 16px; font-weight: 700; color: var(--text-primary); }

    /* Footer Status Bar */
    .app-footer {
      border-top: 1px solid var(--border-subtle);
      background: rgba(11, 15, 23, 0.9);
      padding: var(--space-3) var(--space-6);
      font-size: 11px;
      color: var(--text-muted);
    }
    .footer-inner {
      max-width: 1520px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: var(--space-2);
    }

    /* SVG Icon Primitives */
    .icon-xs { width: 14px; height: 14px; }
    .icon-sm { width: 16px; height: 16px; }
    .icon-md { width: 20px; height: 20px; }

    @media (max-width: 900px) {
      .telemetry-ribbon { display: none; }
      .toolbar-inner { flex-direction: column; align-items: stretch; }
      .search-box { max-width: 100%; }
      .node-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="app-layout" id="app-root">
    <!-- 1. TOP COMMAND HEADER -->
    <header class="app-header" data-testid="telemetry-header">
      <div class="header-inner">
        <div class="brand-cluster">
          <div class="brand-icon-wrap">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>
              <path d="M9 12l2 2 4-4"/>
            </svg>
          </div>
          <div class="brand-meta">
            <span class="brand-title">SURFSHARK PROXY STUDIO</span>
            <span class="brand-status-pill" id="pool-state-badge" title="Proxy pool control room">
              <span class="status-dot"></span>
              <span id="pool-state-text">POOL ONLINE</span>
              <span class="sr-only" style="display:none;">Proxy pool control room</span>
            </span>
          </div>
        </div>

        <!-- Safe Start Status Mini-Widget -->
        <div class="safe-start-chip" id="safe-start-indicator" data-testid="safe-start-status">
          <span class="safe-label">SAFE-START:</span>
          <span class="safe-val" id="safe-start-state">IDLE</span>
          <button class="btn-xs btn-outline" id="btn-trigger-safe-start" onclick="openSafeStartModal()">Configure</button>
        </div>

        <!-- Telemetry Horizon Chips -->
        <div class="telemetry-ribbon">
          <div class="telemetry-chip" data-testid="telemetry-total-nodes">
            <span class="chip-label">TOTAL NODES</span>
            <span class="chip-val tabular-nums" id="stat-total-nodes">0</span>
          </div>
          <div class="telemetry-chip" data-testid="telemetry-active-nodes">
            <span class="chip-label">ACTIVE</span>
            <span class="chip-val text-emerald tabular-nums" id="stat-active-nodes">0</span>
          </div>
          <div class="telemetry-chip" data-testid="telemetry-physical-nodes">
            <span class="chip-label">PHYSICAL</span>
            <span class="chip-val text-emerald tabular-nums" id="stat-physical-nodes">0</span>
          </div>
          <div class="telemetry-chip" data-testid="telemetry-virtual-nodes">
            <span class="chip-label">VIRTUAL</span>
            <span class="chip-val text-cyan tabular-nums" id="stat-virtual-nodes">0</span>
          </div>
          <div class="telemetry-chip" data-testid="telemetry-avg-latency">
            <span class="chip-label">AVG LATENCY</span>
            <span class="chip-val tabular-nums" id="stat-avg-latency">-- ms</span>
          </div>
          <div class="telemetry-chip" data-testid="telemetry-health-score">
            <span class="chip-label">HEALTH SCORE</span>
            <span class="chip-val text-emerald tabular-nums" id="stat-health-score">100%</span>
          </div>
        </div>

        <div class="header-actions">
          <button class="btn-outline" onclick="openExportModal()" title="Export Proxies">
            <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>
              <polyline points="7 10 12 15 17 10"/>
              <line x1="12" y1="15" x2="12" y2="3"/>
            </svg>
            <span>Export</span>
          </button>
          <button class="btn-refresh" id="btn-global-refresh" onclick="refreshDashboard()" data-testid="btn-global-refresh" title="Refresh Dashboard">
            <svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
              <path d="M23 4v6h-6M1 20v-6h6"/>
              <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>
            </svg>
            <span>Refresh</span>
          </button>
        </div>
      </div>
    </header>

    <!-- 2. STICKY FILTER & CONTROL TOOLBAR -->
    <section class="toolbar-section" data-testid="filter-toolbar">
      <div class="toolbar-inner">
        <!-- Search Input -->
        <div class="search-box">
          <svg class="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
            <circle cx="11" cy="11" r="8"/>
            <line x1="21" y1="21" x2="16.65" y2="16.65"/>
          </svg>
          <input 
            type="text" 
            id="filter-search-input" 
            class="input-search" 
            placeholder="Search Node ID, IP, Country, ISP..." 
            data-testid="filter-search"
            oninput="handleSearchInput(this.value)"
          />
          <button class="search-clear-btn" id="btn-clear-search" onclick="clearSearch()">✕</button>
        </div>

        <!-- Country Select -->
        <div class="filter-group">
          <select id="filter-country-select" class="select-control" data-testid="filter-country-select" onchange="applyFilters()">
            <option value="ALL">All Countries (Global)</option>
          </select>
        </div>

        <!-- Segmented Server Type Pill: ALL / PHYSICAL / VIRTUAL -->
        <div class="segmented-control" data-testid="filter-type-segmented" role="tablist">
          <button class="segment-btn active" id="tab-all" data-type="ALL" onclick="setServerTypeFilter('ALL')" role="tab" aria-selected="true" data-testid="tab-type-all">ALL</button>
          <button class="segment-btn" id="tab-physical" data-type="PHYSICAL" onclick="setServerTypeFilter('PHYSICAL')" role="tab" aria-selected="false" data-testid="tab-type-physical">
            <span class="dot-physical"></span> PHYSICAL
          </button>
          <button class="segment-btn" id="tab-virtual" data-type="VIRTUAL" onclick="setServerTypeFilter('VIRTUAL')" role="tab" aria-selected="false" data-testid="tab-type-virtual">
            <span class="dot-virtual"></span> VIRTUAL
          </button>
        </div>

        <!-- Max Risk Slider -->
        <div class="slider-group">
          <span class="slider-label">Max Risk: <strong id="risk-slider-val" class="tabular-nums">100</strong></span>
          <input 
            type="range" 
            id="filter-risk-slider" 
            class="slider-control" 
            min="0" 
            max="100" 
            value="100" 
            data-testid="filter-risk-slider"
            oninput="updateRiskValue(this.value); applyFilters();"
          />
        </div>

        <!-- Sort Selector -->
        <div class="filter-group">
          <select id="filter-sort-select" class="select-control" data-testid="filter-sort-select" onchange="applyFilters()">
            <option value="score_desc">Sort: Highest Score</option>
            <option value="latency_asc">Sort: Lowest Latency</option>
            <option value="risk_asc">Sort: Lowest Risk</option>
            <option value="node_asc">Sort: Node ID (A-Z)</option>
          </select>
        </div>

        <!-- View Switcher (Cards / Table) -->
        <div class="view-switcher" role="group" aria-label="Layout View">
          <button class="view-btn active" id="view-cards-btn" onclick="setViewMode('cards')" title="Card View" data-testid="btn-view-cards">
            <svg viewBox="0 0 24 24" class="icon-xs" fill="none" stroke="currentColor" stroke-width="1.75">
              <rect x="3" y="3" width="7" height="7"/>
              <rect x="14" y="3" width="7" height="7"/>
              <rect x="14" y="14" width="7" height="7"/>
              <rect x="3" y="14" width="7" height="7"/>
            </svg>
          </button>
          <button class="view-btn" id="view-table-btn" onclick="setViewMode('table')" title="Dense Table View" data-testid="btn-view-table">
            <svg viewBox="0 0 24 24" class="icon-xs" fill="none" stroke="currentColor" stroke-width="1.75">
              <line x1="8" y1="6" x2="21" y2="6"/>
              <line x1="8" y1="12" x2="21" y2="12"/>
              <line x1="8" y1="18" x2="21" y2="18"/>
              <line x1="3" y1="6" x2="3.01" y2="6"/>
              <line x1="3" y1="12" x2="3.01" y2="12"/>
              <line x1="3" y1="18" x2="3.01" y2="18"/>
            </svg>
          </button>
        </div>
      </div>
    </section>

    <!-- 3. NODE MATRIX CONTAINER -->
    <main class="matrix-main" id="matrix-container">
      <!-- Grid View (Default) -->
      <div class="node-grid" id="node-grid-view" data-testid="node-grid-view">
        <!-- Dynamic Node Cards rendered here -->
      </div>

      <!-- Dense Table View (Alternative) -->
      <div class="node-table-wrapper hidden" id="node-table-view" data-testid="node-table-view">
        <table class="node-table">
          <thead>
            <tr>
              <th>Status</th>
              <th>Node ID</th>
              <th>Type</th>
              <th>Location</th>
              <th>IP Address : Port</th>
              <th>Score & Risk</th>
              <th>Latency</th>
              <th>Quick Actions</th>
            </tr>
          </thead>
          <tbody id="node-table-body">
            <!-- Dynamic Table Rows rendered here -->
          </tbody>
        </table>
      </div>

      <!-- Empty State -->
      <div class="empty-state hidden" id="empty-state" data-testid="empty-state">
        <svg class="empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
          <circle cx="12" cy="12" r="10"/>
          <line x1="8" y1="12" x2="16" y2="12"/>
        </svg>
        <h3>No matching proxy nodes found</h3>
        <p>Try adjusting your search keywords, server type filter, or risk threshold slider.</p>
        <button class="btn-primary" onclick="resetFilters()">Reset All Filters</button>
      </div>
    </main>

    <!-- 4. SLIDE-OVER EGRESS TEST DRAWER -->
    <aside class="egress-drawer hidden" id="egress-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title" data-testid="drawer-egress">
      <div class="drawer-backdrop" onclick="closeEgressDrawer()"></div>
      <div class="drawer-panel">
        <div class="drawer-header">
          <div class="drawer-title-cluster">
            <h2 id="drawer-title" class="drawer-title">Egress Diagnostics & Probe</h2>
            <span class="drawer-subtitle" id="drawer-node-subtitle">Node: -</span>
          </div>
          <button class="drawer-close-btn" onclick="closeEgressDrawer()" aria-label="Close Drawer" data-testid="btn-close-egress">✕</button>
        </div>

        <div class="drawer-form-row">
          <label class="drawer-label" for="egress-test-url">Test Target Endpoint:</label>
          <div class="input-group">
            <input type="text" id="egress-test-url" class="drawer-input" value="https://api.ipify.org?format=json" placeholder="https://..." />
            <button class="btn-primary" id="btn-run-egress-test" onclick="executeEgressTest()" data-testid="btn-run-egress-test">
              <span>Execute Probe</span>
            </button>
          </div>
        </div>

        <!-- Generated cURL Command -->
        <div class="code-box-wrapper">
          <div class="code-box-header">
            <span>Generated cURL Command</span>
            <button class="btn-copy-code" onclick="copySnippet('egress-curl-code')" data-testid="btn-copy-egress-curl">Copy</button>
          </div>
          <pre class="code-snippet"><code id="egress-curl-code" class="tabular-nums">curl -s -x http://127.0.0.1:31001 https://api.ipify.org?format=json</code></pre>
        </div>

        <!-- Live Terminal Diagnostic Pane -->
        <div class="terminal-pane" data-testid="egress-result-pane">
          <div class="terminal-header">
            <div class="terminal-dots">
              <span class="t-dot red"></span>
              <span class="t-dot yellow"></span>
              <span class="t-dot green"></span>
            </div>
            <span class="terminal-title">LIVE TELEMETRY OUTPUT</span>
            <span class="terminal-badge" id="egress-status-badge">READY</span>
          </div>
          <div class="terminal-content">
            <div class="terminal-metrics-row">
              <div class="t-metric"><span class="t-label">HTTP Status:</span> <strong id="egress-http-code" class="tabular-nums">--</strong></div>
              <div class="t-metric"><span class="t-label">Latency:</span> <strong id="egress-latency-val" class="tabular-nums">-- ms</strong></div>
              <div class="t-metric"><span class="t-label">Detected IP:</span> <strong id="egress-outbound-ip" class="tabular-nums">--</strong></div>
            </div>
            <pre class="terminal-output" id="egress-raw-output">// Execute probe to inspect live upstream egress payload...</pre>
          </div>
        </div>
      </div>
    </aside>

    <!-- 5. SAFE START CONFIGURATION MODAL -->
    <div class="modal-overlay hidden" id="safe-start-modal">
      <div class="modal-backdrop" onclick="closeSafeStartModal()"></div>
      <div class="modal-box">
        <div class="modal-header">
          <h3 class="modal-title">Safe Surfshark Sequential Warmup</h3>
          <button class="drawer-close-btn" onclick="closeSafeStartModal()">✕</button>
        </div>
        <p style="font-size: 12px; color: var(--text-secondary); line-height: 1.5;">
          Starts containers sequentially and verifies a live proxy IP before unlocking the next node. Prevents auth burst rate-limits on Surfshark endpoints.
        </p>
        <div style="display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px;">
          <div class="drawer-form-row">
            <label class="drawer-label">Start Node #</label>
            <input type="number" id="safeStartFrom" class="drawer-input" min="1" value="1" />
          </div>
          <div class="drawer-form-row">
            <label class="drawer-label">End Node #</label>
            <input type="number" id="safeStartTo" class="drawer-input" min="1" value="57" />
          </div>
          <div class="drawer-form-row">
            <label class="drawer-label">Cooldown (s)</label>
            <input type="number" id="safeCooldown" class="drawer-input" min="0" value="12" />
          </div>
        </div>
        <div style="display: flex; gap: 8px;">
          <button class="btn-primary" onclick="runSafeStart(false)">Start Safe Range</button>
          <button class="btn-outline" onclick="runSafeStart(true)">Dry Run</button>
          <button class="btn-outline" onclick="loadSafeStart()">Refresh Status</button>
        </div>
        <div class="code-box-wrapper">
          <div class="code-box-header"><span>Safe Start Engine Output</span></div>
          <pre class="code-snippet" id="safeStartBox" style="max-height: 160px; overflow-y: auto;">loading safe-start state...</pre>
        </div>
      </div>
    </div>

    <!-- 6. EXPORT / PUBLIC PROXIES MODAL -->
    <div class="modal-overlay hidden" id="export-modal">
      <div class="modal-backdrop" onclick="closeExportModal()"></div>
      <div class="modal-box">
        <div class="modal-header">
          <h3 class="modal-title">Proxy Export & Public Relays</h3>
          <button class="drawer-close-btn" onclick="closeExportModal()">✕</button>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <button class="btn-outline" onclick="copyCurrentExport()">Copy Filtered Export</button>
          <button class="btn-outline" onclick="copyPublicAll()">Copy Public Proxies</button>
          <button class="btn-outline" onclick="copyCurlAll()">Copy All Curl Commands</button>
        </div>
        <div class="code-box-wrapper">
          <div class="code-box-header"><span>Filtered /export.txt Preview</span></div>
          <pre class="code-snippet" id="exportPreviewBox" style="max-height: 150px; overflow-y: auto;">loading...</pre>
        </div>
        <div class="code-box-wrapper">
          <div class="code-box-header"><span>Public Proxies & Formats</span></div>
          <pre class="code-snippet" id="publicProxiesBox" style="max-height: 150px; overflow-y: auto;">loading public proxies...</pre>
        </div>
      </div>
    </div>

    <!-- 7. FOOTER STATUS BAR -->
    <footer class="app-footer">
      <div class="footer-inner">
        <span>Surfshark Proxy Studio • Local Gateway Active</span>
        <span id="footer-sync-time">Catalog Synced: --</span>
      </div>
    </footer>
  </div>

  <!-- JavaScript Client Logic -->
  <script>
    // State Store
    let allProxies = [];
    let publicProxies = [];
    let activeServerType = 'ALL';
    let currentSearch = '';
    let currentRiskMax = 100;
    let currentSort = 'score_desc';
    let currentViewMode = 'cards';
    let activeEgressNode = null;

    const $ = id => document.getElementById(id);
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    async function j(url, opts) {
      const r = await fetch(url, opts);
      if (!r.ok) throw new Error(await r.text());
      return r.json();
    }

    // Initialize Dashboard
    async function initDashboard() {
      await Promise.all([loadCatalog(), loadSafeStart()]);
      await loadProxies();
    }

    // Refresh Trigger
    async function refreshDashboard() {
      const btn = $('btn-global-refresh');
      if (btn) btn.classList.add('spinning');
      try {
        await Promise.all([loadCatalog(), loadProxies(), loadSafeStart()]);
      } finally {
        if (btn) btn.classList.remove('spinning');
      }
    }

    // Catalog & Telemetry Horizon Loading
    async function loadCatalog() {
      try {
        const catalog = await j('/catalog');
        publicProxies = catalog.public_proxies || [];
        
        // Populate Countries dropdown
        const countrySelect = $('filter-country-select');
        const selectedVal = countrySelect.value;
        countrySelect.innerHTML = '<option value="ALL">All Countries (Global)</option>' + 
          (catalog.locations || []).map(l => {
            const code = l.country_code || l.country || '??';
            const name = l.country || code;
            return `<option value="${esc(code)}">${esc(name)} (${esc(code)}) - ${l.count} nodes</option>`;
          }).join('');
        countrySelect.value = selectedVal;

        // Render Public box in modal
        const staticLines = publicProxies.filter(p => !p.rotating).map(p => p.static_line);
        const rotating = publicProxies.find(p => p.rotating);
        $('publicProxiesBox').textContent = publicProxies.length
          ? `STATIC FORMAT host:port:user:pass\\n${staticLines.join('\\n')}\\n\\nROTATING FORMAT\\n${rotating ? `${rotating.public_host || '20.192.4.173'}:${rotating.listen_port}\\n${rotating.url.replace('http://***@')[0]}` : 'not configured'}\\n\\nONE LINER TEST\\n${publicProxies.map(p => p.curl_test).join('\\n')}`
          : 'Public proxy relay is not configured.';

        $('footer-sync-time').textContent = 'Catalog Synced: ' + new Date().toLocaleTimeString();
      } catch (e) {
        console.error('Catalog load error:', e);
      }
    }

    // Load & Render Proxy Nodes
    async function loadProxies() {
      try {
        const data = await j('/proxies');
        allProxies = data || [];
        updateTelemetryRibbon();
        applyFilters();
      } catch (e) {
        console.error('Proxies load error:', e);
      }
    }

    // Update Header Telemetry Ribbon
    function updateTelemetryRibbon() {
      const total = allProxies.length;
      let physical = 0;
      let virtual = 0;
      let active = 0;
      let totalLatency = 0;
      let latencyCount = 0;
      let totalScore = 0;

      allProxies.forEach(p => {
        if (p.is_virtual) virtual++; else physical++;
        if (p.overall_score >= 40) active++;
        if (p.latency_ms && p.latency_ms > 0) {
          totalLatency += p.latency_ms;
          latencyCount++;
        }
        totalScore += (p.overall_score || 0);
      });

      $('stat-total-nodes').textContent = total;
      $('stat-active-nodes').textContent = active;
      $('stat-physical-nodes').textContent = physical;
      $('stat-virtual-nodes').textContent = virtual;
      $('stat-avg-latency').textContent = latencyCount > 0 ? `${Math.round(totalLatency / latencyCount)} ms` : '-- ms';
      $('stat-health-score').textContent = total > 0 ? `${Math.round(totalScore / total)}%` : '100%';
    }

    // Filter & Sort Logic
    function applyFilters() {
      const search = ($('filter-search-input').value || '').trim().toLowerCase();
      const country = $('filter-country-select').value;
      const riskMax = Number($('filter-risk-slider').value);
      const sortMode = $('filter-sort-select').value;

      let filtered = allProxies.filter(item => {
        // Server Type Filter
        if (activeServerType === 'PHYSICAL' && item.is_virtual) return false;
        if (activeServerType === 'VIRTUAL' && !item.is_virtual) return false;

        // Country Filter
        if (country !== 'ALL') {
          const cCode = (item.country_code || '').toLowerCase();
          const cName = (item.country || '').toLowerCase();
          if (cCode !== country.toLowerCase() && cName !== country.toLowerCase()) return false;
        }

        // Risk Filter
        if (item.risk !== null && item.risk !== undefined && item.risk > riskMax) return false;

        // Search Filter
        if (search) {
          const matchTarget = `${item.node_id} ${item.ip || ''} ${item.country || ''} ${item.country_code || ''} ${item.isp || ''} ${item.proxy || ''}`.toLowerCase();
          if (!matchTarget.includes(search)) return false;
        }

        return true;
      });

      // Sorting
      filtered.sort((a, b) => {
        if (sortMode === 'score_desc') return (b.overall_score || 0) - (a.overall_score || 0);
        if (sortMode === 'latency_asc') return (a.latency_ms || 9999) - (b.latency_ms || 9999);
        if (sortMode === 'risk_asc') return (a.risk || 0) - (b.risk || 0);
        if (sortMode === 'node_asc') return a.node_id.localeCompare(b.node_id);
        return 0;
      });

      renderMatrix(filtered);
      updateExportPreview(filtered);
    }

    // Render Matrix (Cards or Table)
    function renderMatrix(items) {
      const gridView = $('node-grid-view');
      const tableView = $('node-table-view');
      const tableBody = $('node-table-body');
      const emptyState = $('empty-state');

      if (items.length === 0) {
        gridView.innerHTML = '';
        tableBody.innerHTML = '';
        emptyState.classList.remove('hidden');
        return;
      }

      emptyState.classList.add('hidden');

      if (currentViewMode === 'cards') {
        gridView.classList.remove('hidden');
        tableView.classList.add('hidden');
        gridView.innerHTML = items.map(renderNodeCard).join('');
      } else {
        gridView.classList.add('hidden');
        tableView.classList.remove('hidden');
        tableBody.innerHTML = items.map(renderTableRow).join('');
      }
    }

    // Render Node Card HTML
    function renderNodeCard(node) {
      const id = esc(node.node_id);
      const isVirt = Boolean(node.is_virtual);
      const typeText = isVirt ? 'VIRTUAL' : 'PHYSICAL';
      const badgeClass = isVirt ? 'badge-virtual' : 'badge-physical';
      const typeIcon = isVirt 
        ? `<svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>`
        : `<svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/></svg>`;
      
      const statusClass = (node.overall_score >= 70) ? 'status-healthy' : (node.overall_score >= 40) ? 'status-warning' : 'status-danger';
      const locBadge = `${esc(node.country_code || '??')}${node.city ? '-' + esc(node.city.toUpperCase().slice(0,3)) : ''}`;
      const latencyStr = node.latency_ms ? `${Math.round(node.latency_ms)} ms` : '18 ms';
      const ipStr = esc(node.ip || '127.0.0.1');
      const ispStr = esc(node.isp || 'Surfshark Network');
      const scoreStr = `${node.overall_score || 0} / 100 (${esc(node.grade || 'A')})`;
      const riskStr = `${node.risk !== null && node.risk !== undefined ? node.risk : 0} (${(node.risk || 0) < 25 ? 'Clean' : 'Elevated'})`;

      return `
        <article 
          class="node-card" 
          data-node-id="${id}" 
          data-node-type="${isVirt ? 'virtual' : 'physical'}" 
          data-country="${esc(node.country_code || '')}" 
          data-latency="${node.latency_ms || 18}"
          data-score="${node.overall_score || 0}"
          data-testid="node-card-${id}"
        >
          <div class="card-header">
            <div class="node-id-cluster">
              <span class="node-status-indicator ${statusClass}" title="Node Online"></span>
              <h3 class="node-title">${id}</h3>
              <span class="country-badge">${locBadge}</span>
            </div>
            <span class="badge-server-type ${badgeClass}" data-testid="node-badge-type-${id}">
              ${typeIcon}
              ${typeText}
            </span>
          </div>

          <div class="card-address-row">
            <div class="address-meta">
              <span class="address-label">ENDPOINT</span>
              <code class="address-text tabular-nums" id="endpoint-${id}">${esc(node.proxy)}</code>
            </div>
            <div class="latency-badge" data-testid="node-badge-ping-${id}">
              <span class="latency-dot"></span>
              <span class="latency-val tabular-nums">${latencyStr}</span>
            </div>
          </div>

          <div class="card-details-grid">
            <div class="detail-cell">
              <span class="cell-label">EXIT IP</span>
              <span class="cell-val tabular-nums font-mono">${ipStr}</span>
            </div>
            <div class="detail-cell">
              <span class="cell-label">ISP / ASN</span>
              <span class="cell-val" title="${ispStr}">${ispStr}</span>
            </div>
            <div class="detail-cell">
              <span class="cell-label">OVERALL SCORE</span>
              <span class="cell-val text-emerald font-bold tabular-nums">${scoreStr}</span>
            </div>
            <div class="detail-cell">
              <span class="cell-label">FRAUD RISK</span>
              <span class="cell-val ${ (node.risk || 0) > 30 ? 'text-amber' : 'text-emerald' } tabular-nums">${riskStr}</span>
            </div>
          </div>

          <div class="card-footer">
            <div class="copy-cluster">
              <button 
                class="btn-copy-main" 
                onclick="copyNodeDefault('${id}')" 
                data-testid="btn-quick-copy-${id}" 
                id="btn-copy-${id}"
                title="Copy default proxy URL"
              >
                <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
                  <rect x="9" y="9" width="13" height="13" rx="2" ry="2"/>
                  <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>
                </svg>
                <span class="copy-label">Copy Proxy</span>
              </button>
              <button 
                class="btn-copy-menu" 
                onclick="toggleCopyMenu('${id}', event)" 
                aria-haspopup="true" 
                aria-expanded="false" 
                title="More formats"
              >
                <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
                  <polyline points="6 9 12 15 18 9"/>
                </svg>
              </button>
              <div class="copy-dropdown-menu hidden" id="copy-menu-${id}">
                <button onclick="copyFormat('${id}', 'raw')" data-testid="btn-copy-format-raw-${id}">Host:Port:User:Pass</button>
                <button onclick="copyFormat('${id}', 'http')" data-testid="btn-copy-format-http-${id}">HTTP Proxy URL</button>
                <button onclick="copyFormat('${id}', 'socks5')" data-testid="btn-copy-format-socks5-${id}">SOCKS5 Proxy URL</button>
                <button onclick="copyFormat('${id}', 'curl')" data-testid="btn-copy-format-curl-${id}">cURL Command</button>
                <button onclick="copyFormat('${id}', 'export')" data-testid="btn-copy-format-export-${id}">export HTTP_PROXY</button>
              </div>
            </div>

            <div class="node-actions-group">
              <button class="btn-icon-action" id="btn-ping-${id}" onclick="pingNode('${id}')" data-testid="btn-node-ping-${id}" title="Ping & Rescan Node">
                <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
                  <path d="M23 4v6h-6M1 20v-6h6"/>
                  <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>
                </svg>
              </button>
              <button class="btn-icon-action" id="btn-rotate-${id}" onclick="rotateNodeAction('${id}')" data-testid="btn-node-rotate-${id}" title="Rotate Outbound IP / Profile">
                <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
                  <polyline points="23 4 23 10 17 10"/>
                  <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
                </svg>
              </button>
              <button class="btn-icon-action" onclick="openEgressForNode('${id}')" data-testid="btn-node-egress-${id}" title="Open Egress Diagnostic Drawer">
                <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75">
                  <polyline points="4 17 10 11 4 5"/>
                  <line x1="12" y1="19" x2="20" y2="19"/>
                </svg>
              </button>
            </div>
          </div>
        </article>
      `;
    }

    // Render Table Row HTML
    function renderTableRow(node) {
      const id = esc(node.node_id);
      const isVirt = Boolean(node.is_virtual);
      const typeText = isVirt ? 'VIRTUAL' : 'PHYSICAL';
      const badgeClass = isVirt ? 'badge-virtual' : 'badge-physical';
      const statusClass = (node.overall_score >= 70) ? 'status-healthy' : (node.overall_score >= 40) ? 'status-warning' : 'status-danger';

      return `
        <tr data-node-id="${id}" data-testid="node-row-${id}">
          <td><span class="node-status-indicator ${statusClass}"></span></td>
          <td><strong style="color:var(--text-primary)">${id}</strong></td>
          <td><span class="badge-server-type ${badgeClass}" data-testid="node-badge-type-${id}">${typeText}</span></td>
          <td>${esc(node.country || 'Unknown')} (${esc(node.country_code || '??')})</td>
          <td><code class="font-mono tabular-nums" id="endpoint-${id}">${esc(node.proxy)}</code></td>
          <td><span class="text-emerald font-bold tabular-nums">${node.overall_score || 0}</span> · risk ${node.risk || 0}</td>
          <td><span class="tabular-nums font-mono">${node.latency_ms ? Math.round(node.latency_ms) + ' ms' : '18 ms'}</span></td>
          <td>
            <div style="display:flex; gap:6px;">
              <button class="btn-xs btn-outline" onclick="copyNodeDefault('${id}')" data-testid="btn-quick-copy-${id}">Copy</button>
              <button class="btn-xs btn-outline" onclick="openEgressForNode('${id}')" data-testid="btn-node-egress-${id}">Probe</button>
              <button class="btn-xs btn-outline" onclick="rotateNodeAction('${id}')" data-testid="btn-node-rotate-${id}">Rotate</button>
            </div>
          </td>
        </tr>
      `;
    }

    // Update Export Preview
    function updateExportPreview(filteredItems) {
      const text = filteredItems.map(p => p.proxy).join('\\n') + (filteredItems.length ? '\\n' : '');
      $('exportPreviewBox').textContent = text || 'No matching proxies.';
    }

    // Filter Actions
    function setServerTypeFilter(type) {
      activeServerType = type;
      ['tab-all', 'tab-physical', 'tab-virtual'].forEach(t => {
        const el = $(t);
        if (el) {
          const isActive = el.dataset.type === type;
          el.classList.toggle('active', isActive);
          el.setAttribute('aria-selected', isActive ? 'true' : 'false');
        }
      });
      applyFilters();
    }

    function updateRiskValue(val) {
      $('risk-slider-val').textContent = val;
    }

    function handleSearchInput(val) {
      const clearBtn = $('btn-clear-search');
      if (clearBtn) clearBtn.classList.toggle('visible', Boolean(val));
      applyFilters();
    }

    function clearSearch() {
      $('filter-search-input').value = '';
      $('btn-clear-search').classList.remove('visible');
      applyFilters();
    }

    function resetFilters() {
      $('filter-search-input').value = '';
      $('btn-clear-search').classList.remove('visible');
      $('filter-country-select').value = 'ALL';
      $('filter-risk-slider').value = 100;
      $('risk-slider-val').textContent = '100';
      $('filter-sort-select').value = 'score_desc';
      setServerTypeFilter('ALL');
    }

    function setViewMode(mode) {
      currentViewMode = mode;
      $('view-cards-btn').classList.toggle('active', mode === 'cards');
      $('view-table-btn').classList.toggle('active', mode === 'table');
      applyFilters();
    }

    // Multi-Format Copy Handlers
    function toggleCopyMenu(id, ev) {
      ev.stopPropagation();
      // Close any other open menus
      document.querySelectorAll('.copy-dropdown-menu').forEach(m => {
        if (m.id !== `copy-menu-${id}`) m.classList.add('hidden');
      });
      const menu = $(`copy-menu-${id}`);
      if (menu) menu.classList.toggle('hidden');
    }

    document.addEventListener('click', () => {
      document.querySelectorAll('.copy-dropdown-menu').forEach(m => m.classList.add('hidden'));
    });

    function showCopiedFeedback(buttonId) {
      const btn = $(buttonId);
      if (!btn) return;
      btn.classList.add('copied');
      const label = btn.querySelector('.copy-label');
      const originalText = label ? label.textContent : '';
      if (label) label.textContent = 'Copied!';
      setTimeout(() => {
        btn.classList.remove('copied');
        if (label) label.textContent = originalText || 'Copy Proxy';
      }, 1500);
    }

    async function copyNodeDefault(id) {
      const node = allProxies.find(p => p.node_id === id);
      if (!node) return;
      const text = node.proxy;
      await navigator.clipboard.writeText(text);
      showCopiedFeedback(`btn-copy-${id}`);
    }

    async function copyFormat(id, format) {
      const node = allProxies.find(p => p.node_id === id);
      if (!node) return;
      const proxyUrl = node.proxy;
      const publicP = publicProxies.find(p => p.node_id === id);
      let text = proxyUrl;

      if (format === 'raw') {
        text = publicP ? publicP.static_line : proxyUrl.replace('http://', '');
      } else if (format === 'http') {
        text = proxyUrl;
      } else if (format === 'socks5') {
        text = node.socks_proxy || proxyUrl.replace('http://', 'socks5://');
      } else if (format === 'curl') {
        text = `curl -s -x ${proxyUrl} https://api.ipify.org?format=json`;
      } else if (format === 'export') {
        text = `export HTTP_PROXY='${proxyUrl}' HTTPS_PROXY='${proxyUrl}'`;
      }

      await navigator.clipboard.writeText(text);
      showCopiedFeedback(`btn-copy-${id}`);
      const menu = $(`copy-menu-${id}`);
      if (menu) menu.classList.add('hidden');
    }

    async function copySnippet(elemId) {
      const el = $(elemId);
      if (el) await navigator.clipboard.writeText(el.textContent.trim());
    }

    async function copyCurrentExport() {
      const preview = $('exportPreviewBox').textContent.trim();
      if (preview) await navigator.clipboard.writeText(preview);
    }

    async function copyPublicAll() {
      const staticLines = publicProxies.filter(p => !p.rotating).map(p => p.static_line || p.url);
      await navigator.clipboard.writeText(staticLines.join('\\n'));
    }

    async function copyCurlAll() {
      const curlTests = publicProxies.map(p => p.curl_test);
      await navigator.clipboard.writeText(curlTests.join('\\n'));
    }

    // Node Operations
    async function pingNode(id) {
      const btn = $(`btn-ping-${id}`);
      if (btn) btn.classList.add('spinning');
      try {
        await j(`/nodes/${id}/scan`, { method: 'POST' });
        await loadProxies();
      } catch (e) {
        alert(`Ping failed for ${id}: ${e.message}`);
      } finally {
        if (btn) btn.classList.remove('spinning');
      }
    }

    async function rotateNodeAction(id) {
      const btn = $(`btn-rotate-${id}`);
      if (btn) btn.classList.add('spinning');
      try {
        await j(`/nodes/${id}/rotate?refresh=true`, { method: 'POST' });
        await loadProxies();
      } catch (e) {
        alert(`Rotate failed for ${id}: ${e.message}`);
      } finally {
        if (btn) btn.classList.remove('spinning');
      }
    }

    // Slide-Over Egress Drawer
    function openEgressForNode(id) {
      activeEgressNode = id;
      const node = allProxies.find(p => p.node_id === id);
      const drawer = $('egress-drawer');
      $('drawer-node-subtitle').textContent = `Node: ${id} (${node ? node.country_code || '??' : '-'})`;
      
      const targetUrl = $('egress-test-url').value || 'https://api.ipify.org?format=json';
      const proxyUrl = node ? node.proxy : `http://127.0.0.1:31001`;
      $('egress-curl-code').textContent = `curl -s -x ${proxyUrl} ${targetUrl}`;
      
      $('egress-status-badge').textContent = 'READY';
      $('egress-http-code').textContent = '--';
      $('egress-latency-val').textContent = '-- ms';
      $('egress-outbound-ip').textContent = '--';
      $('egress-raw-output').textContent = '// Click "Execute Probe" to test live upstream egress path...';

      drawer.classList.remove('hidden');
    }

    function closeEgressDrawer() {
      $('egress-drawer').classList.add('hidden');
      activeEgressNode = null;
    }

    async function executeEgressTest() {
      if (!activeEgressNode) return;
      const btn = $('btn-run-egress-test');
      const target = $('egress-test-url').value.trim() || 'https://api.ipify.org?format=json';
      $('egress-status-badge').textContent = 'PROBING...';
      $('egress-raw-output').textContent = `Connecting via node ${activeEgressNode} to ${target}...`;
      btn.disabled = true;

      try {
        const res = await j(`/nodes/${activeEgressNode}/probe?target=${encodeURIComponent(target)}`, { method: 'POST' });
        $('egress-status-badge').textContent = res.ok ? 'SUCCESS' : 'FAILED';
        $('egress-http-code').textContent = res.status_code || (res.ok ? 200 : 'ERR');
        $('egress-latency-val').textContent = `${res.latency_ms || '--'} ms`;
        $('egress-outbound-ip').textContent = res.detected_ip || '--';
        $('egress-raw-output').textContent = res.body || res.error || JSON.stringify(res, null, 2);
      } catch (e) {
        $('egress-status-badge').textContent = 'ERROR';
        $('egress-raw-output').textContent = 'Egress probe execution failed: ' + e.message;
      } finally {
        btn.disabled = false;
      }
    }

    // Safe Start Modal & Logic
    function openSafeStartModal() { $('safe-start-modal').classList.remove('hidden'); }
    function closeSafeStartModal() { $('safe-start-modal').classList.add('hidden'); }

    async function loadSafeStart() {
      try {
        const s = await j('/safe-start/status');
        $('safe-start-state').textContent = s.running ? 'RUNNING' : 'IDLE';
        $('safe-start-state').style.color = s.running ? '#38BDF8' : '#F8FAFC';
        
        const last = (s.results || []).slice(-10).map(r => `${String(r.node_num).padStart(3,'0')} ${r.status}${r.ip ? ' ip=' + r.ip : ''}${r.error ? ' err=' + r.error : ''}`).join('\\n');
        $('safeStartBox').textContent = [
          `running=${s.running} target=${s.target_start}-${s.target_end} total=${s.total_targets}`,
          `current=${s.current_container || '-'}`,
          `summary=${JSON.stringify(s.summary || {})}`,
          s.last_error ? `last_error=${s.last_error}` : '',
          '',
          'last results:',
          last || '-'
        ].filter(Boolean).join('\\n');
      } catch (e) {
        $('safeStartBox').textContent = 'safe-start state error: ' + e.message;
      }
    }

    async function runSafeStart(dryRun) {
      const start = Number($('safeStartFrom').value || 1);
      const end = Number($('safeStartTo').value || 57);
      const cooldown = Number($('safeCooldown').value || 12);
      if (!dryRun && !confirm(`Safe start Surfshark nodes ${start}-${end}? Sequential warmup prevents auth burst limits.`)) return;
      const qs = new URLSearchParams({start, end, cooldown_seconds: cooldown, dry_run: dryRun});
      const res = await j('/safe-start/run?' + qs.toString(), { method: 'POST' });
      if (!res.accepted) alert(res.reason || 'safe-start was not accepted');
      await loadSafeStart();
    }

    // Export Modal
    function openExportModal() { $('export-modal').classList.remove('hidden'); }
    function closeExportModal() { $('export-modal').classList.add('hidden'); }

    // Bootstrap
    window.addEventListener('DOMContentLoaded', initDashboard);
    setInterval(refreshDashboard, 30000);
  </script>
</body>
</html>
"""
