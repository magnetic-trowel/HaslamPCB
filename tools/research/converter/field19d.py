# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""All-on operation, synchronous CCM ripple and a separate flyback initial condition."""
from collections import defaultdict
import json
from pathlib import Path
import sys
import numpy as np
from haslam.board.kicad_file import load
from haslam.physics.copper_sheet import evaluate
from haslam.route.critical_recheck import pad_poly, fills_of
from score19c import check_agreement
from score19b import retained
from thermal19c import conform

LOADS = (1.5,1.,1.)
FREQ = 1.35e6


def waveforms(n=2048):
    t = (np.arange(n)+.5)/n
    duty = 5/24
    on = t<duty
    ripple = (24-5)*duty/(3.3e-6*FREQ)
    return on,ripple*(np.where(on,t/duty,(1-t)/(1-duty))-.5)


def sources(board):
    pins = {f.ref+'.'+p.number:p.net for f in board.footprints for p in f.pads}
    heat = {'U9':.05}
    drive = defaultdict(dict)
    on,ripple = waveforms()
    def pair(a,b,i):
        assert pins[a]==pins[b],(a,b)
        row = drive[pins[a]]
        row[a] = row.get(a,0)+i
        row[b] = row.get(b,0)-i
    for j,amp in enumerate(LOADS,1):
        u = 'J'+str(j+1)
        q = 'Q'+str(j)
        pair(u+'.2',q+'.3',amp)
        pair(q+'.2','U'+('101' if j==1 else '201')+'.4',amp)
        heat[q]=.03*amp**2
    pair('U9.4','U101.4',.01)
    for j,a in enumerate((LOADS[0]+.01,sum(LOADS[1:])),1):
        u,l,c = 'U%d01'%j,'L%d01'%j,'C%d0'%j
        for target,amp in ([('J2.1',LOADS[0]),('U9.8',.01)] if j==1 else
                           [('J3.1',LOADS[1]),('J4.1',LOADS[2])]):
            pair(l+'.2',target,amp)
        # Bench heat law scaled from M19c at 3 A. The fixed term models
        # switching overhead, kept identical across candidates.
        heat[u] = .3+1.06*(a/3)**2
        heat[l] = .34*(a/3)**2
        supply = (5*a+heat[u]+heat[l])/24
        pair('J1.1',u+'.3',supply)
        pair(u+'.4','J1.2',supply)
        pulse = on*(a+ripple)
        pulse -= pulse.mean()
        pair(u+'.5',l+'.1',a+ripple)
        # Input and output banks split current in proportion to nominal C.
        for suffix,share in [('1',.25),('2',.25),('3',.25),('4',.25)]:
            pair(c+suffix+'.1',u+'.3',pulse*share)
            pair(u+'.4',c+suffix+'.2',pulse*share)
        for suffix in ('6','7'):
            pair(l+'.2',c+suffix+'.1',ripple/2)
            pair(c+suffix+'.2',u+'.4',ripple/2)
    return drive,heat


class Fields:
    def __init__(self,board,fills,pitch):
        self.b,self.fills,self.pitch = board,fills,pitch
        self.pads = defaultdict(list)
        for f in board.footprints:
            for p in f.pads:
                self.pads[p.net].append((f.ref+'.'+p.number,pad_poly(f,p),p.layers))

    def solve(self,net,current,hz=0):
        stack = self.b.stackup
        layers = stack.copper
        scale = sum(x for x in current.values() if x>0)
        if abs(sum(current.values()))>1e-8 or scale<=0:
            raise ValueError('unbalanced excitation '+net)
        sol = evaluate(net,self.b.tracks,self.b.vias,self.pads[net],self.fills.get(net,{}),
                       current,dict(zip(layers,stack.cu_thickness)),stack.thickness,
                       dict.fromkeys(layers,.001),hz=hz,pitch=self.pitch,
                       z=dict(zip(layers,[0,stack.gaps[0]+sum(stack.cu_thickness)/2])),
                       electrical_only=True,adaptive=True,loss_map=True)
        power = sol['power']*scale**2
        losses = [(l,p,w*scale**2) for l,p,w in sol['loss_map']]
        if not np.isclose(sum(w.sum() for _,_,w in losses),power,rtol=1e-5):
            raise ArithmeticError('loss map')
        return power,losses,{k:v*scale for k,v in sol['pad_V'].items()}


