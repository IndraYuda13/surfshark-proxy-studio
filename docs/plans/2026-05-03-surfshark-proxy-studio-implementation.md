# Surfshark Proxy Studio Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an MVP Surfshark-only proxy pool with 5 Docker VPN nodes, local proxy ports, scanner scoring, API/CLI export, and leak-safe node behavior.

**Architecture:** Create a new Python project at `projects/surfshark-proxy-studio`. Keep boundaries small: config/database/scoring/probes/services/API/CLI. Docker Compose runs 5 OpenVPN proxy nodes plus a manager service; the manager scans node proxy ports and exposes filtered/exportable results.

**Tech Stack:** Python 3.12, FastAPI, Typer, SQLite, SQLAlchemy, pytest, httpx/requests, Docker Compose, OpenVPN, 3proxy.

---

## File Map

Create project root: `projects/surfshark-proxy-studio/`

- `pyproject.toml`: package metadata, dependencies, test config.
- `.gitignore`: ignore venv, data DB, Surfshark credentials/configs, runtime logs.
- `README.md`: operator usage and secret setup.
- `CHANGE_NOTES.md`: project change log.
- `configs/nodes.example.yaml`: safe 5-node example config.
- `configs/nodes.yaml`: ignored runtime config copied from example.
- `secrets/.gitkeep`: keeps secret folder but not secret files.
- `data/.gitkeep`: keeps data folder but not DB.
- `docker-compose.yml`: manager plus 5 Surfshark node services.
- `docker/node/Dockerfile`: OpenVPN + 3proxy node image.
- `docker/node/entrypoint.sh`: starts OpenVPN, enforces kill-switch, starts 3proxy.
- `docker/node/3proxy.cfg.template`: proxy config template.
- `src/proxy_studio/config.py`: config models and YAML loader.
- `src/proxy_studio/db.py`: SQLite engine/session and table initialization.
- `src/proxy_studio/models.py`: SQLAlchemy ORM models.
- `src/proxy_studio/schemas.py`: response dataclasses/Pydantic models.
- `src/proxy_studio/scoring.py`: generic IP/captcha scoring.
- `src/proxy_studio/probes/ip_api.py`: ip-api probe and parser.
- `src/proxy_studio/probes/proxycheck.py`: proxycheck probe and parser.
- `src/proxy_studio/probes/recaptcha.py`: generic reCAPTCHA readiness probe.
- `src/proxy_studio/services/scanner.py`: scan all enabled nodes and persist observations/scores.
- `src/proxy_studio/services/nodes.py`: restart/rotate/enable/disable node operations.
- `src/proxy_studio/services/query.py`: filter and export scored proxies.
- `src/proxy_studio/api.py`: FastAPI app.
- `src/proxy_studio/cli.py`: Typer CLI.
- `tests/`: unit and integration tests.

## Task 1: Scaffold project and config loader

**Files:**
- Create: `projects/surfshark-proxy-studio/pyproject.toml`
- Create: `projects/surfshark-proxy-studio/.gitignore`
- Create: `projects/surfshark-proxy-studio/configs/nodes.example.yaml`
- Create: `projects/surfshark-proxy-studio/secrets/.gitkeep`
- Create: `projects/surfshark-proxy-studio/data/.gitkeep`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/__init__.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/config.py`
- Test: `projects/surfshark-proxy-studio/tests/test_config.py`

- [ ] **Step 1: Create project directories**

Run:

```bash
cd /root/.openclaw/workspace
mkdir -p projects/surfshark-proxy-studio/{configs,secrets,data,src/proxy_studio,tests,docker/node}
```

Expected: directories exist.

- [ ] **Step 2: Write `pyproject.toml`**

Create `projects/surfshark-proxy-studio/pyproject.toml`:

```toml
[project]
name = "surfshark-proxy-studio"
version = "0.1.0"
description = "Surfshark-only proxy pool scanner and manager"
requires-python = ">=3.12"
dependencies = [
  "fastapi>=0.115",
  "uvicorn[standard]>=0.30",
  "typer>=0.12",
  "pydantic>=2.8",
  "PyYAML>=6.0",
  "SQLAlchemy>=2.0",
  "requests>=2.32",
]

[project.optional-dependencies]
dev = ["pytest>=8.0", "httpx>=0.27"]

[project.scripts]
proxy-studio = "proxy_studio.cli:app"

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 3: Write `.gitignore`**

Create `projects/surfshark-proxy-studio/.gitignore`:

```gitignore
.venv/
__pycache__/
*.pyc
*.sqlite
*.db
data/*.sqlite
data/*.db
configs/nodes.yaml
configs/surfshark/*.ovpn
secrets/*
!secrets/.gitkeep
logs/
.env
```

- [ ] **Step 4: Write node example config**

Create `projects/surfshark-proxy-studio/configs/nodes.example.yaml`:

```yaml
manager:
  bind_host: "127.0.0.1"
  bind_port: 8808
  database_url: "sqlite:///data/proxy-studio.sqlite"
  scan_timeout_seconds: 30
  recaptcha_sitekey: "6LdnVw4qAAAAAFPMxvegAK9JcBflI-0tb8YKMxZU"
  recaptcha_page_url: "https://claimcoin.in/faucet"

nodes:
  - id: "surfshark-node-01"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31001"
    socks_proxy: "socks5://127.0.0.1:32001"
    ovpn_profile: "configs/surfshark/node-01.ovpn"
    rotation_mode: "reconnect_profile"
    rotation_range: "country"
    rotation_interval_seconds: 300
    enabled: true
  - id: "surfshark-node-02"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31002"
    socks_proxy: "socks5://127.0.0.1:32002"
    ovpn_profile: "configs/surfshark/node-02.ovpn"
    rotation_mode: "reconnect_profile"
    rotation_range: "country"
    rotation_interval_seconds: 300
    enabled: true
  - id: "surfshark-node-03"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31003"
    socks_proxy: "socks5://127.0.0.1:32003"
    ovpn_profile: "configs/surfshark/node-03.ovpn"
    rotation_mode: "reconnect_profile"
    rotation_range: "country"
    rotation_interval_seconds: 300
    enabled: true
  - id: "surfshark-node-04"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31004"
    socks_proxy: "socks5://127.0.0.1:32004"
    ovpn_profile: "configs/surfshark/node-04.ovpn"
    rotation_mode: "reconnect_profile"
    rotation_range: "country"
    rotation_interval_seconds: 300
    enabled: true
  - id: "surfshark-node-05"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31005"
    socks_proxy: "socks5://127.0.0.1:32005"
    ovpn_profile: "configs/surfshark/node-05.ovpn"
    rotation_mode: "reconnect_profile"
    rotation_range: "country"
    rotation_interval_seconds: 300
    enabled: true
```

- [ ] **Step 5: Write failing config tests**

Create `projects/surfshark-proxy-studio/tests/test_config.py`:

