# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Loaded AC port adjoints for continuous proposals, SI except mm edits."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
from coupon6 import LIBRARY,example
from geometry7 import Design,POP,render,inspect,partition,compose,extrude,PORTS,BAND,GRANT
from diffusion import cycle_field


def moved(d,z):
    return replace(d,x=z[0],width=z[1],via=z[2])


def operator(d,hz=5e6,span=.9,reference=None):
    # Translate the complete return end, including both barrel seams,
    # analytically. Re-polygonizing a moving circle can flip simplification
    # choices even for a sub-micron step. The first fixed land starts at 1.6.
    if reference is not None:
        base,origin = reference
        shift = d.via-origin.via
        d = replace(d,via=origin.via)
    # Only derivative probes bypass the manufacturing grid.
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'probe.kicad_pcb'
        path.write_text(render(d,.0001))
        inspect(path)
        topology = compose(partition(path,span),partition(path,span,True))
    if reference is not None:
        topology = transport(base,topology)
        xyz = topology.xyz.copy()
        x = xyz[:,:,0]
        x += shift*.001*np.clip((.0016-x)/.0002,0.,1.)
        topology = replace(topology,xyz=xyz)
    args,_ = extrude(topology,PORTS,2,band=BAND,grant=GRANT,assembly=True)
    model = cycle_field(*args).ports
    z = model.impedance(hz)
    s = 2j*np.pi*hz
    # Unit AC voltage excitation at the harness. The pickup is terminated,
    # capacitors retain their Foster branches and the output loop sees RL.
    parts = [LIBRARY[c] for c in POP]+list(example()[1].parts)
    term = [.045+s*2e-9,50.]
    for p in parts:
        v = p.R+s*p.L+1/(s*p.C)
        v += sum(r*s*t/(1+s*t) for t,r in p.rl)
        v += sum(r/(1+s*t) for t,r in p.rc)
        term.append(v)
    term.append(.04+s*4.7e-6)
    return z+np.diag(term),topology


def transport(a,b):
    """Keep the local stencil through Delaunay flips on a smooth patch."""
    from scipy.spatial import cKDTree
    x,ids = np.unique(a.xyz.reshape(-1,3),axis=0,return_inverse=True)
    y = np.unique(b.xyz.reshape(-1,3),axis=0)
    distance,other = cKDTree(y).query(x)
    if len(x)!=len(y) or len(set(other))!=len(x) or max(distance)>3e-6:
        raise ValueError("mesh event")
    xyz = y[other[ids.ravel()]].reshape(a.xyz.shape)
    def normals(t):
        return np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0])
    if np.any(np.sum(normals(xyz)*normals(a.xyz),axis=1)<=0):
        raise ValueError("mesh event")
    return replace(a,xyz=xyz,electrodes=b.electrodes)


def costs(A):
    x = np.linalg.solve(A,np.eye(len(A))[0])
    return np.array([x[0].real,abs(50*x[1])**2])


def adjoints(A):
    # dJ = Re(g^H dx), A dx = -dA x. One transpose solve for both
    # objectives, independent of the number of shape parameters.
    x = np.linalg.solve(A,np.eye(len(A))[0])
    g = np.zeros((len(A),2),complex)
    g[0,0] = 1
    g[1,1] = 2*50**2*x[1]
    lam = np.linalg.solve(A.conj().T,g)
    return lambda dA: -(lam.conj().T @ (dA @ x)).real


def gradient(d,h=.0004):
    A,sig = operator(d)
    pull = adjoints(A)
    columns = []
    for unit in np.eye(3):
        a,b = [operator(moved(d,d.vector()+side*h*unit),reference=(sig,d)) for side in (-1,1)]
        columns.append(pull((b[0]-a[0])/(2*h)))
    return costs(A),np.array(columns).T


def verify(d,steps=(.0008,.0002)):
    values,G = gradient(d)
    sig = operator(d)[1]
    worst = 0.
    for direction in [np.array([1.,-1.,1.]),np.array([-1.,1.,1.]),*np.eye(3)]:
        prediction = G @ direction
        for h in steps:
            lo,hi = [operator(moved(d,d.vector()+sign*h*direction),reference=(sig,d)) for sign in (-1,1)]
            reference = (costs(hi[0])-costs(lo[0]))/(2*h)
            error = abs(prediction-reference)/np.maximum(abs(reference),values*1e-5)
            worst = max(worst,float(max(error)))
            print(direction,h,'relative',error,flush=True)
    if worst>=.01:
        raise ArithmeticError("adjoint mismatch")
    return worst


if __name__=='__main__':
    print('start',verify(Design(8.03,.57,.73),(.0001,.0002)))
    print('second center',verify(Design(8.05,.57,.73)))
