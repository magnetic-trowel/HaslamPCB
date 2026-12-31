# SPDX-License-Identifier: GPL-3.0-or-later
"""Large real mutual sums on irregular patches with a free-space Ewald split.

For D²=|x-y|²+r² split 1/D into erfc(T D)/D and erf(T D)/D. Only the
smooth second term is accelerated on regular grids. No board outline,
conducting path, current solve, or via wall is sampled onto those grids.
Small layer populations (e.g. links crossing a plane) are summed directly.
"""
import math

import numpy as np
from scipy.fft import rfft2, dctn, next_fast_len
from scipy.spatial.distance import cdist
from scipy.special import erf, erfc

# Work and memory limits for a single mutual calculation, independent of
# electrical targets. The FFT estimate includes both cached transforms and
# temporary grids. Direct blocks hold at most about 2 MiB of distances.
_DENSE = 100_000_000
_BLOCK = 256
_CELLS = 1024
_FFT_SPACE = 320 * 1024**2
_WORK = 2_000_000_000
_K = 9
_CUT = 5.5
_STEP = .145


def _exact(x, u, y, v, r):
    """Direct, including coincident centers, excluding the nH prefactor."""
    if not len(x) or not len(y):
        return 0.
    field = np.zeros_like(u)
    for j in range(0,len(y),_CELLS):
        b = slice(j,j+_CELLS)
        for i in range(0,len(x),_BLOCK):
            a = slice(i,i+_BLOCK)
            d = cdist(x[a],y[b],"sqeuclidean")
            d += r*r
            np.sqrt(d,out=d)
            np.reciprocal(d,out=d)
            field[a] += d @ v[b]
    return math.fsum((u*field).ravel())


def _weights(pos):
    """Centered 2k point Lagrange stencil. Shift by k-1 cells at the edge."""
    base = np.floor(pos).astype(int)
    nodes = np.arange(2*_K)
    offsets = (pos-base)[:,None] - (nodes+1-_K)
    bary = np.array([(-1.)**i*math.comb(2*_K-1,i) for i in nodes])
    on = offsets==0
    raw = np.divide(bary,np.where(on,1.,offsets))
    raw = np.where(on.any(axis=1)[:,None],on,raw)
    weights = raw/raw.sum(axis=1)[:,None]
    return base[:,None]+nodes, weights, abs(weights).sum(axis=1).max()


def _spectrum(x, u, origin, step, n, m):
    i,a,li = _weights((x[:,0]-origin[0])/step)
    j,b,lj = _weights((x[:,1]-origin[1])/step)
    # Restrict the scatter workspace to one chunk, not N x (2k)^2.
    grid = np.zeros((u.shape[1],n*m))
    for start in range(0,len(x),1024):
        c = slice(start,start+1024)
        index = (i[c,:,None]*m+j[c,None,:]).ravel()
        w = (a[c,:,None]*b[c,None,:]).reshape(len(a[c]),-1)
        for t in range(len(grid)):
            if np.any(u[c,t]):
                np.add.at(grid[t],index,(w*u[c,t,None]).ravel())
    f = rfft2(grid.reshape(-1,n,m),s=(2*n,2*m))
    return f, max(li,lj)


def _far(x, u, y, v, r, step, scale, shape, origin, heights):
    """Linear convolution (doubled extents), exact plane separation for each pair."""
    n,m = shape
    distance2 = (step*np.arange(n+1))[:,None]**2 + (step*np.arange(m+1))**2 + r*r
    total, left, leb = [], [], 1.
    for z in heights[0]:
        g = x[:,2]==z
        field,bound = _spectrum(x[g],u[g],origin,step,n,m)
        left.append((z,field))
        leb = max(leb,bound)
    symmetric = x is y and u is v
    for i,w in enumerate(heights[1]):
        if symmetric:
            right = left[i][1]
        else:
            g = y[:,2]==w
            right,bound = _spectrum(y[g],v[g],origin,step,n,m)
            leb = max(leb,bound)
        for z,field in (left[:i+1] if symmetric else left):
            d = np.sqrt(distance2+(z-w)**2)
            # K is separately even on x and y. A DCT-I on the quadrant
            # gives the full kernel spectrum including its two Nyquist lines.
            f = dctn(erf(scale*d)/d,type=1)
            def dot(a,b):
                return np.einsum("ijk,ijk->jk",a,b)
            powers = dot(field.real,right.real)+dot(field.imag,right.imag)
            powers[:,1:-1] *= 2.
            energy = np.sum(f*powers[:n+1])+np.sum(f[1:-1]*powers[-1:n:-1])
            total.append(2*energy if symmetric and z!=w else energy)
        del right
    return math.fsum(total)/(4*n*m),float(leb)


