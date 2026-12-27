# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Portable, checksummed research results and top views from final KiCad copper."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from math import dist
import sys
import shapely as sh
from render16e import Image,ImageDraw,font,INK,SUB,BG,BOARD,TOP,BOT,BODY_COLOR,S,shapes
from island18 import orient
from board15 import file_hash,load,saved_fills,require
from kit13 import read,save,digest
from guards18c import campaign
from buck18c import devices,efficiency_curve
from supply18c import ADI,FLY,card
from assembly18c import components,validate


def draw(im,d,path,b,p,x,cell):
    require(file_hash(path)==b['layout']['sha'],'board changed')
    board = load(path)
    scale = 47 if cell else 20
    def xy(pt):
        return (round((x+600+scale*(pt[0]-40))*S),round((742+scale*(pt[1]-35))*S))
    def paint(g,col):
        d.polygon([xy(pt) for pt in g.exterior.coords],fill=col)
    d.rectangle([(x*S,242*S),((x+1200)*S,1242*S)],fill=BOARD)
    if not cell:
        validate(path,p,b['host'],b['gap'])
        for loop in b['host']['keepouts']:
            paint(sh.Polygon(loop),'#324659')
        d.line([xy(u) for u in b['host']['seam']],fill='#8959a9',width=round(b['gap']*scale*S),joint='curve')
    fills = list(saved_fills(path))
    for layer,color,shade in [('B.Cu',BOT,'#245479'),('F.Cu',TOP,'#8f4844')]:
        for _,l,g in fills:
            if l!=layer:
                continue
            mask = Image.new('L',im.size,0)
            a = ImageDraw.Draw(mask)
            for poly in sh.get_parts(g):
                a.polygon([xy(pt) for pt in poly.exterior.coords],fill=255)
                for hole in poly.interiors:
                    a.polygon([xy(pt) for pt in hole.coords],fill=0)
            im.paste(shade,(0,0,*im.size),mask)
        for t in board.tracks:
            if t.layer==layer:
                paint(sh.LineString([t.start,t.end]).buffer(t.width/2),color)
    for v in board.vias:
        for dia,color in [(v.size,BOT),(.76*v.size,TOP),(v.drill,BOARD)]:
            paint(sh.Point(v.x,v.y).buffer(dia/2),color)
    for f in board.footprints:
        for _,g,_ in shapes(p[f.ref],(f.x,f.y),f.rot):
            paint(g,TOP)
    for f in board.footprints:
        w,h = orient(p[f.ref],f.rot)['body']
        package = p[f.ref]['package']
        count = int(package[-1]) if package.startswith('EPQ7x') else 1
        for j in range(count):
            label = f.ref if count==1 else f.ref+chr(97+j)
            height = h if count==1 else 10.92
            y = f.y+11.5*(j-(count-1)/2)
            g = sh.box(f.x-w/2+.07,y-height/2+.07,f.x+w/2-.07,y+height/2-.07)
            d.polygon([xy(pt) for pt in g.exterior.coords],fill=BODY_COLOR,outline=BOARD,width=2*S)
            size = 28 if cell else (24 if f.ref[0] in 'UT' else 16)
            d.text(xy((f.x,y)),label,font=font(size,True),fill=BOARD,anchor='mm')


def selected(base):
    cell = base.name=='cell'
    summary,ledger,cfg = [read(base/(n+'.json')) for n in ('summary','ledger','input')]
    front = summary['front']
    def extract(k):
        key,*idx = k.split(':')
        b = ledger[key]
        return b,b['metrics'] if cell else b['alternatives'][idx[0]]['metrics']
    choices = [('Lowest loss',front[0])]
    if cell:
        for label,a in [('Smallest area','area_mm2'),('Lowest loop inductance','loop_H')]:
            k = min(front,key=lambda k:extract(k)[1][a])
            choices.append((label,k))
    result = []
    for label,k in choices:
        b,m = extract(k)
        if cell:
            p = devices(b['part'],b['top_ohm'],True)
            design = dict(top_ohm=b['top_ohm'],bottom_ohm=180000,states=b['states'])
        else:
            req = cfg['job']['request']
            label = '%g–%g V   /   %g V at %g W'%(*req['vin_V'],req['vout_V'],req['rated_W'])
            design = cfg['options'][b['key']][int(k.split(':')[1])]
            p = components(design['units'],req['vout_V'],design['winding']['construction'])
        result.append((label,k,b,m,design,p))
    return result


