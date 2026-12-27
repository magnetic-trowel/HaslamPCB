# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fresh plane-assisted retry for failed maze routes. Charge both attempts."""
from pathlib import Path
from multiprocessing import Pool
import sys,json
import shapely as sh
from haslam.route.critical_recheck import pad_poly
from fresh19g import copy_host,cpu,route,emit,load,drc,filled
from trial19g import read


def stitches(board,fills,net):
    """Connect top pads to the largest return polygon on the back.
    Include physical pad copper when identifying isolated top islands.
    """
    layers=board.stackup.copper
    top,back=[fills.get(net,{}).get(l,[]) for l in layers]
    if not back:
        return []
    plane=max(back,key=lambda p:p.area)
    pads=[p for f in board.footprints for p in f.pads]
    contacts=[pad_poly(f,p) for f in board.footprints for p in f.pads if p.net==net]
    pieces=sh.get_parts(sh.union_all(top+contacts))
    fixed=[sh.Point(p.x,p.y) for p in pads if p.net==net and p.drill]
    blocked=sh.union_all([pad_poly(f,p) for f in board.footprints for p in f.pads]+
                          [sh.Point(v.x,v.y).buffer(v.size/2) for v in board.vias]+
                          [sh.LineString([t.start,t.end]).buffer(t.width/2) for t in board.tracks if t.net!=net])
    free=plane.buffer(-.315).difference(blocked.buffer(.515))
    sites=[]
    for piece in sorted(pieces,key=lambda g:g.area):
        if not any(g.intersects(piece) for g in contacts):
            continue
        if any(plane.covers(p) and piece.covers(p) for p in fixed):
            continue
        space=piece.buffer(-.31).intersection(free)
        if not space.is_empty:
            p=max(sh.get_parts(space),key=lambda g:g.area).representative_point()
            sites.append(dict(net=net,x=p.x,y=p.y,size=.6,drill=.3))
            free=free.difference(p.buffer(.83))
    return sites


def retry(folder):
    base=read(folder/'base/route.json')
    if not base.get('failed'):
        return
    out=folder/'rescue'
    if (out/'retry.json').exists():
        return
    t=cpu()
    p=copy_host(folder/'blank',out)
    blank=folder/'blank'/p.name
    b=load(blank)
    try:
        tracks,vias,tries=route(b,base['seed'],tries=6,plane='GND')
        def attempt():
            p.write_bytes(blank.read_bytes())
            emit(p,tracks,vias)
            return drc(p)
        status=attempt()
        initial=status['opens']
        added=[]
        if initial and not status['errors']:
            added=stitches(load(p),filled(p),'GND')
            if added:
                vias.extend(added)
                status=attempt()
        data=dict(initial=initial,taps=len(added),**status)
    except ValueError as e:
        data=dict(failed=str(e))
    data.update(cpu=cpu()-t)
    (out/'retry.json').write_text(json.dumps(data))
    return folder.name,data


if __name__=='__main__':
    root=Path(sys.argv[1])
    jobs=sorted(p.parent.parent for p in root.glob('*/base/route.json') if
                30<=int(p.parent.parent.name.split('-')[0])<350 and read(p).get('failed'))
    with Pool(int(sys.argv[2])) as pool:
        for result in pool.imap_unordered(retry,jobs[:int(sys.argv[3])]):
            if result:
                print(result,flush=True)
