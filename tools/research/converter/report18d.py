# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Render and package scored, value-correct substitutions from the M18d campaigns."""
from zipfile import ZipFile,ZIP_DEFLATED
from pathlib import Path
import sys
from compete18d import cohort,materialize,file_hash,read,save,require,digest
from supply18c import card
from report18c import draw,Image,ImageDraw,font,INK,SUB,BG,TOP,BOT,BODY_COLOR,S

NAMES = ['cell','logic','stepup','low']


def render(root,rows,small,goal='efficiency',*,revision='M18d',captions=None):
    im = Image.new('RGB',(3790*S,1470*S),BG)
    d = ImageDraw.Draw(im)
    def line(x,y,msg,size=32,bold=False,color=INK):
        d.text((x*S,y*S),msg,font=font(size,bold),anchor='lm',fill=color)
    line(45,60,'HaslamPCB    /    '+revision+'    ·    '+('2–4.3 V to 1.81 V' if small else '95/5 flybacks    ·    '+goal),43,True)
    for i,(col,tag) in enumerate([(TOP,'Top'),(BOT,'Bottom'),(BODY_COLOR,'Components'),('#8f4844','Top fill'),('#245479','Bottom fill')]):
        x = 2050+i*345
        d.rectangle([x*S,45*S,(x+30)*S,75*S],fill=col)
        line(x+46,60,tag,30)
    for i,(s,path,b,p,x) in enumerate(rows):
        left = 45+i*1250
        m = x['metrics']
        part = card(x['part'])['family']
        a = x['design']
        if small:
            heading = f"{part}   /   {a['uH']} µH"
            sub = captions[i] if captions else ['Loss leader · low-line regulation unresolved','Vendor-curve reference inductance','M18c controller'][i]
            label = f"{m['efficiency']:.2%}    ·    {m['loss_W']*1e3:.3f} mW    ·    {1e3*m['ripple_bound_V']:.1f} mV ripple bound"
        else:
            heading = '%g–%g V   /   %g V at %g W'%(*s['vin_V'],s['vout_V'],s['rated_W'])
            w = a['winding']
            sub = f"{part}    ·    {w['series']} × {w['construction']}    ·    {a['units']} × 100 µF"
            label = f"{m['cycle_efficiency']:.2%}    ·    {m['cycle_loss_W']*1e3:.2f} mW    ·    {m['max_C']:.1f} °C peak"
        line(left,144,heading,43,True)
        line(left,203,sub,32,False,SUB)
        draw(im,d,path,b,p,left,small)
        line(left,1312,label,34,True)
    note = ('5 / 25 / 50 mA for 80 / 15 / 5%    ·    First two use identical copper' if small else
            '0.1 W for 95%, rated for 5%    ·    Purple shows the reserved barrier')
    if small and captions:
        note = '5 / 25 / 50 mA for 80 / 15 / 5%    ·    Ranked by stressed loss'
    line(45,1415,note+'    ·    Worst-line estimates    ·    Research only',30,False,SUB)
    name = 'buck' if small else 'flyback' if goal=='efficiency' else goal
    for suffix,width in [('',3790),('-preview',1516)]:
        im.resize((width,int(width*1470/3790)),Image.Resampling.LANCZOS).save(root/(name+suffix+'.png'))


def package(root):
    out = root/'boards'
    out.mkdir(exist_ok=True)
    evidence,rows,area,cool = {},[],[],[]
    for name in NAMES:
        base = root/name
        a = read(base/'audit.json')
        require('checks' in a,'missing independent replay')
        boards,plans = cohort(base)
        small = name=='cell'
        result = {k:v for k,v in a.items() if k not in ('front','leaders')}
        result.update(front_size=len(a['front']),transients=read(base/'transients.json'),
                      leaders={},seed=read(base/'input.json')['seed'])
        result['search_clock'] = read(base/('clock.json' if small else 'winding-clock.json'))
        if small:
            result['dropout'] = read(base/'dropout.json')
            require(len(result['dropout'])==12,'incomplete low-line probes')
        for group,x in a['leaders'].items():
            result['leaders'][group] = dict(key=x['key'],metrics=x['metrics'],controller_hash=digest(card(x['part'])))
        highlights = [next(iter(a['leaders'].values()))]
        require(highlights[0]['group'] in result['transients'],'stale startup report')
        if small:
            highlights.extend(a['leaders'][k] for k in ('LTC3409EDD#PBF/2.2','LTC3549EDCB#TRPBF/4.7'))
        else:
            for axis in ('area_mm2','max_C'):
                def value(key):
                    k,t = key.split('|')
                    return boards[k]['alternatives'][t]['metrics'][axis]
                key = min(a['front'],key=value)
                k,t = key.split('|')
                entry = plans[k[0]]['choices'][t]
                highlights.append(dict(entry,group=axis,key=key,metrics=boards[k]['alternatives'][t]['metrics']))
                result['leaders'][axis] = dict(key=key,metrics=highlights[-1]['metrics'])
        for i,x in enumerate(highlights):
            require(any(t['key']==x['key'] for t in a['checks']),'unverified winner')
            path = out/f'{name}-{i+1}.kicad_pcb'
            b = boards[x['key'].split('|')[0]]
            p = materialize(base,path,a['spec'],b,x)
            sha = file_hash(path)
            (rows if small or i==0 else area if i==1 else cool).append((a['spec'],path,dict(b,layout=dict(b['layout'],sha=sha)),p,x))
            result['leaders'][x['group']].update(export=path.name,sha=sha,bom={k:v['value'] for k,v in p.items()})
        evidence[name] = result
    render(out,rows[:3],True)
    render(out,rows[3:],False)
    render(out,area,False,'area')
    render(out,cool,False,'temperature')
    save(out/'evidence.json',evidence)
    with ZipFile(root/'M18d.zip','w',ZIP_DEFLATED) as z:
        for file in out.iterdir():
            if file.suffix in ('.png','.json','.kicad_pcb'):
                z.write(file,file.name)
        for n in NAMES:
            for filename in ('audit','winding-plans','winding','transients','dropout'):
                f = root/n/(filename+'.json')
                if f.exists():
                    z.write(f,n+'/'+f.name)


if __name__=='__main__':
    package(Path(sys.argv[1]))
