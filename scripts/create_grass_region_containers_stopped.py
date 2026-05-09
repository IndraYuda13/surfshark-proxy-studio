#!/usr/bin/env python3
from __future__ import annotations
import subprocess
from pathlib import Path
import yaml
ROOT=Path('/root/.openclaw/workspace/projects/surfshark-proxy-studio')
cfg=yaml.safe_load((ROOT/'configs/nodes.grass-regions.yaml').read_text())
created=0
for n in cfg['nodes']:
    num=int(str(n['id']).rsplit('-',1)[-1])
    if not (18 <= num <= 57):
        continue
    name=f"surfshark-proxy-studio_{n['id']}_1"
    subprocess.run(['docker','rm','-f',name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ovpn=Path(n['ovpn_profile']).name
    cmd=[
        'docker','create','--name',name,'--restart','unless-stopped','--network','surfshark-proxy-studio_default','--cap-add','NET_ADMIN',
        '--sysctl','net.ipv6.conf.all.disable_ipv6=1','--sysctl','net.ipv6.conf.default.disable_ipv6=1',
        '--device','/dev/net/tun:/dev/net/tun',
        '-v',f"{ROOT/'configs'/'surfshark'}:/vpn:ro",
        '-v',f"{ROOT/'secrets'/'surfshark.auth'}:/run/secrets/surfshark_auth:ro",
        '-e','AUTO_RECONNECT=1','-e','HEALTHCHECK_URL=https://api.ipify.org','-e','HEALTHCHECK_INTERVAL=30','-e','HEALTHCHECK_FAILS=3','-e','HEALTHCHECK_TIMEOUT=10',
        '-e',f"OVPN_PROFILE=/vpn/{ovpn}",'-e','HTTP_PORT=8080','-e','SOCKS_PORT=1080',
        '-p',f"127.0.0.1:{n['http_proxy_port']}:8080",'-p',f"127.0.0.1:{n['socks_proxy_port']}:1080",
        '--log-driver','json-file','--log-opt','max-size=5m','--log-opt','max-file=2',
        '--label','com.docker.compose.project=surfshark-proxy-studio','--label',f"com.docker.compose.service={n['id']}",
        'surfshark-proxy-studio_surfshark-node-17:latest'
    ]
    res=subprocess.run(cmd, text=True, capture_output=True, timeout=90)
    if res.returncode:
        print('CREATE_ERROR',n['id'],res.stderr[-300:])
    else:
        created+=1
print('created',created)