def _boxes(x,u,origin,side):
    cells=np.floor((x-origin)/side).astype(np.int64)
    order=np.lexsort(cells.T[::-1])
    ordered=cells[order]
    starts=np.r_[0,1+np.flatnonzero(np.any(ordered[1:]!=ordered[:-1],axis=1))]
    p,w=x[order],u[order]
    return {tuple(ordered[i]):(p[i:j],w[i:j]) for i,j in zip(starts,np.r_[starts[1:],len(order)])}


def _near(x,u,y,v,r,scale,work):
    """Adjacent cells contain every pair inside the bounded erfc tail."""
    side = _CUT/scale
    origin = np.minimum(x.min(axis=0),y.min(axis=0))
    a = _boxes(x,u,origin,side)
    symmetric = x is y and u is v
    b = a if symmetric else _boxes(y,v,origin,side)
    offsets = [(i,j,k) for i in (-1,0,1) for j in (-1,0,1) for k in (-1,0,1)
               if not symmetric or (i,j,k)<=(0,0,0)]
    total,pairs = [],0
    for (i,j,k),(X,U) in a.items():
        groups = [b[i+p,j+q,k+s] for p,q,s in offsets if (i+p,j+q,k+s) in b]
        if not groups:
            continue
        Y,V = map(np.concatenate,zip(*groups))
        pairs += len(X)*len(Y)
        if symmetric:
            # Self cell is last and includes both orders already. The
            # concatenated vectors are a copy, never the supplied currents.
            V[:-len(U)] *= 2.
            pairs += len(X)*(len(Y)-len(U))
        if pairs>work:
            raise ValueError("local magnetic sum exceeds work budget, try a coarser pitch")
        for first in range(0,len(Y),_CELLS):
            t = slice(first,first+_CELLS)
            for second in range(0,len(X),_BLOCK):
                z = slice(second,second+_BLOCK)
                d = cdist(X[z],Y[t],"sqeuclidean")
                d += r*r
                np.sqrt(d,out=d)
                # The same analytic bound covers *all* omitted pairs
                # outside the sphere, even those inside neighboring boxes.
                active = d<=side
                local = d[active]
                short = np.zeros_like(d)
                short[active] = erfc(scale*local)/local
                total.append(np.sum(U[z]*(short@V[t])))
    return math.fsum(total),pairs


def _bound(scale, step, leb, r, shift):
    """Analytic truncation and interpolation bound, excluding FP roundoff.

    erf(T D)/D = 2/sqrt(pi) integral[0,T] exp(-s² D²) ds. The Gaussian
    Fourier modulus bounds its 2k-th coordinate derivative by (2k)! s^(2k)/k!.
    On the central interval the nodal product peaks at the midpoint. Apply
    the remainder to x and y of both arguments, telescoping four successive
    interpolation operators. leb bounds each operator at the actual points.
    """
    stencil = math.prod(j+.5 for j in range(_K))**2
    err = 2*scale/math.sqrt(math.pi) * (step*scale)**(2*_K)*stencil/(
        (2*_K+1)*math.factorial(_K))
    # z grouping snaps coincident floating point layer coordinates only.
    # Full softened kernel has coordinate derivative bounded by 1/r².
    return (err*sum(leb**i for i in range(4)) +
            math.erfc(_CUT)*scale/_CUT + shift/(r*r))

def _planes(x, r):
    # Reconstruction of a weighted centroid can separate the same sheet by
    # several ULPs. Price every displacement in the kernel error bound.
    z = x[:,2]
    levels,index,counts = np.unique(np.rint(z/(r*1.e-12)), return_inverse=True,return_counts=True)
    index = index.ravel()
    mask = counts[index]>=768
    groups = np.unique(index[mask])
    if not len(groups):
        return mask,None,None,0.
    high = np.full(len(levels),-np.inf)
    low = -high
    np.maximum.at(high,index,z)
    np.minimum.at(low,index,z)
    mid = low+(high-low)/2
    pos = x[mask]
    pos[:,2] = mid[index[mask]]
    err = float(np.max(abs(pos[:,2]-z[mask])))
    return mask,pos,mid[groups],err


def _tiled(x,u,y,v,r):
    pairs = len(x)*len(y)
    if pairs>_WORK:
        raise ValueError("sparse magnetic sum exceeds work budget, try a coarser pitch")
    return .1*_exact(x,u,y,v,r),dict(method="blocked direct",pairs=pairs)


