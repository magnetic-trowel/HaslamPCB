# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Count all attempts, compare identical hosts, and export independently verified designs."""
from pathlib import Path
from multiprocessing import Pool
import json,sys
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from audit19g import primary,read,inspect,clean,selection,SEEDS,CAP
from report19f import compare,table
from report19c import export,plt,draw,INK


def timings(root):
    # Older router failures only had their CPU value on the console.
    costs={}
    for line in (root/'routes').read_text().splitlines():
        if 'unrouted' in line:
            costs[int(line.split(',')[0][1:])]=float(line.rsplit(',',1)[1].strip(' )'))
    return costs


def collect(root,folders,checks,limit):
    pairs=[]
    costs=timings(root)
    ledger=[]
    for d,audit in zip(folders,checks):
        h=read(d/'base/route.json')
        pair=read(d/'pair.json') if (d/'pair.json').exists() else {}
        if 'base' in audit and not pair:
            raise ValueError('unmeasured board '+str(d))
        if h.get('failed') and not (d/'rescue/retry.json').exists():
            raise ValueError('missing retry '+str(d))
        accepted=[]
        for arm in 'fg':
            r=pair.get(arm,{})
            charged=r.get('cpu',h.get('cpu',costs.get(h['index'])))
            which=arm
            if arm=='g' and h.get('failed'):
                which='rescue'
                charged+=read(d/'rescue/retry.json')['cpu']
            key=which if which in audit else 'base'
            if charged>limit and 'base' in audit and h['cpu']+r['shared']<=limit:
                key='base'
                charged=h['cpu']+r['shared']
            success=key in audit and charged<=limit
            row=dict(index=h['index'],family=h['family'],parent=h['parent'],seed=h['seed'],
                     arm=arm,work=charged,shape=h['bounds'],passed=success,stage=key if success else '',
                     positions=h['dims'],base_ok='base' in audit,folder=str((d/key).relative_to(root)),
                     original_failure=h.get('failed',h.get('errors')),**audit.get(key,{}),**{k:v for k,v in r.items() if k!='arm'})
            ledger.append(row)
            if success and key==arm:
                accepted.append(row)
        if len(accepted)==2:
            pairs.append(tuple(accepted))
    return ledger,pairs


def stats(rows,pairs):
    summary={}
    for a in 'fg':
        arm=[r for r in rows if r['arm']==a]
        summary[a]=dict(success=sum(r['passed'] for r in arm),n=len(arm),
                        repaired=sum(r['stage']=='rescue' for r in arm),
                        median_all=float(np.median([r['work'] for r in arm])))
    if not pairs:
        return summary
    summary['matched']=len(pairs)
    for k in ['cpu','field','check','design','dc','noise','peak']:
        a,b=np.array([[e[k],f[k]] for e,f in pairs]).T
        summary[k]=dict(f=float(np.median(a)),g=float(np.median(b)),better=int(sum(b<a)),
                        median_pct=float(np.median((b/a-1)*100)),max_f=float(max(a)),max_g=float(max(b)))
    summary['joint']=sum(g['noise']<f['noise'] and g['dc']<f['dc'] for f,g in pairs)
    return summary


def unique_ids(path):
    """Normalize earlier multi-pass v10 artifacts before portable export."""
    from elastic19f import UID,NAMESPACE_OID,uuid5
    original=path.read_text()
    taken=set()
    def replace(m):
        value=m[1]
        while value in taken:
            value=str(uuid5(NAMESPACE_OID,value+'-duplicate'))
        taken.add(value)
        return '(uuid "'+value+'")'
    result=UID.sub(replace,original)
    if original!=result:
        assert UID.sub('',original)==UID.sub('',result)
        path.write_text(result)


