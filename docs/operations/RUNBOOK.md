# Surfshark Proxy Studio Runbook

## Check current health

```bash
cd /root/.openclaw/workspace/projects/surfshark-proxy-studio
systemctl is-active proxy-studio.service proxy-studio-public-proxy.service cloudflared-vps-baru.service
docker-compose ps
curl -fsS http://127.0.0.1:8808/health
```

## Restart dashboard/API

```bash
systemctl restart proxy-studio.service
journalctl -u proxy-studio.service -n 80 --no-pager
```

## Restart public rotating relay

```bash
systemctl restart proxy-studio-public-proxy.service
journalctl -u proxy-studio-public-proxy.service -n 80 --no-pager
ss -ltnp | grep -E ':3310[0-5]'
```

## Restart a Surfshark node

```bash
docker-compose restart surfshark-node-01
curl -x http://127.0.0.1:31001 https://api.ipify.org
```

Or through the API with rescan:

```bash
curl -X POST 'http://127.0.0.1:8808/nodes/surfshark-node-01/restart?refresh=true'
```

## Test public rotating locally

```bash
source secrets/public-proxy.env
curl --proxy "http://surfstudio-proxyId-rotate:${PROXY_STUDIO_PUBLIC_PROXY_PASSWORD}@127.0.0.1:33100" https://api.ipify.org
```

Run several times. The IP should vary across active nodes.

## Diagnose external timeout

```bash
ss -ltnp | grep -E ':3310[0-5]'
timeout 8 bash -lc '</dev/tcp/20.192.4.173/33100' && echo open || echo blocked
```

If local listener exists but public test is blocked, the issue is Azure/NSG, not the app.

## Open public TCP ports

Needs Azure portal or Azure CLI credentials. Open inbound TCP:

```text
33100-33105
```

Recommended labels:

- `proxy-studio-rotating` for `33100`
- `proxy-studio-static` for `33101-33105` if static public exposure is intentionally enabled later

## Regenerate location catalog

```bash
./scripts/generate_surfshark_location_catalog.py
git diff configs/surfshark-locations.json
```

The catalog is safe to commit because it contains only public profile metadata.
