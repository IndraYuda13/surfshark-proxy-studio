from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from proxy_studio.config import load_config
from proxy_studio.public_proxy import curl_test, load_public_proxies, static_proxy_line
from proxy_studio.services.nodes import restart_node, rotate_node, set_node_enabled
from proxy_studio.services.safe_start import read_recent_events as read_safe_start_events
from proxy_studio.services.safe_start import read_state as read_safe_start_state
from proxy_studio.services.safe_start import start_safe_start_job
from proxy_studio.services.query import export_txt, list_proxies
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
    def rotate(node_id: str, refresh: bool = True) -> dict:
        try:
            result = rotate_node(database_url, node_id, compose_cwd=compose_cwd)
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
        )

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
  <style>
    :root {
      color-scheme: dark;
      --bg: #080b0a;
      --panel: rgba(14, 20, 18, .82);
      --panel-2: rgba(21, 30, 27, .92);
      --line: rgba(148, 255, 196, .16);
      --text: #edf8ef;
      --muted: #95a89b;
      --green: #64ff9a;
      --amber: #ffcc66;
      --red: #ff6b6b;
      --cyan: #7de8ff;
      --shadow: 0 24px 90px rgba(0, 0, 0, .45);
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      color: var(--text);
      background:
        radial-gradient(circle at 15% 10%, rgba(100,255,154,.18), transparent 28rem),
        radial-gradient(circle at 88% 5%, rgba(125,232,255,.14), transparent 25rem),
        linear-gradient(135deg, #07100c 0%, #050706 45%, #11150f 100%);
      overflow-x: hidden;
    }
    body::before {
      content: "";
      position: fixed;
      inset: 0;
      pointer-events: none;
      background-image: linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px);
      background-size: 42px 42px;
      mask-image: linear-gradient(to bottom, black, transparent 85%);
    }
    .wrap { width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 36px 0 56px; }
    header { display: grid; grid-template-columns: 1.25fr .75fr; gap: 18px; align-items: stretch; margin-bottom: 18px; }
    .hero, .card { border: 1px solid var(--line); border-radius: 26px; background: var(--panel); box-shadow: var(--shadow); backdrop-filter: blur(18px); }
    .hero { padding: 28px; position: relative; overflow: hidden; }
    .hero::after { content: "VPN POOL"; position: absolute; right: -18px; top: 16px; color: rgba(100,255,154,.055); font-size: 86px; font-weight: 900; letter-spacing: -8px; }
    h1 { margin: 0 0 12px; font-size: clamp(34px, 6vw, 72px); line-height: .88; letter-spacing: -5px; }
    .tag { color: var(--green); text-transform: uppercase; letter-spacing: .28em; font-size: 12px; margin-bottom: 18px; }
    .sub { color: var(--muted); max-width: 720px; line-height: 1.55; }
    .status { padding: 22px; display: grid; gap: 12px; }
    .signal { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
    .pill { display: inline-flex; align-items: center; gap: 8px; border: 1px solid var(--line); border-radius: 999px; padding: 8px 12px; background: rgba(255,255,255,.04); color: var(--muted); }
    .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--green); box-shadow: 0 0 18px var(--green); }
    .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin: 16px 0; }
    .metric { padding: 18px; }
    .metric b { display: block; font-size: 34px; letter-spacing: -2px; }
    .metric span { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .16em; }
    .toolbar { display: flex; flex-wrap: wrap; gap: 10px; margin: 18px 0; }
    button, select, input { border: 1px solid var(--line); border-radius: 14px; background: rgba(8,12,10,.78); color: var(--text); padding: 11px 13px; font: inherit; }
    button { cursor: pointer; transition: transform .15s ease, border-color .15s ease, background .15s ease; }
    button:hover { transform: translateY(-1px); border-color: rgba(100,255,154,.55); background: rgba(100,255,154,.08); }
    .nodes { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 14px; }
    .node { padding: 18px; position: relative; overflow: hidden; }
    .node::before { content: ""; position: absolute; inset: 0 0 auto; height: 3px; background: linear-gradient(90deg, var(--green), var(--cyan)); opacity: .75; }
    .node h3 { margin: 8px 0 8px; letter-spacing: -1px; }
    .kv { display: grid; grid-template-columns: 92px 1fr; gap: 7px; color: var(--muted); font-size: 13px; margin: 12px 0; }
    .kv strong { color: var(--text); font-weight: 600; word-break: break-all; }
    .grade { font-size: 13px; color: var(--amber); }
    .bad { color: var(--red); }
    .good { color: var(--green); }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
    .copy { color: var(--cyan); }
    pre { white-space: pre-wrap; word-break: break-word; max-height: 240px; overflow: auto; }
    .footer { margin-top: 16px; color: var(--muted); font-size: 12px; }
    @media (max-width: 820px) { header, .grid { grid-template-columns: 1fr; } h1 { letter-spacing: -3px; } }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <section class="hero">
        <div class="tag">Surfshark Proxy Studio</div>
        <h1>Proxy pool control room.</h1>
        <div class="sub">Private Surfshark proxy control room for automation work. Safe start mode brings Surfshark nodes up one by one, waits for a real proxy IP, then unlocks the next node to avoid auth bursts.</div>
      </section>
      <section class="card status">
        <div class="signal"><span class="pill"><i class="dot"></i><span id="health">checking</span></span><button onclick="refreshAll()">Refresh</button></div>
        <div class="pill">Best lane: <span id="best">-</span></div>
        <div class="pill">Updated: <span id="updated">-</span></div>
      </section>
    </header>
    <section class="grid">
      <div class="card metric"><b id="count">0</b><span>active nodes</span></div>
      <div class="card metric"><b id="locations">0</b><span>live locations</span></div>
      <div class="card metric"><b id="availableCount">0</b><span>available locations</span></div>
    </section>
    <section class="card" style="padding:18px; margin-bottom:16px;">
      <div class="toolbar">
        <select id="country"><option value="">all locations</option></select>
        <select id="risk"><option value="">any risk</option><option value="20">risk ≤ 20</option><option value="40">risk ≤ 40</option><option value="70">risk ≤ 70</option></select>
        <button onclick="loadNodes()">Apply filter</button>
        <button onclick="copyExport()">Copy export</button>
      </div>
      <pre id="exportBox">loading export...</pre>
    </section>
    <section class="card" style="padding:18px; margin-bottom:16px;">
      <div class="toolbar">
        <button onclick="copyProviderAll()">Copy provider list</button>
        <button onclick="copyUrlAll()">Copy proxy URLs</button>
        <button onclick="copyCurlAll()">Copy curl tests</button>
        <button onclick="copyEnvAll()">Copy env format</button>
        <button onclick="copyRotating()">Copy rotating</button>
      </div>
      <pre id="publicBox">loading public proxy URLs...</pre>
    </section>
    <section class="card" style="padding:18px; margin-bottom:16px;">
      <h3 style="margin-top:0">Safe Surfshark starter</h3>
      <div class="sub">Starts containers sequentially. It waits until the local HTTP proxy returns an IP before starting the next node.</div>
      <div class="toolbar">
        <input id="safeStartFrom" type="number" min="1" value="1" style="width:92px" />
        <input id="safeStartTo" type="number" min="1" value="57" style="width:92px" />
        <input id="safeCooldown" type="number" min="0" value="12" style="width:104px" title="cooldown seconds" />
        <button onclick="runSafeStart(false)">Safe start range</button>
        <button onclick="runSafeStart(true)">Dry run</button>
        <button onclick="loadSafeStart()">Refresh safe state</button>
      </div>
      <pre id="safeStartBox">loading safe-start state...</pre>
    </section>
    <section class="card" style="padding:18px; margin-bottom:16px;">
      <div class="toolbar">
        <button onclick="copyAvailableLocations()">Copy available locations</button>
      </div>
      <pre id="locationBox">loading Surfshark location catalog...</pre>
    </section>
    <section class="nodes" id="nodes"></section>
    <div class="footer">Public mode = rotating only. Static node proxies stay private/local for future captcha and automation work. Cloudflared hosts the dashboard; raw proxy TCP still needs Azure NSG ports opened.</div>
  </div>
  <script>
    const $ = id => document.getElementById(id);
    const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    async function j(url, opts) { const r = await fetch(url, opts); if (!r.ok) throw new Error(await r.text()); return r.json(); }
    function gradeClass(g) { return String(g || '').includes('✅') ? 'good' : String(g || '').includes('⛔') ? 'bad' : 'grade'; }
    async function refreshAll() { await Promise.all([loadCatalog(), loadNodes(), loadSafeStart()]); }
    async function loadCatalog() {
      try {
        const health = await j('/health');
        $('health').textContent = health.status;
        const catalog = await j('/catalog');
        $('count').textContent = catalog.total_nodes;
        $('locations').textContent = catalog.locations.length;
        $('availableCount').textContent = catalog.available_locations ? catalog.available_locations.country_count : 0;
        $('best').textContent = catalog.best ? `${catalog.best.node_id} ${catalog.best.country_code || ''}` : '-';
        window.publicProxies = catalog.public_proxies || [];
        const staticLines = window.publicProxies.filter(p => !p.rotating).map(p => p.static_line);
        const rotating = window.publicProxies.find(p => p.rotating);
        $('publicBox').textContent = window.publicProxies.length
          ? `STATIC FORMAT host:port:user:pass\\n${staticLines.join('\\n')}\\n\\nROTATING FORMAT\\n${rotating ? `${rotating.public_host || '20.192.4.173'}:${rotating.listen_port}\\n${rotating.url.replace('http://','').split('@')[0]}` : 'not configured'}\\n\\nONE LINER TEST\\n${window.publicProxies.map(p => p.curl_test).join('\\n')}`
          : 'public proxy relay is not configured';
        const current = $('country').value;
        $('country').innerHTML = '<option value="">all locations</option>' + catalog.locations.map(l => `<option value="${esc(l.country_code || l.country)}">${esc(l.country || 'Unknown')} (${esc(l.country_code || '?')})</option>`).join('');
        $('country').value = current;
      } catch (e) { $('health').textContent = 'error'; }
      $('updated').textContent = new Date().toLocaleTimeString();
    }
    async function loadNodes() {
      const qs = new URLSearchParams();
      if ($('country').value) qs.set('country', $('country').value);
      if ($('risk').value) qs.set('risk_max', $('risk').value);
      const rows = await j('/proxies?' + qs.toString());
      $('nodes').innerHTML = rows.map(row => `
        <article class="card node">
          <h3>${esc(row.node_id)}</h3>
          <div class="${gradeClass(row.grade)}">${esc(row.grade)} · score ${esc(row.overall_score)} · risk ${esc(row.risk)}</div>
          <div class="kv">
            <span>proxy</span><strong>${esc(row.proxy)}</strong>
            <span>ip</span><strong>${esc(row.ip)}</strong>
            <span>location</span><strong>${esc(row.country)} ${esc(row.country_code)}</strong>
            <span>network</span><strong>${esc(row.isp)}</strong>
            <span>flags</span><strong>proxy=${esc(row.proxy_flag)} hosting=${esc(row.hosting)} mobile=${esc(row.mobile)}</strong>
          </div>
          <div class="actions">
            <button class="copy" onclick="copyPublicFor('${esc(row.node_id)}')">Copy public proxy</button>
            <button class="copy" onclick="copyCurlFor('${esc(row.node_id)}')">Copy curl test</button>
            <button onclick="nodeAction('${esc(row.node_id)}','restart')">Restart + rescan</button>
            <button onclick="nodeAction('${esc(row.node_id)}','rotate')">Rotate + rescan</button>
          </div>
        </article>`).join('') || '<div class="card node">No proxies match this filter.</div>';
      const exportText = await fetch('/export.txt?' + qs.toString()).then(r => r.text());
      $('exportBox').textContent = exportText || 'empty';
    }
    async function loadSafeStart() {
      try {
        const s = await j('/safe-start/status');
        const last = (s.results || []).slice(-10).map(r => `${String(r.node_num).padStart(3,'0')} ${r.status}${r.ip ? ' ip=' + r.ip : ''}${r.error ? ' err=' + r.error : ''}`).join('\n');
        $('safeStartBox').textContent = [
          `running=${s.running} target=${s.target_start}-${s.target_end} total=${s.total_targets}`,
          `current=${s.current_container || '-'}`,
          `summary=${JSON.stringify(s.summary || {})}`,
          s.last_error ? `last_error=${s.last_error}` : '',
          '',
          'last results:',
          last || '-'
        ].filter(Boolean).join('\n');
      } catch (e) {
        $('safeStartBox').textContent = 'safe-start state error: ' + e.message;
      }
    }
    async function runSafeStart(dryRun) {
      const start = Number($('safeStartFrom').value || 1);
      const end = Number($('safeStartTo').value || 57);
      const cooldown = Number($('safeCooldown').value || 12);
      if (!dryRun && !confirm(`Safe start Surfshark nodes ${start}-${end}? This intentionally runs one by one and can take a while.`)) return;
      const qs = new URLSearchParams({start, end, cooldown_seconds: cooldown, dry_run: dryRun});
      const res = await j('/safe-start/run?' + qs.toString(), { method: 'POST' });
      if (!res.accepted) alert(res.reason || 'safe-start was not accepted');
      await loadSafeStart();
    }
    async function nodeAction(id, action) {
      if (!confirm(`${action} ${id}? This can take around 15-30 seconds because it reconnects and rescans.`)) return;
      $('health').textContent = `${action} running`;
      try {
        await j(`/nodes/${id}/${action}?refresh=true`, { method: 'POST' });
        await refreshAll();
      } catch (e) {
        alert(`${action} failed: ${e.message}`);
        await refreshAll();
      }
    }
    function publicFor(id) { return (window.publicProxies || []).find(p => p.node_id === id); }
    async function copyPublicFor(id) { const p = publicFor(id); if (p) await navigator.clipboard.writeText(p.static_line || p.url); }
    async function copyCurlFor(id) { const p = publicFor(id); if (p) await navigator.clipboard.writeText(p.curl_test); }
    async function copyPublicAll() { await navigator.clipboard.writeText((window.publicProxies || []).filter(p => !p.rotating).map(p => p.static_line || p.url).join('\\n')); }
    async function copyCurlAll() { await navigator.clipboard.writeText((window.publicProxies || []).map(p => p.curl_test).join('\\n')); }
    async function copyExport() { await navigator.clipboard.writeText($('exportBox').textContent.trim()); }
    refreshAll();
    setInterval(refreshAll, 30000);
  </script>
</body>
</html>
"""
