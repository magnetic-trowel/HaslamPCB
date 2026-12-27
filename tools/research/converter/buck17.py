# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Separate rated-only synchronous control, plus independent vendor transients."""
import sys,os,subprocess,tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
from dataclasses import replace
from hashlib import sha256
import numpy as np
from audit14 import audit,prepare
from spice14 import parameters,vendor,verify
from study16d import timed
from kit13 import read,save,library
from catalog13 import reviewed,require
from problem14 import plan,Problem
from study17 import verify as frozen


def bench(text,blob,vin,long=False,*,short=False):
    with tempfile.TemporaryDirectory() as folder:
        d = Path(folder)
        (d/'vendor.lib').write_bytes(blob)
        (d/'.spiceinit').write_text('set ngbehavior=ps\n')
        text = text.replace('320u 0 2.5n','650u 0 2.5n' if long else '320u 0 5n').replace('v(sw)\n','v(sw) i(v1)\n')
        if short:
            text = text.replace('320u 0','260u 0')
        (d/'test.cir').write_text(text)
        subprocess.run([os.environ['NGSPICE'],'-b','-o','test.log','test.cir'],cwd=d,
                       capture_output=True,timeout=900,check=True)
        t,v,i,s,current = np.loadtxt(d/'wave.dat').T
        require(t[-1]>(649e-6 if long else 259e-6 if short else 319e-6),'incomplete vendor run '+(d/'test.log').read_text()[-380:])
    times = np.linspace(.00045,.00065,100001) if long else np.linspace(.00018,.00032,100001)
    if short:
        times = np.linspace(.00012,.00026,100001)
    v,i,s,current = [np.interp(times,t,x) for x in (v,i,s,current)]
    edges = np.where((s[:-1]<vin/2)&(s[1:]>=vin/2))[0]
    threshold = (i.min()+i.max())/2
    pulse = np.flatnonzero((i[:-1]<threshold)&(i[1:]>=threshold))
    return dict(current_pulses=len(pulse),mean_V=float(v.mean()),ripple_V=float(np.ptp(v)),peak_A=float(i.max()),
                mean_A=float(i.mean()),cycles=len(edges),pin_W=float(-vin*current.mean()),
                drift_V=float(v[50000:].mean()-v[:50000].mean()))


def run(root,model):
    if (root/'freeze.json').exists():
        from study17b import verify as held_out
        m = held_out(root)
    else:
        m = frozen(root)
    s = m['briefs'][0]['scenario']
    spec = dict(vin_V=s['vin_V'],vout_nominal_V=s['vout_V'],current_out_A=s['rated_A'])
    out = root/'buck'
    if not (out/'audit.json').exists():
        _,clock = timed(lambda:audit(out,{'rated':spec}))
        save(out/'timing.json',clock)
    if not (out/'stage.json').exists():
        verify(out)
    db,_ = reviewed()
    from validate13 import inspect_job
    _,data = inspect_job(out/'rated')
    request = data['request']
    for v in s['vin_V']:
        request['scenarios']['idle'+str(v)] = dict(input='input',output='output',vin_V=v,vout_V=s['vout_V'],power_W=.1)
    status = {}
    for key,c in db['controllers'].items():
        try:
            plan(Problem.parse(request),c,db,library())
            status[key] = 'supported'
        except ValueError as exc:
            status[key] = str(exc)
    save(out/'eligibility.json',status)
    b = read(out/'rated'/'run'/'compact.json')
    c = db['controllers']['compact']
    blob = model.read_bytes()
    require(sha256(blob).hexdigest()==c['spice']['sha256'],'vendor hash mismatch')
    path = out/'vendor17.json'
    results = read(path) if path.exists() else {}
    pending = {}
    for x,p in parameters(b,db,c):
        for mode,current in [('rated',x.current_A),('idle',.1/x.output_V)]:
            text = vendor(replace(x,current_A=current),p,c,b['parts'])
            k = str(x.vin_V)+'-'+mode
            if k not in results:
                pending[k] = (text,x.vin_V,current,mode=='rated' and x.vin_V==np.mean(s['vin_V']))
    def solve(job):
        text,v,current,long = job
        attempts = []
        for c in (0,20,100):
            trial = text.replace('.options',f'Cnode sw 0 {c}p\n.options') if c else text
            try:
                value,clock = timed(lambda:bench(trial,blob,v,long))
                return dict(value,clock=clock,load_A=current,window_us=[450,650] if long else [180,320],node_pF=c,retries=attempts)
            except ValueError as exc:
                print(v,current,c,str(exc)[-210:],flush=True)
                attempts.append(c)
        return dict(unknown='transient incomplete',retries=attempts)
    with ThreadPoolExecutor(3) as pool:
        tasks = {pool.submit(solve,value):k for k,value in pending.items()}
        for f in as_completed(tasks):
            results[tasks[f]] = f.result()
            print(tasks[f],f.result(),flush=True)
            save(path,results)


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]))
