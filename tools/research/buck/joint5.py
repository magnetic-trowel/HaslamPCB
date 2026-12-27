# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One flux operator for the commutation path, pickup, banks and choke."""
import hashlib
from pathlib import Path
from time import perf_counter
from dataclasses import replace
import numpy as np
from mount5 import geometry,extrude,BAND,GRANT
from thermal46 import prism_sources,copper_factor
from diffusion import reduce,Spectrum
from parts5 import Candidate
from banks5 import Bank,example
from switch5 import attach

PCB = Path(__file__).with_name('joint5.kicad_pcb')
REFS = ('C1','C2','C3','C6','C7')
DRIVES = [[('J1.1','U1.1'),('U1.2','J1.2')],
          [('J3.1','J4.1'),('J4.2','J3.2')],
          *[[(j+'.1',r+'.1'),(r+'.2',j+'.2')]
            for j,r in zip(('J1',)*3+('J2',)*2,REFS)],
          [('U1.3','L1.1'),('L1.2','J2.1'),('J2.2','U1.2')]]


def assembly(path=PCB,depth=2,drives=DRIVES,cache=None,**kwargs):
    if len(drives)!=8 or any(not drive for drive in drives):
        raise ValueError("expected feed, pickup, five capacitor and choke ports")
    mesh,ports = geometry(path,(),(),drives=drives,**kwargs)
    return extrude(mesh,ports,depth,band=BAND,grant=GRANT,assembly=True,cache=cache)


CONTACTS = dict(U1=18.,L1=24.,C1=35.,C2=35.,C3=50.,C6=35.,C7=35.)
STEPS = dict(screen=.2,refine=.1,final=.05,full=.025)


def reheat(base,temperature):
    """Reassemble R in the stored current basis and rediagonalize.

    Coordinates are port currents and high-pass modes. The latter occur
    with negative sign in the current map. No frozen DC current split.
    """
    m = base.model
    n = len(m.R)
    factors = base.factors*np.sqrt(copper_factor(temperature,(len(base.xyz),)))[:,None,None]
    F = factors.reshape(-1,factors.shape[-1])
    link = m.tau[:,None]*m.g
    L = np.block([[m.L+m.g.T @ link,-link.T],[-link,np.diag(m.tau)]])
    field = reduce(F.T @ F,L,np.eye(n,len(L)),np.eye(n),m.band,GRANT)
    return replace(base,model=field.ports,
                   factors=factors @ np.column_stack((field.dc,-field.modes)))


def synthetic(vin,vout,temperatures):
    """Synthetic terminal ESR slope. No lumped mounting terms."""
    result = []
    for bank in example():
        parts = []
        for p in bank.parts:
            ratio = 1+.002*(temperatures[p.ref]-20)
            parts.append(replace(p,R=p.R*ratio,mount_R=0.,mount_L=0.))
        result.append(Bank(tuple(parts)))
    return tuple(result)


def device(model,vin,parts,provider,factory=Candidate,refs=REFS):
    # Candidate uses two loop diagonals to initialize its component data.
    # The joint integrator and SPICE deck replace both with all eight ports.
    engine = factory()
    engine.local_C = (parts['U1'],parts['L1'],parts[refs[0]],parts['C6'])
    init = Spectrum(np.diag(model.R.diagonal()[:2]),model.L[:2,:2],None,None,BAND)
    b = engine.device(init,vin)
    banks = provider(vin,b.target,parts)
    if (tuple(tuple(p.ref for p in bank.parts) for bank in banks)!=(refs[:-2],refs[-2:])
            or any(bank.field is not None or bank.mutual or any(p.mount_R or p.mount_L
                   for p in bank.parts) for bank in banks)):
        raise ValueError("need ordered terminal-only banks")
    return attach(b,banks)


def recover(sources,b,data,record):
    dt = record[:,0]/b.period
    n = len(sources.model.R)
    offset = n+2
    amps = record[:,offset:]
    moment = np.zeros((amps.shape[1],)*2)
    for j in range(0,len(dt),4096):
        a = amps[j:j+4096]
        moment += a.T @ (dt[j:j+4096,None]*a)
    copper = sources.watts(moment)
    powers = dt @ record[:,3:offset]
    external = b.term*moment[1,1]+b.rs*(dt @ (amps[:,0]+amps[:,2:n-3].sum(1))**2)
    if not np.allclose([dt.sum(),copper.sum(),copper.sum()+powers.sum()+external],
                       [1.,data[2],data[0]],rtol=1e-8,atol=1e-12):
        raise ArithmeticError("unclosed joint heat ledger")
    rms = np.sqrt(moment.diagonal()[2:n-1])
    return copper,powers,np.r_[data[[0,1,2,3,4,7,8]],rms,powers]


