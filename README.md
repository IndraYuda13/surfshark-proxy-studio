# Surfshark Proxy Studio

Private Surfshark proxy fabric for Rawon automation work.

It runs Surfshark OpenVPN nodes in Docker, exposes local HTTP/SOCKS proxies, scores IP/captcha readiness, and provides a dashboard plus provider-style copy formats. Public mode is intentionally **rotating only**. Static nodes stay private/local for future automation, Turnstile, and reCAPTCHA work.

## Current mode

- Public rotating endpoint: `33100` through `proxy-studio-public-proxy.service`.
- Private static HTTP nodes: `127.0.0.1:31001-31005`.
- Private static SOCKS nodes: `127.0.0.1:32001-32005`.
- Active default location: Indonesia.
- All Surfshark UDP locations are cataloged in `configs/surfshark-locations.json`, but non-Indonesia locations are off until promoted into active runtime nodes.
- Dashboard: `https://proxy-studio.indrayuda.my.id/studio`.

## Docs

- Quickstart: `docs/operations/QUICKSTART.md`
- Architecture: `docs/operations/ARCHITECTURE.md`
- Runbook: `docs/operations/RUNBOOK.md`
- Original spec: `docs/specs/2026-05-03-surfshark-proxy-studio-design.md`
- Original plan: `docs/plans/2026-05-03-surfshark-proxy-studio-implementation.md`

## Quickstart

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
pytest -v
```

Runtime secret setup:

```bash
cp configs/nodes.example.yaml configs/nodes.yaml
mkdir -p configs/surfshark secrets data
chmod 700 secrets
nano secrets/surfshark.auth
chmod 600 secrets/surfshark.auth
```

`secrets/surfshark.auth` must contain Surfshark **manual OpenVPN/service credentials**, not the normal account email/password.

```text
SURFSHARK_SERVICE_USERNAME
SURFSHARK_SERVICE_PASSWORD
```

Start nodes:

```bash
docker-compose up -d --build surfshark-node-01 surfshark-node-02 surfshark-node-03 surfshark-node-04 surfshark-node-05
```

Initialize and scan:

```bash
proxy-studio init --config configs/nodes.yaml
proxy-studio scan --config configs/nodes.yaml
proxy-studio status --config configs/nodes.yaml
```

Start services:

```bash
systemctl restart proxy-studio.service
systemctl restart proxy-studio-public-proxy.service
systemctl restart cloudflared-vps-baru.service
```

## Proxy formats

Provider list format:

```text
host:port:username:password
```

Curl URL format:

```text
http://username:password@host:port
```

Curl test:

```bash
curl --proxy 'http://username:password@host:port' 'http://ip-api.com/json/?fields=status,country,isp,as,mobile,proxy,hosting,query'
```

The dashboard exposes buttons for provider list, URL format, curl tests, env format, and rotating credentials.

## Network note

Cloudflared serves the dashboard/API. Standard HTTP proxy traffic does not work reliably through Cloudflare HTTP ingress here.

For phone/external proxy usage, Azure/NSG must allow inbound TCP `33100-33105`. Until that is open, `20.192.4.173:33100-33105` will timeout externally even though the relay works locally.

## Safety

Ignored runtime files:

- `secrets/surfshark.auth`
- `secrets/public-proxy.env`
- `configs/nodes.yaml`
- `configs/surfshark/*.ovpn`
- `data/*.sqlite`

Do not commit credentials or runtime OpenVPN profiles.
