# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Close a residual open with a coplanar or cross-layer connection after DRC."""
from itertools import combinations
from collections import defaultdict
import re
import shapely as sh


def sites(board,fills,net):
    from .copper import ViaCheck,_via_spec
    size,drill,gap=_via_spec(board,net)
    check=ViaCheck(board,net,size,drill,gap,pads_block=True)
    metal=defaultdict(list)
    for layer,parts in fills.get(net,{}).items():
        metal[layer].extend(parts)
    for t in board.tracks:
        if t.net==net and not t.mid:
            metal[t.layer].append(sh.LineString([t.start,t.end]).buffer(t.width/2))
    # Avoid spurious candidates between sheets already tied by a via.
    vias=[sh.Point(v.x,v.y) for v in board.vias if v.net==net]
    islands=[]
    for layer,parts in metal.items():
        for g in sh.get_parts(sh.union_all(parts,grid_size=1e-6)):
            islands.append((layer,g,{i for i,p in enumerate(vias) if g.covers(p)}))
    choices=[]
    for (l,a,i),(m,b,j) in combinations(islands,2):
        if l==m or i&j or not a.intersects(b):
            continue
        for patch in sh.get_parts(a.intersection(b)):
            if patch.area<=0:
                continue
            p=patch.representative_point()
            choices.append((-patch.area,p.x,p.y))
    for _,x,y in sorted(choices):
        if check.ok(x,y):
            yield net,x,y,size,drill,None,False


def tied(parts,other_parts,barrels):
    """Pairs already joined by two plated contacts on one continuous sheet."""
    result=set()
    for patch in other_parts:
        touched={i for p in barrels if patch.covers(p)
                 for i,part in enumerate(parts) if part.covers(p)}
        result.update(combinations(sorted(touched),2))
    return result


def jumpers(board,fills,net):
    """Try a short opposite-layer strap across a slot in a return plane."""
    import numpy as np
    from scipy.spatial import cKDTree
    from .copper import ViaCheck,_via_spec,_track_spec
    from haslam.place.legalize import pad_shape
    size,drill,gap=_via_spec(board,net)
    width,clearance=_track_spec(board,net)
    check=ViaCheck(board,net,size,drill,gap,pads_block=True)
    for layer,parts in fills.get(net,{}).items():
        if len(parts)<2:
            continue
        # Raster only the outlines of split islands. Check actual rules
        # at both ends before testing a bridge against a fresh refill.
        barrels=[sh.Point(v.x,v.y) for v in board.vias if v.net==net and
                 tuple(v.layers)==(board.stackup.copper[0],board.stackup.copper[-1])]
        joined=tied(parts,[g for l,gs in fills[net].items() if l!=layer for g in gs],barrels)
        groups=[]
        for g in parts:
            lines=[ring for part in sh.get_parts(g.buffer(-size/2))
                   for ring in (part.exterior,*part.interiors)]
            xy=[p for line in lines for p in sh.get_coordinates(
                sh.line_interpolate_point(line,np.arange(0,line.length,size/2)))]
            groups.append(np.array([p for p in xy if check.ok(*p)]))
        for other in board.stackup.copper:
            if layer==other:
                continue
            obstacles=[sh.LineString([t.start,t.end]).buffer(t.width/2) for t in board.tracks
                       if t.net!=net and t.layer==other]
            obstacles.extend(sh.Point(v.x,v.y).buffer(v.size/2) for v in board.vias if v.net!=net)
            obstacles.extend(pad_shape(p) for f in board.footprints for p in f.pads
                             if p.net!=net and (other in p.layers or p.drill))
            blocked=sh.union_all(obstacles).buffer(clearance+width/2)
            sh.prepare(blocked)
            for (i,a),(j,b) in combinations(enumerate(groups),2):
                if (i,j) in joined:
                    continue
                if not len(a) or not len(b):
                    continue
                dist,indices=cKDTree(b).query(a,k=min(12,len(b)))
                for idx in np.argsort(dist,axis=None):
                    i=np.unravel_index(idx,dist.shape)[0]
                    u,v=a[i],b[indices.flat[idx]]
                    if dist.flat[idx]<size+gap or blocked.intersects(sh.LineString([u,v])):
                        continue
                    # The accepted track is also the public stage-check receipt.
                    # Match the native point type used by coplanar bridges.
                    u,v=tuple(map(float,u)),tuple(map(float,v))
                    yield [(net,other,width,u,v,None,False)],[(net,*p,size,drill,None,False) for p in (u,v)]
                    break


def coplanar(board,fills,net):
    """Connect separate filled regions by their nearest same-layer boundaries."""
    from .copper import _track_spec
    width,clearance=_track_spec(board,net)
    for layer,parts in fills.get(net,{}).items():
        if len(parts)<2:
            continue
        obstacles=[sh.LineString([t.start,t.end]).buffer(t.width/2)
                   for t in board.tracks if t.net!=net and t.layer==layer]
        obstacles.extend(sh.Point(v.x,v.y).buffer(v.size/2) for v in board.vias if v.net!=net)
        blocked=sh.union_all(obstacles).buffer(width/2+clearance)
        sh.prepare(blocked)
        for a,b in sorted(combinations(parts,2),key=lambda ab:ab[0].distance(ab[1])):
            line=sh.shortest_line(a,b)
            if line.length>0 and not blocked.intersects(line):
                yield [(net,layer,width,*line.coords,None,False)],[]


def close(path,report,run):
    from .dispatch import load
    from haslam.route.critical_recheck import fills_of
    from haslam.route.critical_write import append_items
    opens=report.get("unconnected_items",[])
    if not opens or any(v["severity"]=="error" for v in report["violations"]):
        return report,[]
    board=load(path)
    nets={n for e in opens for item in e["items"]
          for n in re.findall(r"\[([^]]+)\]",item["description"]) if n in board.nets}
    if not nets:
        return report,[]
    fills=fills_of(path)
    trial=path.with_name("bridge.kicad_pcb")
    import shutil
    for ext in (".kicad_pro",".kicad_dru"):
        if path.with_suffix(ext).exists():
            shutil.copyfile(path.with_suffix(ext),trial.with_suffix(ext))
    accepted=[]
    for net in sorted(nets):
        from itertools import chain,islice
        direct=(([],[v]) for v in sites(board,fills,net))
        # A fragmented pour must not exhaust the previous via search budget.
        same=islice(coplanar(board,fills,net),12)
        cross=islice(chain(direct,jumpers(board,fills,net)),12)
        for tracks,vias in chain(same,cross):
            append_items(path,trial,tracks=tracks,vias=vias)
            candidate=run(str(trial),str(path.parent/"bridge.json"),cache=False)
            if (len(candidate["unconnected_items"])<len(report["unconnected_items"]) and
                    not any(x["severity"]=="error" for x in candidate["violations"])):
                trial.replace(path)
                report=candidate
                accepted.extend(v[:5] for v in vias)
                accepted.extend(t[:5] for t in tracks)
                return report,accepted
    return report,accepted
