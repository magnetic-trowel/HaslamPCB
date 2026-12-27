# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Boundary conditions for a routed module in board coordinates (mm)."""
from pathlib import Path
import sys
from time import perf_counter
import numpy as np
import shapely as sh
from shapely.affinity import translate,rotate
from board15 import shape_board,Process
from joint16 import parts,read,save,file_hash,digest,require,diagnostics
from evolve16d import body
from recover16e import checked
from broad15b import simulate
from switch15 import metrics
from thermal86 import Native


def envelope(path,route,m):
    outline,cu,pads,*_ = shape_board(path,Process())
    bodies = [body(p,route['pos'][ref],route.get('angles',{}).get(ref,0))
              for ref,p in parts(m).items()]
    ports = {k:g.centroid for k,(_,g) in pads.items() if k.startswith(('J1.','J2.'))}
    switch = sh.union_all([g for (net,_),g in cu.items() if net in ('LX','SW')])
    require(ports and not switch.is_empty,'missing interface geometry')
    return dict(board=outline,occupied=sh.union_all(bodies+list(cu.values())),
                switch=switch,ports=ports)


def poses(ports,fixed,angles):
    """Minimize largest pin error at each angle by enclosing the offset vectors."""
    require(fixed and set(fixed)<=set(ports) and angles and np.isfinite(angles).all(),
            'missing pin or orientation')
    targets = np.array(list(fixed.values()),float)
    require(targets.shape==(len(fixed),2) and np.isfinite(targets).all(),'invalid pins')
    src = np.array([ports[key].coords[0] for key in fixed])
    for angle in angles:
        c,s = np.cos(np.deg2rad(angle)),np.sin(np.deg2rad(angle))
        offsets = targets - src @ np.array([[c,s],[-s,c]])
        center = offsets.mean(axis=0)
        if len(offsets)>2 and np.ptp(offsets,axis=0).max()>1e-10:
            center += sh.minimum_bounding_circle(sh.MultiPoint(offsets-center)).centroid.coords[0]
        err = float(np.linalg.norm(offsets-center,axis=1).max())
        yield dict(angle_deg=angle,offset_mm=list(center),pin_error_mm=err)


def screen(env,host):
    """Free region applies to occupied geometry. Preserve the entire field domain."""
    if 'fit_angles_deg' in host:
        base = host.copy()
        angles = base.pop('fit_angles_deg')
        require('offset_mm' not in base,'cannot prescribe and fit offset')
        candidates = []
        for pose in sorted(poses(env['ports'],base.get('fixed_mm'),angles),
                           key=lambda p:p['pin_error_mm']):
            if candidates and pose['pin_error_mm']>base.get('tolerance_mm',0.)+1e-9:
                break
            turned = dict(ports={k:rotate(g,pose['angle_deg'],origin=(0,0))
                                 for k,g in env['ports'].items()})
            for k in ('occupied','switch'):
                turned[k] = rotate(env[k],pose['angle_deg'],origin=(0,0))
            test = screen(turned,dict(base,offset_mm=pose['offset_mm']))
            candidates.append(dict(test,pose=pose))
            if not test['blocked']:
                return candidates[-1]
        return candidates[0]
    fields = {'free_mm','clearance_mm','fixed_mm','tolerance_mm','sensitive_mm',
              'shared_ohm','h_W_m2K','domain_changed','offset_mm'}
    require(set(host)<=fields,'unsupported host boundary')
    h,r = host.get('h_W_m2K',40.),host.get('shared_ohm',0.)
    tol,c = host.get('tolerance_mm',0.),host.get('clearance_mm',0.)
    require(np.isfinite([h,r,tol,c]).all() and h>0 and min(r,tol,c)>=0,'invalid boundary')
    dx,dy = host.get('offset_mm',[0.,0.])
    require(np.isfinite([dx,dy]).all(),'invalid module translation')
    occupied = translate(env['occupied'],dx,dy)
    reasons = []
    if host.get('domain_changed',False):
        reasons.append('reextract')
    if 'free_mm' in host:
        free = sh.Polygon(host['free_mm'])
        require(free.is_valid and not free.is_empty,'invalid allocation')
        if not free.covers(occupied.buffer(c) if c else occupied):
            reasons.append('occupied')
    for pin,xy in host.get('fixed_mm',{}).items():
        require(len(xy)==2 and np.isfinite(xy).all(),'invalid port coordinate')
        if pin not in env['ports'] or translate(env['ports'][pin],dx,dy).distance(sh.Point(xy))>tol+1e-9:
            reasons.append(pin)
    result = dict(blocked=reasons)
    if 'sensitive_mm' in host:
        line = sh.LineString(host['sensitive_mm'])
        require(line.is_valid and line.length>0,'invalid sensitive path')
        result['switch_clearance_mm'] = translate(env['switch'],dx,dy).distance(line)
        if occupied.intersects(line) or occupied.distance(line)<c:
            reasons.append('sensitive')
    return result


def evaluate(m,field,host,thermal):
    h = host.get('h_W_m2K',40.)
    mesh = field['thermal']
    if h not in thermal:
        thermal[h] = mesh if h==mesh.h else Native(mesh.domain,mesh.tri,True,h=h)
    f = dict(field,thermal=thermal[h],host_return_ohm=host.get('shared_ohm',0.))
    rows = simulate(m,f,[1.,1.25],True,retry_transition=True)
    return dict(metrics(rows),cases=len(rows),flags=diagnostics(m,rows,refinement=2)['flags'],
                system_loss_W=max(r['loss_W']+r.get('host_W',0.) for r in rows),
                ground_rms_V=max(r.get('host_rms_V',0.) for r in rows),
                residual_W=max(abs(r['residual_W']) for r in rows))


def sweep(d,key,hosts,*,control=False):
    start = perf_counter()
    rec = read(d/(key+'.json'))
    m = rec['model']
    route = read(d/(rec['layout']+'.route'))
    path = d/(key+'.kicad_pcb')
    sha = file_hash(path)
    ref = read(d/(key+'.reference'))
    require(sha==ref['sha'] and digest(m)==ref['model'] and not ref['flags']
            and ref['fine'] is not None,'stale or unqualified module')
    env = envelope(path,route,m)
    outputs = {name:screen(env,host) for name,host in hosts.items()}
    thermal,field = {},None
    responses = {}
    extractions = evaluations = 0
    for name,out in outputs.items():
        if out['blocked']:
            continue
        if field is None or control:
            field = None
            thermal.clear()
            field = checked(path,m)
            require(field['cycles']==field['modes'],'reduced host evaluation')
            extractions += 1
        host = hosts[name]
        state = (host.get('h_W_m2K',40.),host.get('shared_ohm',0.))
        if control or state not in responses:
            responses[state] = evaluate(m,field,host,thermal)
            evaluations += 1
        out.update(responses[state])
    return dict(ports_mm={p:list(g.coords[0]) for p,g in env['ports'].items()},
                outputs=outputs,evaluations=evaluations,extractions=extractions,
                seconds=perf_counter()-start)


if __name__=='__main__':
    directory,key,host_path,destination = sys.argv[1:]
    save(Path(destination),sweep(Path(directory),key,read(Path(host_path))))
