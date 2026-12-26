# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold independent replay, host invariants, reciprocity and higher-resolution checks."""
import json,sys
from pathlib import Path
from multiprocessing import Pool
from collections import Counter
import numpy as np
from field19d import load,fills_of,verify,Fields,sources,FREQ
from trial19g import read
from trial19f import cpu

CAP=60.
SEEDS=(317,811,1549)


def primary(root):
    return [root/f'{i}-{SEEDS[i%3]}' for i in range(30,350)]


def clean(d):
    return not (d.get('failed') or d['opens'] or d['parity'] or d['errors'])


def geometry(b):
    return sorted((f.ref,f.x,f.y,f.rot,f.side,sorted((p.number,p.net) for p in f.pads)) for f in b.footprints)


def inspect(folder):
    info=read(folder/'base/route.json')
    name=info['family']+'.kicad_pcb'
    b=load(folder/'blank'/name)
    assert not (b.tracks or b.zones or b.vias)
    fp=geometry(b)
    result={}
    for key in ['base','f','g','rescue']:
        d=folder/key
        if not (d/'drc.json').exists():
            continue
        report=read(d/'drc.json')
        if report['unconnected_items'] or report['schematic_parity'] or any(
                v['severity']=='error' for v in report['violations']):
            continue
        new=load(d/name)
        assert new.tracks and new.vias and geometry(new)==fp
        assert new.outline[0].equals(b.outline[0])
        result[key]=dict(tracks=len(new.tracks),vias=len(new.vias),
                         warnings=dict(Counter(v['type'] for v in report['violations'])))
    return result


def verify_field(board,fills,pitch):
    """Cross-check integrated DC I²R against independent terminal work.
    Exchange drive and observation to check reciprocity at switching frequency.
    """
    fields=Fields(board,fills,pitch)
    drive,_=sources(board)
    worst=0.
    for n,row in drive.items():
        currents={k:float(np.mean(v)) for k,v in row.items()}
        power,_,volts=fields.solve(n,currents)
        work=sum(v*volts[k] for k,v in currents.items() if v)
        worst=max(worst,abs(work-power)/power)
    row=drive['GND']
    phasors={k:np.fft.rfft(v)[1]*np.sqrt(2)/len(v) for k,v in row.items() if np.ndim(v)}
    _,_,rev=fields.solve('GND',{'U9.4':1.,'J1.2':-1.},FREQ)
    reciprocal=sum(i*rev[k] for k,i in phasors.items())
    direct=0j
    for p in (1,1j):
        _,_,v=fields.solve('GND',{k:float((a/p).real) for k,a in phasors.items()},FREQ)
        direct+=p*(v['U9.4']-v['J1.2'])
    return dict(work_error=float(worst),reciprocity_V=float(abs(reciprocal-direct)),fundamental=float(abs(direct)))


def refine(args):
    folder,arm=args
    out=folder/arm
    if (out/'score.json').exists():
        return
    start=cpu()
    info=read(folder/'base/route.json')
    path=out/(info['family']+'.kicad_pcb')
    b=load(path)
    filled=fills_of(path)
    coarse,_=verify(b,filled,.5,3)
    fine,(pts,faces,T)=verify(b,filled,.32,7)
    checks=verify_field(b,filled,.32)
    np.savez_compressed(out/'heat.npz',points=pts,faces=faces,temperature=T)
    data=dict(host=info,arm=arm,solves=[coarse,fine],checks=checks,cpu=cpu()-start)
    (out/'score.json').write_text(json.dumps(data))
    print(folder.name,arm,round(fine['total_W']*1000,2),checks,flush=True)


def matched(root):
    cases={}
    for folder in primary(root):
        if (folder/'pair.json').exists():
            r=read(folder/'pair.json')
            if all(clean(x) and x['cpu']<=CAP for x in r.values()):
                cases[folder]=r
    return cases


def selection(root,final):
    pairs=matched(root)
    chosen={p for p in pairs if int(p.name.split('-')[0])%19==0}
    if final:
        for h in ['east','north','fork']:
            eligible=[p for p in pairs if read(p/'base/route.json')['family']==h]
            for a in 'fg':
                chosen.add(min(eligible,key=lambda p:pairs[p][a]['dc']))
    return sorted(chosen)


if __name__=='__main__':
    root=Path(sys.argv[1])
    tasks=[(p,a) for p in selection(root,sys.argv[2]=='final') for a in 'fg']
    with Pool(int(sys.argv[3])) as pool:
        pool.map(refine,tasks,chunksize=1)
