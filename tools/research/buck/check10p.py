# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-evaluate a chosen board on a finer mesh and stamp its AC network in ngspice."""
import json
from pathlib import Path
from joint10 import cases,Choice,extract,evaluate,build,BAND
from evolve10 import digest,write
from pour10 import verify,inspect,fill,generate
from spice8c import coupled


def check(out,name):
    family,side,series,shunt = name.split('-')
    item = json.loads((out/(family+'.json')).read_text())
    row = item['pair'][int(side)]
    src = out/(row['id']+'.kicad_pcb')
    if digest(src)!=row['sha']:
        raise ValueError('board changed')
    d = Choice(**dict(item['choice'],series=int(series),shunt=int(shunt)))
    ref = next(v for v in row['full']['rows'] if Choice(**v['choice'])==d)
    target = out/(name+'.kicad_pcb')
    routes = generate(d,item['seed'],item['width'])
    fill(target,d,routes,row['half'],item['stack'])
    # Footprint values may change, but all routing and filled copper must match.
    if geometry_key(src)!=geometry_key(target):
        raise ValueError('replay copper mismatch')
    field = extract(target,d,1.2,band=BAND)
    bounds = cases(d,field)
    fine = evaluate(d,build(d),bounds,128,True)
    r = next(p for p in bounds[0]['points'] if p['vin']==15)
    spice = [coupled(r,k,True,population=d.bank) for k in (1,3,11,40,100,128)]
    delta = {k:fine[k]-ref[k] for k in ('filtered_V','loss_W','peak_A','phase_deg')}
    result = dict(id=name,sha=digest(target),source=row['sha'],delta=delta,spice=spice,
                  parts=build(d),fine=fine,release=False)
    write(out/(name+'.check'),result)
    print(name,delta,max(v['V'] for v in spice),max(v['A'] for v in spice),flush=True)


def geometry_key(path):
    from mount5 import load,saved_fills
    b = load(path)
    return (sorted((t.net,t.layer,t.start,t.end,t.width) for t in b.tracks),
            sorted((v.net,v.x,v.y,v.drill,v.size) for v in b.vias),
            sorted((f.ref,f.x,f.y) for f in b.footprints),
            sorted((k,l,g.normalize().wkb) for k,l,g in saved_fills(path)))


if __name__=='__main__':
    import sys
    for name in sys.argv[2:]:
        check(Path(sys.argv[1]),name)