```python
from pathlib import Path

from proxy_studio.config import load_config


def test_load_example_config_has_five_nodes():
    cfg = load_config(Path("configs/nodes.example.yaml"))
    assert cfg.manager.bind_host == "127.0.0.1"
    assert cfg.manager.bind_port == 8808
    assert len(cfg.nodes) == 5
    assert cfg.nodes[0].id == "surfshark-node-01"
    assert cfg.nodes[0].http_proxy == "http://127.0.0.1:31001"
    assert cfg.nodes[0].rotation_mode == "reconnect_profile"


def test_load_config_rejects_duplicate_node_ids(tmp_path):
    path = tmp_path / "nodes.yaml"
    path.write_text(
        """
manager:
  bind_host: "127.0.0.1"
  bind_port: 8808
  database_url: "sqlite:///data/test.sqlite"
nodes:
  - id: "dup"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31001"
    enabled: true
  - id: "dup"
    provider: "surfshark"
    http_proxy: "http://127.0.0.1:31002"
    enabled: true
"""
    )
    try:
        load_config(path)
    except ValueError as exc:
        assert "duplicate node id" in str(exc)
    else:
        raise AssertionError("expected duplicate node id rejection")
```

- [ ] **Step 6: Run tests to verify failure**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
pytest tests/test_config.py -v
```

Expected: FAIL because `proxy_studio.config` does not exist.

- [ ] **Step 7: Implement config loader**

Create `projects/surfshark-proxy-studio/src/proxy_studio/__init__.py`:

```python
__all__ = ["__version__"]
__version__ = "0.1.0"
```

Create `projects/surfshark-proxy-studio/src/proxy_studio/config.py`:

```python
from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class ManagerConfig(BaseModel):
    bind_host: str = "127.0.0.1"
    bind_port: int = 8808
    database_url: str = "sqlite:///data/proxy-studio.sqlite"
    scan_timeout_seconds: int = 30
    recaptcha_sitekey: str = "6LdnVw4qAAAAAFPMxvegAK9JcBflI-0tb8YKMxZU"
    recaptcha_page_url: str = "https://claimcoin.in/faucet"


class NodeConfig(BaseModel):
    id: str
    provider: Literal["surfshark"] = "surfshark"
    http_proxy: str
    socks_proxy: str | None = None
    ovpn_profile: str | None = None
    rotation_mode: Literal["none", "reconnect_same_profile", "reconnect_profile", "app_native"] = "reconnect_profile"
    rotation_range: Literal["city", "country", "region", "worldwide"] = "country"
    rotation_interval_seconds: int = 300
    enabled: bool = True


class AppConfig(BaseModel):
    manager: ManagerConfig = Field(default_factory=ManagerConfig)
    nodes: list[NodeConfig]


def load_config(path: Path | str) -> AppConfig:
    config_path = Path(path)
    data = yaml.safe_load(config_path.read_text()) or {}
    cfg = AppConfig.model_validate(data)
    seen: set[str] = set()
    for node in cfg.nodes:
        if node.id in seen:
            raise ValueError(f"duplicate node id: {node.id}")
        seen.add(node.id)
    return cfg
```

- [ ] **Step 8: Run config tests**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_config.py -v
```

Expected: 2 passed.

- [ ] **Step 9: Commit scaffold task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: scaffold surfshark proxy studio config" || true
```

Expected: commit created if this project is inside a git repo; otherwise no-op.

## Task 2: Database models and initialization

**Files:**
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/models.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/db.py`
- Test: `projects/surfshark-proxy-studio/tests/test_db.py`

- [ ] **Step 1: Write failing DB tests**

Create `projects/surfshark-proxy-studio/tests/test_db.py`:

```python
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score


def test_init_db_creates_and_persists_node(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'test.sqlite'}"
    init_db(db_url)
    with session_scope(db_url) as session:
        session.add(Node(node_id="surfshark-node-01", provider="surfshark", http_proxy="http://127.0.0.1:31001"))
    with session_scope(db_url) as session:
        node = session.query(Node).filter_by(node_id="surfshark-node-01").one()
        assert node.provider == "surfshark"
        assert node.status == "unknown"


def test_observation_and_score_relationship(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'test.sqlite'}"
    init_db(db_url)
    with session_scope(db_url) as session:
        session.add(Node(node_id="surfshark-node-01", provider="surfshark", http_proxy="http://127.0.0.1:31001"))
        session.add(Observation(node_id="surfshark-node-01", ip="1.2.3.4", country="ID", proxy_flag=False, hosting_flag=False, mobile_flag=False, proxycheck_risk=12))
        session.add(Score(node_id="surfshark-node-01", ip="1.2.3.4", ip_quality_score=72, captcha_readiness_score=90, overall_score=77, grade="✅ usable", reason="ok"))
    with session_scope(db_url) as session:
        assert session.query(Observation).count() == 1
        assert session.query(Score).one().grade == "✅ usable"
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_db.py -v
```

Expected: FAIL because DB modules do not exist.

- [ ] **Step 3: Implement ORM models**

Create `projects/surfshark-proxy-studio/src/proxy_studio/models.py`:

```python
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Node(Base):
    __tablename__ = "nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    node_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    provider: Mapped[str] = mapped_column(String(40), default="surfshark")
    http_proxy: Mapped[str] = mapped_column(String(255))
    socks_proxy: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ovpn_profile: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(40), default="unknown")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    node_id: Mapped[str] = mapped_column(String(80), index=True)
    ip: Mapped[str | None] = mapped_column(String(80), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    country_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    region: Mapped[str | None] = mapped_column(String(80), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    asn: Mapped[str | None] = mapped_column(String(120), nullable=True)
    isp: Mapped[str | None] = mapped_column(String(255), nullable=True)
    org: Mapped[str | None] = mapped_column(String(255), nullable=True)
    proxy_flag: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hosting_flag: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    mobile_flag: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    proxycheck_proxy: Mapped[str | None] = mapped_column(String(20), nullable=True)
    proxycheck_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    proxycheck_risk: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CaptchaCheck(Base):
    __tablename__ = "captcha_checks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    node_id: Mapped[str] = mapped_column(String(80), index=True)
    api_js_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    anchor_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    sorry_block: Mapped[bool] = mapped_column(Boolean, default=False)
    unusual_traffic: Mapped[bool] = mapped_column(Boolean, default=False)
    token_field: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Score(Base):
    __tablename__ = "scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    node_id: Mapped[str] = mapped_column(String(80), index=True)
    ip: Mapped[str | None] = mapped_column(String(80), nullable=True)
    ip_quality_score: Mapped[int] = mapped_column(Integer)
    captcha_readiness_score: Mapped[int] = mapped_column(Integer)
    overall_score: Mapped[int] = mapped_column(Integer)
    grade: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    node_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(80))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
```

- [ ] **Step 4: Implement DB helpers**

Create `projects/surfshark-proxy-studio/src/proxy_studio/db.py`:

```python
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from proxy_studio.models import Base


def _sqlite_path_from_url(database_url: str) -> Path | None:
    if not database_url.startswith("sqlite:///"):
        return None
    return Path(database_url.removeprefix("sqlite:///"))


def engine_for(database_url: str):
    path = _sqlite_path_from_url(database_url)
    if path is not None and str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(database_url, future=True)


def init_db(database_url: str) -> None:
    engine = engine_for(database_url)
    Base.metadata.create_all(engine)


@contextmanager
def session_scope(database_url: str) -> Iterator[Session]:
    engine = engine_for(database_url)
    SessionLocal = sessionmaker(bind=engine, future=True)
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
```

