# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay a frozen leader on its measured host with generated copper challengers."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from time import perf_counter
import sys,shutil
from copper16w import read,save,build,require,SubprocessError,sh
from loss16w import attribute,write
from attach16r import group
from joint16 import export
from study16d import timed

MODES = """
bridge
pair
pour
shove+wide
wide
wide+bridge+pair
wide+bridge+pair+plane+pour
wide+bridge+pair+plane+pour+field
wide+bridge+pair+plane+pour+field+turn
wide+bridge+pair+plane+pour+shove
wide+bridge+pair+plane+pour+turn
wide+bridge+pair+plane+pour+turn+shove
wide+bridge+pour
wide+bridge+pour+compact
wide+bridge+pour+compact+field+knee
wide+bridge+pour+compact+field+turn+knee
wide+bridge+pour+compact+hottest
wide+bridge+pour+compact+knee
wide+bridge+pour+compact+knee+turn
wide+bridge+pour+compact+pair
wide+bridge+pour+compact+pair+turn
wide+bridge+pour+compact+select
wide+bridge+pour+compact+shove
wide+bridge+pour+compact+shove+knee
wide+bridge+pour+compact+shove+turn+knee
wide+bridge+pour+hottest
wide+bridge+pour+knee
wide+bridge+pour+knee+plane
wide+bridge+pour+knee+plane+turn
wide+bridge+pour+turn
wide+bridge+select
wide+bridge+select+field
wide+bridge+select+plane
wide+bridge+select+plane+field
wide+bridge+select+plane+turn
wide+bridge+select+pour
wide+bridge+select+pour+turn
wide+pair
wide+pour
wide+pour+pair
""".split()


def verify(job):
    d,key,evidence,mode,site,h = job
    start = perf_counter()
    try:
        result = build(d,key,evidence,mode,h)
        result['build_s'] = perf_counter()-start
        rows = group(d,[result['key']],[site],[dict(h,site=0)],audit=True,all_modes=True)['rows']
        if not rows:
            result['status'] = 'no fit'
        else:
            result.update(rows[0])
            result['status'] = 'rejected' if any(result[k]['flags'] for k in ('fast','control','full')) else 'verified'
            if result['status']=='verified':
                result['export'] = export(d,result['key'])
    except (ArithmeticError,ValueError,SubprocessError,sh.errors.GEOSException,MemoryError) as exc:
        result = dict(mode=mode,status='unresolved',error=str(exc)[:160] if not isinstance(exc,SubprocessError) else 'DRC command')
    return dict(result,seconds=perf_counter()-start)


def run(source,d,role,modes,workers):
    x = read(source/'leaders.json')[role]
    key = x['id']
    original = source/x['name']
    site = read(source/'holdout.json')[x['name']]['sites'][x['condition']['site']]
    d.mkdir(parents=True,exist_ok=True)
    label = d/'baseline.json'
    if label.exists():
        old = read(label)
        require(old['key']==key and old['pose']==x['pose'] and old['split']==x['loss_split']
                and read(d/'condition.json')==dict(h=x['condition'],site=site),'different reference, choose a fresh directory')
    for f in ('policy.json','input.json',key+'.json',x['layout']+'.route',x['layout']+'.kicad_pcb'):
        shutil.copyfile(original/f,d/f)
    save(d/'condition.json',dict(h=x['condition'],site=site))
    if not label.exists() or 'receiver' not in read(label):
        evidence = attribute(d,key,site,x['condition'],dict(pose=x['pose'],full=dict(flags=[],loss_split=x['loss_split'])))
        write(d/'baseline',evidence)
    evidence = read(label)
    path = d/'trials.json'
    result = read(path) if path.exists() else {}
    if '--redo' in modes:
        modes = [m for m in modes if m!='--redo']
        result = {k:v for k,v in result.items() if k not in modes}
    with ProcessPoolExecutor(workers) as pool:
        futures = [pool.submit(verify,(d,key,evidence,m,site,x['condition'])) for m in dict.fromkeys(modes) if m not in result]
        for f in as_completed(futures):
            r = f.result()
            result[r['mode']] = r
            save(path,result)
            print(r['mode'],r['status'],r.get('error',''),r.get('full',{}).get('metrics',{}).get('copper_W'),
                  r.get('full',{}).get('loss_split',{}).get('copper_W'),flush=True)


if __name__=='__main__':
    source,d = map(Path,sys.argv[1:3])
    _,stats = timed(lambda:run(source,d,sys.argv[3],sys.argv[5:] or MODES,int(sys.argv[4])))
    save(d/'last-time.json',stats)
