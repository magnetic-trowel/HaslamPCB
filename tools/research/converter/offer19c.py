# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Create a host request and module menu from the M19b/M19c fixture families."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from haslam.board.kicad_file import load
from haslam.stage.converter import bind
from haslam.stage.negotiate import Exchange
from fixture19c import recipes


def problem(src, loads=None):
    h = src.stem
    board = load(src)
    high = loads is not None or h in ('watt','dual')
    fp = {f.ref:f for f in board.footprints}
    w,y = json.loads((src.parent/'board.json').read_text())['outline']
    supply = 'VIN' if high else 'BAT'
    planes = dict(ground=dict(layer='B.Cu',net='GND'),power=dict(layer='F.Cu',net=supply))
    request = dict(ambient_C=25.,film_W_m2K=12.,allow_spread=True,planes=planes,cells={})
    menu = {}
    if high:
        groups = list(recipes(src.parents[1]))
    else:
        recipe = json.loads(next((Path('haslam-work')/h).rglob('recipe.json')).read_text())
        groups = [dict(low=recipe)]
    for i,group in enumerate(groups):
        variants = []
        for name,t in sorted(group.items(),key=lambda x:x[0]!='b00003'):
            m = bind(board,t)
            if high:
                heat = t['loss']-t['copper_W']
            else:
                metrics = t['selection']['choices'][0]['metrics']
                heat = metrics['loss_W']-metrics['copper_W']
            m.update(variant=name,heat_W=heat,internal_W=heat)
            variants.append(m)
        k = variants[0]['source']['cell']
        menu[k] = variants
        cx,cy = (w*(i+.5)/len(groups),y/2)
        radius = 12 if high else 4.5
        targets = ['J'+str(i+2)] if high else [r for r in fp if r.startswith('R')]
        links = []
        amps = loads[i] if loads else {r:(3 if high else .05)/len(targets) for r in targets}
        supply_A = sum(amps.values())*.24 if high else .03
        for ref,role,current in [('J1','vin',supply_A)]+[(r,'vout',a) for r,a in amps.items()]:
            for n in (role,'gnd'):
                # Switched returns approach the load connector via a low-side FET.
                pad = next(p for p in fp[ref].pads if
                           (p.number=='2' if loads and n=='gnd' else p.net==variants[0]['nets'][n]))
                side = cx+radius*(1 if pad.x>cx else -1)
                links.append(dict(role=n,xy=[pad.x,pad.y],terminal=ref+'.'+pad.number,
                                  access=[[side,cy-radius/2],[side,cy+radius/2]],A=current,
                                  width_mm=1 if high else .25))
        request['cells'][k] = dict(box=[cx-radius,cy-radius,cx+radius,cy+radius],
                                     links=links,step_mm=radius/2,spread_mm=radius*.6)
    return Exchange(src,board,request,menu)


def prepare(src,dest,mode,index=None,exchange=None):
    ex = exchange or problem(src)
    planes = mode=='planes'
    if mode in ('feedback','planes'):
        prev = dest.parent/(src.stem+'-v1')
        report = json.loads((prev/'agreement/agreement.json').read_text())
        from report19c import audit
        observed = audit(prev)
        ex = ex.reopen(report, observed)
        mode = 'full'
    best = ex.search(mode)
    if planes:
        best = min((r for r in ex.archive if r['resource']=='both'),
                   key=lambda r:r['vector'][0],default=best)
    if index is not None:
        best = ex.archive[index]
    return materialize(src,dest,ex,best,mode)


def materialize(src,dest,ex,best,mode):
    dest.mkdir(parents=True,exist_ok=True)
    report = ex.commit(best,dest/'menu')
    for suffix in ('.kicad_pro','.kicad_dru','.haslam_intent.json'):
        shutil.copy(src.with_suffix(suffix),dest)
    if report['zones']:
        subprocess.run([os.environ['HASLAM_KICAD_PYTHON'],Path(__file__).with_name('planes19c.py'),
                        src,dest/src.name,dest/'menu/agreement.json'],check=True)
    else:
        shutil.copy(src,dest)
    print(src.stem,mode,len(ex.archive),report['chosen']['resource'],
          [(k,v['variant'],v['pose']) for k,v in report['chosen']['cells'].items()],flush=True)


if __name__=='__main__':
    prepare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]) if len(sys.argv)>4 else None)
