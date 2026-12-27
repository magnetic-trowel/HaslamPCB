# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export unique Pareto leaders, independently verify the released geometry."""
import sys,json,shutil
from pathlib import Path
import numpy as np
from select19j import ROOT,R,read,load_rows,compare,select
from audit19j import extract,DRIVE,Fields,evaluate,load
from trial19f import drc,filled,copy_host
from elastic19f import BLOCK,UID,strip_blocks


def ground(p):
    """Ground return of the prescribed four states, including each low side."""
    b=load(p)
    s=b.stackup
    layers=s.copper
    t=s.cu_thickness
    depths=np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(s.gaps,t,t[1:])])
    fills=filled(p)
    f=Fields(b,fills,1.)
    data={'J1.2':-DRIVE['PV']['J1.1'],'J2.2':-DRIVE['BAT']['J2.1'],'J3.2':-DRIVE['LOAD']['J3.1']}
    for net,q in [('SW1','Q2'),('SW2','Q4')]:
        current=sum(v for k,v in DRIVE[net].items() if k.startswith(q+'.'))
        for pin in range(1,4):
            data[q+'.'+str(pin)]=-current/3
    np.testing.assert_allclose(sum(data.values()),0,atol=1e-10)
    watts=[]
    for case in range(4):
        inj={k:x[case] for k,x in data.items()}
        scale=sum(max(0,x) for x in inj.values())
        sol=evaluate('GND',b.tracks,b.vias,f.pads['GND'],fills['GND'],inj,dict(zip(layers,t)),
                     s.thickness,dict.fromkeys(layers,.001),z=dict(zip(layers,depths)),pitch=1.,
                     electrical_only=True,adaptive=True)
        watts.append(float(sol['power']*scale**2))
    return watts


def release(r,out,isolated=False):
    from report19c import export
    p=R/str(r['seed'])/r['method']
    if isolated:
        from kelvin19j import retest
        p=ROOT/'kelvin'/str(r['seed'])
        if not (p/'score.json').exists() or 'mutual' not in read(p/'score.json'):
            result=retest(r['seed'],retries=4)
            if not (p/'score.json').exists() or 'mutual' not in read(p/'score.json'):
                raise ValueError(f'Kelvin isolation unsuccessful {result}')
    folder=ROOT/(('isolated-' if isolated else 'solar-')+str(r['seed']))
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
    final=extract(pcb,.3)
    final.update(ground_w=ground(pcb),pruned=len(unused))
    final['mutual']=read(p/'score.json').get('mutual') if isolated else r['fine']['mutual']
    result=dict(**r,final=final,isolated=isolated,qualification='Simulation only. Do not fabricate or connect a battery.')
    (folder/'score.json').write_text(json.dumps(result))
    export(folder,Path('designs/sun'),out)
    return folder,result


def render(folder,r,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from report19c import draw
    fig,ax=plt.subplots(figsize=(14,10.25))
    fig.subplots_adjust(0,0,1,1)
    draw(ax,folder,dict(host='sun'),inner=True)
    fig.savefig(out/(folder.name+'.png'),dpi=125,bbox_inches='tight',pad_inches=.02)
    plt.close(fig)


if __name__=='__main__':
    rows=load_rows()
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    winners=select(rows)
    data=dict(summary=compare(rows),leaders={k:r['seed'] for k,r in winners.items()},rows=rows)
    (out/'results.json').write_text(json.dumps(data,indent=1))
    # Extra isolation checks are distinct from the timed comparison.
    for seed,r in {r['seed']:r for r in winners.values()}.items():
        folder,result=release(r,out)
        render(folder,result,out)
        print(seed,result['final']['watts'],result['final']['ground_w'],flush=True)


def contrast(seed,out):
    """Matched host. Preserve the timed selections, including their sensing limitations."""
    from report19c import draw
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(20,7.85),facecolor='#f3f5f6')
    for ax,m in zip(axes,'ij'):
        p=R/str(seed)/m
        folder=ROOT/f'compare-{seed}-{m}'
        pcb=copy_host(p,folder)
        shutil.copy(p/pcb.name,pcb)
        if any(drc(pcb).values()):
            raise ValueError('comparison failed parity')
        draw(ax,folder,dict(host='sun'),inner=True)
        d=read(p/'necks.json')
        a=read(p/'fine.json')
        ax.set_title(f"M19{m}    /    {a['watts']:.3f} W    /    {d['narrow_mm']:.1f} mm narrow under load",
                     loc='left',fontsize=16,pad=10)
    fig.tight_layout(pad=1.)
    fig.savefig(out/f'compare-{seed}.png',dpi=122,bbox_inches='tight')
    plt.close(fig)
