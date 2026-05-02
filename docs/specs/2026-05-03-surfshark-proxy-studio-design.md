# Surfshark Proxy Studio Design

Date: 2026-05-03
Owner: Boskuu
MVP focus: Surfshark-only proxy pool
Final vision: generic proxy quality studio with future hybrid providers

## 1. Goal

Build a VPS-hosted proxy pool manager that can run multiple Surfshark VPN nodes, expose each node as a local proxy, continuously test IP quality, score the results, and export the best proxies for automation scripts.

The MVP starts with Surfshark-only because it is the current account/provider available. The design keeps the long-term path open for Proxyrack mobile proxies and other providers later, but the core scoring must remain general-purpose, not tied to ClaimCoin, OnlyFaucet, OpenEarn, or any single target.

## 2. Scope

### MVP scope

- 5 Surfshark VPN nodes.
- Docker-based node isolation.
- Each node exposes a local HTTP proxy.
- Optional SOCKS proxy can be added if simple.
- Scanner checks each proxy using:
  - ip-api
  - proxycheck
  - Google reCAPTCHA readiness probe
- Manager API exposes node status, proxy list, best proxy, filtering, export, restart, and rotate actions.
- SQLite stores observations, scores, and events.
- Credentials and runtime secrets stay outside git.
- Kill-switch behavior prevents proxy traffic leaking through the VPS IP if the VPN tunnel fails.

### Out of scope for MVP

- Web dashboard implementation.
- Provider abstraction beyond Surfshark.
- Proxyrack/mobile integration.
- Target-specific scores such as claimcoin_score, onlyfaucet_score, or openearn_score.
- Any claim that Surfshark will produce mobile/residential quality IPs. The system will measure and rank what Surfshark actually provides.

## 3. Architecture

```text
proxy-studio/
├─ manager-api
├─ scanner-worker
├─ database
├─ surfshark-node-01
├─ surfshark-node-02
├─ surfshark-node-03
├─ surfshark-node-04
└─ surfshark-node-05
```

### Components

#### surfshark-node-01..05

Each node is a Docker container that:

1. Starts OpenVPN using one Surfshark `.ovpn` profile.
2. Waits until the VPN tunnel is valid.
3. Starts a proxy server inside the container.
4. Exposes the proxy to localhost on the VPS.
5. Fails closed if the VPN tunnel is down.

Port plan:

```text
HTTP proxy: 127.0.0.1:31001-31005
SOCKS proxy optional: 127.0.0.1:32001-32005
```

Preferred proxy daemon: `3proxy`, because it can expose HTTP and SOCKS cleanly. `tinyproxy` is acceptable for HTTP-only if it is simpler during MVP.

#### scanner-worker

The scanner periodically probes each node proxy and stores fresh observations.

Checks:

- ip-api fields:
  - query IP
  - country / countryCode
  - region / city
  - ISP / org / ASN
  - proxy
  - hosting
  - mobile
- proxycheck fields:
  - proxy yes/no
  - type
  - risk
  - provider
  - organisation
  - ASN
- reCAPTCHA readiness:
  - `https://www.google.com/recaptcha/api.js?render=explicit`
  - `https://www.google.com/recaptcha/api2/anchor?...`
  - status 200
  - no `/sorry/`
  - no `unusual traffic`
  - `recaptcha-token` field present

The scanner should also record latency and failure reason.

#### manager-api

Local API on `127.0.0.1:8808`.

Endpoints:

```text
GET  /health
GET  /nodes
GET  /proxies
GET  /proxies/best
GET  /export.txt
POST /scan
POST /nodes/{id}/restart
POST /nodes/{id}/rotate
POST /nodes/{id}/disable
POST /nodes/{id}/enable
```

Filter examples:

```text
GET /proxies?grade=excellent
GET /proxies?risk_max=30
GET /proxies?country=ID
GET /proxies?hosting=false
GET /proxies?proxy=false
GET /proxies?captcha=ok
```

#### CLI

The CLI talks to the same manager logic/API.

Examples:

```bash
proxy-studio status
proxy-studio scan
proxy-studio best
proxy-studio export --grade usable
proxy-studio rotate surfshark-node-03
proxy-studio restart surfshark-node-01
```

