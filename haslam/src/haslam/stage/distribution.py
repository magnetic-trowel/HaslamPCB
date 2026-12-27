# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Drive copper growth and return stitching from actual sheet solutions."""
from collections import defaultdict
from math import sqrt
import numpy as np
import shapely as sh
from scipy.spatial import cKDTree
from haslam.route.critical_recheck import pad_poly
from .corridors import Density
from .integrate import board_inside


class Distribution:
    """Displace return copper only in proportion to available benefit.

    AC inputs are positive RMS triangle losses. The thermal term uses a
    spreading length from in-plane foil conductance and surface cooling.
    Neither field transported during proposal generation is an acceptance score.
    """
    def __init__(self,b,samples,amps,heat,ground,ac,film=12.):
        self.base=Density(b,samples,amps)
        self.ground=ground
        self.maps={}
        self.gap=b.stackup.gaps[0]
        self.length=sqrt(390*min(b.stackup.cu_thickness)*1000/(2*film))
        self.sources=[(sh.Point(f.x,f.y),heat[f.ref]) for f in b.footprints if f.ref in heat]
        for l in b.stackup.copper:
            items=list(samples.get((ground,l),[]))+list(ac.get(l,[]))
            if not items:
                continue
            xy=np.concatenate([a for a,w in items])
            w=np.concatenate([w for a,w in items])
            self.maps[l]=(cKDTree(xy),w)

    def warmth(self,line):
        return sum(w/(1+(line.distance(p)/self.length)**2) for p,w in self.sources)/sum(
            w for p,w in self.sources) if self.sources else 0.

    def __call__(self,t,line):
        power,a=self.base(t,line)
        if not power or t.net==self.ground:
            return 0.,0.
        radius=t.width/2+sqrt(a)
        displaced=0.
        if t.layer in self.maps:
            tree,w=self.maps[t.layer]
            ids=tree.query_ball_point(line.centroid.coords[0],line.length/2+radius)
            if ids:
                pts=tree.data[ids]
                u,v=np.array(t.start),np.array(t.end)
                proj=np.clip((pts-u) @ (v-u)/line.length**2,0,1)
                distance=np.linalg.norm(pts-u-proj[:,None]*(v-u),axis=1)
                displaced=w[ids][distance<radius].sum()
        leverage=1+self.warmth(line)
        return max(0.,power*leverage-displaced),a*leverage**2

    def bridges(self,b,fills,existing,limit=10):
        """Connect disconnected ground islands first, then relieve hotspots.
        Require physical annulus capture on both layers and protect drill gaps.
        """
        layers=b.stackup.copper
        metal=fills.get(self.ground,{})
        faces=[list(sh.get_parts(sh.union_all(metal.get(l,[])))) for l in layers]
        if not all(faces):
            return []
        # A bipartite graph of actual filled pieces, joined at plated holes.
        parent=list(range(sum(map(len,faces))))
        def root(i):
            while i!=parent[i]:
                i=parent[i]
            return i
        indexes=[sh.STRtree(gs) for gs in faces]
        def pair(p):
            hits=[tree.query(p,predicate='intersects') for tree in indexes]
            if all(len(h) for h in hits):
                return int(hits[0][0]),len(faces[0])+int(hits[1][0])
        avoid=[]
        for f in b.footprints:
            for pad in f.pads:
                avoid.append(pad_poly(f,pad))
                if pad.drill and pad.net==self.ground:
                    link=pair(sh.Point(pad.x,pad.y))
                    if link:
                        parent[root(link[0])]=root(link[1])
        for v in b.vias:
            avoid.append(sh.Point(v.x,v.y).buffer(v.size/2))
            if v.net==self.ground:
                link=pair(sh.Point(v.x,v.y))
                if link:
                    parent[root(link[0])]=root(link[1])
        avoid.extend(sh.Point(v['x'],v['y']).buffer(v['size']/2) for v in existing)
        avoid.extend(sh.LineString([t.start,t.end]).buffer(t.width/2) for t in b.tracks if t.net!=self.ground)
        obstacles=sh.STRtree(avoid)
        inside=board_inside(b).buffer(-.31)
        points=[]
        for tree,w in self.maps.values():
            order=np.argsort(-w)[:256]
            points.extend(zip(w[order],tree.data[order]))
        # Include even unexcited disconnected fragments.
        for gs in faces:
            for g in gs:
                if g.area>1:
                    points.append((0.,g.representative_point().coords[0]))
        choices=[]
        for gs in faces:
            sh.prepare(gs)
        for watts,xy in points:
            p=sh.Point(xy)
            link=pair(p)
            if not link or not inside.covers(p) or len(obstacles.query(p,predicate='dwithin',distance=.52)):
                continue
            if not all(gs[i].covers(p.buffer(.3,quad_segs=8)) for gs,i in zip(faces,(link[0],link[1]-len(faces[0])))):
                continue
            choices.append((watts*(1+self.warmth(p)),p,link))
        result=[]
        for repair in (True,False):
            for w,p,(a,c) in sorted(choices,key=lambda x:-x[0]):
                if (root(a)!=root(c))!=repair or (not repair and not w):
                    continue
                if any(p.distance(q)<.85 for q in result):
                    continue
                parent[root(a)]=root(c)
                result.append(p)
                if len(result)>=limit:
                    break
            if len(result)>=limit:
                break
        return [dict(net=self.ground,x=p.x,y=p.y,size=.6,drill=.3) for p in result]
