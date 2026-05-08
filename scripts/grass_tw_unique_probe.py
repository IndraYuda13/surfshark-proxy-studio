#!/usr/bin/env python3
from __future__ import annotations
import concurrent.futures as cf
import json, subprocess, time, urllib.request
from pathlib import Path
import yaml
ROOT=Path('/root/.openclaw/workspace/projects/surfshark-proxy-studio')
PROJECT='surfshark-proxy-studio'
LOG=ROOT/'logs/grass-tw-unique-probe.jsonl'

def log(**ev):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    ev['ts']=time.strftime('%Y-%m-%d %H:%M:%S')
    print(json.dumps(ev, ensure_ascii=False), flush=True)
    with LOG.open('a', encoding='utf-8') as f: f.write(json.dumps(ev, ensure_ascii=False)+'\n')

def run(cmd, timeout=90):
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=timeout)

def ip_for(port:int, timeout:int=12):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({'http':f'http://127.0.0.1:{port}','https':f'http://127.0.0.1:{port}'}))
    try:
        return opener.open('https://api.ipify.org', timeout=timeout).read().decode().strip()
    except Exception:
        return None

def start_or_restart(node, restart=False, wait=90):
    node_id=node['id']; port=int(node['http_proxy_port']); name=f'{PROJECT}_{node_id}_1'
    if restart:
        res=run(['docker','restart',name], timeout=120)
    else:
        res=run(['docker','start',name], timeout=120)
        if res.returncode != 0 and 'is already in use' not in (res.stderr+res.stdout):
            # probably already running, restart it to force a fresh Surfshark exit
            res=run(['docker','restart',name], timeout=120)
    if res.returncode != 0:
        log(event='docker_start_error', node_id=node_id, port=port, stderr=res.stderr[-500:])
        return node_id, port, None
    deadline=time.time()+wait
    ip=None
    while time.time()<deadline:
        ip=ip_for(port)
        if ip: break
        time.sleep(5)
    log(event='node_ip', node_id=node_id, port=port, ip=ip, restart=restart)
    return node_id, port, ip

def main():
    cfg=yaml.safe_load((ROOT/'configs/nodes.grass-tw25.yaml').read_text())
    nodes=[n for n in cfg['nodes'] if 18 <= int(str(n['id']).rsplit('-',1)[-1]) <= 42]
    # fresh probe only Grass nodes, never 1..17
    subprocess.run(['systemctl','stop','grass-original-fleet.service'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    results={}
    for i in range(0,len(nodes),3):
        batch=nodes[i:i+3]
        with cf.ThreadPoolExecutor(max_workers=3) as ex:
            for node_id, port, ip in ex.map(lambda n: start_or_restart(n, restart=False), batch):
                results[node_id]={'port':port,'ip':ip}
        time.sleep(10)
    # Try to remove duplicates among healthy IPs. Keep the first occurrence, restart later duplicates.
    by_id={n['id']:n for n in nodes}
    for attempt in range(1,8):
        seen={}
        dup=[]
        missing=[]
        for n in nodes:
            r=results.get(n['id'],{})
            ip=r.get('ip')
            if not ip:
                missing.append(n['id'])
            elif ip in seen:
                dup.append(n['id'])
            else:
                seen[ip]=n['id']
        log(event='dedupe_round', attempt=attempt, unique=len(seen), dup=dup, missing=missing)
        targets=dup+missing
        if not targets:
            break
        for i in range(0,len(targets),3):
            batch=[by_id[t] for t in targets[i:i+3]]
            with cf.ThreadPoolExecutor(max_workers=3) as ex:
                for node_id, port, ip in ex.map(lambda n: start_or_restart(n, restart=True), batch):
                    results[node_id]={'port':port,'ip':ip}
            time.sleep(15)
    final=[]
    for n in nodes:
        r=results.get(n['id'],{})
        final.append({'node_id':n['id'],'port':r.get('port') or n['http_proxy_port'],'ip':r.get('ip')})
    (ROOT/'state').mkdir(exist_ok=True)
    (ROOT/'state/grass-tw25-ip-pool.json').write_text(json.dumps(final, indent=2), encoding='utf-8')
    counts={}
    for row in final:
        counts[row['ip']]=counts.get(row['ip'],0)+1
    log(event='summary', total=len(final), unique=len([ip for ip in counts if ip]), duplicates={ip:c for ip,c in counts.items() if ip and c>1}, missing=[r for r in final if not r['ip']])
    return 0
if __name__=='__main__': raise SystemExit(main())
