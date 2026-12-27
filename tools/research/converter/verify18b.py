# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Mode sweep, finer-field replay of distinct leaders and finer servo integration."""
from pathlib import Path
from itertools import product
import sys
from bank18b import tuning
from study18b import CASES
from kit13 import save,read
from provider18 import MODEL,require,footprint_area,file_hash
from flyback18 import windings,point
from spice18 import verify
from island18 import field
from score18 import Project,evaluate


def sweep():
    # Separate fixed-clock fixture. No variable-frequency part is forced into CCM.
    m = read(MODEL)
    w = dict(next(windings(m)),ratio=1.,L_H=12e-6,leak_H=.25e-6,flux_T_A=.04)
    cases = []
    for v,p,f in product((12,18,24),(.25,1,2,4,6,8),(160000,350000)):
        d = dict(winding=w,clock_Hz=f,clamp_V=22,fixed_pwm=True)
        try:
            x = point(m,d,v,5.,p)
        except ValueError as exc:
            cases.append(dict(v=v,p=p,clock=f,rejected=str(exc)))
            continue
        z = verify(m,d,x,5.,1024)
        cases.append(dict(v=v,p=p,clock=f,mode=x['mode'],valley=x['valley_A'],relative=z['relative']))
    return cases


def refine(root):
    save(root/'modes.json',sweep())
    report = {}
    for name,*_ in CASES:
        d = root/name/'out'
        j = read(d/'flyback.json')
        ledger = read(d/'ledger.json')
        a = read(d/'joint.json')
        result = {}
        used = set()
        for k in a['ranked']:
            record = a['records'][k]
            tag = record['layout']
            if tag in used:
                continue
            used.add(tag)
            b = ledger[tag]
            path = d/b['board']
            require(file_hash(path)==b['layout']['sha'],'changed archive')
            f = field(path,j['model'],direct=True,span=.8)
            design = a['designs'][record['design']]
            fine,_ = evaluate(j,design,Project(f,True),footprint_area(b['layout']),steps=40)
            result[k] = dict(base=record['metrics']['cycle_loss_W'],fine=fine['cycle_loss_W'],
                    excursion_V=tuning(j,design,dt=.5e-6)['excursion_V'])
            if len(used)==3:
                break
        report[name] = result
        save(root/'refined.json',report)
        print(name,result)


if __name__=='__main__':
    refine(Path(sys.argv[1]))
