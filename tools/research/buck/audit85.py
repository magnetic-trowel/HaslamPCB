# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Check saved geometry, scalar metrics, paired direction and Pareto sets."""
from collections import Counter
from pathlib import Path
from math import atan2,degrees
import csv
import json
import numpy as np
from shapely.geometry import LineString,Point,Polygon
from shapely import union_all
from geometry7 import load,digest,NETS
from mount5 import saved_fills
from layout85 import LAYERS,loops,equivalent
from audit84 import compare,protect,oracle,frontier,timing,direction

FIELDS = ['R_ohm','L_H','pickup_V','area_mm2','loss_W','ripple_Vpp','max_C']


def verify(path,r):
    if (digest(path)!=r['sha256'] or r['drc']['sha256']!=r['sha256']
            or r['drc']['violations'] or r['drc']['unconnected']):
        raise ValueError('invalid board evidence')
    board = load(path)
    def key(a,b,n,l,w):
        return (*sorted((tuple(a),tuple(b))),n,l,w)
    tracks = Counter(key(t.start,t.end,t.net,t.layer,t.width) for t in board.tracks)
    expected = Counter(key(a,b,NETS[n],LAYERS[l],w)
                       for (a,b,n,l),w in zip(r['traces'],r['widths'],strict=True))
    if tracks!=expected:
        raise ValueError('changed track')
    n,l,_ = r['zone']
    fill = union_all([g for net,layer,g in saved_fills(path)
                      if (net,layer)==(NETS[n],LAYERS[l])])
    rendered = union_all([Polygon(p,h) for p,*h in r['fills']])
    if fill.is_empty or fill.symmetric_difference(rendered).area>1e-7:
        raise ValueError('changed pour')
    # Check the bypass on actual copper polygons, before drill subtraction.
    k,z = r['branch']
    areas = []
    for layer in LAYERS:
        shapes = [(t.net,LineString([t.start,t.end]).buffer(t.width/2)) for t in board.tracks
                  if t.layer==layer]
        shapes.extend((v.net,Point(v.x,v.y).buffer(v.size/2)) for v in board.vias)
        if layer=='F.Cu':
            shapes.extend((p.net,Point(p.x,p.y).buffer(.4,cap_style='square'))
                          for f in board.footprints for p in f.pads)
        if layer==LAYERS[l]:
            shapes.append((NETS[n],fill))
        if layer==LAYERS[z] and loops(union_all([g for v,g in shapes if v==NETS[k]]))!=r['holes']:
            raise ValueError('loop count')
        areas.append(union_all([g for _,g in shapes]).area-
                     sum(Point(v.x,v.y).buffer(v.drill/2).area for v in board.vias))
    if abs(sum(areas)-r['area'])>1e-6:
        raise ValueError('area mismatch')
    for resolution in ('base','fine'):
        a = r[resolution]['buck']
        if (abs(a['thermal'])>1e-8 or a['residual']>.002 or not 0<a['duty']<1 or
                not np.isfinite(a['values']).all() or min(a['values'])<=0):
            raise ValueError('invalid switching point')


def records(root):
    manifest = json.loads((root/'manifest.json').read_text())
    rows = []
    for s in manifest['seeds']:
        a,b = json.loads((root/f'{s}.json').read_text())
        for j,r in enumerate((a,b)):
            if r['index']!=j or r['seed']!=s:
                raise ValueError('pair identity')
            verify(root/(r['id']+'.kicad_pcb'),r)
            rows.append(r)
        if (equivalent(a,b) or any(a[k]!=b[k] for k in ('kind','tree','placement','sites','vias','branch'))
                or b['holes']-a['holes']!=int(a['kind']=='parallel')):
            raise ValueError('invalid topology pair')
    for k in ('placement','tree','sha256'):
        if len({r[k] for r in rows})!=len(rows)//(1 if k=='sha256' else 2):
            raise ValueError('duplicate '+k)
    return rows


def metrics(rows,label,method):
    return np.array([r[label][method]+[r['area']]+r[label]['buck']['values'] for r in rows])


