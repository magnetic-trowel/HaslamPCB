# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M4.6. Conservative heat sources in W for one frozen electrical operating point."""
from dataclasses import dataclass, replace
from time import perf_counter
import numpy as np

from broadband import BAND, GRANT, stage
from cycle45 import coefficients, _cycle
from design45 import Engine, classify
from diffusion import bars, reduce, Spectrum
from integrals import reserve


@dataclass
class Sources:
    model: Spectrum
    xyz: np.ndarray          # m, centres in assembly coordinates
    volume: np.ndarray       # m^3
    region: tuple            # conductor, pad, barrel or sheet
    layer: np.ndarray        # local depth slice
    factors: np.ndarray      # cell x orthogonal loss channel x reduced coordinate

    def watts(self,moment):
        """Contract the real second moment including DC and all cross terms."""
        a = self.factors
        watts = np.sum((a @ moment)*a,axis=(1,2))
        if not np.isfinite(watts).all() or watts.min() < -1e-13:
            raise ArithmeticError("invalid Joule heat")
        return np.maximum(watts,0.)

    def ac(self,hz,current):
        """One RMS port phasor. No full mesh solve."""
        self.model.impedance(hz)
        z = 2j*np.pi*hz*self.model.tau
        a = np.r_[current,(z/(1+z))*(self.model.g @ current)]
        return self.watts(np.outer(a,a.conj()).real)


def project(args,order,solver=reduce):
    full = solver(*args)
    model,q = full.ports.projection(order)
    modes = full.modes if q is None else full.modes @ q
    return model,np.column_stack((full.dc,-modes))


def copper_factor(temperature,shape):
    t = np.broadcast_to(temperature,shape)
    if not np.isfinite(t).all() or np.any((t < -40)|(t > 150)):
        raise ValueError("outside synthetic temperature study")
    return 1+.00393*(t-20)


def filament_sources(assembly,order,temperature=20.):
    args,axes = assembly
    r,L,D,P,band,grant = args
    t = copper_factor(temperature,(len(axes),))
    count = len(r)//len(t)
    length = axes[0][2]
    r = r*np.repeat(t,count)
    model,W = project((r,L,D,P,band,grant),order)
    centers,volumes = [],[]
    for y,z,_ in axes:
        yz = np.meshgrid((y[1:]+y[:-1])/2,(z[1:]+z[:-1])/2,indexing='ij')
        centers.append(np.column_stack((np.full(count,length/2),*(a.ravel() for a in yz))))
        volumes.append(length*np.outer(np.diff(y),np.diff(z)).ravel())
    return Sources(model,np.vstack(centers),np.concatenate(volumes),
                   tuple(np.repeat(np.arange(len(t)),count)),np.arange(len(r))%(len(axes[0][1])-1),
                   (np.sqrt(r)[:,None]*W)[:,None,:])


def prism_sources(assembly,order,temperature=20.,*,solver=reduce):
    args,geo = assembly
    mesh,d,B,avg,slope,arms,var,scale,normal = geo
    n = len(mesh.xyz)
    m = min(len(args[0]),(order+1)*args[3].shape[1])
    reserve(args[-1],(24<<20)+32*len(args[0])**2+256*n*d*m)
    weights = scale*copper_factor(temperature,(d,n))
    if np.any(weights!=scale):
        from prism import resistance
        args = (resistance(B,arms,var,weights,avg,slope),*args[1:])
    model,W = project(args,order,solver)
    return prism_factors(geo,model,W,weights)


def prism_factors(geo,model,W,weights):
    mesh,d,B,avg,slope,arms,var,scale,normal = geo
    n = len(mesh.xyz)
    e = B.shape[1]
    tang = W[:d*e].reshape(d,e,-1)
    flux = np.stack([B @ w for w in tang]).reshape(d,n,3,-1)
    # Mean vector and variance of affine RT0 currents, then the two
    # moments of linear face-normal flux. Orthogonal in the volume integral.
    factors = np.empty((d,n,6,W.shape[1]))
    factors[:,:,:3] = arms.transpose(0,2,1) @ flux
    factors[:,:,3] = np.sqrt(var)[:,None]*flux.sum(axis=2)
    for k,op in enumerate((avg,slope),4):
        factors[:,:,k] = (op @ W[d*e:]).reshape(d,n,-1)
    factors *= np.sqrt(weights)[:,:,None,None]
    dz = mesh.thickness/d
    offset = np.arange(d)-(d-1)/2
    xyz = mesh.xyz.mean(1)+offset[:,None,None]*normal*dz[:,None]
    region = tuple((net,mesh.electrodes[pad].name if pad>=0 else
                    'barrel' if abs(v[2])<.5 else 'sheet')
                   for net,pad,v in zip(mesh.nets,mesh.pads,normal,strict=True))
    volume = dz*mesh.sheet*d/scale
    return Sources(model,xyz.reshape(-1,3),np.tile(volume,d),region*d,
                   np.repeat(np.arange(d),n),factors.reshape(d*n,6,-1))