- [ ] **Step 5: Run DB tests**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_db.py -v
```

Expected: 2 passed.

- [ ] **Step 6: Commit DB task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: add proxy studio database models" || true
```

## Task 3: Scoring engine

**Files:**
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/scoring.py`
- Test: `projects/surfshark-proxy-studio/tests/test_scoring.py`

- [ ] **Step 1: Write failing scoring tests**

Create `projects/surfshark-proxy-studio/tests/test_scoring.py`:

```python
from proxy_studio.scoring import CaptchaProbeResult, IpProbeResult, score_proxy


def test_clean_low_risk_proxy_scores_usable_or_better():
    result = score_proxy(
        IpProbeResult(proxy=False, hosting=False, mobile=False, risk=12, proxy_type="Business", latency_ms=1200),
        CaptchaProbeResult(api_js_ok=True, anchor_ok=True, sorry_block=False, unusual_traffic=False, token_field=True, latency_ms=900),
    )
    assert result.ip_quality_score >= 60
    assert result.captcha_readiness_score == 100
    assert result.overall_score >= 70
    assert result.grade in {"✅ usable", "⭐ excellent"}


def test_vpn_high_risk_proxy_is_bad_or_risky():
    result = score_proxy(
        IpProbeResult(proxy=True, hosting=True, mobile=False, risk=66, proxy_type="VPN", latency_ms=800),
        CaptchaProbeResult(api_js_ok=True, anchor_ok=True, sorry_block=False, unusual_traffic=False, token_field=True, latency_ms=900),
    )
    assert result.ip_quality_score < 25
    assert result.grade in {"⚠️ risky", "⛔ bad"}
    assert "hosting=true" in result.reason


def test_recaptcha_sorry_is_hard_bad():
    result = score_proxy(
        IpProbeResult(proxy=False, hosting=False, mobile=True, risk=0, proxy_type="Business", latency_ms=800),
        CaptchaProbeResult(api_js_ok=True, anchor_ok=True, sorry_block=True, unusual_traffic=False, token_field=False, latency_ms=900),
    )
    assert result.captcha_readiness_score == 0
    assert result.grade == "⛔ bad"
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_scoring.py -v
```

Expected: FAIL because scoring module does not exist.

- [ ] **Step 3: Implement scoring**

Create `projects/surfshark-proxy-studio/src/proxy_studio/scoring.py`:

```python
from __future__ import annotations

from dataclasses import dataclass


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


def clamp(value: int, low: int = 0, high: int = 100) -> int:
    return max(low, min(high, value))


def score_ip_quality(ip: IpProbeResult) -> tuple[int, list[str]]:
    score = 50
    reasons: list[str] = []
    if ip.proxy is False:
        score += 25
        reasons.append("proxy=false")
    elif ip.proxy is True:
        score -= 25
        reasons.append("proxy=true")
    if ip.hosting is False:
        score += 25
        reasons.append("hosting=false")
    elif ip.hosting is True:
        score -= 35
        reasons.append("hosting=true")
    if ip.mobile is True:
        score += 25
        reasons.append("mobile=true")
    elif ip.mobile is False:
        reasons.append("mobile=false")
    if ip.risk is not None:
        if ip.risk <= 10:
            score += 25
            reasons.append("risk<=10")
        elif ip.risk <= 30:
            score += 10
            reasons.append("risk<=30")
        elif ip.risk <= 60:
            score -= 20
            reasons.append("risk<=60")
        else:
            score -= 40
            reasons.append("risk>60")
    if (ip.proxy_type or "").lower() == "vpn":
        score -= 25
        reasons.append("type=VPN")
    if ip.latency_ms is not None and ip.latency_ms > 5000:
        score -= 10
        reasons.append("latency>5s")
    return clamp(score), reasons


def score_captcha_ready(captcha: CaptchaProbeResult) -> tuple[int, list[str]]:
    reasons: list[str] = []
    if captcha.sorry_block:
        return 0, ["recaptcha /sorry/ block"]
    if captcha.unusual_traffic:
        return 0, ["recaptcha unusual traffic"]
    score = 0
    if captcha.api_js_ok:
        score += 30
        reasons.append("api.js=ok")
    if captcha.anchor_ok:
        score += 30
        reasons.append("anchor=ok")
    if captcha.token_field:
        score += 40
        reasons.append("token_field=present")
    if captcha.latency_ms is not None and captcha.latency_ms > 5000:
        score -= 10
        reasons.append("captcha_latency>5s")
    if captcha.failure_reason:
        reasons.append(captcha.failure_reason)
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
    overall = round((ip_score * 0.7) + (captcha_score * 0.3))
    hard_bad = captcha.sorry_block or captcha.unusual_traffic or not captcha.anchor_ok
    grade = grade_for(overall, hard_bad)
    reason = "; ".join(ip_reasons + captcha_reasons)
    return ScoreResult(ip_score, captcha_score, overall, grade, reason)
```

- [ ] **Step 4: Run scoring tests**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_scoring.py -v
```

Expected: 3 passed.

- [ ] **Step 5: Commit scoring task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: add generic proxy scoring" || true
```

## Task 4: Probe clients

**Files:**
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/probes/__init__.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/probes/ip_api.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/probes/proxycheck.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/probes/recaptcha.py`
- Test: `projects/surfshark-proxy-studio/tests/test_probes.py`

- [ ] **Step 1: Write parser tests**

Create `projects/surfshark-proxy-studio/tests/test_probes.py`:

```python
from proxy_studio.probes.ip_api import parse_ip_api
from proxy_studio.probes.proxycheck import parse_proxycheck
from proxy_studio.probes.recaptcha import parse_recaptcha_anchor


def test_parse_ip_api():
    parsed = parse_ip_api({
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
    })
    assert parsed.ip == "182.10.131.48"
    assert parsed.proxy is False
    assert parsed.hosting is False
    assert parsed.mobile is True


def test_parse_proxycheck():
    parsed = parse_proxycheck("138.199.60.173", {
        "status": "ok",
        "138.199.60.173": {
            "proxy": "yes",
            "type": "VPN",
            "risk": 66,
            "provider": "Datacamp Limited",
            "organisation": "Cdnext SGP",
            "asn": "AS212238",
        }
    })
    assert parsed.proxy == "yes"
    assert parsed.proxy_type == "VPN"
    assert parsed.risk == 66
    assert parsed.asn == "AS212238"


def test_parse_recaptcha_anchor_detects_clean_anchor():
    result = parse_recaptcha_anchor('<title>reCAPTCHA</title><input type="hidden" id="recaptcha-token" value="abc">')
    assert result.sorry_block is False
    assert result.unusual_traffic is False
    assert result.token_field is True


def test_parse_recaptcha_anchor_detects_sorry():
    result = parse_recaptcha_anchor('/sorry/index?continue=https://www.google.com/recaptcha')
    assert result.sorry_block is True
    assert result.token_field is False
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_probes.py -v
```

Expected: FAIL because probe modules do not exist.

