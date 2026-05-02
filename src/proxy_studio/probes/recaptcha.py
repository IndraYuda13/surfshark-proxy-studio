from __future__ import annotations

import base64
import random
import string
from dataclasses import dataclass
from time import perf_counter
from urllib.parse import quote, urlencode, urlparse

import requests

RECAPTCHA_VERSION = "r20240617175608"
MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36"
)


@dataclass(frozen=True)
class RecaptchaReadinessResult:
    api_js_ok: bool
    anchor_ok: bool
    sorry_block: bool
    unusual_traffic: bool
    token_field: bool
    latency_ms: float | None = None
    failure_reason: str | None = None


def parse_recaptcha_anchor(text: str) -> RecaptchaReadinessResult:
    lowered = text.lower()
    sorry_block = "/sorry/" in lowered or "/sorry/index" in lowered
    unusual_traffic = "unusual traffic" in lowered
    token_field = "recaptcha-token" in lowered
    anchor_ok = "recaptcha" in lowered and not sorry_block
    return RecaptchaReadinessResult(
        api_js_ok=False,
        anchor_ok=anchor_ok,
        sorry_block=sorry_block,
        unusual_traffic=unusual_traffic,
        token_field=token_field,
    )


def _origin_b64(page_url: str) -> str:
    parsed = urlparse(page_url)
    origin = f"{parsed.scheme}://{parsed.hostname or ''}"
    if parsed.port is not None:
        origin = f"{origin}:{parsed.port}"
    encoded = base64.b64encode(origin.encode()).decode().rstrip("=")
    return quote(encoded, safe="")


def _random_cb(length: int = 16) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def probe_recaptcha(proxy_url: str, sitekey: str, page_url: str, timeout: int = 30) -> RecaptchaReadinessResult:
    proxies = {"http": proxy_url, "https": proxy_url}
    headers = {"User-Agent": MOBILE_UA}
    started = perf_counter()

    try:
        api_response = requests.get(
            "https://www.google.com/recaptcha/api.js?render=explicit",
            proxies=proxies,
            headers=headers,
            timeout=timeout,
        )
        latency_ms = (perf_counter() - started) * 1000
        api_js_ok = api_response.status_code == 200
        if not api_js_ok:
            return RecaptchaReadinessResult(
                api_js_ok=False,
                anchor_ok=False,
                sorry_block=False,
                unusual_traffic=False,
                token_field=False,
                latency_ms=latency_ms,
                failure_reason=f"api.js status {api_response.status_code}",
            )

        params = {
            "ar": "1",
            "k": sitekey,
            "hl": "en",
            "v": RECAPTCHA_VERSION,
            "size": "normal",
            "cb": _random_cb(),
        }
        anchor_url = (
            "https://www.google.com/recaptcha/api2/anchor?"
            + urlencode(params)
            + f"&co={_origin_b64(page_url)}"
        )
        anchor_response = requests.get(anchor_url, proxies=proxies, headers=headers, timeout=timeout)
        latency_ms = (perf_counter() - started) * 1000
        if anchor_response.status_code != 200:
            return RecaptchaReadinessResult(
                api_js_ok=True,
                anchor_ok=False,
                sorry_block=False,
                unusual_traffic=False,
                token_field=False,
                latency_ms=latency_ms,
                failure_reason=f"anchor status {anchor_response.status_code}",
            )

        parsed = parse_recaptcha_anchor(anchor_response.text)
        return RecaptchaReadinessResult(
            api_js_ok=True,
            anchor_ok=parsed.anchor_ok,
            sorry_block=parsed.sorry_block,
            unusual_traffic=parsed.unusual_traffic,
            token_field=parsed.token_field,
            latency_ms=latency_ms,
            failure_reason=None,
        )
    except requests.RequestException as exc:
        latency_ms = (perf_counter() - started) * 1000
        return RecaptchaReadinessResult(
            api_js_ok=False,
            anchor_ok=False,
            sorry_block=False,
            unusual_traffic=False,
            token_field=False,
            latency_ms=latency_ms,
            failure_reason=str(exc),
        )