PARTS = ('external.source','Cin.esr','external.receiver','L1.winding','Cout.esr',
         'QH.channel','QL.channel','QH.reverse','QL.reverse','GH.drive','GL.drive')


@dataclass
class Heat:
    cells: Sources
    copper: np.ndarray
    parts: dict
    harmonic_Hz: np.ndarray
    amplitudes: np.ndarray
    bank_A: np.ndarray
    residual_W: float
    output_A: np.ndarray
    branch_rms: dict | None = None

    def harmonic(self,k):
        """In-band RMS contribution of harmonic k to each cell."""
        a = self.amplitudes[k]
        return self.cells.watts(np.outer(a,a.conj()).real)

    @property
    def onboard(self):
        return float(self.copper.sum()+sum(w for k,w in self.parts.items()
                                           if not k.startswith('external.')))

    def deposit(self,sites):
        """Explicit package/footprint heat nodes, coalescing shared paths."""
        result = {}
        for cause,w in self.parts.items():
            ref = cause.split('.')[0]
            if ref=='external':
                continue
            if not sites.get(ref):
                raise ValueError("missing thermal contact for "+ref)
            node = sites[ref]
            result[node] = result.get(node,0.)+w
        return self.cells.xyz,self.copper,result


def recover(cells,b,x,step,grant=GRANT,*,samples=8192):
    """Replay only the accepted period. Space scales with modes, never cells x time."""
    model = cells.model
    events = b.events(x[-1])
    n = 2*len(events)+int(np.ceil((b.period+3*np.minimum(np.diff(events[:,0]),48).sum())/step))
    cols = 17+len(model.tau)
    if type(samples)!=int or samples<2 or samples%2 or samples/2<=model.band*b.period*1e-9:
        raise ValueError("sample rate must exceed twice the model band")
    banks = getattr(b,'banks',None)
    branches = 0 if banks is None else sum(len(bank[0]) for bank in banks)
    reserve(grant,8*cols*(2*n+5*samples)+cells.factors.nbytes+32*n*(branches+1))
    log = np.zeros((n,cols))
    record = np.empty((n,branches+1,3)) if branches else None
    end,data = _cycle(x[:-1],events,*coefficients(model,b),step,log,getattr(b,'saturation',None),
                      banks,record)
    log = log[:np.count_nonzero(log[:,0])]
    dt = log[:,0]/b.period
    a = log[:,3:-12]
    copper = cells.watts(a.T @ (dt[:,None]*a))
    parts = dt @ log[:,-11:]
    if (not np.isfinite(parts).all() or min(parts)<-1e-14 or
            not np.allclose(end,x[:-1],rtol=0,atol=2e-7) or
            not np.allclose([dt.sum(),copper.sum(),copper.sum()+parts.sum()],
                            [1.,data[2],data[0]],rtol=1e-10,atol=1e-13)):
        raise ArithmeticError("unclosed heat ledger")
    # A separate, approximate spectral diagnostic. Never renormalize bins.
    grid = np.arange(samples)*b.period/samples
    # Locate the enclosing pair only once across all modal coordinates.
    times = np.r_[log[-1,1]-b.period,log[:,1],log[0,1]+b.period]
    right = np.searchsorted(times,grid)
    u = ((grid-times[right-1])/(times[right]-times[right-1]))[:,None]
    signal = ((1-u)*log[right-2,2:-11]+u*log[(right-1)%len(log),2:-11]).T
    hz = np.fft.rfftfreq(samples,b.period*1e-9/samples)
    hz = hz[hz<=model.band]
    bins = np.fft.rfft(signal).T[:len(hz)]/samples
    bins[1:] *= np.sqrt(2.)
    amps = bins[:,1:-1]
    spectral = cells.watts((amps.conj().T @ amps).real)
    ledger = dict(zip(PARTS,parts))
    rms = None
    if banks is not None:
        records = record[:len(log)]
        rms = {}
        offset = 0
        for name,bank,total in zip(('Cin','Cout'),b.networks,(log[:,2],log[:,-12])):
            chunk = records[:,offset:offset+len(bank.parts)]
            offset += len(bank.parts)
            if (not np.allclose(chunk[:,:,0].sum(1),total,atol=1e-10,rtol=1e-10)
                    or abs(dt @ chunk[:,:,1:].sum((1,2))-ledger.pop(name+'.esr'))>1e-11):
                raise ArithmeticError("bank current or loss mismatch")
            for p,branch in zip(bank.parts,chunk.transpose(1,0,2)):
                rms[p.ref] = float(np.sqrt(dt @ branch[:,0]**2))
                ledger[name+'.'+p.ref+'.internal'] = float(dt @ branch[:,1])
                if bank.field is None:
                    ledger[name+'.'+p.ref+'.mount'] = float(dt @ branch[:,2])
            if bank.field is not None:
                ledger[name+'.shared.mount'] = float(dt @ chunk[:,0,2])
    return Heat(cells,copper,ledger,hz,amps,bins[:,0],
                float(copper.sum()-spectral.sum()),bins[:,-1],rms)