- [ ] **Step 3: Implement ip-api parser/client**

Create `projects/surfshark-proxy-studio/src/proxy_studio/probes/__init__.py`:

```python
__all__ = []
```

Create `projects/surfshark-proxy-studio/src/proxy_studio/probes/ip_api.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import requests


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
    url = "http://ip-api.com/json?fields=status,message,country,countryCode,regionName,city,isp,org,as,query,proxy,hosting,mobile"
    started = perf_counter()
    response = requests.get(url, proxies=proxies, timeout=timeout)
    latency_ms = (perf_counter() - started) * 1000
    response.raise_for_status()
    result = parse_ip_api(response.json())
    return IpApiResult(**{**result.__dict__, "latency_ms": latency_ms})
```

- [ ] **Step 4: Implement proxycheck parser/client**

Create `projects/surfshark-proxy-studio/src/proxy_studio/probes/proxycheck.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import requests


@dataclass(frozen=True)
class ProxycheckResult:
    proxy: str | None
    proxy_type: str | None
    risk: int | None
    provider: str | None
    organisation: str | None
    asn: str | None
    latency_ms: float | None = None


def parse_proxycheck(ip: str, data: dict) -> ProxycheckResult:
    row = data.get(ip, {})
    risk = row.get("risk")
    return ProxycheckResult(
        proxy=row.get("proxy"),
        proxy_type=row.get("type"),
        risk=int(risk) if risk is not None else None,
        provider=row.get("provider"),
        organisation=row.get("organisation"),
        asn=row.get("asn"),
    )


def probe_proxycheck(ip: str, timeout: int = 30) -> ProxycheckResult:
    started = perf_counter()
    response = requests.get(f"https://proxycheck.io/v2/{ip}?vpn=1&asn=1&risk=1", timeout=timeout)
    latency_ms = (perf_counter() - started) * 1000
    response.raise_for_status()
    result = parse_proxycheck(ip, response.json())
    return ProxycheckResult(**{**result.__dict__, "latency_ms": latency_ms})
```

- [ ] **Step 5: Implement reCAPTCHA parser/client**

Create `projects/surfshark-proxy-studio/src/proxy_studio/probes/recaptcha.py`:

```python
from __future__ import annotations

import base64
import random
import string
from dataclasses import dataclass
from time import perf_counter
from urllib.parse import quote, urlparse

import requests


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
    low = text.lower()
    return RecaptchaReadinessResult(
        api_js_ok=True,
        anchor_ok="recaptcha" in low,
        sorry_block="/sorry/" in low or "/sorry/index" in low,
        unusual_traffic="unusual traffic" in low,
        token_field="recaptcha-token" in low,
    )


def _origin_b64(page_url: str) -> str:
    parsed = urlparse(page_url)
    scheme = parsed.scheme or "https"
    host = parsed.hostname or "example.com"
    port = parsed.port or (443 if scheme == "https" else 80)
    raw = f"{scheme}://{host}:{port}"
    return quote(base64.b64encode(raw.encode()).decode().rstrip("="), safe="")


def probe_recaptcha(proxy_url: str, sitekey: str, page_url: str, timeout: int = 30) -> RecaptchaReadinessResult:
    proxies = {"http": proxy_url, "https": proxy_url}
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 Chrome/147 Mobile Safari/537.36"}
    started = perf_counter()
    try:
        api = requests.get("https://www.google.com/recaptcha/api.js?render=explicit", proxies=proxies, timeout=timeout, headers=headers)
        api_js_ok = api.status_code == 200
        cb = "".join(random.choice(string.ascii_letters + string.digits) for _ in range(16))
        anchor_url = (
            "https://www.google.com/recaptcha/api2/anchor"
            f"?ar=1&k={quote(sitekey, safe='')}&co={_origin_b64(page_url)}&hl=en&v=2diXFiiA9NsPIBTU15LG6xPf&size=invisible&cb={cb}"
        )
        anchor = requests.get(anchor_url, proxies=proxies, timeout=timeout, headers=headers)
        parsed = parse_recaptcha_anchor(anchor.text)
        latency_ms = (perf_counter() - started) * 1000
        return RecaptchaReadinessResult(
            api_js_ok=api_js_ok,
            anchor_ok=anchor.status_code == 200 and parsed.anchor_ok,
            sorry_block=parsed.sorry_block,
            unusual_traffic=parsed.unusual_traffic,
            token_field=parsed.token_field,
            latency_ms=latency_ms,
            failure_reason=None if api_js_ok and anchor.status_code == 200 else f"api={api.status_code} anchor={anchor.status_code}",
        )
    except Exception as exc:
        latency_ms = (perf_counter() - started) * 1000
        return RecaptchaReadinessResult(False, False, False, False, False, latency_ms, f"{type(exc).__name__}: {exc}")
```

- [ ] **Step 6: Run probe tests**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_probes.py -v
```

Expected: 4 passed.

- [ ] **Step 7: Commit probe task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: add proxy reputation probes" || true
```

## Task 5: Scanner service and query/export service

**Files:**
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/services/__init__.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/services/scanner.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/services/query.py`
- Test: `projects/surfshark-proxy-studio/tests/test_query.py`

- [ ] **Step 1: Write query/export tests**

Create `projects/surfshark-proxy-studio/tests/test_query.py`:

```python
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score
from proxy_studio.services.query import export_txt, list_proxies


def seed(db_url: str):
    init_db(db_url)
    with session_scope(db_url) as session:
        session.add(Node(node_id="n1", provider="surfshark", http_proxy="http://127.0.0.1:31001"))
        session.add(Node(node_id="n2", provider="surfshark", http_proxy="http://127.0.0.1:31002"))
        session.add(Observation(node_id="n1", ip="1.1.1.1", country="ID", country_code="ID", proxy_flag=False, hosting_flag=False, mobile_flag=False, proxycheck_risk=12))
        session.add(Observation(node_id="n2", ip="2.2.2.2", country="SG", country_code="SG", proxy_flag=True, hosting_flag=True, mobile_flag=False, proxycheck_risk=66))
        session.add(Score(node_id="n1", ip="1.1.1.1", ip_quality_score=72, captcha_readiness_score=90, overall_score=77, grade="✅ usable", reason="ok"))
        session.add(Score(node_id="n2", ip="2.2.2.2", ip_quality_score=10, captcha_readiness_score=100, overall_score=37, grade="⚠️ risky", reason="vpn"))


def test_list_proxies_filters_risk(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'test.sqlite'}"
    seed(db_url)
    rows = list_proxies(db_url, risk_max=30)
    assert [row["node_id"] for row in rows] == ["n1"]


def test_export_txt_returns_proxy_lines(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'test.sqlite'}"
    seed(db_url)
    text = export_txt(db_url, grade="✅ usable")
    assert text.strip() == "http://127.0.0.1:31001"
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_query.py -v
```

Expected: FAIL because query module does not exist.

- [ ] **Step 3: Implement query/export service**

Create `projects/surfshark-proxy-studio/src/proxy_studio/services/__init__.py`:

```python
__all__ = []
```

Create `projects/surfshark-proxy-studio/src/proxy_studio/services/query.py`:

```python
from __future__ import annotations

