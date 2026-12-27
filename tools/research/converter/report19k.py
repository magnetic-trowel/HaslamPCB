# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Export unique Pareto leaders, independently verify the released geometry."""
import sys,json,shutil
from pathlib import Path
from audit19k import transfer
from broadband19k import sweep
from results19k import rows,leaders,summarize,read,ROOT,R,Pool,shortlist
from audit19j import extract
from report19j import render
from trial19f import drc,filled,copy_host
from elastic19f import BLOCK,UID,strip_blocks


def release(job):
    from report19c import export
    r,out=job
    p=R/str(r['seed'])/r['arm']
    folder=ROOT/('solar-'+str(r['seed']))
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
    final.update(broadband=sweep(pcb),pruned=len(unused))
    fine=sweep(pcb,pitch=.3,cell=.25)
    return_uv=[m['pickup_uv'] for m in fine['modes']]
    result=dict(**r,final=final,qualification='Simulation only. Do not fabricate or connect a battery.')
    (folder/'score.json').write_text(json.dumps(result))
    export(folder,Path('designs/sun'),out)
    render(folder,result,out)
    return r['seed'],return_uv


def contrast(seed,out,arms="jk"):
    """Matched host. Preserve the timed selections, including their sensing limitations."""
    from report19c import draw
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(20,7.85),facecolor='#f3f5f6')
    for ax,m in zip(axes,arms):
        p=R/str(seed)/m
        folder=ROOT/f'compare-{seed}-{m}'
        pcb=copy_host(p,folder)
        shutil.copy(p/pcb.name,pcb)
        if any(drc(pcb).values()):
            raise ValueError('comparison failed parity')
        draw(ax,folder,dict(host='sun'),inner=True)

        a=read(p/'fine.json')
        ax.set_title(f"M19{m}    /    {a['watts']:.3f} W    /    {1000*a['mutual']:.2f} pH FB mutual",
                     loc='left',fontsize=16,pad=10)
    fig.tight_layout(pad=1.)
    fig.savefig(out/f'compare-{seed}.png',dpi=122,bbox_inches='tight')
    plt.close(fig)


if __name__=='__main__':
    out=Path(sys.argv[1])
    out.mkdir(exist_ok=True,parents=True)
    pairs=rows()
    winners=leaders(pairs)
    missing=[(r['seed'],r['arm']) for p in pairs for r in p
             if r['seed'] in shortlist(pairs) and ('fine' not in r or 'spectrum' not in r)]
    if missing:
        raise ValueError(missing)
    data=dict(summary=summarize(pairs),leaders={k:r['seed'] for k,r in winners.items()},rows=pairs)
    (out/'results.json').write_text(json.dumps(data,indent=1))
    print(data['leaders'],flush=True)
    from compare19k import compare
    comparison=dict(shortlist=compare(pairs),periodic=compare(pairs,True))
    (out/'comparison.json').write_text(json.dumps(comparison,indent=2))
    refined={}
    with Pool(4) as pool:
        for result in pool.imap_unordered(release,[(r,out) for r in {x['seed']:x for x in winners.values()}.values()]):
            refined[result[0]]=result[1]
            print(result,flush=True)
    (out/'pickup-refined.json').write_text(json.dumps(refined))
    if 'paired' in winners:
        contrast(winners['paired']['seed'],out)
