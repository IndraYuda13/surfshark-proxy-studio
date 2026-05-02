from __future__ import annotations

from dataclasses import dataclass
from math import floor


@dataclass(frozen=True)
class IpProbeResult:
    proxy: bool | None
    hosting: bool | None
    mobile: bool | None
    risk: int | None
    proxy_type: str | None
    latency_ms: float | None


@dataclass(frozen=True)
class CaptchaProbeResult:
    api_js_ok: bool
    anchor_ok: bool
    sorry_block: bool
    unusual_traffic: bool
    token_field: bool
    latency_ms: float | None
    failure_reason: str | None = None


@dataclass(frozen=True)
class ScoreResult:
    ip_quality_score: int
    captcha_readiness_score: int
    overall_score: int
    grade: str
    reason: str


def clamp(value: int | float, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, floor(value + 0.5)))


def score_ip_quality(ip: IpProbeResult) -> tuple[int, list[str]]:
    score = 50
    reasons: list[str] = []

    if ip.proxy is False:
        score += 25
        reasons.append("proxy=false")
    elif ip.proxy is True:
        score -= 25
        reasons.append("proxy=true")
    else:
        reasons.append("proxy=unknown")

    if ip.hosting is False:
        score += 25
        reasons.append("hosting=false")
    elif ip.hosting is True:
        score -= 35
        reasons.append("hosting=true")
    else:
        reasons.append("hosting=unknown")

    if ip.mobile is True:
        score += 25
        reasons.append("mobile=true")
    elif ip.mobile is False:
        reasons.append("mobile=false")
    else:
        reasons.append("mobile=unknown")

    if ip.risk is None:
        reasons.append("risk=unknown")
    elif ip.risk <= 10:
        score += 25
        reasons.append(f"risk={ip.risk}<=10")
    elif ip.risk <= 30:
        score += 10
        reasons.append(f"risk={ip.risk}<=30")
    elif ip.risk <= 60:
        score -= 20
        reasons.append(f"risk={ip.risk}<=60")
    else:
        score -= 40
        reasons.append(f"risk={ip.risk}>60")

    if ip.proxy_type is not None:
        proxy_type = ip.proxy_type.strip().lower()
        reasons.append(f"proxy_type={proxy_type}")
        if proxy_type == "vpn":
            score -= 25

    if ip.latency_ms is not None:
        reasons.append(f"ip_latency_ms={ip.latency_ms:g}")
        if ip.latency_ms > 5000:
            score -= 10
            reasons.append("ip_latency>5000")

    return clamp(score), reasons


def score_captcha_ready(captcha: CaptchaProbeResult) -> tuple[int, list[str]]:
    reasons: list[str] = []

    if captcha.sorry_block:
        reasons.append("sorry_block=true")
        if captcha.failure_reason:
            reasons.append(f"captcha_failure={captcha.failure_reason}")
        return 0, reasons

    if captcha.unusual_traffic:
        reasons.append("unusual_traffic=true")
        if captcha.failure_reason:
            reasons.append(f"captcha_failure={captcha.failure_reason}")
        return 0, reasons

    if not captcha.anchor_ok:
        reasons.append("anchor_ok=false")
        if captcha.failure_reason:
            reasons.append(f"captcha_failure={captcha.failure_reason}")
        return 0, reasons

    score = 0
    if captcha.api_js_ok:
        score += 30
        reasons.append("api_js_ok=true")
    else:
        reasons.append("api_js_ok=false")

    if captcha.anchor_ok:
        score += 30
        reasons.append("anchor_ok=true")
    else:
        reasons.append("anchor_ok=false")

    if captcha.token_field:
        score += 40
        reasons.append("token_field=true")
    else:
        reasons.append("token_field=false")

    if captcha.latency_ms is not None:
        reasons.append(f"captcha_latency_ms={captcha.latency_ms:g}")
        if captcha.latency_ms > 5000:
            score -= 10
            reasons.append("captcha_latency>5000")

    if captcha.failure_reason:
        reasons.append(f"captcha_failure={captcha.failure_reason}")

    return clamp(score), reasons


def grade_for(overall: int, hard_bad: bool) -> str:
    if hard_bad or overall < 25:
        return "⛔ bad"
    if overall < 55:
        return "⚠️ risky"
    if overall < 80:
        return "✅ usable"
    return "⭐ excellent"


def score_proxy(ip: IpProbeResult, captcha: CaptchaProbeResult) -> ScoreResult:
    ip_score, ip_reasons = score_ip_quality(ip)
    captcha_score, captcha_reasons = score_captcha_ready(captcha)
    overall = clamp((ip_score * 0.7) + (captcha_score * 0.3))
    hard_bad = captcha.sorry_block or captcha.unusual_traffic or not captcha.anchor_ok

    return ScoreResult(
        ip_quality_score=ip_score,
        captcha_readiness_score=captcha_score,
        overall_score=overall,
        grade=grade_for(overall, hard_bad),
        reason="; ".join([*ip_reasons, *captcha_reasons]),
    )
