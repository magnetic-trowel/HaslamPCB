# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Search rail and image-plane shapes jointly, retaining the original wires."""
from collections import defaultdict
import shapely as sh
from . import spread
from .integrate import board_inside
from .resources import clearance
from .commutation import switch_nodes


def references(board,fills,cells):
    """Map each electrical domain to its nearest usable reference per routed layer.

    An inner layer with a foreign power plane is expensive to displace.
    Assignments are per converter. A shared rail never joins two grounds.
    """
    from .polygon import elevations
    layers=board.stackup.copper
    z=elevations(board.stackup)
    area=board_inside(board).area
    cover={(n,l):sh.union_all(parts).area for n,m in fills.items() for l,parts in m.items()}
    result={}
    for ground in sorted({c["nets"]["gnd"] for c in cells}):
        for i,layer in enumerate(layers):
            def cost(j):
                blocked=sum(a for (n,l),a in cover.items() if n!=ground and l==layers[j])
                # Expected spacing per available area, then prefer an existing image.
                return (abs(z[j]-z[i])*area/max(area-blocked,1e-9),
                        -cover.get((ground,layers[j]),0.),j)
            j=min((j for j in range(len(z)) if i!=j),key=cost)
            result[ground,layer]=(layers[j],abs(z[j]-z[i])*1000)
    return result


def domains(cells):
    result=defaultdict(set)
    for c in cells:
        nets=c["nets"]
        result[nets["gnd"]].update((nets["vin"],nets["vout"],*switch_nodes(c)))
    return result


def outlines(shape,net,layer):
    for g in sh.get_parts(shape.simplify(.01,preserve_topology=True)):
        if g.geom_type=="Polygon" and not g.buffer(-.125).is_empty:
            yield dict(net=net,layer=layer,outline=list(g.exterior.coords),
                       holes=[list(h.coords) for h in g.interiors])


def partitions(board,net,layers):
    """Trace which lands remain connected through strokes, sheets and barrels.

    Layer-overlap alone is never connectivity. Join faces only at real plated
    transitions. Comparing terminal partitions ignores uncontacted islands.
    """
    from haslam.route.critical_recheck import pad_poly
    copper=board.stackup.copper
    shapes={l:list(layers.get(l,())) for l in copper}
    contacts=[]
    barrels=[]
    for t in board.tracks:
        if t.net==net:
            shapes[t.layer].append(spread.centerline(t).buffer(t.width/2))
    for f in board.footprints:
        for p in f.pads:
            if p.net!=net or p.kind=="np_thru_hole":
                continue
            points=[]
            for l in copper:
                if l in p.layers or "*.Cu" in p.layers:
                    pad=pad_poly(f,p,l)
                    shapes[l].append(pad)
                    points.append((l,pad.representative_point()))
            if points:
                contacts.append(points[0])
                if p.drill:
                    barrels.append(points)
    for v in board.vias:
        if v.net==net:
            ids=[copper.index(l) for l in v.layers]
            center=sh.Point(v.x,v.y)
            points=[]
            for l in copper[min(ids):max(ids)+1]:
                shapes[l].append(center.buffer(v.size/2))
                points.append((l,center))
            barrels.append(points)
    parts={l:sh.STRtree(sh.get_parts(sh.union_all(gs,grid_size=.000001))) for l,gs in shapes.items()}
    parent={}
    def root(item):
        while item in parent:
            item=parent[item]
        return item
    def find(pair):
        l,p=pair
        ids=parts[l].query(p,predicate="intersects")
        if len(ids)!=1:
            raise ValueError("ambiguous terminal projection")
        return root((l,int(ids[0])))
    for points in barrels:
        for q in points[1:]:
            x,y=find(points[0]),find(q)
            if x!=y:
                parent[y]=x
    return [find(p) for p in contacts]


