# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay one saved board per packaged topology using an independent ngspice deck."""
from pathlib import Path
import sys
import numpy as np
from kit13 import read,save
from joint16 import require,extract,file_hash
from spice15 import check
from spectral15b import watts


def via_check(mesh,path):
    """Recover via conductance from the assembled off-diagonal block."""
    from haslam.em.thermal import K_CU,K_FR4
    domain = mesh.domain
    n = mesh.shape[1]
    laminate = domain.conductivity*K_FR4*mesh.p2.sum()/domain.gap_m
    measured = float(-mesh.K[:n,n:2*n].sum()-laminate)
    # Compute each octagonal midline perimeter directly from the saved
    # drill sizes. The thermal boundary vertices are snapped after assembly.
    from mount5 import load
    perimeter_mm = sum(8*(v.drill+.020)*np.sin(np.pi/8) for v in load(path).vias)
    expected = K_CU*perimeter_mm*20e-6/domain.spacing_mm
    require(np.isclose(measured,expected,rtol=1e-10,atol=1e-12),'via wall units or assembly')
    return dict(measured_W_K=measured,expected_W_K=expected)


def replay(out,*,leader=False):
    results = {}
    files = sorted(out.glob('*.cold'))
    if leader:
        front = read(out/'joint.json')['front']
        require(front,'no verified leader')
        files = [out/(front[0]+'.cold')]
    for p in files:
        cold = read(p)
        if 'rows' not in cold:
            continue
        model = read(p.with_suffix('.json'))['model']
        kind = model['kind']
        if kind in results:
            continue
        board = p.with_suffix('.kicad_pcb')
        require(file_hash(board)==cold['sha'],'changed test board')
        f = extract(board,model,True,repair_seams=True)
        data = dict(model=model,R=f['R'],L=f['L'])
        rows = []
        for x in cold['rows']:
            ref = dict(x,conduction_W=x['loss_W']-x['edge_W']-x['ac_increment_W'])
            measured = check(data,x,2048)
            error = {k:abs(y-ref[k]) for k,y in measured.items()}
            require(all(np.isfinite(v) for v in error.values()),'invalid comparison')
            rows.append(dict(vin=x['vin'],amps=x['current_A'],stress=x['stress'],mode=x['mode'],
                             delta=error))
        spectral = [watts(model,row,f) for row in cold['rows'] if row['vin']==cold['rows'][0]['vin'] and row['current_A']==cold['rows'][0]['current_A']]
        results[kind] = dict(name=p.stem,rows=rows,spectral=spectral,via=via_check(f['thermal'],board),
                          max_abs={k:max(x['delta'][k] for x in rows) for k in rows[0]['delta']})
        print(kind,len(rows),results[kind]['via'],max(x['delta_W'] for x in spectral),flush=True)
    require(results,'no solved boards')
    save(out/('leader-checks.json' if leader else 'review-checks.json'),results)
    return results


if __name__=='__main__':
    for folder in sys.argv[1:]:
        replay(Path(folder))
