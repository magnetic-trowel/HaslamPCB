# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded field retries for the packaged joint search. Preserve all acceptance checks."""
from dataclasses import replace
from time import perf_counter

import numpy as np
import shapely as sh

from board15 import StageBoard,thermal_geometry,condition,require
from broad15b import extract,assemble,BAND


def split_tips(d,radius):
    # A shared thermal node creates a finite-conductance bridge at a point.
    # Remove only the point neighbourhood on the thermal surface. Preserve
    # patch count, plated walls, electromagnetic mesh and area tolerance.
    changed = 0
    for j,g in enumerate(d.foils):
        parts = sh.get_parts(g)
        tips = [x.intersection(y) for i,x in enumerate(parts) for y in parts[i+1:] if x.intersects(y)]
        if not tips:
            continue
        # Two islands can touch at several isolated vertices. Flatten
        # only zero-dimensional intersections, never a shared edge.
        tips = [part for t in tips for part in sh.get_parts(t)]
        require(all(t.geom_type=='Point' for t in tips),'nonpoint thermal seam')
        cut = sh.union_all([t.buffer(radius,quad_segs=2) for t in tips])
        new = g.difference(cut)
        require(not cut.intersects(d.holes) and len(sh.get_parts(new))==d.patches[j]
                and g.area-new.area<1e-4,'thermal seam budget exceeded')
        d.foils[j] = new
        changed += len(tips)
    require(changed,'no point contact to separate')
    return thermal_geometry(d)


def collapse(mesh):
    # Only collapse endpoints of the same existing edge on one net, using
    # the SI seam tolerance. No proximity joins across disconnected pieces.
    points = mesh.xyz
    prev = np.roll(points,1,axis=1)
    tiny = np.linalg.norm(points-prev,axis=2)<1e-14
    require(tiny.any(),'no degenerate edge')
    xyz = points.copy()
    nets = np.array(mesh.nets)
    for i,j in zip(*np.nonzero(tiny)):
        a,b = xyz[i,j].copy(),xyz[i,j-1].copy()
        mask = (xyz==a).all(axis=2)&(nets==nets[i])[:,None]
        xyz[mask] = b
    keep = np.flatnonzero(~np.all(xyz==np.roll(xyz,1,axis=1),axis=2).any(axis=1))
    def area(t):
        return np.linalg.norm(np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]),axis=1).sum()/2
    require(len(keep) and set(mesh.pads)==set(mesh.pads[i] for i in keep)
            and abs(area(points)-area(xyz[keep]))<=1e-10*area(points),'collapse lost area or terminal')
    return condition(replace(mesh,xyz=xyz[keep],sheet=mesh.sheet[keep],thickness=mesh.thickness[keep],
                     pads=tuple(mesh.pads[i] for i in keep),nets=tuple(mesh.nets[i] for i in keep)))


def consistent_kernel(order):
    # The original diagonal rule and off-diagonal rule differ on slivers.
    # Reintegrate the failing local block including both self terms with the
    # same depth quadrature. Reapply the pair and full energy checks.
    from energy15f import magnetic,corrected,geometry_data,integrate,EnergyError
    def kernel(mesh,cache):
        g = magnetic(mesh)
        stats = {}
        try:
            return corrected(mesh,g,stats)
        except EnergyError as e:
            if str(e)!='mutual exceeds self-energy bound':
                raise
        i,j = np.nonzero(np.triu(g*g>=np.outer(g.diagonal(),g.diagonal()),1))
        require(0<len(i)<=32,'unresolved magnetic block')
        ids = np.unique(np.r_[i,j])
        q = mesh.xyz[ids]
        require(np.all(q[:,:,2]==q[:,0:1,2])
                and np.all(mesh.thickness[i]==mesh.thickness[j]) and
                np.all(mesh.xyz[i,0,2]==mesh.xyz[j,0,2]),'noncoplanar magnetic block')
        _,args = geometry_data(mesh,diagonal=False)
        tri,_,normal,area,_,length,unit = args[:7]
        pairs = np.array([(a,a) for a in ids]+list(zip(i,j)),np.int64)
        x,w = np.polynomial.legendre.leggauss(order)
        values = integrate(pairs,tri,mesh.thickness,normal,area,length,unit,(x+1)/2,w/2)
        require(np.isfinite(values).all() and values.min()>0,'invalid self quadrature')
        a,b = pairs.T
        g[a,b] = g[b,a] = values
        require(np.all(g[i,j]**2<g[i,i]*g[j,j]),'mutual exceeds self-energy bound')
        from energy15f import candidates
        require(not candidates(g,mesh.xyz,mesh.thickness,.45)[1],'magnetic pair failed')
        return g
    return kernel


def retry(path,m,reason,*,control=False,density=False):
    t = perf_counter()
    pitch = 1.5
    if reason.startswith('dense workspace needs'):
        pitch = 2. if control else 1.8
    elif reason=='unconnected terminal or empty mesh':
        pitch = 1.9 if control else 1.7
    elif reason not in ('thermal copper topology changed','DC loss mismatch',
                        'invalid magnetic integral','mutual exceeds self-energy bound'):
        raise ValueError(reason)
    d = thermal_geometry(StageBoard(path,m['kind'],pitch,True,repair_seams=True))
    assembly = None
    if reason=='thermal copper topology changed':
        d = split_tips(d,.0005 if control else .001)
    elif reason in ('DC loss mismatch','invalid magnetic integral'):
        d.mesh = collapse(d.mesh)
    elif reason=='mutual exceeds self-energy bound':
        assembly = dict(kernel=consistent_kernel(64 if control else 48))
    f = assemble(d,True,BAND,4<<30,density,[],t,assembly)
    f['retry'] = dict(reason=reason,pitch=pitch)
    return f


def checked(path,m,*,density=False,assembly=None):
    try:
        return extract(path,m,True,repair_seams=True,density=density,assembly=assembly)
    except (ArithmeticError,ValueError,MemoryError) as exc:
        reason = str(exc)
    return retry(path,m,reason,density=density)
