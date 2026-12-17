# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent KiCad refill and field audit of automatic loop routing."""
from pathlib import Path
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor
from random import Random
import json
import os
import subprocess
import numpy as np
from shapely.geometry import box,LineString,Point
from shapely import union_all
from paths10 import from_board,copper as emit
from mount5 import PCB,load,saved_fills,geometry
from bench86 import condition
from prism import extrude
from diffusion import cycle_field,reduce
from evolve10 import digest,write

KINDS = ('point','filter','fanout','isolated','slot')
BOARD = box(11,11,39,33)


def sample(kind,i):
    rng = Random(4331+i)
    pads = {}
    groups,drives = {},[]
    def pair(name,x,y,signal,ret,dist=2.8):
        pads[name] = [(x,y,signal),(x,y+dist,ret)]
    def loop(net,ret,y,prefix=''):
        a,b = prefix+'J1',prefix+'J2'
        pair(a,15,y,net,ret)
        pair(b,35,y+rng.uniform(-1,1),net,ret)
        groups[ret] = [net]
        drives.append([(a+'.1',b+'.1'),(b+'.2',a+'.2')])
    obstacles = []
    if kind=='isolated':
        loop('DATA','DGND',15,'D')
        loop('SENSE','AGND',25,'A')
    elif kind=='filter':
        pair('J1',15,18,'SRC','COM')
        pair('J2',35,19,'LOAD','COM')
        pads['R1'] = [(23,17,'SRC'),(26,17,'LOAD')]
        pair('C1',30,21,'LOAD','COM')
        groups['COM'] = ['SRC','LOAD']
        drives = [[('J1.1','R1.1'),('R1.2','J2.1'),('J2.2','J1.2')],
                  [('J2.1','C1.1'),('C1.2','J2.2')]]
    elif kind=='fanout':
        loop('VDD','VSS',18)
        pair('U1',22,25,'VDD','VSS')
        pair('U2',29,14,'VDD','VSS')
        for k in ('U1','U2'):
            drives.append([('J1.1',k+'.1'),(k+'.2','J1.2')])
    else:
        loop('BUS','RTN',20)
        if kind=='slot':
            obstacles = [LineString([(22,16),(27,23)]).buffer(.55,quad_segs=2)]
    nets = sorted({net for p in pads.values() for _,_,net in p})
    codes = {n:k+1 for k,n in enumerate(nets)}
    lines = [PCB.read_text().split('  (net 0')[0],'  (net 0 "")',
             '  (gr_rect (start 10 10) (end 40 34) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))']
    lines.extend(f'  (net {j} "{n}")' for n,j in codes.items())
    for ref,lands in pads.items():
        x,y,_ = lands[0]
        x,y = x+rng.uniform(-.8,.8),y+rng.uniform(-.8,.8)
        lines.append(f'(footprint "Study:Terminal" (layer "F.Cu") (at {x:.4f} {y:.4f})')
        lines.append(f'(property "Reference" "{ref}" (at 0 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.1))))')
        for j,(u,v,n) in enumerate(lands,1):
            angle = rng.randrange(180)
            shape = rng.choice(['rect','oval','circle'])
            w = rng.choice([.65,.85,1.05])
            h = w if shape=='circle' else 1.25
            lines.append(f'(pad "{j}" smd {shape} (at {u-lands[0][0]:.4f} {v-lands[0][1]:.4f} {angle}) '
                         f'(size {w} {h}) (layers "F.Cu" "F.Mask") (net {codes[n]} "{n}"))')
        lines.append(')')
    return '\n'.join(lines),codes,groups,drives,obstacles


def routed(path,kind,i,half):
    head,codes,groups,drives,blocks = sample(kind,i)
    path.write_text(head+'\n)\n')
    board = load(path)
    width = (.25,.35,.45)[i%3]
    start = perf_counter()
    tracks,planes = from_board(board,groups,setback=1,width=width,half=half,back=blocks)
    seconds = perf_counter()-start
    path.write_text(head+'\n'+emit(tracks,planes,codes,width=width)+'\n)\n')
    report = path.with_suffix('.drc')
    subprocess.run([os.environ['HASLAM_KICAD_CLI'],'pcb','drc','--refill-zones','--save-board',
                    '--format','json','-o',str(report),str(path)],capture_output=True,check=True,timeout=60)
    drc = json.loads(report.read_text(encoding='utf-8-sig'))
    issues = drc['unconnected_items']+[v for v in drc['violations'] if v['type']!='lib_footprint_issues']
    if issues:
        raise ValueError(str(issues[0])[:260])
    b = load(path)
    fills = list(saved_fills(path))
    area = 0
    for net,p in planes.items():
        area += p.verify(fills,b.vias)
        copper = union_all([g for n,l,g in fills if n==net and l=='B.Cu'])
        for t in b.tracks:
            if t.net in groups[net] and not copper.covers(LineString([t.start,t.end]).buffer(t.width/2)):
                raise ValueError('unsupported forward copper')
        if any(copper.distance(g)<.25 for g in blocks):
            raise ValueError('return in keepout')
    return drives,dict(plan_s=seconds,area=area,length=sum(line.length for paths in tracks.values()
                        for line in paths),vias=len(b.vias),sha=digest(path))


def field(path,drives,fast,span=1.4,inset=.05):
    start = perf_counter()
    mesh,_ = geometry(path,(),(),drives=drives,span=span,inset=inset)
    args = extrude(condition(mesh),drives,1,band=30e6,eps_r=4.2,grant=2<<30,assembly=True)[0]
    setup = perf_counter()-start
    model = (cycle_field if fast else reduce)(*args).ports
    z = model.impedance(np.array([1e5,1e6,10e6,30e6]))
    return dict(seconds=perf_counter()-start,setup=setup,R=model.R.tolist(),
                real=z.real.tolist(),imag=z.imag.tolist())


def run(job):
    root,kind,i = job
    pair = []
    for side in (i%2,1-i%2):
        key = f'{kind}-{i:02d}-{side}'
        path = root/(key+'.kicad_pcb')
        try:
            drives,row = routed(path,kind,i,(.7,1.15)[side])
            for fast in (side==i%2,side!=i%2):
                row['screen' if fast else 'full'] = field(path,drives,fast)
            if i==0:
                row['fine'] = field(path,drives,False,1.)
            if row['sha']!=digest(path):
                raise ValueError('changed board')
            pair.append(dict(row,id=key))
        except (ValueError,ArithmeticError,RuntimeError,MemoryError) as e:
            print(key,str(e)[:140],flush=True)
            pair.append(dict(id=key,error=str(e)[:260]))
    write(root/f'{kind}-{i:02d}.json',sorted(pair,key=lambda r:r['id']))


if __name__=='__main__':
    import sys
    out = Path(sys.argv[1])
    out.mkdir(exist_ok=True)
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(run,[(out,k,i) for i in range(int(sys.argv[2])) for k in KINDS]))
