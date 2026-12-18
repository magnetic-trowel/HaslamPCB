# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck failed M16d fields without changing their boards or original ledgers."""
from pathlib import Path
import sys
from joint16 import read,save,simulate,file_hash,require,diagnostics
from recover16e import retry
from audit15 import vector


def run(root,dest):
    dest.mkdir(exist_ok=True,parents=True)
    for rail in ('boost','crossing'):
        for arm in ('base','deep','local','combo'):
            d = root/(arm+'-'+rail)
            if (root/'registered'/d.name).is_dir():
                d = root/'registered'/d.name
            for name,x in read(d/'ledger.json').items():
                if x['status']!='unresolved_field':
                    continue
                path = d/(name+'.kicad_pcb')
                require(file_hash(path)==x['sha'],'stale board')
                m = read(d/(name+'.route'))['model']
                evidence = dict(reason=x['reason'],sha=x['sha'])
                for control in (False,True):
                    try:
                        f = retry(path,m,x['reason'],control=control)
                        require(f['modes']==f['cycles'],'reduced field')
                        data = dict(f['retry'],modes=f['modes'],faces=f['faces'])
                        try:
                            rows = simulate(m,f,[1.,1.25] if control else [1.25,1.],True,retry_transition=True)
                            data.update(values=vector(rows),flags=diagnostics(m,rows,refinement=2)['flags'])
                        except (ValueError,ArithmeticError) as e:
                            data.update(circuit_error=str(e))
                        del f
                    except (ValueError,ArithmeticError,MemoryError) as e:
                        data = dict(field_error=str(e))
                    evidence['control' if control else 'retry'] = data
                save(dest/(d.name+'-'+name+'.json'),evidence)
                print(d.name,name,evidence['retry'],evidence['control'],flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]))
