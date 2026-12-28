# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Top view of final paired host boards. Uses actual lands, tracks, vias and fills."""
import sys
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch, Circle
import shapely as sh
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import pad_poly, fills_of
from kicad_command import kicad_cli

TOP,BACK,PART = "#d96939","#328bb3","#f6c458"
DARK,INK = "#142739","#183449"


def paint(ax,geom,color,alpha=1):
    for p in sh.get_parts(geom):
        if p.geom_type!="Polygon" or p.is_empty:
            continue
        path = MPath.make_compound_path(*[MPath(r.coords) for r in [p.exterior,*p.interiors]])
        ax.add_patch(PathPatch(path,facecolor=color,edgecolor="none",alpha=alpha))


def draw(ax,folder,row,*,ground_alpha=.38,signal_alpha=.38,inner=False):
    file=folder/(row["host"]+".kicad_pcb")
    b=load(file)
    ax.set_aspect("equal")
    x,y,w,h=sh.union_all(b.outline).bounds
    ax.set_xlim(x,w)
    ax.set_ylim(h,y)
    ax.axis("off")
    paint(ax,sh.union_all(b.outline),DARK)
    fills=fills_of(file)
    layers=[("B.Cu",BACK),("F.Cu",TOP)]
    if inner:
        layers.insert(1,("In2.Cu","#a5b3ff"))
    for layer,color in layers:
        for net,layers in fills.items():
            for g in layers.get(layer,[]):
                paint(ax,g,color,ground_alpha if net=='GND' else signal_alpha)
        paths=[sh.LineString([t.start,t.end]).buffer(t.width/2) for t in b.tracks if t.layer==layer]
        if inner:
            # Alpha represents a layer only once, even at overlapping joints.
            paint(ax,sh.union_all(paths),color,.76 if layer!='F.Cu' else .94)
        else:
            for path in paths:
                paint(ax,path,color,.95)
    for v in b.vias:
        for radius,col in [(v.size/2,TOP),(v.drill/2,"white")]:
            ax.add_patch(Circle((v.x,v.y),radius,color=col,lw=0))
    labels=[]
    for f in b.footprints:
        shapes = [pad_poly(f,p) for p in f.pads]
        body=sh.union_all(shapes).convex_hull
        paint(ax,body,PART,.55)
        for p,g in zip(f.pads,shapes):
            paint(ax,g,PART)
            if p.drill:
                ax.add_patch(Circle((p.x,p.y),p.drill/2,color=DARK,lw=0))
        labels.append((body.centroid.x,body.centroid.y,f.ref))
    for x,y,ref in labels:
        ax.text(x,y,ref,ha='center',va='center',fontsize=7 if ref[0] in 'JUL' else 5,
                weight='bold',color='white',bbox=dict(fc=DARK,ec='none',alpha=.78,pad=.3))
    return b


import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