def solve(a,b,radius):
    """Evaluate a pair of real loop moment sets. Coordinates are in mm."""
    x,u = a
    y,v = b
    if not math.isfinite(radius) or radius<=0 or np.any(u.imag) or np.any(v.imag):
        raise ValueError("positive magnetic kernel radius and real moments required")
    u,v = (np.ascontiguousarray(w.real,dtype=float) for w in (u,v))
    pairs = len(x)*len(y)
    if pairs<=_DENSE:
        return _tiled(x,u,y,v,radius)
    l,X,z,dx = _planes(x,radius)
    t,Y,w,dy = (l,X,z,dx) if a is b else _planes(y,radius)
    if X is None or Y is None:
        return _tiled(x,u,y,v,radius)
    remaining = pairs-len(X)*len(Y)
    if remaining>_WORK:
        raise ValueError("off-layer magnetic sum exceeds work budget, try a coarser pitch")
    U = u[l]
    V = U if a is b else v[t]
    origin = np.minimum(X.min(axis=0),Y.min(axis=0))[:2]
    extent = np.maximum(X.max(axis=0),Y.max(axis=0))[:2]-origin
    # Cache only the less populous layer set. Keep all vector components,
    # including the vertical currents of contacts.
    if len(z)>len(w):
        X,U,Y,V,z,w = Y,V,X,U,w,z
    # Smooth the kernel more if a board is wide. A larger direct
    # neighborhood pays for the coarser convolution without changing
    # the interpolation order or sampling the actual copper differently.
    scale = .225/radius
    for _ in range(16):
        step = _STEP/scale
        shape = tuple(next_fast_len(math.ceil(span/step)+2*_K,real=True) for span in extent)
        storage = math.prod(shape)*(96*(len(z)+1)+184)
        if storage<=_FFT_SPACE:
            break
        scale *= .9*math.sqrt(_FFT_SPACE/storage)
    else:
        return _tiled(x,u,y,v,radius)
    direct = _exact(x[~l],u[~l],y,v,radius)+_exact(x[l],u[l],y[~t],v[~t],radius)
    near,count = _near(X,U,Y,V,radius,scale,_WORK-remaining)
    far,leb = _far(X,U,Y,V,radius,step,scale,shape,origin,(z,w))
    size = np.linalg.norm(U,axis=1).sum()*np.linalg.norm(V,axis=1).sum()
    envelope = float(.1*size*_bound(scale,step,leb,radius,dx+dy))
    value = .1*math.fsum((direct,near,far))
    if not math.isfinite(value) or not math.isfinite(envelope):
        raise ValueError("unresolved magnetic summation")
    return value,dict(method="free-space Ewald", pairs=pairs, direct_pairs=remaining,
                      near_pairs=count, spectral_shape=[2*n for n in shape],
                      kernel_error_nH=envelope, storage_estimate_bytes=storage,
                      scope="Analytic kernel interpolation, layer grouping and omitted tail. "
                            "Excludes floating point, current mesh and model error.")


def _difference(new, old):
    """A signed multiset difference. Cancel only byte-identical vector patches."""
    def rows(pair):
        x,u=pair
        return np.ascontiguousarray(np.column_stack((x,u.real)),dtype=np.float64)
    a,b=rows(new),rows(old)
    dtype=np.dtype((np.void,a.dtype.itemsize*a.shape[1]))
    # Cancel one equal occurrence per unique row. Extra occurrences, if
    # present, remain as explicit terms with their full multiplicity.
    _,i,j=np.intersect1d(a.view(dtype).ravel(),b.view(dtype).ravel(),return_indices=True)
    left,right=np.ones(len(a),bool),np.ones(len(b),bool)
    left[i]=False
    right[j]=False
    delta=np.concatenate((a[left],b[right]))
    delta[int(left.sum()):,3:]*=-1
    return delta[:,:3],delta[:,3:]


def transfer(reference, first, second, radius):
    """Reuse only the immediately preceding full-loop solve on this mesh.

    For full moments A,B and conductor-only C,D, the difference from
    M(A,B) is M(C-A,B) + M(C,D-B). Both corrections use the exact kernel,
    including every pair across patch boundaries and different origins.
    Their only approximation is floating point, excluded from the bound
    in the same way as in solve(). Never persist the basis across reports.
    """
    a,b,r,value,base=reference
    if (radius!=r or base.get("method")!="free-space Ewald" or
            any(x.ndim!=2 or x.shape[1]!=3 or x.shape!=u.shape or np.any(u.imag)
                or x.dtype!=np.float64 or u.real.dtype!=np.float64 for x,u in (a,b,first,second))):
        return
    da,db=_difference(first,a),_difference(second,b)
    work=len(da[0])*len(b[0])+len(db[0])*len(first[0])
    if work>min(_WORK,base["near_pairs"]+base["direct_pairs"]):
        return
    def correction(delta,other):
        return _exact(*delta,other[0],np.ascontiguousarray(other[1].real),r)
    result=math.fsum((value,.1*correction(da,b),.1*correction(db,first)))
    if not math.isfinite(result):
        raise ValueError("nonfinite correction to full transfer")
    return result,dict(method="full loop plus direct correction",
                       pairs=len(first[0])*len(second[0]),correction_pairs=work,
                       kernel_error_nH=base["kernel_error_nH"],scope=base["scope"])
