# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reimport the common-return layouts. Independently integrate both RL intervals."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sys
import subprocess
import numpy as np
from cell18b import read,save,timed,field,evaluate,require,AXES
from layout14 import file_hash
from report17 import ranking


def verify(a):
    end = a['on']+a['off']
    # An independent switched RL deck with prescribed timing. Inactive
    # intervals have zero current in discontinuous operation.
    deck = f"""M18b buck conduction
Vclk clk 0 pulse(1 0 {a['on']-1e-12} 2p 2p {end} {end*2})
Vbus bus 0 {a['v']}
Vout out 0 {a['o']}
Bhigh bus sw I=v(clk)*v(bus,sw)/{a['rh']}
Blow sw 0 I=(1-v(clk))*v(sw)/{a['rl']}
L1 sw out {a.get('inductance_H',2.2e-6)} ic={a['valley']}
.options reltol=1e-8 abstol=1e-12 method=gear
.control
set wr_singlescale
set numdgt=14
tran {end/512} {end} 0 {end/512} uic
wrdata rl.txt i(L1) v(clk)
quit
.endc
.end
"""
    with TemporaryDirectory() as folder:
        p = Path(folder)
        (p/'rl.cir').write_text(deck)
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','-o','log','rl.cir'],
                       timeout=30,check=True,capture_output=True,cwd=p)
        t,i,g = np.loadtxt(p/'rl.txt').T
    require(abs(t[-1]/end-1)<1e-8,'incomplete RL simulation')
    def avg(x):
        return float(np.dot(x[1:]+x[:-1],np.diff(t))*.5*a['rate'])
    measured = avg(i*i*(a['rh']*g+a['rl']*(1-g)))
    ref = a['bh']*a['rh']+a['bl']*a['rl']
    return dict(mode=a['mode'],conduction_W=abs(measured-ref),peak_A=abs(float(max(i))-a['peak']),
                mean_A=abs(avg(i)-a['ah']-a['al']),closure_A=abs(float(i[-1])-a['valley']))


def direct(task):
    path,key,b,r,probe = task
    require(file_hash(path)==b['layout']['sha'],'board changed')
    f = field(path,True)
    m,rows = evaluate(r,b['layout'],f,b['top_ohm'])
    checks = [verify(x) for x in rows] if probe else []
    return key,m,checks


def run(root,workers):
    s = read(root/'summary.json')
    ledger = read(root/'ledger.json')
    r = s['request']
    winner = s['front'][0]
    keys = sorted(k for k,b in ledger.items() if 'metrics' in b)
    tasks = [(root/ledger[k]['board'],k,ledger[k],r,i%5==0 or k in (winner,s['lowest_error'])) for i,k in enumerate(keys)]
    def solve():
        with ProcessPoolExecutor(workers) as pool:
            return list(pool.map(direct,tasks))
    answers,clock = timed(solve)
    fast = {k:[ledger[k]['metrics'][a] for a in AXES] for k in keys}
    full = {k:[m[a] for a in AXES] for k,m,_ in answers}
    # Compare to independent all-pairs dominance on the direct scores.
    y = np.array(list(full.values()))
    pareto = {k for k,v in full.items() if not ((y<=v).all(1)&(y<v).any(1)).any()}
    checks = [x for _,_,obs in answers for x in obs]
    b = ledger[winner]
    f = field(root/b['board'],True)
    sensitivity = []
    for energy in (.25,1.,2.):
        for on in (.75,1.,1.25):
            try:
                m,_ = evaluate(r,b['layout'],f,b['top_ohm'],energy*1e-9,on)
                sensitivity.append(dict(event_nJ=energy,on_factor=on,efficiency=m['efficiency']))
            except ValueError as exc:
                sensitivity.append(dict(event_nJ=energy,on_factor=on,error=str(exc)))
    centered = ledger[s['lowest_error']]
    report = dict(centered={k:centered[k] for k in ('metrics','states','top_ohm')},summary=s,winner=winner,metrics=b['metrics'],states=b['states'],top_ohm=b['top_ohm'],
            sensitivity=sensitivity,clock=clock,search=read(root/'clock.json'),direction=ranking(fast,full),
            full_front=len(pareto),hits=len(pareto.intersection(s['front'])),
            max_error={a:max(abs(fast[k][i]-full[k][i]) for k in keys) for i,a in enumerate(AXES)},
            cases=len(checks),spice={a:max(x[a] for x in checks) for a in checks[0] if a!='mode'})
    save(root/'checks.json',report)
    print(winner,len(keys),len(pareto),report['hits'],report['spice'])


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
