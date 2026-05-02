# Surfshark Proxy Studio

Private MVP project for a Surfshark-only proxy pool on VPS.

Current state:
- Design spec approved.
- Implementation plan approved.
- MVP target: 5 Surfshark OpenVPN Docker nodes, generic IP quality scoring, reCAPTCHA readiness probe, API/CLI export, and leak-safe node behavior.

Docs:
- `docs/specs/2026-05-03-surfshark-proxy-studio-design.md`
- `docs/plans/2026-05-03-surfshark-proxy-studio-implementation.md`

Secrets policy:
- Do not commit Surfshark credentials.
- Do not commit `.ovpn` profiles if they contain sensitive account data.
- Runtime secret path will be `secrets/surfshark.auth` and ignored once project scaffolding is implemented.
