# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export unique Pareto leaders, independently verify the released geometry."""
import sys,json,shutil
from pathlib import Path
from audit19k import transfer
from reference19m import project
from results19l import clear
from results19m import load as study_rows,summary,sample,pairs,selected,compare,np,HOSTS,BUDGETS,stratified
from results19k import read,ROOT,R,Pool
from audit19j import extract
from report19j import render
from trial19f import drc,filled,copy_host
from elastic19f import BLOCK,UID,strip_blocks


def release(job):
    from report19c import export
    r,out=job
    p=R/str(r['seed'])/r['arm']/str(r['pick'])
    folder=ROOT/({'overlay':'extra-','contacts':'contacts-'}.get(r['arm'],'solar-')+str(r['seed']))
    pcb=copy_host(p,folder)
    shutil.copy(p/pcb.name,pcb)
    if any(drc(pcb).values()):
        raise ValueError('pre-prune DRC')
    unused={item['uuid'] for v in read(folder/'drc.json')['violations'] if v['type']=='via_dangling' for item in v['items']}
    clean=BLOCK.sub(lambda m:'' if m[1]=='via' and UID.search(m[0])[1] in unused else m[0],
                    strip_blocks(pcb.read_text()))
    pcb.write_text(clean)
    if any(drc(pcb).values()):
        raise ValueError('post-prune DRC')
    metal=filled(pcb)
    final=extract(pcb,.3,metal)
    final['mutual'],final['modes']=transfer(pcb,metal,.3)
    if 'before' in r and np.any(np.asarray(final['kelvin_mv'])>np.asarray(r['before']['kelvin_mv'])+1e-5):
        raise ValueError('post-prune Kelvin offset')
    if not clear(pcb):
        raise ValueError('post-prune antenna')
    final.update(loop=project(pcb,.45,.65),pruned=len(unused))
    result=dict(**r,final=final,qualification='Simulation only. Do not fabricate or connect a battery.')
    (folder/'score.json').write_text(json.dumps(result))
    export(folder,Path('designs/sun'),out)
    render(folder,result,out)
    return r['seed'],final['watts'],final['loop']['pickup']


def contrast(pair,out):
    """Matched host. Preserve the timed selections, including their sensing limitations."""
    from report19c import draw
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(20,7.85),facecolor='#f3f5f6')
    for ax,r in zip(axes,pair):
        seed,m=r['seed'],r['arm']
        p=R/str(seed)/m/str(r['pick'])
        folder=ROOT/f'compare-{seed}-{m}'
        pcb=copy_host(p,folder)
        shutil.copy(p/pcb.name,pcb)
        if any(drc(pcb).values()):
            raise ValueError('comparison failed parity')
        draw(ax,folder,dict(host='sun'),inner=True)

        a=read(p/'fine.json')
        ax.set_title(f"M19{m}    /    {a['watts']:.3f} W    /    {r['loop']['pickup']:.1f} µV feedback pickup",
                     loc='left',fontsize=16,pad=10)
    fig.tight_layout(pad=1.)
    fig.savefig(out/f'compare-{seed}.png',dpi=122,bbox_inches='tight')
    plt.close(fig)



def winners(pts):
    best={k:min((b for a,b in pts),key=lambda r:r['fine'][k]) for k in ('watts','peak','rise')}
    best['pickup']=min((b for a,b in pts),key=lambda r:r['loop']['pickup'])
    both=[(a,b) for a,b in pts if b['fine']['watts']<a['fine']['watts'] and b['loop']['pickup']<a['loop']['pickup']]
    if both:
        best['paired']=min((b for a,b in both),key=lambda r:r['fine']['watts'])
    return best


def bynet(pts):
    def agg(rows):
        nets=rows[0]['verified']['loss']
        values=np.array([[np.mean(r['verified']['loss'][n]) for n in nets] for r in rows])
        return dict(means=dict(zip(nets,values.mean(0))),median_max=np.median(values.max(1)),
                    max_mean=values.max(1).mean(),over50=int((values>.05).sum()))
    return [agg(list(rows)) for rows in zip(*pts)]


