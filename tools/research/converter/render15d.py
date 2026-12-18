# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Top views of audited KiCad copper and solved temperatures. Requires Pillow."""
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from scipy.interpolate import LinearNDInterpolator
from board15 import file_hash,load,saved_fills
from catalog13 import require
from kit13 import read
from package15b import BODIES
from place10 import BODY
from stage15 import ASSUMPTIONS

INK,SUB,BG = '#15273b','#506278','#f5f7fa'
TOP,BOT,BODY_COLOR,BOARD = '#ff7960','#46bdff','#ffe38b','#102236'
S = 2
DEG = '\u00b0C'


def font(size,bold):
    for name in (('segoeuib.ttf','DejaVuSans-Bold.ttf') if bold else ('segoeui.ttf','DejaVuSans.ttf')):
        try:
            return ImageFont.truetype(name,round(S*size))
        except OSError:
            pass
    return ImageFont.load_default(size=round(S*size))


def palette(values,low,high):
    stops = np.array([[14,31,64],[39,81,148],[33,160,169],[255,210,95],[245,108,60],[159,24,68]])
    return Image.fromarray(np.stack([np.interp(values,np.linspace(low,high,len(c)),c)
                                     for c in stops.T],axis=-1).astype('uint8'))


def render(folder):
    roles = ['efficiency','thermal']
    records = [read(folder/(key+'.json')) for key in roles]
    same = records[0]['sha']==records[1]['sha']
    spec = read(folder/'input.json')['spec']
    ambient = ASSUMPTIONS['ambient_C']
    low = ambient
    high = max(r['thermal_check']['peaks_C'][-1] for r in records)
    height = 1560 if same else 1900
    im = Image.new('RGB',(S*2320,S*height),BG)
    d = ImageDraw.Draw(im)

    def text(x,y,label,size,c=INK,bold=False,anchor='lm'):
        d.text((S*x,S*y),label,font=font(size,bold),fill=c,anchor=anchor)

    def box(x,y,w,h,c,r=0):
        d.rounded_rectangle(tuple(round(v*S) for v in (x,y,x+w,y+h)),r*S,fill=c)

    text(60,52,'HASLAMPCB     /     BUCK-BOOST     /     SIMULATED AT FULL LOAD',24,SUB,True)
    a,b = spec['vin_V']
    text(60,118,f"{a:g}\u2013{b:g} V   \u2192   {spec['vout_nominal_V']:g} V, {spec['current_out_A']:g} A",56,INK,True)
    for x,col,label in zip([1350,1610,1930],[TOP,BOT,BODY_COLOR],['Top copper','Bottom copper','Components']):
        box(x,106,35,22,col,4)
        text(x+50,116,label,28,INK,True)
    for j,(key,r) in enumerate(zip(roles,records)):
        path = folder/(key+'.kicad_pcb')
        require(file_hash(path)==r['sha'],'stale graphic')
        board = load(path)
        x,y = 60+1120*j,300
        m = r['model']
        title = ['Highest minimum efficiency','Lowest peak temperature'][j]
        if same:
            title = ['Efficiency and thermal winner','Temperature after mesh refinement'][j]
        text(x,211,title,40,INK,True)
        text(x+1080,211,r['name'],30,SUB,True,'rm')
        foil = {'thin':18,'standard':35,'heavy':70}[r['stack']]
        check = r['thermal_check']
        if same and j:
            text(x,265,f"{check['vin']:g} V input    /    {check['stress']:g}\u00d7 stress    /    Hotter PCB layer at each point",26,SUB)
            with np.load(folder/(r['name']+'.npz')) as grid:
                fn = LinearNDInterpolator(grid['points'],grid['temperatures'].max(axis=0),fill_value=ambient)
                yy,xx = np.mgrid[10:60:900j,10:70:1080j]
                im.paste(palette(fn(xx,yy),low,high).resize((1080*S,900*S)),(x*S,y*S))
            for ref,value in check['refined_component_C'].items():
                u,v = r['pos'][ref]
                u,v = x+(u-10)*18,y+(v-10)*18
                box(u-25,v-17,50,34,BOARD,6)
                text(u,v,ref,21,BG,True,'mm')
            bar = palette(np.linspace(low,high,880*S)[None,:].repeat(16*S,axis=0),low,high)
            im.paste(bar,(S*(x+96),S*1234))
            text(x,1242,f'{low:g} {DEG}',23,SUB,True)
            text(x+1080,1242,f'{high:.1f} {DEG}',23,SUB,True,'rm')
            for i,(ref,value) in enumerate(check['refined_component_C'].items()):
                text(x+i*270,1294,f'{ref}  {value:.1f} {DEG}',29,INK,True)
            continue
        text(x,265,f"{m['card']['mpn']}    /    {m['fs']/1000:g} kHz    /    {1e6*m['L']:g} \u00b5H    /    {foil} \u00b5m copper    /    "
             +('Ground pour' if r['pour'] else 'Tracks'),26,SUB)
        box(x,y,1080,900,BOARD)
        def xy(pt):
            return round(S*(x+18*(pt[0]-10))),round(S*(y+18*(pt[1]-10)))
        for net,layer,g in saved_fills(path):
            color = '#23587d' if layer=='B.Cu' else '#8b494b'
            d.polygon([xy(z) for z in g.exterior.coords],color)
            for ring in g.interiors:
                d.polygon([xy(z) for z in ring.coords],BOARD)
        for layer,col in [('B.Cu',BOT),('F.Cu',TOP)]:
            for t in board.tracks:
                if t.layer!=layer:
                    continue
                require(t.mid is None,'arc rendering unsupported')
                w = round(t.width*18*S)
                a,z = xy(t.start),xy(t.end)
                d.line([a,z],col,w)
                for u,v in (a,z):
                    d.ellipse((u-w/2,v-w/2,u+w/2,v+w/2),col)
        for via in board.vias:
            u,v = xy((via.x,via.y))
            for radius,color in [(via.size,BOT),(via.size*.78,TOP),(via.drill,BOARD)]:
                q = radius*9*S
                d.ellipse((u-q,v-q,u+q,v+q),color)
        for f in board.footprints:
            for pad in f.pads:
                box(x+18*(pad.x-10-pad.size[0]/2),y+18*(pad.y-10-pad.size[1]/2),
                    18*pad.size[0],18*pad.size[1],TOP)
        for ref,pos in r['pos'].items():
            w,h = (BODY|BODIES)[r['parts'][ref]['package']]
            u,v = (k/S for k in xy(pos))
            w,h = w*18-4,h*18-1
            if ref in ('J1','J2'):
                w = 55
            box(u-w/2-1,v-h/2-1,w+2,h+2,BOARD,3)
            box(u-w/2,v-h/2,w,h,BODY_COLOR,2)
            text(u,v,ref,min(24,h*.87,w*.56),BOARD,True,'mm')
        met = r['metrics']
        for i,(label,value) in enumerate([
            ('MIN EFFICIENCY',f"{100*met['efficiency']:.2f}%"),
            ('PEAK TEMPERATURE',f"{met['max_C']:.1f} {DEG}"),
            ('MAX LOSS',f"{met['loss_W']:.3f} W")]):
            text(x+i*360,1245,label,21,SUB,True)
            text(x+i*360,1294,value,42,INK,True)
        if same:
            continue
        with np.load(folder/(r['name']+'.npz')) as grid:
            fn = LinearNDInterpolator(grid['points'],grid['temperatures'].max(axis=0),fill_value=ambient)
            yy,xx = np.mgrid[10:60:750j,10:70:900j]
            im.paste(palette(fn(xx,yy),low,high),(S*x,S*1350))
        text(x+484,1380,'REFINED HOTTEST CASE',22,SUB,True)
        text(x+484,1430,f"{check['vin']:g} V input    /    {check['stress']:g}\u00d7 stress",30,INK,True)
        for i,(ref,value) in enumerate(check['refined_component_C'].items()):
            text(x+484,1490+i*43,ref,26,SUB)
            text(x+750,1490+i*43,f"{value:.1f} {DEG}",26,INK,True,'rm')
        bar = palette(np.linspace(low,high,1080)[None,:].repeat(32,axis=0),low,high)
        im.paste(bar,(S*(x+484),S*1660))
        text(x+484,1700,f'{low:.0f} {DEG}',21,SUB)
        text(x+1024,1700,f'{high:.1f} {DEG}',21,SUB,False,'rm')
    box(60,height-138,2200,2,'#d2dce5')
    text(60,height-92,('One board wins both objectives.   ' if same else '')+
         f'60 \u00d7 50 mm   /   J1 input, J2 output   /   {ambient:g} {DEG} ambient   /   Maps show the hotter PCB layer at each point.',26,SUB)
    text(60,height-50,'Ranked across all sampled cases before mesh refinement. Component temperatures are separate from the PCB maps. Research models only.',25,SUB)
    for w,h,name in [(2320,height,'winners'),(928,round(height*.4),'preview')]:
        im.resize((w,h),Image.Resampling.LANCZOS).save(folder/(name+'.png'))
