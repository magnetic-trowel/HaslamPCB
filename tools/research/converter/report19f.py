# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired comparisons and portable KiCad exports from the measured boards."""
import csv,json,sys
from pathlib import Path
import numpy as np
from audit19f import replay,read,finalists,CAP,SEEDS
from report19c import draw,export,plt,INK

AXES=['total_W','peak_C','ground_V','flyback_W']


def stats(rows,pairs):
    result={}
    for arm in 'ef':
        r=[x for x in rows if x['arm']==arm]
        result[arm]=dict(n=len(r),first=sum(x['first'] for x in r),accepted=sum(x['accepted'] for x in r),
                         peak_MiB=max(x['rss'] for x in r)/1024,
                         median={k:float(np.median([x[k] for x in r])) for k in
                                 ['placement','growth','drc','field','work','wall','zones','vias']})
    if pairs:
        a,b=np.array([[e['dc']*1e3,f['dc']*1e3] for e,f in pairs]).T
        result.update(n=len(a),wins=int(sum(a>b)),ties=int(sum(a==b)),
                      medians=[float(np.median(s)) for s in (a,b,100*(a-b)/a)],
                      sources=len(set(e['source'] for e,f in pairs)),
                      moved=sum(e['position']!=f['position'] for e,f in pairs))
    return result


def archive(a):
    return [i for i,x in enumerate(a) if not any(np.all(y<=x) and np.any(y<x) for y in a)]


def compare(root,pairs):
    results=[]
    keep=total=0
    for pair in pairs:
        files=[root/r['folder']/'score.json' for r in pair]
        if not all(p.exists() for p in files):
            continue
        records=[]
        for d,p in zip(pair,files):
            a,b=read(p)['solves']
            records.append(dict(index=d['index'],arm=d['arm'],family=d['family'],folder=d['folder'],
                                dc=d['dc'],fine_dc=sum(b['dc_W'].values()),
                                **{k:b[k] for k in AXES},**{'coarse_'+k:a[k] for k in AXES}))
        results.extend(records)
        early,late=[np.array([[r[prefix+k] for k in AXES] for r in records]) for prefix in ['coarse_','']]
        keep+=len(set(archive(early))&set(archive(late)))
        total+=len(archive(late))
    a=np.array([[r['coarse_'+k] for k in AXES] for r in results]).reshape(-1,2,4)
    b=np.array([[r[k] for k in AXES] for r in results]).reshape(-1,2,4)
    diff=np.diff(b,axis=1)[:,0]
    dc=np.array([r['dc'] for r in results])
    fine=np.array([r['fine_dc'] for r in results])
    return results,dict(n=len(a),preserved=keep,front=total,
                        median_dc_pct=float(np.median(abs(dc/fine-1))*100),
                        max_dc_pct=float(max(abs(dc/fine-1))*100),
                        correct_dc_order=int(sum(np.sign(dc[::2]-dc[1::2])==-np.sign(diff[:,0]))),
                        order=(np.sign(np.diff(a,axis=1)[:,0])==np.sign(diff)).sum(axis=0).tolist(),
                        wins=(diff<0).sum(axis=0).tolist(),max_error=np.max(abs(a-b),axis=(0,1)).tolist(),
                        median_change=np.median(diff,axis=0).tolist())


def table(path,records):
    keys=sorted(set().union(*(r.keys() for r in records)))
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=keys)
        writer.writeheader()
        for r in records:
            writer.writerow({k:json.dumps(x) if isinstance(x,(list,dict)) else x for k,x in r.items()})


