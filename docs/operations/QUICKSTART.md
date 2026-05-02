# Surfshark Proxy Studio Quickstart

## Current operating mode

- Public mode: one rotating proxy endpoint only.
- Private mode: static node proxies stay local on Rawon for automation and captcha work.
- Default active location: Indonesia.
- Available Surfshark location catalog: `configs/surfshark-locations.json`.

## Services

```bash
systemctl status proxy-studio.service
systemctl status proxy-studio-public-proxy.service
systemctl status cloudflared-vps-baru.service
```

- Studio/API: `http://127.0.0.1:8808`
- Public dashboard: `https://proxy-studio.indrayuda.my.id/studio`
- Private static HTTP nodes: `127.0.0.1:31001-31005`
- Private static SOCKS nodes: `127.0.0.1:32001-32005`
- Public rotating relay: `20.192.4.173:33100` after Azure/NSG opens the port.

## Proxy formats

Provider list format:

```text
host:port:username:password
```

Curl URL format:

```text
http://username:password@host:port
```

Curl one-liner:

```bash
curl --proxy 'http://username:password@host:port' 'http://ip-api.com/json/?fields=status,country,isp,as,mobile,proxy,hosting,query'
```

Environment format:

```bash
export HTTP_PROXY='http://username:password@host:port'
export HTTPS_PROXY='http://username:password@host:port'
```

Python requests format:

```python
proxies = {
    "http": "http://username:password@host:port",
    "https": "http://username:password@host:port",
}
```

## Local smoke tests

```bash
curl -x http://127.0.0.1:31001 http://ip-api.com/json/?fields=status,country,query,proxy,hosting,mobile
curl --socks5-hostname 127.0.0.1:32001 https://api.ipify.org
```

Authenticated relay smoke from Rawon:

```bash
source secrets/public-proxy.env
curl --proxy "http://surfstudio-proxyId-rotate:${PROXY_STUDIO_PUBLIC_PROXY_PASSWORD}@127.0.0.1:33100" https://api.ipify.org
```

## Scan and refresh

```bash
proxy-studio init --config configs/nodes.yaml
proxy-studio scan --config configs/nodes.yaml
proxy-studio status --config configs/nodes.yaml
proxy-studio export --config configs/nodes.yaml
```

Restart and rescan a node:

```bash
curl -X POST 'http://127.0.0.1:8808/nodes/surfshark-node-01/restart?refresh=true'
```

## Location catalog

Regenerate location catalog from Surfshark public OpenVPN configs:

```bash
./scripts/generate_surfshark_location_catalog.py
```

This writes `configs/surfshark-locations.json` with all UDP profiles. It contains no credentials.

## Public networking limitation

Cloudflared works for the dashboard/API. Standard HTTP proxy traffic over Cloudflare tunnel is not reliable here because CONNECT/proxy traffic gets blocked or transformed by Cloudflare HTTP ingress.

For phone or external `curl --proxy` usage, open Azure/NSG inbound TCP:

```text
33100-33105/tcp
```

Until that rule is open, `20.192.4.173:33100-33105` times out from outside even though the relay service is listening locally.

## Security notes

- Do not commit `secrets/surfshark.auth`.
- Do not commit `secrets/public-proxy.env`.
- Do not commit runtime `.ovpn` files with credentials.
- Public rotating should stay password protected.
- Keep static local nodes private for automation tasks.
