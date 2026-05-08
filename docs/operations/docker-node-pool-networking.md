# Docker Node Pool Networking Rule

## Hard rule

All Surfshark Proxy Studio node containers must run on the compose network:

```text
surfshark-proxy-studio_default
```

Do **not** create generated pool nodes on Docker's default bridge network.

## Why

A live Grass TW5 bug showed that a generated node can appear partially connected while still being unusable:

- OpenVPN `tun0` exists
- route through VPN exists
- tinyproxy listens on the local port
- but HTTP proxy returns `500 Unable to connect`
- SOCKS times out
- direct curl inside the container can fail DNS/outbound

The root cause was the node container being created on Docker's default bridge instead of `surfshark-proxy-studio_default`.

Known-good legacy nodes such as `surfshark-node-10` run on `surfshark-proxy-studio_default`. Generated nodes must match that.

## Required docker create/run flags

Generated node containers must include at minimum:

```bash
--network surfshark-proxy-studio_default
--cap-add NET_ADMIN
--device /dev/net/tun:/dev/net/tun
-v /root/.openclaw/workspace/projects/surfshark-proxy-studio/configs/surfshark:/vpn:ro
-v /root/.openclaw/workspace/projects/surfshark-proxy-studio/secrets/surfshark.auth:/run/secrets/surfshark_auth:ro
-p 127.0.0.1:<http-port>:8080
-p 127.0.0.1:<socks-port>:1080
--log-driver json-file --log-opt max-size=5m --log-opt max-file=2
```

## Verification gate

Before calling a node usable, run:

```bash
docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{$v.IPAddress}}{{end}}' <container>
curl -m 20 -x http://127.0.0.1:<http-port> https://api.ipify.org
```

Expected:

- network is `surfshark-proxy-studio_default`
- curl returns a public egress IP

Do not treat `tun0` UP alone as success.