def report(root):
    rows = records(root)
    failed = json.loads((root/'manifest.json').read_text())['failed']
    angles = set()
    for r in rows:
        theta = {round(degrees(atan2(d-b,c-a))%180,2) for (a,b),(c,d),_,_ in r['traces']}
        if not theta-{0,45,90,135,180}:
            raise ValueError('no oblique run')
        angles.update(theta)
    stats = dict(families=len(rows)//2,angles=len(angles),kinds=Counter(r['kind'] for r in rows[::2]),
                 failed=Counter(failed.values()),layers=Counter(r['zone'][1] for r in rows),
                 added=[min(r['added'] for r in rows),max(r['added'] for r in rows)])
    fronts = {}
    for label in ('base','fine'):
        x,y = [metrics(rows,label,k) for k in ('trial','cold')]
        fronts[label] = oracle(y)
        a = [r[label] for r in rows]
        stats[label] = dict(compare(x[:,:4],y[:,:4]),timing=timing(rows,label),
                            front7=len(fronts[label]),terminal=max(v['max_error'] for v in a),
                            residual=max(v['buck']['residual'] for v in a),
                            balance=max(abs(v['buck']['balance']) for v in a),
                            thermal=max(abs(v['buck']['thermal']) for v in a),
                            buck_s=sum(v['buck']['seconds'] for v in a))
        if frontier(x)!=fronts[label] or frontier(x[:,:4])!=oracle(y[:,:4]):
            raise ArithmeticError('same mesh frontier changed')
    x,y = metrics(rows,'base','trial'),metrics(rows,'fine','cold')
    stats['resolution'] = compare(x,y)
    stats['absolute'] = np.max(abs(x-y),axis=0).tolist()
    stats['p95_abs'] = np.quantile(abs(x-y),.95,axis=0).tolist()
    stats['controls'] = {}
    for s in json.loads((root/'manifest.json').read_text()).get('controls',[]):
        control = json.loads((root/f'{s}.json').read_text())
        if not equivalent(*control):
            raise ValueError('control geometry changed')
        for r in control:
            verify(root/(r['id']+'.kicad_pcb'),r)
        a,b = metrics(control,'fine','cold')
        stats['controls'][s] = (b/a-1).tolist()
    stats['range'] = [y.min(0).tolist(),y.max(0).tolist()]
    for kind in stats['kinds']:
        mask = [r['kind']==kind for r in rows]
        stats[kind] = direction(x[mask],y[mask])
    for name,subset in [('passive',slice(0,4)),('buck',slice(4,7)),('all',slice(0,7))]:
        u,v = x[:,subset],y[:,subset]
        replay,active = protect(u,v)
        stats[name] = dict(replay,front=len(frontier(u)),reference=len(oracle(v)),
                           shared=len(frontier(u)&oracle(v)))
    # An alternative schedule resolves switching first. It charges the fine
    # thermal solve to every board, and can only save fine surface solves.
    hybrid = np.column_stack((x[:,:4],y[:,4:]))
    stats['hybrid'],selected = protect(hybrid,y)
    # Compare like-for-like costs using paired measurements, including
    # calibration. For isolated survivors charge the independent full solve.
    def cost(label,ids):
        total = 0.
        for i in range(0,len(rows),2):
            pair = i in ids and i+1 in ids
            for j in (i,i+1):
                if j in ids:
                    total += rows[j][label]['seconds' if pair else 'cold_s']
        return total
    split = 2*(len(rows)//8)
    ids = set(range(len(rows)))
    common = sum(r['fine']['mesh_s']+r['fine']['buck']['seconds'] for r in rows)
    stats['cost_s'] = dict(fine=common+cost('fine',ids),
        direct=common+sum(r['fine']['cold_s'] for r in rows),
        hybrid=common+cost('base',ids)+sum(r['base']['mesh_s'] for r in rows)
               +cost('fine',selected),calibration=split)
    stats['ripple_guard'] = int(sum(y[:,5]<=.01495))
    with (root/'buck-m8b5.csv').open('w',newline='') as f:
        out = csv.writer(f,lineterminator='\n')
        keys = ['id','sha256','kind','placement','tree','holes','added']
        fields = ['triangles','cold_s','seconds','mesh_s','max_error']
        out.writerow(keys+['screen_kept','hybrid_kept']+[k+'_'+v for k in fronts
                      for v in fields+FIELDS+['buck_s','front7']])
        for i,r in enumerate(rows):
            out.writerow([r[k] for k in keys]+[int(i in active),int(i in selected)]+[v for k in fronts for v in
                         [*[r[k][field] for field in fields],*metrics([r],k,'cold')[0],
                          r[k]['buck']['seconds'],int(i in fronts[k])]])
    (root/'report.json').write_text(json.dumps(stats,allow_nan=False,indent=2))
    return stats


if __name__=='__main__':
    import sys
    print(json.dumps(report(Path(sys.argv[1]))))
