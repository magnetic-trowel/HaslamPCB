# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M3 driven by the passive diffusion multiport. Nanoseconds in the ODE."""
import numpy as np
from scipy.optimize import root
from scipy.interpolate import CubicSpline
from buck3 import Model
from layout3 import Loops
from diffusion import bars, buck

GRANT = 900 << 20
BAND = 1e9


def stage(model,vin):
    r,l = model.R,model.L
    if r.shape!=(2,2) or abs(r[0,1])>1e-12:
        raise ValueError("need two separate DC loops")
    return Model(Loops(r[0,0],l[0,0],r[1,1],l[1,1],l[0,1]),vin=vin)


def shoot(model,vin=13.,seed=None):
    b = stage(model,vin)
    if seed is None:
        # Obtain the low-frequency operating point before adding eddy states.
        static = model.L+model.g.T @ (model.tau[:,None]*model.g)
        l = Loops(model.R[0,0],static[0,0],model.R[1,1],static[1,1],static[0,1])
        seed,_ = Model(l,vin=vin).periodic()
    guess = np.r_[seed[:10],np.zeros(len(model.g)),seed[-1]]
    def residual(x):
        w = b.cycle(x[:-1],x[-1],b.load,4.,2e-8,diffusion=model)
        mean = np.trapezoid(w[8]+b.rout*(w[7]-b.load),w[0])/b.period
        return np.r_[w[1:,-1]-x[:-1],mean-b.target]
    # Only ten external states and duty require differencing. The internal
    # modes decay rapidly in a full cycle. Use -I as their initial Jacobian.
    def jac(x):
        J = -np.eye(len(x))
        r = residual(x)
        for k in [*range(10),len(x)-1]:
            h = 1e-5
            y = x.copy()
            y[k] += h
            J[:,k] = (residual(y)-r)/h
        return J
    fit = root(residual,guess,jac=jac,options=dict(xtol=1e-8))
    x = fit.x
    if max(abs(residual(x)))>2e-6:
        raise ArithmeticError("periodic diffusion solve unresolved")
    w = b.cycle(x[:-1],x[-1],b.load,1.,2e-9,diffusion=model)
    if np.max(abs(w[1:,-1]-x[:-1]))>2e-6:
        raise ArithmeticError("time refinement unresolved")
    return b,x,w


def observe(b,x,w,model):
    data = b.observe(w[:11],x[-1],b.load)
    hp = model.g @ w[3:5]-w[11:]
    extra = np.trapezoid(np.sum(hp**2,axis=0),w[0])/b.period
    data['eddy_W'] = extra
    data['board'] += extra
    data['loss'] += extra
    data['mismatch'] -= extra
    return data


def sample(w,period,n):
    # Sample the actual circuit drive, preserving sub-step curvature.
    t = np.arange(n)*period/n
    return CubicSpline(w[0],w[1:].T)(t).T


def replay(current,impedances,n):
    """One ampere at the driven pair, 50 ohms across the receiving pair.
    Fourier inputs use complex series coefficients, not RMS phasors.
    """
    z = impedances
    feed = np.fft.rfft(current)/n
    feed = feed[:len(z)]
    pickup = -z[:,1,0]*feed/(50+z[:,1,1])
    drop = z[:,0,0]*feed+z[:,0,1]*pickup
    spectra = np.array([drop,50*pickup])
    power = (drop*feed.conj()).real-50*abs(pickup)**2
    def wave(k):
        return np.fft.irfft(spectra[:,:k+1]*n,n=n)
    return wave,2*np.cumsum(power)-power[0]


if __name__=='__main__':
    field = bars(*buck(),32,16,band=BAND,grant=GRANT,points=200)
    model = field.ports.compact(10)
    b,x,w = shoot(model)
    print("duty",x[-1],"terms",len(model.tau),observe(b,x,w,model))
