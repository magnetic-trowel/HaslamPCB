# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Generate per-feature comparisons and top views from verified board files."""
import csv,sys
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
import shapely as sh
from board15 import saved_fills,shape_board,Process
from render16e import read,save,draw,load,file_hash,require,S,Image,ImageDraw,font,BG,INK,SUB,TOP,BOT,BODY_COLOR
from pareto10 import prune


def sections(d,base,choice):
    old = d/(read(d/(base['key']+'.json'))['layout']+'.kicad_pcb')
    _,_,pads,_,foil,_ = shape_board(old,Process())
    board = d/(choice['key']+'.kicad_pcb')
    new = load(board)
    fills = list(saved_fills(board))
    columns = ['id','net','kind','layer','a','b','length','width','area','mW','share_percent',
               'isolated_mW_per_A2_at_20C','nearest_pad','new_center_width_mm','new_fill_fraction',
               'new_drill_distance_mm','proposal']
    with (d/'sections.csv').open('w',newline='') as f:
        w = csv.DictWriter(f,fieldnames=columns,extrasaction='ignore')
        w.writeheader()
        total = base['split']['copper_W']*1000
        for row in sorted(base['rows'],key=lambda r:-(r['mW'] or 0)):
            r = dict(row)
            n,l = r['net'],r['layer']
            if r.get('a'):
                p = sh.Point(r['a'])
                peers = [k for k,(net,g) in pads.items() if net==n]
                if peers:
                    r['nearest_pad'] = min(peers,key=lambda k:p.distance(pads[k][1]))
            action = 'check contact spreading'
            if r['kind']=='track':
                a,b = r['a'],r['b']
                edge = sh.LineString([a,b])
                r['isolated_mW_per_A2_at_20C'] = 1.72e-2*r['length']/r['width']/foil[int(l=='B.Cu')]
                widths = [t.width for t in new.tracks if t.layer==l and t.net==n and
                          (set((tuple(a),tuple(b)))==set((tuple(t.start),tuple(t.end))))]
                r['new_center_width_mm'] = max(widths,default=None)
                g = sh.union_all([g for net,layer,g in fills if net==n and layer==l])
                r['new_fill_fraction'] = edge.intersection(g).length/edge.length
                action = ('recheck current sharing through fill' if r['new_fill_fraction'] else
                          'wider centerline' if widths and max(widths)>r['width'] else
                          'check displaced endpoints' if not widths else
                          'test free-side growth or parallel bypass')
            if r['kind'] in ('via','ring'):
                near = [p.distance(sh.Point(v.x,v.y)) for v in new.vias if v.net==n and p.distance(sh.Point(v.x,v.y))>.001]
                r['new_drill_distance_mm'] = min(near,default=None)
                action = 'check current split and both landings'
            if r['kind']=='fill':
                action = 'compare return extent and feedback coupling'
            if r['kind']=='mesh remainder':
                action = 'refine boundary simplification'
            if r['mW'] is not None:
                r['share_percent'] = r['mW']/total*100
            else:
                action = 'outside solved ports, obtain RMS current before resizing'
            w.writerow(dict(r,proposal=action))


