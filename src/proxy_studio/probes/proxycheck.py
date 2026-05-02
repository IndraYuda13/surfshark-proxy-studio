from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import requests


@dataclass(frozen=True)
class ProxycheckResult:
    proxy: bool | None
    proxy_type: str | None
    risk: int | None
    provider: str | None
    organisation: str | None
    asn: str | None
    latency_ms: float | None = None
    failure_reason: str | None = None


def _unknown(failure_reason: str) -> ProxycheckResult:
    return ProxycheckResult(
        proxy=None,
        proxy_type=None,
        risk=None,
        provider=None,
        organisation=None,
        asn=None,
        failure_reason=failure_reason,
    )


def _risk_to_int(value: object) -> tuple[int | None, str | None]:
    if value in (None, ""):
        return None, None
    try:
        return int(value), None
    except (TypeError, ValueError):
        return None, f"invalid risk value: {value}"


def parse_proxycheck(ip: str, data: dict) -> ProxycheckResult:
    status = data.get("status")
    if status is not None and status != "ok":
        message = data.get("message")
        if message:
            return _unknown(f"{status}: {message}")
        return _unknown(str(status))

    item = data.get(ip)
    if not isinstance(item, dict):
        return _unknown(f"missing proxycheck row for {ip}")

    proxy_value = item.get("proxy")
    if isinstance(proxy_value, str):
        proxy = proxy_value.strip().lower() == "yes"
    else:
        proxy = proxy_value

    risk, failure_reason = _risk_to_int(item.get("risk"))
    return ProxycheckResult(
        proxy=proxy,
        proxy_type=item.get("type"),
        risk=risk,
        provider=item.get("provider"),
        organisation=item.get("organisation"),
        asn=item.get("asn"),
        failure_reason=failure_reason,
    )


def probe_proxycheck(ip: str, timeout: int = 30) -> ProxycheckResult:
    started = perf_counter()
    response = requests.get(f"https://proxycheck.io/v2/{ip}?vpn=1&asn=1&risk=1", timeout=timeout)
    latency_ms = (perf_counter() - started) * 1000
    response.raise_for_status()

    result = parse_proxycheck(ip, response.json())
    return ProxycheckResult(
        proxy=result.proxy,
        proxy_type=result.proxy_type,
        risk=result.risk,
        provider=result.provider,
        organisation=result.organisation,
        asn=result.asn,
        latency_ms=latency_ms,
        failure_reason=result.failure_reason,
    )
