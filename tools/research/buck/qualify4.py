# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M4 independent loaded frequency, edited geometry and waveform gates."""
import numpy as np
from scipy import linalg
from control4 import BAND, GRANT, METHODS, CASES, check, coupon, direct, termination
from coupons2 import trace
from fast4 import Reuse
from mesh2 import build
from passive4 import project


def passive(m):
    # A congruence keeps the power skew block. The only undamped zero
    # modes must be the independent floating common potentials.
    for H in (m.L,m.R,m.C):
        np.testing.assert_allclose(H,H.T,atol=1e-24)
        if np.linalg.eigvalsh(H)[0]<-1e-10*np.linalg.norm(H):
            raise ArithmeticError("negative energy")
    if np.linalg.matrix_rank(m.D)!=len(m.C)-len(set(m.components)):
        raise ArithmeticError("spurious floating modes")
    np.testing.assert_allclose(sum(m.losses.values()),m.R,atol=1e-12)
    # Scale for the generalized eigenproblem. Exclude algebraic constraints.
    K = np.block([[m.R,-m.D.T],[m.D,np.zeros_like(m.C)]])
    E = linalg.block_diag(m.L,m.C)
    poles = linalg.eigvals(-K,E*1e9)
    finite = poles[np.isfinite(poles)]
    if not len(finite) or max(finite.real)>1e-6:
        raise ArithmeticError(("unstable",max(finite.real)))


def resonance(mesh,drive,probes,models):
    peaks = [[] for _ in range(1+len(models))]
    frequencies = np.arange(4.96e6,5.05e6,2e3)
    worst = np.zeros(3)
    for f in frequencies:
        s = 2j*np.pi*f
        loads = [('T1','P1',1/(.01+s*200e-9)),('T0','P0',s*5e-9),
                 *termination('plane',0)[1:]]
        ref = direct(mesh,f,drive,loads)
        for model in models:
            worst = np.maximum(worst,check(model,f,drive,loads,probes,ref))
        results = [ref[0],*[m.solve(f,drive,loads).voltage for m in models]]
        for row,v in zip(peaks,results):
            row.append(abs(v['T0']-v['P0']))
    peaks = np.array(peaks)
    freq = frequencies[peaks.argmax(axis=1)]
    half = np.flatnonzero(peaks[0]>peaks[0].max()/np.sqrt(2))
    q = freq[0]/(frequencies[half[-1]]-frequencies[half[0]]+2e3)
    if q<100 or np.ptp(freq)>2e3:
        raise ArithmeticError("resonance not resolved")
    print("parallel resonance",freq,peaks.max(axis=1),"approx Q",q,"errors",worst,flush=True)


def waveform():
    # Small thin test fixture so that even the highest waveform harmonic
    # stays inside both M2 and M4 validity limits.
    cu,ports = [],[]
    for k,z,y in (('A',.00008,0),('B',0,0),('C',.00008,.0002),('D',0,.0002)):
        c,p = trace(k,z,.0001,y,.0008,2e-6)
        cu.append(c)
        ports.extend(p)
    m = build(cu,ports,span=.00014)
    drive,probes = ('A0','B0'),[('C0','D0')]
    loads = termination('sparse',0)
    models = [project(m,grant=GRANT,band=500e6,method=k,spacing=.000032,edge_s=4e-9)
              for k in METHODS]
    # Gaussian-smoothed 30% pulse. 10-90% rise = 2.563 sigma.
    sigma = 4e-9/2.563
    phase = np.arange(1024)/1024
    wave = np.zeros((1+len(models),2,len(phase)))
    history = []
    for k in range(41):
        f = k*12.5e6
        coef = .30*np.sinc(.30*k)*np.exp(-.5*(2*np.pi*f*sigma)**2)
        phasor = coef*np.exp(2j*np.pi*k*(phase-.15))*(2 if k else 1)
        ref = direct(m,f,drive,loads)
        for model in models:
            check(model,f,drive,loads,probes,ref)
        results = [ref[0],*[a.solve(f,drive,loads).voltage for a in models]]
        for row,v in zip(wave,results):
            for out,(a,b) in zip(row,[drive,*probes]):
                out += ((v[a]-v[b])*phasor).real
        if k in (16,24,32,40):
            history.append(wave.copy())
    scale = np.ptp(wave[0],axis=1)
    change = abs(np.diff(history,axis=0)).max(axis=(1,3))/scale
    error = abs(wave[1:]-wave[0]).max(axis=2)/scale
    print("pulse Vpp",scale,"changes",change,"errors",error,flush=True)
    if not (np.all(change[-2:]<.01) and np.all(error<.01)):
        raise ArithmeticError("waveform unresolved")


def qualify(case):
    m,d,probes = coupon(case)
    caches = [Reuse() for _ in METHODS]
    models = [project(m,method=k,grant=GRANT,band=BAND,reuse=c) for k,c in zip(METHODS,caches)]
    for model in models:
        passive(model)
    worst = np.zeros((len(models),3))
    for i,f in enumerate([0.,1e3,37e3,5e5,1e6,1.71e6,4.5e6,7.2e6,BAND]):
        loads = termination(case,i%3)
        ref = direct(m,f,d,loads)
        for j,model in enumerate(models):
            worst[j] = np.maximum(worst[j],check(model,f,d,loads,probes,ref))
    print(case,"complex, phase degrees, heat",worst,flush=True)
    if case=='plane':
        resonance(m,d,probes,models)
    edited,d,probes = coupon(case,True)
    loads = termination(case,1)
    f = 2.73e6
    ref = direct(edited,f,d,loads)
    for k,c in zip(METHODS,caches):
        hot = project(edited,method=k,grant=GRANT,band=BAND,reuse=c)
        cold = project(edited,method=k,grant=GRANT,band=BAND)
        np.testing.assert_array_equal(hot.components,cold.components)
        if hot.names!=cold.names or (k!='dense' and not c.hits):
            raise ArithmeticError("missing pin or no local reuse")
        check(hot,f,d,loads,probes,ref)
        for hz in (0.,f,BAND):
            a,b = [model.solve(hz,d,loads) for model in (hot,cold)]
            for plus,minus in [d,*probes]:
                np.testing.assert_allclose(a.voltage[plus]-a.voltage[minus],
                                           b.voltage[plus]-b.voltage[minus],atol=1e-9,rtol=1e-7)
            np.testing.assert_allclose(list(a.copper.values()),list(b.copper.values()),atol=1e-10,rtol=1e-7)
        print(case,k,"pairs reused",c.hits,flush=True)


if __name__=='__main__':
    waveform()
    for name in CASES:
        qualify(name)
    print("M4 numerical qualification passed")