def export(folder,host,out):
    board = host.name
    score = json.loads((folder/'score.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        for ext in ('.kicad_pcb','.kicad_pro','.kicad_dru','.haslam_intent.json'):
            if ext=='.haslam_intent.json' and not (folder/(board+ext)).exists():
                continue
            shutil.copy(folder/(board+ext),project)
        for pattern in ('*.kicad_sch','*.kicad_sym','sym-lib-table'):
            for path in (host/'out').glob(pattern):
                shutil.copy(path,project)
        shutil.copytree(host/'footprints',project/'footprints')
        table = (folder/'fp-lib-table').read_text().replace(str(host.resolve()/'out/../footprints'),
                                                            '${KIPRJMOD}/footprints')
        (project/'fp-lib-table').write_text(table)
        (project/'benchmark.json').write_text(json.dumps(score,indent=2))
        report = folder/'parity19c.json'
        subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones',
                        '--schematic-parity','--format','json','-o',report,project/(board+'.kicad_pcb')],
                       check=True,capture_output=True)
        drc = json.loads(report.read_text())
        if drc['unconnected_items'] or drc['schematic_parity'] or any(v['severity']=='error' for v in drc['violations']):
            raise ValueError('export failed KiCad parity or DRC')
        files = [p for p in project.rglob('*') if p.is_file() and p.suffix!='.kicad_prl']
        for p in files:
            data = p.read_bytes()
            if any(root.as_posix().encode() in data for root in (Path.home(), host.resolve(), folder.resolve())):
                raise ValueError('nonportable path in '+p.name)
        with zipfile.ZipFile(out/(folder.name+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
            for p in files:
                z.write(p,p.relative_to(project))
        (out/(folder.name+'.json')).write_text(json.dumps(score,indent=2))

import numpy as np
from haslam.stage.negotiate import verified_archive


def audit(folder):
    result = json.loads((folder/'score.json').read_text())
    if not result.get('solves'):
        return result
    path = folder/(folder.name.split('-')[0]+'.kicad_pcb')
    from score19c import check_agreement
    original = result.get('agreement_key')
    check_agreement(folder,result,load(path),fills_of(path))
    if original and original!=result.get('agreement_key'):
        raise ValueError('agreement changed since direct solve')
    return result


def gallery(picks,out):
    fig,axes = plt.subplots(2,2,figsize=(14,11))
    fig.subplots_adjust(left=.04,right=.94,top=.91,bottom=.065,hspace=.31,wspace=.14)
    for (ax,bx),(folder,title,r) in zip(axes,picks):
        host=folder.name.split('-')[0]
        b=draw(ax,folder,dict(host=host))
        a=np.load(folder/'heat.npz')
        x,y=a['points'].T
        mesh=bx.tripcolor(x,y,a['faces'],a['temperature'][0],shading='gouraud',cmap='inferno')
        bx.set_aspect('equal')
        bx.set_xlim(ax.get_xlim())
        bx.set_ylim(ax.get_ylim())
        bx.axis('off')
        fig.colorbar(mesh,ax=bx,fraction=.035,pad=.025,label='°C')
        ax.set_title(title,loc='left',color=INK,weight='bold',pad=11)
        bx.set_title(f"DC copper {r['total_W']*1000:.3f} mW    /    Peak {r['peak_C']:.1f} °C",
                     loc='left',color=INK,pad=11)
    fig.text(.04,.963,'HaslamPCB    /    M19c      •      Lowest verified DC copper loss',size=17,weight='bold',color=INK)
    fig.text(.04,.025,'Top view     •     Orange front copper     /     Blue back copper     /     Gold lands and approximate bodies          |          Front surface estimate, 25 °C ambient. Scales vary.',color=INK)
    fig.savefig(out,dpi=165)
    plt.close(fig)


def main(root,out):
    out.mkdir(exist_ok=True,parents=True)
    summaries = {}
    picks = []
    for host,title in [('watt','15 W    /    50 × 42 mm'),('dual','2 × 15 W    /    76 × 48 mm'),
                       ('edge','1.8 V    /    Single load'),('split','1.8 V    /    Split load')]:
        cases = {}
        for a in ('ordinary','rigid','ports','v1','v2','v3','v4'):
            folder = root/(host+'-'+a)
            if not (folder/'score.json').exists():
                continue
            r = cases[a] = audit(folder)
            resource = folder/'usage.tsv'
            if resource.exists():
                r['usage'] = [line.split() for line in resource.read_text().splitlines()]
            for line in (folder/'joint.log').read_text().splitlines():
                if line.startswith('[haslam.budget] {'):
                    budget=json.loads(line.split(' ',1)[1])
                    r['budget']={k:budget[k] for k in ('wall_s','charged_s')}
            fine=folder/'fine.json'
            if fine.exists():
                r['fine']=json.loads(fine.read_text()).get('solves',[])
        # v2 is a historical pilot with raster feedback. Compare the
        # conforming feedback policy (v4) on the same conforming model.
        archive=verified_archive({k:v for k,v in cases.items() if k!='v2'})
        refined = {k:dict(v,solves=v['solves']+v['fine']) for k,v in cases.items()
                   if k!='v2' and v.get('fine') and v.get('solves')}
        if refined:
            archive['refined_subset'] = verified_archive(refined)
        if not archive['front']:
            summaries[host]=dict(archive=archive,cases=cases)
            continue
        summaries[host]=dict(archive=archive,cases=cases)
        winner=min(archive['front'],key=lambda a:cases[a]['solves'][-1]['total_W'])
        print(host,archive['front'],archive['sensitive'],winner,flush=True)
        for arm in archive['front']:
            export(root/(host+'-'+arm),Path('designs')/host,out)
        row=cases[winner]
        picks.append((root/(host+'-'+winner),title,(row.get('fine') or row['solves'])[-1]))
    (out/'results.json').write_text(json.dumps(summaries,indent=1))
    if len(picks)==4:
        gallery(picks[:2],out/'winners.png')
        gallery(picks[2:],out/'low.png')


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
