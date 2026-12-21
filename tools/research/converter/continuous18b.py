# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fixed-clock continuous conduction with both diode commutations.

Shoot at the current where secondary conduction ends during turn-on.
Integrate back to gate closure using primary current as coordinate. Remove
the unused RL tails from the DCM solution. All currents primary-referred.
"""
from math import log1p
from numba import njit
from scipy.optimize import least_squares
from catalog13 import require
from flyback18 import pulse


@njit(cache=True)
def slope(ip,im,v,vr,r,s,L,lk):
    reflected = vr+s*(im-ip)
    dt = lk/(v-r*ip+reflected)
    return dt,-dt*reflected/L


@njit(cache=True)
def cycle(q,peak,v,vr,z,rp,s,ron,L,lk,steps):
    a,b,c,qi,pi,qc,pc,qs,ps,imax,off_cross = pulse(peak,v,vr,z,rp,s,ron,L,lk,steps)
    r = rp+ron
    t = -(L+lk)*log1p(-q*r/v)/r
    cut = (v*t-(L+lk)*q)/r
    a -= t
    qi -= cut
    pi -= (v*cut-.5*(L+lk)*q*q)/r
    valley = q
    step = q/steps
    on_cross = 0.
    for j in range(steps):
        x = q-step*j
        y = valley
        u,k = slope(x,y,v,vr,r,s,L,lk)
        w,l = slope(x-step/2,y-step*k/2,v,vr,r,s,L,lk)
        h,m = slope(x-step/2,y-step*l/2,v,vr,r,s,L,lk)
        g,n = slope(x-step,y-step*m,v,vr,r,s,L,lk)
        for ip,isec,dt in ((x,y-x,u),(x-step/2,y-x+step*(1-k)/2,2*w),
                           (x-step/2,y-x+step*(1-l)/2,2*h),(x-step,y-x+step*(1-m),g)):
            t = step*dt/6
            a += t
            qi += ip*t
            pi += ip*ip*t
            qs += isec*t
            ps += isec*isec*t
            on_cross += ip*isec*t
        valley -= step*(k+2*l+2*m+n)/6
    t = L*log1p(s*valley/vr)/s
    cut = (L*valley-vr*t)/s
    c -= t
    qs -= cut
    ps -= (.5*L*valley**2-vr*cut)/s
    return (a,b,c,qi,pi,qc,pc,qs,ps,imax,off_cross),valley,on_cross


def regulate_ccm(v,vr,z,rp,s,ron,L,lk,steps,floor,top,fs,current):
    duty = vr/(v+vr)
    delta = v*duty/(fs*(L+lk))
    mean = current/(1-duty)
    top = min(top,v/(rp+ron)*.999999)
    def residual(x):
        p,_,_ = cycle(x[0],x[1],v,vr,z,rp,s,ron,L,lk,steps)
        return sum(p[:3])*fs-1,p[7]*fs/current-1
    guess = [min(top,max(0.,mean-delta/2)),min(top,mean+delta/2)]
    fit = least_squares(residual,guess,bounds=(0.,top),gtol=1e-13,ftol=1e-13,xtol=1e-13)
    q,peak = map(float,fit.x)
    p,valley,cross = cycle(q,peak,v,vr,z,rp,s,ron,L,lk,steps)
    require(max(abs(fit.fun))<1e-8 and floor<=peak and 0<q<valley<p[9] and p[2]>0,
            'no periodic continuous solution')
    return peak,fs,p,valley,cross