def guard_cuts(board,fills,zones):
    """Predict severed rail feeds, then reserve only endangered conductors."""
    keep=defaultdict(list)
    for net,layers in fills.items():
        if not net:
            continue
        edited={}
        risk={}
        for layer,parts in layers.items():
            obstacles=[sh.Polygon(z["outline"],z["holes"]) for z in zones
                       if z["layer"]==layer and z["net"]!=net]
            if not obstacles:
                continue
            cut=sh.union_all(obstacles).buffer(max(.2,clearance(board,net)))
            original=sh.union_all(parts)
            if original.intersects(cut):
                edited[layer]=[original.difference(cut)]
                risk[layer]=original
        if not risk:
            continue
        before=partitions(board,net,layers)
        after=partitions(board,net,{**layers,**edited})
        groups=defaultdict(set)
        for a,b in zip(before,after):
            groups[a].add(b)
        if any(len(group)>1 for group in groups.values()):
            for l,g in risk.items():
                keep[l].append((net,g))
    if not keep:
        return zones,[]
    result=[]
    for z in zones:
        net,layer=z["net"],z["layer"]
        forbidden=[g for n,g in keep[layer] if net!=n]
        if not forbidden:
            result.append(z)
        else:
            mask=sh.union_all(forbidden).buffer(max(.2,clearance(board,net))+.02)
            result.extend(outlines(sh.Polygon(z["outline"],z["holes"]).difference(mask),net,layer))
    return result,sorted({n for gs in keep.values() for n,g in gs})


def propose(board,fills,cells,seed,field=None):
    """Compete for free copper locally using current, clearance and return distance.

    Candidates reshape only added metal. The optimizer compares the refilled
    parent and child electrically, without treating these shapes as conductors.
    """
    refs=references(board,fills,cells)
    groups=domains(cells)
    inside=board_inside(board)
    quiet={n for c in cells for n in c.get("sensitive",())}
    switching={n for c in cells for n in switch_nodes(c)}
    current=defaultdict(float)
    for c in cells:
        for k in ("vin","vout","gnd"):
            net=c["nets"][k]
            current[net]=max(current[net],c.get("current_A") or 1.)
    factors={}
    if field:
        from .field_search import widths
        factors={id(t):w for t,w in zip(board.tracks,widths(board,field))}
    def weight(t,line):
        amps=current[t.net]*factors.get(id(t),1.)
        return amps**2*line.length/t.width,amps
    mode=("rail","loop","shield")[seed%3]
    change=spread.proposals(board,fills,sorted(current.keys()-quiet-switching),current,
                            protected=quiet|switching,limit=None,profile=weight)
    images=defaultdict(list)
    for t in board.tracks:
        for ground,rails in groups.items():
            if t.net not in rails and t.net not in quiet:
                continue
            if t.net in quiet and not any(c["nets"]["gnd"]==ground and
                                           t.net in c.get("sensitive",()) for c in cells):
                continue
            layer,gap=refs[ground,t.layer]
            # On a microstrip most of the image current is within a few
            # dielectric heights. Explore both compact and broad references.
            width=gap*factors.get(id(t),1.)
            if mode=="shield" and t.net not in quiet|switching:
                continue
            if mode=="rail" and t.net not in quiet|switching:
                width=min(width*.5,t.width)
            if mode=="loop":
                width=min(width,t.width+clearance(board,t.net))
            images[ground,layer].append(spread.centerline(t).buffer(t.width/2+width,quad_segs=4))
    guard=defaultdict(list)
    for z in board.zones:
        # A refillable rail zone may cover nearly the entire board as an
        # outline. Reserve foreign domains, user locks and signal zones.
        # Existing rail fills are displaceable only within a single domain.
        if z.outline is not None and (z.net not in current or len(groups)>1
                                      or getattr(z,"locked",False)):
            for l in z.layers:
                guard[l].append((z.net,z.outline))
    # Ground images and wider rails compete for the same space. Difference
    # can split the losing proposal or leave only one flank of a stroke.
    candidates=[(g,l,sh.union_all(gs,grid_size=.001)) for (g,l),gs in sorted(images.items())]
    additions=[(z["net"],z["layer"],sh.Polygon(z["outline"],z["holes"])) for z in change["zones"]]
    order=candidates+additions if mode=="loop" else additions+candidates
    zones=[]
    masks={}
    for net,layer,shape in order:
        gap=max(.2,clearance(board,net))
        key=net,layer
        if key not in masks:
            masks[key]=sh.union_all(fills.get(net,{}).get(layer,[]))
        if masks[key].covers(shape):
            continue
        expanded=shape.buffer(gap)
        sh.prepare(expanded)
        foreign=[g for n,g in guard[layer] if n!=net and expanded.intersects(g)]
        area=shape.intersection(inside).difference(sh.union_all(foreign).buffer(gap,quad_segs=4))
        for z in outlines(area,net,layer):
            poly=sh.Polygon(z["outline"],z["holes"])
            if not masks[key].covers(poly):
                zones.append(z)
                guard[layer].append((net,poly))
    return zones,change["vias"],dict(mode=mode,field=bool(field),references=[
        dict(net=g,source=l,image=v[0],spacing_mm=v[1]) for (g,l),v in refs.items()])
