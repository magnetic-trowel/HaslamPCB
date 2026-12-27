# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Rank matched screens against re-extracted sheet loss, then gate exports."""
import sys,os,json
from pathlib import Path
import numpy as np
from audit19i import ROOT,check
from trial19i import front
from multiprocessing import Pool


def read(p):
    return json.loads(p.read_text())


def collect():
    rows=[]
    for seed in range(26100,26316):
        folders=[ROOT/str(seed)/m for m in 'ghi']
        if not all((p/'0.6.json').exists() for p in folders):
            continue
        for p in folders:
            r=read(p/'score.json')
            r['metric']=r['values'][r['pick']]
            r['sheet']=read(p/'0.6.json')['watts']
            rows.append(r)
    return rows


def candidates(rows):
    selected=[]
    for method in 'ghi':
        group=[x for x in rows if x['method']==method]
        for fn in [lambda x:x['sheet'],lambda x:x['metric'][1],lambda x:x['metric'][2]]:
            selected.append(min(group,key=fn))
    return selected


def summary(rows):
    s=np.array([r['metric'] for r in rows]).reshape((-1,3,3))
    v=s.copy()
    v[:,:,0]=np.array([r['sheet'] for r in rows]).reshape((-1,3))
    diff=np.abs(s[:,:,0]/v[:,:,0]-1)
    stats=dict(hosts=len(s),median_error=np.median(diff),max_error=diff.max())
    for j,m in enumerate('ghi'):
        group=rows[j::3]
        attempts=[a for r in group for a in r['moves']]
        stats[m]=dict(mean=v[:,j,0].mean(),median=np.median(v[:,j,0]),best=v[:,j,0].min(),
                      heat=np.median(v[:,j,1]),coupling=np.median(v[:,j,2]),cpu=np.mean([r['elapsed'] for r in group]),
                      rss=max(r['rss'] for r in group)/1024,added=sum(len(r['values'])-1 for r in group),
                      picks=sum(r['pick']>0 for r in group),attempts=len(attempts),
                      incremental=sum(bool(a.get('reused')) for a in attempts),
                      moves=sum(bool(a.get('moved')) and 'id' in a for a in attempts),
                      routing=sum(a.get('routing',0) for a in attempts),
                      field=sum(a.get('field',0) for a in attempts),placement=sum(a.get('placement',0) for a in attempts))
    for j,m in enumerate('gh'):
        d=v[:,j,0]-v[:,2,0]
        stats['vs_'+m]=dict(win=int(sum(d>1e-8)),tie=int(sum(abs(d)<=1e-8)),lose=int(sum(d< -1e-8)),
                            saving=1-v[:,2,0].sum()/v[:,j,0].sum(),
                            seeds=[float(d[k::3].mean()) for k in range(3)])
    count=agree=den=kept=0
    for a,b in zip(s,v):
        den+=len(front(b))
        kept+=len(set(front(a))&set(front(b)))
        for i,j in [(0,1),(0,2),(1,2)]:
            if abs(b[i,0]-b[j,0])>1e-8:
                count+=1
                agree+=int((a[i,0]-a[j,0])*(b[i,0]-b[j,0])>0)
    stats.update(comparisons=count,agree=agree,reference=den,kept=kept)
    return stats


def package(rows,dest):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import shapely as sh
    from report19c import draw,export,paint,DARK
    import shutil
    from gate19i import eligible
    selected=candidates([r for r in rows if eligible(ROOT/str(r["seed"])/r["method"])])
    out=Path(dest)
    out.mkdir(exist_ok=True,parents=True)
    (out/'comparison.json').write_text(json.dumps(dict(summary=summary(rows),runs=rows),indent=1))
    fig,axes=plt.subplots(3,1,figsize=(13,29),facecolor='#f5f4f1')
    labels=['Lowest path loss','Lowest thermal screen','Lowest coupling screen']
    for ax,r,label,slug in zip(axes,selected[6:9],labels,['loss','spread','coupling']):
        p=ROOT/str(r['seed'])/r['method']
        folder=ROOT/('winner-'+slug)
        folder.mkdir(exist_ok=True)
        for name in ('sun.kicad_pcb','sun.kicad_pro','sun.kicad_dru','fp-lib-table'):
            shutil.copy(p/name,folder)
        # Generated escape barrels can become redundant if the router exits
        # on the top. Only prune KiCad-identified one-layer barrels.
        from elastic19f import BLOCK,UID,strip_blocks
        from trial19f import drc
        from audit19i import independent
        board=folder/'sun.kicad_pcb'
        if any(drc(board).values()):
            raise ValueError('pre-prune DRC failed')
        warnings=read(folder/'drc.json')['violations']
        unused={item['uuid'] for v in warnings if v['type']=='via_dangling' for item in v['items']}
        clean=BLOCK.sub(lambda m:'' if m[1]=='via' and UID.search(m[0])[1] in unused else m[0],
                        strip_blocks(board.read_text()))
        board.write_text(clean)
        if any(drc(board).values()):
            raise ValueError('post-prune DRC failed')
        refined=read(p/'refined.json')
        refined['pruned']=len(unused)
        refined['watts']=independent(board,.3)['watts']
        (folder/'score.json').write_text(json.dumps(dict(**r,refined=refined,qualification='Simulation only. Do not fabricate or connect a battery.')))
        export(folder,Path('designs/sun'),out)
        b=draw(ax,folder,dict(host='sun'))
        for t in b.tracks:
            if t.layer=='In2.Cu':
                paint(ax,sh.LineString([t.start,t.end]).buffer(t.width/2),'#a5b3ff',.45)
        ax.set_title(f"{label}    /    {r['seed']}    /    {refined['watts']:.3f} W mean path loss",loc='left',fontsize=17,pad=12)
        ax.figure.savefig(out/(slug+'.png'),dpi=130,bbox_inches=ax.get_window_extent().transformed(fig.dpi_scale_trans.inverted()).expanded(1.01,1.015))
    fig.tight_layout(pad=2)
    fig.savefig(out/'winners.png',dpi=135)
    plt.close(fig)


if __name__=='__main__':
    rows=collect()
    print(json.dumps(summary(rows)),flush=True)
    picks=candidates(rows)
    print([(r['method'],r['seed'],round(r['sheet'],4)) for r in picks],flush=True)
    if sys.argv[1]=='audit':
        jobs=[(ROOT/str(r['seed'])/r['method'],kind) for r in picks for kind in ('check','0.3')]
        with Pool(5) as pool:
            for row in pool.imap_unordered(check,jobs):
                print(row,flush=True)
    elif sys.argv[1]=='package':
        package(rows,sys.argv[2])
