# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Protected power corridor, explicit ground stitches and saved KiCad copper."""
import json
import os
import subprocess
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from return10 import Return
from mount5 import saved_fills,load
from catalog9b import build,records
from place10 import place
from maze10 import route,render
from feedback9b import check_parts,inspect
from hashlib import sha256


def layout(parts,seed):
    rng = Random(seed)
    y = rng.randint(24,29)
    x = rng.randint(36,39)
    left = x-rng.choice([6,7])
    right = x+rng.choice([12,13,14])
    gap = rng.choice([1.6,1.8,2.])
    fixed = dict(Q2=(x,y),Q1=(x+rng.choice([-1,0,1]),y+rng.choice([5.5,6.5])),
                 L1=(x+rng.choice([6,6.5]),y),J2=(right+rng.choice([7,8]),y))
    for k,u in ((1,left),(3,left-6),(6,right)):
        if 'C'+str(k) in parts:
            fixed['C'+str(k)] = (u,y-gap)
            fixed['C'+str(k+1)] = (u,y+gap)
    if 'C16' in parts:
        if right>52:
            raise ValueError('insufficient connector to stitch clearance')
        for k,dy in (('C16',-gap),('C17',gap)):
            if k in parts:
                fixed[k] = (right+5.5,y+dy)
        fixed['J2'] = (min(64,right+12.5),y)
    fixed['J1'] = (left-(13 if 'C3' in parts else 7),y)
    pos = place(parts,seed,fixed=fixed)
    return pos


def corridor(pos,half):
    a,b,c,h = rectangle(pos,half)
    sites = {}
    for ref in ('J1','J2','Q2','C1','C2','C3','C4','C6','C7','C16','C17'):
        if ref in pos:
            u,v = pos[ref]
            dx = -2.6 if ref=='Q2' else 3.9 if ref.startswith('J') else 2.7
            sites[ref] = (u+dx,v)
    return Return('GND','B.Cu',((a,b),(c,b),(c,h),(a,h)),sites,'Q2')


def rectangle(pos,half):
    return (pos['J1'][0]-4,pos['Q2'][1]-half,pos['J2'][0]+4.6,pos['Q2'][1]+half)


def automatic(d,half):
    """Use the same return terminals as the discrete multiport extraction."""
    from shapely.geometry import box
    from paths10 import Land,plan
    if d.integrated:
        raise ValueError('discrete fixture only')
    ports = {'J1.2','J2.2','Q2.1',*(ref+'.2' for ref in d.bank)}
    def planner(parts,pos):
        lands = {}
        for ref,p in parts.items():
            x,y = pos[ref]
            for i,u,v,w,h in p['lands']:
                g = box(x+u-w/2,y+v-h/2,x+u+w/2,y+v+h/2)
                lands[f'{ref}.{i}'] = Land(p['pins'][str(i)],g)
        return plan(box(11,11,69,59),lands,{'GND':[]},terminals=ports,width=.3,half=half)[1]['GND']
    return planner


def generate(d,seed,width=.8,*,planner=None):
    p = build(d)
    pos = layout(p,seed)
    plane = corridor(pos,3.6) if planner is None else planner(p,pos)
    first = None
    for trial in range(6):
        try:
            t,v = route(p,pos,seed+trial*100000,width,first,reserve=bool(trial%2),
                        plane=plane)
            return (pos,t,v) if planner is None else (pos,t,v,plane)
        except ValueError as e:
            if not str(e).startswith('unrouted '):
                raise
            first = str(e).split()[1]
    raise ValueError('unrouted '+first)


def board(d,layout,half,stack,*,header=None,parts=None):
    pos,t,v = layout[:3]
    parts = build(d) if parts is None else parts
    plane = layout[3] if len(layout)>3 else corridor(pos,half)
    code = sorted(records(parts)['nets']).index(plane.net)+1
    return render(parts,pos,stack,t,v,header=header).rstrip()[:-1]+plane.zone(code,.25,.2)+'\n)\n'


def verify(path,pos,half):
    return corridor(pos,half).verify(saved_fills(path),load(path).vias)


def fill(path,d,routes,half,stack='thin',*,snapshot=None,header=None,parts=None):
    path.write_text(board(d,routes,half,stack,header=header,parts=parts))
    with TemporaryDirectory() as wd:
        report = Path(wd)/'drc.json'
        subprocess.run([os.environ.get('HASLAM_KICAD_CLI','kicad-cli'),'pcb','drc','--refill-zones',
                        '--save-board','--format','json','-o',str(report),str(path)],
                       check=True,capture_output=True,timeout=60)
        r = json.loads(report.read_text(encoding='utf-8-sig'))
        issues = [x for x in r['violations'] if x['type']!='lib_footprint_issues']
        if issues or r['unconnected_items']:
            raise ValueError(str((issues+r['unconnected_items'])[:1])[:350])
    # KiCad already ran connectivity and DRC on the refilled board. Reimport
    # its saved copper, and keep a separate DRC on the actual exported package.
    sha = sha256(path.read_bytes()).hexdigest()
    b = load(path)
    check_parts(b,build(d) if parts is None else parts,stack)
    fills = tuple(saved_fills(path))
    plane = routes[3] if len(routes)>3 else corridor(routes[0],half)
    area = plane.verify(fills,b.vias)
    if snapshot is not None:
        snapshot.update(board=b,fills=fills,sha=sha)
    return area,len(r['violations'])