class HeatEngine(Engine):
    """One retained dense bar assembly. The LRU stores only compact loss maps."""
    geometry = None

    def __init__(self,*,copper_C=20.,devices_C=20.,**kwargs):
        super().__init__(**kwargs)
        self.copper_C = copper_C
        self.devices_C = devices_C

    @property
    def copper_C(self):
        return self._copper_C

    @copper_C.setter
    def copper_C(self,value):
        self._copper_C = tuple(np.broadcast_to(value,(4,)))

    def build(self,layout,spec):
        key = (layout,spec,BAND)
        if self.geometry!=key:
            self.assembly = bars(*layout.prisms(),spec.width,spec.depth,band=BAND,
                                 grant=self.grant,points=spec.quadrature,assembly=True)
            self.geometry = key
        sources = filament_sources(self.assembly,spec.shifts,self.copper_C)
        return sources.model,sources

    def device(self,model,vin):
        if not -40<=self.devices_C<=150:
            raise ValueError("outside synthetic device study")
        b = stage(model,vin)
        # Explicit synthetic slopes per K, no implied part data.
        slopes = dict(high=.004,low=.004,winding=.00393,rin=.002,rout=.002)
        return replace(b,**{k:getattr(b,k)*(1+s*(self.devices_C-20)) for k,s in slopes.items()})

    def solve(self,layout,level,vin=13.):
        start = perf_counter()
        row,x,cells,b = self.evaluate(layout,level,vin)
        heat = recover(cells,b,x,self.levels[level].step_ns,self.grant)
        row.update(seconds=perf_counter()-start,onboard_W=heat.onboard,
                   parts_W=heat.parts,spectral_residual_W=heat.residual_W,
                   copper_C=self.copper_C,devices_C=self.devices_C,
                   evidence='synthetic',hardware_validated=False,
                   numerical_convergence='periodic',manufacturing_feasible=None,
                   uncertainty_W=None,uncertainty_V=None)
        return row,heat

    def score(self,layout,level,vin=13.):
        return self.solve(layout,level,vin)[0]


def audited_front(estimates,direct,margin):
    """Verify every deferral against full controls, then rerank close calls.

    The margin only schedules work. Missing controls never certify a front.
    """
    from design45 import front,dominates
    if set(estimates)!=set(direct) or not np.isfinite(margin) or not 0<=margin<1:
        raise ValueError("invalid paired audit")
    boxes = {}
    for k,value in estimates.items():
        a = np.asarray(value,float)
        if len(direct[k])!=2 or not np.isfinite(direct[k]).all():
            raise ValueError("invalid control")
        boxes[k] = a-margin*abs(a),a+margin*abs(a)
    keep,witness = classify(boxes)
    for loser,winner in list(witness.items()):
        if not dominates(direct[winner],direct[loser]):
            keep.append(loser)
            del witness[loser]
    return dict(front=front({k:direct[k] for k in keep}),retained=sorted(keep),witness=witness)


def scenario_front(cases):
    """Loss and receiver envelopes across a common set of sampled corners.

    Unknown feasibility never provides a witness against a feasible design.
    Unbounded cases remain in the audit set. No certification by sampling.
    """
    boxes,unknown,invalid = {},[],[]
    keys = set().union(*(set(rows) for rows in cases.values()))
    for name,rows in cases.items():
        if any(row['manufacturing_feasible'] is False for row in rows.values()):
            invalid.append(name)
            continue
        if not rows or set(rows)!=keys or any(
                r['manufacturing_feasible'] is not True or r['uncertainty_W'] is None
                or r.get('uncertainty_V') is None for r in rows.values()):
            unknown.append(name)
            continue
        a = np.array([r['values'][:2] for r in rows.values()])
        u = np.array([[r['uncertainty_W'],r['uncertainty_V']] for r in rows.values()])
        if np.any(u<0):
            raise ValueError("negative uncertainty")
        boxes[name] = ((a-u).min(0),(a+u).max(0))
    keep,witness = classify(boxes)
    return dict(state='provisional',retained=sorted(keep+unknown),unresolved=sorted(unknown),
                invalid=sorted(invalid),witness=witness,intervals=boxes)
