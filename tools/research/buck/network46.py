# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Linear RMS harmonic MNA. SI units. Separate electrical ports and heat contacts."""
from dataclasses import dataclass
import numpy as np
from integrals import reserve


@dataclass(frozen=True)
class Passive:
    owner: str                 # unique physical segment, e.g. C1.package
    site: str                  # thermal contact
    pins: tuple                # ordered (positive, negative) node pairs
    R: tuple                   # symmetric series matrices
    L: tuple
    inverse_C: tuple
    band: float
    poles: tuple = ()          # (seconds, PSD high-pass resistance matrix)
    slope: float = 0.          # resistance coefficient per K relative to 20 C

    def impedance(self,hz,temp):
        n = len(self.pins)
        if (not n or not self.owner or not self.site or not np.isfinite([self.band,temp]).all()
                or np.any(hz>self.band) or not -40<=temp<=150):
            raise ValueError("invalid passive model or operating range")
        def matrix(values):
            a = np.asarray(values,float)
            if (a.shape!=(n,n) or not np.isfinite(a).all() or not np.array_equal(a,a.T)
                    or np.linalg.eigvalsh(a).min()<0):
                raise ValueError("expected reciprocal PSD matrix")
            return a
        factor = 1+self.slope*(temp-20)
        if not np.isfinite(factor) or factor<=0:
            raise ValueError("invalid temperature law")
        s = 2j*np.pi*hz[:,None,None]
        z = factor*matrix(self.R)+s*matrix(self.L)+matrix(self.inverse_C)/s
        for tau,r in self.poles:
            if not np.isfinite(tau) or tau<=0:
                raise ValueError("expected stable relaxation")
            z += factor*matrix(r)*(s*tau/(1+s*tau))
        return z


@dataclass
class Response:
    volts: dict
    amps: dict
    watts: dict                 # per harmonic per owner
    sites: dict
    copper: np.ndarray          # sum over requested harmonics


def solve(field,pins,parts,drive,hz,amps,*,temperatures=None,grant=900<<20):
    """Excite a two-terminal current source. Field pins follow extraction order.

    Each port voltage is a drop in the supplied branch orientation. Paired
    loop ports already include the return. Never stamp that copper twice.
    """
    hz,amps = np.asarray(hz,float),np.asarray(amps,complex)
    if (hz.ndim!=1 or not len(hz) or np.any(hz<=0) or len(np.unique(hz))!=len(hz)
            or hz.shape!=amps.shape or not np.isfinite(amps).all()
            or len(pins)!=len(field.model.R)):
        raise ValueError("invalid AC excitation or field ports")
    temps = {} if temperatures is None else temperatures
    owners = ['copper']+[p.owner for p in parts]
    if len(set(owners))!=len(owners) or set(temps)-set(owners[1:]):
        raise ValueError("duplicate segment or unknown temperature")
    nodes = [*pins,*(pair for p in parts for pair in p.pins)]
    live,ground = drive
    names = list(dict.fromkeys(x for pair in nodes for x in pair))
    if live==ground or live not in names or ground not in names:
        raise ValueError("unconnected source")
    names.remove(ground)
    n,m = len(names),len(nodes)
    reserve(grant,128*len(hz)*((n+m)**2+len(field.model.tau)+1)+field.factors.nbytes)
    B = np.zeros((n,m))
    for j,(a,b) in enumerate(nodes):
        if a==b:
            raise ValueError("shorted port")
        for k,sign in ((a,1),(b,-1)):
            if k!=ground:
                B[names.index(k),j] = sign
    if np.linalg.matrix_rank(B)<n:
        raise ValueError("floating network")
    z = [field.model.impedance(hz)]+[p.impedance(hz,temps.get(p.owner,20.)) for p in parts]
    M = np.zeros((len(hz),n+m,n+m),complex)
    M[:,:m,m:] = -B.T
    M[:,m:,:m] = B
    offset = 0
    blocks = {}
    for key,value in zip(owners,z,strict=True):
        ix = slice(offset,offset+value.shape[-1])
        M[:,ix,ix] = value
        blocks[key] = ix
        offset = ix.stop
    rhs = np.zeros((len(hz),n+m,1),complex)
    rhs[:,m+names.index(live),0] = amps
    x = np.linalg.solve(M,rhs)[:,:,0]
    volts = dict(zip(names,x[:,m:].T))
    currents = {k:x[:,ix] for k,ix in blocks.items()}
    drops = x[:,m:] @ B
    watts = {k:np.sum((i.conj()*drops[:,blocks[k]]).real,axis=1)
             for k,i in currents.items()}
    i = currents['copper']
    a = 2j*np.pi*hz[:,None]*field.model.tau
    coord = np.column_stack((i,(a/(1+a))*(i @ field.model.g.T)))
    heat = field.watts((coord.conj().T @ coord).real)
    if (not np.isfinite(x).all() or min(v.min() for v in watts.values()) < -1e-12
            or not np.allclose(sum(watts.values()),(volts[live]*amps.conj()).real,
                               rtol=1e-8,atol=1e-13)
            or not np.isclose(heat.sum(),watts['copper'].sum(),rtol=1e-8,atol=1e-13)):
        raise ArithmeticError("harmonic heat balance")
    sites = {}
    for p in parts:
        sites[p.site] = sites.get(p.site,0.)+watts[p.owner].sum()
    return Response(volts,currents,watts,sites,heat)


def replay_bank(heat,field,pins,parts,drive,**kwargs):
    """One-way AC replacement study at fixed bank current, excluding DC."""
    return solve(field,pins,parts,drive,heat.harmonic_Hz[1:],heat.bank_A[1:],**kwargs)
