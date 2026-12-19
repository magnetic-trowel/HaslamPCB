# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rebuild rejected support-part moves after the search, outside the archive."""
from pathlib import Path
from subprocess import SubprocessError
import sys
from evolve16d import refine
from joint16 import read,save,metrics,diagnostics,file_hash,require
from recover16e import checked
from broad15b import simulate
from field16l import adaptive_pair
from interference16j import pickup,score


def replay(d,n,out):
    r = read(d/(n+'.route'))
    p = r['parent']
    m = r['model']
    record = dict(layout=n,parent=p,rail=d.name)
    try:
        if (r.get('mutation') or {}).get('method')=='tighten':
            path = d/(n+'.kicad_pcb')
            require(file_hash(path)==r['sha'],'stale route')
            g = r
        else:
            b = dict(read(d/(p+'.route')),model=m,intent=r['intent'],target=r.get('target',0),
                     stalls=r.get('stalls',0),relax=8)
            path = out/(d.name+'-'+n+'.kicad_pcb')
            g = refine(path,d/(p+'.kicad_pcb'),b,m,'tighten',r['seed'],r['intent']['heat'],(),r['width'])
        record.update(mutation=g['mutation'],prediction=g['prediction'])
        f = checked(path,m,density=True)
        rows = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
        extra,_ = score(m,rows,adaptive_pair(path,.24,single=True,backend='reverse'),pickup(path,f),256)
        record.update(fine=dict(metrics(rows),**extra),flags=diagnostics(m,rows,refinement=2)['flags'])
    except (ArithmeticError,ValueError,MemoryError,SubprocessError) as exc:
        record['error'] = str(exc)[:100] if not isinstance(exc,SubprocessError) else 'DRC invocation'
    return record


def run(root):
    out = root/'reconnected'
    out.mkdir(exist_ok=True)
    reports = []
    for rail in ('boost','crossing'):
        d = root/('l-'+rail)
        records = read(d/'joint.json')['records']
        for n,x in read(d/'ledger.json').items():
            if x['strategy']!='tighten' or not x.get('parent'):
                continue
            if x['status']=='extracted' and (x.get('mutation') or {}).get('method')=='tighten':
                continue
            target = out/(d.name+'-'+n+'.result')
            if not target.exists():
                save(target,replay(d,n,out))
            a = read(target)
            if 'fine' in a:
                m = read(d/(n+'.route'))['model']
                for k,r in records.items():
                    if r['layout']==x['parent'] and r['model']==m and (d/(k+'.control')).exists():
                        parent = read(d/(k+'.control'))['fine']
                        a.update(delta={axis:a['fine'][axis]-parent[axis] for axis in
                                        ('loss_W','noise_V','max_C','ripple_V')})
            print(n,a.get('error','solved'),a.get('flags'),flush=True)
            reports.append(a)
    save(root/'support.json',reports)


if __name__=='__main__':
    run(Path(sys.argv[1]))
