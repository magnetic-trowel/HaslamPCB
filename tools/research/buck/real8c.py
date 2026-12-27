# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Discrete CCM buck. SI, peak-to-peak ripple, RMS phasors, fixed hot boundary.
See buck-engine.md for provenance, extrapolations and release blockers.
"""
from dataclasses import dataclass
import numpy as np
from caps5 import INPUT,OUTPUT

VO = .6*(1+13600/3000)
IO = 5/VO
REFS = ('C1','C2','C3','C4','C6','C7')
# MPN, count, USD each at quantity one, observed stock (None = unknown).
BOM = (
    ('LM27402MH/NOPB',1,4.35,0),
    ('CSD17577Q3AT',2,2.12,1312),
    ('XGL4030-472MEC',1,2.21,None),
    (INPUT.part,4,1.05,0),
    (OUTPUT.part,2,.89,0),
)


def lands():
    """Copper rectangles (number,x,y,width,height), mm. No paste or mask."""
    def rows(n,x,w,h):
        return [(i+1 if side==-1 else 2*n-i,side*x,.65*(i-(n-1)/2),w,h)
                for side in (-1,1) for i in range(n)]
    cap = [(1,-1.475,0,1.15,1.8),(2,1.475,0,1.15,1.8)]
    q = rows(4,1.55,.6,.3)
    # Drain fingers merge into exposed drain. TI section 7.2.
    q[4:] = [(i,1.215+.635/2,y,.635,h) for i,x,y,w,h in q[4:]]
    return dict(zip([p[0] for p in BOM],[
        rows(8,2.9,1.5,.45)+[(17,0,0,3.3,3.3)],
        q+[(9,.3275,0,1.775,2.45)],
        [(1,-1.185,0,.98,3.4),(2,1.185,0,.98,3.4)],cap,cap]))


@dataclass(frozen=True)
class Corner:
    fs: float = 500e3
    l_scale: float = 1.
    c_in: float = 1.
    c_out: float = 1.
    # Scenario assumptions, NOT manufacturer limits. Replace with lot data.
    tempco: float = -.001
    esl: float = .65e-9
    input_esl: float = 1.15e-9
    dead: float = 12e-9
    plateau: float = 2.5
    qrr: float = 8.2e-9*IO/16
    ac_excess: float = .0285    # ohm extra at 500 kHz
    core: float = .008         # W at 500 kHz, 1 A pp
    rds: float = .0053
    qg: float = 13e-9
    dcr: float = .0285
    nominal_uH: float = 4.7
    iq: float = .0045

    def __post_init__(self):
        if (self.nominal_uH not in (2.2,3.3,4.7,5.6) or not np.isfinite(list(vars(self).values())).all() or
                not 400e3<=self.fs<=600e3 or not .8<=self.l_scale<=1.2 or
                not .9<=self.c_in<=1.1 or not .8<=self.c_out<=1.2 or
                not 0<self.plateau<4.5 or abs(self.tempco)>.0015 or
                min(v for k,v in vars(self).items() if k!='tempco')<0):
            raise ValueError('unsupported component corner')


def charge(v):
    """Qoss in C. Cubic inverse fitted to Q(15 V) and dQ/dV at 15 V."""
    if not 0<=v<=15:
        raise ValueError('unsupported charge voltage')
    ratio = 6e-9/(208e-12*15)
    u = (ratio-1)/(3-ratio)
    # v/15 = (x + u*x^3)/(1+u), x=Q/6nC
    x = v/15
    for _ in range(6):
        x -= (x+u*x**3-(1+u)*v/15)/(1+3*u*x*x)
    return 6e-9*x


def terminal(r,c,active=None,refs=REFS):
    t = r['temperature_C']
    temp = np.array([t[k] for k in refs])
    if active is not None:
        temp = np.where(active,temp,25.)
    if np.any(temp < -55) or np.any(temp > [125]*4+[85]*(len(refs)-4)):
        raise ValueError('outside capacitor temperature rating')
    # CGA sheet, unbiased temperature plot. Separability under bias
    # remains an assumption. Output uses the supplied X5R scenario.
    scale = 1+c.tempco*(temp-25)
    scale[:4] = np.interp(temp[:4],[-55,-25,-10,10,25,40,60,85,105,125],
                         [.93,.96,.985,1,1,.995,.975,.94,.915,.875])
    return scale*np.array(
        [INPUT.effective_uF(r['vin'])*c.c_in]*4+
        [OUTPUT.effective_uF(r.get("output_V",VO))*c.c_out]*(len(refs)-4))*.5e-6


@dataclass(frozen=True)
class Compensation:
    lead_R: float = 330
    lead_C: float = 2.7e-9
    series_R: float = 1000
    series_C: float = 27e-9
    shunt_C: float = 100e-12
    divider_scale: float = 1.

    def __post_init__(self):
        if not all(np.isfinite(v) and v>0 for v in vars(self).values()):
            raise ValueError('invalid Type III network')


def loop(f,L,rd,C,esr,esl,fs,network=Compensation(),*,operating=None):
    """LM27402 Type III negative return ratio (positive at DC)."""
    s = 2j*np.pi*f
    z = esr+s*esl+1/(s*C)
    conductance,upper,lower = (IO/VO,13600,3000) if operating is None else (
        operating.current_A/operating.output_V,operating.upper_ohm,operating.lower_ohm)
    load = 1/(conductance+1/z)
    plant = 7*load/(rd+s*L+load)
    yi = 1/(upper*network.divider_scale)+1/(network.lead_R+1/(s*network.lead_C))
    yf = s*network.shunt_C+1/(network.series_R+1/(s*network.series_C))
    a = 1/(10**(-50/20)+s/(2*np.pi*2e6))
    return plant*yi/(yf+(yi+yf+1/(lower*network.divider_scale))/a)*np.exp(-s/(2*fs))


def margins(L,rd,C,esr,esl,fs,n,network=Compensation(),*,operating=None):
    f = np.geomspace(1,fs/2,n)
    h = loop(f,L,rd,C,esr,esl,fs,network,operating=operating)
    db = 20*np.log10(abs(h))
    phase = 180+np.rad2deg(np.unwrap(np.angle(h)))
    def roots(y,x):
        j = np.flatnonzero((y[1:]>0)!=(y[:-1]>0))
        return x[j]-y[j]*np.diff(x)[j]/np.diff(y)[j]
    pm = roots(db,phase)
    gm = -roots(phase,db)
    if not len(pm) or db[-1]>=0 or db[0]<=0 or not np.isfinite(h).all():
        raise ArithmeticError('unresolved control bandwidth')
    return dict(crossings=len(pm),fc_Hz=np.exp(max(roots(db,np.log(f)))),
                phase_deg=min(pm),gain_dB=min(gm,default=None))


def currents(z,feed,drive,reference):
    # Known bridge current. External load is AC open, so i6+i7=iL.
    msize = z.shape[1]
    if reference:
        # Independent KKT system, multipliers give feed voltage and Vout.
        d = np.zeros((msize,2))
        d[0,0] = 1
        d[6:-1,1],d[-1,1] = 1,-1
        m = np.zeros((len(z),msize+2,msize+2),complex)
        m[:,:-2,:-2],m[:,:-2,-2:],m[:,-2:,:-2] = z,d,d.T
        rhs = np.zeros((len(z),msize+2,1),complex)
        rhs[:,-3,0],rhs[:,-2,0] = drive,feed
        x = np.linalg.solve(m,rhs)[:,:,0]
        return x[:,:-2],x[:,-1]
    # Condense both constraints explicitly.
    p = np.eye(msize)[:,1:-1]
    p[-1,5:] = 1
    b = -z[:,:,0]*feed[:,None]
    b[:,-1] += drive
    i = np.linalg.solve(p.T @ z @ p,(b @ p)[:,:,None])[:,:,0] @ p.T
    i[:,0] = feed
    return i,-np.einsum('ij,ij->i',z[:,6],i)


def simulate(r,c=Corner(),n=128,reference=False,probe=None,network=Compensation(),
             *,population=REFS,integrated_hz=None):
    """Harmonic balance with prescribed PWM edges, no fitted board correction."""
    integrated = integrated_hz is not None
    vin,fs = r['vin'],integrated_hz if integrated else c.fs
    if integrated and not (450e3<=fs<=550e3 or 1e6<=fs<=1.35e6):
        raise ValueError('unsupported integrated clock')
    refs = REFS+tuple(k for k in ('C16','C17') if k in population)
    outputs = len(refs)-4
    size = len(refs)+3
    active = np.array([k in population for k in refs])
    if outputs>2 and not active[4:].all():
        raise ValueError('missing output capacitor')
    if not active[4] or not active[0] or len(population)!=sum(active):
        raise ValueError('bank must include C1 and C6 with unique known references')
    if tuple(r.get('refs',('U1','L1',*refs)))!=('U1','L1',*refs):
        raise ValueError('unexpected port mapping')
    op = r.get('operating')
    vo,io = (VO,IO) if op is None else (op.output_V,op.current_A)
    power = 5 if op is None else vo*io
    source_R,source_L = (.045,5e-9) if op is None else (op.source_ohm,op.source_H)
    if op is not None and (op.vin_V!=vin or not 0<vo<vin or io<=0 or
                           (not integrated and vin>15)):
        raise ValueError('unsupported operating point')
    if not (11<=vin<=15 if op is None else 0<vin<=30) or not 2<=n<=1024:
        raise ValueError('outside study')
    t = r['temperature_C']
    R,M = [np.asarray(r[k]) for k in ('R_ohm','L_H')]
    for m in (R,M):
        if (m.shape!=(size,size) or not np.isfinite(m).all() or
                not np.allclose(m,m.T,atol=1e-16)):
            raise ValueError('non-passive routing')
        # An exactly zero row/column is an absent port. Its exact zero
        # eigenvalue can round negative in the padded matrix.
        live = np.any(m!=0,axis=0)|np.any(m!=0,axis=1)
        if live.any() and np.linalg.eigvalsh(m[np.ix_(live,live)])[0]<-1e-16:
            raise ValueError('non-passive routing')
    cap = terminal(dict(r,output_V=vo),c,active,refs)
    # Optional per-land mismatch relative to the shared bank tolerance.
    if 'cap_scale' in r:
        factors = np.array([r['cap_scale'].get(k,1.) for k in refs])
        if not np.isfinite(factors).all() or min(factors)<=0:
            raise ValueError('invalid capacitance multiplier')
        cap *= factors
    rated = c.nominal_uH*1e-6
    knots,srf = (([0,2.1,3.2,4.4],26e6) if c.nominal_uH==4.7 else
                 ([0,2.,3.1,4.2],25e6))
    if c.nominal_uH==2.2:
        knots,srf = [0,3.1,5.,7.],40e6
    if c.nominal_uH==3.3:
        knots,srf = [0,2.4,3.8,5.3],30e6
    if io>knots[-1]:
        raise ValueError('outside DC bias data')
    L = rated*c.l_scale*np.interp(io,knots,[1,.9,.8,.7])
    rd = c.dcr*(1+.00393*(t['L1']-25))
    on = c.rds*np.interp(t['U1'],[-55,25,75,125,150],[.76,1,1.19,1.43,1.55])
    def balance(low,high):
        # The source sees average input current. Use the stable low duty root.
        need = vo+io*(rd+low+R[-1,-1])+2*c.dead*fs*.7
        supply = vin-io*(R[0,0]+high-low)
        disc = supply**2-4*io*source_R*need
        if supply<=0 or disc<0:
            raise ArithmeticError('source dropout')
        return 2*need/(supply+np.sqrt(disc))
    duty = None if integrated else balance(on,on)
    if integrated:
        from parts5 import channels
        high,low = channels(t['U1'])
        if r.get('controller'):
            h25,l25 = r['controller']['channels_mohm']
            high *= h25/76
            low *= l25/32
        high *= r.get('switch_scale',1.)
        low *= r.get('switch_scale',1.)
        duty = balance(low,high)
        on = duty*high+(1-duty)*low
    pp = vin*duty*(1-duty)/L/fs
    if pp>=2*io or not 0<duty<1:
        raise ArithmeticError('outside CCM')
    tr = 2.8e-9*(1.7+1.4)/(4.5-c.plateau)
    tf = 2.8e-9*(1.2+1.4)/c.plateau
    if integrated:
        # Explicit sensitivity assumptions for the uncharacterized internal bridge.
        tr,tf = 5e-9,5e-9
    k = np.arange(1,n+1)
    f = k*fs
    s = 2j*np.pi*f
    # Fourier coefficients for a linear rising inductor current during
    # the on interval. Gaussian edge with 10-90 width equal to mean
    # Miller time avoids an unphysical step in dI/dt.
    a = 2j*np.pi*k
    e = np.exp(-a*duty)
    window = np.sqrt(2)*np.exp(-.5*(2*np.pi*f*(tr+tf)/5.126)**2)
    pulse = (1-e)/a
    feed = window*((io-pp/2)*pulse+pp*(pulse/duty-e)/a)
    drive = window*vin*pulse
    z = R+s[:,None,None]*M
    routed = r.get('routing')
    if routed is not None:
        # A routed board has no synthetic victim and only populated ports.
        indices,field = routed
        ac = field.impedance(f)
        z[:,indices[:,None],indices] = ac
    port = np.array([1,0,1,1,1,1]+[0]*(outputs+1))
    z += (source_R+s*source_L)[:,None,None]*np.outer(port,port)
    z[:,1,1] += 50
    esr = 2*np.column_stack([INPUT.resistance(f)]*4+[OUTPUT.resistance(f)]*outputs)
    esr *= r.get('esr_scale',1.)
    j = np.arange(2,size-1)
    z[:,j,j] += esr+s[:,None]*np.array([c.input_esl]*4+[c.esl]*outputs)+1/(s[:,None]*cap)
    rw = rd+c.ac_excess*np.sqrt(f/500e3)
    winding = rw+s*L
    stray = 1/((2*np.pi*srf)**2*rated)
    # Lossy self-resonance proxy. Broadband core damping is unknown.
    branch = winding/(1+s*stray*winding)
    z[:,-1,-1] += branch
    # Open unpopulated branches exactly, including mutual terms. The
    # output constraint still includes the placeholder current, so remove
    # its incidence in the reduced problem by changing the return basis.
    for j in 2+np.flatnonzero(~active):
        z[:,j,:] = z[:,:,j] = 0
        z[:,j,j] = 1
    if not active[5]:
        # i6' = i6 + i7. A.T Z A with physical i6=i6'+i7'
        # forces i7'=0 under either formulation.
        z[:,7,:] += z[:,6,:]
        z[:,:,7] += z[:,:,6]
    i,v = currents(z,feed,drive,reference)
    if probe is not None:
        probe.update(amps=i,volts=v,feed=feed,drive=drive)
        if 'cap_scale' in r:
            probe['cap_watts'] = dict(zip(refs,np.sum(abs(i[:,2:-1])**2*esr,axis=0)))
    winding_i = i[:,-1]*branch/winding
    def wave(coeff):
        size = 8*n
        return np.fft.irfft(np.r_[0,coeff],n=size)*size/np.sqrt(2)
    # Fourth-order 20 MHz Butterworth measurement, with phase.
    u = s/(2*np.pi*20e6)
    ripple = np.ptp(wave(v/((1+.765366865*u+u*u)*(1+1.847759065*u+u*u))))
    il = io+wave(winding_i)
    sense = {}
    if 'sense_tau_s' in r:
        # R10/C15 sees terminal voltage including winding impedance. Express
        # filtered voltage as equivalent amps using hot DC winding resistance.
        tau = r['sense_tau_s']
        if not np.isfinite(tau) or tau<=0:
            raise ValueError('invalid sense time constant')
        replica = wave(winding_i*winding/(1+s*tau))
        sense = dict(sensed_peak_A=io+max(replica)/rd,sense_dcr_ohm=rd)
    dc = np.zeros(size)
    dc[0],dc[-1] = io*duty,io
    cu = dc @ R @ dc+np.real(np.sum((i @ R)*i.conj()))
    if routed is not None:
        amps = i[:,indices]
        excess = ac.real-R[np.ix_(indices,indices)]
        cu += np.einsum('ki,kij,kj->',amps.conj(),excess,amps).real
    rms2 = np.sum(abs(winding_i)**2)
    breakdown = dict(copper=cu,capacitors=np.sum(abs(i[:,2:-1])**2*esr),
        conduction=on*(io**2+rms2),gate=2*c.qg*vin*fs,bias=vin*c.iq,
        transition=.5*vin*fs*((io-pp/2)*tr+(io+pp/2)*tf),
        commutation=vin*((2e-9 if integrated else charge(vin)+c.qrr))*fs,diode=2*.7*io*c.dead*fs,
        winding_dc=rd*io**2,winding_ac=np.sum(rw*abs(winding_i)**2),
        core=c.core*(fs/500e3)**1.5*np.ptp(il)**2.4,divider=vo**2/16600)
    breakdown['divider'] /= network.divider_scale
    loss = sum(breakdown.values())
    if integrated:
        breakdown.update(gate=6e-9*vin*fs,bias=vin*12e-6,
                         commutation=vin*2e-9*fs,divider=vo**2/(41500*network.divider_scale))
        loss = sum(breakdown.values())
    if op is not None:
        breakdown['divider'] = vo**2/(op.upper_ohm+op.lower_ohm)
        loss = sum(breakdown.values())
    # Low-frequency common output mode for the averaged compensation test.
    cout = cap[4:]*active[4:]
    count = int(sum(active[4:]))
    output = np.r_[np.zeros(6),cout/sum(cout),1.]
    args = (L+output @ M @ output,rd+on+output @ R @ output,
            sum(cout),OUTPUT.resistance(1e5)*2/count*r.get('esr_scale',1.),c.esl/count,fs,max(96,n*2))
    if probe is not None:
        probe['loop_args'] = args
    control = {} if integrated else margins(*args,network,operating=op)
    values = dict(loss_W=loss,ripple_V=ripple,wide_V=np.ptp(wave(v)),peak_A=max(il),
                  cap_A=max(np.linalg.norm(i[:,2:-1],axis=0)),efficiency=power/(power+loss),**control)
    if min(il)<=0 or max(il)>knots[-1] or not np.isfinite([x for x in values.values() if x is not None]).all():
        raise ArithmeticError('invalid operating point')
    return dict(values,**sense,vin=vin,watts=breakdown,duty=duty,fs_Hz=fs,cout_F=sum(cout),
                ripple_A=np.ptp(il),
                currents_A=np.linalg.norm(i[:,2:-1],axis=0).tolist())
