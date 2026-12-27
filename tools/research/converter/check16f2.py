# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ngspice duty replay plus a finer spatial mesh on loss leaders."""
from pathlib import Path
import sys
from joint16 import read,save,simulate,diagnostics,require,file_hash,extract
from recover16e import checked
from spice15 import check
from audit15 import vector


def challenge(d,key,*,details=False,filename='challenge.json'):
    path = d/(key+'.kicad_pcb')
    cold = read(d/(key+'.cold'))
    require(file_hash(path)==cold['sha'],'stale board')
    m = read(d/(key+'.json'))['model']
    f = checked(path,m)
    data = dict(model=m,R=f['R'],L=f['L'])
    del f
    rows,comparisons = [],[]
    for x in cold['rows']:
        ref = dict(x,conduction_W=x['loss_W']-x['edge_W']-x['ac_increment_W'])
        actual = check(data,x,2048)
        rows.append({k:abs(y-ref[k]) for k,y in actual.items()})
        if details:
            comparisons.append(dict(case=[x['vin'],x['current_A'],x['stress']],spice=actual,
                                    model={k:ref[k] for k in actual}))
    result = dict(cases=len(rows),id=key,errors={k:max(x[k] for x in rows) for k in rows[0]})
    try:
        fine = extract(path,m,True,span=1.35,repair_seams=True,grant=6<<30)
        cases = simulate(m,fine,[1.,1.25],True,retry_transition=True)
        result.update(refined=vector(cases),original=cold['values'],flags=diagnostics(m,cases,refinement=2)['flags'])
    except (ArithmeticError,ValueError,MemoryError) as exc:
        result.update(unresolved=str(exc))
    print(d.name,result,flush=True)
    if details:
        result['corners'] = comparisons
    save(d/filename,result)


if __name__=='__main__':
    root = Path(sys.argv[1])
    summary = read(root/'verified.json')['summary']
    for name in sys.argv[2:] or summary:
        challenge(root/name,summary[name]['winner'])