class Joint:
    def __init__(self,path=PCB,*,contacts=CONTACTS,provider=synthetic,pitch=.1,
                 h=40.,order=4,factory=Candidate,cache=None,**options):
        from joint_heat5 import board_model
        self.digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        self.factory = factory
        self.assembly = assembly(path,cache=cache,**options)
        self.depth = self.assembly[1][1]
        from diffusion import cycle_field,reduce
        self.base = prism_sources(self.assembly,order,solver=cycle_field if cache is not None else reduce)
        if set(contacts)!=set(CONTACTS):
            raise ValueError("supply all seven contact resistances")
        ordered = {k:contacts[k] for k in CONTACTS}
        self.board,self.transfer = board_model(path,self.assembly,ordered,pitch,h,
                                              options.get('plating',.020),cache)
        self.provider = provider
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=self.digest:
            raise ValueError("board changed during extraction")

    def run(self,vin=13.,level='screen',ambient=25.,start=None,*,capture=False,
            accelerated=True,initial=None):
        from electro5 import fixed_point
        from joint_cycle5 import solve
        if level not in STEPS or not 11<=vin<=15 or not -40<=ambient<=150:
            raise ValueError("outside line or temperature study")
        begin = perf_counter()
        seed = None
        shooting = {} if accelerated and level=='screen' else None
        def iteration(state):
            nonlocal seed
            temperatures = dict(zip(CONTACTS,state[:7]))
            cells = np.tile(state[7:],self.depth)
            if level=='full':
                # More shifts than field coordinates disables all projection.
                s = prism_sources(self.assembly,len(self.assembly[0][0]),
                                  cells.reshape(self.depth,-1))
            else:
                s = reheat(self.base,cells)
            b = device(s.model,vin,temperatures,self.provider,self.factory)
            x,data,rec = solve(b,s.model,STEPS[level],seed,history=shooting)
            seed = x
            copper,powers,metrics = recover(s,b,data,rec)
            watts = self.transfer @ copper.reshape(self.depth,-1).sum(0)
            grid,parts = self.board.solve_j(watts.reshape(self.board.shape),powers)
            rejected = self.board.h*self.board.p2*grid[[0,-1]].sum()
            balance = rejected-copper.sum()-powers.sum()
            if abs(balance)>1e-8:
                raise ArithmeticError("unclosed thermal ledger")
            result = dict(metrics=metrics,devices_C=dict(zip(CONTACTS,parts+ambient)),
                          parts_W=dict(zip(CONTACTS,powers)),surface=grid+ambient,
                          copper_W=copper.sum(),electrical_balance_W=data[6],
                          thermal_balance_W=balance,level=level,vin=vin,
                          modes=len(s.model.tau),duty=x[-1],hardware_validated=False,
                          branch_rms_A=dict(zip(REFS,metrics[7:12])),loss_W=data[0],
                          victim_V=data[1],sw_peak_V=data[3],ripple_V=data[4],
                          valley_A=data[7],peak_A=data[8])
            if capture:
                result.update(b=b,x=x,m=s.model,cell_W=watts.reshape(self.board.shape),
                              traces=rec[:,[1,12,13,14,15,16,2]].copy())
            return ambient+np.r_[parts,self.transfer.T @ grid.ravel()],result
        cold = np.full(len(CONTACTS)+self.transfer.shape[1],ambient if start is None else start)
        fallback = False
        if accelerated and level!='full':
            from loop5 import accelerate
            try:
                result = accelerate(iteration,cold if initial is None else initial)
            except (ArithmeticError,ValueError,np.linalg.LinAlgError):
                shooting = seed = None
                fallback = True
                result = fixed_point(iteration,cold)
        else:
            result = fixed_point(iteration,cold)
        return dict(result,seconds=perf_counter()-begin,fallback=fallback)
