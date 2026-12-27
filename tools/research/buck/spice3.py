# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ngspice circuit. No imports of the MNA solver or its ledger."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import numpy as np


def deck(b, initial, schedule, step, diffusion=None):
    src,bank,feed,pick,bus,q,il,cap,gh,gl = initial[:10]
    extra = ""
    feed_end,quiet_end = "bus","quiet"
    if diffusion is not None:
        # Each residue is an ideal transformer into a 1 ohm parallel RL
        # branch. Its inductor current is the stored low-pass coordinate.
        feed_end,quiet_end = "fp","qp"
        lines = []
        terms = [[],[]]
        for i,(tau,(a,c),ic) in enumerate(zip(diffusion.tau,diffusion.g,initial[10:],strict=True)):
            lines.extend([f"Be{i} 0 e{i} I=({a})*i(Lb)+({c})*i(Lv)",
                          f"Re{i} e{i} 0 1",f"Le{i} e{i} 0 {tau} ic={ic}"])
            for col,value in enumerate((a,c)):
                terms[col].append(f"({value})*v(e{i})")
        lines += ["Bfeed fp bus V="+"+".join(terms[0]),
                  "Bquiet qp quiet V="+"+".join(terms[1])]
        extra = "\n".join(lines)
    p = b.loops
    k = p.mutual/np.sqrt(p.lb*p.lv)
    high,low,sink = [],[],[]
    for i,(duty,amps) in enumerate(schedule):
        base = i*b.period
        a,r,h = b.dead,b.rise,duty*b.period
        def pulse(points):
            return " ".join(f"{base+t:.14g}n {v}" for t,v in points)
        high.append(pulse([(0,0),(a,0),(a+r,5),(h,5),(h+r,0)]))
        low.append(pulse([(0,5),(r,0),(h+a,0),(h+a+r,5)]))
        sink.append(pulse([(0,amps),(b.period-.001,amps)]))
    end = len(schedule)*b.period
    def pwl(parts):
        return "PWL("+"\n+ ".join(parts)+")"
    vectors = ("i(Ls) v(bank) i(Lb) v(probe) v(bus) v(sw) i(Lout) v(out) v(gh) v(gl) "
               "v(uh) v(ul) v(in) v(cap) v(q)" if len(schedule)==1 else "v(out) i(Lout) v(cap)")
    return f"""HaslamPCB M3 forced synchronous buck
Vsrc source 0 {b.vin}
Rs source lead {b.rs}
Ls lead in {b.ls}n ic={src}
Rin in bank {b.rin}
Cin bank 0 {b.cin}n ic={bank}
Rb in pad {p.rb}
Lb pad {feed_end} {p.lb} ic={feed}
Clocal bus 0 {b.local}n ic={bus}
Lv 0 {quiet_end} {p.lv} ic={pick}
Kpair Lb Lv {k}
{extra}
Rv quiet probe {p.rv}
Rload probe 0 {b.term}
Vh uh 0 {pwl(high)}
Vl ul 0 {pwl(low)}
Rgh uh gh {b.rg}
Rgl ul gl {b.rg}
Cgh gh 0 {b.cg}n ic={gh}
Cgl gl 0 {b.cg}n ic={gl}
Bh bus sw I=V(bus,sw)*max(0,V(gh)-2)^2/{9*b.high}
Bl sw 0 I=V(sw)*max(0,V(gl)-2)^2/{9*b.low}
Bdh sw bus I=max(0,V(sw,bus)-{b.drop})/{b.diode}
Bdl 0 sw I=max(0,-V(sw)-{b.drop})/{b.diode}
* Charge coordinate integrator and voltage constitutive relation
Vsense sw internal 0
Bcharge internal 0 V=V(q)+{b.beta}*V(q)*V(q)*V(q)
Fcharge 0 q Vsense 1
Ccharge q 0 {b.cq}n ic={q}
Lout sw wind {b.choke}n ic={il}
Rw wind out {b.winding}
Ro out cap {b.rout}
Co cap 0 {b.cout}n ic={cap}
Isink out 0 {pwl(sink)}
.options method=gear maxord=2 reltol=2e-7 abstol=1e-11 vntol=1e-9
.control
set numdgt=15
set wr_singlescale
tran {step}n {end}n 0 {step}n uic
wrdata result.dat {vectors}
quit
.endc
.end
"""


