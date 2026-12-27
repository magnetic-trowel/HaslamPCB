# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent vendor comparisons, matched M18e baseline, and checksummed board exports."""
from zipfile import ZipFile,ZIP_DEFLATED
from sys import argv
from pathlib import Path
import numpy as np
from report18c import draw,Image,ImageDraw,font,INK,SUB,BG,TOP,BOT,BODY_COLOR,S
from audit18f import resolve,export,read,save,file_hash,PARTS,waveform,require
from model18f import electrical,profile,prepare
from provider18f import choices


def comparisons(root):
    def vendor(name):
        return {(x['part'],x['v'],x['mA']):x for x in read(root/(name+'.json'))}
    records = vendor('vendor')
    for k,x in vendor('retry').items():
        if 'error' not in x:
            records[k] = dict(x,retry=True)
    out = []
    for (part,v,ma),r in records.items():
        if 'error' in r:
            out.append(r)
            continue
        a = next(a for a in PARTS.values() if a.get('vendor')==part)
        item = dict(r,calibration=part=='TPS628437' and v==3.6 and ma==5)
        for label,adjust in [('initial',False),('final',True)]:
            z = waveform(a['mpn'],a['uH'],v,ma,adjust)[0]
            item[label] = dict(peak_A=z['peak'],rms_A=(z['bh']+z['bl'])**.5,rate_Hz=z['rate'],mean_V=1.8)
        out.append(item)
    return out


def render(dest,rows,milestone='M18f'):
    im = Image.new('RGB',(3790*S,1470*S),BG)
    d = ImageDraw.Draw(im)
    def line(x,y,msg,size=32,bold=False,color=INK):
        d.text((x*S,y*S),msg,font=font(size,bold),anchor='lm',fill=color)
    line(45,60,f'HaslamPCB    /    {milestone}    ·    2–4.3 V to 1.80 V',43,True)
    for i,(col,tag) in enumerate([(TOP,'Top'),(BOT,'Bottom'),(BODY_COLOR,'Components'),('#8f4844','Top fill'),('#245479','Bottom fill')]):
        x = 2050+i*345
        d.rectangle([x*S,45*S,(x+30)*S,75*S],fill=col)
        line(x+46,60,tag,30)
    for i,(path,b,p,x) in enumerate(rows):
        left = 45+i*1250
        m = x['metrics']
        a = x['design']
        line(left,144,x.get('heading',a['part']),43,True)
        line(left,203,f"{a['coil']}    ·    {a['cout']} µF nominal output",32,False,SUB)
        draw(im,d,path,b,p,left,True)
        line(left,1312,x.get('caption',f"{x['efficiency']:.2%}    ·    {m['loss_W']*1e3:.3f} mW loss    ·    {m['area_mm2']:.0f} mm²"),34,True)
    line(45,1415,'5 / 25 / 50 mA for 80 / 15 / 5%    ·    Worst sampled line    ·    Typical curve estimates    ·    Research only',30,False,SUB)
    for name,width in [('winners',3790),('preview',1516)]:
        im.resize((width,int(width*1470/3790)),Image.Resampling.LANCZOS).save(dest/(name+'.png'))


def package(root):
    base = root/'modern'
    cfg = read(base/'input.json')
    audit = read(base/'audit.json')
    ledger = read(base/'ledger.json')
    save(base/'preset-profile.json',cfg['raw'])
    s = profile(cfg['raw'])
    ref = read(root/'cell/audit.json')
    old = read(root/'cell/ledger.json')
    k,t = ref['selection']['front'][0].split('|')
    original = old[k]['alternatives'][t]
    mean = sum(w*ma*.0018 for ma,w in s['loads'])
    out = root/'boards'
    out.mkdir(exist_ok=True)
    rows = []
    summary = dict(release=False,electrical=electrical(s),timing=read(root/'timing.json'),brief=cfg['raw'],search=read(base/'clock.json'),
        baseline=dict(clock=read(root/'cell/clock.json'),part=original['part'],metrics=original['metrics'],
            attempts=ref['attempts'],distinct=ref['distinct'],checks=ref['spice_cases']),
        held=cfg['held'],screen=cfg['screen'],winners={},audit={k:v for k,v in audit.items() if k!='front'},
        front=len(audit['front']),vendor=comparisons(root),startup=read(root/'startup.json'))
    for part,key in audit['leaders'].items():
        require(any(x['key']==key for x in audit['checks']),'unaudited leader')
        b,x = resolve(ledger,key)
        path = out/(part+'.kicad_pcb')
        p = export(base,path,b,x['design'])
        m = x['metrics']
        plan = prepare(s,x['design'])
        losses = plan['losses'][:,0]+np.einsum('ijk,jk->i',plan['mats'],b['R'])
        z = dict(x,id=key,efficiency=mean/(mean+m['loss_W']),histogram_efficiency=mean/(mean+m['battery_W']),
                 line_efficiencies={float(v):mean/(mean+l) for v,l in zip(plan['lines'],losses)},
                 sha=file_hash(path),bom={k:v['value'] for k,v in p.items()})
        summary['winners'][part] = z
        rows.append((path,dict(b,layout=dict(b['layout'],sha=z['sha'])),p,z))
        print(part,key,z['efficiency'],z['histogram_efficiency'],m['loss_W'],m['area_mm2'],flush=True)
    require(choices(base)['choices'][0]['id']==audit['front'][0],'CLI winner mismatch')
    render(out,rows)
    save(out/'evidence.json',summary)
    with ZipFile(root/'M18f.zip','w',ZIP_DEFLATED) as z:
        for p in out.iterdir():
            if p.suffix in ('.png','.json','.kicad_pcb'):
                z.write(p,p.name)
        for p in (Path('catalog18f.json'),Path('../../../docs/research/physics/converter-m18f.md'),root/'vendor.json',
                  root/'startup.json',root/'retry.json',root/'alternate.json',base/'ledger.json',base/'summary.json',base/'input.json'):
            if p.exists():
                z.write(p,p.name)


if __name__=='__main__':
    package(Path(argv[1]))