## 4. Surfshark connection mode

MVP uses **OpenVPN-first**.

Reason:

- Surfshark OpenVPN configs are usually easier to obtain and run inside Docker.
- Docker OpenVPN containers are predictable.
- WireGuard can be added later if configs are available and stable.
- Surfshark CLI/app login inside containers is more brittle and likely to need interactive login/code handling.

Credential layout:

```text
secrets/
  surfshark.auth        # ignored by git
configs/
  surfshark/*.ovpn      # ignored if sensitive
```

`surfshark.auth` format:

```text
username
password
```

The `.ovpn` profile should reference the auth file at runtime or the container entrypoint should pass it to OpenVPN. No credential is committed.

## 5. Rotation model

For Surfshark MVP, rotation means reconnecting through a potentially different Surfshark server.

Flow:

```text
restart node or switch ovpn profile
-> reconnect OpenVPN
-> confirm tunnel
-> restart proxy
-> rescan ip-api/proxycheck/reCAPTCHA
-> update score
```

Rotation is not expected to behave like mobile proxy instant IP rotation. The system should report whether the IP changed and whether quality improved.

### Surfshark app Rotating IP feature

Surfshark's app-level Rotating IP feature changes the IP every 5 minutes within a chosen city, country, region, or worldwide range. The documented feature is exposed through the Surfshark app advanced settings, not clearly through plain manual OpenVPN profiles.

MVP decision:

- Do not depend on Surfshark app-native Rotating IP for the first Docker/OpenVPN implementation.
- Add `rotation_mode` as an optional node parameter so the architecture can support it later if a Surfshark CLI/app lane exposes it reliably.
- Implement deterministic rotation first through OpenVPN reconnect/profile switching.

Planned config shape:

```yaml
id: surfshark-node-01
listen_port: 31001
ovpn_profile: configs/surfshark/id-jakarta-01.ovpn
rotation_mode: reconnect_profile
rotation_range: country
rotation_interval_seconds: 300
enabled: true
```

Supported modes planned:

- `none`: keep the current tunnel until manual restart.
- `reconnect_same_profile`: restart VPN and accept whatever exit IP Surfshark assigns.
- `reconnect_profile`: switch among configured `.ovpn` profiles in the selected range, then scan.
- `app_native`: future optional mode only if Surfshark CLI/app Rotating IP can be automated safely in a container.

If app-native Rotating IP becomes usable, the scanner must still verify every post-rotation IP. Rotating does not automatically mean better quality.

## 6. Scoring

The system is generic. It must not produce ClaimCoin/OnlyFaucet/OpenEarn-specific scores in core.

### ip_quality_score

Inputs:

- proxy flag
- hosting flag
- mobile flag
- proxycheck risk
- proxycheck type
- ASN/ISP/provider
- country
- latency

Initial rule weights:

```text
proxy=false: +25
hosting=false: +25
mobile=true: +25
risk 0-10: +25
risk 11-30: +10
risk 31-60: -20
risk >60: -40
hosting=true: -35
proxy=true: -25
type VPN: -25
latency > 5s: -10
```

Surfshark will often be `mobile=false`; this should not automatically make every Surfshark node bad. It only means mobile quality is a bonus, not an MVP requirement.

### captcha_readiness_score

Inputs:

- reCAPTCHA api.js HTTP 200
- reCAPTCHA anchor HTTP 200
- no `/sorry/`
- no `unusual traffic`
- `recaptcha-token` present
- latency

Hard bad conditions:

```text
/sorry/ present -> bad
unusual traffic present -> bad
anchor blocked -> bad
```

### overall_score

```text
overall_score = 70% ip_quality_score + 30% captcha_readiness_score
```

Grades:

```text
⭐ excellent: >= 80
✅ usable: 55-79
⚠️ risky: 25-54
⛔ bad: <25 or hard-blocked
```

Example output:

```json
{
  "node": "surfshark-node-03",
  "proxy": "http://127.0.0.1:31003",
  "ip": "x.x.x.x",
  "country": "ID",
  "asn": "ASxxxx",
  "proxy": false,
  "hosting": false,
  "mobile": false,
  "risk": 12,
  "ip_quality_score": 72,
  "captcha_readiness_score": 90,
  "overall_score": 77,
  "grade": "✅ usable"
}
```

