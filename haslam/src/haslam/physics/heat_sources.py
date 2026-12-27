# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative heat recovery from full or projected RT0 fields."""
from dataclasses import dataclass
import numpy as np
from .diffusion import Spectrum, reduce, reserve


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
        from .prism import resistance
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
