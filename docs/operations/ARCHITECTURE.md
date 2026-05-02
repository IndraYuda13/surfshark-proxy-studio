# Surfshark Proxy Studio Architecture

## Goal

Run Surfshark as a private proxy fabric for automation work. The system is intentionally simple:

- OpenVPN containers own network isolation.
- Tinyproxy and Dante expose local HTTP/SOCKS proxies per node.
- The manager scores and exports nodes.
- The public relay exposes only an authenticated rotating endpoint when network rules allow it.

## Components

```text
Surfshark .ovpn + service credentials
        ↓
Docker OpenVPN node containers
        ↓
local HTTP 31001-31005 / SOCKS 32001-32005
        ↓
proxy-studio manager API :8808
        ↓
Cloudflared dashboard proxy-studio.indrayuda.my.id
```

Optional external proxy relay:

```text
client curl/browser
        ↓
20.192.4.173:33100 user/pass
        ↓
proxy-studio-public-proxy.service
        ↓
random local node 31001-31005
        ↓
Surfshark egress
```

## Public vs private mode

Public mode is rotating only:

- port `33100`
- username `surfstudio-proxyId-rotate`
- password from `secrets/public-proxy.env`

Private mode keeps static node proxies local:

- HTTP `127.0.0.1:31001-31005`
- SOCKS `127.0.0.1:32001-32005`

This prevents accidental exposure of every static node and keeps the Surfshark pool useful for internal captcha/research work.

## Location model

`configs/surfshark-locations.json` catalogs every Surfshark UDP profile currently available from the public configuration archive.

Default enabled policy:

- Indonesia profiles are marked `enabled_default=true`.
- Every other country is cataloged but off by default.

Promotion from catalog to active runtime should be deliberate: choose a location profile, map it to a runtime node slot, restart the node, then scan and score it.

## Rotation model

Current rotation modes:

- Node restart: reconnects the same OpenVPN profile. Surfshark may return a new IP in the same location.
- Public rotating relay: chooses one of the active local nodes per connection.

Future rotation target:

- Location-specific rotating endpoint such as `ID`, `SG`, `US`, etc.
- A node slot pool per location.
- Lease tracking and health-aware selection.

## Leak safety

The Docker node entrypoint:

- starts OpenVPN before proxy daemons
- rewrites DNS after tunnel creation
- blocks Docker embedded DNS
- allows egress only via OpenVPN endpoint or `tun0`
- drops IPv6 output
- exits if OpenVPN dies or `tun0` disappears

Verified behavior: killing OpenVPN caused proxy traffic to fail instead of leaking the VPS IP.
