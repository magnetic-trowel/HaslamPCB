# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare identical module assignments under paired board boundary sweeps."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import sys
from host16p import sweep,read,save,require
from pareto10 import prune

HOSTS = dict(
    open={},
    rectangle=dict(free_mm=[[10,20],[70,20],[70,50],[10,50]],clearance_mm=.2),
    notch=dict(free_mm=[[10,10],[70,10],[70,60],[48,60],[48,43],[28,43],[28,60],[10,60]],
               clearance_mm=.2),
    pins=dict(fixed_mm={'J1.1':[13.3,31],'J2.1':[63.3,31]},tolerance_mm=.05),
    shifted=dict(offset_mm=[0.,-5.],fixed_mm={'J1.1':[13.3,26],'J2.1':[63.3,26]},
                 tolerance_mm=.05,shared_ohm=.006),
    shared=dict(shared_ohm=.012),
    victim=dict(sensitive_mm=[[24,43],[55,43]],clearance_mm=.4),
    enclosed=dict(h_W_m2K=18.,shared_ohm=.012))
AXES = ('system_loss_W','ripple_V','max_C','ground_rms_V','headroom_A')


def paired(task):
    d,key,reverse = task
    values = {}
    for control in (reverse,not reverse):
        values[control] = sweep(d,key,HOSTS,control=control)
    a,b = values[False],values[True]
    errors = dict.fromkeys(AXES,0.)
    for host,x in a['outputs'].items():
        y = b['outputs'][host]
        require(x.keys()==y.keys(),'host mismatch')
        for k,v in x.items():
            if k in errors:
                errors[k] = max(errors[k],abs(v-y[k]))
            elif isinstance(v,float):
                require(abs(v-y[k])<1e-7,'host control mismatch')
            else:
                require(v==y[k],'host flags mismatch')
    require(max(errors.values())<1e-7,'reuse error')
    data = dict(name=d.name,key=key,hosts=HOSTS,errors=errors,reuse=a,
                direct_s=b['seconds'],direct_count=b['extractions'],direct_first=reverse)
    return data


def run(root,workers):
    tasks = []
    for i,r in enumerate(read(root/'scores.json')['runs']):
        d = root/r['name']
        j = read(d/'joint.json')
        keys = [x['key'] for x in r['rows'] if x['published'] and x['eligible']]
        if keys:
            key = min(keys,key=lambda k:(j['records'][k]['metrics']['loss_W'],k))
            tasks.append((d,key,bool(i%2)))
    with ProcessPoolExecutor(workers) as pool:
        data = []
        for row in pool.map(paired,tasks):
            data.append(row)
            print(row['name'],len(data),flush=True)
    fronts = {}
    for rail in {x['name'].split('-')[0] for x in data}:
        fronts[rail] = {}
        for host in HOSTS:
            vectors = {}
            for row in data:
                x = row['reuse']['outputs'][host]
                if row['name'].startswith(rail+'-') and not x['blocked'] and not x['flags']:
                    vectors[row['name']] = [x[k]*(-1 if k=='headroom_A' else 1) for k in AXES]
            fronts[rail][host] = sorted(prune(vectors))
    for x in data:
        x.pop('hosts')
    save(root/'hosts.json',dict(modules=data,contexts=HOSTS,fronts=fronts,axes=AXES))


if __name__=='__main__':
    run(Path(sys.argv[1]),int(sys.argv[2]))