def main(out,*,reuse=False):
    study=study_rows()
    table=summary(study)
    pts=sample(study)
    if not all('loop' in r and 'fine' in r for pair in pts for r in pair):
        raise ValueError('refine all shortlisted points')
    table['refinement']=compare(pts,'fine')
    table['stratified']=compare(stratified(study),'fine')
    table['nets']=bynet(pairs(selected(study,24)))
    common=set.intersection(*[set(q) for cap in BUDGETS for q in selected(study,cap).values()])
    table['same_hosts']={cap:compare([p for p in pairs(selected(study,cap)) if p[0]['seed'] in common]) for cap in BUDGETS}
    best=winners(pts)
    leaders={k:b['seed'] for k,b in best.items()}
    print(leaders,flush=True)
    out.mkdir(parents=True,exist_ok=True)
    (out/'summary.json').write_text(json.dumps(dict(summary=table,winners=leaders),indent=2))
    (out/'observations.json').write_text(json.dumps(study))
    with Pool(5) as pool:
        jobs=[]
        for r in {b['seed']:b for b in best.values()}.values():
            stem='solar-'+str(r['seed'])
            if reuse and all((out/(stem+suffix)).exists() for suffix in ('.json','.zip','.png')):
                old=read(out/(stem+'.json'))
                if old['pick']==r['pick'] and old['verified']==r['verified']:
                    continue
            jobs.append((r,out))
        for x in pool.imap_unordered(release,jobs):
            print(x,flush=True)
    contrast(next(p for p in pts if p[0]['seed']==leaders.get('paired',leaders['watts'])),out)


def heat_view(folder,out):
    """Moving 2 mm square copper power and integrated losses by net."""
    from trial19f import load
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import PowerNorm
    pcb=folder/'sun.kicad_pcb'
    details={}
    f=extract(pcb,.3,filled(pcb),diagnostics=details)
    b=load(pcb)
    fig,(ax,bar)=plt.subplots(1,2,figsize=(15.5,7),gridspec_kw={'width_ratios':[3.3,1.]})
    fig.subplots_adjust(left=.025,right=.95,wspace=.26,top=.86,bottom=.13)
    view=ax.imshow(1000*details['window'].T,extent=(0,112,82,0),norm=PowerNorm(.5),cmap='inferno')
    ax.axis('off')
    for component in b.footprints:
        if component.ref[0] in 'QUFLJD' or component.ref in ('R1','R2'):
            x,y=np.mean([[pad.x,pad.y] for pad in component.pads],axis=0)
            ax.text(x,y,component.ref,fontsize=8,ha='center',va='center',color='white',
                    bbox=dict(boxstyle='round,pad=.17',fc='#111421',alpha=.75,ec='none'))
    fig.colorbar(view,ax=ax,pad=.03,shrink=.94,label='Copper power in a 2 × 2 mm window (mW)')
    ranked=sorted([(np.mean(v)*1000,k) for k,v in f['loss'].items()],reverse=True)
    values,names=zip(*ranked)
    bars=bar.barh(names,values,color=['#cc542e' if i<3 else '#3d657c' for i in range(len(names))])
    bar.invert_yaxis()
    bar.bar_label(bars,fmt='%.1f',padding=5)
    bar.set_xlim(0,max(values)*1.28)
    bar.spines[:].set_visible(False)
    bar.tick_params(axis='both',length=0)
    bar.xaxis.set_visible(False)
    fig.text(.034,.927,f'{folder.name}    /    {1000*f["watts"]:.1f} mW forward copper loss',fontsize=17,weight='bold')
    fig.text(.727,.927,'Loss per net (mW)',fontsize=14,weight='bold')
    fig.text(.034,.055,'Four equally weighted operating states   •   All routed layers   •   Excludes the ground plane and component losses',fontsize=11)
    fig.savefig(out/(folder.name+'-loss.png'),dpi=130)
    plt.close(fig)


def finish(out):
    """Always consider both families, even when no overlay survived."""
    from parallel19m import extend_best
    from contacts19m import run
    path=out/'coverage.json'
    leader=read(out/'summary.json')['winners']['watts']
    record=dict(seed=leader,scope='Forward loss leader after timed search',parent=f'solar-{leader}',
                required=['parallel_copper','terminal_arrays'],completed={},complete=False)
    def save():
        path.write_text(json.dumps(record,indent=2))
    save()
    stages=record['completed']
    stages['parallel_copper']=extend_best(out)
    save()
    stages['terminal_arrays']=run(out,overlay=stages['parallel_copper']['exported'])
    for name in record['required']:
        result=stages.get(name)
        if not result or not result['attempts']:
            raise RuntimeError(f'Missing finalist evaluation {name}')
    record['complete']=True
    save()


if __name__=='__main__':
    out=Path(sys.argv[1])
    main(out,reuse='--resume' in sys.argv)
    best=read(out/'summary.json')['winners']['watts']
    heat_view(ROOT/f'solar-{best}',out)
    finish(out)
