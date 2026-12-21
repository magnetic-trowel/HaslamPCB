# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Profile champions from verified exports. Render the actual KiCad copper."""
import sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from render16e import draw,read,save,require,file_hash,Image,ImageDraw,font,INK,SUB,BG,BOARD,TOP,BOT,BODY_COLOR,S
from math import isclose
from itertools import combinations


def library(root,rail):
    pool = {}
    for d in sorted(root.glob(rail+'-*')):
        result = read(d/'joint.json')
        for k in result['ranked']:
            x = result['records'][k]
            m = x['metrics']
            worst = 1.
            for pt in x['duty']['points']:
                idle,full = pt['states']
                require(idle['power_W']==.1 and idle['fraction']==.95 and isclose(full['fraction'],.05),
                        'unexpected load profile')
                out = 1.9+full['power_W']
                eta = out/(out+19*idle['bounds_W'][1]+full['bounds_W'][1])
                require(isclose(eta,pt['efficiency'],abs_tol=1e-12),'cycle mismatch')
                worst = min(eta,worst)
            require(isclose(worst,m['cycle_efficiency'],abs_tol=1e-12),'worst mismatch')
            pool[d.name+'/'+k] = m
    def best(axis):
        return min(pool,key=lambda k:pool[k][axis])
    screen_key = best('cycle_loss_W')
    confirmed = {} if rail=='stepdown' else read(root/'confirmed.json')
    if confirmed:
        require(screen_key in confirmed,'champion not confirmed')
    k = max(pool.keys() & confirmed.keys(),key=lambda x:(confirmed[x]['duty']['worst'],x),default=screen_key)
    d,name = k.split('/')
    folder = root/d
    j = read(folder/'joint.json')
    r = j['records'][name]
    export = j['exports'][name]
    route = read(folder/(r['layout']+'.route'))
    duty = confirmed[k]['duty'] if confirmed else r['duty']
    points = duty['points']
    rated = best('loss_W')
    pessimistic = best('cycle_high_W')
    change = dict(screen_leader=screen_key,rated_leader=rated,upper_leader=pessimistic,n=len(pool),
            gain_W=pool[rated]['cycle_loss_W']-pool[k]['cycle_loss_W'],
            rated_cost_W=pool[k]['loss_W']-pool[rated]['loss_W'],
            upper_cost_W=pool[k]['cycle_high_W']-pool[pessimistic]['cycle_high_W'])
    for axis in ('loss_W','cycle_high_W'):
        change[axis+'_inversions'] = sum((x[axis]-y[axis])*(x['cycle_loss_W']-y['cycle_loss_W'])<0
                                       for x,y in combinations(pool.values(),2))
    controller = export.get('controller') or r['model']['card']['mpn']
    return dict(folder=d,id=name,board=export['board'],sha=export['sha'],layout=r['layout'],
                stack=route['stack'],controller=controller,metrics=dict(pool[k],**duty['metrics']),tradeoff=change,
                point=min(points,key=lambda p:p['efficiency']))


def render(root,version='M17b'):
    import buck16b
    from study17b import verify
    if version=='M17c':
        from study17c import verify
    specs = verify(root)['briefs'][0:6:2]
    winners = {}
    im = Image.new('RGB',(S*3790,S*1400),BG)
    d = ImageDraw.Draw(im)
    def text(x,y,t,size,color=INK,bold=False):
        d.text((x*S,y*S),t,fill=color,font=font(size,bold),anchor='lm')
    text(45,48,'HaslamPCB    /    '+version+'      ·      Best estimated cycle efficiency',40,INK,True)
    text(1700,48,'95% at 0.1 W     /     5% at full load',34,SUB)
    for x,col,label in [(2700,TOP,'Top copper'),(3010,BOT,'Bottom copper'),(3400,BODY_COLOR,'Components')]:
        d.rectangle((S*x,34*S,S*(x+32),62*S),fill=col)
        text(x+48,47,label,31)
    for i,(rail,title) in enumerate([('stepdown','Buck'),('boost','Boost'),('crossing','Buck-boost')]):
        r = winners[rail] = library(root,rail)
        spec = specs[i]['scenario']
        x = 45+1250*i
        text(x,126,title+'   /   %g–%g V to %g V at %g A'%(*spec['vin_V'],spec['vout_V'],spec['rated_A']),40,INK,True)
        text(x,185,r['controller']+'    /    '+r['stack']+'    /    '+r['layout'],31,SUB)
        folder = root/r['folder']
        footprints = None
        if not i:
            _,models = buck16b.restore(folder)
            route = read(folder/(r['layout']+'.route'))
            footprints = models[route['model']]['app']['parts']
        draw(folder,r,d,x,228,footprints=footprints)
        p = r['point']
        for j,(label,value) in enumerate([('CYCLE',p['efficiency']),('IDLE',p['idle_efficiency']),('FULL',p['active_efficiency'])]):
            text(x+j*395,1277,label,26,SUB,True)
            text(x+j*395+165,1277,f'{value:.2%}',37,INK,True)
        text(x,1346,f"Mean loss  {1000*p['loss_W']:.2f} mW     /     {p['vin_V']:g} V     /     Limiting modeled corner     /     Research only",26,SUB)
    save(root/'winners.json',winners)
    im.resize((3790,1400),Image.Resampling.LANCZOS).save(root/'winners.png')
    im.resize((1516,560),Image.Resampling.LANCZOS).save(root/'preview.png')
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        for name,r in winners.items():
            p = root/r['folder']/r['board']
            require(file_hash(p)==r['sha'],'changed artwork')
            z.write(p,name+'.kicad_pcb')
        for name in ('winners.json','winners.png','freeze.json'):
            z.write(root/name,name)


if __name__=='__main__':
    render(Path(sys.argv[1]))
