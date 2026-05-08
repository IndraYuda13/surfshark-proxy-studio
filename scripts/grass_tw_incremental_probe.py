#!/usr/bin/env python3
from __future__ import annotations
import concurrent.futures as cf
import json, subprocess, time, urllib.request
from pathlib import Path
import yaml
ROOT=Path('/root/.openclaw/workspace/projects/surfshark-proxy-studio')
PROJECT='surfshark-proxy-studio'
LOG=ROOT/'logs/grass-tw-incremental-probe.jsonl'
STATE=ROOT/'state/grass-tw-incremental-result.json'

def log(**ev):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    ev['ts']=time.strftime('%Y-%m-%d %H:%M:%S')
    print(json.dumps(ev, ensure_ascii=False), flush=True)
    with LOG.open('a', encoding='utf-8') as f: f.write(json.dumps(ev, ensure_ascii=False)+'\n')

def run(cmd, timeout=120):
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, timeout=timeout)

def ip_for(port:int, timeout:int=15):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({'http':f'http://127.0.0.1:{port}','https':f'http://127.0.0.1:{port}'}))
    try:
        return opener.open('https://api.ipify.org', timeout=timeout).read().decode().strip()
    except Exception:
        return None

def container_name(node_id:str):
    return f'{PROJECT}_{node_id}_1'

def ensure_started(node, restart=False, wait=120):
    node_id=node['id']; port=int(node['http_proxy_port']); name=container_name(node_id)
    action='restart' if restart else 'start'
    res=run(['docker', action, name], timeout=180)
    if res.returncode != 0 and not restart:
        # already running or unhealthy: restart only this node, never broader ranges
        res=run(['docker','restart',name], timeout=180)
    if res.returncode != 0:
        log(event='docker_start_error', node_id=node_id, port=port, stderr=(res.stderr+res.stdout)[-800:])
        return {'node_id':node_id,'port':port,'ip':None,'ok':False,'error':'docker_start'}
    deadline=time.time()+wait
    ip=None
    while time.time()<deadline:
        ip=ip_for(port)
        if ip:
            break
        time.sleep(5)
    log(event='node_ip', node_id=node_id, port=port, ip=ip, restart=restart)
    return {'node_id':node_id,'port':port,'ip':ip,'ok':bool(ip),'error':None if ip else 'no_ip'}

def load_nodes(start:int,end:int):
    cfg=yaml.safe_load((ROOT/'configs/nodes.grass-tw25.yaml').read_text())
    out=[]
    for n in cfg['nodes']:
        num=int(str(n['id']).rsplit('-',1)[-1])
        if start <= num <= end:
            out.append(n)
    return out

def main():
    start,end=23,42
    nodes=load_nodes(start,end)
    # stop runners only. Do not touch OpenEarn 1..17. Existing 18..22 containers are also left alone.
    subprocess.run(['systemctl','stop','grass-original-fleet.service'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    accepted_ips=set()
    # Seed accepted set from currently reachable existing Grass nodes 18..22.
    for n in range(18,23):
        ip=ip_for(31000+n, timeout=8)
        if ip:
            accepted_ips.add(ip)
            log(event='seed_existing_ip', node_id=f'surfshark-node-{n:03d}', port=31000+n, ip=ip)
    results={}
    pending=list(nodes)
    for attempt in range(1,9):
        if not pending:
            break
        log(event='probe_round_start', attempt=attempt, pending=[n['id'] for n in pending], accepted_ips=sorted(accepted_ips))
        next_pending=[]
        for i in range(0,len(pending),3):
            batch=pending[i:i+3]
            with cf.ThreadPoolExecutor(max_workers=3) as ex:
                rows=list(ex.map(lambda node: ensure_started(node, restart=(attempt>1)), batch))
            for row in rows:
                node_id=row['node_id']; ip=row.get('ip')
                if not ip:
                    next_pending.append(next(n for n in nodes if n['id']==node_id))
                    results[node_id]=row
                elif ip in accepted_ips:
                    log(event='duplicate_ip_reject', node_id=node_id, port=row['port'], ip=ip)
                    # stop duplicate so it does not consume Surfshark session while waiting for next rotate
                    run(['docker','stop',container_name(node_id)], timeout=90)
                    next_pending.append(next(n for n in nodes if n['id']==node_id))
                    results[node_id]={**row,'ok':False,'error':'duplicate_ip'}
                else:
                    accepted_ips.add(ip)
                    results[node_id]={**row,'ok':True,'error':None}
                    log(event='accepted', node_id=node_id, port=row['port'], ip=ip)
            time.sleep(20)
        pending=next_pending
    final=[results.get(n['id'], {'node_id':n['id'],'port':int(n['http_proxy_port']),'ip':None,'ok':False,'error':'not_probed'}) for n in nodes]
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(final, indent=2), encoding='utf-8')
    log(event='summary', accepted=[r for r in final if r.get('ok')], rejected=[r for r in final if not r.get('ok')])
    return 0
if __name__=='__main__': raise SystemExit(main())