def run(b, initial, schedule, step=.25, save=None, diffusion=None):
    net = deck(b,initial,schedule,step,diffusion)
    return simulate(net,len(schedule)*b.period,save)


def simulate(net,end_ns,save=None):
    if save:
        Path(save).write_text(net,encoding='ascii')
    w = raw_simulation(net)
    w[0] *= 1e9
    if abs(w[0,-1]-end_ns)>1e-5:
        raise ArithmeticError("SPICE stopped early")
    return w


def raw_simulation(net):
    with TemporaryDirectory() as folder:
        path = Path(folder)
        (path/'buck.cir').write_text(net,encoding='ascii')
        done = subprocess.run([os.environ.get('NGSPICE','ngspice'),'-n','-b','buck.cir'],
                              cwd=folder,capture_output=True,text=True,timeout=180)
        output = path/'result.dat'
        if done.returncode or not output.exists():
            raise ArithmeticError((done.stdout+done.stderr)[-1600:])
        w = np.loadtxt(output).T
        if not np.isfinite(w).all() or np.any(np.diff(w[0])<=0):
            raise ArithmeticError("SPICE stopped early or invalid trace: "+done.stderr[-500:])
        return w


def closed_loop(b,trim,startup):
    """Sample the SPICE state at each falling low-side command.

    The same full-load operating point sets the controller bias. All later
    pulses depend only on SPICE measurements and the prescribed experiment.
    Restart with all ten stored states at the exact digital event.
    """
    state = ([0,b.vin,0,0,b.vin,0,0,0,0,5] if startup else list(trim[:-1]))
    pulses, records = [], []
    for i in range(88 if startup else 52):
        scale = min((i+1)/36,1.) if startup else 1.
        load = b.load*scale
        if not startup and 2 <= i < 16:
            load /= 2
        # Expanded form of the valley-current reference, eliminating
        # the steady triangular ripple from the full-load calibration.
        ref = b.target*scale
        valley = (load + scale*(trim[6]-b.load)
                  + ref*(ref-b.target)*b.period/(2*b.vin*b.choke))
        dv = ref-b.target+.08*(load-b.load)
        dv += 2*(scale*trim[7]-state[7])+1.1*(valley-state[6])
        duty = np.clip(trim[-1]+dv/b.vin,.025,.85)
        pulses.append(duty)
        s = run(b,state,[(duty,load)],.25)
        s[0] += i*b.period
        records.append(s[[0,8,7]])
        state = s[[1,2,3,4,5,15,7,14,9,10],-1].copy()
        state[3] /= b.term
    return pulses,np.column_stack(records)


def measure(b,w,load):
    t,src,bank,feed,probe,bus,sw,il,out,gh,gl,uh,ul,vin,cap,q = w
    # Independent terminal voltage drops and piecewise-linear RMS integrals.
    def avg(y):
        return np.trapezoid(y,t)/(t[-1]-t[0])
    def rms2(x):
        a,c = x[:-1],x[1:]
        return np.dot(np.diff(t),a*a+a*c+c*c)/(3*(t[-1]-t[0]))
    def channel(v,g,r):
        return rms2(v*np.clip((g-2)/3,0,None))/r
    def diode(v):
        return avg(np.where(v>b.drop,v*(v-b.drop)/b.diode,0))
    ledger = dict(wiring=b.rs*rms2(src),bank=rms2(vin-bank)/b.rin if b.rin else 0.,
                  board=b.loops.rb*rms2(feed),victim_copper=b.loops.rv*rms2(probe/b.term),
                  receiver=rms2(probe)/b.term,high=channel(bus-sw,gh,b.high),
                  low=channel(sw,gl,b.low),reverse=diode(sw-bus)+diode(-sw),
                  gates=(rms2(uh-gh)+rms2(ul-gl))/b.rg,winding=b.winding*rms2(il),
                  output=rms2(out-cap)/b.rout if b.rout else 0.)
    total = sum(ledger.values())
    supply = avg(src*b.vin+(uh*(uh-gh)+ul*(ul-gl))/b.rg)
    return dict(**ledger,loss=total,supply=supply,delivered=load*avg(out),
                mismatch=supply-total-load*avg(out),mean=avg(out),
                sw_min=min(sw),sw_max=max(sw),ripple=np.ptp(out),victim=np.ptp(probe),
                valley=min(il),peak=max(il),bus_min=min(bus),bus_max=max(bus))
