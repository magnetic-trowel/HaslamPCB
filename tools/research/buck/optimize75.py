# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Joint routing and sizing control for the M7 module."""
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from control7 import prepare,solve
from geometry7 import Design,Layout
from release7 import reopen
from search7 import score
from verify7 import additional,read,check_binding,independent,oracle,errors
from shoot75 import Shooting,hot,reheat,verify


def neighborhood():
    base = Design(route='parallel')
    wide = replace(base,rail=.78,return_width=1.15)
    short = replace(wide,via=1.)
    return dict(incumbent=Design(route='double',via=.45),anchor=base,
                rail=replace(base,rail=.78),ground=replace(base,return_width=1.15),
                both=wide,short=short,quiet=replace(short,x=7.75,width=.48),
                balanced=replace(short,x=7.75),power=replace(short,width=.74),
                broad=replace(wide,width=.74),front=Design(route='front',width=.74,rail=.78),
                double=Design(route='double',width=.74,rail=.78,via=.45,return_width=.68),
                back=replace(short,route='back',width=.74,via=1.05))


def write(root,name,value):
    (root/name).write_text(json.dumps(value,allow_nan=False,indent=2))


def save(task):
    root,key,d = task
    path = root/(key+'.kicad_pcb')
    e = prepare(path,d)
    write(root,key+'.record',dict(evidence=e,drc=reopen(path,e['digest'])))


def run(root,workers=4):
    """Reproduce the finite comparison. Only the full controls select winners."""
    root.mkdir(exist_ok=True)
    designs = neighborhood() | hosts()
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(save,[(root,k,d) for k,d in designs.items()]))
        order = propose(root)
        keys = ['anchor','incumbent']+order+list(hosts())
        screens(root,keys)
        for row in pool.map(additional,[(root,k,'fine') for k in keys]):
            print(row,flush=True)
    benchmark(root)
    verify(Layout(board(root,'anchor')[0],cache={}))
    return audit(root)

HOSTS = ('incumbent','balanced','quiet','power')
SHIFTS = {'near_':.8,'far_':-1.2}


def hosts():
    return {p+k:replace(neighborhood()[k],host_shift=s)
            for p,s in SHIFTS.items() for k in HOSTS}


def board(root,k):
    path = root/(k+'.kicad_pcb')
    e = read(root,k,'record')['evidence']
    return path,e


def propose(root):
    """Order trials at 15 V with fixed device temperatures and mean copper T."""
    start = perf_counter()
    cache = {}
    def layout(k):
        path,e = board(root,k)
        return Layout(path,expected=e['digest'],cache=cache)
    job = layout('anchor')
    b,_,temp = hot(job)
    def frozen(j):
        return reheat(j.base,np.full(len(j.base.xyz),temp)).model
    a = Shooting(b,frozen(job)).differentiate()
    setup = perf_counter()-start
    predicted = {}
    fallback = []
    for k in neighborhood():
        if k in ('anchor','incumbent'):
            continue
        j = layout(k)
        model = frozen(j)
        if model.g.shape!=a.m.g.shape:
            fallback.append(k)
            w,v = Shooting(b,model).value
        else:
            w,v = a.estimate(model)
        predicted[k] = [w,v,100*w+v/.05+.05*(17+j.vias)]
    order = sorted(predicted,key=lambda k:predicted[k][-1])
    write(root,'order.json',dict(seconds=perf_counter()-start,setup=setup,
                                 predicted=predicted,order=order,fallback=fallback))
    return order


def screens(root,keys):
    cache = {}
    for k in keys:
        path,e = board(root,k)
        r = solve(path,e,span=.65,cache=cache)
        write(root,k+'.screen',r)
        print(k,r['setup'],r['seconds'],score(r),flush=True)


