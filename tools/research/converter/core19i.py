# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Generate independent routed cores for the solar-controller host study."""
from pathlib import Path
import os,sys,json
from multiprocessing import Pool
from families19g import arrange
from fresh19g import cpu,copy_host,load,drc,emit,route,filled
from evolve19h import move
from repair19g import stitches

def fresh(raw,seed):
    import random
    r=random.Random(seed)
    x=r.randrange(78,87)
    return move(raw,{'J1':(4,r.randrange(9,68)), 'J2':(106,r.randrange(8,27)),
                     'J3':(106,r.randrange(36,51)), 'J4':(106,r.randrange(61,72)),
                     'U4':(x,r.randrange(5,25))})

def core(seed):
    start=cpu()
    src=Path('designs/sun/out')
    out=Path(os.environ['I'])/f'base{seed}'
    p=copy_host(src,out)
    table=out/'fp-lib-table'
    table.write_text(table.read_text().replace('${KIPRJMOD}',str(src.resolve())))
    pro=p.with_suffix('.kicad_pro')
    pro.write_text(pro.read_text().replace('"clearance": 0.2','"clearance": 0.16'))
    data=json.loads(pro.read_text())
    data['board']['design_settings']['rules'].update(min_clearance=.16,min_track_width=.16,
        min_via_diameter=.46,min_through_hole_diameter=.23,min_via_annular_width=.11)
    pro.write_text(json.dumps(data,indent=2))
    base=src/p.name
    p.write_text(fresh(base.read_text(),seed))
    poses=arrange(load(p),seed,{'L1':27,'Q1':17,'Q2':15,'Q3':16,'Q4':14,'Q5':12,'R1':16,'R2':16,'F1':14,'F2':14,'D1':13})
    raw=move(p.read_text(),poses)
    (out/'blank.pcb').write_text(raw)
    p.write_text(raw)
    b=load(p)

    try:
        tracks,vias,tries=route(b,seed,tries=25,plane='GND',wire=.16,diam=.46,gap=.16,fanout=True,layers=3)
    except ValueError as e:
        return seed,str(e),cpu()-start
    for _ in range(2):
        p.write_text(raw)
        from elastic19f import apply,pt
        copper=raw.rstrip()[:-1]
        for net,z,a,c in tracks:
            copper+=f'\n(segment (start {pt(a)}) (end {pt(c)}) (width 0.16) (layer "{b.stackup.copper[-int(z)]}") (net {json.dumps(net)}))'
        zones=[dict(net='GND',layer=l,outline=[(0,0),(112,0),(112,82),(0,82)],holes=[]) for l in b.stackup.copper[1:2]]
        p.write_text(apply(copper+')',dict(zones=zones,vias=vias)))
        result=drc(p)
        if not result['opens'] or result['errors']:
            break
        break
    return seed,tries,str(result)[:140],cpu()-start

if __name__=='__main__':
    with Pool(10) as pool:
        for row in pool.imap_unordered(core,map(int,sys.argv[1:])):
            print(row,flush=True)
