# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Patch compression and mutual inductance for signed current moments."""
import math
import numpy as np


def compress(points,current,width,origin):
    # Preserve integrated vector current within each local patch. The
    # grouping frame follows the copper, independent of the FFT window.
    if width<=0 or not math.isfinite(width):
        raise ValueError("invalid patch width")
    bins=np.floor((points-origin)/[width,width,.001]).astype(np.int64)
    _,ids=np.unique(bins,axis=0,return_inverse=True)
    ids=ids.ravel()
    w=np.linalg.norm(current,axis=1)
    total=np.bincount(ids,w)
    keep=total>0
    centers=np.array([np.bincount(ids,x*w)[keep]/total[keep] for x in points.T]).T
    q=np.array([np.bincount(ids,x.real)+1j*np.bincount(ids,x.imag) for x in current.T]).T
    return centers,q[keep]


def mutual(a,b,radius):
    """Regularized partial inductance in nH. Adjoint product has no conjugate."""
    if not math.isfinite(radius) or radius<=0:
        raise ValueError("invalid magnetic kernel radius")
    from scipy.spatial.distance import cdist
    x,u=a
    y,v=b
    total=[]
    rhs=np.ascontiguousarray(np.column_stack((v.real,v.imag)))
    for i in range(0,len(x),128):
        kernel=cdist(x[i:i+128],y,'sqeuclidean')
        kernel+=radius**2
        np.sqrt(kernel,out=kernel)
        np.reciprocal(kernel,out=kernel)
        potential=kernel @ rhs
        total.append(np.sum(u[i:i+128]*(potential[:,:3]+1j*potential[:,3:])))
    return .1*complex(math.fsum(z.real for z in total),math.fsum(z.imag for z in total))
