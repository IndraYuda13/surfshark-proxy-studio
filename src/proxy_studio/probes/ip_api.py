from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import requests

IP_API_URL = (
    "http://ip-api.com/json"
    "?fields=status,message,country,countryCode,regionName,city,isp,org,as,query,proxy,hosting,mobile"
)


@dataclass(frozen=True)
class IpApiResult:
    ip: str | None
    country: str | None
    country_code: str | None
    region: str | None
    city: str | None
    isp: str | None
    org: str | None
    asn: str | None
    proxy: bool | None
    hosting: bool | None
    mobile: bool | None
    latency_ms: float | None = None


def parse_ip_api(data: dict) -> IpApiResult:
    return IpApiResult(
        ip=data.get("query"),
        country=data.get("country"),
        country_code=data.get("countryCode"),
        region=data.get("regionName"),
        city=data.get("city"),
        isp=data.get("isp"),
        org=data.get("org"),
        asn=data.get("as"),
        proxy=data.get("proxy"),
        hosting=data.get("hosting"),
        mobile=data.get("mobile"),
    )


def probe_ip_api(proxy_url: str, timeout: int = 30) -> IpApiResult:
    proxies = {"http": proxy_url, "https": proxy_url}
    started = perf_counter()
    response = requests.get(IP_API_URL, proxies=proxies, timeout=timeout)
    latency_ms = (perf_counter() - started) * 1000
    response.raise_for_status()

    result = parse_ip_api(response.json())
    return IpApiResult(
        ip=result.ip,
        country=result.country,
        country_code=result.country_code,
        region=result.region,
        city=result.city,
        isp=result.isp,
        org=result.org,
        asn=result.asn,
        proxy=result.proxy,
        hosting=result.hosting,
        mobile=result.mobile,
        latency_ms=latency_ms,
    )
