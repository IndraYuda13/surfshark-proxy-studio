# Surfshark Proxy Studio

Surfshark-only proxy pool MVP for running multiple VPN nodes on a VPS, exposing each node as a local proxy, scoring IP quality, and exporting the best proxies.

## MVP scope

- 5 Surfshark OpenVPN node containers.
- HTTP proxies bound locally on `127.0.0.1:31001-31005`.
- SOCKS5 proxies bound locally on `127.0.0.1:32001-32005`.
- Scanner checks ip-api, proxycheck, and generic reCAPTCHA readiness.
- Scores stay general-purpose. There are no ClaimCoin, OnlyFaucet, OpenEarn, or other target-specific score names.
- Manager API and CLI can list, export, restart, rotate, enable, and disable nodes.

## Repository layout

- `configs/nodes.example.yaml` safe example config for 5 nodes.
- `configs/nodes.yaml` ignored runtime config copied from the example.
- `configs/surfshark/*.ovpn` ignored Surfshark OpenVPN profiles.
- `secrets/surfshark.auth` ignored Surfshark manual service credentials.
- `data/proxy-studio.sqlite` ignored runtime SQLite database.
- `docker/node/` leak-hardened node image with OpenVPN, tinyproxy, and dante-server.
- `src/proxy_studio/` manager package.
- `tests/` pytest suite.

## Secret setup

Create the ignored runtime files:

```bash
cp configs/nodes.example.yaml configs/nodes.yaml
mkdir -p configs/surfshark secrets data
chmod 700 secrets
nano secrets/surfshark.auth
chmod 600 secrets/surfshark.auth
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

Do not commit `secrets/surfshark.auth`, `configs/nodes.yaml`, `.ovpn` profiles, runtime databases, or logs.

## Local development

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
pytest -v
```

## Docker Compose compatibility

This host currently has `docker-compose` v1. Use `docker-compose` here unless Docker Compose v2 is installed.

```bash
docker-compose config >/tmp/proxy-studio-compose.yml
```

Equivalent v2 command on hosts with the plugin:

```bash
docker compose config >/tmp/proxy-studio-compose.yml
```

## Run nodes

Build and start all five nodes:

```bash
docker-compose up -d --build \
  surfshark-node-01 \
  surfshark-node-02 \
  surfshark-node-03 \
  surfshark-node-04 \
  surfshark-node-05
```

Start one node first during live verification:

```bash
docker-compose up -d --build surfshark-node-01
```

Check logs without printing credentials:

```bash
docker-compose logs --tail=100 surfshark-node-01
```

Smoke the local proxies:

```bash
curl --proxy http://127.0.0.1:31001 https://api.ipify.org
curl --socks5-hostname 127.0.0.1:32001 https://api.ipify.org
```

## Scan and export

```bash
proxy-studio init --config configs/nodes.yaml
proxy-studio scan --config configs/nodes.yaml
proxy-studio status --config configs/nodes.yaml
proxy-studio best --config configs/nodes.yaml
proxy-studio export --config configs/nodes.yaml --grade '✅ usable'
proxy-studio export --config configs/nodes.yaml --risk-max 20
```

## Manager API and web studio

Start the API locally:

```bash
proxy-studio serve --config configs/nodes.yaml
```

Open the built-in studio:

```text
http://127.0.0.1:8808/studio
```

Useful endpoints:

```bash
curl http://127.0.0.1:8808/health
curl http://127.0.0.1:8808/catalog
curl http://127.0.0.1:8808/proxies
curl http://127.0.0.1:8808/proxies/best
curl http://127.0.0.1:8808/export.txt
curl 'http://127.0.0.1:8808/proxies?risk_max=20&hosting=false&proxy=false'
curl -X POST http://127.0.0.1:8808/nodes/surfshark-node-01/restart
curl -X POST http://127.0.0.1:8808/nodes/surfshark-node-01/rotate
```

## Rotation

MVP supports deterministic rotation by restarting a node and optionally switching OpenVPN profiles. Surfshark app-native Rotating IP is reserved for future `app_native` mode only if a reliable container or CLI lane is proven.

## Live setup checklist

Use this before calling a deployment ready:

- [ ] `configs/nodes.yaml` exists and has 5 enabled Surfshark nodes.
- [ ] `secrets/surfshark.auth` exists, is chmod `600`, and is not tracked by git.
- [ ] `configs/surfshark/node-01.ovpn` through `node-05.ovpn` exist and are not tracked by git.
- [ ] `docker-compose config` exits 0 on this host.
- [ ] `docker-compose up -d --build surfshark-node-01` starts one node.
- [ ] Node logs show OpenVPN tunnel established and no repeated watchdog restarts.
- [ ] HTTP proxy smoke returns an IP through `127.0.0.1:31001`.
- [ ] SOCKS proxy smoke returns an IP through `127.0.0.1:32001`.
- [ ] DNS leak guard evidence is captured from inside the node or by outbound probe.
- [ ] All five nodes start cleanly.
- [ ] `proxy-studio init`, `scan`, `status`, and `export` run against `configs/nodes.yaml`.
- [ ] API `/health`, `/proxies`, `/proxies/best`, and `/export.txt` respond locally.
- [ ] `git status --short` does not show secrets, `.ovpn` files, or runtime databases.
