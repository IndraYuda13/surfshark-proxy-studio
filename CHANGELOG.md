# Change Log

## 2026-05-03

- Added SQLAlchemy 2 ORM database models in `src/proxy_studio/models.py` for nodes, observations, captcha checks, scores, and events.
- Added SQLite-aware database helpers in `src/proxy_studio/db.py` for engine creation, schema initialization, and scoped sessions.
- Added DB persistence tests in `tests/test_db.py` covering node defaults plus observation and score persistence.
- Fixed SQLite parent-directory creation for nested relative URLs such as `sqlite:///data/proxy-studio.sqlite`, while preserving absolute URL and `:memory:` handling.
- Added generic IP/captcha scoring engine in `src/proxy_studio/scoring.py`, with tests covering clean low-risk, VPN/high-risk, and reCAPTCHA sorry-block outcomes.
- Tightened scoring edge cases: anchor blocks now produce zero captcha readiness, proxy type matching is normalized, latency penalties are tested, and grade thresholds are covered.
- Added Docker packaging for the manager and five Surfshark OpenVPN proxy node containers, including a 3proxy template and node entrypoint kill-switch that preserves the OpenVPN control channel.
