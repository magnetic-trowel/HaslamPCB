# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Top views from verified exports. Keep all orientations and copper layers."""
from pathlib import Path
import sys
from zipfile import ZipFile,ZIP_DEFLATED

from render15d import Image,ImageDraw,font,INK,SUB,BG,BOARD,TOP,BOT,BODY_COLOR,S
from board15 import file_hash,load,saved_fills,require
from package15b import parts
from kit13 import read,save
from evolve16d import body,shapes,check_angles
from compare16e import source


def draw(folder,r,d,x,y,components=True,*,model=None,mapping=None,footprints=None):
    export = folder/r['board']
    require(file_hash(export)==r['sha'],'stale board')
    b = load(export)
    info = read(folder/(r['layout']+'.route'))
    check_angles(b,info.get('angles',{}))
    p = footprints or parts(model or read(folder/(r['id']+'.json'))['model'])
    def xy(pos):
        return round(S*(x+20*(pos[0]-10))),round(S*(y+20*(pos[1]-10)))
    if mapping is None:
        d.rectangle([xy((10,10)),xy((70,60))],fill=BOARD)
    else:
        xy = mapping
    for l,col in [('B.Cu',BOT),('F.Cu',TOP)]:
        for _,layer,g in saved_fills(export):
            if l==layer:
                d.polygon([xy(pt) for pt in g.exterior.coords],fill=col)
                for ring in g.interiors:
                    d.polygon([xy(pt) for pt in ring.coords],fill=BOARD)
        for t in b.tracks:
            if t.layer!=l:
                continue
            require(t.mid is None,'unexpected arc')
            w = round(20*t.width*S)
            a,z = xy(t.start),xy(t.end)
            d.line([a,z],fill=col,width=w)
            for u,v in (a,z):
                d.ellipse((u-w/2,v-w/2,u+w/2,v+w/2),fill=col)
    for via in b.vias:
        a,c = xy((via.x,via.y))
        for dia,col in [(via.size,BOT),(via.size*.8,TOP),(via.drill,BOARD)]:
            radius = S*10*dia
            d.ellipse((a-radius,c-radius,a+radius,c+radius),fill=col)
    for f in b.footprints:
        for _,g,_ in shapes(p[f.ref],(f.x,f.y),f.rot):
            d.polygon([xy(pt) for pt in g.exterior.coords],fill=TOP)
    if not components:
        return
    for f in b.footprints:
        g = body(p[f.ref],(f.x,f.y),f.rot).buffer(-.06,join_style=2)
        a,c = xy((f.x,f.y))
        d.polygon([xy(pt) for pt in g.exterior.coords],fill=BODY_COLOR,outline=BOARD,width=2*S)
        size = 23 if f.ref[0] in 'ULJ' else 16
        d.text((a,c),f.ref,font=font(size,True),fill=BOARD,anchor='mm',
               stroke_width=S,stroke_fill=BODY_COLOR)


def panel(winners,label,path,components=True,revision='M16e'):
    im = Image.new('RGB',(S*2540,S*1310),BG)
    d = ImageDraw.Draw(im)
    def text(x,y,s,size,col=INK,bold=False):
        d.text((x*S,y*S),s,font=font(size,bold),fill=col,anchor='lm')
    text(45,47,'HaslamPCB    /    '+revision+'    /    '+label,36,INK,True)
    for xx,col,title in [(1465,TOP,'Top copper'),(1800,BOT,'Bottom copper'),(2200,BODY_COLOR,'Components')]:
        if not components and title=='Components':
            continue
        d.rectangle((xx*S,36*S,(xx+34)*S,60*S),fill=col)
        text(xx+47,47,title,28,SUB,True)
    for i,(folder,r) in enumerate(winners):
        x = 45+i*1250
        spec = read(folder/'input.json')['spec'] if (folder/'input.json').exists() else None
        title = ['Boost    /    5-9 V to 12 V, 1 A','Buck-boost    /    8-16 V to 12 V, 2 A'][i]
        if spec and len(spec.get('vin_V',[]))==2 and 'vout_nominal_V' in spec and 'current_out_A' in spec:
            title = ('Boost' if i==0 else 'Buck-boost')+'    /    %g-%g V to %g V, %g A' % (
                *spec['vin_V'],spec['vout_nominal_V'],spec['current_out_A'])
        text(x,124,r.get('title',title),40,INK,True)
        text(x,180,r['controller']+'    /    '+r.get('display',r['layout'])+'    /    '+r['stack']+'    /    '+str(r['vias'])+' vias',30,SUB)
        draw(folder,r,d,x,220,components)
        text(x,1262,('%.2f%% min efficiency      %.3f W      %.1f mV      %.1f ' % (
            r['min_efficiency']*100,r['loss_W'],r['ripple_V']*1000,r['max_C']))+'\u00b0C peak',32,INK,True)
    im.resize((3048,1572),Image.Resampling.LANCZOS).save(path)
    im.resize((1270,655),Image.Resampling.LANCZOS).save(path.with_suffix('.preview.png'))


