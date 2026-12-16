# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed two-layer numerical coupon. All coordinates in mm."""
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import replace
import numpy as np
from banks5 import Bank,Branch,example
from joint5 import PCB,device,CONTACTS
from mount5 import geometry,extrude,BAND,GRANT
from joint_heat5 import board_model
from thermal46 import prism_sources
from diffusion import Spectrum
from electro5 import fixed_point
from loop5 import accelerate
from joint_cycle5 import solve
from time import perf_counter

SITES = ('C1','C2','C3','C4')
OUTPUT = ('C6','C7')
NAMES = ('U1','L1',*SITES,*OUTPUT)
PORTS = [[('J1.1','U1.1'),('U1.2','J1.2')],
         [('J3.1','J4.1'),('J4.2','J3.2')],
         *[[(j+'.1',r+'.1'),(r+'.2',j+'.2')]
           for j,r in zip(('J1',)*4+('J2',)*2,SITES+OUTPUT)],
         [('U1.3','L1.1'),('L1.2','J2.1'),('J2.2','U1.2')]]
PADS = dict(J1=(2,2,(1,2)),U1=(9.5,2,(1,2,5)),J2=(2,6,(3,2)),
            L1=(8,6,(5,3)),J3=(2,-1,(6,7)),J4=(9.5,-1,(6,7)))
PADS.update({ref:(3.5+1.5*i,y,nets) for refs,y,nets in
             ((SITES,2,(1,2)),(OUTPUT,6,(3,2))) for i,ref in enumerate(refs)})
ROUTES = {'thin':.4,'wide':.7}
# Two interchangeable synthetic terminal models approved for the control.
LIBRARY = {'A':Branch('A',6.7e-6,.003,.65e-9,rl=((5e-9,.008),),rc=((2e-7,.002),)),
           'B':Branch('B',1e-6,.009,.4e-9,rl=((3e-9,.006),))}
COST = {'0':0,'A':5,'B':2}


def pads(ref):
    x,y,nets = PADS[ref]
    for i,net in enumerate(nets):
        dx,dy = (-1.5*i,0) if ref=='L1' else (0,i*(1 if ref in ('J3','J4') else 2))
        yield x+dx,y+dy,net


def tracks(width):
    return [(2,2,9.5,2,width,1),(1,4,9.5,4,width,2),
            (1,4,1,8,.6,2),(1,8,5,8,.6,2),
            (2,6,6.5,6,.6,3),(8,6,9.5,6,.6,5),
            (2,-1,9.5,-1,.4,6),(2,0,9.5,0,.4,7)]


def artwork(route):
    header = PCB.read_text().split('  (gr_rect')[0]
    lines = [header,'  (gr_rect (start -3 -4) (end 15 12) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))']
    for ref,(x,y,_) in PADS.items():
        lines += [f'  (footprint "Test:Control" (layer "F.Cu") (at {x} {y})',
                  f'    (property "Reference" "{ref}" (at 0 -1) (layer "F.SilkS") (effects (font (size 0.6 0.6) (thickness 0.1))))']
        for i,(u,v,net) in enumerate(pads(ref),1):
            name = ('','VIN','GND','OUT','','SW','P','N')[net]
            lines.append(f'    (pad "{i}" smd rect (at {u-x} {v-y}) (size 0.8 0.8) (layers "F.Cu") (net {net} "{name}"))')
        lines.append('  )')
    for x,y,u,v,w,net in tracks(ROUTES[route]):
        lines.append(f'  (segment (start {x} {y}) (end {u} {v}) (width {w}) (layer "F.Cu") (net {net}))')
    return '\n'.join(lines+[')',''])


def setup(path):
    mesh,ports = geometry(path,(),(),drives=PORTS,span=2.5)
    return extrude(mesh,ports,2,band=BAND,grant=GRANT,assembly=True)


def restrict(s,active):
    """Open terminals inject zero current. Retain all eddy coordinates."""
    m = s.model
    ix = np.ix_(active,active)
    f = Spectrum(m.R[ix],m.L[ix],m.tau,np.ascontiguousarray(m.g[:,active]),m.band)
    cols = np.r_[active,np.arange(len(m.R),len(m.R)+len(m.tau))]
    return replace(s,model=f,factors=np.ascontiguousarray(s.factors[:,:,cols]))


