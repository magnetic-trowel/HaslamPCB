# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reopen routed hosts. Balanced DC FEM and an independent via-coupled thermal solve."""
from collections import defaultdict
from pathlib import Path
import json
import sys
import numpy as np
import shapely as sh
from haslam.board.kicad_file import load
from haslam.em.kicad import BoardMesh
from haslam.em.thermal import Thermal
from haslam.physics.copper_sheet import evaluate
from haslam.route.critical_recheck import pad_poly, fills_of
from score19b import retained


def operating_point(board,high):
    fs = {f.ref:f for f in board.footprints}
    nets = {f.ref+'.'+p.number:p.net for f in board.footprints for p in f.pads}
    drive = defaultdict(lambda:defaultdict(float))
    heat = {}
    def inject(pin,i):
        drive[nets[pin]][pin] += i
    chips = sorted(r for r in fs if r.startswith('U'))
    for i,chip in enumerate(chips):
        stem = chip[1:]
        ia,oa = (.72,3.) if high else (.03,.05)
        inject('J1.1',ia)
        inject('J1.2',-ia)
        inject(chip+('.3' if high else '.2'),-ia)
        inject(chip+('.4' if high else '.1'),ia-oa)
        inject(chip+'.5',oa)
        inject('L'+stem+'.1',-oa)
        inject('L'+stem+'.2',oa)
        loads = ['J'+str(i+2)] if high else [r for r in fs if r.startswith('R')]
        for ref in loads:
            inject(ref+'.1',-oa/len(loads))
            inject(ref+'.2',oa/len(loads))
            if not high:
                heat[ref] = 1.8*oa/len(loads)
        # Controlled comparison: same component power for all layouts.
        heat[chip] = 1.36 if high else .0016
        heat['L'+stem] = .34 if high else .0004
    if any(abs(sum(d.values()))>1e-10 for d in drive.values()):
        raise ValueError('unbalanced fixture')
    return drive,heat


def solve(path,board,fills,high,pitch):
    drive,heat = operating_point(board,high)
    stack = board.stackup
    layers = stack.copper
    bm = BoardMesh(path,sh.union_all(board.outline).bounds,pitch,b=board,fills=fills,topology=None)
    m = bm.m
    X,Y = m.centres()
    Q = np.zeros(m.lab.shape)
    power = {}
    losses = []
    for net,current in drive.items():
        pads = [(f.ref+'.'+p.number,pad_poly(f,p),p.layers)
                for f in board.footprints for p in f.pads if p.net==net]
        sol = evaluate(net,board.tracks,board.vias,pads,fills.get(net,{}),current,
                       dict(zip(layers,stack.cu_thickness)),stack.thickness,dict.fromkeys(layers,.001),
                       pitch=pitch,z=dict(zip(layers,[0,stack.gaps[0]+sum(stack.cu_thickness)/2])),
                       electrical_only=True,adaptive=True,loss_map=True)
        factor = sum(i for i in current.values() if i>0)**2
        power[net] = sol['power']*factor
        for layer,xy,w in sol['loss_map']:
            losses.append((layer,xy,w*factor))
            ix = ((xy[:,0]-m.x0)/m.pitch).astype(int)
            iy = ((xy[:,1]-m.y0)/m.pitch).astype(int)
            np.add.at(Q[layers.index(layer)],(iy,ix),w*factor)
    for f in board.footprints:
        if f.ref not in heat:
            continue
        for p in f.pads:
            mask = sh.contains_xy(pad_poly(f,p),X,Y)
            if not mask.any():
                mask[m.cell(p.x,p.y)] = True
            Q[0,mask] += heat[f.ref]/len(f.pads)/mask.sum()
    target = sum(heat.values())+sum(power.values())
    if not np.isclose(Q.sum(),target):
        raise ArithmeticError('source mismatch')
    th = Thermal(m,stack.gaps,h=12.)
    T = th.solve(Q)
    if not np.isclose(T.sum()*12*(m.pitch*.001)**2,target,rtol=.001):
        raise ArithmeticError('thermal energy mismatch')
    from thermal19c import conform
    native,fields = conform(board,fills,heat,losses,pitch*2)
    return dict(pitch=pitch,dc_W=power,total_W=sum(power.values()),grid_C=float(T.max()+25),
                heat_W=heat,**native), fields


