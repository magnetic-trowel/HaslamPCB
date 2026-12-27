# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cut-face finite volumes on a layered dielectric, coordinates in mm."""
from dataclasses import replace
from functools import lru_cache
from math import floor
import numpy as np
from numba import njit
import shapely as sh
from scipy import sparse
from noise16i import EPS
from catalog13 import require


@njit(cache=True)
def integrate(ring,nx,ny):
    # Green's theorem: integrate x dy in each cell. An edge contributes
    # a fraction in the crossed cell and a full strip to every cell right.
    out = np.zeros((ny,nx))
    strips = np.zeros_like(out)
    for l in range(len(ring)-1):
        x,y = ring[l]
        dx,dy = ring[l+1,0]-x,ring[l+1,1]-y
        if not dy:
            continue
        t = 0.
        ix,iy = floor(x),floor(y)
        while t<1:
            u = (ix+(dx>0)-x)/dx if dx else 2.
            v = (iy+(dy>0)-y)/dy
            stop = min(u,v,1.)
            if stop>t and 0<=iy<ny and 0<=ix<nx:
                length = (stop-t)*dy
                out[iy,ix] += (ix+1-x-.5*(stop+t)*dx)*length
                if ix+1<nx:
                    strips[iy,ix+1] += length
            if u<=v:
                ix += 1 if dx>0 else -1
            if v<=u:
                iy += 1 if dy>0 else -1
            t = stop
    for row in range(ny):
        total = 0.
        for col in range(nx):
            total += strips[row,col]
            out[row,col] += total
    return out


@lru_cache(384)
def patches(wkb,x,y,h,nx,ny):
    """Cache sparse boundary flux stencils, never potentials or net indices."""
    g = sh.from_wkb(wkb)
    out = np.zeros((ny,nx))
    for polygon in sh.get_parts(g):
        for i,ring in enumerate(sh.get_rings(polygon)):
            uv = (sh.get_coordinates(ring)-[x,y])/h
            require(uv.min()>=0 and (uv<=[nx,ny]).all(),'electrode outside field')
            out += (1 if not i else -1)*abs(integrate(uv,nx,ny))
    require(abs(out.sum()*h*h-g.area)<1.e-8 and out.max()<1+1e-8,'boundary flux area')
    rows,cols = np.where(out>1e-12)
    return rows,cols,out[rows,cols]


def partition(cu,h,bounds):
    x,y,u,v = bounds
    nx,ny = (int(np.ceil(span/h/2))*2 for span in (u-x,v-y))
    names = sorted({n for n,z in cu})
    levels = []
    for face in ('F.Cu','B.Cu'):
        entries = []
        for (net,z),g in cu.items():
            if z==face:
                j,i,f = patches(g.wkb,x,y,h,nx,ny)
                entries.append((j,i,np.full(len(j),names.index(net)),f))
        levels.append(tuple(map(np.concatenate,zip(*entries))) if entries else
                      (np.array([],int),)*3+(np.array([]),))
    return names,(ny,nx),levels


