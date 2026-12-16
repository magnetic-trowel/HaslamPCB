# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plot the assumed M5 coupon. Requires Pillow and a TrueType font."""
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from electro5 import fixture,verify,CONTACTS


def render(a,path,font='DejaVuSans.ttf'):
    canvas = Image.new('RGB',(1550,970),'#101924')
    draw = ImageDraw.Draw(canvas)
    def label(x,y,t,size=22,c='#edf5fa',anchor='lm'):
        draw.text((x,y),t,font=ImageFont.truetype(font,size),fill=c,anchor=anchor)
    muted,accent = '#adbed0','#7dd7df'
    label(54,57,'Buck converter   /   Steady-state temperature',44)
    label(55,120,f"{a['line_V']:g} V in     •     3.32 V out     •     5 W load     •     500 kHz     •     {a['ambient_C']:g} °C ambient",26,muted)
    label(1495,60,'M5   /   '+a['model'],23,accent,'rm')
    top = a['surface'][0]
    lo,hi = 5*np.floor(top.min()/5),5*np.ceil(top.max()/5)
    palette = np.array([[28,47,105],[74,61,154],[159,54,139],[222,71,88],
                        [249,133,42],[254,201,72],[255,247,179]])
    def color(values):
        x = np.linspace(lo,hi,len(palette))
        return np.stack([np.interp(values,x,v) for v in palette.T],axis=-1).astype('uint8')
    label(55,188,'Top surface   /   24 × 16 mm',25)
    label(1015,188,'Temperature in °C',22,muted,'rm')
    canvas.paste(Image.fromarray(color(top)).resize((960,640),Image.Resampling.NEAREST),(55,225))
    for name,(x,y,u,v,_) in CONTACTS.items():
        draw.rectangle((55+40*x,225+40*y,55+40*u,225+40*v),outline='#ffffff',width=3)
        cx = 55+20*(x+u)
        draw.line((cx,225+40*y,cx,210+40*y),fill='white',width=2)
        label(cx,190+40*y,name,23,anchor='mm')
    for x in (10.5,11.5):
        for y in (5.5,6.5):
            draw.ellipse((49+x*40,219+y*40,61+x*40,231+y*40),outline='#303040',width=3)
    gradient = np.tile(np.linspace(lo,hi,960),(16,1))
    canvas.paste(Image.fromarray(color(gradient)),(55,893))
    for i,v in enumerate(np.linspace(lo,hi,6)):
        label(55+i*192,931,f'{v:g}',19,muted,'mm')
    label(1070,192,'Peak board surface',24,muted)
    label(1068,260,f'{top.max():.1f} °C',57)
    label(1070,352,'Internal temperatures',25,accent)
    for i,name in enumerate(('IC junction','L1 winding','Input bank','Output bank')):
        label(1070,412+i*54,name,23)
        label(1493,412+i*54,f"{a['state'][4+i]:.1f} °C",25,anchor='rm')
    label(1070,661,'Total board heat',23,muted)
    label(1493,661,f"{1000*a['watts']:.1f} mW",25,anchor='rm')
    draw.line((1070,713,1493,713),fill='#42566b')
    for i,t in enumerate(('Assumed two-layer test board','Four plated vias (circles)',
                          'Cooling per face  10 W/m²K','Synthetic package resistances',
                          'No hardware validation')):
        label(1070,753+41*i,t,21,muted)
    canvas.save(path)


if __name__=='__main__':
    from argparse import ArgumentParser
    from parts5 import Candidate
    from electro5 import LocalEngine
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('output')
    parser.add_argument('font',nargs='?',default='DejaVuSans.ttf')
    parser.add_argument('--candidate',action='store_true')
    args = parser.parse_args()
    engine = Candidate if args.candidate else LocalEngine
    render(verify(fixture(),level='final',engine=engine),args.output,args.font)
