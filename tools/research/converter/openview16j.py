# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Inspect the largest geometric opening on a matched, lower-loss board."""
from pathlib import Path
import sys
from collections import Counter
from math import dist
import shapely as sh
from fab11 import shape_board,Process
from render15d import Image,ImageDraw,font,S,BG,BOARD,TOP,BOT,INK,SUB,load,read
from evolve16d import tracks_of
from shift16j import squares


def changes(a,b):
    before,after = Counter(tracks_of(a)),Counter(tracks_of(b))
    new = list((after-before).elements())
    for t in (before-after).elements():
        branch = [q for q in new if q.net==t.net and q.layer==t.layer]
        for x in branch:
            if t.a!=x.a:
                continue
            for z in branch:
                if z.b!=t.b:
                    continue
                for y in branch:
                    if x.b==y.a and y.b==z.a and t.width<y.width:
                        yield squares([t])-squares([x,y,z]),t,y


def render(root,side=False):
    rows = read(root/'offsets.json')
    jobs = [x for x in rows if x['status']=='paired' and x['base']['copper_W']>x['offset']['copper_W']]
    options = []
    for x in sorted(jobs,key=lambda r:r['offset']['copper_W']-r['base']['copper_W']):
        paths = [root/'offsets'/(x['rail']+'-'+x['key']+'-'+k+'.kicad_pcb') for k in ('base','offset')]
        boards = list(map(load,paths))
        changed = list(changes(*boards))
        for gain,a,b in changed:
            shift = a.line().distance(b.line())
            options.append((gain*shift,x,paths,boards,a,b))
        if changed and not side:
            _,a,b = max(changed)
            break
    if side:
        _,x,paths,boards,a,b = max(options,key=lambda u:u[0])
    center = b.line().centroid.coords[0]
    length = dist(a.a,a.b)
    scale = S*400/max(6,length)
    im = Image.new('RGB',(S*1280,S*610),BG)
    def label(x,y,s,size=20,col=INK):
        ImageDraw.Draw(im).text((S*x,S*y),s,font=font(size,True),fill=col,anchor='lm')
    layer = ['F.Cu','B.Cu'][a.layer]
    label(20,31,'Matched copper   /   '+x['rail']+'   /   '+a.net+'   /   '+layer+'   /   '+x['key'],24)
    for j,(path,board,t) in enumerate(zip(paths,boards,(a,b))):
        pane = Image.new('RGB',(S*610,S*440),BOARD)
        d = ImageDraw.Draw(pane)
        def xy(pt):
            return (round(305*S+scale*(pt[0]-center[0])),round(220*S+scale*(pt[1]-center[1])))
        _,cu,*_ = shape_board(path,Process(),board=board)
        for (net,z),parts in cu.items():
            if z==layer:
                for g in sh.get_parts(parts):
                    d.polygon(list(map(xy,g.exterior.coords)),fill=(BOT if t.layer else TOP) if net==t.net else '#758499')
                    for ring in g.interiors:
                        d.polygon(list(map(xy,ring.coords)),fill=BOARD)
        for via in board.vias:
            d.circle(xy((via.x,via.y)),scale*via.drill/2,fill=BOARD)
        d.line([xy(t.a),xy(t.b)],fill='white',width=S*2)
        im.paste(pane,(S*(20+630*j),S*107))
        label(20+630*j,79,('Fixed centerline' if not j else 'Offset centerline')+'   /   %.2f mm wide'%t.width)
        label(20+630*j,576,'Whole-board peak copper loss   %.2f mW'%(x[('base','offset')[j]]['copper_W']*1000),19,SUB)
    name = 'shift' if side else 'opening'
    im.save(root/(name+'.png'))
    im.resize((1280,610),Image.Resampling.LANCZOS).save(root/(name+'.preview.png'))
    print(x['key'],a,b)


if __name__=='__main__':
    render(Path(sys.argv[1]))
    render(Path(sys.argv[1]),True)
