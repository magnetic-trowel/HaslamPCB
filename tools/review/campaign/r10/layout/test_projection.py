# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent finite-volume flux integral for the sheet diagnostic."""
import random

import numpy as np
import pytest
from scipy.fft import dctn, idctn

from projection import dual


def finite(a,b,width,height,h):
    nx,ny = round(width/h),round(height/h)
    load = np.zeros((nx,ny))
    for sign,(x,y) in zip((1,-1),(a,b)):
        i,j = x/h-.5,y/h-.5
        for u in (int(i),int(i)+1):
            for v in (int(j),int(j)+1):
                load[u,v] += sign*(1-abs(u-i))*(1-abs(v-j))
    eigen = 4*(np.sin(np.pi*np.arange(nx)/(2*nx))[:,None]**2
               + np.sin(np.pi*np.arange(ny)/(2*ny))[None,:]**2)
    eigen[0,0] = 1.
    phi = idctn(dctn(load,norm="ortho")/eigen,norm="ortho")
    return ((np.diff(phi,axis=0)*((np.arange(ny)+.5)*h-height/2)*h).sum()
            -(np.diff(phi,axis=1)*((np.arange(nx)+.5)*h-width/2)[:,None]*h).sum())


def test_independent_moments():
    rng = random.Random(3184)
    rows = []
    for w,h in ((8,8),(20,6),(12,25),(7,28),(30,3)):
        for _ in range(5):
            a,b = [(rng.uniform(.5,w-.5),rng.uniform(.5,h-.5)) for _ in range(2)]
            exact = dual(*b,w,h,500)-dual(*a,w,h,500)
            assert dual(*b,w,h)-dual(*a,w,h)==pytest.approx(exact,abs=1e-10)
            rows.append([finite(a,b,w,h,p)-exact for p in (.25,.125,.0625,.03125)])
    rms = np.sqrt(np.mean(np.square(rows),axis=0))
    print("RMS signed area integral error",rms)
    assert np.all(np.diff(rms)<0)
    assert rms[-1]<.0001
    with pytest.raises(ValueError):
        dual(-1.,0.,10.,4.)
