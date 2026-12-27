# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold replay with common CPU caps, physical constraints and independent fine solves."""
import json,sys
from pathlib import Path
from multiprocessing import Pool
from collections import Counter
import numpy as np
from trial19h import load,folders,read,cpu
from evolve19h import blocks
from audit19g import verify_field,fills_of,verify

CAP=90.


def jobs(root):
    return folders(root)[8:]  # tuning fixtures 401-408 are never scored


def choices(folder,cap=CAP,rounds=2):
    """Each arm pays for the identical initial route and measurement.
    G can spend two more seeds. Both arms retry if no field was available.
    """
    b=read(folder/'g.json')
    h=read(folder/'h.json')['trials'][:rounds]
    universal=[]
    if 'dc' in b:
        universal=[dict(b,folder=folder.name+'/'+b['stage'])]
    restart=[]
    work=b['cpu']
    for name in ['restart','restart2'][:rounds]:
        entry=read(folder/name/'g.json')
        work+=entry['cpu']
        if 'dc' in entry:
            restart.append(dict(entry,cpu=work,folder=folder.name+'/'+name+'/'+entry['stage']))
    moves=[dict(x,folder=folder.name+'/'+x['stage']) for x in h if 'dc' in x]
    result={}
    for arm,options,cost in [('g',universal+restart,work),
                              ('h',universal+(moves if universal else restart),
                               h[-1]['cpu'] if h else work)]:
        valid=[x for x in options if x['cpu']<=cap]
        best=min(valid,key=lambda x:(x['dc'],x['noise'])) if valid else None
        result[arm]=dict(charged=min(cap,cost),full=cost,best=best,candidates=valid)
    return result


def check(args):
    folder,relative=args
    h=read(folder/'base/route.json')
    d=folder.parent/relative
    name=h['family']+'.kicad_pcb'
    start=load(folder/'blank'/name)
    b=load(d/name)
    if start.tracks or start.vias or start.zones:
        raise ValueError('not cold')
    if not b.tracks or not b.outline[0].equals(start.outline[0]):
        raise ValueError('geometry')
    original={f.ref:f for f in start.footprints}
    final={f.ref:f for f in b.footprints}
    assert len(original)==len(final)==len(b.footprints)
    shift={}
    for r,f in original.items():
        g=final[r]
        assert f.side==g.side and abs((f.rot-g.rot+180)%360-180)<1e-6
        assert sorted((p.number,p.net) for p in f.pads)==sorted((p.number,p.net) for p in g.pads)
        shift[r]=np.array([g.x-f.x,g.y-f.y])
    held=set(original)
    for group in blocks(b):
        held.difference_update(group)
        for ref in group:
            np.testing.assert_allclose(shift[ref],shift[group[0]],rtol=0,atol=1e-6)
    for ref in held:
        np.testing.assert_allclose(shift[ref],0.,rtol=0,atol=1e-6)
    report=read(d/'drc.json')
    assert not report['unconnected_items'] and not report['schematic_parity']
    assert not any(v['severity']=='error' for v in report['violations'])
    return relative,dict(tracks=len(b.tracks),vias=len(b.vias),moved=sum(int(np.linalg.norm(s)>1e-6)
                      for s in shift.values()),warnings=dict(Counter(v['type'] for v in report['violations'])))


def shortlist(root,partial=False):
    pairs={}
    for folder in jobs(root):
        if partial and (not (folder/'restart2/g.json').exists() or not (folder/'restart/g.json').exists() or (
                not read(folder/'g.json').get('failed') and len(read(folder/'h.json')['trials'])<2)):
            continue
        pair=choices(folder)
        if all(arm['best'] for arm in pair.values()):
            pairs[folder]=pair
    # Sample by host index, retaining matched alternatives even on seed ties.
    selected={f for f in pairs if int(f.name.split('-')[0])%17==0}
    for family in ['east','north','fork']:
        group=[f for f in pairs if read(f/'base/route.json')['family']==family]
        if group:
            for arm in 'gh':
                selected.add(min(group,key=lambda f:pairs[f][arm]['best']['dc']))
    return sorted({(str(f),p['best']['folder']) for f in selected for p in pairs[f].values()})


def refine(args):
    folder,relative=args
    folder=Path(folder)
    d=folder.parent/relative
    target=d/'score.json'
    if target.exists():
        return
    start=cpu()
    _,audit=check((folder,relative))
    h=read(folder/'base/route.json')
    path=d/(h['family']+'.kicad_pcb')
    board=load(path)
    fills=fills_of(path)
    a,_=verify(board,fills,.5,3)
    b,(points,faces,T)=verify(board,fills,.32,7)
    verification=verify_field(board,fills,.32)
    np.savez_compressed(d/'heat.npz',points=points,faces=faces,temperature=T)
    target.write_text(json.dumps(dict(host=h,checks=verification,audit=audit,solves=[a,b],cpu=cpu()-start)))
    print(relative,round(b['total_W']*1e3,3),flush=True)


if __name__=='__main__':
    root=Path(sys.argv[1])
    with Pool(int(sys.argv[2])) as pool:
        pool.map(refine,shortlist(root,'--partial' in sys.argv),chunksize=1)