from sqlalchemy import func

from proxy_studio.db import session_scope
from proxy_studio.models import Node, Observation, Score


def list_proxies(database_url: str, grade: str | None = None, risk_max: int | None = None, country: str | None = None, hosting: bool | None = None, proxy: bool | None = None) -> list[dict]:
    with session_scope(database_url) as session:
        latest_score = session.query(Score.node_id, func.max(Score.id).label("score_id")).group_by(Score.node_id).subquery()
        latest_obs = session.query(Observation.node_id, func.max(Observation.id).label("obs_id")).group_by(Observation.node_id).subquery()
        query = (
            session.query(Node, Score, Observation)
            .join(latest_score, latest_score.c.node_id == Node.node_id)
            .join(Score, Score.id == latest_score.c.score_id)
            .join(latest_obs, latest_obs.c.node_id == Node.node_id)
            .join(Observation, Observation.id == latest_obs.c.obs_id)
            .filter(Node.enabled.is_(True))
        )
        rows = []
        for node, score, obs in query.all():
            if grade and score.grade != grade:
                continue
            if risk_max is not None and obs.proxycheck_risk is not None and obs.proxycheck_risk > risk_max:
                continue
            if country and obs.country_code != country and obs.country != country:
                continue
            if hosting is not None and obs.hosting_flag is not hosting:
                continue
            if proxy is not None and obs.proxy_flag is not proxy:
                continue
            rows.append({
                "node_id": node.node_id,
                "proxy": node.http_proxy,
                "ip": obs.ip,
                "country": obs.country,
                "country_code": obs.country_code,
                "asn": obs.asn,
                "isp": obs.isp,
                "proxy_flag": obs.proxy_flag,
                "hosting": obs.hosting_flag,
                "mobile": obs.mobile_flag,
                "risk": obs.proxycheck_risk,
                "ip_quality_score": score.ip_quality_score,
                "captcha_readiness_score": score.captcha_readiness_score,
                "overall_score": score.overall_score,
                "grade": score.grade,
                "reason": score.reason,
            })
        return sorted(rows, key=lambda row: row["overall_score"], reverse=True)


def export_txt(database_url: str, grade: str | None = None, risk_max: int | None = None, country: str | None = None, hosting: bool | None = None, proxy: bool | None = None) -> str:
    rows = list_proxies(database_url, grade=grade, risk_max=risk_max, country=country, hosting=hosting, proxy=proxy)
    return "\n".join(row["proxy"] for row in rows) + ("\n" if rows else "")
```

- [ ] **Step 4: Implement scanner service**

Create `projects/surfshark-proxy-studio/src/proxy_studio/services/scanner.py`:

```python
from __future__ import annotations

from proxy_studio.config import AppConfig, NodeConfig
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import CaptchaCheck, Event, Node, Observation, Score
from proxy_studio.probes.ip_api import probe_ip_api
from proxy_studio.probes.proxycheck import probe_proxycheck
from proxy_studio.probes.recaptcha import probe_recaptcha
from proxy_studio.scoring import CaptchaProbeResult, IpProbeResult, score_proxy


def upsert_nodes(config: AppConfig) -> None:
    init_db(config.manager.database_url)
    with session_scope(config.manager.database_url) as session:
        for node_cfg in config.nodes:
            node = session.query(Node).filter_by(node_id=node_cfg.id).one_or_none()
            if node is None:
                session.add(Node(node_id=node_cfg.id, provider=node_cfg.provider, http_proxy=node_cfg.http_proxy, socks_proxy=node_cfg.socks_proxy, ovpn_profile=node_cfg.ovpn_profile, enabled=node_cfg.enabled))
            else:
                node.http_proxy = node_cfg.http_proxy
                node.socks_proxy = node_cfg.socks_proxy
                node.ovpn_profile = node_cfg.ovpn_profile
                node.enabled = node_cfg.enabled


def scan_node(config: AppConfig, node_cfg: NodeConfig) -> dict:
    timeout = config.manager.scan_timeout_seconds
    ip_api = probe_ip_api(node_cfg.http_proxy, timeout=timeout)
    proxycheck = probe_proxycheck(ip_api.ip or "", timeout=timeout) if ip_api.ip else None
    captcha = probe_recaptcha(node_cfg.http_proxy, config.manager.recaptcha_sitekey, config.manager.recaptcha_page_url, timeout=timeout)
    ip_result = IpProbeResult(
        proxy=ip_api.proxy,
        hosting=ip_api.hosting,
        mobile=ip_api.mobile,
        risk=proxycheck.risk if proxycheck else None,
        proxy_type=proxycheck.proxy_type if proxycheck else None,
        latency_ms=ip_api.latency_ms,
    )
    captcha_result = CaptchaProbeResult(
        api_js_ok=captcha.api_js_ok,
        anchor_ok=captcha.anchor_ok,
        sorry_block=captcha.sorry_block,
        unusual_traffic=captcha.unusual_traffic,
        token_field=captcha.token_field,
        latency_ms=captcha.latency_ms,
        failure_reason=captcha.failure_reason,
    )
    score = score_proxy(ip_result, captcha_result)
    with session_scope(config.manager.database_url) as session:
        session.add(Observation(node_id=node_cfg.id, ip=ip_api.ip, country=ip_api.country, country_code=ip_api.country_code, region=ip_api.region, city=ip_api.city, asn=ip_api.asn or (proxycheck.asn if proxycheck else None), isp=ip_api.isp, org=ip_api.org, proxy_flag=ip_api.proxy, hosting_flag=ip_api.hosting, mobile_flag=ip_api.mobile, proxycheck_proxy=proxycheck.proxy if proxycheck else None, proxycheck_type=proxycheck.proxy_type if proxycheck else None, proxycheck_risk=proxycheck.risk if proxycheck else None, latency_ms=ip_api.latency_ms))
        session.add(CaptchaCheck(node_id=node_cfg.id, api_js_ok=captcha.api_js_ok, anchor_ok=captcha.anchor_ok, sorry_block=captcha.sorry_block, unusual_traffic=captcha.unusual_traffic, token_field=captcha.token_field, latency_ms=captcha.latency_ms, failure_reason=captcha.failure_reason))
        session.add(Score(node_id=node_cfg.id, ip=ip_api.ip, ip_quality_score=score.ip_quality_score, captcha_readiness_score=score.captcha_readiness_score, overall_score=score.overall_score, grade=score.grade, reason=score.reason))
        session.add(Event(node_id=node_cfg.id, event_type="scan", message=f"{ip_api.ip} {score.grade} {score.overall_score}"))
    return {"node_id": node_cfg.id, "ip": ip_api.ip, "grade": score.grade, "overall_score": score.overall_score, "reason": score.reason}


def scan_all(config: AppConfig) -> list[dict]:
    upsert_nodes(config)
    results = []
    for node in config.nodes:
        if node.enabled:
            try:
                results.append(scan_node(config, node))
            except Exception as exc:
                with session_scope(config.manager.database_url) as session:
                    session.add(Event(node_id=node.id, event_type="scan_error", message=f"{type(exc).__name__}: {exc}"))
                results.append({"node_id": node.id, "error": f"{type(exc).__name__}: {exc}"})
    return results
