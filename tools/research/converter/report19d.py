# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay both policies at identical charged work cutoffs. Plot real winning boards."""
import sys
from pathlib import Path
import json
import numpy as np
from report19c import draw, export, plt, INK
from haslam.stage.portfolio import Portfolio,valid,point
from haslam.stage.negotiate import frontier,compromise

HOSTS = ('east','north','fork')


def cost(folder):
    budget = next(json.loads(s.split(' ',1)[1]) for s in (folder/'joint.log').read_text().splitlines()
                  if s.startswith('[haslam.budget] '))
    stages={}
    for name,f in [('layout',folder/'time'),('fields',folder/'score.time'),
                   ('search',folder.with_name(folder.name+'0.time'))]:
        if name=='search' and folder.name.endswith('ordinary'):
            continue
        wall,user,system,rss=map(float,f.read_text().strip().splitlines()[-1].split())
        stages[name]=dict(wall_s=wall,cpu_s=user+system,rss_KiB=rss)
    return dict(work=budget['charged_s']+sum(s['cpu_s'] for k,s in stages.items() if k!='layout'),
                stages=stages)


def read(folder):
    row=json.loads((folder/'score.json').read_text())
    row['cost']=cost(folder)
    if valid(row):
        for key in ('fine','loop','coupling'):
            file=folder/(key+'.json')
            if file.exists():
                row[key]=json.loads(file.read_text())
    return row


def assess(rows,arm,budget,cpu=False):
    p=Portfolio(budget)
    for key in ['ordinary',arm,arm+'2',arm+'3']:
        if key not in rows:
            break
        r=rows[key]
        cost=sum(s['cpu_s'] for s in r['cost']['stages'].values()) if cpu else r['cost']['work']
        if not p.admit(key,r,cost):
            break
    result=p.summary()
    if not result['front']:
        return result
    refined=[point(k,rows[k]['fine']) for k in p.accepted if 'fine' in rows[k] and valid(rows[k]['fine'])]
    if len(refined)==len(p.accepted):
        keep=frontier(refined)
        result.update(refined=keep,best=min(keep,key=lambda v:v['vector'][0])['name'],
                      compromise=compromise(keep)['name'])
    return result


def gallery(picks,out,caption):
    fig,axes=plt.subplots(3,2,figsize=(16,16))
    fig.subplots_adjust(left=.035,right=.945,top=.9,bottom=.05,wspace=.15,hspace=.31)
    for (ax,bx),(folder,host,arm,r) in zip(axes,picks):
        draw(ax,folder,dict(host=host))
        a=np.load(folder/'heat.npz')
        x,y=a['points'].T
        mesh=bx.tripcolor(x,y,a['faces'],a['temperature'][0],shading='gouraud',cmap='inferno')
        bx.set_aspect('equal')
        bx.set_xlim(ax.get_xlim())
        bx.set_ylim(ax.get_ylim())
        bx.axis('off')
        fig.colorbar(mesh,ax=bx,fraction=.031,pad=.02,label='°C')
        label=dict(east='Right edge',north='Top edge',fork='Split sides')[host]
        stage={'c':'M19c','d':'M19d','ordinary':'Ordinary'}.get(arm[0],arm)
        ax.set_title(f'{label}    /    {stage}     •     {r["total_W"]*1e3:.1f} mW copper',
                     loc='left',color=INK,fontsize=14,weight='bold',pad=10)
        bx.set_title(f'Peak {r["peak_C"]:.1f} °C     /     MCU ground {r["ground_V"]*1e6:.1f} µV RMS',
                     loc='left',color=INK,fontsize=13,pad=10)
    fig.text(.035,.963,'HaslamPCB    /    Dual converters and three switched loads',size=20,color=INK,weight='bold')
    fig.text(.035,.937,caption+'      •      U9 MCU     /     J2 solenoid     /     J3 and J4 auxiliary loads     /     J1 supply',color=INK,fontsize=12)
    fig.text(.035,.016,'Front copper in orange, rear in blue, pads and approximate bodies in gold.     •     Estimated top surface, 25 °C ambient. Temperature scales vary.',color=INK,fontsize=12)
    fig.savefig(out,dpi=160)
    plt.close(fig)


def report(root,out,budget=720):
    out.mkdir(parents=True,exist_ok=True)
    data={}
    picks=[]
    thermal=[]
    for host in HOSTS:
        rows={a:read(root/(host+'-'+a)) for a in ('ordinary','c','c2','c3','d','d2','d3')
              if (root/(host+'-'+a)/'score.json').exists()}
        curves={b:{k:assess(rows,k,b) for k in 'cd'} for b in (budget/2,.75*budget,budget)}
        cpu={b:{k:assess(rows,k,b,True) for k in 'cd'} for b in (360,540,720,900)}
        candidates={k for arm in curves[budget].values() for e in arm['events']
                    if e['passed'] and e['eligible'] for k in [e['name']]}
        coarse=[point(k,rows[k]) for k in sorted(candidates)]
        refined=[point(k,rows[k]['fine']) for k in sorted(candidates) if 'fine' in rows[k]]
        extended=[]
        for p in refined:
            row=rows[p['name']]
            loop=row.get('loop',[])
            if len(loop)==2 and all(v['state']=='ok' for v in loop) and row.get('coupling'):
                extended.append(dict(name=p['name'],vector=p['vector']+
                                     [max(v['L_nH'] for v in loop),max(v['R_mohm'] for v in loop),
                                      row['coupling'][-1]['maximum_fF']]))
        data[host]=dict(rows=rows,curves=curves,cpu_curves=cpu,
                        coarse_front=frontier(coarse),fine_front=frontier(refined),
                        diagnostic_front=frontier(extended),
                        diagnostic_axes=list(curves[budget]['c']['axes'])+
                            ['max_loop_nH','max_loop_mohm','max_coupling_fF'])
        for k,v in curves[budget].items():
            print(host,k,[round(e['end']) for e in v['events']],v.get('best'),v['lowest_loss'],flush=True)
        pool={p['name'] for v in curves[budget].values() for p in v.get('refined',[])}
        if pool:
            for key,group in [('total_W',picks),('peak_C',thermal)]:
                arm=min(sorted(pool),key=lambda k:rows[k]['fine']['solves'][0][key])
                folder=root/(host+'-'+arm)
                group.append((folder,host,arm,rows[arm]['fine']['solves'][0]))
            for arm in {v.get('best') for v in curves[budget].values()}|{thermal[-1][2]}:
                if arm:
                    export(root/(host+'-'+arm),Path('designs')/host,out)
    (out/'results.json').write_text(json.dumps(data,indent=1))
    if len(picks)==3:
        gallery(picks,out/'winners.png','Lowest verified copper loss')
        gallery(thermal,out/'coolest.png','Lowest modeled peak temperature')


if __name__=='__main__':
    report(*map(Path,sys.argv[1:]))
