# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serial paired timings and a third resolution with nested correction histories."""
import csv
import json
from pathlib import Path
from loops10 import KINDS,field,sample,write,geometry,extrude,reduce
from auditloops10 import read,error
from studyamr10 import solve,FREQ
from amr10 import adaptive


def serial(root):
    rows = read(root,20)
    pairs = []
    for kind in KINDS:
        for side in range(2):
            k = f'{kind}-00-{side}'
            path = root/(k+'.kicad_pcb')
            drives = sample(kind,0)[3]
            record = dict(id=k)
            order = [('base',1.,'1.ref'),('adaptive',None,'1.1.amr'),('reference',.7,'0.7.ref')]
            for name,span,source in (order if side==0 else reversed(order)):
                data = solve(root,k) if span is None else field(path,drives,name=='base',span)
                other = json.loads((root/(k+'.'+source)).read_text())
                if rows[k]['sha']!=other['sha'] or error(dict(a=data,b=other),'a','b')>1e-9:
                    raise ValueError('serial drift '+k)
                record[name] = data['seconds']
            pairs.append(record)
    write(root/'adaptive-serial.json',pairs)


def convergence(root,keys=None):
    # Six prior M10 outliers plus the new screen's missed point-to-point layout.
    for k in keys or ('filter-15-1','filter-14-1','point-15-1','fanout-05-1','isolated-00-1','slot-12-1',
                      'point-10-1'):
        p = root/(k+'.kicad_pcb')
        kind,i,_ = k.split('-')
        drives = sample(kind,int(i))[3]
        mesh,_ = geometry(p,(),(),drives=drives,span=1.,inset=.05)
        results = {s:json.loads((root/(k+'.'+s+'.ref')).read_text()) for s in ('1','0.7')}
        results['0.5'] = field(p,drives,False,.5)
        def collect(j,m,ports):
            z = ports.impedance(FREQ)
            results[j] = dict(real=z.real.tolist(),imag=z.imag.tolist())
        r = adaptive(mesh,drives,FREQ,band=3e7,levels=3,observe=collect)
        args,_ = extrude(r.mesh,drives,1,band=3e7,eps_r=4.2,grant=2<<30,assembly=True)
        z = reduce(*args).ports.impedance(FREQ)
        results['qr'] = dict(real=z.real.tolist(),imag=z.imag.tolist())
        same = error(results,2,'qr')
        changes = [error(results,j,'0.5') for j in ('1','0.7',0,1,2)]
        print(k,changes,flush=True)
        write(root/(k+'.convergence'),dict(history=r.history,errors=changes,same_mesh=same,results=results))


def ledger(root):
    with (root/'sensitivity.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['id','base_error','reference_error','adaptive_1','adaptive_2','adaptive_3',
                    'final_solver_error','drift_2','drift_3','faces_1','faces_2','faces_3'])
        for path in sorted(root.glob('*.convergence')):
            data = json.loads(path.read_text())
            w.writerow([path.stem,*data['errors'],data['same_mesh'],
                        *[s['drift'] for s in data['history'][1:]],*[s['faces'] for s in data['history']]])


if __name__=='__main__':
    import sys
    root = Path(sys.argv[1])
    serial(root)
    if '--serial-only' not in sys.argv:
        convergence(root)
    ledger(root)
