from proxy_studio.scoring import (
    CaptchaProbeResult,
    IpProbeResult,
    grade_for,
    score_captcha_ready,
    score_ip_quality,
    score_proxy,
)


def test_clean_low_risk_proxy_scores_usable_or_better():
    ip = IpProbeResult(
        proxy=False,
        hosting=False,
        mobile=False,
        risk=12,
        proxy_type="Business",
        latency_ms=1200,
    )
    captcha = CaptchaProbeResult(
        api_js_ok=True,
        anchor_ok=True,
        sorry_block=False,
        unusual_traffic=False,
        token_field=True,
        latency_ms=900,
    )

    result = score_proxy(ip, captcha)

    assert result.ip_quality_score >= 60
    assert result.captcha_readiness_score == 100
    assert result.overall_score >= 70
    assert result.grade in {"✅ usable", "⭐ excellent"}


def test_vpn_high_risk_proxy_is_bad_or_risky():
    ip = IpProbeResult(
        proxy=True,
        hosting=True,
        mobile=False,
        risk=66,
        proxy_type="VPN",
        latency_ms=800,
    )
    captcha = CaptchaProbeResult(
        api_js_ok=True,
        anchor_ok=True,
        sorry_block=False,
        unusual_traffic=False,
        token_field=True,
        latency_ms=900,
    )

    result = score_proxy(ip, captcha)

    assert result.ip_quality_score < 25
    assert result.grade in {"⚠️ risky", "⛔ bad"}
    assert "hosting=true" in result.reason


def clean_ip(**overrides):
    values = {
        "proxy": False,
        "hosting": False,
        "mobile": False,
        "risk": 12,
        "proxy_type": "Business",
        "latency_ms": 1200,
    }
    values.update(overrides)
    return IpProbeResult(**values)


def clean_captcha(**overrides):
    values = {
        "api_js_ok": True,
        "anchor_ok": True,
        "sorry_block": False,
        "unusual_traffic": False,
        "token_field": True,
        "latency_ms": 900,
    }
    values.update(overrides)
    return CaptchaProbeResult(**values)


def test_recaptcha_sorry_is_hard_bad():
    result = score_proxy(
        clean_ip(mobile=True, risk=8, proxy_type="Mobile", latency_ms=1100),
        clean_captcha(sorry_block=True, token_field=False),
    )

    assert result.captcha_readiness_score == 0
    assert result.grade == "⛔ bad"


def test_anchor_blocked_is_zero_readiness_and_hard_bad():
    result = score_proxy(clean_ip(), clean_captcha(anchor_ok=False))

    assert result.captcha_readiness_score == 0
    assert result.grade == "⛔ bad"
    assert "anchor_ok=false" in result.reason


def test_unusual_traffic_is_zero_readiness_and_hard_bad():
    result = score_proxy(clean_ip(), clean_captcha(unusual_traffic=True))

    assert result.captcha_readiness_score == 0
    assert result.grade == "⛔ bad"
    assert "unusual_traffic=true" in result.reason


def test_latency_above_5000_applies_penalty():
    fast_ip_score, _ = score_ip_quality(clean_ip(risk=40, latency_ms=5000))
    slow_ip_score, slow_ip_reasons = score_ip_quality(clean_ip(risk=40, latency_ms=5001))
    fast_captcha_score, _ = score_captcha_ready(clean_captcha(latency_ms=5000))
    slow_captcha_score, slow_captcha_reasons = score_captcha_ready(
        clean_captcha(latency_ms=5001)
    )

    assert slow_ip_score == fast_ip_score - 10
    assert "ip_latency>5000" in slow_ip_reasons
    assert slow_captcha_score == fast_captcha_score - 10
    assert "captcha_latency>5000" in slow_captcha_reasons


def test_proxy_type_normalization_penalizes_whitespace_padded_vpn():
    normal_score, _ = score_ip_quality(clean_ip(risk=40, proxy_type="Business"))
    vpn_score, reasons = score_ip_quality(clean_ip(risk=40, proxy_type=" vpn "))

    assert vpn_score == normal_score - 25
    assert "proxy_type=vpn" in reasons


def test_grade_for_thresholds():
    assert grade_for(24, hard_bad=False) == "⛔ bad"
    assert grade_for(25, hard_bad=False) == "⚠️ risky"
    assert grade_for(54, hard_bad=False) == "⚠️ risky"
    assert grade_for(55, hard_bad=False) == "✅ usable"
    assert grade_for(79, hard_bad=False) == "✅ usable"
    assert grade_for(80, hard_bad=False) == "⭐ excellent"
    assert grade_for(100, hard_bad=True) == "⛔ bad"
