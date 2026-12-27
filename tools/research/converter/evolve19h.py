# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reopen negotiated host blocks, reroute and remeasure with a retained archive."""
import json,os
import numpy as np
from haslam.stage.relax_host import Relax
from haslam.stage.clusters import discover
from trial19h import read,cpu,sources,load,copy_host,grow,cache_field,filled,drc
from fresh19g import emit,route,BLOCK
from elastic19f import XY,pt
from repair19g import stitches


def blocks(board):
    cells=[[f.ref for f in board.footprints if len(f.ref)==4 and f.ref[1]==k] for k in '12']
    banks=[[c.switch,c.diode,c.pull,c.series] for c in discover(board)]
    return cells+banks+[['U9','R9','C9']]


def move(raw,poses):
    import re
    def translate(m):
        if m[1]!='footprint':
            return m[0]
        ref=re.search(r'\(property "Reference" "([^"]+)"',m[0])[1]
        if ref not in poses:
            return m[0]
        return XY.sub(lambda t:'(at '+pt(poses[ref]),m[0],count=1)
    return BLOCK.sub(translate,raw)


def step(folder,current,weights,k,info):
    start=cpu()
    name=info['family']+'.kicad_pcb'
    b=load(folder/current['stage']/name)
    groups=blocks(b)
    model=Relax(b,groups,sources(b)[0],current['loss'],weights['weights'],weights['heat'],'GND')
    shift,history=model.descend(iterations=8,guard=k>0 or os.getenv('HASLAM_19H_REPLAY')!='1',
                              trust=None if not k else min(b.outline[0].bounds[2:])/(4*(1+k)))
    # Write all members against the original blank board. A zero
    # displacement preserves a previously accepted position.
    poses={f.ref:[f.x+shift[i,0],f.y+shift[i,1]]
           for f,i in zip(b.footprints,model.owner) if i!=model.fixed}
    row=dict(descent=cpu()-start,iterations=len(history)-1,predicted=history[0]-model.value(shift)[0],
             moved=sum(int(any(shift[i]))*len(group) for i,group in enumerate(groups)),max_mm=float(np.linalg.norm(shift,axis=1).max()),thermal=model.thermal(shift)-model.thermal_ref)
    if not np.any(shift):
        row['failed']='stationary'
        return row,None
    base=folder/f'move{k}'
    p=copy_host(folder/'blank',base)
    raw=move((folder/'blank'/name).read_text(),poses)
    p.write_text(raw)
    new=load(p)
    primary=info.get('failed')
    for plane in (['GND',None] if primary else [None,'GND']):
        try:
            tracks,vias,tries=route(new,info['seed']+k*10007,tries=6 if plane else min(16,info.get('tries',8)+3),plane=plane)
        except ValueError:
            continue
        p.write_text(raw)
        emit(p,tracks,vias)
        status=drc(p)
        if status['opens'] and plane and not status['errors']:
            extra=stitches(load(p),filled(p),'GND')
            if extra:
                p.write_text(raw)
                emit(p,tracks,vias+extra)
                status=drc(p)
        if not any(status.values()):
            row.update(routing=cpu()-start-row['descent'],tries=tries,plane=plane)
            result,feedback=grow(base,folder/f'h{k}',info)
            row.update(result)
            return row,feedback
        if status['errors']:
            row['route_errors']=status['errors']
            break
    row['failed']='reroute'
    return row,None


def evolve(folder,rounds=2):
    """Run or resume the loop, retaining all verified trade-offs on disk."""
    from feedback19h import advance
    path=folder/'h.json'
    if not path.exists():
        parent=read(folder/'g.json')
        path.write_text(json.dumps(dict(cpu=parent['cpu'],trials=[],dc=parent.get('dc'))))
    advance(folder,rounds)
    return read(path)
