from proxy_studio.scoring import CaptchaProbeResult, IpProbeResult, score_proxy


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


def test_recaptcha_sorry_is_hard_bad():
    ip = IpProbeResult(
        proxy=False,
        hosting=False,
        mobile=True,
        risk=8,
        proxy_type="Mobile",
        latency_ms=1100,
    )
    captcha = CaptchaProbeResult(
        api_js_ok=True,
        anchor_ok=True,
        sorry_block=True,
        unusual_traffic=False,
        token_field=False,
        latency_ms=900,
    )

    result = score_proxy(ip, captcha)

    assert result.captcha_readiness_score == 0
    assert result.grade == "⛔ bad"
