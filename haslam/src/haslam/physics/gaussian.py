# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fuse interval averaging and reuse each corner primitive four times."""
from math import erfc,exp,sqrt,pi
import numpy as np
from numba import njit


@njit(cache=True)
def integrate(edges,other,t):
    n,m = len(edges)-1,len(other)-1
    tails = np.empty((n+1,m+1,len(t)))
    out = np.empty((n,m,len(t)))
    for i in range(n+1):
        for j in range(m+1):
            diff = abs(edges[i]-other[j])
            for k,x in enumerate(t):
                u = diff*x
                tails[i,j,k] = .5*(exp(-u*u)-sqrt(pi)*u*erfc(u)) if u<12 else 0.
    for i in range(n):
        a,b = edges[i],edges[i+1]
        for j in range(m):
            c,d = other[j],other[j+1]
            overlap = max(0.,min(b,d)-max(a,c))
            for k,x in enumerate(t):
                h,w,q = .5*(b-a)*x,.5*(d-c)*x,.5*(a+b-c-d)*x
                if abs(q)+h+w<.025:
                    second = (h*h+w*w)/3
                    y = 1-q*q-second+.5*(q**4+6*q*q*second+(h**4+w**4)/5+2*h*h*w*w/3)
                else:
                    y = (sqrt(pi)*x*overlap+tails[i+1,j,k]+tails[i,j+1,k]
                         -tails[i,j,k]-tails[i+1,j+1,k])/((b-a)*(d-c)*x*x)
                out[i,j,k] = y
    return out
