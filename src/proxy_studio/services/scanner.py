from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from sqlalchemy import select

from proxy_studio.config import AppConfig, NodeConfig
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import CaptchaCheck, Event, Node, Observation, Score
from proxy_studio.probes.ip_api import probe_ip_api
from proxy_studio.probes.proxycheck import ProxycheckResult, probe_proxycheck
from proxy_studio.probes.recaptcha import probe_recaptcha
from proxy_studio.scoring import CaptchaProbeResult, IpProbeResult, score_proxy
from proxy_studio.services.profile_rotation import catalog_by_id, read_pins


def _http_proxy(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def _socks_proxy(port: int) -> str:
    return f"socks5://127.0.0.1:{port}"


def _proxycheck_flag(value: bool | None) -> str | None:
    if value is None:
        return None
    return "yes" if value else "no"


def upsert_nodes(config: AppConfig, root: Path = Path(".")) -> None:
    init_db(config.manager.database_url)
    pins = read_pins(root).get("nodes", {})
    catalog_map = catalog_by_id(root)
    with session_scope(config.manager.database_url) as session:
        for node_cfg in config.nodes:
            node = session.scalar(select(Node).where(Node.node_id == node_cfg.id))
            if node is None:
                node = Node(node_id=node_cfg.id)
                session.add(node)

            node.provider = node_cfg.provider
            node.http_proxy = _http_proxy(node_cfg.http_proxy_port)
            node.socks_proxy = _socks_proxy(node_cfg.socks_proxy_port)
            node.ovpn_profile = node_cfg.ovpn_profile
            node.server_type = node_cfg.server_type
            node.enabled = node_cfg.enabled

            # Infer is_virtual from pinned profile or catalog
            node_num_match = re.search(r"(\d+)$", node_cfg.id)
            if node_num_match:
                node_num = int(node_num_match.group(1))
                pin_info = pins.get(str(node_num), {})
                if isinstance(pin_info, dict) and "is_virtual" in pin_info:
                    node.is_virtual = pin_info["is_virtual"]
                elif isinstance(pin_info, dict) and pin_info.get("catalog_id") in catalog_map:
                    node.is_virtual = catalog_map[pin_info["catalog_id"]].get("is_virtual")
                elif node_cfg.ovpn_profile:
                    # check filename match in catalog
                    ovpn_leaf = Path(node_cfg.ovpn_profile).name
                    for cat_p in catalog_map.values():
                        if cat_p.get("filename") == ovpn_leaf or cat_p.get("id") == ovpn_leaf.replace(".ovpn", ""):
                            node.is_virtual = cat_p.get("is_virtual")
                            break


def _score_reason(base_reason: str, proxycheck: ProxycheckResult | None) -> str:
    if proxycheck is None or not proxycheck.failure_reason:
        return base_reason
    return f"{base_reason}; proxycheck_failure={proxycheck.failure_reason}"


def scan_node(config: AppConfig, node_cfg: NodeConfig) -> dict[str, Any]:
    database_url = config.manager.database_url
    timeout = config.manager.scan_timeout_seconds
    proxy_url = _http_proxy(node_cfg.http_proxy_port)

    ip_api = probe_ip_api(proxy_url, timeout=timeout)
    proxycheck: ProxycheckResult | None = None
    if ip_api.ip:
        proxycheck = probe_proxycheck(ip_api.ip, timeout=timeout)

    captcha_probe = probe_recaptcha(
        proxy_url,
        config.manager.recaptcha_sitekey,
        config.manager.recaptcha_page_url,
        timeout=timeout,
    )

    ip_probe = IpProbeResult(
        proxy=proxycheck.proxy if proxycheck and proxycheck.proxy is not None else ip_api.proxy,
        hosting=ip_api.hosting,
        mobile=ip_api.mobile,
        risk=proxycheck.risk if proxycheck else None,
        proxy_type=proxycheck.proxy_type if proxycheck else None,
        latency_ms=ip_api.latency_ms,
    )
    captcha = CaptchaProbeResult(
        api_js_ok=captcha_probe.api_js_ok,
        anchor_ok=captcha_probe.anchor_ok,
        sorry_block=captcha_probe.sorry_block,
        unusual_traffic=captcha_probe.unusual_traffic,
        token_field=captcha_probe.token_field,
        latency_ms=captcha_probe.latency_ms,
        failure_reason=captcha_probe.failure_reason,
    )
    score = score_proxy(ip_probe, captcha)
    reason = _score_reason(score.reason, proxycheck)

    asn = proxycheck.asn if proxycheck and proxycheck.asn else ip_api.asn
    with session_scope(database_url) as session:
        node = session.scalar(select(Node).where(Node.node_id == node_cfg.id))
        if node is not None:
            node.status = "scanned"

        session.add(
            Observation(
                node_id=node_cfg.id,
                ip=ip_api.ip,
                country=ip_api.country,
                country_code=ip_api.country_code,
                region=ip_api.region,
                city=ip_api.city,
                asn=asn,
                isp=ip_api.isp,
                org=ip_api.org,
                proxy_flag=ip_probe.proxy,
                hosting_flag=ip_probe.hosting,
                mobile_flag=ip_probe.mobile,
                proxycheck_proxy=_proxycheck_flag(proxycheck.proxy) if proxycheck else None,
                proxycheck_type=proxycheck.proxy_type if proxycheck else None,
                proxycheck_risk=proxycheck.risk if proxycheck else None,
                latency_ms=ip_api.latency_ms,
            )
        )
        session.add(
            CaptchaCheck(
                node_id=node_cfg.id,
                api_js_ok=captcha_probe.api_js_ok,
                anchor_ok=captcha_probe.anchor_ok,
                sorry_block=captcha_probe.sorry_block,
                unusual_traffic=captcha_probe.unusual_traffic,
                token_field=captcha_probe.token_field,
                latency_ms=captcha_probe.latency_ms,
                failure_reason=captcha_probe.failure_reason,
            )
        )
        session.add(
            Score(
                node_id=node_cfg.id,
                ip=ip_api.ip,
                ip_quality_score=score.ip_quality_score,
                captcha_readiness_score=score.captcha_readiness_score,
                overall_score=score.overall_score,
                grade=score.grade,
                reason=reason,
            )
        )
        session.add(Event(node_id=node_cfg.id, event_type="scan_complete", message=reason))

    return {
        "node_id": node_cfg.id,
        "ip": ip_api.ip,
        "grade": score.grade,
        "overall_score": score.overall_score,
        "reason": reason,
    }


def scan_all(config: AppConfig) -> list[dict[str, Any]]:
    upsert_nodes(config)
    results: list[dict[str, Any]] = []
    for node_cfg in config.nodes:
        if not node_cfg.enabled:
            continue
        try:
            results.append(scan_node(config, node_cfg))
        except Exception as exc:
            message = str(exc)
            with session_scope(config.manager.database_url) as session:
                node = session.scalar(select(Node).where(Node.node_id == node_cfg.id))
                if node is not None:
                    node.status = "error"
                session.add(Event(node_id=node_cfg.id, event_type="scan_error", message=message))
            results.append({"node_id": node_cfg.id, "error": message})
    return results
