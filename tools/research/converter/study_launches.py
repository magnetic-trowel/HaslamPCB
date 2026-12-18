# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline paired experiment on ground stitch launches in saved joint searches."""
from dataclasses import replace
from math import floor
from pathlib import Path
import sys

from shapely.geometry import LineString,Point,box

from board15 import Return,emit,load
from joint16 import extract,simulate,require,digest,read,save,file_hash,diagnostics
from spread15e import geometry


def inspect_joins(path):
    """Screen straight width changes and unsupported endpoints, without deleting copper."""
    from board15 import saved_fills
    from collections import Counter,defaultdict
    b = load(path)
    nodes=defaultdict(list)
    cu=defaultdict(list)
    for f in b.footprints:
        for p in f.pads:
            w,h=p.size
            cu[p.net,'F.Cu'].append(box(p.x-w/2,p.y-h/2,p.x+w/2,p.y+h/2))
    for v in b.vias:
        for l in v.layers:cu[v.net,l].append(Point(v.x,v.y).buffer(v.size/2))
    for n,l,g in saved_fills(path):cu[n,l].append(g)
    for t in b.tracks:
        for a,c in [(t.start,t.end),(t.end,t.start)]:
            nodes[t.net,t.layer,a].append((t.width,c))
    changes=Counter()
    free=[]
    for (n,l,a),arcs in nodes.items():
        if len(arcs)==2:
            (w,c),(v,h)=arcs
            if v!=w and (c[0]==a[0]==h[0] or c[1]==a[1]==h[1]): changes[n]+=1
        if len(arcs)==1:
            p=Point(a)
            if any(g.distance(p)<1e-6 for g in cu[n,l]):continue
            if any(t.net==n and t.layer==l and a not in (t.start,t.end) and LineString([t.start,t.end]).distance(p)<=t.width/2+1e-6 for t in b.tracks):continue
            free.append((n,l,a,arcs))
    return dict(straight_changes=dict(changes),unsupported=free)


def launches(board,net,limit):
    # Fixed 2-layer research stack, rectangular front lands, straight traces.
    forbidden = []
    for f in board.footprints:
        for p in f.pads:
            require(f.side=='F' and not f.rot and p.shape=='rect','unsupported footprint')
            if p.net!=net:
                w,h = p.size
                forbidden.append((box(p.x-w/2,p.y-h/2,p.x+w/2,p.y+h/2),0))
    for t in board.tracks:
        require(t.mid is None,'arc')
        if t.layer=='F.Cu' and t.net!=net:
            forbidden.append((LineString([t.start,t.end]),t.width/2))
    sites = set()
    for v in board.vias:
        if v.net==net:
            sites.add((v.x,v.y))
        else:
            forbidden.append((Point(v.x,v.y),v.size/2))
    for i,t in enumerate(board.tracks):
        if t.layer!='F.Cu' or t.net!=net or not sites.intersection([t.start,t.end]):
            continue
        line = LineString([t.start,t.end])
        gap = min(line.distance(g)-radius for g,radius in forbidden)
        width = max(t.width,min(limit,floor((gap-.2)*200)/100))
        yield i,dict(start=t.start,end=t.end,length_mm=line.length,before=t.width,after=width)


def trial(out,route,dest):
    r = read(route)
    k = r['name']+'-'+digest(r['model'])[:12]
    source = out/(k+'.kicad_pcb')
    control = read(out/(k+'.cold'))
    require(file_hash(source)==control['sha'],'stale reference')
    if 'error' in control:
        return dict(error=control['error'])
    m = r['model']
    bus = Return(**r['distribution_bus'])
    spread = replace(bus,outline=r['thermal_outline']) if r.get('thermal_outline') else None
    board = load(source)
    p,(tracks,vias) = geometry(source,dict(r,sha=control['sha']))
    edits = dict(launches(board,bus.net,r['width']))
    for i,e in edits.items():
        tracks[i] = (*tracks[i][:-1],e['after'])
    path = dest/(k+'.kicad_pcb')
    record = emit(path,p,r['pos'],r['stack'],(tracks,vias),None,bus=bus,spread=spread)
    after = geometry(path,dict(r,sha=record['sha']))[1]
    require(sorted(tracks)==sorted(after[0]) and sorted(vias)==sorted(after[1]),'unexpected route edit')
    field = extract(path,m,True,repair_seams=True)
    require(field['modes']==field['cycles'],'incomplete field')
    rows = simulate(dict(m,lines=m['lines'][::-1]),field,[1.,1.25],True,retry_transition=True)
    def cases(data):
        return sorted((x['vin'],x['stress'],x['current_A']) for x in data)
    require(cases(rows)==cases(control['rows']),'case mismatch')
    def metrics(data):
        return {a:max(x[a] for x in data) for a in ('loss_W','max_C','ripple_V','copper_W')}
    return dict(key=k,joins=inspect_joins(source),source_sha=control['sha'],sha=record['sha'],edits=list(edits.values()),
                before=metrics(control['rows']),after=metrics(rows),cases=len(rows),
                before_flags=control['flags'],after_flags=diagnostics(m,rows,refinement=2)['flags'])


def study(out,dest):
    dest.mkdir(exist_ok=False,parents=True)
    for route in sorted(out.glob('*.route')):
        if not read(route)['pour']:
            continue
        try:
            result = trial(out,route,dest)
        except (ValueError,ArithmeticError) as e:
            result = dict(error=str(e))
        save(dest/(route.stem+'.json'),result)
        print(route.stem,result.get('error',result.get('after')),flush=True)


if __name__=='__main__':
    study(*map(Path,sys.argv[1:]))