def restrict(grid):
    names,(ny,nx),levels = grid
    return names,(ny//2,nx//2),[(j//2,i//2,n,f/4) for j,i,n,f in levels]


@lru_cache(12)
def skeleton(shape,h,d,er,count):
    # Two dielectric slabs. Air cells get wider with distance. Keep the
    # lateral and vertical flux paths reciprocal including partial edge cells.
    links = []
    def connect(a,b,w):
        links.append((a.ravel(),b.ravel(),np.broadcast_to(w,a.shape).ravel()))
    def slab(step,depth,e):
        nonlocal count
        ny,nx = shape
        rows,cols = (int(np.ceil(n/step)) for n in shape)
        ids = np.arange(count,count+rows*cols).reshape(rows,cols)
        count += ids.size
        dy = np.minimum(step,ny-np.arange(rows)*step)*h
        dx = np.minimum(step,nx-np.arange(cols)*step)*h
        connect(ids[1:],ids[:-1],e*depth*dx/(.5*(dy[1:]+dy[:-1])[:,None]))
        connect(ids[:,1:],ids[:,:-1],e*depth*dy[:,None]/(.5*(dx[1:]+dx[:-1])))
        return ids,dy[:,None]*dx
    a,area = slab(1,d/2,er)
    b,_ = slab(1,d/2,er)
    connect(a,b,area*(2*er/d))
    faces = []
    for core in (a,b):
        prev = core
        step = 2
        old = 0.
        while step*h<=32 or step==2:
            ids,cell = slab(step,step*h,1.)
            parent = ids[np.arange(prev.shape[0])[:,None]//2,np.arange(prev.shape[1])//2]
            if step==2:
                faces.append((core,parent))
            else:
                connect(prev,parent,old_area/(.5*(old+step*h)))
            prev,old,old_area = ids,step*h,cell
            step *= 2
    return list(links),faces,count


def surface(grid,h,gap,er,backend='COLAMD',level=None,adaptive=None,capture=None):
    names,shape,levels = grid
    n = len(names)
    if adaptive is None:
        fixed,faces,count = skeleton(shape,h,gap,er,n)
    else:
        fixed,faces,count,half = adaptive
    links = fixed.copy()
    for (core,air),(j,i,net,f) in zip(faces,levels):
        uncovered = np.ones(shape)
        np.add.at(uncovered,(j,i),-f)
        require(uncovered.min()>-1e-8,'overlapping surface charge')
        boundary = f*(4*er*h*h/gap) if adaptive is None else f*h*h/half[j,i]
        series = gap/(4*er)+h if adaptive is None else half.ravel()+h
        links += [(core[j,i],net,boundary),(air[j,i],net,f*h),
                  (core.ravel(),air.ravel(),np.maximum(0.,uncovered.ravel())*h*h/series)]
    i,j,w = map(np.concatenate,zip(*links))
    mat = sparse.coo_matrix((w,(i,j)),shape=(count,count)).tocsc()
    mat += mat.T
    K = (sparse.diags(np.asarray(mat.sum(axis=1)).ravel())-mat).tocsc()
    K.eliminate_zeros()
    B = K[n:,:n].toarray()
    try:
        X = update(K[n:,n:].tocsc(),B,backend,level)
    except RuntimeError as exc:
        raise ValueError('electric field singular') from exc
    C = EPS*(K[:n,:n].toarray()-B.T @ X)
    require(np.isfinite(C).all() and abs(C.sum(axis=1)).max()<1e-21 and
            abs(C-C.T).max()<1e-21 and (C-np.diag(C.diagonal())).max()<1e-22,
            'nonpassive cut-face field')
    C = np.minimum(0.,(C+C.T)/2)
    np.fill_diagonal(C,-C.sum(axis=1))
    if capture is not None:
        capture(K,-X,faces,half,names,C)
    return C


def network_pair(path,h=.48,*,shift=(0.,0.),backend='COLAMD',reuse=False):
    from noise16i import wiring
    board,cu,rl,gap,er = wiring(path)
    x,y,u,v = sh.total_bounds(list(cu.values()))
    bounds = (4*floor((x-3)/4)+shift[0],4*floor((y-3)/4)+shift[1],u+3,v+3)
    grid = partition(cu,h,bounds)
    def solve(g,p):
        return g[0],surface(g,p,gap,er,backend,(p==h) if reuse else None),rl
    return solve(restrict(grid),2*h),solve(grid,h)


def compress(f,order=10):
    src = f['sources']
    model,Q = src.model.projection(order)
    if Q is None:
        return
    ports = len(model.R)
    a = src.factors
    factors = np.concatenate((a[:,:,:ports],a[:,:,ports:] @ Q),axis=2)
    f['heater'] = replace(src,model=model,factors=factors)

# Per-worker immutable sparse factors for nearby changes at both resolutions.
# Same geometry with different values already shares the entire extraction.
_FACTORS = {}
_MAGNETIC = {}
from collections import Counter
stats = Counter()


def update(A,B,backend,level):
    old = _FACTORS.get(level)
    if old is not None and old[0].shape==A.shape and old[1].shape==B.shape:
        K,F,lu,X = old
        delta = A-K
        changed = np.union1d(delta.indices,np.flatnonzero(np.any(F!=B,axis=1)))
        # For a symmetric perturbation confined to S, solve only the
        # affected columns. Bound dense workspace and check the full residual.
        n = len(changed)
        if n==0:
            stats['identical'] += 1
            return X
        if n<=18:
            cols = np.zeros((A.shape[0],n))
            cols[changed,np.arange(n)] = 1.
            Z = lu.solve(cols)
            D = delta[changed][:,changed].toarray()
            rhs = (B-F)[changed]-D @ X[changed]
            Y = X+Z @ np.linalg.solve(np.eye(n)+D @ Z[changed],rhs)
            if np.max(abs(A @ Y-B))<1e-10:
                stats['updated'] += 1
                return Y
    if level is not None:
        _FACTORS.pop(level,None)
    if backend in ('cholesky','reverse_cholesky'):
        if backend=='reverse_cholesky':
            return update(A[::-1,::-1].tocsc(),B[::-1],'cholesky',None)[::-1]
        # A grounded reciprocal finite volume operator is SPD. Verify the
        # original equations before accepting the optional CHOLMOD solve.
        try:
            from cvxopt import cholmod,matrix,spmatrix
            lower = sparse.tril(A,format='coo')
            mat = spmatrix(lower.data,lower.row,lower.col,A.shape)
            rhs = matrix(B)
            cholmod.linsolve(mat,rhs)
            X = np.asarray(rhs)
            if np.max(abs(A @ X-B))<1e-10:
                stats['cholesky'] += 1
                return X
        except (ImportError,ArithmeticError,ValueError):
            pass
        backend = 'COLAMD'
    if backend=='reverse':
        # Independent control ordering for a fresh factorization.
        return update(A[::-1,::-1].tocsc(),B[::-1],'COLAMD',None)[::-1]
    lu = sparse.linalg.splu(A,permc_spec=backend,diag_pivot_thresh=0.,options=dict(SymmetricMode=True))
    X = lu.solve(B)
    if level is not None and lu.nnz<=4_000_000:
        _FACTORS[level] = A,B,lu,X
    stats['factored'] += 1
    return X


def incremental(mesh,cache):
    from kernel12d import magnetic
    from energy15f import corrected
    global _MAGNETIC
    # Keep the uncorrected pair integrals separate from energy repairs.
    matrix = magnetic(mesh,_MAGNETIC)
    stats['retained_faces'] += _MAGNETIC['retained']
    stats['faces'] += len(matrix)
    if matrix.nbytes>96<<20:
        _MAGNETIC = {}
    return corrected(mesh,matrix.copy(),{})
