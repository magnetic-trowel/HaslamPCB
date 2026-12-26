# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M3 research circuit. Voltages, amperes, ohms, nanoseconds, nH, nF.

Eliminated MNA. Independent states are branch flux currents, capacitor
voltages and SW charge divided by C0. Algebraic variables are reconstructed
by KCL at the input bank, output ESR and both channel terminals.
"""
from dataclasses import dataclass
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import root

from layout3 import Loops


def ideal(b, steps):
    """Ideal switch MNA after eliminating the prescribed switch node.
    Implicit midpoint per step and an affine one-period fixed point.
    """
    if steps < 2 or steps % 2:
        raise ValueError("need an even number of steps per interval")
    M = np.diag([b.inductance_H, b.capacitance_F])
    K = np.array([[0., -1.], [1., 0.]])
    maps = []
    cycle = np.eye(3)
    for fraction, u in [(b.duty,b.vin_V),(1-b.duty,0.)]:
        dt = fraction/b.frequency_Hz/steps
        A = np.eye(3)
        A[:2] = np.linalg.solve(M-K*dt/2, np.column_stack((M+K*dt/2, dt*np.array([u,-b.load_A]))))
        maps.append((fraction,u,A))
        cycle = np.linalg.matrix_power(A,steps) @ cycle
    x = np.r_[np.linalg.solve(np.eye(2)-cycle[:2,:2],cycle[:2,2]),1.]
    samples = [x[:2]]
    power = np.zeros(2)
    for fraction,u,A in maps:
        for _ in range(steps):
            y = A @ x
            power += fraction/steps*np.array([u,b.load_A])*(x[:2]+y[:2])/2
            samples.append(y[:2])
            x = y
    return np.array(samples), power


@dataclass(frozen=True)
class Model:
    loops: Loops
    vin: float = 13.
    target: float = 3.32
    load: float = 5/3.32
    period: float = 2000.
    dead: float = 25.
    rise: float = 4.
    rs: float = .045
    ls: float = 40.
    cin: float = 20100.
    rin: float = .006
    local: float = 10.
    high: float = .075
    low: float = .045
    diode: float = .08
    drop: float = .65
    rg: float = 10.
    cg: float = 1.
    cq: float = .5
    beta: float = .002
    winding: float = .035
    choke: float = 4700.
    cout: float = 44000.
    rout: float = .004
    term: float = 50.

    def __post_init__(self):
        for k,v in vars(self).items():
            if k == 'loops':
                continue
            if not np.isfinite(v) or v < 0 or (v == 0 and k not in
                    ('rs','rin','winding','rout','beta','dead')):
                raise ValueError(k)
        if self.vin <= self.target or self.dead <= self.rise:
            raise ValueError("invalid buck or gate timing")

    def initial(self):
        return np.array([0.,self.vin,0.,0.,self.vin,0.,0.,0.,0.,5.])

    def events(self,duty):
        h = self.period*duty
        a,r,T = self.dead,self.rise,self.period
        if not a+r < h < T-a-r:
            raise ValueError("pulse too short")
        return np.array([[0,0,5],[r,0,0],[a,0,0],[a+r,5,0],[h,5,0],
                         [h+r,0,0],[h+a,0,0],[h+a+r,0,5],[T,0,5]],float)

    def differential_nH(self,current):
        return self.choke

    def cycle(self,x,duty,load,step=4.,tol=2e-8,*,diffusion=None):
        p = self.loops
        lb,lv,m = p.lb*1e9,p.lv*1e9,p.mutual*1e9
        det = lb*lv-m*m
        gates = self.events(duty)
        if diffusion is not None:
            # Each additional state is the low-pass part of g_k I.
            # The high-pass remainder dissipates its square in watts.
            G = diffusion.g
            rates = 1e-9/diffusion.tau
            if len(x)!=10+len(rates):
                raise ValueError("missing diffusion initial states")
        def rhs(t,y):
            src,bank,feed,pick,bus,q,il,cap,gh,gl = y[:10]
            sw = q+self.beta*q**3
            ih = (bus-sw)*max(0.,(gh-2)/3)**2/self.high - max(0.,sw-bus-self.drop)/self.diode
            down = sw*max(0.,(gl-2)/3)**2/self.low - max(0.,-sw-self.drop)/self.diode
            cin = bank+self.rin*(src-feed)
            v1,v2 = cin-bus-p.rb*feed, -(self.term+p.rv)*pick
            if diffusion is not None:
                hp = G[:,0]*feed+G[:,1]*pick-y[10:]
                vb,vq = G.T @ hp
                v1 -= vb
                v2 -= vq
            dy = [(self.vin-cin-self.rs*src)/self.ls, (src-feed)/self.cin,
                    (lv*v1-m*v2)/det,(lb*v2-m*v1)/det,(feed-ih)/self.local,
                    (ih-down-il)/self.cq,
                    (sw-self.winding*il-cap-self.rout*(il-load))/self.differential_nH(il),
                    (il-load)/self.cout,
                    (h+dh*(t-start)-gh)/(self.rg*self.cg),
                    (l+dl*(t-start)-gl)/(self.rg*self.cg)]
            if diffusion is not None:
                dy.extend(rates*hp)
            return dy
        chunks = []
        for (start,h,l),(end,h1,l1) in zip(gates,gates[1:]):
            dh,dl = (h1-h)/(end-start),(l1-l)/(end-start)
            sol = solve_ivp(rhs,(start,end),x,method="LSODA",rtol=tol,atol=tol*.01,max_step=step)
            if not sol.success:
                raise ArithmeticError(sol.message)
            chunks.append(np.vstack((sol.t[:-1],sol.y[:,:-1])))
            x = sol.y[:,-1]
        return np.column_stack([*chunks,np.r_[self.period,x]])

    def periodic(self,step=4.,tol=2e-8,seed=None):
        """Shoot the state and duty together. Constrain the mean load voltage."""
        if seed is None:
            x = self.initial()
            x[[0,1,4,5,6,7]] = [5/self.vin,self.vin-.02,self.vin-.02,
                                  -.05,self.load-.55,self.target]
            seed = np.r_[x,(self.target+.12)/self.vin+self.dead/self.period]
        def residual(z):
            w = self.cycle(z[:-1],z[-1],self.load,step,tol)
            out = w[8]+self.rout*(w[7]-self.load)
            return np.r_[w[1:,-1]-z[:-1],np.trapezoid(out,w[0])/self.period-self.target]
        fit = root(residual,seed,options={'eps':1e-9,'xtol':1e-9})
        if np.max(abs(residual(fit.x))) > 2e-6:
            raise ArithmeticError("periodic state unresolved")
        return fit.x,self.cycle(fit.x[:-1],fit.x[-1],self.load,step,tol)

    def observe(self,w,duty,load):
        t,src,bank,feed,pick,bus,q,il,cap,gh,gl = w
        sw = q+self.beta*q**3
        out = cap+self.rout*(il-load)
        gates = self.events(duty)
        uh,ul = [np.interp(t,gates[:,0],v) for v in gates.T[1:]]
        hi = np.maximum(0.,(gh-2)/3)**2/self.high
        lo = np.maximum(0.,(gl-2)/3)**2/self.low
        diode = (np.maximum(0.,sw-bus-self.drop)*(sw-bus)
                 + np.maximum(0.,-sw-self.drop)*(-sw))/self.diode
        p = self.loops
        mean = lambda y: float(np.trapezoid(y,t)/self.period)
        losses = dict(wiring=self.rs*src**2,bank=self.rin*(src-feed)**2,
                      board=p.rb*feed**2,victim_copper=p.rv*pick**2,receiver=self.term*pick**2,
                      high=hi*(bus-sw)**2,low=lo*sw**2,reverse=diode,
                      gates=((uh-gh)**2+(ul-gl)**2)/self.rg,
                      winding=self.winding*il**2,output=self.rout*(il-load)**2)
        ledger = {k:mean(v) for k,v in losses.items()}
        supplied = mean(self.vin*src+(uh*(uh-gh)+ul*(ul-gl))/self.rg)
        delivered = mean(out*load)
        total = sum(ledger.values())
        return dict(**ledger,supply=supplied,delivered=delivered,loss=total,
                    mismatch=supplied-delivered-total,sw_max=max(sw),sw_min=min(sw),
                    ripple=np.ptp(out),victim=self.term*np.ptp(pick),mean=mean(out),
                    valley=min(il),peak=max(il),bus_max=max(bus),bus_min=min(bus))


def command(b,trim,ref,load,cap,il):
    """Cycle-sampled voltage and valley current feedback with line feedforward.
    Trim is the full-load shooting solution. This is a research controller.
    """
    d = ref/b.vin
    valley = load-ref*(1-d)*b.period/(2*b.choke)
    full = b.load-b.target*(1-b.target/b.vin)*b.period/(2*b.choke)
    correction = (trim[6]-full)*ref/b.target
    vset = ref*trim[7]/b.target
    bias = b.vin*trim[-1]-b.target
    request = (ref+bias+.08*(load-b.load)+2*(vset-cap)+1.1*(valley+correction-il))
    return float(np.clip(request/b.vin,.025,.85))


def transient(b,trim,startup):
    """Precharged input enable or a half-load release followed by reapplication."""
    x = b.initial() if startup else trim[:-1]
    schedule, chunks = [], []
    for i in range(88 if startup else 52):
        ramp = min(1.,(i+1)/36) if startup else 1.
        load = b.load*ramp*(.5 if not startup and 2 <= i < 16 else 1.)
        d = command(b,trim,b.target*ramp,load,x[7],x[6])
        schedule.append((d,load))
        w = b.cycle(x,d,load,6.,2e-7)
        x = w[1:,-1]
        chunks.append(np.vstack((w[0]+i*b.period,w[8]+b.rout*(w[7]-load),w[7])))
    return schedule,np.column_stack(chunks)


if __name__ == "__main__":
    import argparse
    import json
    from dataclasses import asdict
    from layout3 import extract
    import spice3

    parser = argparse.ArgumentParser(description="M3 exploratory full-load operating point")
    parser.add_argument("--vin",type=float,choices=(11.,13.,15.),default=13.)
    parser.add_argument("--width-mm",type=float,choices=(.25,.4,.6),default=.4)
    parser.add_argument("--deck",help="write an ngspice deck to a new file")
    args = parser.parse_args()
    model = Model(extract(args.width_mm*1e-3,.00022),vin=args.vin)
    state,wave = model.periodic()
    measurements = model.observe(wave,state[-1],model.load)
    print(json.dumps(dict(status="synthetic_static_RL_only",edge_field="unsupported",
                          width_mm=args.width_mm,model=asdict(model),duty=state[-1],
                          metrics=measurements),indent=2,allow_nan=False))
    if args.deck:
        net = spice3.deck(model,state[:-1],[(state[-1],model.load)],.075)
        with open(args.deck,"x",encoding="ascii") as output:
            output.write(net)
