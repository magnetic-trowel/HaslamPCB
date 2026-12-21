# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Select the host-attached extremes and recheck with all diffusion modes."""
from pathlib import Path
from math import radians,cos,sin
import sys
from render16e import draw,read,save,load,file_hash
from render15d import S,font,Image,ImageDraw,BG,INK,BOARD,TOP,BOT,SUB,BODY_COLOR
from attach16r import group
from joint16 import require

ROLES = [('efficiency','Best minimum efficiency',-1),('max_C','Lowest peak temperature',1),
         ('noise_V','Lowest internal pickup',1)]


def leaders(root,arm='regrow',*,jobs=None):
    runs = read(root/'loaded.json')['runs']
    if jobs is None:
        jobs = read(root/'manifest.json')
    result = {}
    for rail in ('boost','crossing'):
        candidates = []
        for name,r in runs.items():
            if r['rail']!=rail or r['arm']!=arm:
                continue
            for x in r['events']:
                if x['elapsed']<=r['hosts'][x['host']]['cutoff'] and not x['fast']['flags'] and not x['control']['flags']:
                    candidates.append((name,x))
        for k,title,sign in ROLES:
            name,x = min(candidates,key=lambda p:sign*p[1]['control']['metrics'][k])
            j = jobs[name]
            h = j['hosts'][x['host']]
            key = x['key']
            d = root/name
            info = group(d,[key],j['sites'],[h],True,all_modes=True)
            row = info['rows'][0]
            require(not row['full']['flags'] and row['pose']==x['pose'],'winner control mismatch')
            r = read(d/(key+'.json'))
            route = read(d/(r['layout']+'.route'))
            from joint16 import export
            if r.get('attachment_only'):
                export(d,key)
            result[rail+'-'+k] = dict(name=name,id=key,layout=r['layout'],host=x['host'],condition=h,
                       title=title,spec=j['spec'],controller=r['model']['card']['mpn'],stack=route['stack'],
                       board=key+'.kicad_pcb',sha=file_hash(d/(key+'.kicad_pcb')) if r.get('attachment_only') else read(d/(key+'.reference'))['sha'],pose=x['pose'],
                       fast=x['fast']['metrics'],control=x['control']['metrics'],full=row['full']['metrics'],loss_split=row['full']['loss_split'])
            save(root/'leaders.json',result)
            print(rail,k,name,key,x['host'],row['full']['metrics'][k],flush=True)


def render(root,version='M16o.5',*,winners=None,roles=ROLES):
    if winners is None:
        winners = read(root/'leaders.json')
    for axis,title,_ in roles:
        im = Image.new('RGB',(S*2540,S*1270),BG)
        d = ImageDraw.Draw(im)
        def text(x,y,s,sz,color=INK,bold=False):
            d.text((S*x,S*y),s,font=font(sz,bold),fill=color,anchor='lm')
        text(44,47,'HaslamPCB     /     '+version+'     /     '+title,36,INK,True)
        for x,col,label in [(1280,TOP,'Top copper'),(1540,BOT,'Bottom copper'),(1840,BODY_COLOR,'Components'),(2145,'#c19bff','Sensitive path')]:
            d.rectangle((S*x,34*S,S*(x+32),60*S),fill=col)
            text(x+43,46,label,26,SUB)
        for i,rail in enumerate(('boost','crossing')):
            r = winners[rail+'-'+axis]
            x = 45+1250*i
            folder = root/r['name']
            b = load(folder/r['board'])
            h = r['condition']
            low = min(p[1] for p in h['free_mm'])
            def uv(p):
                return round(S*(x+20*(p[0]-10))),round(S*(240+20*(p[1]-low)))
            pose = r['pose']
            a = radians(pose['angle_deg'])
            ox,oy = pose['offset_mm']
            def transform(p):
                u,v = p
                return uv((ox+cos(a)*u-sin(a)*v,oy+sin(a)*u+cos(a)*v))
            spec = r['spec']
            label = r.get('label','Boost' if not i else 'Buck-boost')
            text(x,120,label+'    /    %g–%g V to %g V, %g A'%(*spec['vin_V'],spec['vout_nominal_V'],spec['current_out_A']),38,INK,True)
            text(x,176,'%s   /   %s   /   %s vias   /   host %s · %02d'%(
                 r['controller'],r['stack'],len(b.vias),r['name'].split('-')[1],r['host']),29,SUB)
            d.rectangle((x*S,220*S,(x+1200)*S,980*S),fill='#293f55')
            d.polygon([uv(p) for p in h['free_mm']],fill=BOARD,outline='#668299',width=S*2)
            d.line([uv(p) for p in h['sensitive_mm']],fill='#c19bff',width=S*4)
            draw(folder,r,d,x,220,mapping=transform)
            m = r['full']
            values = [
                ('MIN EFFICIENCY',f"{m['efficiency']*100:.2f}%"),
                ('MAX LOSS',f"{m['loss_W']:.3f} W"),
                ('MAX RIPPLE',f"{1e3*m['ripple_V']:.1f} mV"),
                ('PEAK TEMP',f"{m['max_C']:.1f} °C")]
            if 'duty' in r:
                pt = r['duty']
                values = [('CYCLE EFF.',f"{100*pt['efficiency']:.2f}%"),
                          ('AT 0.1 W',f"{100*pt['idle_efficiency']:.2f}%"),
                          ('AT FULL LOAD',f"{100*pt['active_efficiency']:.2f}%"),
                          ('MEAN LOSS',f"{1000*pt['loss_W']:.1f} mW")]
            for j,(key,value) in enumerate(values):
                text(x+305*j,1035,key,24,SUB,True)
                text(x+305*j,1093,value,43,INK,True)
            if 'duty' in r:
                text(x,1172,'95%% at 0.1 W    /    5%% at rated load    /    %.3g V input    /    %.3g× stress    /    Model estimate'%(
                     pt['vin_V'],pt['stress']),25,SUB)
                continue
            text(x,1172,'Internal pickup %.3f mV    /    Host disturbance %.2f µV    /    Phase margin %.1f°'%(
                 1e3*m['noise_V'],1e6*m['victim_V'],m['phase_deg']),26,SUB)
        text(45,1235,'Top view    ·    Gray cutout is unavailable space    ·    All-mode numerical replay    ·    Research layouts',24,SUB)
        im.resize((2540,1270),Image.Resampling.LANCZOS).save(root/(axis+'.png'))
        im.resize((1270,635),Image.Resampling.LANCZOS).save(root/(axis+'.preview.png'))


if __name__=='__main__':
    directory = Path(sys.argv[1])
    if len(sys.argv)<3:
        leaders(directory)
    render(directory)
