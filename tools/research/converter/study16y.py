# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Long matched refinements from identical feasible libraries. Cold verification is separate."""
from pathlib import Path
import shutil,sys
from time import perf_counter
from multiprocessing import Process
import os
from study16d import rss
from study16x import read,save,require,seed,group,timed,ERRORS
from flow16x import EXTRA,resources
import hierarchy16w as old
import hybrid16y as new


def prepare(source,root,name):
    j = seed(source,name)
    src = source/name
    selected = new.compatible(src,read(src/'joint.json'),j['sites'],[j['host']],2)
    require(j['key'] in selected,'lost anchor')
    return dict(j,keys=list(selected),name=name)


def race(task):
    source,root,j,arm,limit = task
    d = root/(j['name']+'-'+str(arm))
    d.mkdir(exist_ok=True)
    src = source/j.get('source',j['name'])
    starts = j['keys']+(j['extra'] if arm==14 else [])
    for k in starts:
        name = read(src/(k+'.json'))['layout']
        for file in [k+'.json',name+'.route',name+'.kicad_pcb','input.json','policy.json']:
            shutil.copyfile(src/file,d/file)
    sites,h = j['sites'],j['host']
    bank,cache,arrival = {},{},{}
    def search():
        start = perf_counter()
        failures = []
        for key in starts:
            try:
                x, = group(d,[key],sites,[h],cache=cache,capture=arm>=12)['rows']
                if not x['fast']['flags']:
                    arrival[key] = perf_counter()-start
                    bank[key] = x
            except ERRORS as exc:
                failures.append([key,type(exc).__name__])
        setup = perf_counter()-start
        require(bank and setup<limit,'initial screen exceeded budget')
        kwargs = dict(shared=True) if arm==14 else dict(adaptive=True) if arm==13 else {} if arm==12 else dict(axes=EXTRA if arm==11 else ())
        solver = new if arm>=12 else old
        def checkpoint(log):
            import faulthandler
            # Retain only completed solutions. Never serialize field workspaces.
            checkpoint = dict(j,setup=setup,failures=failures,trials=log,arm=arm,limit=limit,
                              bank=bank,arrival=arrival,start=start)
            save(d/'journal.tmp',checkpoint)
            os.replace(d/'journal.tmp',d/'journal.json')
            faulthandler.cancel_dump_traceback_later()
            if not j.get('source'):
                faulthandler.dump_traceback_later(max(1.,limit-(perf_counter()-start)),file=stack)
        with (d/'slow.log').open('w') as stack:
            try:
                solver.evolve(d,sites,[h],[bank],10000,cache,seconds=limit-setup,checkpoint=checkpoint,**kwargs)
            finally:
                import faulthandler
                faulthandler.cancel_dump_traceback_later()
        log = read(d/'power-trials.json')['trials']
        for r in log:
            if 'elapsed' in r:
                r['elapsed'] += setup
            if r.get('status')=='screened':
                arrival[r['key']] = r['elapsed']
        require(set(arrival)==set(bank) and max(arrival.values())<=limit,'invalid cutoff')
        return dict(setup=setup,failures=failures,trials=log)
    study,clock = timed(search)
    # Area and drill measurements for the comparison never steer the controls.
    for k,x in bank.items():
        x['elapsed'] = arrival[k]
        if 'resources' not in x:
            x['resources'] = resources(d,k)
    save(d/'race.json',dict(j,**study,arm=arm,clock=clock,limit=limit,bank=bank))
    return d.name,len(bank),len(study['trials']),round(clock['wall_s']),round(clock['peak_RSS_MiB'])


def recover(d,peak):
    snap = read(d/'journal.json')
    start = snap.pop('start')
    late = snap['trials'][-1]
    late.update(status='late',elapsed=snap['limit'])
    for event in snap['trials'][:-1]:
        if 'elapsed' in event:
            event['elapsed'] += snap['setup']
            if event['status']=='screened':
                snap['arrival'][event['key']] = event['elapsed']
    times = snap.pop('arrival')
    require(set(times)==set(snap['bank']) and max(times.values())<=snap['limit'],'bad recovery')
    for k,x in snap['bank'].items():
        x['elapsed'] = times[k]
        if 'resources' not in x:
            x['resources'] = resources(d,k)
    snap['clock'] = dict(wall_s=perf_counter()-start,peak_RSS_MiB=peak/2**20,interrupted=True)
    save(d/'race.json',snap)


def block(tasks):
    from time import sleep
    workers = {}
    for job in tasks:
        d = job[1]/(job[2]['name']+'-'+str(job[3]))
        proc = Process(target=race,args=(job,))
        proc.start()
        workers[proc] = (d,0,perf_counter())
    while workers:
        for proc,(d,peak,t0) in list(workers.items()):
            if not proc.is_alive():
                proc.join()
                if proc.exitcode:
                    snap = read(d/'journal.json')
                    require(perf_counter()-snap['start']>=snap['limit'],'worker failed before deadline')
                    recover(d,peak)
            else:
                try:
                    peak = max(peak,rss(proc.pid))
                except OSError:
                    pass
                workers[proc] = d,peak,t0
                if perf_counter()-t0<tasks[0][-1]+15:
                    continue
                proc.terminate()
                proc.join()
                recover(d,peak)
            result = read(d/'race.json')
            print(d.name,len(result['bank']),result['clock'],flush=True)
            del workers[proc]
        sleep(.1)


def main(source,root,limit,seeds):
    root.mkdir(exist_ok=True,parents=True)
    names = [f'{rail}-{n}-portfolio' for n in seeds for rail in ['boost','crossing']]
    path = root/'plan.json'
    if not path.exists():
        save(path,dict(jobs=[prepare(source,root,name) for name in names],limit=limit))
    plan = read(path)
    require([j['name'] for j in plan['jobs']]==names and limit==plan['limit'],'changed race')
    for i,j in enumerate(plan['jobs']):
        versions = [10,11,12]
        tasks = [(source,root,j,v,limit) for v in versions[i%3:]+versions[:i%3]]
        paths = [root/(j['name']+'-'+str(v))/'race.json' for v in versions]
        if not all(p.exists() for p in paths):
            for p in paths:
                if p.exists():
                    shutil.copyfile(p,p.with_name('incomplete-block.json'))
            block(tasks)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),float(sys.argv[3]),list(map(int,sys.argv[4:])))
