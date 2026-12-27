# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold end-to-end controls. Run with NGSPICE set, one BLAS thread per worker."""
from pathlib import Path
from time import perf_counter
import json
import sys
import numpy as np
from haslam.stage.study import Study
from physics19n2 import select, load, copper

FIXTURES = Path(__file__).with_name('fixtures19n2')


def verify(kind):
    start = perf_counter()
    checks = []
    def verify_buck(engine,r):
        from spice_joint5 import reference,thermal_reference
        from qualify_joint5 import direct
        z = direct(engine,r)
        expected,_,_ = reference(r['b'],r['x'],r['m'],.05)
        err = abs(r['metrics']/expected-1.)
        temperature = thermal_reference(engine,r)+25
        checks.append(dict(line=r['vin'],ngspice_relative=err.tolist(),
                           hot_impedance_relative=z.tolist(),
                           thermal_K=float(max(abs(temperature-list(r['devices_C'].values()))))))
        np.testing.assert_allclose(z,0,atol=1e-4)
        if max(err)>=.003 or checks[-1]['thermal_K']>=1e-6:
            raise ArithmeticError('Buck SPICE mismatch')

    def verify_packaged(m,f,rows,electro,probe,process):
        from spice17 import check
        from spice16i import verify as ac
        from broad15b import assemble, coupled, BAND
        # Reassemble on the final mesh without projection or incremental reuse.
        full = assemble(f['domain'],True,BAND,4<<30,True,[],perf_counter(),None)
        full['thermal'] = f['thermal']
        observe = []
        taken = set()
        for row in rows:
            key = (row['mode'],row['stress'])
            if key in taken:
                continue
            taken.add(key)
            reference = coupled(dict(m,io=row['current_A']),full,row['vin'],row['stress'],direct=True)
            circuit = check(m,f,row,1024)
            observe.append(dict(mode=key[0],stress=key[1],vin=row['vin'],ngspice=circuit['error'],
                                direct={k:float(abs(row[k]-reference[k])) for k in
                                        ('ripple_V','loss_W','peak_A','max_C','ac_increment_W')}))
        ac_reference = ac(m,electro,m['fs'])
        if not observe or ac_reference['entries']<=0 or full['modes']!=full['cycles']:
            raise ArithmeticError('Incomplete reference')
        np.testing.assert_allclose([ac_reference[k] for k in ('transfer_error','referred_error')],0,atol=1e-7)
        for item in observe:
            np.testing.assert_allclose(list(item['ngspice'].values()),0,atol=1e-4)
            for key,delta in item['direct'].items():
                np.testing.assert_allclose(delta,0,atol=1e-3 if key=='max_C' else 1e-5)
        checks.append(dict(process=vars(process),unprojected=full['modes'],projected=f['modes'],
                           control=ac_reference,transient=observe))

    if kind=='buck':
        from joint5 import PCB
        path = PCB
        physics = select(dict(bank_lines_V=[11.,13.,15.]),inspect=verify_buck)
        expected = 'banked_buck'
        cases = 3
    else:
        from fab11 import BUILDS
        from stage15 import operating_cases
        path = FIXTURES/(kind+'.kicad_pcb')
        m = json.loads(path.with_suffix('.json').read_text())
        if kind!=m['kind']:
            raise ValueError('Wrong converter family')
        physics = select(m,inspect=verify_packaged)
        expected = 'packaged_switcher'
        cases = 4*len(list(operating_cases(m)))
    # A separate 1 A output diagnostic keeps the sheet path independently
    # observable. It is never added to the converter's complete loss.
    study = Study({'OUT':{'C6.1':[1.],'J2.1':[-1.]}},(1.,),('GND',),('SW',),(),
                  pitches=(.5,),physics=physics)
    trace = {}
    axes = ('loss_W','ripple_V','pickup_V','peak_A','max_C')
    result = study.run({kind:(load(path),copper(path))},None,generations=0,
                       trace=trace,require_models=(expected,),require_axes=axes)
    event = trace['physics'][kind]['operators'][expected]
    rows = event['evidence']['observations']
    if not trace['complete'] or event['status']!='ran' or len(rows)!=cases or not checks:
        raise RuntimeError('Incomplete model use')
    if kind!='buck':
        from collections import Counter
        actual = Counter((tuple(sorted(r['process'].items())),r['stress'],r['vin'],r['current_A']) for r in rows)
        planned = Counter((tuple(sorted(vars(p).items())),s,v,i) for p in BUILDS[:2]
                          for s in (1.,1.25) for v,i in operating_cases(m))
        if len(checks)!=2 or actual!=planned:
            raise RuntimeError('Lost process or component corner')
        for row in rows:
            if (len(row['thermal_faces'])<2 or len(row['refinement'])<2 or
                    row['cycles']<=row['modes'] or row['iterations']<2 or row['electric_V']<=0):
                raise RuntimeError('Required physical solve disappeared')
    return dict(kind=kind,seconds=perf_counter()-start,archive=result,checks=checks,trace=trace)


def verify_micro():
    from cell18b import field
    spec = json.loads((FIXTURES/'micro.json').read_text())
    checks = {}
    def inspect(path,drives,fast,r):
        direct = field(path,True,drives,electrical_only=True)
        errors = {k:float(np.max(abs(direct[k]-fast[k]))) for k in ('R','L')}
        ref = spec['reference'][path.stem]
        checks[path.stem] = dict(matrices=errors,legacy={k:abs(r[k]-v) for k,v in ref.items()})
        for k in ref:
            np.testing.assert_allclose(r[k],ref[k],rtol=1e-6,atol=1e-18)
        for k in ('R','L'):
            np.testing.assert_allclose(fast[k],direct[k],rtol=1e-5,atol=1e-14)
    physics = select(spec,inspect=inspect)
    trace = {}
    paths = {k:FIXTURES/(k+'.kicad_pcb') for k in spec['reference']}
    seeds = {k:(load(p),copper(p)) for k,p in paths.items()}
    study = Study({'OUT':{'C2.1':[.005,.025,.050],'J2.1':[-.005,-.025,-.050]}},
                  (.8,.15,.05),('GND',),('SW',),(),pitches=(.5,),
                  physics=physics)
    result = study.run(seeds,None,generations=0,trace=trace,require_axes=['battery_W','loop_H'])
    if result["front"]!=["C0042"] or len(checks)!=2 or len(set(t['battery_W'][0] for t in result['intervals'].values()))!=2:
        raise RuntimeError('Geometry-independent battery response')
    return dict(kind='micro',archive=result,checks=checks,trace=trace)


if __name__=='__main__':
    out = Path(sys.argv[1])
    out.mkdir(parents=True,exist_ok=True)
    for kind in sys.argv[2:] or ['diode','sync','four','buck','micro']:
        record = verify_micro() if kind=='micro' else verify(kind)
        (out/(kind+'.json')).write_text(json.dumps(record,indent=2,allow_nan=False)+'\n')
        print(kind,record.get('seconds'),record['archive']['front'],flush=True)