def check_agreement(folder,result,board,fills):
    from haslam.stage.negotiate import agreement_key
    result['rejected'] = []
    agreement = folder/'agreement/agreement.json'
    if agreement.exists():
        doc = json.loads(agreement.read_text())
        if result['revision']!=doc['revision']:
            raise ValueError('stale measurement')
        from haslam.module import plan
        fp = {f.uuid:f for f in board.footprints}
        result['agreement_key'] = agreement_key(doc['chosen'])
        for file in agreement.parent.glob('*.module.json'):
            m = json.loads(file.read_text())
            cell = m['source']['cell']
            choice = doc['chosen']['cells'][cell]
            if m['agreement']['revision']!=doc['revision'] or m['variant']!=choice['variant']:
                raise ValueError('stale menu')
            expected = plan(board,m,m['anchor']['ref'],at=choice['pose'])
            for uid,(x,y,r,side) in expected['moves'].items():
                f = fp[uid]
                if (abs(f.x-x)>1e-6 or abs(f.y-y)>1e-6 or f.side!=side or
                        abs((r-f.rot+180)%360-180)>1e-6):
                    result['rejected'].append(f.ref+' displaced')
        if set(doc['chosen']['cells'])!=set(result['retention']):
            result['rejected'].append('missing cell')
        result['chosen'] = doc['chosen']
        result['coverage'] = []
        for item in doc['zones']:
            g = sh.Polygon(item['outline'],item['holes'])
            copper = sh.union_all(fills.get(item['net'],{}).get(item['layer'],[]))
            area = g.intersection(copper).area
            if area<=0:
                result['rejected'].append('missing plane '+item['net'])
            result['coverage'].append(dict(layer=item['layer'],net=item['net'],
                                           requested_mm2=g.area,filled_mm2=area))


def score(folder,pitches=(.5,.25)):
    host,mode = folder.name.split('-')
    path = folder/(host+'.kicad_pcb')
    drc = json.loads((folder/'drc.json').read_text())
    errors = [v['type'] for v in drc['violations'] if v['severity']=='error']
    result = dict(errors=errors,open=len(drc['unconnected_items']),parity=len(drc['schematic_parity']))
    if errors or result['open'] or result['parity']:
        return result
    board = load(path)
    fills = fills_of(path)
    result['vias'] = len(board.vias)
    result['planes'] = {net:{l:sh.union_all(gs).area for l,gs in by.items()} for net,by in fills.items()}
    result['retention'] = {}
    proposal = folder/'agreement'
    if (proposal/'agreement.json').exists():
        result['revision'] = json.loads((proposal/'agreement.json').read_text())['revision']
    for f in proposal.glob('*.module.json'):
        m = json.loads(f.read_text())
        result['retention'][m['source']['cell']] = retained(board,m)
    check_agreement(folder,result,board,fills)
    result['solves'] = []
    for pitch in pitches:
        r,T = solve(path,board,fills,host in ('dual','watt'),pitch)
        result['solves'].append(r)
    np.savez_compressed(folder/'heat.npz',points=T[0],faces=T[1],temperature=T[2])
    return result


if __name__=='__main__':
    for arg in sys.argv[1:]:
        p = Path(arg)
        row = score(p)
        (p/'score.json').write_text(json.dumps(row,indent=2))
        print(p.name,row.get('retention'),[(round(x['total_W'],6),round(x['peak_C'],2))
              for x in row.get('solves',[])],flush=True)