```

- [ ] **Step 5: Run query tests and prior tests**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_query.py tests/test_scoring.py tests/test_probes.py tests/test_db.py tests/test_config.py -v
```

Expected: all tests pass.

- [ ] **Step 6: Commit scanner/query task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: add proxy scanner and export queries" || true
```

## Task 6: Manager API and CLI

**Files:**
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/api.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/cli.py`
- Create: `projects/surfshark-proxy-studio/src/proxy_studio/services/nodes.py`
- Test: `projects/surfshark-proxy-studio/tests/test_api.py`

- [ ] **Step 1: Write API tests**

Create `projects/surfshark-proxy-studio/tests/test_api.py`:

```python
from fastapi.testclient import TestClient

from proxy_studio.api import create_app
from proxy_studio.db import init_db, session_scope
from proxy_studio.models import Node, Observation, Score


def test_health():
    client = TestClient(create_app("sqlite:///:memory:"))
    assert client.get("/health").json()["status"] == "ok"


def test_export_txt(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'test.sqlite'}"
    init_db(db_url)
    with session_scope(db_url) as session:
        session.add(Node(node_id="n1", provider="surfshark", http_proxy="http://127.0.0.1:31001"))
        session.add(Observation(node_id="n1", ip="1.1.1.1", country="ID", country_code="ID", proxy_flag=False, hosting_flag=False, mobile_flag=False, proxycheck_risk=12))
        session.add(Score(node_id="n1", ip="1.1.1.1", ip_quality_score=72, captcha_readiness_score=90, overall_score=77, grade="✅ usable", reason="ok"))
    client = TestClient(create_app(db_url))
    response = client.get("/export.txt")
    assert response.status_code == 200
    assert response.text.strip() == "http://127.0.0.1:31001"
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest tests/test_api.py -v
```

Expected: FAIL because API module does not exist.

- [ ] **Step 3: Implement node operations service**

Create `projects/surfshark-proxy-studio/src/proxy_studio/services/nodes.py`:

```python
from __future__ import annotations

import subprocess

from proxy_studio.db import session_scope
from proxy_studio.models import Event, Node


def _compose_service(node_id: str) -> str:
    return node_id


def restart_node(database_url: str, node_id: str) -> dict:
    subprocess.run(["docker", "compose", "restart", _compose_service(node_id)], check=True)
    with session_scope(database_url) as session:
        node = session.query(Node).filter_by(node_id=node_id).one_or_none()
        if node:
            node.status = "restarting"
        session.add(Event(node_id=node_id, event_type="restart", message="docker compose restart requested"))
    return {"node_id": node_id, "status": "restart_requested"}


def rotate_node(database_url: str, node_id: str) -> dict:
    result = restart_node(database_url, node_id)
    result["rotation_mode"] = "reconnect_profile"
    return result


def set_node_enabled(database_url: str, node_id: str, enabled: bool) -> dict:
    with session_scope(database_url) as session:
        node = session.query(Node).filter_by(node_id=node_id).one_or_none()
        if node is None:
            raise ValueError(f"unknown node: {node_id}")
        node.enabled = enabled
        session.add(Event(node_id=node_id, event_type="enable" if enabled else "disable", message=f"enabled={enabled}"))
    return {"node_id": node_id, "enabled": enabled}
```

- [ ] **Step 4: Implement FastAPI app**

Create `projects/surfshark-proxy-studio/src/proxy_studio/api.py`:

```python
from __future__ import annotations

from fastapi import FastAPI, Query, Response

from proxy_studio.services.nodes import restart_node, rotate_node, set_node_enabled
from proxy_studio.services.query import export_txt, list_proxies


def create_app(database_url: str = "sqlite:///data/proxy-studio.sqlite") -> FastAPI:
    app = FastAPI(title="Surfshark Proxy Studio")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/proxies")
    def proxies(grade: str | None = None, risk_max: int | None = None, country: str | None = None, hosting: bool | None = None, proxy: bool | None = None):
        return list_proxies(database_url, grade=grade, risk_max=risk_max, country=country, hosting=hosting, proxy=proxy)

    @app.get("/proxies/best")
    def best_proxy():
        rows = list_proxies(database_url)
        return rows[0] if rows else {"error": "no scored proxies"}

    @app.get("/export.txt")
    def export_plain(grade: str | None = None, risk_max: int | None = None, country: str | None = None, hosting: bool | None = None, proxy: bool | None = None):
        return Response(export_txt(database_url, grade=grade, risk_max=risk_max, country=country, hosting=hosting, proxy=proxy), media_type="text/plain")

    @app.post("/nodes/{node_id}/restart")
    def restart(node_id: str):
        return restart_node(database_url, node_id)

    @app.post("/nodes/{node_id}/rotate")
    def rotate(node_id: str):
        return rotate_node(database_url, node_id)

    @app.post("/nodes/{node_id}/enable")
    def enable(node_id: str):
        return set_node_enabled(database_url, node_id, True)

    @app.post("/nodes/{node_id}/disable")
    def disable(node_id: str):
        return set_node_enabled(database_url, node_id, False)

    return app


app = create_app()
```

- [ ] **Step 5: Implement Typer CLI**

Create `projects/surfshark-proxy-studio/src/proxy_studio/cli.py`:

```python
from __future__ import annotations

from pathlib import Path

import typer
import uvicorn

from proxy_studio.config import load_config
from proxy_studio.db import init_db
from proxy_studio.services.nodes import restart_node, rotate_node
from proxy_studio.services.query import export_txt, list_proxies
from proxy_studio.services.scanner import scan_all, upsert_nodes

app = typer.Typer(no_args_is_help=True)


@app.command()
def init(config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    init_db(cfg.manager.database_url)
    upsert_nodes(cfg)
    typer.echo("initialized")


@app.command()
def scan(config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    for row in scan_all(cfg):
        typer.echo(row)


@app.command()
def status(config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    for row in list_proxies(cfg.manager.database_url):
        typer.echo(f"{row['grade']} {row['node_id']} {row['proxy']} ip={row['ip']} risk={row['risk']} score={row['overall_score']}")


@app.command()
def best(config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    rows = list_proxies(cfg.manager.database_url)
    typer.echo(rows[0] if rows else "no scored proxies")


@app.command("export")
def export_cmd(config: Path = Path("configs/nodes.yaml"), grade: str | None = None, risk_max: int | None = None):
    cfg = load_config(config)
    typer.echo(export_txt(cfg.manager.database_url, grade=grade, risk_max=risk_max), nl=False)


@app.command()
def restart(node_id: str, config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    typer.echo(restart_node(cfg.manager.database_url, node_id))


@app.command()
def rotate(node_id: str, config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    typer.echo(rotate_node(cfg.manager.database_url, node_id))


@app.command()
def serve(config: Path = Path("configs/nodes.yaml")):
    cfg = load_config(config)
    uvicorn.run("proxy_studio.api:app", host=cfg.manager.bind_host, port=cfg.manager.bind_port)
```