def plot(d,entries,spec):
    im = Image.new('RGB',(S*2540,S*1360),BG)
    pen = ImageDraw.Draw(im)
    def text(x,y,s,size,color=INK):
        pen.text((S*x,S*y),s,font=font(size,True),fill=color,anchor='lm')
    text(45,50,'HaslamPCB    /    Loaded converter    /    %g–%g V to %g V, %g A'%(*spec['vin_V'],spec['vout_nominal_V'],spec['current_out_A']),37)
    for i,(title,color) in enumerate([('Top copper',TOP),('Bottom copper',BOT),('Components',BODY_COLOR)]):
        x = 1540+310*i
        pen.rectangle((x*S,34*S,(x+32)*S,66*S),fill=color)
        text(x+45,50,title,26,SUB)
    for j,(title,key,full,split) in enumerate(entries):
        x = 45+1250*(j%2)
        y = 100+620*(j//2)
        name = read(d/(key+'.json'))['layout']
        board = key+'.kicad_pcb'
        panel = dict(id=key,layout=name,board=board,sha=read(d/'exports.json')[key])
        text(x,y+27,title,32)
        text(x+710,y+27,'%.2f mW copper   ·   %d vias'%(split['copper_W']*1e3,len(load(d/board).vias)),29)
        def uv(pt):
            return (round(S*(x+(pt[0]-10)*20)),round(S*(y+58+(pt[1]-22)*20)))
        from render16e import BOARD
        pen.rectangle((S*x,S*(y+58),S*(x+1200),S*(y+535)),fill=BOARD)
        draw(d,panel,pen,x,y,mapping=uv)
        text(x,y+575,'%.2f%% efficiency     /     %.2f °C     /     %.3f mV pickup     /     %.2f mV ripple'%(
            full['efficiency']*100,full['max_C'],full['noise_V']*1e3,full['ripple_V']*1e3),26,SUB)
    im.resize((2540,1360),Image.Resampling.LANCZOS).save(d/'comparison.png')
    im.resize((1270,680),Image.Resampling.LANCZOS).save(d/'preview.png')


def heatmap(d,base,after):
    """Feature totals on the same scale. Overlapping primitives retain their assigned share."""
    im = Image.new('RGB',(S*2540,S*1020),BG)
    pen = ImageDraw.Draw(im)
    def text(x,y,s,size,color=INK,anchor='lm'):
        pen.text((S*x,S*y),s,font=font(size,True),fill=color,anchor=anchor)
    text(45,50,'Where the copper loss occurs    /    mW per feature',39)
    colors = ['#4f6377','#398eae','#54d4b3','#ffd263','#ff8b40','#ff4545']
    bins = [.05,.25,1.,3.,10.]
    for i,(col,label) in enumerate(zip(colors,['<0.05','0.05–0.25','0.25–1','1–3','3–10','≥10'])):
        x = 1260+i*204
        pen.rectangle((x*S,36*S,(x+25)*S,61*S),fill=col)
        text(x+35,50,label,25)
    for j,a in enumerate((base,after)):
        x = 45+j*1250
        board = d/(a['key']+'.kicad_pcb')
        text(x,126,('Original' if not j else 'Targeted vias')+'     /     %.2f mW'%(1000*a['split']['copper_W']),36)
        def uv(p):
            return (x+20*(p[0]-10))*S,(245+20*(p[1]-22))*S
        pen.rectangle((x*S,S*170,(x+1200)*S,S*830),fill='#152637')
        rows = sorted((r for r in a['rows'] if r['kind'] in ('track','via')),key=lambda r:r['mW'] or 0)
        for r in rows:
            col = colors[np.searchsorted(bins,r['mW'] or 0)] if r['mW'] is not None else '#344356'
            u,v = uv(r['a'])
            if r['kind']=='track':
                w = max(2,round(r['width']*20*S))
                pen.line([(u,v),uv(r['b'])],fill=col,width=w)
            else:
                pen.ellipse((u-8*S,v-8*S,u+8*S,v+8*S),fill=col,outline=INK,width=S)
        for f in load(board).footprints:
            u,v = uv((f.x,f.y))
            pen.text((u,v),f.ref,font=font(16,True),fill='white',anchor='mm',stroke_width=2*S,stroke_fill='#152637')
        selected = rows[-6:]
        points = [(np.mean([r['a'],r.get('b',r['a'])],axis=0),r) for r in selected]
        points.sort(key=lambda q:q[0][1])
        for k,group in enumerate([points[:3],points[3:]]):
            for i,(pt,r) in enumerate(sorted(group,key=lambda q:q[0][0])):
                u,v = uv(pt)
                cx,cy = x+200+400*i,207+586*k
                pen.line([(cx*S,(cy+20-40*k)*S),(u,v)],fill='#c2cfdb',width=2*S)
                pen.ellipse((u-4*S,v-4*S,u+4*S,v+4*S),fill='white')
                text(cx,cy,'%s   %s   %.2f mW'%(r['id'],r['net'],r['mW']),26,'white','mm')
        value = lambda kind:sum(r['mW'] or 0 for r in a['rows'] if r['kind']==kind)
        text(x,875,'Tracks %.2f     /     Via barrels %.2f     /     Fills %.2f     /     Rings %.2f'%(
            value('track'),value('via'),value('fill'),value('ring')),28)
    text(45,962,'Both layers overlaid   ·   Gray signal paths lack solved currents   ·   Fills, rings and pads hidden   ·   IDs are specific to each board',26,SUB)
    im.resize((2540,1020),Image.Resampling.LANCZOS).save(d/'loss.png')
    im.resize((1270,510),Image.Resampling.LANCZOS).save(d/'loss-preview.png')


def report(source,d,role):
    from joint16 import export
    orig = read(source/'leaders.json')[role]
    trials = read(d/'trials.json')
    rows = {k:v for k,v in trials.items() if v['status']=='verified'}
    base = read(d/'baseline.json')
    require(base['key']==orig['id'] and base['split']==orig['loss_split'],'wrong leader')
    copper = lambda k:rows[k]['full']['loss_split']['copper_W']
    quiet = lambda k:rows[k]['full']['metrics']['noise_V']
    targeted = [k for k in rows if 'knee' in k and quiet(k)<=orig['full']['noise_V']]
    require(targeted,'no verified targeted via design below original pickup')
    choices = [('Targeted vias',min(targeted,key=copper)),
               ('Lowest copper loss',min(rows,key=copper)),('Lowest pickup',min(rows,key=quiet))]
    entries = [('Original',orig['id'],orig['full'],orig['loss_split'])]
    entries.extend((title,rows[k]['key'],rows[k]['full']['metrics'],rows[k]['full']['loss_split']) for title,k in choices)
    save(d/'exports.json',{key:export(d,key)['sha'] for _,key,_,_ in entries})
    from loss16w import attribute,write
    condition = read(d/'condition.json')
    for _,mode in choices:
        item = rows[mode]
        stem = d/('split-'+mode)
        if not stem.with_suffix('.json').exists() or not stem.with_suffix('.csv').exists():
            write(stem,attribute(d,item['key'],condition['site'],condition['h'],item))
        split = read(stem.with_suffix('.json'))
        require(split['sha']==read(d/(read(d/(item['key']+'.json'))['layout']+'.route'))['sha']
                and split['split']==item['full']['loss_split'],'stale split')
    sections(d,base,rows[choices[0][1]])
    plot(d,entries,orig['spec'])
    heatmap(d,base,read(d/('split-'+choices[0][1]+'.json')))
    stats = dict(trials=len(trials),verified=len(rows),choices=choices)
    for mode in ('fast','control','full'):
        vectors = {k:np.array(x[mode]['v']) for k,x in rows.items()}
        stats[mode] = dict(front=sorted(prune({k:v.tolist() for k,v in vectors.items()})))
        if mode!='full':
            stats[mode]['max_error'] = np.max([abs(v-rows[k]['full']['v']) for k,v in vectors.items()],axis=0).tolist()
            stats[mode]['direction_agreement'] = np.sum([
                np.sign(v-vectors[j])==np.sign(np.subtract(rows[k]['full']['v'],rows[j]['full']['v']))
                for k,v in vectors.items() for j in vectors if j<k],axis=0).tolist()
    save(d/'results.json',stats)
    with (d/'trials.csv').open('w',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['mode','vias','fill_mm2','total_s','on_front','copper_mW',*orig['full']])
        for k in sorted(rows,key=copper):
            x = rows[k]
            writer.writerow([k,x['vias'],x['area'],x['seconds'],k in stats['full']['front'],1000*copper(k),
                             *(x['full']['metrics'][name] for name in orig['full'])])
    with ZipFile(d/'copper.zip','w',ZIP_DEFLATED) as z:
        for f in ['comparison.png','loss.png','sections.csv','baseline.csv','trials.csv','results.json','condition.json']:
            z.write(d/f,f)
        for title,key,_,_ in entries:
            z.write(d/(key+'.kicad_pcb'),title+'.kicad_pcb')
            if title!='Original':
                mode = dict(choices)[title]
                z.write(d/('split-'+mode+'.csv'),title+'.csv')
    print(choices)


if __name__=='__main__':
    report(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