def render(root,folders,cell):
    im = Image.new('RGB',(3790*S,1470*S),BG)
    d = ImageDraw.Draw(im)
    def line(x,y,msg,size=32,bold=False,color=INK):
        d.text((x*S,y*S),msg,font=font(size,bold),anchor='lm',fill=color)
    line(45,60,'HaslamPCB    /    M18c    ·    '+('2–4.3 V to 1.81 V    /    LTC3549' if cell else '95/5 flybacks    /    LT8302'),43,True)
    for i,(col,tag) in enumerate([(TOP,'Top'),(BOT,'Bottom'),(BODY_COLOR,'Components'),('#8f4844','Top fill'),('#245479','Bottom fill')]):
        x = 2050+i*345
        d.rectangle([x*S,45*S,(x+30)*S,75*S],fill=col)
        line(x+46,60,tag,30)
    n = 0
    for folder in folders:
        for label,k,b,m,design,p in selected(folder):
            x = 45+n*1250
            n += 1
            line(x,144,label,43,True)
            sub = (f"{m['area_mm2']:.1f} mm² occupied    ·    {m['loop_H']*1e9:.2f} nH loop    ·    {b['layout']['quality']['vias']} vias"
                   if cell else f"{design['winding']['construction']}    ·    {design['units']} × 100 µF nominal    ·    {design['clamp_V']:g} V clamp")
            line(x,203,sub,31,False,SUB)
            draw(im,d,folder/b['board'],b,p,x,cell)
            caption = (f"{m['efficiency']:.3%} cycle    ·    {m['loss_W']*1e3:.4f} mW loss    ·    {m['error_V']*1e3:.2f} mV DC error"
                       if cell else f"{m['cycle_efficiency']:.2%} cycle    ·    {m['cycle_loss_W']*1e3:.2f} mW loss    ·    {m['max_C']:.1f} °C peak")
            line(x,1312,caption,32,True)
    line(45,1415,('5 / 25 / 50 mA for 80 / 15 / 5% of the time    ·    Zoomed views' if cell else
         '0.1 W for 95%, rated for 5%    ·    Purple shows the reserved barrier')+
         '    ·    Worst-line model estimates    ·    Research only',30,False,SUB)
    name = 'buck' if cell else 'flyback'
    im.resize((3790,1470),Image.Resampling.LANCZOS).save(root/(name+'.png'))
    im.resize((1516,588),Image.Resampling.LANCZOS).save(root/(name+'-preview.png'))


def package(root):
    folders = [root/n for n in ('cell','logic','stepup','low')]
    render(root,folders[:1],True)
    render(root,folders[1:],False)
    report = {}
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        for folder in folders:
            name = folder.name
            data = read(folder/'checks.json')
            cfg = read(folder/'input.json')
            summary = read(folder/'summary.json')
            data.update(guard=campaign(folder),selection=cfg.get('decision') or cfg['job']['selection'],
                seed=cfg['seed'],initial=summary['initial_failures'],retry=summary['recovery'],
                attempts=cfg['count'],release=False,controller=ADI if name=='cell' else FLY,
                challenge=read(folder/'challenge.json'),choices=[])
            for label,k,b,m,design,p in selected(folder):
                data['choices'].append(dict(label=label,key=k,metrics=m,design=design,layout=b['layout'],
                                            bank_share=b.get('weights'),board=b['board']))
                z.write(folder/b['board'],name+'/'+b['board'])
            for f in ('input','summary','ledger','checks','challenge'):
                z.write(folder/(f+'.json'),name+'/'+f+'.json')
            data['component_hash'] = digest(card(data['controller']))
            report[name] = data
        report['curve_check'] = [dict(vin_V=v,load_mA=i,observed_pct=y,interpolated_pct=100*efficiency_curve(v,i*.001))
            for v,ys in [(2.5,[88.5,91,91.3]),(3.6,[79.8,82.5,83.2]),(4.2,[73.5,76.5,78.2])]
            for i,y in zip((5,25,50),ys)]
        save(root/'evidence.json',report)
        for f in ('evidence.json','buck.png','flyback.png'):
            z.write(root/f,f)


if __name__=='__main__':
    package(Path(sys.argv[1]))
