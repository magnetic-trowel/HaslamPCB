# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Energy checks and high-coupling prism integration for the circulation solver."""
from time import perf_counter
import numpy as np
from scipy import linalg
from numba import njit
from .magnetic_kernel import geometry_data,potential,near,magnetic


class EnergyError(ArithmeticError):
    """Unverified field. Remeshing is allowed. Continuing is not."""


def check_energy(matrix,label='magnetic'):
    """Test the original finite matrix with a conservative shifted Cholesky.

    Rump (2006), Corollary 2.4 and Section 3 bound I. Bound the trace by
    n * max(diagonal). Never use the shifted matrix for simulation.
    """
    matrix = np.asarray(matrix)
    if matrix.ndim!=2 or matrix.dtype!=np.float64:
        raise EnergyError(label+' requires real binary64 matrix')
    n = len(matrix)
    if not n or matrix.shape!=(n,n) or not np.isfinite(matrix).all() or not np.array_equal(matrix,matrix.T):
        raise EnergyError(label+' matrix invalid')
    hi = float(np.max(matrix.diagonal()))
    if hi<=0 or hi<np.finfo(float).tiny*2**54 or n>=2**24:
        raise EnergyError(label+' matrix scale')
    shift = ((n+1)*n*np.finfo(float).eps*4)*hi
    if not np.isfinite(shift) or shift<=0:
        raise EnergyError(label+' shift out of range')
    test = np.array(matrix,dtype=float,order='F',copy=True)
    test.flat[::n+1] = np.nextafter(matrix.diagonal()-shift,-np.inf)
    _,info = linalg.lapack.dpotrf(test,lower=1,clean=0,overwrite_a=True)
    if info:
        raise EnergyError(f'{label} energy not verified at pivot {info}/{n}')
    return shift


@njit(cache=True)
def directed(i,j,tri,t,normal,area,length,unit,x,w):
    # Duffy square-to-triangle integration on the receiver, analytical
    # source potential. For equal, coplanar foils the absolute separation
    # of two uniform depths has density 2(1-s). Resolve s=0 via s=z^2.
    acc = 0.
    for a in range(len(x)):
        for b in range(len(x)):
            p = tri[i,0]*x[a]+(1-x[a])*(x[b]*tri[i,1]+(1-x[b])*tri[i,2])
            val = 0.
            for k in range(len(x)):
                z = x[k]
                dz = t[i]*z*z
                val += 4*z*(1-z*z)*w[k]*potential(p[0],p[1],p[2]+dz,j,tri,normal,area,length,unit)
            acc += 2*(1-x[a])*w[a]*w[b]*val
    return acc/area[j]


@njit(cache=True)
def integrate(ids,tri,t,normal,area,length,unit,x,w):
    values = np.empty(len(ids))
    for k in range(len(ids)):
        i,j = ids[k]
        values[k] = .5*(directed(i,j,tri,t,normal,area,length,unit,x,w)+
                        directed(j,i,tri,t,normal,area,length,unit,x,w))
    return values


@njit(cache=True)
def candidates(g,tri,t,threshold):
    pairs = []
    bad = 0
    maximum = 0.
    for i in range(len(t)):
        for j in range(i):
            product = g[i,i]*g[j,j]
            square = g[i,j]**2
            maximum = max(maximum,square/product)
            if square>=product:
                bad += 1
            if (square>threshold**2*product and t[i]==t[j] and
                tri[i,0,2]==tri[i,1,2]==tri[i,2,2]==tri[j,0,2]==tri[j,1,2]==tri[j,2,2]):
                pairs.append((i,j))
    return pairs,bad,np.sqrt(maximum)


def corrected(mesh,g,stats,order=10,threshold=.45,*,retained=None):
    t = perf_counter()
    pairs,bad,worst = candidates(g,mesh.xyz,mesh.thickness,threshold)
    if retained is not None:
        # Unchanged pairs already contain the high-order value when needed.
        pairs = [(i,j) for i,j in pairs if not (retained[i] and retained[j])]
    stats.update(violations=bad,max_ratio=worst,integrated=len(pairs),order=order,threshold=threshold)
    if pairs:
        _,args = geometry_data(mesh,diagonal=False)
        tri,_,normal,area,_,length,unit = args[:7]
        ids = np.asarray(pairs,dtype=np.int64)
        x,w = np.polynomial.legendre.leggauss(order)
        values = integrate(ids,tri,mesh.thickness,normal,area,length,unit,(x+1)/2,w/2)
        if not np.isfinite(values).all() or values.min()<=0:
            raise EnergyError('invalid corrected mutual')
        i,j = ids.T
        peak = np.argmax(g[i,j]/np.sqrt(g[i,i]*g[j,j]))
        stats.update(worst_pair=ids[peak].tolist(),before=g[i[peak],j[peak]],after=values[peak],
                     nets=[mesh.nets[k] for k in ids[peak]],
                     triangles_mm=(tri[ids[peak]]*1e3).tolist())
        g[i,j] = g[j,i] = values
    _,left,ratio = candidates(g,mesh.xyz,mesh.thickness,1.)
    stats.update(remaining=left,corrected_ratio=ratio,correction_s=perf_counter()-t)
    if left:
        raise EnergyError('mutual exceeds self-energy bound')
    return g

@njit(cache=True)
def edge_probe(ids,diag,tri,c,n,a,radius,length,unit,points,offset,t,cov,trace):
    worst = 0.
    bad = 0
    witness = (-1,-1)
    for k in range(len(ids)):
        i,j = ids[k]
        value = .5*(near(i,j,True,tri,points,n,a,length,unit,offset)+
                    near(j,i,True,tri,points,n,a,length,unit,offset))
        ratio = value/np.sqrt(diag[i]*diag[j])
        if ratio>=1:
            bad += 1
        if ratio>worst:
            worst,witness = ratio,(i,j)
    return bad,worst,witness


def preflight(mesh):
    """Linear-storage warning on shared sides. This cannot certify a mesh."""
    start = perf_counter()
    tri = mesh.xyz
    ids = np.unique(tri.reshape(-1,3),axis=0,return_inverse=True)[1].reshape(-1,3)
    nxt = np.roll(ids,1,axis=1)
    codes = (np.minimum(ids,nxt)*(3*len(ids))+np.maximum(ids,nxt)).ravel()
    order = np.argsort(codes)
    shared = codes[order[1:]]==codes[order[:-1]]
    pairs = np.column_stack((order[1:][shared],order[:-1][shared]))//3
    diag,args = geometry_data(mesh)
    count,ratio,pair = edge_probe(pairs,diag,*args)
    result = dict(bad_edges=count,edge_ratio=ratio,pair=pair,probe_s=perf_counter()-start)
    if pair[0]>=0:
        result.update(nets=[mesh.nets[k] for k in pair],triangles_mm=(tri[list(pair)]*1e3).tolist())
    return result


def guard(h,mass):
    return dict(magnetic_shift=check_energy(h,'magnetic'),
                resistive_shift=check_energy((mass+mass.T)*.5,'resistive'))


def verified_kernel(stats):
    # Isolate the low-order cache. Never mix corrected and original entries
    # across refinement levels or different quadrature choices.
    def assemble(mesh,cache):
        g = magnetic(mesh)
        return corrected(mesh,g,stats)
    return assemble