- [ ] **Step 6: Run API tests and full unit suite**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest -v
```

Expected: all tests pass.

- [ ] **Step 7: Commit API/CLI task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: add proxy studio API and CLI" || true
```

## Task 7: Docker OpenVPN proxy node

**Files:**
- Create: `projects/surfshark-proxy-studio/docker/node/Dockerfile`
- Create: `projects/surfshark-proxy-studio/docker/node/entrypoint.sh`
- Create: `projects/surfshark-proxy-studio/docker/node/3proxy.cfg.template`
- Create: `projects/surfshark-proxy-studio/docker-compose.yml`
- Modify: `projects/surfshark-proxy-studio/README.md`

- [ ] **Step 1: Write node Dockerfile**

Create `projects/surfshark-proxy-studio/docker/node/Dockerfile`:

```dockerfile
FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends openvpn iproute2 iptables curl ca-certificates 3proxy gettext-base \
    && rm -rf /var/lib/apt/lists/*

COPY entrypoint.sh /entrypoint.sh
COPY 3proxy.cfg.template /etc/3proxy/3proxy.cfg.template
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
```

- [ ] **Step 2: Write 3proxy config template**

Create `projects/surfshark-proxy-studio/docker/node/3proxy.cfg.template`:

```text
nscache 65536
timeouts 1 5 30 60 180 1800 15 60
log /dev/stdout D
allow *
proxy -n -a -p${HTTP_PORT} -i0.0.0.0 -e${VPN_IFACE_IP}
socks -p${SOCKS_PORT} -i0.0.0.0 -e${VPN_IFACE_IP}
flush
```

- [ ] **Step 3: Write leak-safe entrypoint**

Create `projects/surfshark-proxy-studio/docker/node/entrypoint.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

: "${OVPN_PROFILE:?OVPN_PROFILE is required}"
: "${SURFSHARK_AUTH_FILE:=/run/secrets/surfshark_auth}"
: "${HTTP_PORT:=8080}"
: "${SOCKS_PORT:=1080}"

if [ ! -c /dev/net/tun ]; then
  echo "missing /dev/net/tun" >&2
  exit 1
fi

openvpn --config "$OVPN_PROFILE" --auth-user-pass "$SURFSHARK_AUTH_FILE" --daemon --writepid /tmp/openvpn.pid --log /tmp/openvpn.log

for i in $(seq 1 60); do
  if ip addr show tun0 >/dev/null 2>&1; then
    break
  fi
  sleep 1
  if [ "$i" = "60" ]; then
    echo "openvpn did not create tun0" >&2
    cat /tmp/openvpn.log >&2 || true
    exit 1
  fi
done

VPN_IFACE_IP="$(ip -4 addr show tun0 | awk '/inet / {print $2}' | cut -d/ -f1 | head -n1)"
if [ -z "$VPN_IFACE_IP" ]; then
  echo "tun0 has no IPv4" >&2
  exit 1
fi
export VPN_IFACE_IP HTTP_PORT SOCKS_PORT

# Kill-switch: only allow proxy egress via tun0. If tun0 disappears, 3proxy cannot bind the egress IP.
iptables -P OUTPUT DROP
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -o tun0 -j ACCEPT
iptables -A OUTPUT -p udp --dport 53 -o tun0 -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT

envsubst < /etc/3proxy/3proxy.cfg.template > /etc/3proxy/3proxy.cfg
exec 3proxy /etc/3proxy/3proxy.cfg
```

- [ ] **Step 4: Write Docker Compose with 5 nodes**

Create `projects/surfshark-proxy-studio/docker-compose.yml`:

```yaml
services:
  manager:
    build:
      context: .
      dockerfile: Dockerfile.manager
    profiles: ["manager"]
    volumes:
      - ./configs:/app/configs:ro
      - ./data:/app/data
    ports:
      - "127.0.0.1:8808:8808"
    command: ["proxy-studio", "serve", "--config", "configs/nodes.yaml"]

  surfshark-node-01:
    build: ./docker/node
    cap_add: ["NET_ADMIN"]
    devices: ["/dev/net/tun:/dev/net/tun"]
    volumes:
      - ./configs/surfshark:/vpn:ro
      - ./secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
    environment:
      OVPN_PROFILE: /vpn/node-01.ovpn
      HTTP_PORT: 8080
      SOCKS_PORT: 1080
    ports:
      - "127.0.0.1:31001:8080"
      - "127.0.0.1:32001:1080"
    restart: unless-stopped

  surfshark-node-02:
    build: ./docker/node
    cap_add: ["NET_ADMIN"]
    devices: ["/dev/net/tun:/dev/net/tun"]
    volumes:
      - ./configs/surfshark:/vpn:ro
      - ./secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
    environment:
      OVPN_PROFILE: /vpn/node-02.ovpn
      HTTP_PORT: 8080
      SOCKS_PORT: 1080
    ports:
      - "127.0.0.1:31002:8080"
      - "127.0.0.1:32002:1080"
    restart: unless-stopped

  surfshark-node-03:
    build: ./docker/node
    cap_add: ["NET_ADMIN"]
    devices: ["/dev/net/tun:/dev/net/tun"]
    volumes:
      - ./configs/surfshark:/vpn:ro
      - ./secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
    environment:
      OVPN_PROFILE: /vpn/node-03.ovpn
      HTTP_PORT: 8080
      SOCKS_PORT: 1080
    ports:
      - "127.0.0.1:31003:8080"
      - "127.0.0.1:32003:1080"
    restart: unless-stopped

  surfshark-node-04:
    build: ./docker/node
    cap_add: ["NET_ADMIN"]
    devices: ["/dev/net/tun:/dev/net/tun"]
    volumes:
      - ./configs/surfshark:/vpn:ro
      - ./secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
    environment:
      OVPN_PROFILE: /vpn/node-04.ovpn
      HTTP_PORT: 8080
      SOCKS_PORT: 1080
    ports:
      - "127.0.0.1:31004:8080"
      - "127.0.0.1:32004:1080"
    restart: unless-stopped

  surfshark-node-05:
    build: ./docker/node
    cap_add: ["NET_ADMIN"]
    devices: ["/dev/net/tun:/dev/net/tun"]
    volumes:
      - ./configs/surfshark:/vpn:ro
      - ./secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
    environment:
      OVPN_PROFILE: /vpn/node-05.ovpn
      HTTP_PORT: 8080
      SOCKS_PORT: 1080
    ports:
      - "127.0.0.1:31005:8080"
      - "127.0.0.1:32005:1080"
    restart: unless-stopped
```

- [ ] **Step 5: Add manager Dockerfile**

Create `projects/surfshark-proxy-studio/Dockerfile.manager`:

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml /app/pyproject.toml
COPY src /app/src
RUN pip install --no-cache-dir -e .
EXPOSE 8808
```

- [ ] **Step 6: Validate compose syntax**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
docker compose config >/tmp/proxy-studio-compose.yml
```

Expected: command exits 0.

