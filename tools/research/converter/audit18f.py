# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Re-import the scored copper, re-solve, and challenge the predicted intervals in ngspice."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from sys import argv
from collections import Counter
import numpy as np
from study16d import timed
from cell18b import pulse
from cellcheck18b import verify
from boards18f import bom,drives,field,inspect,PARTS,LIB
from model18f import profile,prepare,score,efficiency,waveform,AXES,require
from kit13 import read,save,digest
from search18f import rank
from board15 import file_hash


def resolve(ledger,key):
    k,tag = key.split('|')
    b = ledger[k]
    return b,b['choices'][tag]


def export(base,path,b,d,builder=bom):
    a = PARTS[d['part']]
    p,old = builder(a,d),builder(a,b['template'])
    src = base/b['board']
    require(file_hash(src)==b['layout']['sha'],'copper changed')
    raw = src.read_text(encoding='utf8')
    for k,prev in old.items():
        require(prev['lands']==p[k]['lands'] and prev['pins']==p[k]['pins'],'different land pattern')
        if p[k]['value']!=prev['value']:
            token = '(property "Value" "'+prev['value']+'"'
            blocks = raw.split('(footprint ')
            matches = [i for i,block in enumerate(blocks) if i and '(property "Reference" "'+k+'"' in block]
            require(len(matches)==1 and blocks[matches[0]].count(token)==1,'ambiguous value '+k)
            i = matches[0]
            blocks[i] = blocks[i].replace(token,'(property "Value" "'+p[k]['value']+'"')
            raw = '(footprint '.join(blocks)
    path.write_text(raw,encoding='utf8')
    inspect(path,p)
    return p


def replay(task,adapter=None):
    base,key,b,x,s = task
    d = x['design']
    a = PARTS[d['part']]
    path = base/'verified'/(digest(key)[:16]+'.kicad_pcb')
    if adapter:
        adapter.export_board(base,path,b,d)
        f = field(path,True,adapter.ports(a))
    else:
        export(base,path,b,d)
        f = field(path,True,drives(a))
    dr = float(abs(f['R']-b['R']).max())
    dl = float(abs(f['L']-b['L']).max())
    p = adapter.plan(s,d) if adapter else prepare(s,d)
    y = (adapter.metrics if adapter else score)(p,f['R'],f['L'],b['layout']['area_mm2'],b['layout']['quality']['neck_mm'])
    cases = []
    lo,hi = s['vin_V']
    for v in sorted({lo,hi,(lo+hi)/2}):
        for ma,w in s['loads']:
            r = waveform(d['part'],d['uH'],v,ma)[0]
            # Independently test the resulting routed R-L pulse. Stiff output
            # isolates integration accuracy from proprietary feedback laws.
            z = pulse(v,1.8,ma*.001,r['rh']+f['R'][0,0],r['rl']+f['R'][1,1],
                      L=d['uH']*1e-6,f=(PARTS[d['part']]['clock_MHz']*1e6 if r['mode']=='PWM' else 1.8/(v*r['on'])))
            cases.append(verify(dict(z,inductance_H=d['uH']*1e-6)))
    return dict(key=key,delta_W=abs(y['loss_W']-x['metrics']['loss_W']),R_ohm=dr,L_H=dl,
                cases=len(cases),spice={k:max(t[k] for t in cases) for k in cases[0] if k!='mode'})


def validate_curves():
    rows = []
    for part,a in PARTS.items():
        for v,ys in a['holdout_pct'].items():
            for ma,y in zip(LIB['holdout_mA'],ys):
                est = efficiency(part,float(v),ma)*100
                rows.append(dict(part=part,v=float(v),mA=ma,expected_pct=y,estimated_pct=est,error_pp=est-y))
    return rows


def run(base,workers):
    raw = read(base/'input.json')['raw']
    s = profile(raw)
    ledger = read(base/'ledger.json')
    (base/'verified').mkdir(exist_ok=True)
    front = rank(ledger)
    require(front==read(base/'summary.json')['front'],'stale results')
    items = {k+'|'+tag:x for k,b in ledger.items() for tag,x in b.get('choices',{}).items()}
    # Independent all-pairs dominance check on every combination.
    axes = AXES+(['inverse_hours'] if s['curve'] else [])
    v = np.array([[x['metrics'][a] for a in axes] for x in items.values()])
    direct = {k for k,y in zip(items,v) if not np.any((v<=y).all(axis=1)&(v<y).any(axis=1))}
    require(direct==set(front),'front mismatch')
    leaders = {}
    for k in sorted(items,key=lambda k:([items[k]['metrics'][a] for a in AXES],k)):
        leaders.setdefault(items[k]['design']['part'],k)
    checks = set(leaders.values())
    checks.update(min(front,key=lambda k:items[k]['metrics'][axis]) for axis in axes)
    for part in leaders:
        keys = sorted((k for k in items if items[k]['design']['part']==part),key=digest)
        checks.update(keys[:5])
    jobs = [(base,k,*resolve(ledger,k),s) for k in sorted(checks)]
    def test():
        with ProcessPoolExecutor(workers) as pool:
            return list(pool.map(replay,jobs))
    results,clock = timed(test)
    report = dict(eligible=len(items),attempts=len(ledger),routed=sum('board' in b for b in ledger.values()),
        unique=len({b['layout']['copper'] for b in ledger.values() if 'layout' in b}),
        failures=Counter(b['attempts'][-1] for b in ledger.values() if 'board' not in b),
        leaders=leaders,front=front,checks=results,clock=clock,curves=validate_curves(),release=False)
    save(base/'audit.json',report)
    print(leaders,len(front),len(results))


if __name__=='__main__':
    run(Path(argv[1]),int(argv[2]))
