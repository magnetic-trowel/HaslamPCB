# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Render actual cold-checked candidates and matched search histories."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import csv,sys
import numpy as np
from compare16y import ARMS,read,save,require
from winners16r import render
from render15d import Image,ImageDraw,font,BG,S,INK,SUB


def plot(root,results,arms=ARMS):
    limit = results['limit']
    im = Image.new('RGB',(S*1500,S*880),BG)
    pen = ImageDraw.Draw(im)
    def label(x,y,s,size=22,color=INK,anchor='lm'):
        pen.text((round(S*x),round(S*y)),s,font=font(size,True),fill=color,anchor=anchor)
    def line(points,c,width=1):
        pen.line([(round(x*S),round(y*S)) for x,y in points],fill=c,width=S*width)
    colors = ['#126aa3','#b55709','#007e65']
    label(40,46,'HaslamPCB    /    Matched refinement histories',34)
    for i,(arm,col) in enumerate(zip(arms,colors)):
        label(864+i*210,46,'M16o.'+arm,25,col)
        line([(824+i*210,46),(854+i*210,46)],col,5)
    cases = list(results['cases'].values())
    entries = [case['arms'][v] for case in cases for v in arms]
    start = max(a['setup'] for a in entries)
    times = sorted({start,limit,*[p['t'] for a in entries for p in a['curve'] if p['t']>start]})
    def at(curve,t):
        return next(p for p in reversed(curve) if p['t']<=t)
    for i,(metric,title) in enumerate([('loss','Best loss   /   mW'),('noise','Best pickup   /   mV'),
                                       ('coverage','Shared loss–pickup area   /   %')]):
        y = 125+238*i
        label(40,y,title,24)
        scale = 100 if metric=='coverage' else 1000
        values = np.array([[np.mean([at(c['arms'][v]['curve'],t)[metric] for c in cases])*scale
                            for t in times] for v in arms])
        lo,hi = values.min(),values.max()
        if hi==lo:
            hi += 1.
        xx = lambda t:142+1300*t/limit
        yy = lambda q:y+180-138*(q-lo)/(hi-lo)
        for value in np.linspace(lo,hi,3):
            label(130,yy(value),f'{value:.2f}',20,SUB,'rm')
            line([(142,yy(value)),(1442,yy(value))],'#c8d4df')
        for t in np.arange(0,limit+1,60):
            line([(xx(t),y+42),(xx(t),y+180)],'#d8e2ed')
            if i==2:
                label(xx(t),y+207,str(int(t)),19,SUB,'mm')
        for row,col in zip(values,colors):
            points = [(xx(times[0]),yy(row[0]))]
            for j,t in enumerate(times[1:],1):
                points.extend([(xx(t),yy(row[j-1])),(xx(t),yy(row[j]))])
            line(points,col,4)
    label(40,852,'Seconds per arm   ·   Mean across matched cases after all initial screens   ·   Lower loss and pickup, higher coverage',21,SUB)
    im.resize((1500,880),Image.Resampling.LANCZOS).save(root/'progress.png')


def report(root,arms=ARMS,sampled=False):
    r = read(root/'curves.json')
    plot(root,r,arms)
    winners = {}
    roles = []
    allrows = []
    for v in arms:
        for axis,title in [('loss','Lowest loss'),('noise','Lowest pickup')]:
            role = v+'-'+axis
            roles.append((role,title,1))
            for topology in ['boost','crossing']:
                pool = []
                for name,case in r['cases'].items():
                    if not name.startswith(topology+'-'):
                        continue
                    d = root/(name+'-'+v)
                    key = case['arms'][v]['leaders'][axis]
                    if sampled and not (d/(key+'.direct')).exists():
                        continue
                    j = read(d/'race.json')
                    x = read(d/(key+'.direct'))
                    data = read(d/(key+'.json'))
                    route = read(d/(data['layout']+'.route'))
                    result = dict(name=d.name,id=key,layout=route['name'],host=j['host']['site'],
                                condition=j['host'],pose=x['pose'],spec=j['spec'],stack=route['stack'],
                                controller=data['model']['card']['mpn'],board=x['board'],sha=x['sha'],
                                full=x['full']['metrics'],loss_split=x['full']['loss_split'],
                                resources=j['bank'][key]['resources'],elapsed=j['bank'][key]['elapsed'])
                    pool.append(result)
                    allrows.append(dict(version=v,axis=axis,case=name,key=key,elapsed=result['elapsed'],
                                        **result['full'],**result['resources'],copper_W=result['loss_split']['copper_W']))
                label = 'loss_W' if axis=='loss' else 'noise_V'
                winners[topology+'-'+role] = min(pool,key=lambda x:x['full'][label])
            render(root,'M16o.'+v,winners=winners,roles=[roles[-1]])
    for name,case in r['cases'].items():
        topology,seed,_,*slot = name.split('-')
        seed = '-'.join([seed]+slot)
        role = 'compromise-'+seed
        v = case['compromise']['arm']
        key = case['compromise']['key']
        d = root/(name+'-'+v)
        if sampled and not (d/(key+'.direct')).exists():
            continue
        j = read(d/'race.json')
        x = read(d/(key+'.direct'))
        data = read(d/(key+'.json'))
        route = read(d/(data['layout']+'.route'))
        label = ('Boost' if topology=='boost' else 'Buck-boost')+'   M16o.'+v
        winners[topology+'-'+role] = dict(name=d.name,id=key,layout=route['name'],host=j['host']['site'],
                              condition=j['host'],pose=x['pose'],spec=j['spec'],stack=route['stack'],label=label,
                              controller=data['model']['card']['mpn'],board=x['board'],sha=x['sha'],
                              full=x['full']['metrics'],loss_split=x['full']['loss_split'],
                              resources=j['bank'][key]['resources'],elapsed=j['bank'][key]['elapsed'])
        if all(t+'-'+role in winners for t in ['boost','crossing']):
            roles.append((role,'Loss and pickup',1))
            render(root,'Compromise',winners=winners,roles=roles[-1:])
    if sampled:
        for axis,title in [('loss','Lowest loss'),('noise','Lowest pickup')]:
            role = 'pooled-'+axis
            metric = 'loss_W' if axis=='loss' else 'noise_V'
            for topology,label in [('boost','Boost'),('crossing','Buck-boost')]:
                v = min(arms,key=lambda a:winners[topology+'-'+a+'-'+axis]['full'][metric])
                row = winners[topology+'-'+v+'-'+axis]
                winners[topology+'-'+role] = dict(row,label=label+'   M16o.'+v)
            roles.append((role,title,1))
            render(root,'Matched hosts',winners=winners,roles=roles[-1:])
    save(root/'leaders.json',winners)
    with (root/'finalists.csv').open('w',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(allrows[0]))
        w.writeheader()
        w.writerows(allrows)
    with ZipFile(root/'winners.zip','w',ZIP_DEFLATED) as z:
        for f in ['finalists.csv','leaders.json','curves.json','audit.json','progress.png','profile.json']:
            z.write(root/f,f)
        if sampled:
            if (root/'duty.json').exists():
                z.write(root/'duty.json','duty.json')
            for f in ('sample.json','summary.json'):
                z.write(root/f,f)
        for role,_,_ in roles:
            z.write(root/(role+'.png'),role+'.png')
        for tag,x in winners.items():
            z.write(root/x['name']/x['board'],tag+'.kicad_pcb')


if __name__=='__main__':
    report(Path(sys.argv[1]))