def report(root,out):
    folders=primary(root)
    with Pool(5) as pool:
        checks=pool.map(inspect,folders)
    out.mkdir(parents=True,exist_ok=True)
    rows,pairs=collect(root,folders,checks,CAP)
    fixtures={(r['parent'],json.dumps(r['positions'],sort_keys=True)) for r in rows}
    assert len(fixtures)==len(folders)
    table(out/'campaign.csv',rows)
    report=dict(unique_outlines=len(set(tuple(x['shape']) for x in rows)),overall=stats(rows,pairs),base=sum('base' in s for s in checks),
                matched_parents=len(set(f['parent'] for f,g in pairs)))
    families=[read(f) for f in sorted((root/'newhosts').glob('*/result.json'))]
    if families:
        table(out/'families.csv',families)
        report['fresh_placements']={h:sum(clean(d) for d in families if d['family']==h)
                                    for h in sorted({d['family'] for d in families})}
    for seed in SEEDS:
        report[str(seed)]=stats([r for r in rows if r['seed']==seed],[p for p in pairs if p[0]['seed']==seed])
    report['budgets']={str(limit):stats(*collect(root,folders,checks,limit)) for limit in [20,30,45,60]}
    refined,report['verification']=compare(root,pairs)
    assert {p.name for p in selection(root,True)}<={r['folder'].split('/')[0] for r in refined}
    for r in refined:
        r.update(read(root/r['folder']/'score.json')['checks'])
    table(out/'verified.csv',refined)
    report['verification'].update(work_error=max(r['work_error'] for r in refined),
                                reciprocity_V=max(r['reciprocity_V'] for r in refined))
    picks=[]
    report['winners']=[]
    for family in ['east','north','fork']:
        r=min((r for r in refined if r['family']==family),key=lambda d:d['total_W'])
        other=next(d for d in refined if d['index']==r['index'] and d['arm']!=r['arm'])
        report['winners'].append([r,other])
        picks.append((root/r['folder'],family,r['arm'],r))
    (out/'summary.json').write_text(json.dumps(report,indent=2))
    with ZipFile(out/'winners.zip','w',ZIP_DEFLATED) as bundle:
        for folder,h,arm,r in picks:
            target=out/h
            target.mkdir(exist_ok=True)
            unique_ids(folder/(h+'.kicad_pcb'))
            export(folder,Path('designs')/h,target)
            with ZipFile(target/(folder.name+'.zip')) as package:
                for member in package.namelist():
                    bundle.writestr(h+'/'+member,package.read(member))
    plot(picks,out/'winners.png')


def plot(picks,out):
    if not picks:
        return
    fig,axes=plt.subplots(len(picks),2,figsize=(16,5*len(picks)+1.5),squeeze=False)
    fig.subplots_adjust(left=.035,right=.955,top=.895,bottom=.055,wspace=.14,hspace=.33)
    for (ax,bx),(folder,h,arm,row) in zip(axes,picks):
        draw(ax,folder,dict(host=h),ground_alpha=.085,signal_alpha=.82)
        a=np.load(folder/'heat.npz')
        x,y=a['points'].T
        mesh=bx.tripcolor(x,y,a['faces'],a['temperature'][0],shading='gouraud',cmap='inferno')
        bx.set_aspect('equal')
        bx.set_xlim(ax.get_xlim())
        bx.set_ylim(ax.get_ylim())
        bx.axis('off')
        fig.colorbar(mesh,ax=bx,fraction=.032,pad=.025,label='°C')
        label=dict(east='Right edge',north='Top edge',fork='Split sides')[h]
        stage=dict(c='M19c',d='M19d',e='M19e',f='M19f',g='M19g',h='M19h',r='Rigid retry')[arm]
        ax.set_title(f'{label}    /    {stage}   #{row["index"]}     •     {row["total_W"]*1000:.1f} mW copper',
                     loc='left',color=INK,fontsize=14,weight='bold',pad=10)
        bx.set_title(f'Peak {row["peak_C"]:.1f} °C    /    MCU ground {row["ground_V"]*1e6:.1f} µV RMS',
                     loc='left',color=INK,fontsize=13,pad=10)
    fig.text(.035,.959,f'HaslamPCB    /    Lowest copper loss among refined hosts',size=19,color=INK,weight='bold')
    fig.text(.035,.931,'J1 supply    /    J2 solenoid    /    J3 and J4 auxiliary outputs    /    U9 MCU      •      All outputs on',color=INK,fontsize=12)
    fig.text(.035,.019,'Orange front, blue back, gold components. Ground pours shown faintly.     •     Estimated top surface at 25 °C ambient. Scales vary.',color=INK,fontsize=12)
    fig.savefig(out,dpi=145)
    fig.savefig(out.with_name('preview.png'),dpi=50)
    plt.close(fig)



if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