def audit(root):
    from adaptive65 import decide
    from rank7 import summary,hull
    from optimize6 import frontier
    import csv
    rows,boxes = {},{}
    worst = np.zeros(2)
    designs = neighborhood() | hosts()
    for k,d in designs.items():
        path,e = board(root,k)
        if Design(**e['design'])!=d.snap() or read(root,k,'record')['drc']!=reopen(path,e['digest']):
            raise ValueError('board differs from plan or DRC record')
        f,s = (read(root,k,t) for t in ('fine','screen'))
        check_binding(root,k,e,f,'monolithic',.65,True)
        check_binding(root,k,e,s,'composed',.65,False)
        for r in (f,s):
            independent(r,e['vias'])
        worst = np.maximum(worst,errors(s['rows'],f['rows']))
        boxes[k] = hull([summary(r['rows'],e['vias']) for r in (s,f)])
        rows[k] = f,s
    if not np.all(worst < [.01,.02]):
        raise ArithmeticError(('screen error',worst))
    report = dict(errors=list(worst))
    for prefix,keys in [('',list(neighborhood()))]+[(p,[p+k for k in HOSTS]) for p in SHIFTS]:
        full,screen = ({k:rows[k][i] for k in keys} for i in range(2))
        ref = oracle({k:r['objectives'] for k,r in full.items()})
        decision = decide({k:boxes[k] for k in keys})
        if (frontier(full)!=ref or not set(ref)<=set(decision['review'])
                or not set(decision['interior'])<=set(ref)):
            raise ArithmeticError('frontier mismatch')
        report[prefix or 'nominal'] = dict(full=ref,screen=frontier(screen),**decision)
    robust = {k:np.max([rows[p+k][0]['objectives'] for p in ('',*SHIFTS)],axis=0).tolist()
              for k in HOSTS}
    report.update(robust=robust,robust_front=oracle(robust))
    # Keep earlier tradeoffs, replacing the two repeated layouts with
    # their current runs. This comparison uses only the original host.
    ledger = Path(__file__).resolve().parents[3]/'docs/research/physics/buck-m7.csv'
    with ledger.open() as source:
        old = {r['id']:[float(r[n]) for n in ('board_W','peak_C','pickup_ratio','cost')]
               for r in csv.DictReader(source)
               if r['status']=='feasible' and r['id'] not in ('g020','g021')}
    report['combined_front'] = oracle(old|{k:rows[k][0]['objectives'] for k in neighborhood()})
    order = read(root,'order','json')['order']
    if sorted(order)!=sorted(set(neighborhood())-{'anchor','incumbent'}):
        raise ValueError('incomplete trial list')
    report['best_by_budget'] = [min(order[:n],key=lambda k:score(rows[k][0]))
                                for n in range(1,len(order)+1)]
    with (root/'buck-m75.csv').open('w',newline='') as out:
        w = csv.writer(out,lineterminator='\n')
        w.writerow(['id',*vars(Design()),'loss_W','peak_C','pickup_Vpp','cost',
                    'score','full_front','screen_front','review','sha256'])
        for k,(f,s) in rows.items():
            group = report[next((p for p in SHIFTS if k.startswith(p)),'nominal')]
            loss,temp,ratio,cost = f['objectives']
            w.writerow([k,*vars(designs[k]).values(),loss,temp,.05*ratio,cost,score(f),
                        *(int(k in group[t]) for t in ('full','screen','review')),f['digest']])
    write(root,'audit.json',report)
    return report


def benchmark(root):
    """Paired steady-state timings. Include changed topology and host position."""
    keys = ('anchor','both','power','near_power','double','balanced')
    cache = {}
    path,e = board(root,'anchor')
    solve(path,e,span=.65,cache=cache)
    samples = {}
    for i,k in enumerate(keys):
        path,e = board(root,k)
        runs = {}
        for mode in (('reuse','fresh') if i%2 else ('fresh','reuse')):
            runs[mode] = solve(path,e,span=.65,cache=cache if mode=='reuse' else None)
        err = errors(runs['reuse']['rows'],runs['fresh']['rows'])
        if not np.all(np.array(err)<[1e-5,.004]):
            raise ArithmeticError(('cache mismatch',k,err))
        samples[k] = dict(errors=err,**{m:[a['setup'],a['seconds']] for m,a in runs.items()})
    write(root,'benchmark.json',samples)
    return samples


def release(root,target):
    from zipfile import ZipFile,ZIP_DEFLATED
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for k in neighborhood() | hosts():
            for suffix in ('.kicad_pcb','.record','.screen','.fine'):
                name = k+suffix
                archive.write(root/name,name)
        for name in ('order.json','audit.json','benchmark.json','buck-m75.csv'):
            archive.write(root/name,name)


if __name__=='__main__':
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--replay',action='store_true')
    parser.add_argument('--archive',type=Path)
    args = parser.parse_args()
    if args.replay:
        print(audit(args.root))
    else:
        print(run(args.root,args.workers))
    if args.archive:
        release(args.root,args.archive)
