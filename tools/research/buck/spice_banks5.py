# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent ngspice stamps for the M5 passive bank fixture. CCM only."""
import numpy as np
from spice3 import deck,simulate,raw_simulation


def choke(curve,initial):
    # Piecewise inverse of the integral of incremental L, expressed in
    # ngspice's behavioural syntax and evaluated on the positive CCM branch.
    area = 0.
    expressions = []
    current = None
    for (a,u),(b,v) in zip(curve,curve[1:]):
        k = (v-u)/(b-a)
        end = area+(b-a)*(u+v)/2
        expr = f"({a}+2*(v(phi)-{area})/({u}+sqrt(abs({u*u}+({2*k})*(v(phi)-{area})))))"
        expressions.append((end,expr))
        if area<=initial<=end:
            current = a+2*(initial-area)/(u+np.sqrt(u*u+2*k*(initial-area)))
        area = end
    if current is None:
        raise ValueError("invalid initial flux")
    text = expressions[-1][1]
    for end,expr in reversed(expressions[:-1]):
        text = f"(v(phi)<{end} ? {expr} : {text})"
    return text,current


def netlist(b,x,field,step,ac=None):
    m = len(field.tau)
    pos = 10+m
    net = deck(b,x[:pos],[(x[-1],b.load)],step,field)
    il = x[6]
    if hasattr(b,'saturation'):
        law,il = choke(b.saturation,x[6])
        net = net.replace(f"Lout sw wind {b.choke}n ic={x[6]}",
                          f"Vcoil sw sense 0\nBcoil sense wind I={law}\n"
                          f"Cphi phi 0 {b.choke}n ic={x[6]}\nBphi 0 phi I=v(sw,wind)")
        net = net.replace("i(Lout)","i(Vcoil)")
    vectors = []
    for side,(bank,node,first,total) in enumerate(zip(b.networks,('in','out'),(x[1],x[7]),
                                                      (x[0]-x[2],il-b.load))):
        n = len(bank.parts)
        volts = np.r_[first,x[pos:pos+n-1]]
        amps = x[pos+n-1:pos+2*n-2]
        amps = np.r_[amps,total-sum(amps)]
        pos += 2*n-2
        lines = []
        names = []
        mount = bank.field
        l = [p.L+p.mount_L for p in bank.parts]
        if mount is not None:
            l += np.diag(mount.L)
        for j,p in enumerate(bank.parts):
            name = f"d{side}x{j}"
            names.append(name)
            cn = ('bank' if not side else 'cap') if not j else name+'c'
            mid = name+'m' if mount is not None else name
            lines += [f"L{name} {node} {mid} {l[j]} ic={amps[j]}",
                      f"R{name} {name} {name}r {p.R+p.mount_R}"]
            vectors.append(f"i(L{name})")
            start = name+'r'
            terms = p.rl+p.rc
            for k,(t,r) in enumerate(terms):
                end = cn if k==len(terms)-1 else name+'x'+str(k)
                tag = name+'p'+str(k)
                lines.append(f"R{tag} {start} {end} {r}")
                if k<len(p.rl):
                    lines.append(f"L{tag} {start} {end} {t*r} ic={x[pos]}")
                else:
                    lines.append(f"C{tag} {start} {end} {t/r} ic={r*x[pos]}")
                vectors.append(f"v({start},{end})")
                start = end
                pos += 1
            if not terms:
                cn = start
                if not j:
                    lines.append(f"V{name} {cn} {'bank' if not side else 'cap'} 0")
            lines.append(f"C{name} {cn} 0 {p.C} ic={volts[j]}")
        mutual = bank.mutual
        if mount is not None:
            mutual = [(i,j,mount.L[i,j]) for i in range(n) for j in range(i)]
            # Each relaxation is a driven parallel 1 ohm / tau henry pair.
            def drive(coeff):
                return [f"({a})*i(L{name})" for a,name in zip(coeff,names)]
            modes = []
            for k,(tau,g) in enumerate(zip(mount.tau,mount.g)):
                tag = f"e{side}x{k}"
                modes.append(tag)
                lines += [f"B{tag} 0 {tag} I="+"+".join(drive(g)),
                          f"R{tag} {tag} 0 1",f"L{tag} {tag} 0 {tau} ic={x[pos]}"]
                pos += 1
            for j,name in enumerate(names):
                terms = drive(mount.R[j])+[f"({a})*v({tag})" for a,tag in zip(mount.g[:,j],modes)]
                lines.append(f"B{name} {name}m {name} V="+"\n+ +".join(terms))
                vectors.append(f"v({name}m,{name})")
        for k,(i,j,M) in enumerate(mutual):
            lines.append(f"K{side}x{k} L{names[i]} L{names[j]} {M/np.sqrt(l[i]*l[j])}")
        if ac==side:
            currents = " ".join(f"i(L{name})" for name in names)
            return '\n'.join(['Unit bank current',f'Itest 0 {node} AC 1',*lines,
                              '.control','set numdgt=15','set wr_singlescale',
                              'ac dec 200 1e4 1e9',f'wrdata result.dat v({node}) {currents}',
                              'quit','.endc','.end',''])
        marker = (f"Rin in bank {b.rin}\nCin bank 0 {b.cin}n ic={first}" if not side else
                  f"Ro out cap {b.rout}\nCo cap 0 {b.cout}n ic={first}")
        if marker not in net:
            raise ValueError("unexpected baseline deck")
        net = net.replace(marker,'\n'.join(lines))
    if pos!=len(x)-1:
        raise ValueError("unmatched initial states")
    return net.replace('v(q)\nquit','v(q) '+' '.join(vectors)+' v(fp,bus) v(qp,quiet)\nquit')


