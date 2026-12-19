# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent time histories, direction checks and winners of extended searches."""
from collections import Counter
from pathlib import Path
import sys
from zipfile import ZipFile,ZIP_DEFLATED
from audit14b import brute
from joint16 import read,save,require,file_hash
from render16e import panel,load


def summarize(d):
    source = d.parent/d.name[5:].rsplit('-',1)[0]
    j = read(d/'joint.json')
    axes = j['axes']
    records = j['records']
    online,fine,entries,roots = {},{},{},{}
    work,errors,signs = Counter(),Counter(),Counter()
    timeline = []
    depth = {}
    for k,v in records.items():
        folder = source if k in j['seeds'] else d
        c = read(folder/(k+'.control'))
        require('fine' in c and (not c['flags'])==(v['status']=='verified'),'control disagreement')
        if c['flags']:
            continue
        roots[k] = folder
        fine[k] = c['fine']
        online[k] = v['metrics']
        depth[k] = 0
        if folder==d:
            work['cases'] += c['cases']
            errors['spice'] = max(errors['spice'],c['spice']['transfer_error'])
            for a in axes:
                errors[a] = max(errors[a],abs(fine[k][a]-online[k][a]))
    def best(keys,a):
        return min(keys,key=lambda k:fine[k][a])
    active = list(j['seeds'])
    def snapshot(s):
        timeline.append(dict(s=s,**{a:fine[best(active,a)][a] for a in ('loss_W','max_C','noise_V')}))
    snapshot(0)
    for row in j['log']:
        k,p = row['id'],row['parent']
        work.update(row['work'])
        work['multi'] += int(len(row['parts'])>=2)
        if k not in fine:
            continue
        depth[k] = depth[p]+1
        active.append(k)
        snapshot(row['seconds'])
        for a,key in [('noise_V','noise_V'),('loss_W','weighted_squares')]:
            delta = fine[k][a]-fine[p][a]
            if delta:
                signs[a+'_n'] += 1
                signs[a+'_estimate'] += int(delta*row['prediction'][key]>0)
                signs[a+'_screen'] += int(delta*(online[k][a]-online[p][a])>0)
    def frontier(table):
        return brute({k:[(-1 if a in ('headroom_A','phase_deg') else 1)*v[a] for a in axes]
                      for k,v in table.items()},len(axes))
    ref = frontier(fine)
    from adaptive16g import radii
    from audit16j import boxes
    from extend16m import publish
    breeding = j.get('breeding',j['front'])
    require(sorted(breeding)==frontier(online),'online dominance mismatch')
    published = publish(records,axes)
    vectors = {k:[(-1 if a in ('headroom_A','phase_deg') else 1)*v[a] for a in axes]
               for k,v in online.items()}
    require(set(published)==boxes(vectors,radii(records,vectors,axes)),'interval mismatch')
    for a in ('loss_W','max_C','noise_V'):
        k = best(active,a)
        entries[a] = dict(folder=roots[k].name,key=k,metrics=fine[k],depth=depth[k])
    return dict(steps=len(j['log']),max_depth=max(depth.values()),max_parts=max(
                (len(x['parts']) for x in j['log']),default=0),attempts=j['attempts'],seconds=j['seconds'],
                seed=j['seed'],iterations=j['iterations'],work=work,signs=signs,errors=errors,
                rejected=j['rejected'],timeline=timeline,winners=entries,front=ref,
                kept=len(set(ref).intersection(published)),online=published,
                point_kept=len(set(ref).intersection(breeding)))


def render(root,results):
    with ZipFile(root/'extended.zip','w',ZIP_DEFLATED) as z:
        saved = set()
        for a,label in [('loss_W','Efficiency'),('noise_V','Pickup'),('max_C','Thermal')]:
            rows = []
            for rail in ('boost','crossing'):
                choices = [r['winners'][a] for n,r in results.items() if n.startswith('long-m-'+rail+'-')]
                w = min(choices,key=lambda x:x['metrics'][a])
                d = root/w['folder']
                k = w['key']
                rec = read(d/(k+'.json'))
                v = w['metrics']
                layout = rec['layout']
                route = read(d/(layout+'.route'))
                name = k+'.kicad_pcb'
                sha = read(d/(k+'.control'))['sha']
                require(file_hash(d/name)==sha,'stale board')
                rows.append((d,dict(id=k,layout=layout,board=name,sha=sha,
                     controller=rec['model']['card']['mpn'],stack=route['stack'],min_efficiency=v['efficiency'],
                     vias=len(load(d/name).vias),display=d.name.split('-')[-1]+'   %.4g mV'%(1000*v['noise_V']),**v)))
                if (d,k) not in saved:
                    for suffix in ('.kicad_pcb','.control','.json','.cold'):
                        z.write(d/(k+suffix),d.name+'/'+k+suffix)
                    for suffix in ('.refined','.challenge'):
                        path = d/(k+suffix)
                        if path.exists():
                            z.write(path,d.name+'/'+path.name)
                    saved.add((d,k))
            panel(rows,label,root/('extended-'+label.lower()+'.png'),revision='M16m extended')
        z.write(root/'extended.json','extended.json')


if __name__=='__main__':
    root = Path(sys.argv[1])
    results = {d.name:summarize(d) for d in sorted(root.glob('long-m-*-*'))}
    from concurrent.futures import ProcessPoolExecutor
    from check16f2 import challenge
    with ProcessPoolExecutor(3) as pool:
        jobs = {}
        for n,r in results.items():
            w = r['winners']['loss_W']
            d,k = root/w['folder'],w['key']
            source = root/n[5:].rsplit('-',1)[0]
            parent = read(root/n/'joint.json')['log'][0]['parent']
            w['initial_power'] = read(source/(parent+'.challenge'))
            path = d/(k+'.challenge')
            if not path.exists():
                jobs[n] = pool.submit(challenge,d,k,filename=path.name)
        for job in jobs.values():
            job.result()
        for r in results.values():
            w = r['winners']['loss_W']
            w['power'] = read(root/w['folder']/(w['key']+'.challenge'))
    from compare16j import refine
    for rail in ('boost','crossing'):
        choices = [r['winners']['noise_V'] for n,r in results.items() if n.startswith('long-m-'+rail+'-')]
        w = min(choices,key=lambda x:x['metrics']['noise_V'])
        d,k = root/w['folder'],w['key']
        path = d/(k+'.refined')
        if not path.exists() or not (d/(k+'.challenge')).exists():
            refine((d,k),adaptive=True,tolerances=True)
        w.update(refined=read(path),power=read(d/(k+'.challenge')))
    save(root/'extended.json',results)
    render(root,results)