def report(root,out):
    out.mkdir(exist_ok=True,parents=True)
    rows,pairs=replay(root,'run',check=True)
    repeated,reps=replay(root,'repeat',check=True)
    assert len(rows)==468 and len(repeated)==48
    assert len({tuple(e['bounds']) for e,f in pairs})==len(pairs)
    table(out/'primary.csv',rows)
    table(out/'repeat.csv',repeated)
    subset=[p for p in pairs if p[0]['index']<22]+reps
    buckets={i:[p for p in subset if p[0]['index']==i] for i in range(10,22)}
    full=[ps for ps in buckets.values() if len(ps)==3]
    summary={'overall':stats(rows,pairs),'repeated':stats(repeated,reps),
             'all_seeds':dict(complete=len(full),consistent=sum(
                 all(f['dc']<e['dc'] for e,f in ps) for ps in full))}
    if (root/'profile.json').exists():
        profile=read(root/'profile.json')
        summary['cache']={k:float(np.median([r[k] for r in profile])) for k in ['fresh','cached']}
        summary['cache']['max_abs']=max(r['max_abs'] for r in profile)
        table(out/'profile.csv',profile)
    summary['mean_savings_mW']={k:float(1000*np.mean([e['loss'][k]-f['loss'][k] for e,f in pairs]))
                                for k in pairs[0][0]['loss']}
    for key,values in [('seed',SEEDS),('family',['north','east','fork'])]:
        for v in values:
            summary[str(v)]=stats([r for r in rows if r[key]==v],[p for p in pairs if p[0][key]==v])
    summary['caps']={str(cap):stats(*replay(root,'run',cap)) for cap in [10,15,20,CAP,60]}
    refined,summary['checks']=compare(root,pairs)
    table(out/'refinement.csv',refined)
    assert finalists(pairs)<={r['index'] for r in refined}
    winners=[]
    for family in ['east','north','fork']:
        best=min((r for r in refined if r['family']==family),key=lambda r:r['total_W'])
        other=next(r for r in refined if r['index']==best['index'] and r['arm']!=best['arm'])
        winners.append((best,other))
    summary['winners']=winners
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    print(summary['overall'],summary['checks'],flush=True)
    picks=[]
    for r,other in winners:
        folder=root/r['folder']
        export(folder,Path('designs')/r['family'],out)
        picks.append((folder,r['family'],r['arm'],r))
    plot(picks,out/'winners.png')
    from zipfile import ZipFile,ZIP_DEFLATED
    with ZipFile(out/'winners.zip','w',ZIP_DEFLATED) as bundle:
        for folder,h,arm,r in picks:
            with ZipFile(out/(folder.name+'.zip')) as package:
                for member in package.namelist():
                    bundle.writestr(h+'/'+member,package.read(member))


def plot(picks,out):
    if not picks:
        return
    fig,axes=plt.subplots(len(picks),2,figsize=(16,5*len(picks)+1.5),squeeze=False)
    fig.subplots_adjust(left=.035,right=.955,top=.895,bottom=.055,wspace=.14,hspace=.33)
    for (ax,bx),(folder,h,arm,row) in zip(axes,picks):
        draw(ax,folder,dict(host=h))
        a=np.load(folder/'heat.npz')
        x,y=a['points'].T
        mesh=bx.tripcolor(x,y,a['faces'],a['temperature'][0],shading='gouraud',cmap='inferno')
        bx.set_aspect('equal')
        bx.set_xlim(ax.get_xlim())
        bx.set_ylim(ax.get_ylim())
        bx.axis('off')
        fig.colorbar(mesh,ax=bx,fraction=.032,pad=.025,label='°C')
        label=dict(east='Right edge',north='Top edge',fork='Split sides')[h]
        stage=dict(c='M19c',d='M19d',e='M19e',f='M19f',r='Rigid retry')[arm]
        ax.set_title(f'{label}    /    {stage}   #{row["index"]}     •     {row["total_W"]*1000:.1f} mW copper',
                     loc='left',color=INK,fontsize=14,weight='bold',pad=10)
        bx.set_title(f'Peak {row["peak_C"]:.1f} °C    /    MCU ground {row["ground_V"]*1e6:.1f} µV RMS',
                     loc='left',color=INK,fontsize=13,pad=10)
    fig.text(.035,.959,f'HaslamPCB    /    Lowest copper loss among refined hosts',size=19,color=INK,weight='bold')
    fig.text(.035,.931,'J1 supply    /    J2 solenoid    /    J3 and J4 auxiliary outputs    /    U9 MCU      •      All outputs on',color=INK,fontsize=12)
    fig.text(.035,.019,'Orange front copper, blue back copper, gold pads and approximate bodies.     •     Estimated top surface at 25 °C ambient. Scales vary.',color=INK,fontsize=12)
    fig.savefig(out,dpi=145)
    plt.close(fig)



if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
