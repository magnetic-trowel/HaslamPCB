# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Evolve placements by land family, sharing routing and extraction with compatible BOMs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from sys import argv
from time import perf_counter
import subprocess
import os
import json
import atexit
from kit13 import read,save
from study16d import timed
from search18f import rank
from boards18f import field
from escape18g import route,ports
from power18g import groups,scenario,metrics,PARTS,require,register
from kicad_command import kicad_cli

helper = None


def check(path,refill,report):
    global helper
    if helper is None:
        helper = subprocess.Popen([os.environ['HASLAM_KICAD_PYTHON'],'-u',str(Path(__file__).with_name('fill18g.py'))],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        atexit.register(helper.stdin.close)
    print(json.dumps([str(path.resolve()),refill]),file=helper.stdin,flush=True)
    n = json.loads(helper.stdout.readline())
    if isinstance(n,str):
        raise RuntimeError(n)
    require(n==0,'incremental connectivity')
    # This is only the placement screen. Keep its report distinct from KiCad DRC.
    save(report,dict(unconnected_items=[],violations=[],screen_only=True))


def drc(path):
    report = path.with_suffix('.full.json')
    subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones',
                    '--format','json','-o',str(report),str(path)],check=True,capture_output=True,timeout=120)
    x = read(report)
    return not x['unconnected_items'] and all(t['type']=='lib_footprint_issues' for t in x['violations'])


def work(job):
    path,plans,seed,parent,*mode = job
    d = next(iter(plans.values()))['d']
    a = PARTS[d['part']]
    failures = []
    t = perf_counter()
    for i in range(10 if a['package'] in ('FC8','WLCSP6') else 4):
        try:
            b = route(path,a,d,seed+i*1000003,parent if not i else None,
                      check if os.getenv('HASLAM_KICAD_PYTHON') else None,stack=mode[2] if len(mode)>2 else None)
            t1 = perf_counter()
            if mode and mode[0]>=3:
                from reuse18i import extract
                f = extract(path,ports(a),mode[0]-2,mode[1])
            elif mode and mode[0]:
                from project18h import extract_ports
                f = extract_ports(path,ports(a),mode[0])
            else:
                f = field(path,False,ports(a),electrical_only=True)
            t2 = perf_counter()
            choices = {k:dict(design=p['d'],metrics=metrics(p,f['R'],f['L'],b['area_mm2'],b['quality']['neck_mm']))
                       for k,p in plans.items()}
            return dict(board=path.name,layout=b,template=d,choices=choices,attempts=failures,
                        reuse=f.get("reuse"),generation=mode[1] if len(mode)>1 else None,
                        seed=seed,faces=f['faces'],R=f['R'].tolist(),L=f['L'].tolist(),
                        routing_s=t1-t,field_s=t2-t1,score_s=perf_counter()-t2)
        except (ValueError,ArithmeticError,subprocess.TimeoutExpired) as e:
            failures.append(str(e)[:100])
    return dict(seed=seed,attempts=failures)


def run(raw,out,count,workers,seed,fab=.2,*,acceleration=0,stack=None,controller=None):
    require(.075<=fab<=.2 and workers>0 and seed>=0,'process or budget')
    plans,held = groups(scenario(raw),fab)
    if controller is not None:
        plans = {k:g for k,g in plans.items() if next(iter(g.values()))['d']['part']==controller}
        require(plans,'no compatible controller for this process and brief')
    require(len(plans)<=count,'insufficient budget')
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',dict(raw=raw,seed=seed,count=count,held=held,fab_mm=fab,acceleration=acceleration,stack=stack,controller=controller,
                               screen=[list(v) for v in plans.values()]))
    ledger = {}
    fast = bool(os.getenv('HASLAM_KICAD_PYTHON'))
    with ProcessPoolExecutor(workers,initializer=register) as pool:
        for start in range(0,count,len(plans)*4):
            jobs = []
            for i in range(start,min(start+len(plans)*4,count)):
                n,j = divmod(i,len(plans))
                prefix = chr(65+j)
                sub = {k:b for k,b in ledger.items() if k.startswith(prefix)}
                keys = list(dict.fromkeys(k.split('|')[0] for k in rank(sub)))
                parent = ledger[keys[(n//2)%len(keys)]]['layout']['pos'] if keys and n%2 else None
                jobs.append((out/f'{prefix}{n:04d}.kicad_pcb',list(plans.values())[j],seed+i,parent,acceleration,start//(len(plans)*4),stack))
            for job,b in zip(jobs,pool.map(work,jobs)):
                ledger[job[0].stem] = b
            print(len(ledger),sum('choices' in b for b in ledger.values()),flush=True)
        # Removing an illegal leader can expose a formerly dominated design.
        checked = set()
        while fast:
            pending = sorted({k.split('|')[0] for k in rank(ledger)}-checked)
            if not pending:
                break
            for k,ok in zip(pending,pool.map(drc,[out/ledger[k]['board'] for k in pending])):
                checked.add(k)
                ledger[k]['drc'] = ok
                if not ok:
                    ledger[k].pop('choices')
                    ledger[k]['attempts'].append('full DRC')
    save(out/'ledger.json',ledger)
    front = rank(ledger)
    require(front,'routing exhausted')
    def hours(k):
        board,tag = k.split('|')
        return ledger[board]['choices'][tag]['metrics']['hours']
    front.sort(key=hours,reverse=True)
    save(out/'summary.json',dict(leader=front[0],front=front,release=False,full_checks=len(checked) if fast else count,
        assumptions='Typical curves, ESR transfer, independent load and OCV. No hardware calibration.'))
    return front


if __name__=='__main__':
    out = Path(argv[2])
    keys,clock = timed(lambda:run(read(Path(argv[1])),out,*map(int,argv[3:6]),float(argv[6])))
    save(out/'clock.json',clock)
    print(keys[0],clock)