- [ ] **Step 7: Commit Docker task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "feat: add surfshark openvpn proxy nodes" || true
```

## Task 8: README, change log, live setup checklist

**Files:**
- Create: `projects/surfshark-proxy-studio/README.md`
- Create: `projects/surfshark-proxy-studio/CHANGE_NOTES.md`
- Modify: `projects/surfshark-proxy-studio/configs/nodes.example.yaml`

- [ ] **Step 1: Write README**

Create `projects/surfshark-proxy-studio/README.md`:

```markdown
# Surfshark Proxy Studio

Surfshark-only proxy pool MVP for running multiple VPN nodes on a VPS, exposing each node as a local proxy, scoring IP quality, and exporting the best proxies.

## MVP

- 5 Surfshark OpenVPN nodes.
- HTTP proxies on `127.0.0.1:31001-31005`.
- Optional SOCKS proxies on `127.0.0.1:32001-32005`.
- Scanner checks ip-api, proxycheck, and generic reCAPTCHA readiness.
- Scores stay general-purpose. There are no ClaimCoin/OnlyFaucet/OpenEarn-specific scores.

## Secret setup

Create:

```bash
cp configs/nodes.example.yaml configs/nodes.yaml
mkdir -p configs/surfshark secrets data
nano secrets/surfshark.auth
```

`secrets/surfshark.auth` format:

```text
SURFSHARK_MANUAL_USERNAME
SURFSHARK_MANUAL_PASSWORD
```

Place Surfshark OpenVPN profiles at:

```text
configs/surfshark/node-01.ovpn
configs/surfshark/node-02.ovpn
configs/surfshark/node-03.ovpn
configs/surfshark/node-04.ovpn
configs/surfshark/node-05.ovpn
```

Do not commit `secrets/surfshark.auth`, `configs/nodes.yaml`, or `.ovpn` files.

## Local development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
pytest -v
```

## Run nodes

```bash
docker compose up -d surfshark-node-01 surfshark-node-02 surfshark-node-03 surfshark-node-04 surfshark-node-05
```

## Scan

```bash
proxy-studio init --config configs/nodes.yaml
proxy-studio scan --config configs/nodes.yaml
proxy-studio status --config configs/nodes.yaml
proxy-studio export --config configs/nodes.yaml --grade '✅ usable'
```

## Manager API

```bash
proxy-studio serve --config configs/nodes.yaml
curl http://127.0.0.1:8808/health
curl http://127.0.0.1:8808/proxies
curl http://127.0.0.1:8808/proxies/best
curl http://127.0.0.1:8808/export.txt
```

## Rotation

MVP supports deterministic rotation by restarting a node and optionally switching `.ovpn` profiles. Surfshark app-native Rotating IP is reserved for future `app_native` mode if a reliable container/CLI lane is proven.
```

- [ ] **Step 2: Write change notes**

Create `projects/surfshark-proxy-studio/CHANGE_NOTES.md`:

```markdown
# Change Notes

## 2026-05-03

- Created Surfshark Proxy Studio MVP plan.
- Core scope: 5 Surfshark OpenVPN Docker nodes, generic IP quality scoring, reCAPTCHA readiness probe, API/CLI export.
- Explicitly excluded target-specific score names from MVP so the project remains general-purpose.
- Added optional rotation mode concept for future Surfshark app-native Rotating IP support, but MVP uses OpenVPN reconnect/profile switching.
```

- [ ] **Step 3: Run final local tests**

Run:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
. .venv/bin/activate
pytest -v
docker compose config >/tmp/proxy-studio-compose.yml
```

Expected: pytest passes and compose config exits 0.

- [ ] **Step 4: Commit docs task if git exists**

Run:

```bash
git rev-parse --is-inside-work-tree && git add . && git commit -m "docs: document surfshark proxy studio setup" || true
```

## Task 9: Live MVP verification with Surfshark credentials

**Files:**
- Runtime only: `projects/surfshark-proxy-studio/secrets/surfshark.auth`
- Runtime only: `projects/surfshark-proxy-studio/configs/nodes.yaml`
- Runtime only: `projects/surfshark-proxy-studio/configs/surfshark/node-01.ovpn` through `node-05.ovpn`

- [ ] **Step 1: Install Surfshark runtime secrets manually**

Create ignored files:

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
cp configs/nodes.example.yaml configs/nodes.yaml
mkdir -p configs/surfshark secrets data
chmod 700 secrets
nano secrets/surfshark.auth
chmod 600 secrets/surfshark.auth
```

Expected: Surfshark manual service credentials are present but not printed.

- [ ] **Step 2: Place OpenVPN profiles**

Copy five Surfshark `.ovpn` files into:

```text
configs/surfshark/node-01.ovpn
configs/surfshark/node-02.ovpn
configs/surfshark/node-03.ovpn
configs/surfshark/node-04.ovpn
configs/surfshark/node-05.ovpn
```

Expected: `ls configs/surfshark/node-*.ovpn | wc -l` returns `5`.

- [ ] **Step 3: Start one node first**

Run:

```bash
docker compose up -d --build surfshark-node-01
docker compose logs --tail=80 surfshark-node-01
curl -x http://127.0.0.1:31001 -sS http://ip-api.com/json?fields=query,isp,as,proxy,hosting,mobile,country,countryCode
```

Expected: output IP is not the VPS real IP and contains Surfshark/VPN egress information.

- [ ] **Step 4: Start all five nodes**

Run:

```bash
docker compose up -d --build surfshark-node-01 surfshark-node-02 surfshark-node-03 surfshark-node-04 surfshark-node-05
docker compose ps
```

Expected: all five node services are running.

- [ ] **Step 5: Run scan**

Run:

```bash
. .venv/bin/activate
proxy-studio init --config configs/nodes.yaml
proxy-studio scan --config configs/nodes.yaml
proxy-studio status --config configs/nodes.yaml
proxy-studio export --config configs/nodes.yaml
```

Expected: scanner records results for each reachable node and export prints scored proxy URLs.

- [ ] **Step 6: Verify leak-safe behavior on one node**

Run:

```bash
docker compose exec surfshark-node-01 sh -lc 'kill $(cat /tmp/openvpn.pid); sleep 3; pgrep 3proxy || true'
curl --max-time 10 -x http://127.0.0.1:31001 -sS http://ip-api.com/json || true
```

Expected: curl fails or no longer returns the VPS real IP. If it returns the VPS real IP, stop and fix kill-switch before using the pool.

- [ ] **Step 7: Restart node after leak test**

Run:

```bash
docker compose restart surfshark-node-01
curl -x http://127.0.0.1:31001 -sS http://ip-api.com/json?fields=query,isp,as,proxy,hosting,mobile,country,countryCode
```

Expected: node recovers and proxy uses VPN egress.

## Self-review checklist

- [ ] Spec coverage: 5 Surfshark nodes, OpenVPN-first, scoring, API/CLI, SQLite, kill-switch, optional Rotating IP parameter, and hybrid roadmap are covered.
- [ ] Placeholder scan: no vague placeholder instructions remain.
- [ ] Type consistency: config model fields match scanner/API/CLI usage.
- [ ] Security: Surfshark credentials and `.ovpn` files are ignored and never printed.
- [ ] Verification: unit tests, compose config, one-node live test, five-node live test, scanner scan, export, and leak test are included.
