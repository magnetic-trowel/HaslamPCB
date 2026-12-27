# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later


"""Matched path-style replay. Exclude these counterfactuals from the timed frontier."""
from pathlib import Path
import sys
from collections import Counter
from shapely.errors import GEOSException
from subprocess import SubprocessError
from evolve16d import refine
from joint16 import read,save,metrics,diagnostics,require
from recover16e import checked
from broad15b import simulate
from surface16k import network_pair
from interference16j import pickup,score


def replay(d,k,out):
    x = read(d/(k+'.json'))
    r = read(d/(x['layout']+'.route'))
    m = x['model']
    p = r['parent']
    parent = dict(read(d/(p+'.route')),model=m,intent=r['intent'],relax=7,stalls=r.get('stalls',0))
    data = dict(arm=d.name,id=k,parent=p)
    source = d/(p+'.kicad_pcb')
    try:
        for grade in (False,True):
            path = out/(d.name+'-'+k+('-graded' if grade else '-sharp')+'.kicad_pcb')
            g = refine(path,source,dict(parent,path_grade=grade),m,'paths',r['seed'],
                       r['intent'].get('heat',[]),(),r['width'])
            if not grade:
                require(g['copper']==r['copper'],'sharp replay mismatch')
                continue
            if g['copper']==r['copper']:
                return dict(data,status='identical')
            f = checked(path,m,density=True)
            rows = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
            extra,_ = score(m,rows,network_pair(path,.24)[1],pickup(path,f),256)
            data.update(graded=dict(metrics(rows),**extra),flags=diagnostics(m,rows,refinement=2)['flags'])
    except (ValueError,ArithmeticError,MemoryError,GEOSException,SubprocessError) as exc:
        return dict(data,status='unresolved',reason=str(exc)[:95] if not isinstance(exc,SubprocessError) else 'DRC')
    return dict(data,status='paired')


def run(root):
    out = root/'tapers'
    out.mkdir(exist_ok=True)
    report = []
    for rail in ('boost','crossing'):
        d = root/('k-'+rail)
        ledger = read(d/'ledger.json')
        done = set()
        for k,x in sorted(read(d/'joint.json')['records'].items()):
            n = x['layout']
            if n in done or (ledger[n].get('mutation') or {}).get('method')!='paths':
                continue
            if x['model']!=read(d/(n+'.route'))['model'] or x['status']!='verified':
                continue
            done.add(n)
            path = out/(d.name+'-'+k+'.result')
            if not path.exists():
                save(path,replay(d,k,out))
            a = read(path)
            if (d/(k+'.control')).exists():
                a.update(sharp=read(d/(k+'.control'))['fine'])
            print(d.name,k,a['status'],a.get('reason',''),flush=True)
            report.append(a)
    save(root/'tapers.json',report)
    print(Counter(a['status'] for a in report))


if __name__=='__main__':
    run(Path(sys.argv[1]))
