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


def artwork(root,panels,*,bank=False,cell=False):
    canvas = Image.new('RGB',(3790*S,1470*S),BG)
    d = ImageDraw.Draw(canvas)
    def text(x,y,s,sz=30,col=INK,bold=False,anchor='lm'):
        d.text((x*S,y*S),s,fill=col,font=font(sz,bold),anchor=anchor)
    title = 'M18    ·    Isolated flyback research'
    if bank:
        title = 'M18b    /    1.81 V    ·    5, 25, 50 mA' if cell else 'M18b    /    Flyback    ·    95/5 profile'
    text(45,55,'HaslamPCB    /    '+title,43,INK,True)
    for x,c,label in [(2130,TOP,'Top copper'),(2505,BOT,'Bottom copper'),(2900,BODY_COLOR,'Components'),(3280,'#965eb0','Reserved corridor')]:
        d.rectangle((x*S,38*S,(x+34)*S,72*S),fill=c)
        text(x+54,55,label)
    for i,(name,path,spec,r,x) in enumerate(panels):
        x0 = 45+1250*i
        small = 'top_ohm' in x
        scale = 42 if small else 20
        data = parts()
        heading = '%g–%g V DC    /    %g V at %g W'%(*spec['vin_V'],spec['vout_V'],spec['rated_W'])
        if small:
            from cell18b import parts as devices
            data = devices(x['top_ohm'])
            heading = name
            detail = f"TPS62260    ·    2.2 µH    ·    {x['top_ohm']/1000:g} kΩ / 180 kΩ    ·    2.1× view"
        else:
            w = x['design']['winding']
            if bank:
                if cell:
                    heading = 'Isolated comparison'
                detail = f"{'LT1615' if cell else 'LT8302'} envelope    ·    {w['construction']}    ·    {x['design']['cap']['output_uF']} µF"
            else:
                detail = f"{w['primary']} primary turns   ·   {w['secondary']} secondary turns   ·   {x['design']['clock_Hz']/1000:g} kHz   ·   {r['stack']}"
        text(x0,148,heading,42,INK,True)
        text(x0,208,detail,30,SUB)
        def xy(pt):
            return round(S*(x0+600+scale*(pt[0]-40))),round(S*(751+scale*(pt[1]-35)))
        d.rectangle([((x0)*S,251*S),((x0+1200)*S,1251*S)],fill=BOARD)
        if not small:
            half = spec['corridor_mm']/2
            if 'host' in spec:
                host = spec['host']
                d.line([xy(pt) for pt in host['seam']],width=round(2*half*scale*S),fill='#965eb0',joint='curve')
                for poly in host['keepouts']:
                    d.polygon([xy(pt) for pt in poly],fill='#37495e')
            else:
                d.rectangle([xy((40-half,10)),xy((40+half,60))],fill='#965eb0')
        b = load(path)
        for layer,color in [('B.Cu',BOT),('F.Cu',TOP)]:
            for t in b.tracks:
                if t.layer!=layer:
                    continue
                u,v = xy(t.start),xy(t.end)
                width = round(t.width*scale*S)
                d.line([u,v],fill=color,width=width)
                for a,g in (u,v):
                    h = width/2
                    d.ellipse((a-h,g-h,a+h,g+h),fill=color)
        for v in b.vias:
            a,g = xy((v.x,v.y))
            for diameter,col in ((v.size,BOT),(v.drill,BOARD)):
                h = diameter*scale/2*S
                d.ellipse((a-h,g-h,a+h,g+h),fill=col)
        for f in b.footprints:
            q = orient(data[f.ref],f.rot%360)
            for _,u,v,a,h in q['lands']:
                d.rectangle([xy((f.x+u-a/2,f.y+v-h/2)),xy((f.x+u+a/2,f.y+v+h/2))],fill=TOP)
            a,h = q['body']
            d.rectangle([xy((f.x-a/2,f.y-h/2)),xy((f.x+a/2,f.y+h/2))],
                        fill=BODY_COLOR,outline=BOARD,width=2*S)
            d.text(xy((f.x,f.y)),f.ref,font=font(29 if f.ref in ('T1','U2') else 21,True),
                   fill=BOARD,anchor='mm')
        if small:
            m = x['metrics']
            caption = f"{m['efficiency']:.2%} cycle    ·    {1000*m['loss_W']:.3f} mW loss    ·    {1000*m['error_V']:.2f} mV max error"
        else:
            m = x['scores'][-1]
            caption = f"{m['cycle_efficiency']:.2%} cycle    ·    {1000*m['cycle_loss_W']:.2f} mW average loss    ·    {m['max_C']:.1f} °C peak"
        text(x0,1318,caption,33,INK,True)
    profile = '2–4.3 V input   /   80%, 15%, 5%' if cell else '95% at 0.1 W   /   5% at rated power'
    text(45,1416,profile+'     ·     Worst-line estimates     ·     Research models and lands     ·     No isolation or fabrication approval',30,SUB)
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
