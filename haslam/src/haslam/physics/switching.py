# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Event-split, implicit midpoint solver for the M3 broadband buck.

Eliminate the source, both inductive loops, modal states and output at
each midpoint. The only nonlinear solve left is scalar SW charge.
"""
from math import ceil,exp
import numpy as np
from numba import njit
from .capacitor_bank import unpack,companion,history,advance,initial as bank_initial


@njit(cache=True)
def inverse_flux(curve,drive,series):
    """Solve integral_0^i L(u)/L0 du + series*i = drive on linear L segments."""
    sign = 1. if drive>=0 else -1.
    remaining = abs(drive)
    for k in range(1,len(curve)):
        left,l0 = curve[k-1]
        right,l1 = curve[k]
        span = right-left
        area = span*(.5*(l0+l1)+series)
        if remaining<=area:
            slope = (l1-l0)/span
            derivative = ((l0+series)**2+2*slope*remaining)**.5
            return sign*(left+2*remaining/(l0+series+derivative)),1/derivative
        remaining -= area
    raise ArithmeticError("flux outside inductor data")


@njit(cache=True)
def _cycle(start, events, params, loops, g, tau, step, log=None, curve=None,
           banks=None,record=None):
    row = 0
    limit = 0.
    if curve is not None:
        for k in range(1,len(curve)):
            limit += (curve[k,0]-curve[k-1,0])*(curve[k,1]+curve[k-1,1])*.5
        if abs(start[6])>limit:
            raise ArithmeticError("initial flux outside inductor data")
    (vin,load,rs,ls,cin,rin,local,high,low,diode,drop,rg,cg,cq,beta,
     winding,choke,cout,rout,term) = params
    rb,lb,rv,lv,mutual = loops
    src,bank,feed,pick,bus,q,il,cap,gh,gl = start[:10]
    pos = 10+len(tau)
    memory = start[10:pos].copy()
    if banks is not None:
        binp,bout = banks
        ni,no = len(binp[0]),len(bout[0])
        split = pos+2*ni-2+len(binp[2])
        si = unpack(binp,start[pos:split],bank,src-feed)
        current = il if curve is None else inverse_flux(curve,il,0.)[0]
        so = unpack(bout,start[split:],cap,current-load)
        hi_in,hi_out = np.empty(ni),np.empty(no)
        ii,io = np.empty(ni),np.empty(no)
    alpha = np.empty_like(tau)
    heat = copper = energy = output = mean = 0.
    swmax = pmax = vmax = -1e30
    pmin = vmin = minimum = 1e30
    peak = -1e30
    for j in range(len(events)-1):
        t,h0,l0 = events[j]
        end,h1,l1 = events[j+1]
        length = end-t
        # Extra resolution during the first 48 ns after each gate event.
        for segment in range(2):
            cut = min(48.,length)
            shift = cut if segment else 0.
            span = length-cut if segment else cut
            if span<=0:
                continue
            # M5 screen keeps 0.1 ns on switching edges. Only coarsen
            # the remainder, where the bypass resonance still sets a limit.
            bulk = .7 if banks is not None and step==.4 else step
            count = ceil(span/(bulk if segment else step*.25))
            dt = span/count
            a = dt*.5
            decay = exp(-a/(rg*cg))
            c = a/local
            u = rin+a/cin
            zo = rout+a/cout
            if banks is not None:
                ci,co = companion(binp,a),companion(bout,a)
                u,zo = ci[0],co[0]
            zs = ls/a+rs+u
            z = u*(1-u/zs)
            ll,mm,vv = lb/a,mutual/a,lv/a
            aa,ab,bb = ll+rb+z+c,mm,vv+rv+term
            for k in range(len(tau)):
                alpha[k] = tau[k]/(tau[k]+a)
                aa += g[k,0]**2*alpha[k]
                ab += g[k,0]*g[k,1]*alpha[k]
                bb += g[k,1]**2*alpha[k]
            denom = aa-ab*ab/bb
            slope = c/denom
            zb = c*(1-slope)
            zl = choke/a+winding+zo
            for i in range(count):
                tmid = shift+(i+.5)*dt
                uh = h0+(h1-h0)*tmid/length
                ul = l0+(l1-l0)*tmid/length
                # Linear driver ramp through the gate RC, integrated exactly.
                hh = (h1-h0)/length
                hl = (l1-l0)/length
                vh = uh-hh*rg*cg+(gh-uh+hh*(a+rg*cg))*decay
                vl = ul-hl*rg*cg+(gl-ul+hl*(a+rg*cg))*decay
                gh = uh+hh*(a-rg*cg)+(vh-uh+hh*rg*cg)*decay
                gl = ul+hl*(a-rg*cg)+(vl-ul+hl*rg*cg)*decay
                yh = max(0.,(vh-2)/3)**2/high
                yl = max(0.,(vl-2)/3)**2/low
                if banks is not None:
                    bank = history(binp,ci,si,hi_in)
                    cap = history(bout,co,so,hi_out)
                s0 = (src*(ls/a)+vin-bank)/zs
                f0 = ll*feed+mm*pick+bank+u*s0-bus
                p0 = mm*feed+vv*pick
                for k in range(len(tau)):
                    v = alpha[k]*memory[k]
                    f0 += g[k,0]*v
                    p0 += g[k,1]*v
                f0 = (f0-ab*p0/bb)/denom
                b0 = bus+c*f0
                # State 6 is flux divided by L0 when saturation is enabled.
                i0 = (choke/a*il-cap+zo*load)/zl
                # Monotone piecewise cubic. Bracket at voltage breakpoints
                # if a Newton step crosses the diode kink repeatedly.
                x = q
                lo,hi = -1e4,1e4
                for it in range(40):
                    sw = x+beta*x**3
                    high_d = (b0-sw)<-drop*(1+zb*yh)
                    low_d = sw < -drop
                    y = yh+(1/diode if high_d else 0.)
                    down = yl*sw+((sw+drop)/diode if low_d else 0.)
                    ih = (y*(b0-sw)+(drop/diode if high_d else 0.))/(1+zb*y)
                    mid = i0+sw/zl
                    di = 1/zl
                    if curve is not None:
                        mid,jac = inverse_flux(curve,il+a*(sw-cap+zo*load)/choke,
                                               a*(winding+zo)/choke)
                        di = jac*a/choke
                    err = (x-q)*cq/a+down+mid-ih
                    if abs(err)<1e-10:
                        break
                    if err>0:
                        hi = x
                    else:
                        lo = x
                    dx = yl+(1/diode if low_d else 0.)+di+y/(1+zb*y)
                    x -= err/(cq/a+dx*(1+3*beta*x*x))
                    if not lo<x<hi:
                        x = (lo+hi)*.5
                else:
                    raise ArithmeticError("SW residual")
                f = f0+slope*ih
                p = (p0-ab*f)/bb
                s = s0+u*f/zs
                pin = b0-zb*ih
                out = cap+zo*(mid-load)
                power = rb*f*f+rv*p*p
                for k in range(len(tau)):
                    hp = alpha[k]*(g[k,0]*f+g[k,1]*p-memory[k])
                    power += hp*hp
                    if log is not None:
                        log[row,5+k] = hp
                    memory[k] += dt*hp/tau[k]
                if banks is None:
                    pin_loss,pout_loss = rin*(s-f)**2,rout*(mid-load)**2
                else:
                    pin_loss = advance(binp,ci,si,hi_in,ii,s-f,a,record,row,0)
                    pout_loss = advance(bout,co,so,hi_out,io,mid-load,a,record,row,ni)
                    if record is not None:
                        record[row,-1,0] = dt
                        record[row,-1,1] = t+tmid
                        record[row,-1,2] = out
                        if log is None:
                            row += 1
                if log is not None:
                    log[row,0] = dt
                    log[row,1] = t+tmid
                    log[row,2] = s-f
                    log[row,3] = f
                    log[row,4] = p
                    log[row,-12] = mid-load
                    log[row,-11] = rs*s*s
                    log[row,-10] = pin_loss
                    log[row,-9] = term*p*p
                    log[row,-8] = mid*mid*winding
                    log[row,-7] = pout_loss
                    log[row,-6] = yh*(pin-sw)**2
                    log[row,-5] = yl*sw**2
                    log[row,-4] = max(0.,sw-pin-drop)*(sw-pin)/diode
                    log[row,-3] = max(0.,-sw-drop)*(-sw)/diode
                    log[row,-2] = (uh-vh)**2/rg
                    log[row,-1] = (ul-vl)**2/rg
                    row += 1
                copper += power*dt
                power += rs*s*s+pin_loss+term*p*p+mid*mid*winding+pout_loss
                power += ih*(pin-sw)+down*sw+((uh-vh)**2+(ul-vl)**2)/rg
                heat += power*dt
                energy += dt*(vin*s+(uh*(uh-vh)+ul*(ul-vl))/rg)
                output += dt*load*out
                mean += dt*out
                swmax = max(swmax,sw)
                pmax,pmin = max(pmax,p),min(pmin,p)
                vmax,vmin = max(vmax,out),min(vmin,out)
                minimum = min(minimum,mid)
                peak = max(peak,mid)
                src,bank = 2*s-src,bank+dt*(s-f)/cin
                feed,pick = 2*f-feed,2*p-pick
                bus,q = 2*pin-bus,2*x-q
                if curve is None:
                    il = 2*mid-il
                else:
                    il += dt*(sw-out-winding*mid)/choke
                    if abs(il)>limit:
                        raise ArithmeticError("endpoint outside inductor data")
                cap += dt*(mid-load)/cout
    last = start.copy()
    last[:10] = np.array([src,bank,feed,pick,bus,q,il,cap,gh,gl])
    last[10:pos] = memory
    if banks is not None:
        last[1],last[7] = si[0],so[0]
        last[pos:pos+2*ni-2] = si[1:2*ni-1]
        last[pos+2*ni-2:split] = si[2*ni:]
        last[split:split+2*no-2] = so[1:2*no-1]
        last[split+2*no-2:] = so[2*no:]
    T = events[-1,0]
    return last,np.array([heat/T,term*(pmax-pmin),copper/T,swmax,vmax-vmin,
                          mean/T,(energy-output-heat)/T,minimum,peak])


def coefficients(model,b):
    params = np.array([b.vin,b.load,b.rs,b.ls,b.cin,b.rin,b.local,b.high,b.low,b.diode,
                       b.drop,b.rg,b.cg,b.cq,b.beta,b.winding,b.choke,b.cout,b.rout,b.term])
    p = b.loops
    loops = np.array([p.rb,p.lb*1e9,p.rv,p.lv*1e9,p.mutual*1e9])
    tau = model.tau*1e9
    g = np.ascontiguousarray(model.g)
    return params,loops,g,tau


def operating_point(model,vin,step,seed=None,*,circuit=None):
    if circuit is None:
        raise ValueError("supply the switching circuit")
    b = circuit
    params,loops,g,tau = coefficients(model,b)
    if not np.isfinite(step) or step<=0:
        raise ValueError("invalid step")
    slow = [0,1,6,7,-1]
    initial = b.initial()
    initial[[0,1,4,5,6,7]] = [5/vin,vin-.02,vin-.02,-.05,b.load-.55,b.target]
    duty = (b.target+.12)/vin+b.dead/b.period
    banks = getattr(b,'banks',None)
    extra = np.zeros(0)
    if banks is not None:
        extra = bank_initial(banks,initial[1],initial[7])
        offset = 10+len(tau)
        for paths,_,cells,_,_ in banks:
            slow.extend(range(offset,offset+2*len(paths)-2))
            slow.extend(offset+2*len(paths)-2+j for j,t in enumerate(cells[:,1])
                        if t>b.period/4)
            offset += 2*len(paths)-2+len(cells)
    x = np.r_[initial,np.zeros(len(tau)),extra,duty]
    if seed is not None:
        # Modal coordinates depend on geometry. Carry only physical states.
        x[:10],x[-1] = seed[:10],seed[-1]
    def evaluate(y,h=step):
        end,data = _cycle(y[:-1],b.events(y[-1]),params,loops,g,tau,h,
                          curve=getattr(b,'saturation',None),banks=banks)
        return np.r_[end-y[:-1],data[5]-b.target],data
    # Approximate the initial Jacobian on a coarser time grid for bank
    # screening only. Always evaluate residuals and accept on the target grid.
    J = -np.eye(len(x))
    r,data = evaluate(x)
    probe = step*8 if banks is not None and step==.4 else step
    base = evaluate(x,probe)[0] if probe!=step else r
    for k in slow:
        trial = x.copy()
        trial[k] += 1e-5
        J[:,k] = (evaluate(trial,probe)[0]-base)/1e-5
    for i in range(15):
        if np.max(abs(r))<2e-7 and abs(data[6])<1e-4 and data[7]>0:
            return x,data,i+2+len(slow)+int(probe!=step)
        if i==14:
            break
        dx = np.linalg.solve(J,-r)
        if np.linalg.norm(dx)<1e-13:
            break
        x += dx
        new,data = evaluate(x)
        J += np.outer(new-r-J @ dx,dx)/(dx @ dx)
        r = new
    raise ArithmeticError(("periodicity, power or CCM unresolved",max(abs(r)),data))