def verify(board,fills,pitch,harmonics):
    field = Fields(board,fills,pitch)
    drive,heat = sources(board)
    dc,ac,losses = {},defaultdict(float),[]
    spectrum = []
    data = {}
    for net,row in drive.items():
        dc[net],samples,_ = field.solve(net,{k:float(np.mean(v)) for k,v in row.items()})
        losses.extend(samples)
        data[net] = {k:np.fft.rfft(v)*np.sqrt(2)/len(v) for k,v in row.items() if np.ndim(v)}
    for h in range(1,harmonics+1):
        noise = 0j
        power = 0.
        for net,phasors in data.items():
            for phase in [1,1j]:
                amps = {k:float((x[h]/phase).real) for k,x in phasors.items()}
                if sum(map(abs,amps.values()))<1e-8:
                    continue
                w,samples,volts = field.solve(net,amps,h*FREQ)
                losses.extend(samples)
                ac[net]+=w
                power+=w
                if net=='GND':
                    noise += phase*(volts['U9.4']-volts['J1.2'])
        spectrum.append(dict(h=h,W=power,ground_V=abs(noise)))
    # At turn-off the current initially continues in the coil and
    # catch diode. This is a separate state, never added to all-on heat.
    flyback = 0.
    for net,a,b in [('OUT1','D1.1','J2.1'),(next(n for n,p in field.pads.items()
                          if any(k=='D1.2' for k,_,_ in p)),'J2.2','D1.2')]:
        flyback += field.solve(net,{a:LOADS[0],b:-LOADS[0]})[0]
    native,fields = conform(board,fills,heat,losses,pitch*2)
    return dict(pitch=pitch,dc_W=dc,ac_W=dict(ac),heat_W=heat,spectrum=spectrum,
                ground_V=float(np.linalg.norm([x['ground_V'] for x in spectrum])),
                flyback_W=flyback,total_W=sum(dc.values())+sum(ac.values()),**native),fields


def score(folder,pitch=.5,harmonics=3):
    path = folder/(folder.name.split('-')[0]+'.kicad_pcb')
    drc=json.loads((folder/'drc.json').read_text())
    r=dict(open=len(drc['unconnected_items']),parity=len(drc['schematic_parity']),
           errors=[v['type'] for v in drc['violations'] if v['severity']=='error'])
    if r['open'] or r['parity'] or r['errors']:
        return r
    b=load(path)
    fills=fills_of(path)
    proposal=folder/'agreement'
    r['retention']={}
    if proposal.exists():
        r['revision']=json.loads((proposal/'agreement.json').read_text())['revision']
        for f in proposal.glob('*.module.json'):
            m=json.loads(f.read_text())
            r['retention'][m['source']['cell']]=retained(b,m)
    check_agreement(folder,r,b,fills)
    if r['rejected']:
        return r
    sol,(points,faces,T)=verify(b,fills,pitch,harmonics)
    r['solves']=[sol]
    np.savez_compressed(folder/'heat.npz',points=points,faces=faces,temperature=T)
    return r


if __name__=='__main__':
    f=Path(sys.argv[1])
    row=score(f,float(sys.argv[2]),int(sys.argv[3]))
    (f/(sys.argv[4]+'.json')).write_text(json.dumps(row,indent=1))
    print(f.name,row.get('open'),row.get('rejected'),[(s['total_W'],s['peak_C']) for s in row.get('solves',[])])
