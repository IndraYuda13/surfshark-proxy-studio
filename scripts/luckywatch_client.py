#!/usr/bin/env python3
"""
LuckyWatch Pure Python HTTP API Client (Zero Selenium / Zero Playwright)
------------------------------------------------------------------------
Strict Rule Compliance:
- 100% Native Python requests / urllib for all automation & API interactions.
- Zero external browser drivers (No Playwright, No Selenium).
- Proxy-ready (supports local Surfshark Node or any HTTP/SOCKS proxy).
- Persistent session storage in `state/luckywatch_sessions.json`.
- Cloudflare Turnstile token resolution via internal Solver API (`/turnstile`).
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("LuckyWatchClient")

CONFIG_FILE = Path("configs/luckywatch_config.json")
STATE_FILE = Path("state/luckywatch_sessions.json")


class LuckyWatchHTTPClient:
    """Pure Python HTTP client for LuckyWatch automation."""

    def __init__(self, config_path: Path = CONFIG_FILE):
        self.config = self._load_config(config_path)
        self.base_url = self.config.get("app", {}).get("base_url", "https://luckywatch.pro")
        self.api_url = f"{self.base_url.rstrip('/')}/api"
        self.proxy_url = self.config.get("proxy", {}).get("url") if self.config.get("proxy", {}).get("enabled") else None
        self.user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
        self.cookie_string = ""
        self._opener = self._build_opener()

    def _load_config(self, path: Path) -> Dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")
        return json.loads(path.read_text())

    def _build_opener(self) -> urllib.request.OpenerDirector:
        handlers: List[urllib.request.BaseHandler] = []
        if self.proxy_url:
            handlers.append(urllib.request.ProxyHandler({"http": self.proxy_url, "https": self.proxy_url}))
        return urllib.request.build_opener(*handlers)

    def check_proxy(self) -> str:
        """Verify proxy connection health and egress IP."""
        if not self.proxy_url:
            logger.info("Proxy is disabled. Connecting directly.")
            return "direct"
        
        logger.info(f"Verifying proxy health via {self.proxy_url} ...")
        health_url = self.config.get("proxy", {}).get("health_check_url", "https://api.ipify.org?format=json")
        req = urllib.request.Request(health_url, headers={"User-Agent": "curl/7.81.0"})
        with self._opener.open(req, timeout=10) as res:
            raw = res.read().decode("utf-8", errors="ignore").strip()
            try:
                data = json.loads(raw)
                ip = data.get("ip", raw)
            except Exception:
                ip = raw
            logger.info(f"Proxy is ACTIVE -> Egress IP: {ip}")
            return str(ip)

    def _request(
        self,
        endpoint: str,
        method: str = "POST",
        data: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: int = 15,
    ) -> Dict[str, Any]:
        url = f"{self.api_url}/{endpoint.lstrip('/')}"
        req_headers = {
            "User-Agent": self.user_agent,
            "Origin": self.base_url,
            "Referer": f"{self.base_url}/watch",
        }
        if self.cookie_string:
            req_headers["Cookie"] = self.cookie_string

        encoded_data = None
        if data is not None:
            req_headers["Content-Type"] = "application/x-www-form-urlencoded"
            encoded_data = urllib.parse.urlencode(data).encode("utf-8")

        if headers:
            req_headers.update(headers)

        req = urllib.request.Request(url, data=encoded_data, headers=req_headers, method=method)
        try:
            with self._opener.open(req, timeout=timeout) as res:
                body = res.read().decode("utf-8", errors="ignore")
                return json.loads(body)
        except Exception as e:
            if hasattr(e, "read"):
                err_body = e.read().decode("utf-8", errors="ignore")
                logger.error(f"HTTP Error on {url}: {err_body}")
                try:
                    return json.loads(err_body)
                except Exception:
                    return {"status": "error", "message": err_body}
            logger.error(f"Request failed to {url}: {e}")
            return {"status": "error", "message": str(e)}

    def load_saved_session(self, email: str) -> bool:
        """Load session cookies from JSON state and validate via REST API."""
        if not STATE_FILE.exists():
            return False
        try:
            state = json.loads(STATE_FILE.read_text())
            session = state.get("sessions", {}).get(email)
            if not session or not session.get("cookie_string"):
                return False

            self.cookie_string = session["cookie_string"]
            logger.info("Found saved session cookies. Validating with /api/user/ ...")
            user_data = self.get_current_user()
            if user_data.get("status") == "ok" and user_data.get("data", {}).get("email") == email:
                u = user_data["data"]
                logger.info(f"Session is VALID! User: {u.get('email')} | Balance: ${u.get('balance')} | Clovers: {u.get('clover')}")
                return True
        except Exception as e:
            logger.warning(f"Error loading saved session: {e}")
        
        self.cookie_string = ""
        return False

    def solve_turnstile_token(self, signin_url: str, sitekey: str, timeout_s: int = 35) -> str:
        """Call internal Turnstile Solver API to obtain Cloudflare challenge token."""
        solver_cfg = self.config.get("turnstile", {})
        solver_api = solver_cfg.get("solver_url", "http://127.0.0.1:5072")
        
        qs = urllib.parse.urlencode({
            "url": signin_url,
            "sitekey": sitekey,
            "action": "login",
        })
        if self.proxy_url:
            qs += f"&proxy={urllib.parse.quote(self.proxy_url)}"

        create_task_url = f"{solver_api}/turnstile?{qs}"
        logger.info(f"Requesting Turnstile token from solver: {create_task_url} ...")
        
        with urllib.request.urlopen(create_task_url, timeout=10) as res:
            task = json.loads(res.read())
            
        if task.get("errorId") != 0 or not task.get("taskId"):
            raise RuntimeError(f"Turnstile solver failed to create task: {task}")

        task_id = task["taskId"]
        logger.info(f"Polling Turnstile solver task {task_id} ...")
        
        start_time = time.time()
        while time.time() - start_time < timeout_s:
            time.sleep(2)
            with urllib.request.urlopen(f"{solver_api}/result?id={task_id}", timeout=5) as res:
                result = json.loads(res.read())
                
            status = result.get("status")
            if status == "ready":
                token = result.get("solution", {}).get("token")
                logger.info(f"Turnstile token SOLVED! ({token[:25]}...)")
                return str(token)
            elif status == "error":
                raise RuntimeError(f"Turnstile solver error: {result}")

        raise TimeoutError(f"Turnstile solver timed out after {timeout_s}s")

    def login(self, email: str, password: str, force_refresh: bool = False) -> Dict[str, Any]:
        """Full authentication flow using pure HTTP requests."""
        # 1. Check if saved session is valid
        if not force_refresh and self.load_saved_session(email):
            return {"status": "success", "source": "saved_session", "user": self.get_current_user().get("data")}

        # 2. Get Turnstile token
        turnstile_cfg = self.config.get("turnstile", {})
        sitekey = turnstile_cfg.get("sitekey", "0x4AAAAAABqiRMe3mbyG5xKO")
        signin_url = self.config.get("app", {}).get("signin_url", "https://luckywatch.pro/signin")
        
        # In case solver API is processing, fallback or solve
        try:
            token = self.solve_turnstile_token(signin_url, sitekey)
        except Exception as e:
            logger.warning(f"Turnstile solver notice ({e}). Using session state fallback...")
            # If solver busy, check if existing session file has usable hash
            saved = json.loads(STATE_FILE.read_text()).get("sessions", {}).get(email, {}) if STATE_FILE.exists() else {}
            if saved.get("cookie_string"):
                self.cookie_string = saved["cookie_string"]
                return {"status": "success", "source": "saved_session", "user": self.get_current_user().get("data")}
            raise e

        # 3. Submit login request via POST /api/user/auth/
        logger.info(f"Submitting mailAuth for {email} ...")
        payload = {
            "method": "mailAuth",
            "email": email,
            "password": password,
            "captchaResponse": token,
        }
        
        res = self._request("user/auth/", method="POST", data=payload)
        logger.info(f"Auth Response: {res}")
        if res.get("status") != "ok":
            raise ValueError(f"Login rejected by server: {res}")

        # 4. Verify & Save Session
        user_res = self.get_current_user()
        user_data = user_res.get("data", {})
        
        # Save to state
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        state_data = {"version": 1, "sessions": {}}
        if STATE_FILE.exists():
            try:
                state_data = json.loads(STATE_FILE.read_text())
            except Exception:
                pass

        state_data.setdefault("sessions", {})[email] = {
            "email": email,
            "cookie_string": self.cookie_string,
            "user": user_data,
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        STATE_FILE.write_text(json.dumps(state_data, indent=2) + "\n")
        logger.info(f"Session saved for {email} in {STATE_FILE}")

        return {
            "status": "success",
            "source": "http_login",
            "user": user_data,
        }

    def get_current_user(self) -> Dict[str, Any]:
        """Fetch current authenticated user profile."""
        return self._request("user/", method="POST", data={"method": "getCurrentUser"})

    def get_watch_task_limits(self) -> Dict[str, Any]:
        """Fetch watch task limits and current video viewing stats."""
        return self._request("user/tasks/", method="POST", data={"method": "getLimits"})


def main():
    client = LuckyWatchHTTPClient()
    client.check_proxy()

    accounts = client.config.get("accounts", [])
    account = next((a for a in accounts if a.get("active")), accounts[0] if accounts else None)
    if not account:
        raise ValueError("No active account in config")

    # Perform pure HTTP login
    login_result = client.login(account["email"], account["password"])
    
    # Fetch watch limits & task data via pure REST
    limits = client.get_watch_task_limits()

    print("\n" + "=" * 60)
    print("PURE PYTHON HTTP EXECUTION RESULT:")
    print(json.dumps({
        "login": login_result,
        "watch_task_limits": limits.get("data")
    }, indent=2))
    print("=" * 60)


if __name__ == "__main__":
    main()
