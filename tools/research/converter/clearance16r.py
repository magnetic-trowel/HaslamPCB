# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fit a two-connector module and route against the host keepouts."""
import numpy as np
import shapely as sh
from shapely.affinity import rotate,translate
from joint16 import require


def targets(site):
    return np.array([[x+dx,y] for x,y in (site['anchors'][p] for p in ('J1','J2'))
                     for dx in (-1.7,1.7)])


def candidates(ports,dst,tol):
    # Opposite pad pairs give a centrally symmetric set of displacements.
    a = np.arange(16)*np.pi/8
    c,s = np.cos(a),np.sin(a)
    transforms = np.array([[c,-s],[s,c]]).transpose(2,0,1)
    delta = dst[None]-ports @ transforms.transpose(0,2,1)
    center = delta.mean(1)
    radii = np.linalg.norm(delta-center[:,None,:],axis=2).max(1)
    for j in np.argsort(radii):
        if radii[j]>tol+1e-9:
            break
        yield float(j*22.5),center[j],delta[j],transforms[j]


def shifts(center,delta,tol):
    yield center
    if tol<1e-8:
        return
    # Intersect rays from the minimax pose with all pad tolerance disks.
    a = np.arange(16)*np.pi/8
    rays = np.stack((np.cos(a),np.sin(a)),axis=1)
    x = center-delta
    b = rays @ x.T
    limit = np.min(np.sqrt(np.maximum(0,b*b+tol**2-(x*x).sum(1)))-b,axis=1)
    for frac in (.5,.98,.25,.75):
        for v,r in zip(rays,limit):
            if r>1e-6:
                yield center+v*r*frac


class Fitter:
    def __init__(self,env):
        self.pads = np.array([env['ports'][k].coords[0] for k in ('J1.1','J1.2','J2.1','J2.2')])
        require(np.allclose(self.pads+self.pads[::-1],self.pads.mean(0)*2),'asymmetric connector')
        self.env = env
        self.rotated = {}

    def fit(self,site,host):
        dst = targets(site)
        tol,c = host['tolerance_mm'],host['clearance_mm']
        free = sh.Polygon(host['free_mm'])
        line = sh.LineString(host['sensitive_mm']) if host['sensitive_mm'] else None
        require(free.is_valid and (line is None or line.is_valid) and min(c,tol)>=0,'invalid host')
        best = None
        for angle,center,delta,A in candidates(self.pads,dst,tol):
            if angle not in self.rotated:
                g = rotate(self.env['occupied'],angle,origin=(0,0))
                sh.prepare(g)
                self.rotated[angle] = g
            g = self.rotated[angle]
            x,y,u,v = g.bounds
            l,b,r,t = free.bounds
            for move in shifts(center,delta,tol):
                dx,dy = move
                if x+dx<l+c or y+dy<b+c or u+dx>r-c or v+dy>t-c:
                    continue
                local = translate(free,-dx,-dy)
                if not sh.covered_by(g,local) or g.distance(local.boundary)<c:
                    continue
                if line is not None:
                    path = translate(line,-dx,-dy)
                    if g.intersects(path) or g.distance(path)<c:
                        continue
                xy = self.pads @ A.T+move
                err = float(np.linalg.norm(xy-dst,axis=1).max())
                require(err<=tol+1e-8,'pin tolerance')
                pose = dict(angle_deg=angle,offset_mm=move.tolist(),pin_error_mm=err)
                if best is None or err<best[2]['pin_error_mm']:
                    best = self.pads,xy,pose
                break
            if best:
                return best


def obstruct(site):
    """Reserve both layers and the drill grid before maze expansion."""
    free = sh.Polygon(site['free_mm'])
    for poly in site.get('keepouts_mm',[]):
        free = free.difference(sh.Polygon(poly))
    g = sh.box(11,11,69,59).difference(free.buffer(-site['clearance_mm'],join_style='mitre'))
    boxes = []
    def split(poly):
        if poly.is_empty or poly.area<1e-9:
            return
        if poly.geom_type!='Polygon':
            for a in poly.geoms:
                split(a)
            return
        x,y,u,v = poly.bounds
        if poly.area>.99999*(u-x)*(v-y) or max(u-x,v-y)<=.5:
            boxes.append(((x-11)*10,(y-11)*10,(u-11)*10,(v-11)*10,2,-2,1))
            return
        if u-x>v-y:
            k = (x+u)/2
            parts = [sh.box(x,y,k,v),sh.box(k,y,u,v)]
        else:
            k = (y+v)/2
            parts = [sh.box(x,y,u,k),sh.box(x,k,u,v)]
        for a in parts:
            split(poly.intersection(a))
    # Split orthogonal notches at exact vertices. Sloped edges use conservative tiles.
    if g.area>0:
        y = np.unique(sh.get_coordinates(g)[:,1])
        if len(y)<=12:
            for a,b in zip(y,y[1:]):
                split(g.intersection(sh.box(11,a,69,b)))
        else:
            split(g)
    def taps(pads,codes,tracks,vias,obstacles):
        obstacles.extend(boxes)
    return taps


def target(site,h):
    keep = sh.LineString(h['sensitive_mm']).buffer(.05,cap_style='square') if h['sensitive_mm'] else None
    result = dict(anchors=site['anchors'],free_mm=h['free_mm'],clearance_mm=h['clearance_mm'],
                  keepouts_mm=[list(keep.exterior.coords)] if keep is not None else [],constrained=True)
    if site.get('revision',2)>=1:
        from module16q import region
        # Anchor translation keeps the native landing phase on a 0.5 mm grid.
        free = region(result)
        mid = np.mean(list(site['anchors'].values()),axis=0)
        def space(offset):
            x,y = mid+[0,offset]
            return free.intersection(sh.box(x-16,y-9,x+16,y+9)).area,-abs(offset)
        n = int(h['tolerance_mm']*2)
        step = max(np.arange(-n,n+1)*.5,key=space)
        result['anchors'] = {k:[x,y+float(step)] for k,(x,y) in site['anchors'].items()}
        result['compact'] = True
        if site.get('revision',2)>=2:
            result['avoid'] = h['sensitive_mm']
    return result


def coverage(path,r,m,site):
    from host16p import envelope
    fit = Fitter(envelope(path,r,m))
    return [i for i,h in enumerate(site['cases']) if fit.fit(site,h)]
