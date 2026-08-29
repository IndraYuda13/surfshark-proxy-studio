from __future__ import annotations

from typing import Any

from sqlalchemy import select

from proxy_studio.db import session_scope
from proxy_studio.models import Node, Observation, Score


def _latest_by_id(items: Any, key: str) -> dict[str, Any]:
    latest: dict[str, Any] = {}
    for item in items:
        item_key = getattr(item, key)
        current = latest.get(item_key)
        if current is None or item.id > current.id:
            latest[item_key] = item
    return latest


def list_proxies(
    database_url: str,
    grade: str | None = None,
    risk_max: int | None = None,
    country: str | None = None,
    hosting: bool | None = None,
    proxy: bool | None = None,
    server_type: str | None = None,
) -> list[dict]:
    country_filter = country.lower() if country is not None else None
    server_type_filter = server_type.lower().strip() if server_type is not None else None
    rows: list[dict] = []

    with session_scope(database_url) as session:
        nodes = session.scalars(select(Node).where(Node.enabled.is_(True))).all()
        observations = session.scalars(select(Observation)).all()
        scores = session.scalars(select(Score)).all()
        latest_observations = _latest_by_id(observations, "node_id")
        latest_scores = _latest_by_id(scores, "node_id")

        for node in nodes:
            observation = latest_observations.get(node.node_id)
            score = latest_scores.get(node.node_id)
            if observation is None or score is None:
                continue

            if grade is not None and score.grade != grade:
                continue
            if risk_max is not None and (
                observation.proxycheck_risk is None or observation.proxycheck_risk > risk_max
            ):
                continue
            if country_filter is not None:
                observed_countries = [observation.country, observation.country_code]
                if country_filter not in {
                    value.lower() for value in observed_countries if value is not None
                }:
                    continue
            if hosting is not None and observation.hosting_flag is not hosting:
                continue
            if proxy is not None and observation.proxy_flag is not proxy:
                continue

            if server_type_filter is not None and server_type_filter != "any":
                is_virt = bool(node.is_virtual)
                if server_type_filter == "physical" and is_virt:
                    continue
                elif server_type_filter == "virtual" and not is_virt:
                    continue

            rows.append(
                {
                    "node_id": node.node_id,
                    "proxy": node.http_proxy,
                    "server_type": getattr(node, "server_type", "any"),
                    "is_virtual": bool(getattr(node, "is_virtual", False)),
                    "ip": observation.ip,
                    "country": observation.country,
                    "country_code": observation.country_code,
                    "region": observation.region,
                    "city": observation.city,
                    "asn": observation.asn,
                    "isp": observation.isp,
                    "proxy_flag": observation.proxy_flag,
                    "hosting": observation.hosting_flag,
                    "mobile": observation.mobile_flag,
                    "risk": observation.proxycheck_risk,
                    "latency_ms": observation.latency_ms,
                    "ip_quality_score": score.ip_quality_score,
                    "captcha_readiness_score": score.captcha_readiness_score,
                    "overall_score": score.overall_score,
                    "grade": score.grade,
                    "reason": score.reason,
                }
            )

    return sorted(rows, key=lambda row: row["overall_score"], reverse=True)


def export_txt(
    database_url: str,
    grade: str | None = None,
    risk_max: int | None = None,
    country: str | None = None,
    hosting: bool | None = None,
    proxy: bool | None = None,
    server_type: str | None = None,
) -> str:
    rows = list_proxies(
        database_url,
        grade=grade,
        risk_max=risk_max,
        country=country,
        hosting=hosting,
        proxy=proxy,
        server_type=server_type,
    )
    if not rows:
        return ""
    return "\n".join(row["proxy"] for row in rows) + "\n"
