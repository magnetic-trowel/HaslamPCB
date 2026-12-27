# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Common-cap replay and actual KiCad winners, with separate screening ledger."""
from pathlib import Path
import sys
import json
import csv
import numpy as np
from haslam.stage.portfolio import Portfolio,valid,point,AXES
from haslam.stage.negotiate import frontier
from haslam.board.kicad_file import load
from report19d import read,HOSTS
from report19c import export,draw,plt,INK


def measured(folder):
    name=folder.name.split('-')[1]
    if name=='ep':
        data=json.loads((folder/'score.json').read_text())
        wall,user,system,rss=map(float,folder.with_suffix('.time').read_text().splitlines()[-1].split())
        data['cost']=dict(work=user+system,stages={'copper':dict(cpu_s=user+system,wall_s=wall,rss_KiB=rss)})
        spec=json.loads((folder/'add.json').read_text())
        data['added']={k:len(v) for k,v in spec.items()}
        if (folder/'fine.json').exists():
            data['fine']=json.loads((folder/'fine.json').read_text())
    else:
        data=read(folder)
    if (folder/'coupling.json').exists():
        data['coupling']=json.loads((folder/'coupling.json').read_text())
    if valid(data):
        h=folder.name.split('-')[0]
        b=load(folder/(h+'.kicad_pcb'))
        locks=json.loads((folder.parent/'input'/h/'out/locks.json').read_text())
        if name in ('e','ep'):
            locks.update(json.loads((folder.parent/(h+'-e0/clusters.json')).read_text()))
        fp={f.ref:f for f in b.footprints}
        for ref,(x,y,angle) in locks.items():
            f=fp[ref]
            if max(abs(f.x-x),abs(f.y-y),abs((f.rot-angle+180)%360-180))>1e-5:
                data['rejected'].append(ref+' lock lost')
        if valid(data) and not valid(data['fine']):
            raise ValueError('missing independent verification '+str(folder))
    return data


def replay(rows,arm,limit,cpu=False):
    portfolio=Portfolio(limit)
    for k in ([arm,'ep'] if arm=='e' else [arm]):
        if k not in rows:
            break
        r=rows[k]
        cost=r['cost']
        work=sum(s['cpu_s'] for s in cost['stages'].values()) if cpu else cost['work']
        if not portfolio.admit(k,r,work):
            break
    # Identical optional rigid recovery for all three algorithms. Charge
    # the trial separately to each policy that actually needs the retry.
    if not portfolio.accepted and 'r' in rows and portfolio.used<limit:
        r=rows['r']
        cost=r['cost']
        work=sum(s['cpu_s'] for s in cost['stages'].values()) if cpu else cost['work']
        portfolio.admit('r',r,work)
    result=portfolio.summary()
    result['fine']=[point(k,rows[k]['fine']) for k in portfolio.accepted]
    return result


def plot(picks,out,seed):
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
        stage=dict(c='M19c',d='M19d',e='M19e',ep='M19e',r='Rigid retry')[arm]
        ax.set_title(f'{label}    /    {stage}     •     {row["total_W"]*1000:.1f} mW copper',
                     loc='left',color=INK,fontsize=14,weight='bold',pad=10)
        bx.set_title(f'Peak {row["peak_C"]:.1f} °C    /    MCU ground {row["ground_V"]*1e6:.1f} µV RMS',
                     loc='left',color=INK,fontsize=13,pad=10)
    fig.text(.035,.959,f'HaslamPCB    /    Verified copper-loss winners     •     Seed {seed}',size=19,color=INK,weight='bold')
    fig.text(.035,.931,'J1 supply    /    J2 solenoid    /    J3 and J4 auxiliary outputs    /    U9 MCU      •      All outputs on',color=INK,fontsize=12)
    fig.text(.035,.019,'Orange front copper, blue back copper, gold pads and approximate bodies.     •     Estimated top surface at 25 °C ambient. Scales vary.',color=INK,fontsize=12)
    fig.savefig(out,dpi=145)
    plt.close(fig)


def report(root,out,seeds=('307','541')):
    out.mkdir(exist_ok=True,parents=True)
    data={}
    for seed in seeds:
        dest=out/seed
        dest.mkdir(exist_ok=True)
        picks=[]
        extended=[]
        for h in HOSTS:
            folder=root/seed
            rows={}
            for arm in ('c','d','e','ep'):
                f=folder/(h+'-'+arm)
                if arm=='ep' and not (f/'score.json').exists():
                    continue
                rows[arm]=measured(f)
            curves={str(cap):{k:replay(rows,k,cap) for k in 'cde'} for cap in (180,240,300,360)}
            if (folder/(h+'-r')/'score.json').exists():
                rows['r']=measured(folder/(h+'-r'))
            curves['540']={k:replay(rows,k,540) for k in 'cde'}
            cpu={str(cap):{k:replay({a:v for a,v in rows.items() if a!='r'},k,cap,True) for k in 'cde'} for cap in (240,360,480)}
            fine=[x for a in curves['300'].values() for x in a['fine']]
            coarse=[point(x['name'],rows[x['name']]) for x in fine]
            rec=data[seed+'/'+h]=dict(fixture=json.loads((folder/'input'/h/'out/locks.json').read_text()),
                                      rows=rows,work=curves,cpu=cpu,front=frontier(fine),
                                      coarse_front=frontier(coarse))
            print(seed,h,[(x['name'],round(x['vector'][0]*1000,2)) for x in fine],flush=True)
            extra={p['name']:p for v in curves['540'].values() for p in v['fine']}
            rec['supplemental_front']=frontier(list(extra.values()))
            if extra:
                key=min(extra,key=lambda k:extra[k]['vector'][0])
                rec['supplemental_winner']=key
                extended.append((folder/(h+'-'+key),h,key,rows[key]['fine']['solves'][0]))
                if key not in {p['name'] for p in rec['front']}:
                    export(folder/(h+'-'+key),Path('designs')/h,dest)
            if fine:
                k=min(fine,key=lambda x:x['vector'][0])['name']
                rec['winner']=k
                picks.append((folder/(h+'-'+k),h,k,rows[k]['fine']['solves'][0]))
                for p in rec['front']:
                    export(folder/(h+'-'+p['name']),Path('designs')/h,dest)
        plot(picks,out/('winners-'+seed+'.png'),seed)
        plot(extended,out/('extended-'+seed+'.png'),seed+' with recovery')
    (out/'routed.json').write_text(json.dumps(data,indent=1))
    with (out/'routed.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['case','arm','cumulative_work','eligible','passed',*AXES])
        for key,r in data.items():
            for v in r['work']['300'].values():
                for e in v['events']:
                    vals=next((x['vector'] for x in v['fine'] if x['name']==e['name']),['']*4)
                    w.writerow([key,e['name'],e['end'],e['eligible'],e['passed'],*vals])


if __name__=='__main__':
    report(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:] or ('307','541'))
