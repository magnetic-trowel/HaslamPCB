# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Score matched hosts only. Keep alternatives, failures and CPU history auditable."""
from pathlib import Path
import json,sys
from multiprocessing import Pool
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from audit19h import CAP,jobs,choices,read,check,shortlist
from report19f import compare,table
from report19g import plot,export


def nondominated(rows):
    return [a for a in rows if not any(b['dc']<=a['dc'] and b['noise']<=a['noise'] and
             (b['dc']<a['dc'] or b['noise']<a['noise']) for b in rows)]


def collect(root,cap=CAP,rounds=2):
    rows,pairs,offers=[],[],[]
    for folder in jobs(root):
        info=read(folder/'base/route.json')
        stats=choices(folder,cap,rounds)
        pair=[]
        for arm,res in stats.items():
            common=dict(index=info['index'],seed=info['seed'],parent=info['parent'],family=info['family'],
                        bounds=info['bounds'],arm=arm,total=res['full'],charged=res['charged'])
            frontier=nondominated(res['candidates'])
            for opt in res['candidates']:
                offers.append(dict(common,**{k:v for k,v in opt.items() if k!='arm'},
                                   frontier=opt in frontier,selected=opt==res['best']))
            row=dict(common,success=bool(res['best']),count=len(res['candidates']),front=len(frontier))
            if res['best']:
                row.update(res['best'])
                pair.append(row)
            rows.append(row)
        if len(pair)==2:
            pairs.append(tuple(pair))
    return rows,pairs,offers


def stats(rows,pairs):
    out={}
    for a in 'gh':
        rr=[r for r in rows if r['arm']==a]
        out[a]=dict(n=len(rr),success=sum(r['success'] for r in rr),
                    median_spend=float(np.median([r['charged'] for r in rr])),
                    median_uncapped=float(np.median([r['total'] for r in rr])),
                    exhausted=sum(r['total']>r['charged'] for r in rr))
    out['pairs']=len(pairs)
    out['parents']=len({g['parent'] for g,h in pairs})
    out['same']=sum(g['folder']==h['folder'] for g,h in pairs)
    out['joint']=sum(g['dc']>h['dc'] and g['noise']>h['noise'] for g,h in pairs)
    if pairs:
        for k in ['dc','noise']:
            x,y=np.array([[g[k],h[k]] for g,h in pairs]).T
            out[k]=dict(g=float(np.median(x)),h=float(np.median(y)),wins=int(sum(y<x)),
                        ties=int(sum(y==x)),losses=int(sum(y>x)),
                        median_pct=float(np.median((y/x-1)*100)),aggregate_pct=float(100*(y.sum()/x.sum()-1)))
    return out


def steps(root):
    data=[]
    for folder in jobs(root):
        parent=read(folder/'g.json')
        prev=parent
        charged=parent['cpu']
        for n,r in enumerate(read(folder/'h.json')['trials'],1):
            data.append(dict(index=folder.name,step=n,prior=prev['dc'],cost_step=r['cpu']-charged,
                             improvement=prev['dc']-r['dc'] if 'dc' in r else None,**r))
            if 'dc' in r and r['dc']<prev['dc']:
                prev=r
            charged=r['cpu']
    return data


def describe(rows):
    ok=[x for x in rows if 'dc' in x]
    return dict(count=len(rows),routed=len(ok),win=sum(x['improvement']>0 for x in ok),
                stationary=sum(x.get('failed')=='stationary' for x in rows),
                edge=sum('copper_edge_clearance' in x.get('route_errors',[]) for x in rows),
                medians={k:float(np.median([x[k] for x in ok])) for k in
                         ['moved','max_mm','iterations','descent','routing','estimate','growth','check','cost_step']})


def report(root,out):
    out.mkdir(exist_ok=True,parents=True)
    rows,pairs,offers=collect(root)
    checks=sorted({(root/r['folder'].split('/')[0],r['folder']) for r in offers})
    with Pool(5) as pool:
        audited=dict(pool.map(check,checks))
    for r in offers+rows:
        if 'folder' in r:
            r['geometry']=audited[r['folder']]
    changes=steps(root)
    table(out/'campaign.csv',rows)
    table(out/'candidates.csv',offers)
    table(out/'steps.csv',changes)
    by_request={}
    for x in offers:
        by_request.setdefault((x['index'],x['arm']),[]).append(x)
    quiet_pairs=[tuple(min(by_request[(g['index'],arm)],key=lambda r:r['noise']) for arm in 'gh')
                 for g,h in pairs]
    summary=dict(overall=stats(rows,pairs),quiet=stats(rows,quiet_pairs),audited=len(checks),
                 outlines=len({tuple(x['bounds']) for x in rows}),
                 peak_MiB=max(x['rss'] for x in offers)/1024,
                 first=describe([x for x in changes if x['step']==1]),
                 second=describe([x for x in changes if x['step']==2]),
                 replays=sum((d/'carryover.json').exists() for d in jobs(root)))
    summary['both_available']=sum(any(x['dc']<g['dc'] and x['noise']<g['noise']
                                      for x in by_request[(g['index'],'h')]) for g,h in pairs)
    for s in sorted({r['seed'] for r in rows}):
        summary[str(s)]=stats([r for r in rows if r['seed']==s],[p for p in pairs if p[0]['seed']==s])
    for cap in [30,45,60,90,120]:
        summary['cap'+str(cap)]=stats(*collect(root,cap)[:2])
    summary['one_step']=stats(*collect(root,CAP,1)[:2])
    wanted={s for _,s in shortlist(root)}
    assert all((root/s/'score.json').exists() for s in wanted)
    tested=[p for p in pairs if all(r['folder'] in wanted for r in p)]
    refined,summary['refined']=compare(root,tested)
    distinct=[p for p in tested if p[0]['folder']!=p[1]['folder']]
    _,summary['different']=compare(root,distinct)
    for r in refined:
        r.update(read(root/r['folder']/'score.json')['checks'])
    table(out/'refined.csv',refined)
    summary['worst']={k:max(r[k] for r in refined) for k in ['work_error','reciprocity_V']}
    summary['winners']=[]
    picks=[]
    for family in ['east','north','fork']:
        best=min((r for r in refined if r['family']==family),key=lambda r:r['total_W'])
        other=next(r for r in refined if r['index']==best['index'] and r['arm']!=best['arm'])
        summary['winners'].append([best,other])
        picks.append((root/best['folder'],family,best['arm'],best))
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    with ZipFile(out/'winners.zip','w',ZIP_DEFLATED) as archive:
        for folder,h,arm,r in picks:
            target=out/h
            target.mkdir(exist_ok=True)
            export(folder,Path('designs')/h,target)
            with ZipFile(target/(folder.name+'.zip')) as files:
                for path in files.namelist():
                    archive.writestr(h+'/'+path,files.read(path))
    plot(picks,out/'winners.png')


if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
