#!/usr/bin/env python3
"""
LuckyWatch Automated Login & Session Persister
----------------------------------------------
1. Checks if a valid saved session exists in `state/luckywatch_sessions.json`.
2. If session is still active via direct REST API, uses saved cookies (zero browser overhead!).
3. If session expired or missing:
   - Verifies proxy connectivity.
   - Launches stealth Camoufox session.
   - Solves Cloudflare Turnstile token.
   - Submits `mailAuth` with `captchaResponse`.
   - Captures cookies (`hash`, `signed`, `i18n_language`) and persists them to JSON file.
4. Returns current authenticated user state (ID, email, balance, clover coins, partner code).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

# Set Playwright / Camoufox browser binaries path
if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/root/.cache/ms-playwright"

from camoufox.async_api import AsyncCamoufox

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("LuckyWatch")

STATE_FILE = Path("state/luckywatch_sessions.json")
CONFIG_FILE = Path("configs/luckywatch_config.json")


def load_config(config_path: Path = CONFIG_FILE) -> Dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found at: {config_path}")
    return json.loads(config_path.read_text())


def load_saved_session(email: str) -> Optional[Dict[str, Any]]:
    if not STATE_FILE.exists():
        return None
    try:
        data = json.loads(STATE_FILE.read_text())
        return data.get("sessions", {}).get(email)
    except Exception:
        return None


def save_session(email: str, cookies: list[dict], user_data: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    state = {"version": 1, "sessions": {}}
    if STATE_FILE.exists():
        try:
            state = json.loads(STATE_FILE.read_text())
            if not isinstance(state.get("sessions"), dict):
                state["sessions"] = {}
        except Exception:
            pass

    cookie_dict = {c["name"]: c["value"] for c in cookies}
    cookie_str = "; ".join([f"{k}={v}" for k, v in cookie_dict.items()])

    state["sessions"][email] = {
        "email": email,
        "cookie_string": cookie_str,
        "cookies": cookies,
        "user": user_data,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "expires_at": int(time.time()) + 30 * 86400,
    }
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n")
    logger.info(f"Saved session for {email} to {STATE_FILE}")


def test_session_api(cookie_str: str, proxy_url: Optional[str] = None) -> Optional[Dict[str, Any]]:
    try:
        handlers = []
        if proxy_url:
            handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(
            "https://luckywatch.pro/api/user/",
            data=b"method=getCurrentUser",
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Content-Type": "application/x-www-form-urlencoded",
                "Cookie": cookie_str,
                "Origin": "https://luckywatch.pro",
                "Referer": "https://luckywatch.pro/watch",
            },
        )
        with opener.open(req, timeout=10) as res:
            data = json.loads(res.read())
            if data.get("status") == "ok" and isinstance(data.get("data"), dict):
                return data["data"]
    except Exception as e:
        logger.debug(f"Saved session validation check: {e}")
    return None


def check_proxy_health(proxy_url: str, health_url: str = "https://api.ipify.org?format=json") -> str:
    logger.info(f"Checking proxy health via {proxy_url} ...")
    proxy_handler = urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
    opener = urllib.request.build_opener(proxy_handler)
    req = urllib.request.Request(health_url, headers={"User-Agent": "curl/7.81.0"})
    with opener.open(req, timeout=10) as res:
        raw = res.read().decode("utf-8", errors="ignore").strip()
        try:
            data = json.loads(raw)
            ip = data.get("ip", raw)
        except Exception:
            ip = raw
        logger.info(f"Proxy is ACTIVE -> Egress IP: {ip}")
        return str(ip)


async def perform_browser_login(
    email: str,
    password: str,
    proxy_url: Optional[str],
    app_cfg: dict,
    output_screenshot: str = "artifacts/luckywatch_watch_success.png",
) -> Dict[str, Any]:
    signin_url = app_cfg.get("signin_url", "https://luckywatch.pro/signin")
    watch_url = app_cfg.get("watch_url", "https://luckywatch.pro/watch")
    headless = app_cfg.get("headless", True)
    proxy_opts = {"server": proxy_url} if proxy_url else None

    logger.info(f"Launching stealth browser (Headless: {headless}) for fresh login ...")
    async with AsyncCamoufox(headless=headless, geoip=False, proxy=proxy_opts) as browser:
        context = await browser.new_context()
        page = await context.new_page()

        logger.info(f"Step 1: Navigating to {signin_url} ...")
        await page.goto(signin_url, wait_until="networkidle")
        await asyncio.sleep(2)

        logger.info("Step 2: Solving Cloudflare Turnstile token ...")
        turnstile_token = ""
        for sec in range(25):
            await asyncio.sleep(1)
            turnstile_token = await page.evaluate(
                '() => document.querySelector("input[name=cf-turnstile-response]")?.value || (window.turnstile ? window.turnstile.getResponse() : "") || ""'
            )
            if turnstile_token:
                logger.info(f"Turnstile token ready in {sec+1}s: {turnstile_token[:30]}...")
                break
            if sec in (3, 7):
                await page.evaluate('() => { if (window.turnstile) try { window.turnstile.execute(); } catch(e){} }')

        if not turnstile_token:
            raise TimeoutError("Failed to acquire Cloudflare Turnstile token")

        logger.info(f"Step 3: Authenticating {email} with captchaResponse ...")
        login_res = await page.evaluate(
            '''async ({ email, password, captchaToken }) => {
                const formData = new URLSearchParams();
                formData.append('method', 'mailAuth');
                formData.append('email', email);
                formData.append('password', password);
                formData.append('captchaResponse', captchaToken);
                
                const res = await fetch('/api/user/auth/', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                    body: formData.toString()
                });
                return await res.json();
            }''',
            {"email": email, "password": password, "captchaToken": turnstile_token},
        )

        logger.info(f"Login Response: {login_res}")
        if login_res.get("status") != "ok":
            raise ValueError(f"Login failed from server: {login_res}")

        logger.info(f"Step 4: Navigating to {watch_url} & capturing session ...")
        await page.goto(watch_url, wait_until="networkidle")
        await asyncio.sleep(3)

        # Capture cookies
        cookies = await context.cookies()
        
        # Capture screenshot
        Path(output_screenshot).parent.mkdir(parents=True, exist_ok=True)
        await page.screenshot(path=output_screenshot)
        logger.info(f"Saved screenshot to: {output_screenshot}")

        # Fetch current user state via REST
        cookie_str = "; ".join([f"{c['name']}={c['value']}" for c in cookies])
        user_data = test_session_api(cookie_str, proxy_url=proxy_url) or {}

        # Save cookies to persistent state
        save_session(email, cookies, user_data)

        return {
            "status": "success",
            "source": "fresh_browser_login",
            "email": email,
            "user": user_data,
            "cookies_saved": len(cookies),
            "screenshot": str(Path(output_screenshot).resolve()),
        }


def get_authenticated_session(force_refresh: bool = False) -> Dict[str, Any]:
    config = load_config()
    proxy_cfg = config.get("proxy", {})
    proxy_url = proxy_cfg.get("url") if proxy_cfg.get("enabled") else None
    
    if proxy_url:
        check_proxy_health(proxy_url, proxy_cfg.get("health_check_url", "https://api.ipify.org?format=json"))

    accounts = config.get("accounts", [])
    active_account = next((acc for acc in accounts if acc.get("active")), accounts[0] if accounts else None)
    if not active_account:
        raise ValueError("No active account configured in configs/luckywatch_config.json")

    email = active_account["email"]
    password = active_account["password"]

    # 1. Try saved session first (fast-path REST API)
    if not force_refresh:
        saved = load_saved_session(email)
        if saved and saved.get("cookie_string"):
            logger.info("Found saved session cookies. Validating with REST API...")
            user_data = test_session_api(saved["cookie_string"], proxy_url=proxy_url)
            if user_data:
                logger.info(f"Session is VALID! User: {user_data.get('email')} | Balance: ${user_data.get('balance')} | Clovers: {user_data.get('clover')}")
                return {
                    "status": "success",
                    "source": "cached_session",
                    "email": email,
                    "user": user_data,
                    "cookie_string": saved["cookie_string"],
                }
            logger.warning("Saved session expired or invalid. Re-authenticating via browser...")

    # 2. Fresh browser login & cookie extraction
    return asyncio.run(
        perform_browser_login(
            email=email,
            password=password,
            proxy_url=proxy_url,
            app_cfg=config.get("app", {}),
        )
    )


def main():
    res = get_authenticated_session()
    print("\n" + "=" * 60)
    print("LUCKYWATCH AUTHENTICATION RESULT:")
    print(json.dumps(res, indent=2))
    print("=" * 60)


if __name__ == "__main__":
    main()
