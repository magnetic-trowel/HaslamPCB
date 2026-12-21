# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Portable acceptance results and top views derived from the routed KiCad exports."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from render16e import Image,ImageDraw,font,INK,SUB,BG,BOARD,TOP,BOT,BODY_COLOR,S
from island18 import parts,orient,load,barrier
from provider18 import read,save,require,inspect,file_hash,regulation_summary
from study18 import CASES
import sys


def artwork(root,panels):
    canvas = Image.new('RGB',(3790*S,1470*S),BG)
    d = ImageDraw.Draw(canvas)
    def text(x,y,s,sz=30,col=INK,bold=False,anchor='lm'):
        d.text((x*S,y*S),s,fill=col,font=font(sz,bold),anchor=anchor)
    text(45,55,'HaslamPCB    /    M18    ·    Isolated flyback research',43,INK,True)
    for x,c,label in [(2130,TOP,'Top copper'),(2505,BOT,'Bottom copper'),(2900,BODY_COLOR,'Components'),(3280,'#965eb0','Reserved corridor')]:
        d.rectangle((x*S,38*S,(x+34)*S,72*S),fill=c)
        text(x+54,55,label)
    for i,(name,path,spec,r,x) in enumerate(panels):
        x0 = 45+1250*i
        text(x0,148,'%g–%g V DC    /    %g V at %g W'%(*spec['vin_V'],spec['vout_V'],spec['rated_W']),42,INK,True)
        w = x['design']['winding']
        text(x0,208,f"{w['primary']} primary turns   ·   {w['secondary']} secondary turns   ·   {x['design']['clock_Hz']/1000:g} kHz   ·   {r['stack']}",30,SUB)
        def xy(pt):
            return round(S*(x0+20*(pt[0]-10))),round(S*(251+20*(pt[1]-10)))
        d.rectangle([xy((10,10)),xy((70,60))],fill=BOARD)
        half = spec['corridor_mm']/2
        d.rectangle([xy((40-half,10)),xy((40+half,60))],fill='#965eb0')
        b = load(path)
        for layer,color in [('B.Cu',BOT),('F.Cu',TOP)]:
            for t in b.tracks:
                if t.layer!=layer:
                    continue
                u,v = xy(t.start),xy(t.end)
                width = round(t.width*20*S)
                d.line([u,v],fill=color,width=width)
                for a,g in (u,v):
                    h = width/2
                    d.ellipse((a-h,g-h,a+h,g+h),fill=color)
        for v in b.vias:
            a,g = xy((v.x,v.y))
            for diameter,col in ((v.size,BOT),(v.drill,BOARD)):
                h = diameter*10*S
                d.ellipse((a-h,g-h,a+h,g+h),fill=col)
        for f in b.footprints:
            q = orient(parts()[f.ref],f.rot%360)
            for _,u,v,a,h in q['lands']:
                d.rectangle([xy((f.x+u-a/2,f.y+v-h/2)),xy((f.x+u+a/2,f.y+v+h/2))],fill=TOP)
            a,h = q['body']
            d.rectangle([xy((f.x-a/2,f.y-h/2)),xy((f.x+a/2,f.y+h/2))],
                        fill=BODY_COLOR,outline=BOARD,width=2*S)
            d.text(xy((f.x,f.y)),f.ref,font=font(29 if f.ref in ('T1','U2') else 21,True),
                   fill=BOARD,anchor='mm')
        m = x['scores'][-1]
        text(x0,1318,f"{m['cycle_efficiency']:.2%} cycle    ·    {1000*m['cycle_loss_W']:.2f} mW average loss    ·    {m['max_C']:.1f} °C peak",33,INK,True)
    text(45,1416,'95% at 0.1 W   /   5% at rated power     ·     Estimated steady operation     ·     Synthetic devices and lands     ·     No isolation or fabrication approval',30,SUB)
    canvas.resize((3790,1470),Image.Resampling.LANCZOS).save(root/'flyback.png')
    canvas.resize((1516,588),Image.Resampling.LANCZOS).save(root/'flyback.preview.png')


def run(root):
    report = read(root/'audit.json')
    finals = read(root/'finalists.json')
    panels = []
    with ZipFile(root/'flyback.zip','w',ZIP_DEFLATED) as z:
        for name,*_ in CASES:
            folder = root/name
            d = folder/'out'
            intake,job,_ = inspect(folder)
            require(intake['status']=='research_ready','invalid research packet')
            winner = finals[name]['selected']
            leaf = finals[name]['candidates'][winner]
            b = read(d/'ledger.json')[leaf['layout']]
            path = d/b['board']
            require(file_hash(path)==b['layout']['sha'],'changed board')
            gap = barrier(path,job['request']['corridor_mm'])
            panels.append((name,path,job['request'],b['layout'],leaf))
            archive = read(d/'joint.json')
            control = read(d/'regulation.json')
            report[name].update(brief=job['brief'],packet_sha256=intake['packet_sha256'],
                request=job['request'],eligible_stages=intake['eligible'],excluded=intake['excluded'],
                release=False,limitations=archive['limitations'],seed=archive['seed'],
                refined_winner=winner,projected_gap_mm=gap,refined_metrics=leaf['scores'][-1],
                mesh_sweeps={k:[p['cycle_loss_W'] for p in x['scores']] for k,x in finals[name]['candidates'].items()},
                feedback=regulation_summary(winner,control))
            for file in (path,folder/'flyback.json',folder/'flyback-project.json',d/'regulation.json',d/'ledger.json',d/'joint.json'):
                z.write(file,name+'/'+file.name)
        artwork(root,panels)
        save(root/'evidence.json',report)
        for filename in ('evidence.json','flyback.png','finalists.json'):
            z.write(root/filename,filename)


if __name__=='__main__':
    run(Path(sys.argv[1]))