def terminals(pop):
    parts = [replace(LIBRARY[c],ref=r) for r,c in zip(SITES,pop,strict=True) if c!='0']
    out = [replace(p,mount_R=0.,mount_L=0.) for p in example()[1].parts]
    def provider(vin,vout,temps):
        return tuple(Bank(tuple(replace(p,R=p.R*(1+.002*(temps[p.ref]-20)))
                                for p in group)) for group in (parts,out))
    return provider


class Fixture:
    def __init__(self,route):
        import hashlib
        self.route = route
        text = artwork(route)
        self.digest = hashlib.sha256(text.encode()).hexdigest()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'buck.kicad_pcb'
            path.write_text(text)
            self.a = setup(path)
            self.board,self.transfer = board_model(path,self.a,{k:CONTACTS.get(k,35.) for k in NAMES},
                                                  pitch=.2,h=40.)
        self.base = prism_sources(self.a,3)
        self.mask = None

    def configure(self,pop):
        from haslam.em.thermal import Thermal
        if len(pop)!=4 or any(c not in COST for c in pop):
            raise ValueError("unknown population")
        mask = tuple(i for i,c in enumerate(pop) if c!='0')
        if not mask:
            raise ValueError("need populated input bank")
        if mask!=self.mask:
            active = [0,1,*[i+2 for i in mask],6,7,8]
            names = tuple(NAMES[i] for i in active[:-1])
            links = [self.board.junctions[i] for i in active[:-1]]
            self.thermal = Thermal(self.board.m,[.382],h=self.board.h,junctions=links)
            self.names,self.active,self.mask = names,active,mask
        self.provider = terminals(pop)

    def point(self,vin,level,initial=None,step=None,*,plain=False):
        from joint5 import reheat,recover
        start = perf_counter()
        if level not in ('full','screen') or vin not in (11.,13.,15.):
            raise ValueError("unsupported M6 operating point")
        direct = level=='full'
        h = step or (.025 if direct else .2)
        names = self.names
        count = len(names)
        seed = None
        def iteration(t):
            nonlocal seed
            temps = dict(zip(names,t[:count]))
            if direct:
                # Fresh, unprojected volume solve using only populated drives.
                args,geo = self.a
                args = (*args[:3],args[3][:,self.active],*args[4:])
                s = prism_sources((args,geo),len(args[0]),t[count:])
            else:
                s = restrict(reheat(self.base,np.tile(t[count:],2)),self.active)
            m = s.model
            b = device(m,vin,temps,self.provider,refs=names[2:])
            x,data,rec = solve(b,m,h,seed)
            seed = x
            watts,j,metrics = recover(s,b,data,rec)
            cells = self.transfer @ watts.reshape(2,-1).sum(0)
            grid,parts = self.thermal.solve_j(cells.reshape(self.thermal.shape),j)
            imbalance = self.thermal.h*self.thermal.p2*grid.sum()-watts.sum()-j.sum()
            if abs(imbalance)>1e-8:
                raise ArithmeticError("thermal balance")
            state = 25+np.r_[parts,self.transfer.T @ grid.ravel()]
            row = dict(vin=vin,metrics=metrics.tolist(),temperature_C=dict(zip(names,parts+25)),
                       power_W=dict(zip(names,j)),duty=x[-1],balance_W=data[6],
                       thermal_W=imbalance,modes=len(m.tau),R_ohm=m.R.tolist(),L_H=m.L.tolist(),
                       refs=names,capacitors=[vars(p) for bank in b.networks for p in bank.parts],
                       choke_H=b.choke*1e-9,winding_ohm=b.winding,high_ohm=b.high,low_ohm=b.low)
            return state,row
        cold = np.full(count+self.transfer.shape[1],25.)
        row = (fixed_point if plain else accelerate)(iteration,cold if initial is None else initial)
        row['seconds'] = perf_counter()-start
        return row
