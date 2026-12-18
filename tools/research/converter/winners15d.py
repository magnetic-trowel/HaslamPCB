# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Export independently replayed operating extrema and verify their thermal maps."""
from pathlib import Path
from shutil import copyfile
import sys
import numpy as np
from board15 import file_hash,Return,load,saved_fills
from package15b import parts,drives
from kit13 import read,save
from catalog13 import require
from broad15b import field_options,coupled,extract
from switch15 import metrics
from stage15 import ASSUMPTIONS
from thermal86 import Native
from density15d import distribution


def extrema(records):
    require(records,'no operating layouts')
    return {role:min(records,key=lambda n:(sign*records[n][key],n))
            for role,key,sign in [('efficiency','efficiency',-1),('thermal','max_C',1)]}


def validate_map(path,r,rows):
    hot = max(rows,key=lambda x:x['max_C'])
    m = r['model']
    f = extract(path,m,True,repair_seams=r['repair_seams'],density=True,**field_options(r))
    require(f['modes']==f['cycles'],'missing modes')
    row = coupled(m,f,hot['vin'],hot['stress'],True)
    require(abs(row['max_C']-hot['max_C'])<1e-6,'stale temperature')
    density = distribution(f)
    require(abs(sum(v['watts'] for v in density['nets'].values())-row['copper_W'])<1e-9,
            'current-density power mismatch')
    mesh = f['thermal']
    watts = f['hot'][1]
    loads = [row['component_W'][k] for k in f['contacts']]
    def solve(grid):
        cells = (grid.transfer @ watts).reshape(grid.shape)
        return np.concatenate(grid.solve_j(cells,loads),axis=None)
    # Cross-check the gradient assembly with the cotangent Laplacian.
    other = Native(mesh.domain,mesh.tri,False,h=mesh.h)
    diff = max(abs(solve(mesh)-solve(other)))
    require(diff<1.e-5,'thermal assembly disagreement')
    info = dict(vin=hot['vin'],stress=hot['stress'],component_C=row['temperature_C'],
                assembly_delta_C=diff,mesh_nodes=[len(mesh.tri.points)],density=density,
                peaks_C=[row['max_C']])
    for _ in range(2):
        mesh = mesh.refine(f['hot'][1],[row['component_W'][k] for k in f['contacts']])
        f['thermal'] = mesh
        del f['hot']
        row = coupled(m,f,hot['vin'],hot['stress'],True)
        info['mesh_nodes'].append(len(mesh.tri.points))
        info['peaks_C'].append(row['max_C'])
    temps = solve(mesh)[:np.prod(mesh.shape)].reshape(mesh.shape)+ASSUMPTIONS['ambient_C']
    info['refined_component_C'] = row['temperature_C']
    np.savez_compressed(path.with_suffix('.npz'),points=mesh.tri.points,faces=mesh.faces,
                        temperatures=temps)
    return info


def export(folder):
    result = read(folder/'result.json')
    controls = read(folder/'controls.json')['boards']
    complete,reference,cache = {},{},{}
    for name in result['names']:
        if controls[name]['flags']:
            continue
        r = read(folder/(name+'.cold'))
        reference[name] = metrics(r['rows'])
        if name not in result['operating_witness']:
            ext = '.completed' if name in result['recovered'] else '.json'
            b = read(folder/(name+ext))
            require(b['sha']==r['sha'] and not b['witness'],'stale candidate')
            complete[name] = b['metrics']
    winners = extrema(reference)
    require(winners==extrema(complete),'extrema changed in direct replay')
    records = {}
    for role,n in winners.items():
        path = folder/(n+'.kicad_pcb')
        r = read(folder/(n+'.json'))
        direct = read(folder/(n+'.cold'))
        require(file_hash(path)==r['sha']==direct['sha'],'stale board')
        if r['pour']:
            Return(**r['distribution_bus']).verify(list(saved_fills(path)),load(path).vias)
        m = r['model']
        rows = direct['rows']
        if n not in cache:
            cache[n] = validate_map(path,r,rows)
        from pipeline15b import diagnostics
        info = diagnostics(m,rows,True,refinement=2)
        require(not info['flags'],'operating exclusion')
        export_record = dict(r,rows=rows,metrics=reference[n],witness=None,parts=parts(m),
                             ports=drives(m['kind']),control=info,release=False,
                             thermal_check=cache[n],R=direct['R'],L=direct['L'])
        copyfile(path,folder/(role+'.kicad_pcb'))
        save(folder/(role+'.json'),export_record)
        records[role] = dict(board=n,sha=r['sha'],metrics=reference[n],thermal_check=cache[n],
            nominal=metrics([x for x in rows if x['stress']==1]),width_mm=r['width'],
            stack=r['stack'],pour=r['pour'],Hz=m['fs'],H=m['L'],F=m['C'])
    save(folder/'winners.json',records)
    return records


if __name__=='__main__':
    from render15d import render
    root = Path(sys.argv[1])
    print(export(root))
    render(root)
