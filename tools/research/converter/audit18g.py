# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rebuild finalists and verify geometry, field replay, SPICE, OCV integration and curves."""
import sys
import shutil
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import numpy as np
from audit18f import export,resolve,replay,validate_curves,file_hash
from campaign18g import drc,read,save,register,require,rank
from escape18g import devices,ports
from power18g import PARTS,metrics,plan,scenario,capacitor
from model18f import prepare


def export_board(base,path,b,d):
    p = export(base,path,b,d,devices)
    project = (base/b['board']).with_suffix('.kicad_pro')
    if project.exists():
        shutil.copyfile(project,path.with_suffix('.kicad_pro'))
    require(drc(path),'export DRC')
    return p


def check(task):
    return replay(task,sys.modules[__name__])


def common(s,b,d):
    # Same reference ESR and capacitor assumptions as the control.
    p = prepare(s,d)
    return metrics(p,np.array(b['R']),np.array(b['L']),b['layout']['area_mm2'],b['layout']['quality']['neck_mm'])


def run(root,workers,milestone='M18g'):
    base = root/'modern'
    raw = read(base/'input.json')['raw']
    s = scenario(raw)
    fine = scenario(raw,7)
    ledger = read(base/'ledger.json')
    front = read(base/'summary.json')['front']
    require(set(front)==set(rank(ledger)),'front changed')
    leaders = {}
    for k in front:
        b,x = resolve(ledger,k)
        leaders.setdefault(x['design']['part'],k)
    (base/'verified').mkdir(exist_ok=True)
    out = root/'boards'
    out.mkdir(exist_ok=True)
    extra = [k for k,b in ledger.items() if 'choices' in b and 'drc' not in b]
    with ProcessPoolExecutor(workers,initializer=register) as pool:
        independent = dict(zip(extra,pool.map(drc,[base/ledger[k]['board'] for k in extra])))
        checks = list(pool.map(check,[(base,k,*resolve(ledger,k),s) for k in leaders.values()]))
    rows = []
    report = {}
    for j,(part,k) in enumerate(leaders.items()):
        b,x = resolve(ledger,k)
        d = x['design']
        path = out/(part.replace('/','-')+'.kicad_pcb')
        p = export_board(base,path,b,d)
        m = x['metrics']
        hi = metrics(plan(fine,d),np.array(b['R']),np.array(b['L']),m['area_mm2'],m['neck_mm'])
        z = dict(x,id=k,sha=file_hash(path),efficiency=m['efficiency'],battery_efficiency=s['mean']/(s['mean']+m['battery_W']),
                 common=common(s,b,d),integration_delta_s=3600*abs(hi['hours']-m['hours']),
                 output_uF=capacitor(d['C2'],1.8),bom={r:t['value'] for r,t in p.items()})
        report[part] = z
        print(part,k,z['battery_efficiency'],m['efficiency'],m['hours'],flush=True)
        rows.append((path,dict(b,layout=dict(b['layout'],sha=z['sha'])),p,z))
    ref = root/'control'
    old = read(ref/'ledger.json')
    key = read(ref/'summary.json')['front'][0]
    b,x = resolve(old,key)
    baseline = dict(x,key=key,common=common(s,b,x['design']),clock=read(ref/'clock.json'))
    eligible = [b for k,b in ledger.items() if 'choices' in b and independent.get(k,True)]
    curves = validate_curves()
    summary = dict(raw=raw,leaders=report,clock=read(base/'clock.json'),baseline=baseline,
                   front=len(front),attempts=len(ledger),eligible=len(eligible),unique=len({b['layout']['sha'] for b in eligible}),
                   per_controller=Counter(b['template']['part'] for b in eligible),
                   choices=sum(len(b['choices']) for b in eligible),checks=checks,curves=curves,
                   holdout_mae_pp=float(np.mean([abs(y['error_pp']) for y in curves])),
                   extra_drc=len(extra),extra_failures=[k for k,v in independent.items() if not v],
                   profile_worker_s={k:sum(b[k] for b in eligible) for k in ['routing_s','field_s','score_s']},
                   release=False)
    save(out/'evidence.json',summary)
    from report18f import render
    for j in range(0,len(rows),3):
        dest = out if j==0 else out/'other'
        dest.mkdir(exist_ok=True)
        render(dest,rows[j:j+3],milestone)


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
