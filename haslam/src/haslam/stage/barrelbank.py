# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Generate parallel filled/capped vias at existing high-current layer changes."""
import numpy as np
import shapely as sh
from haslam.route.critical_recheck import pad_poly


def banks(b,drive,*,voids=(),additional=1,gap=.16):
    lands=[(f.ref+'.'+p.number,p.net,pad_poly(f,p)) for f in b.footprints for p in f.pads]
    objects=[(n,g) for _,n,g in lands]
    objects.extend((t.net,sh.LineString([t.start,t.end]).buffer(t.width/2+.003)) for t in b.tracks)
    objects.extend((None,g) for g in voids)
    objects.extend((None,sh.Point(v.x,v.y).buffer(v.size/2+.002)) for v in b.vias)
    accepted=[]
    for pin,n,g in lands:
        if pin not in drive.get(n,{}):
            continue
        used=[v for v in b.vias if v.net==n and g.covers(sh.Point(v.x,v.y))]
        if not used:
            continue
        lead=used[0]
        radius=lead.size/2
        region=g.buffer(-radius-.025)
        if region.is_empty:
            continue
        # The physical net name alone cannot distinguish a Kelvin branch.
        # Do not touch narrow signal copper from the back or interior layers.
        keep=[sh.LineString([t.start,t.end]).buffer(t.width/2+.003) for t in b.tracks
              if t.net==n and t.width<=.161]
        fixed=sh.STRtree([shape for net,shape in objects if net!=n]+keep)
        angles=np.arange(16)*np.pi/8
        direction=np.c_[np.cos(angles),np.sin(angles)]
        centers=np.vstack([np.array([lead.x,lead.y])+d*direction for d in (.75,1.,1.25)])
        points=sh.points(centers)
        valid=sh.contains(region,points)&sh.contains(b.outline[0].buffer(-.55-radius),points)
        i,_=fixed.query(points,predicate='dwithin',distance=radius+gap+.012)
        valid[i]=False
        for _ in range(additional):
            if not valid.any():
                break
            # Prefer a compact first pair, then opposing positions.
            cost=np.linalg.norm(centers-[lead.x,lead.y],axis=1)
            if accepted:
                near=sh.distance(points,sh.MultiPoint([(v['x'],v['y']) for v in accepted]))
                valid&=near>2*radius+gap+.015
                cost-=.4*np.minimum(near,1.5)
            if not valid.any():
                break
            j=int(np.argmin(np.where(valid,cost,np.inf)))
            x,y=centers[j]
            accepted.append(dict(net=n,x=float(x),y=float(y),size=lead.size,drill=lead.drill))
    return accepted