def resonance(b,x,field):
    for j,bank in enumerate(b.networks):
        w = raw_simulation(netlist(b,x,field,.05,ac=j))
        f = w[0]
        if len(f)!=1001 or not np.isclose(f[-1],1e9):
            raise ArithmeticError("incomplete AC sweep")
        f[-1] = 1e9  # ngspice's logarithmic stepping can overshoot by ulps
        z,i = bank.response(f)
        ref = w[1::2].T+1j*w[2::2].T
        delta = np.max(abs(np.column_stack((z,i))/ref-1))
        extrema = np.flatnonzero(np.diff(np.sign(np.diff(abs(z)))))+1
        print('AC',j,f[extrema],delta,flush=True)
        if not len(extrema) or not delta<1e-5:
            raise ArithmeticError("AC impedance or sharing mismatch")


def control(b,x,field,step):
    w = simulate(netlist(b,x,field,step),b.period)
    t = w[0]
    def ms(v):
        return np.trapezoid(v*v,t)/(t[-1]-t[0])
    rms,watts = [],[]
    pos = 16
    traces = []
    for bank in b.networks:
        for part in bank.parts:
            traces.append(w[pos])
            i2 = ms(w[pos])
            pos += 1
            rms.append(np.sqrt(i2))
            loss = part.R*i2
            for _,r in part.rl+part.rc:
                loss += ms(w[pos])/r
                pos += 1
            watts.extend((loss,part.mount_R*i2))
        if bank.field is not None:
            n = len(bank.parts)
            power = np.sum(w[pos:pos+n]*traces[-n:],axis=0)
            watts[1-2*n] = np.trapezoid(power,t)/(t[-1]-t[0])
            pos += n
    supply = b.vin*w[1]+(w[11]*(w[11]-w[9])+w[12]*(w[12]-w[10]))/b.rg
    loss = np.trapezoid(supply-b.load*w[8],t)/(t[-1]-t[0])
    pick = w[4]/b.term
    copper = b.loops.rb*ms(w[3])+b.loops.rv*ms(pick)
    copper += np.trapezoid(w[-2]*w[3]+w[-1]*pick,t)/(t[-1]-t[0])
    metrics = np.r_[loss,np.ptp(w[4]),max(w[6]),np.ptp(w[8]),min(w[7]),max(w[7]),rms,watts,copper]
    return metrics,t,np.array([*traces,w[8]])
