# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Supply frozen validator with fixed offline research packets, without editing the text."""
from pathlib import Path
import sys
from kit13 import create,control,library,save,read
from catalog13 import selection
from validate13 import inspect_job
from study17 import verify,spec,timed


def submit(folder,b):
    text = b['brief']
    project = create(text,folder)
    stage = b['family'] in ('stepup','transition','mandatory')
    refs = selection(stages=stage)
    if stage:
        refs = {k:{n:x for n,x in d.items() if n in ('tps61088','tps55340','ltc3119')} for k,d in refs.items()}
    data = dict(control(project['id'],library()),**refs)
    cases = {}
    if 'scenario' in b:
        values = spec(b)
        if b['family']=='stepdown':
            values['topology'] = 'buck'
        lo,hi = values['vin_V']
        out = values['vout_nominal_V']
        for i,v in enumerate((lo,hi)):
            for mode,w in [('idle',.1),('active',values['current_out_A']*out)]:
                cases[mode+str(i)] = dict(input='input',output='output',vin_V=v,vout_V=out,power_W=w)
    else:
        values = {'units':dict(vin_V=[10,18],current_out_A=2),
                  'conflict':dict(other='both 3.3 V and 5 V simultaneously'),
                  'mandatory':dict(topology='boost',controller='TPS61088',vin_V=[18,22],vout_nominal_V=5,current_out_A=2),
                  'package':dict(vin_V=[12,16],vout_nominal_V=5,current_out_A=1,other='ceramic leadless chip carrier controller')
                  }[b['family']]
        if 'vout_nominal_V' in values:
            cases['rated'] = dict(input='input',output='output',vin_V=values['vin_V'][0],
                                  vout_V=values['vout_nominal_V'],current_A=values['current_out_A'])
    data['request'].update(brief=text,requirements={k:dict(value=x,quote=text) for k,x in values.items()},
                           scenarios=cases,assumptions=['Steady endpoints at 25 C'],search_scope='Reviewed catalog')
    for k,x in data.items():
        save(folder/(k+'.json'),x)
    return inspect_job(folder)[0]


def run(root):
    results = []
    for i,b in enumerate(verify(root)['briefs']):
        report,clock = timed(lambda:submit(root/'briefs'/str(i),b))
        results.append(dict(index=i,family=b['family'],clock=clock,
                            **{k:report[k] for k in ('status','issues','blockers','eligible','excluded')}))
        print(i,report['status'],str(report['issues'])[:130],str(report['blockers'])[:100],str(report['excluded'])[:90])
    save(root/'briefs.json',results)


if __name__=='__main__':
    run(Path(sys.argv[1]))
