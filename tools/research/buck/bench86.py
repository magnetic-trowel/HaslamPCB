# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b.6 paired electrothermal audit on the frozen M8b.5 population."""
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from pathlib import Path
import json
import numpy as np
from layout83 import load_mesh
from geometry7 import load,PORTS,POP,digest
from coupon6 import Fixture,NAMES,CONTACTS,terminals
from thermal86 import Domain,Native,triangulate
from thermal46 import prism_sources
from diffusion import cycle_field
from prism import extrude


def weld_roundoff(mesh):
    """Collapse only existing edges shorter than eight coordinate ulps, within one net."""
    from dataclasses import replace
    xyz = mesh.xyz
    prev = np.roll(xyz,1,axis=1)
    tiny = np.linalg.norm(xyz-prev,axis=2)<=8*np.spacing(np.max(abs(xyz)))
    if not tiny.any():
        return mesh
    links = {}
    def root(net,x):
        while (net,x) in links:
            x = links[net,x]
        return x
    for i,j in zip(*np.nonzero(tiny)):
        net = mesh.nets[i]
        a,b = sorted(root(net,tuple(v)) for v in (prev[i,j],xyz[i,j]))
        if a!=b:
            links[net,b] = a
    if getattr(mesh,'compact_edges',False) and len(links)<16:
        faces = xyz.copy()
        nets = np.asarray(mesh.nets)
        for net,pt in links:
            mask = (nets==net)[:,None] & np.all(xyz==pt,axis=2)
            faces[mask] = root(net,pt)
    else:
        faces = np.array([[root(net,tuple(x)) for x in tri] for net,tri in zip(mesh.nets,xyz,strict=True)])
    keep = np.flatnonzero(~np.all(faces==np.roll(faces,1,axis=1),axis=2).any(axis=1))
    if not len(keep) or set(mesh.pads)-set(mesh.pads[i] for i in keep):
        raise ArithmeticError('roundoff collapse removed a terminal or all faces')
    return replace(mesh,xyz=faces[keep],sheet=mesh.sheet[keep],thickness=mesh.thickness[keep],
                   pads=tuple(mesh.pads[i] for i in keep),nets=tuple(mesh.nets[i] for i in keep))


def condition(mesh):
    """Split nearly flat current triangles at the foot of the altitude.

    Longest-edge midpoint bisection can leave nearly the same obtuse angle.
    Project one vertex at a time so both sides of a seam use the same split.
    """
    for _ in range(32):
        mesh = weld_roundoff(mesh)
        p,q,r = mesh.xyz.transpose(1,0,2)
        d = np.sort(np.linalg.norm(mesh.xyz-np.roll(mesh.xyz,1,axis=1),axis=2),axis=1)
        cross = np.linalg.norm(np.cross(q-p,r-p),axis=1)
        bad = np.flatnonzero((np.array(mesh.pads)<0)&
                             (cross<np.sin(np.deg2rad(1))*d[:,0]*d[:,1]))
        if not len(bad):
            return mesh
        mesh = mesh.refine([bad[0]],longest=True,project=True)
    raise ArithmeticError('unresolved obtuse face')


class Job(Fixture):
    def __init__(self,mesh,outline,fast,pitch=None):
        self.history,self.previous = {},None
        self.names,self.provider = NAMES,terminals(POP)
        self.assembly = extrude(mesh,PORTS,1,band=400e6,grant=9<<30,assembly=True)
        self.base = (prism_sources(self.assembly,3,solver=cycle_field) if fast else
                     prism_sources(self.assembly,6))
        d = Domain(mesh,outline,{k:CONTACTS.get(k,35.) for k in NAMES})
        tri = triangulate(d.lines,outline,pitch or (.4 if fast else .2),holes=d.holes)
        self.thermal = Native(d,tri,reference=not fast)
        self.transfer = self.thermal.transfer
        self.adaptive = fast
        self.initial = self.thermal.shape[1]

    def adapt_heat(self,watts,parts):
        if self.adaptive:
            self.coarse = self.thermal
            self.thermal = self.coarse.refine(watts,parts,.85)
            self.transfer = self.thermal.transfer
            self.adaptive = False
        self.last = watts,parts


def peak(thermal,watts,parts):
    cells = (thermal.transfer @ watts).reshape(thermal.shape)
    board,junction = thermal.solve_j(cells,parts)
    return float(25+max(board.max(),junction.max()))


def refine_current(mesh,dissipation,count=24):
    """Bisect high-loss foil faces with conforming green neighbor splits."""
    power = np.asarray(dissipation)
    if (power.shape!=(len(mesh.xyz),) or not np.isfinite(power).all()
            or power.min()<0 or count<1):
        raise ValueError('invalid local Joule heat')
    planar = np.flatnonzero((np.ptp(mesh.xyz[:,:,2],axis=1)==0)&(np.array(mesh.pads)<0))
    top = planar[np.argsort(-power[planar],kind='stable')[:count]]
    return mesh.refine(top,longest=True)


def solve(mesh,outline,fast,pitch=None,full=False,*,next_mesh=False):
    start = perf_counter()
    job = Job(mesh,outline,fast,pitch)
    setup = perf_counter()-start
    r = job.point(13.,'screen',step=None if fast else .1,reuse=fast)
    if full:
        r = job.point(13.,'full',initial=r['state'],step=.05,reuse=False)
    t = max(r['board_max_C'],*r['temperature_C'].values())
    result = dict(values=[r['onboard_W'],r['metrics'][4],t],seconds=perf_counter()-start,
                  setup=setup,initial=job.initial,nodes=job.thermal.shape[1],iterations=r['iterations'],
                  balance=r['balance_W'],thermal=r['thermal_W'],residual=r['residual_K'],
                  duty=r['duty'],modes=r['modes'])
    if fast:
        result['before'] = peak(job.coarse,*job.last)
    if next_mesh:
        t = perf_counter()
        refined = refine_current(mesh,job.last[0])
        result['mark_s'] = perf_counter()-t
        return result,refined
    return result


def pair(source,out,s):
    rows = json.loads((source/f'{s}.json').read_text())
    for j,r in enumerate(rows):
        path = source/(r['id']+'.kicad_pcb')
        if digest(path)!=r['sha256']:
            raise ValueError('stale source')
        saved = out/(r['id']+'.json')
        if saved.exists():
            if json.loads(saved.read_text())['sha256']!=r['sha256']:
                raise ValueError('changed board')
            continue
        t = perf_counter()
        mesh = condition(load_mesh(path,.95))
        outline = load(path).outline[0]
        row = dict(id=r['id'],sha256=r['sha256'],mesh_s=perf_counter()-t)
        for fast in ((True,False) if (s+j)%2 else (False,True)):
            row['fast' if fast else 'ref'] = solve(mesh,outline,fast)
        saved.write_text(json.dumps(row,allow_nan=False))
    return s


def study(source,out,workers=3):
    out.mkdir(exist_ok=True,parents=True)
    seeds = json.loads((source/'manifest.json').read_text())['seeds']
    start = perf_counter()
    failures = {}
    with ProcessPoolExecutor(workers) as pool:
        jobs = {s:pool.submit(pair,source,out,s) for s in seeds}
        for i,(s,f) in enumerate(jobs.items()):
            try:
                f.result()
            except (ValueError,ArithmeticError,RuntimeError) as exc:
                failures[s] = str(exc)[:100]
                print('failed',s,failures[s],flush=True)
            if i%5==4:
                print(i+1,round(perf_counter()-start),flush=True)
    if failures:
        raise ArithmeticError(failures)


if __name__=='__main__':
    import sys
    study(*map(Path,sys.argv[1:]))
