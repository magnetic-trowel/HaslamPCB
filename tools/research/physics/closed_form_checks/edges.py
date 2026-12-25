# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Overshoot closed form against the ODE of an erf edge; L I / t_i against an LC tank under an erf current edge and under a sharp-cornered ramp; dV/V in a matched line."""
import numpy as np, math
from scipy.integrate import quad
from scipy.special import erf
from haslam.physics import priors as PR, criteria as CR, width as W, kernels as K
print("== overshoot closed form (priors.hot_loop_budget) vs ODE of an erf edge into series L R C; ratio t_sw/T")
def ode(t_sw,T,Q,edge='erf'):
    w=2*math.pi/T; n=200000; t0=max(4*t_sw,T); t=np.linspace(-t0,t0+6*T,n); dt=t[1]-t[0]
    s=t_sw/2.563
    if edge=='erf': vs=.5*(1+erf(t/s/2**.5))
    else: vs=np.clip(t/(t_sw/.8)+.5,0,1)
    # exact via convolution with impulse response
    a=w/(2*Q); wd=math.sqrt(w*w-a*a); z=np.arange(int(12*T/dt)+1 if 12*T/dt<n else n)*dt; h=w*w/wd*np.exp(-a*z)*np.sin(wd*z)
    m=1<<int(math.ceil(math.log2(n+len(h)))); v=np.fft.irfft(np.fft.rfft(vs-0,m)*np.fft.rfft(h,m),m)[:n]*dt
    return v.max()-1
for Q in (3,8,20):
    print("Q",Q,[(r,round(math.exp(-(2*math.pi*r/2.563)**2/2)*math.exp(-math.pi/2/Q),3),round(ode(r,1.,Q),3),round(ode(r,1.,Q,'ramp'),3)) for r in (.05,.1,.2,.3,.4,.5,.7,1.)])
print("budget L check at the class priors: allowed a, L_max, a by ODE at that L")
for cl,v,c,t in (("buck",12,None,None),("buck",5,None,None),("buck",24,None,None),("half_bridge",48,None,None),("half_bridge",48,None,1.5),("bridge_driver",12,None,None)):
    b=PR.hot_loop_budget(cl,v,c,t); c0,t0,_,m,q=PR.CELL_CLASS[cl]; C=c or (PR.GAN_C_OSS_PF if t and t<=2 else c0); ts=t or t0; va=PR.v_abs_rating(v); a=(.85*va-v)/v
    T=2*math.pi*math.sqrt(b.value*C*1e-3); print(cl,v,f"a {a:.3f} L {b.value:.3f} nH, t/T {ts/T:.2f}, ODE overshoot {ode(ts,T,q):.3f} (ratio {ode(ts,T,q)/a:.2f})  ramp {ode(ts,T,q,'ramp'):.3f}")
    # L that gives exactly a by ODE
    lo,hi=1e-3,200.
    f=lambda L:ode(ts,2*math.pi*math.sqrt(L*C*1e-3),q)-a
    for _ in range(40):
        mid=math.sqrt(lo*hi); lo,hi=(mid,hi) if f(mid)<0 else (lo,mid)
    print("   L by ODE",round(lo,3),"closed/ODE",round(b.value/lo,2))
print("== evaluator's L I/t_i vs LC tank driven by a current edge of length t_i (Q=8, 3): peak / (L I / t_i), ramp then erf edge")
def tank(x,Q=8.,erf_edge=False):   # x=t_i/T
    T=1.;w=2*math.pi;n=60000;t=np.linspace(0,(4*x if erf_edge else x)+4,n);dt=t[1]-t[0];s=x/2.563
    src=np.exp(-((t-5*s)/s)**2/2)/s/math.sqrt(2*math.pi) if erf_edge else (t<x)/x; a=w/2/Q;wd=math.sqrt(w*w-a*a);h=w*w/wd*np.exp(-a*t)*np.sin(wd*t)
    m=1<<18; v=np.fft.irfft(np.fft.rfft(src,m)*np.fft.rfft(h,m),m)[:n]*dt   # v/(L I) in 1/T units
    return v.max()*x
print([(x,round(tank(x),2),round(tank(x,3.),2)) for x in (.05,.1,.16,.25,.5,.75,1,2,5)])
print([(x,round(tank(x,erf_edge=True),2),round(tank(x,3.,True),2)) for x in (.05,.1,.16,.25,.35,.5,.75,1,2,4)])
for L in (.3,1,2.5): print("L",L,"nH C 100/500 pF: T",[round(2*math.pi*math.sqrt(L*c*1e-3),2) for c in (100,500)])
print("== dV/V = L/(Z0 t_r) (return_path) vs exact: series L in a matched 50 ohm line, ramp 0-100 % t_r")
for L in (.3,1,3,10):
    for tr in (.1,.5,2.):
        tau=L/100.; g=.5*(1-0)  # V_L=2*... reflected = V/2*... 
        refl=.5*tau*2/tr/2*(1-math.exp(-tr/tau)) if 0 else (tau/tr)*(1-math.exp(-tr/tau))
        # incident V: loop 2V source, i=2V/(100)(ramp filtered) ; V_L = L di/dt -> peak 2V/100*L/tr*(1-e)  ; reflected = V_L/2
        print(f"L{L} tr{tr}: dv {L/(50*tr):.3f}  exact V_L/V {2*refl:.3f}  reflected/V {refl:.3f}")
print("== IPC / film: own line-source model of a trace on a two-sided-cooled board")
