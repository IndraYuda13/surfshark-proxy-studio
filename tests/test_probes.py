from proxy_studio.probes.ip_api import parse_ip_api
from proxy_studio.probes.proxycheck import parse_proxycheck
from proxy_studio.probes.recaptcha import parse_recaptcha_anchor


def test_parse_ip_api():
    data = {
        "query": "182.10.131.48",
        "country": "Indonesia",
        "countryCode": "ID",
        "regionName": "West Java",
        "city": "Bandung",
        "isp": "PT Telekomunikasi Selular Indonesia",
        "org": "",
        "as": "AS23693 PT. Telekomunikasi Selular",
        "proxy": False,
        "hosting": False,
        "mobile": True,
    }

    result = parse_ip_api(data)

    assert result.ip == "182.10.131.48"
    assert result.proxy is False
    assert result.hosting is False
    assert result.mobile is True


def test_parse_proxycheck():
    ip = "138.199.60.173"
    data = {
        "status": "ok",
        ip: {
            "proxy": "yes",
            "type": "VPN",
            "risk": "66",
            "provider": "Datacamp Limited",
            "organisation": "Cdnext SGP",
            "asn": "AS212238",
        },
    }

    result = parse_proxycheck(ip, data)

    assert result.proxy is True
    assert result.proxy_type == "VPN"
    assert result.risk == 66
    assert result.asn == "AS212238"


def test_parse_recaptcha_anchor_detects_clean_anchor():
    html = '<title>reCAPTCHA</title><input type="hidden" id="recaptcha-token" value="abc">'

    result = parse_recaptcha_anchor(html)

    assert result.sorry_block is False
    assert result.unusual_traffic is False
    assert result.token_field is True


def test_parse_recaptcha_anchor_detects_sorry():
    html = "/sorry/index?continue=https://www.google.com/recaptcha"

    result = parse_recaptcha_anchor(html)

    assert result.sorry_block is True
    assert result.token_field is False
