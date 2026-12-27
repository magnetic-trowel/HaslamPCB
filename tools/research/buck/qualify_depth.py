# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Broadband qualification on M3's nominal paired loops, no fitted waveform."""
import numpy as np
from broadband import GRANT, BAND, observe, shoot, sample, replay
from diffusion import bars, buck
from depth_reference import reference
from spice3 import run

FREQ = np.arange(2001)*500e3


def gate(label,values,limit=.01):
    print(label,values,flush=True)
    if not np.all(np.abs(values)<limit):
        raise ArithmeticError(label)


def error(z,control):
    # Mutual impedance is exactly zero at DC. Resolve weak terms to 10 nOhm.
    return np.array([np.max(abs(z-control)/np.maximum(abs(control),1e-6)),
                     np.max(abs(z[:,0,0].real/control[:,0,0].real-1))])


def sweep(model):
    return np.concatenate([model.impedance(f) for f in np.array_split(FREQ,64)])


def fields():
    last = None
    for ny,nz in ((24,12),(28,14),(32,16)):
        field = bars(*buck(),ny,nz,band=BAND,grant=GRANT)
        z = sweep(field.ports)
        if last is not None:
            gate(f"prism {ny} x {nz}",error(last,z))
        last = z
        del field
    field = bars(*buck(),32,16,band=BAND,grant=GRANT,points=200)
    z = sweep(field.ports)
    gate("Gaussian quadrature",error(last,z),.0001)
    last = None
    profiles = {'Hz':FREQ[[1,175,1000,2000]]}
    for ny,nz in ((28,14),(40,20),(52,26)):
        a = reference(ny,nz,FREQ,grant=GRANT,profiles=profiles)
        ref = np.stack([a,a[:,::-1]],axis=1)
        if last is not None:
            gate(f"independent {ny} x {nz}",error(last,ref))
        last = ref
    gate("volume / independent",error(z,ref))
    # The control builds from the lower bar, looking up toward its return.
    # The full mesh starts with the upper bar, looking down. Integrate the
    # facing half in each frame. Unit driven loop and open victim.
    facing = (profiles[1]+profiles[-1])[:,:,nz//2:].sum(axis=(1,2))/2
    predicted = np.array([field.currents(f,np.array([1.,0.])).reshape(4,32,16)[0,:,:8].sum()
                          for f in profiles['Hz']])
    print("facing half A",predicted,facing)
    gate("complex half-current error",abs(predicted/facing-1))
    for k in (1,175,1000,2000):
        amps = np.array([1.,.13j])
        currents = field.currents(FREQ[k],amps)
        power = np.sum(field.resistance*abs(currents)**2)
        target = np.vdot(amps,z[k] @ amps).real
        np.testing.assert_allclose(power,target,rtol=1e-9)
        np.testing.assert_allclose(currents.reshape(4,-1).sum(1),buck()[2] @ amps,atol=1e-10)
        print("Hz, R, independent R",FREQ[k],z[k,0,0].real,ref[k,0,0].real)
    model = field.ports.compact(10)
    gate("compressed / full",error(sweep(model),z),.001)
    return model,z,ref


def voltages(b,state):
    drop = state[1]+b.rin*(state[0]-state[2])-state[4]
    return np.array([drop,b.term*state[3]])


def circuit(vin,model,z,ref):
    b,x,w = shoot(model,vin)
    data = observe(b,x,w,model)
    print("line",vin,"duty",x[-1],"metrics",data,flush=True)
    gate("periodic power",abs(data['mismatch']/data['delivered']),.001)
    gate("regulation",abs(data['mean']-b.target),1e-5)
    n = 32768
    state = sample(w,b.period,n)
    actual = voltages(b,state)
    scale = np.ptp(actual,axis=1)
    print("input, receiver Vpp",scale)
    def diff(a,c):
        return np.max(abs(a-c),axis=1)/scale
    coarse = b.cycle(x[:-1],x[-1],b.load,4.,2e-8,diffusion=model)
    gate("time refinement",diff(voltages(b,sample(coarse,b.period,n)),actual),.001)
    wave,power = replay(state[2],z,n)
    independent,watts = replay(state[2],ref,n)
    gate("independent waveform",diff(independent(2000),wave(2000)))
    gate("independent heat",watts[-1]/(data['board']+data['victim_copper'])-1)
    gate("harmonic / transient",diff(wave(2000),actual))
    last = None
    for k in (26,175,500,1000,1500,2000):
        value = independent(k)
        print("MHz, relative waveform error, copper W",.5*k,diff(value,actual),watts[k])
        if k>=1500:
            gate("band change",diff(value,last))
            gate("power change",watts[k]/watts[k-500]-1)
        last = value
    # Compare returning currents as well as voltages, using raw SPICE time steps.
    s = run(b,x[:-1],[(x[-1],b.load)],step=.05,diffusion=model)
    checks = []
    for a,r in zip((w[3],w[4]*b.term,w[5],w[6]+b.beta*w[6]**3,w[8]+b.rout*(w[7]-b.load)),
                   s[[3,4,5,6,8]]):
        checks.append(max(abs(a-np.interp(w[0],s[0],r)))/np.ptp(a))
    gate("ngspice feed, receiver, pin, SW, output",checks,.001)


def slot_refinement():
    """Fixed footprint and in-plane triangulation. Vary only prism depth."""
    from coupons2 import over_plane
    from mesh2 import build
    from prism import extrude
    mesh = build(*over_plane(31),span=.0012)
    previous = None
    for depth in (8,10,12):
        field = extrude(mesh,[[('T0','T1'),('P1','P0')]],depth,band=87.5e6,grant=GRANT)
        z = field.ports.impedance(87.5e6)[0,0]
        print("slot depth, impedance",depth,z)
        if previous is not None:
            gate("slot depth change",[abs(previous/z-1),abs(previous.real/z.real-1)])
        previous = z
        del field


if __name__=="__main__":
    slot_refinement()
    model,z,ref = fields()
    for line in (13.,11.,15.):
        circuit(line,model,z,ref)
    print("Broadband numerical qualification passed")