def render(old,root):
    choices = read(root/'frontier.json')['choices']
    winners = {}
    with ZipFile(root/'layouts.zip','w',ZIP_DEFLATED) as z:
        for r in choices:
            folder = root/('portfolio-'+r['rail']) if r['arm']=='portfolio' else source(old,r['arm'],r['rail'])
            require(file_hash(folder/r['board'])==r['sha'],'changed archive')
            for suffix in ('.kicad_pcb','.json','.cold'):
                name = r['id']+suffix
                z.write(folder/name,r['rail']+'/'+r['arm']+'/'+name)
            route = r['layout']+'.route'
            z.write(folder/route,r['rail']+'/'+r['arm']+'/'+route)
        z.write(root/'frontier.json','frontier.json')
        z.write(root/'comparison.csv','comparison.csv')
    for key,label in [('loss_W','Lowest loss'),('max_C','Lowest peak temperature'),
                      ('ripple_V','Lowest ripple'),('headroom_A','Highest current headroom'),
                      ('min_efficiency','Highest minimum efficiency')]:
        pair = []
        for name in ('boost','crossing'):
            # Select from the fresh verified frontier.
            folder = root/('portfolio-'+name)
            j = read(folder/'joint.json')
            def score(k):
                x = j['records'][k]['metrics']
                return -x['efficiency'] if key=='min_efficiency' else (-x[key] if key=='headroom_A' else x[key])
            k = min(j['front'],key=score)
            rec = j['records'][k]
            b = j['exports'][k]
            require(file_hash(folder/b['board'])==b['sha'],'stale winner')
            layout = read(folder/(rec['layout']+'.route'))
            m = rec['metrics']
            r = dict(id=k,layout=rec['layout'],controller=rec['model']['card']['mpn'],board=b['board'],
                     sha=b['sha'],stack=layout['stack'],vias=len(load(folder/b['board']).vias),
                     min_efficiency=m['efficiency'],loss_W=m['loss_W'],ripple_V=m['ripple_V'],
                     max_C=m['max_C'],headroom_A=m['headroom_A'],angles=layout.get('angles',{}))
            pair.append((folder,r))
        winners[key] = [r for _,r in pair]
        panel(pair,label,root/(key+'.png'))
        if key=='loss_W':
            panel(pair,'Copper only',root/'copper.png',False)
    ripple = []
    for rail in ('boost','crossing'):
        r = min((x for x in choices if x['rail']==rail),key=lambda x:x['ripple_V'])
        d = root/('portfolio-'+rail) if r['arm']=='portfolio' else source(old,r['arm'],rail)
        ripple.append((d,dict(r,display=('M16e ' if r['arm']=='portfolio' else 'M16d ')+r['layout'])))
    panel(ripple,'Pooled lowest ripple',root/'pooled-ripple.png')
    save(root/'winners.json',winners)
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        z.write(root/'winners.json','winners.json')
        for i,name in enumerate(('boost','crossing')):
            folder = root/('portfolio-'+name)
            for key in sorted({pair[i]['id'] for pair in winners.values()}):
                for suffix in ('.kicad_pcb','.json','.cold'):
                    z.write(folder/(key+suffix),name+'/'+key+suffix)
                route = read(folder/(key+'.json'))['layout']+'.route'
                z.write(folder/route,name+'/'+route)


if __name__=='__main__':
    render(*map(Path,sys.argv[1:]))
