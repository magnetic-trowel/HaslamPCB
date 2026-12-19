# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Attach audited stage candidates to one or more hosts with the same physical stack."""
from collections import defaultdict
from pathlib import Path
import sys
from joint16 import read,save,require,vector,file_hash
from audit16o import control
from host16p import envelope
from boundary16q import load_system,fit,replay
from remap16q import FIELDS,AXES,objective
from module16q import validate
from pareto10 import prune


def attach(d,request):
    sites,hosts = request['sites'],request['hosts']
    validate(sites)
    require(hosts,'missing host cases')
    for h in hosts:
        require(set(h)=={'site','free_mm','clearance_mm','sensitive_mm','tolerance_mm',
                         'feed','sink','slot','foil_um','cooling'},'unknown or missing host condition')
        require(type(h['site']) is int and 0<=h['site']<len(sites)
                and all(type(h[k]) is int and 0<=h[k]<8 for k in ('feed','sink','slot'))
                and min(h['foil_um'],h['cooling'])>0 and len(h['sensitive_mm'])==2,
                'invalid host sheet parameters')
        require(not sites[h['site']].get('keepouts_mm'),
                'encode host keepouts in free_mm at attachment')
    result = read(d/'joint.json')
    require(tuple(result['axes'])==tuple(AXES),'expected all six module axes')
    groups = defaultdict(list)
    for k,x in result['records'].items():
        if x['status']=='verified':
            groups[x['layout']].append(k)
    out = [dict(candidates={}) for _ in hosts]
    for layout,keys in groups.items():
        route = read(d/(layout+'.route'))
        path = d/(layout+'.kicad_pcb')
        require(file_hash(path)==route['sha'],'changed geometry')
        env = envelope(path,route,route['model'])
        placements = []
        for i,h in enumerate(hosts):
            choice = fit(env,sites[h['site']],h)
            if choice:
                placements.append((i,h,choice))
        if not placements:
            continue
        control((d,keys),thermal=True)
        for k in keys:
            ref = read(d/(k+'.reference'))
            if ref['flags']!=[]:
                continue
            system = load_system(d,layout,k,ref)
            rows = read(d/(k+'.cold'))['rows']
            values = replay(system,rows,placements)
            for i,_,(_,_,pose) in placements:
                v = objective(vector(ref['fine'],AXES),values[i])
                out[i]['candidates'][k] = dict(pose=pose,v=v)
    for item in out:
        archive = item['candidates']
        item['front'] = sorted(prune({k:r['v'] for k,r in archive.items()}))
        item['status'] = 'candidates' if archive else 'no_verified_fit'
    return dict(cases=out,minimization_axes=FIELDS,negated=['phase_deg','headroom_A'],
                release=False,model='Fixed waveforms, four thermal joints, resistive host sheet')


if __name__=='__main__':
    d,request,path = map(Path,sys.argv[1:])
    save(path,attach(d,read(request)))
