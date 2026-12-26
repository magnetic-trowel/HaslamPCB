# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two-surface Maxwell capacitance. Lengths in mm."""
import numpy as np
import shapely as sh
from scipy import sparse


def require(ok,why):
    if not ok:
        raise ValueError(why)


EPS = 8.8541878128e-15  # F/mm


def maxwell(cu,gap,pitch,er,*,adaptive=False):
    """Kron reduction of two linked sheets. Neumann exterior. Linear vertical
    flux in the core, constant lateral field in each half and a fringe air
    volume stack. Aggregate empty cells away from copper to limit factor fill.
    """
    require(np.isfinite([pitch,gap,er]).all() and min(pitch,gap)>0 and er>=1,'invalid field dimensions')
    names = sorted({n for n,z in cu})
    x,y,u,v = sh.total_bounds(list(cu.values()))
    pad = max(3.,2*gap)
    a = np.arange(x-pad,u+pad,pitch)
    b = np.arange(y-pad,v+pad,pitch)
    ids = np.full((2,len(b),len(a)),-1,np.int32)
    for (net,z),g in cu.items():
        l,t,r,d = g.bounds
        i,j = a.searchsorted([l,r],side='left')
        h,k = b.searchsorted([t,d],side='left')
        sh.prepare(g)
        view = ids[int(z=='B.Cu'),h:k+1,i:j+1]
        view[sh.intersects_xy(g,a[i:j+1],b[h:k+1,None])] = names.index(net)
    n = len(names)
    require(len(np.unique(ids[ids>=0]))==n,'unresolved conductor')
    from scipy.ndimage import maximum_filter
    free = ids<0
    z,j,i = np.where(free)
    group = (z*len(b)+j//4)*len(a)+i//4
    fine = maximum_filter((~free).any(axis=0),size=11)[j,i]
    group[fine] = ids.size+np.arange(fine.sum())
    ids[free] = n+np.unique(group,return_inverse=True)[1]
    widths = np.ones(ids.shape,np.int8)
    widths[z[~fine],j[~fine],i[~fine]] = 4
    links = []
    for axis in range(3):
        q = ids.swapaxes(0,axis)
        l,r = q[:-1],q[1:]
        keep = l!=r
        if axis:
            size = widths.swapaxes(0,axis)
            weight = er*gap/(size[:-1]+size[1:])[keep]
        else:
            weight = np.full(keep.sum(),er*pitch**2/gap)
        links.append((l[keep],r[keep],weight))
    # Exterior air can carry fields over an intervening grounded trace.
    # Stack expanding control volumes above and below the metal. Each
    # parent receives vertical flux from the full area of its children.
    count = int(ids.max())+1
    if adaptive:
        # Resolve a third core potential where an auxiliary conductor
        # meets a different potential across or beside the dielectric.
        # A half-depth slab on each surface becomes a quarter-depth
        # slab here. The remaining half belongs to the new midplane.
        sensitive = np.isin(ids,[names.index(n) for n in ('FB','COMP','CZ') if n in names]).any(axis=0)
        patch = maximum_filter(sensitive,size=2*max(1,round(gap/pitch))+1)
        middle = np.full(patch.shape,-1,np.int32)
        middle[patch] = np.arange(count,count+patch.sum())
        count += patch.sum()
        links = []
        for face,size in zip(ids,widths):
            links.append((face[patch],middle[patch],np.full(patch.sum(),2*er*pitch**2/gap)))
            for axis in (0,1):
                q = face.swapaxes(0,axis)
                u = size.swapaxes(0,axis)
                v = patch.swapaxes(0,axis)
                keep = q[:-1]!=q[1:]
                weight = er*gap/(u[:-1]+u[1:])*np.where(v[:-1]&v[1:],.5,1.)
                links.append((q[:-1][keep],q[1:][keep],weight[keep]))
        links.append((ids[0,~patch],ids[1,~patch],np.full((~patch).sum(),er*pitch**2/gap)))
        for axis in (0,1):
            q = middle.swapaxes(0,axis)
            keep = (q[:-1]>=0)&(q[1:]>=0)
            links.append((q[:-1][keep],q[1:][keep],np.full(keep.sum(),er*gap/2)))
    for face in ids:
        below = face
        h = 0.
        step = 1
        for scale in (max(2,round(.75/pitch)),2,2,2,2):
            rows,cols = below.shape
            above = np.arange(count,count+((rows+scale-1)//scale)*((cols+scale-1)//scale),
                              dtype=np.int32).reshape((rows+scale-1)//scale,-1)
            count += above.size
            width = step*pitch
            depth = width*scale
            dx = np.minimum(step,len(a)-np.arange(cols)*step)*pitch
            dy = np.minimum(step,len(b)-np.arange(rows)*step)*pitch
            target = above[np.arange(rows)[:,None]//scale,np.arange(cols)//scale]
            links.append((below.ravel(),target.ravel(),(dy[:,None]*dx*2/(depth+h)).ravel()))
            step *= scale
            for axis,span in enumerate((len(a),len(b))):
                q = above.swapaxes(0,axis)
                widths = np.minimum(step,span-np.arange(q.shape[1])*step)*pitch
                links.append((q[:-1].ravel(),q[1:].ravel(),np.tile(widths,len(q)-1)))
            below,h = above,depth
    l,r,w = map(np.concatenate,zip(*links))
    mat = sparse.coo_matrix((w,(l,r)),shape=(count,)*2).tocsc()
    mat += mat.T
    mat = sparse.diags(np.asarray(mat.sum(axis=1)).ravel())-mat
    block = mat[n:,:n].toarray()
    try:
        lu = sparse.linalg.splu(mat[n:,n:].tocsc(),permc_spec='COLAMD',diag_pivot_thresh=0.,
                                options=dict(SymmetricMode=True))
        X = lu.solve(block)
    except RuntimeError as exc:
        raise ValueError('electrostatic factorization failed') from exc
    C = EPS*(mat[:n,:n].toarray()-block.T@X)
    require(np.allclose(C,C.T,rtol=1e-8,atol=1e-23) and np.max(C-np.diag(C.diagonal()))<1e-22
            and max(abs(C.sum(axis=1)))<1e-21,'nonpassive capacitance matrix')
    C = np.minimum(0.,(C+C.T)*.5)
    np.fill_diagonal(C,-C.sum(axis=1))
    return names,C
