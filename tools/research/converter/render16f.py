# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the saved parent with its last solved descendant."""
from pathlib import Path
import sys

from render16e import draw,Image,ImageDraw,S,BG,INK,SUB,font,TOP,BOT,BODY_COLOR
from kit13 import read


def render(source,out):
    report = read(out/'changes.json')
    original = report['initial']
    key = original['name']
    child = next(k for k,x in reversed(list(report.items())) if k!='initial' and 'values' in x and not x['flags'])
    name = read(source/(key+'.json'))['layout']
    im = Image.new('RGB',(S*2540,S*1310),BG)
    d = ImageDraw.Draw(im)
    def text(x,y,s,size,col=INK):
        d.text((S*x,S*y),s,font=font(size,True),fill=col,anchor='lm')
    text(45,47,'HaslamPCB    /    Routed neighborhood evolution',36)
    for xx,col,title in [(1465,TOP,'Top copper'),(1800,BOT,'Bottom copper'),(2200,BODY_COLOR,'Components')]:
        d.rectangle((xx*S,36*S,(xx+34)*S,60*S),fill=col)
        text(xx+47,47,title,28,SUB)
    for x,folder,layout,label,row in [(45,source,name,'M16e parent',original),
                                        (1295,out,child,'M16f descendant',report[child])]:
        info = read(folder/(layout+'.route'))
        values = row['values']
        g = row['geometry']
        text(x,124,label+'    /    '+info['model']['card']['mpn'],40)
        text(x,180,'%.1f mm routed     %d vias     %d width steps' % (g['length_mm'],g['vias'],g['steps']),30,SUB)
        draw(folder,dict(layout=layout,board=layout+'.kicad_pcb',sha=info['sha'],id=layout),d,x,220,model=info['model'])
        text(x,1262,'%.4f W      %.2f mV      %.2f ' % (values[0],values[1]*1000,values[2])+'\u00b0C peak',33)
    for width,file in [(3048,'comparison.png'),(1270,'preview.png')]:
        im.resize((width,round(width*1310/2540)),Image.Resampling.LANCZOS).save(out/file)


if __name__=='__main__':
    render(*map(Path,sys.argv[1:]))
