# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Physical copper proposals across stage boundaries. Accept only after refill and DRC."""
from collections import defaultdict
import math
import shapely as sh
from haslam.route.critical_recheck import pad_poly
from .integrate import board_inside
from .resources import clearance


def centerline(track):
    """Use the host router's tessellation tolerance for circular strokes."""
    if getattr(track,"mid",None):
        from haslam.route import arcs
        return sh.LineString(arcs.arc_coords(*arcs.sme_to_csa(track.start,track.mid,track.end)))
    return sh.LineString([track.start,track.end])


def proposals(board,fills,rails,current,*,limit=28,profile=None,protected=(),growth_only=False):
    """Leave signal and switch-node shapes intact. Never assume unfilled
    zone outlines are conductive. Include both endpoints in each added pour.
    """
    layers=board.stackup.copper
    if len(layers)<2 and not growth_only:
        raise ValueError('parallel barrels require two or more layers')
    inside=board_inside(board)
    seen=defaultdict(list)
    lands=[]
    occupied=[]
    candidates=[]
    for f in board.footprints:
        for p in f.pads:
            g=pad_poly(f,p)
            lands.append(g)
            for layer in layers:
                if layer in p.layers or '*.Cu' in p.layers:
                    seen[layer,p.net].append(g)
    for v in board.vias:
        g=sh.Point(v.x,v.y).buffer(v.size/2)
        occupied.append(g)
        for layer in layers:
            seen[layer,v.net].append(g)
    for t in board.tracks:
        line=centerline(t)
        seen[t.layer,t.net].append(line.buffer(t.width/2))
        if t.net in rails and t.width>0 and line.length>t.width:
            if profile is None:
                priority,amp=current[t.net]**2*line.length/t.width,current[t.net]
            else:
                priority,amp=profile(t,line)
                if priority<=0:
                    continue
            candidates.append((priority,t,line,amp))
    fixed={key:sh.union_all(gs) for key,gs in seen.items()}
    obstacles={}
    for n in rails:
        for layer in layers:
            # Refillable foreign copper is displaceable, actual strokes are not.
            obstacles[n,layer]=sh.union_all([g for (l,m),g in fixed.items() if l==layer and m!=n])
    zones=defaultdict(list)
    # Both layers matter: keep new power copper away from sensor routes
    # and their images, preserving existing shields under those routes.
    quiet=sh.union_all([g for (_,net),g in fixed.items() if net in protected])
    if not quiet.is_empty:
        quiet=quiet.buffer(board.stackup.gaps[0],quad_segs=4)
    for _,t,line,amp in sorted(candidates,key=lambda x:-x[0])[:limit]:
        key=t.net,t.layer
        gap=max(.2,clearance(board,t.net))+.015
        # Grow either side independently until a foreign conductor intervenes.
        # Feed capture radius follows useful parallel length and load current.
        radius=min(line.length/2,t.width/2+math.sqrt(amp))
        patch=line.buffer(radius,quad_segs=4).intersection(inside)
        foreign=obstacles[key].intersection(patch.buffer(gap))
        if not foreign.is_empty:
            patch=patch.difference(foreign.buffer(gap,quad_segs=4))
        if not quiet.is_empty and t.net not in protected:
            patch=patch.difference(quiet)
        for g in sh.get_parts(patch):
            if g.geom_type!='Polygon':
                continue
            if profile is None:
                if g.covers(line) and g.area>line.buffer(t.width/2).area:
                    zones[key].append(g)
            elif g.intersection(line).length>t.width and not line.buffer(t.width/2).covers(g):
                # A protected crossing only splits the addition. The original
                # stroke supplies continuity through the protected region.
                zones[key].append(g.simplify(.01))
    regions=[]
    for (net,layer),gs in zones.items():
        for g in sh.get_parts(sh.union_all(gs,grid_size=.001)):
            if g.geom_type=='Polygon':
                regions.append(dict(net=net,layer=layer,outline=list(g.exterior.coords)[:-1],
                                    holes=[list(h.coords)[:-1] for h in g.interiors]))
    if growth_only:
        return dict(zones=regions,vias=[])
    # A parallel barrel needs a real same-net capture on *both* layers.
    taps=[]
    forbidden=sh.union_all(lands+occupied)
    for net in sorted(rails):
        copper=[sh.union_all([fixed.get((l,net),sh.Polygon()),*fills.get(net,{}).get(l,[])])
                for l in layers]
        shared=copper[0].intersection(copper[-1]).intersection(inside)
        if shared.is_empty:
            continue
        for v in board.vias:
            if v.net!=net:
                continue
            radius=v.size/2
            gap=max(.2,clearance(board,net))+.02
            for i in range(12):
                a=i*math.pi/6
                p=sh.Point(v.x+(v.size+gap)*math.cos(a),v.y+(v.size+gap)*math.sin(a))
                if not quiet.is_empty and quiet.distance(p)<radius+gap:
                    continue
                if forbidden.distance(p)<radius+gap-.001 or not shared.covers(p.buffer(radius)):
                    continue
                if any(obstacles[net,l].distance(p)<radius+gap for l in layers):
                    continue
                taps.append(dict(x=p.x,y=p.y,size=v.size,drill=v.drill,net=net))
                forbidden=forbidden.union(p.buffer(radius))
                break
    return dict(zones=regions,vias=taps)
