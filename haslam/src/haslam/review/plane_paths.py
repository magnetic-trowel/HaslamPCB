# SPDX-License-Identifier: GPL-3.0-or-later
"""Multilayer trial paths from declared current pairs and inner zone outlines.

These are placement costs only. A zone envelope does not certify continuity,
a plated connection, actual return distribution, shielding or impedance.
"""
from collections import defaultdict
import numpy as np
import shapely as sh


def regions(board):
    """Separate each sheet and island. Never silently bridge complementary fills."""
    inside=set(board.stackup.copper)-{"F.Cu","B.Cu"}
    if not inside:
        return {}
    zones=defaultdict(list)
    for z in board.zones:
        if z.net and not z.footprint and not z.teardrop and z.connect!="none":
            for layer in sorted(inside.intersection(z.layers)):
                zones[layer,z.net].append(z.outline)
    if not zones:
        return {}
    outline=sh.union_all(board.outline)
    sheets={}
    for (layer,net),items in zones.items():
        cuts=[k.outline for k in board.keepouts if k.copperpour and layer in k.layers and not k.footprint]
        # Exclude contested regions, as fill priority and thermal relief are unknown.
        cuts.extend(g for (l,n),others in zones.items() if l==layer and n!=net for g in others)
        full=sh.union_all(items).intersection(outline).difference(sh.union_all(cuts))
        islands=tuple(g for g in sh.get_parts(full) if g.area>0)
        if islands:
            sheets[layer,net]=islands
    return sheets


def gap(line,islands):
    """Length unsupported by the best SINGLE projected return island."""
    return max(0.,line.length-max((line.intersection(g).length for g in islands),default=0.))


def detours(a,b,width,islands):
    """Generate offset doglegs along either side of an intervening split."""
    d=np.subtract(b,a)
    size=float(np.linalg.norm(d))
    if not size:
        return
    normal=np.array((-d[1],d[0]))/size
    direct=sh.LineString([a,b])
    for sheet in islands:
        if not sheet.covers(sh.MultiPoint([a,b])) or sheet.covers(direct):
            continue
        # A dogleg must travel outside the split. Use projected vertices on
        # both banks, then require complete support and ordinary route checks.
        openings=sheet.convex_hull.difference(sheet)
        pieces=[g for g in sh.get_parts(openings) if g.intersects(direct)]
        if not pieces:
            continue
        offsets=(sh.get_coordinates(pieces)-a)@normal
        for step in (offsets.min()-width/2,offsets.max()+width/2):
            bend=normal*step
            points=(a,tuple(map(float,a+bend)),tuple(map(float,b+bend)),b)
            if sheet.covers(sh.LineString(points)):
                yield points


class Planes:
    def __init__(self,model,sheets):
        self.sheets=sheets
        self.regions=defaultdict(list)
        for (_,net),shapes in sheets.items():
            self.regions[net].extend(shapes)
        links=defaultdict(set)
        for net,a,b,current in model.score.pairs:
            source,sink=model.score.owners[net,a],model.score.owners[net,b]
            if source!=sink:
                links[source,sink,current is None].add(net)
        refs=defaultdict(set)
        for (source,sink,transient),nets in links.items():
            for n in nets:
                refs[n].update((links.get((sink,source,transient),set())-{n}) & self.regions.keys())
        # Without a unique opposite load or drive leg, do not guess a ground.
        self.reference={n:next(iter(c)) for n,c in refs.items() if len(c)==1}
        self.contacts=defaultdict(set)
        self.legs=[]
        for i,j,_ in model.legs:
            net=model.net[i]
            if net in self.regions:
                self.contacts[net].update((i,j))
            ref=self.reference.get(net)
            if ref:
                self.legs.append((i,j,ref))
        self.owners={model.owner[i] for ids in self.contacts.values() for i in ids}
        self.owners.discard(None)

    def costs(self,boxes):
        """Discount plane entry at edges where lateral spreading room vanishes."""
        cost=np.zeros(len(boxes))
        for net,ids in self.contacts.items():
            pads=boxes[:,sorted(ids)]
            pts=sh.points((pads[...,:2]+pads[...,2:])/2)
            radius=np.maximum((pads[...,2:]-pads[...,:2]).max(axis=-1)/2,1.e-12)
            best=np.full(pts.shape,np.inf)
            for sheet in self.regions[net]:
                edge=sh.distance(pts,sheet.boundary)
                # Continuous at the sheet boundary. Inside cost tends to zero,
                # outside cost grows by distance in equivalent land radii.
                value=np.where(sh.covers(sheet,pts),radius/(radius+edge),1+edge/radius)
                np.minimum(best,value,out=best)
            cost+=best.sum(axis=1)
        return cost

    def projected(self,face,net,objects):
        """Only the immediate reference layer for this face counts in a route."""
        ref=self.reference.get(net)
        if not ref:
            return ()
        layer=self.nearest[face]
        if (layer,ref) not in self.sheets:
            return ()
        holes=[g.buffer(clear) for l,n,_,g,clear in objects if l=="*" and n!=ref]
        cut=sh.union_all(holes)
        return tuple(p for g in self.sheets[layer,ref] for p in sh.get_parts(g.difference(cut)) if p.area)

    def explain(self,model,state,row):
        boxes=model.boxes(state)
        e=row["estimates"]
        e["plane_edge_cost"]=float(self.costs(boxes[None])[0])
        if self.legs:
            xy=(boxes[:,:2]+boxes[:,2:])/2
            e["return_gap_mm"]=sum(gap(sh.LineString([xy[i],xy[j]]),self.regions[n])
                                    for i,j,n in self.legs)
        row["routing"]["inner_planes"]=dict(
            plane_contacts=sum(map(len,self.contacts.values())),layers=sorted({l for l,_ in self.sheets}),
            paired_reference=self.reference,
            scope="Unfilled inner outlines. Opposing terminal pairs suggest possible returns. "
                  "Gap uses straight pin spans on a single island. Verify fills, access and actual copper.")


def attach(model):
    sheets=regions(model.scene.board)
    if sheets:
        obj=Planes(model,sheets)
        layers=list(model.scene.board.stackup.copper)
        obj.nearest={"F.Cu":layers[1],"B.Cu":layers[-2]}
        if obj.contacts or obj.legs:
            model.inner=obj
