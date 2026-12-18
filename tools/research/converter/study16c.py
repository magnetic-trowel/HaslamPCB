# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Same-budget joint search, independent controls and fixed-wiring pour ablation."""
from pathlib import Path
import sys

import audit16
import audit16b
import buck16b
from board15 import Return,emit
from joint16 import search,extract,simulate,require,digest,read,save,file_hash
from spread15e import geometry
from stage15 import SPECS
from review_checks import replay
from study16b import problem


def campaign(root,rail):
    out = root/rail
    if rail=='buck':
        problem(root/'job','original')
        buck16b.search(root/'job',out,budget=15,workers=3,seed=201701)
        _,models = buck16b.restore(out)
        names = read(out/'screen.json')['names']
        with buck16b.ProcessPoolExecutor(3) as pool:
            buck16b.batch(pool,out,models,names,True)
        buck16b.retry(out,models,names,True)
        return audit16b.audit(out)
    spec = SPECS[rail]
    loads = [[v,.75*spec['current_out_A']] for v in spec['vin_V']]
    search(dict(spec,load_cases=loads),out,budget=8,batch=4,workers=2,variants=2,
           seed=201702 if rail=='boost' else 201703)
    report = audit16.audit(out,2)
    save(out/'audit.json',report)
    return report


def bare(out,r):
    """Rebuild the seed BOM with only its mandatory ground corridor."""
    p,lines = geometry(out/(r['name']+'.kicad_pcb'),r)
    dest = out/'bare'
    dest.mkdir(exist_ok=True)
    path = dest/(r['name']+'.kicad_pcb')
    record = emit(path,p,r['pos'],r['stack'],lines,None,bus=Return(**r['distribution_bus']))
    after = geometry(path,dict(r,sha=record['sha']))[1]
    require(all(sorted(a)==sorted(b) for a,b in zip(lines,after,strict=True)),'changed wiring')
    m = r['model']
    f = extract(path,m,True,repair_seams=True)
    require(f['modes']==f['cycles'],'incomplete control')
    rows = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
    return dict(rows=rows,fills_mm2=record['fills_mm2'],sha=record['sha'])


def compare(out):
    result = {}
    for route in sorted(out.glob('*.route')):
        r = read(route)
        if not r.get('thermal_outline'):
            continue
        k = r['name']+'-'+digest(r['model'])[:12]
        original = read(out/(k+'.cold'))
        require(original['sha']==file_hash(out/(k+'.kicad_pcb')),'changed assignment')
        if 'error' in original:
            result[k] = dict(error=original['error'])
            continue
        try:
            control = bare(out,r)
        except (ValueError,ArithmeticError) as e:
            result[k] = dict(error=str(e))
            continue
        def cases(data):
            return sorted((x['vin'],x['current_A'],x['stress']) for x in data['rows'])
        require(cases(original)==cases(control),'changed cases')
        save(out/'bare'/(k+'.json'),control)
        def metrics(data):
            return {a:max(x[a] for x in data['rows']) for a in ('max_C','loss_W','ripple_V','copper_W')}
        result[k] = dict(bare=metrics(control),spread=metrics(original),
                         area_mm2=[control['fills_mm2'],r['fills_mm2']],cases=len(cases(control)))
        print(out.name,k,result[k],flush=True)
    save(out/'ablation.json',result)


if __name__=='__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True,exist_ok=True)
    for name in sys.argv[2:] or ['buck','boost','crossing']:
        if name=='spice':
            for family in ['boost','crossing']:
                replay(folder/family,leader=True)
        elif name=='compare':
            for family in ['boost','crossing']:
                compare(folder/family)
        else:
            print(name,campaign(folder,name)['cases'],flush=True)