## 7. Storage

MVP uses SQLite:

```text
data/proxy-studio.sqlite
```

Tables:

### nodes

- node_id
- provider
- listen_http_port
- listen_socks_port
- ovpn_profile
- enabled
- status
- created_at
- updated_at

### observations

- id
- node_id
- ip
- country
- country_code
- region
- city
- asn
- isp
- org
- proxy_flag
- hosting_flag
- mobile_flag
- proxycheck_proxy
- proxycheck_type
- proxycheck_risk
- latency_ms
- checked_at

### captcha_checks

- id
- node_id
- api_js_ok
- anchor_ok
- sorry_block
- unusual_traffic
- token_field
- latency_ms
- failure_reason
- checked_at

### scores

- id
- node_id
- ip
- ip_quality_score
- captcha_readiness_score
- overall_score
- grade
- reason
- scored_at

### events

- id
- node_id
- event_type
- message
- created_at

## 8. Export formats

Plain text default:

```text
http://127.0.0.1:31003
http://127.0.0.1:31005
```

JSON:

```json
[
  {
    "proxy": "http://127.0.0.1:31003",
    "grade": "✅ usable",
    "ip": "x.x.x.x",
    "risk": 12,
    "country": "ID"
  }
]
```

Export should support filtering by grade, risk, country, proxy flag, hosting flag, and captcha readiness.

## 9. Testing and verification

### Unit tests

- Scoring rules.
- ip-api parser.
- proxycheck parser.
- reCAPTCHA readiness parser.
- filter logic.
- export formatting.

### Integration tests

- Manager API `/health`.
- `/proxies` filtering.
- `/export.txt` output.
- node enable/disable state changes.

### Live smoke tests

- 5 node containers start.
- Each node exposes the expected localhost port.
- Each proxy can reach ip-api through the VPN route.
- Scanner records one observation per node.
- reCAPTCHA readiness check runs through each proxy.
- Best/export only returns proxies that pass configured filters.
- If VPN tunnel is down, proxy does not leak the VPS real IP.

## 10. Risks

- Surfshark IPs may still be detected as `proxy=true`, `type=VPN`, or `hosting=true`. The system ranks quality but cannot make VPN exits look residential/mobile.
- Surfshark may limit concurrent connections on one account. If 5 nodes fail, reduce concurrency or use fewer locations.
- Some `.ovpn` profiles may produce the same exit IP or poor quality.
- reCAPTCHA may work at the transport level while some sites still reject the IP. MVP stays generic and does not add target-specific scoring.
- Docker OpenVPN requires `NET_ADMIN` and `/dev/net/tun`.
- Kill-switch logic is mandatory. Without it, a broken tunnel could leak traffic through the VPS IP.

## 11. Dashboard roadmap

Dashboard is not MVP, but the API should be shaped so a dashboard can be added cleanly.

Future UI features:

- Node cards for each Surfshark node.
- Proxy quality table.
- Filters by country, risk, proxy flag, hosting flag, captcha readiness, and grade.
- Buttons for scan, restart, rotate, enable, disable.
- Export selected proxies.
- Lightweight history graphs:
  - score over time
  - IP changes
  - failure reasons

## 12. Final vision

Phases:

1. Surfshark-only Docker pool.
2. CLI/API stable scanning and export.
3. Dashboard.
4. Provider abstraction.
5. Add Proxyrack/mobile provider and future providers.
6. Smarter scheduler and auto-rotation policy.

The final product is a generic proxy quality studio. It should help choose the best available proxies for broad automation/captcha use without hardcoding one target's business logic into the scoring core.

## 13. MVP acceptance criteria

MVP is complete when:

1. 5 Surfshark node containers can start.
2. Each node exposes a proxy at `127.0.0.1:31001-31005`.
3. Scanner checks ip-api, proxycheck, and reCAPTCHA readiness.
4. Manager API lists nodes, lists proxies, returns best proxy, exports txt/json, and can restart/rotate nodes.
5. Scores and grades are visible and understandable.
6. Surfshark credentials do not enter git.
7. VPN disconnect does not leak traffic through the VPS IP.
8. Roadmap explicitly preserves later hybrid provider support.
