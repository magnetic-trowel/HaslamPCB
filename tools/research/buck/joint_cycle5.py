# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Constrained midpoint integration for a joint PCB impedance in SI."""
from math import ceil,exp
import numpy as np
from numba import njit
from cycle45 import inverse_flux,coefficients


def compile_model(b,m):
    # Currents ordered feed, pickup, five capacitors, choke. The input
    # supply current and output KCL are exact linear combinations.
    src = np.array([1.,0.,1.,1.,1.,0.,0.,0.])
    d = np.zeros((8,2))
    d[5:7,0],d[7] = 1.,[-1.,1.]
    parts = [p for bank in b.networks for p in bank.parts]
    cap = np.array([p.C*1e9 for p in parts])
    r = np.array([p.R for p in parts])
    L = m.L*1e9+b.ls*np.outer(src,src)
    Z = m.R+b.rs*np.outer(src,src)
    Z[1,1] += b.term
    Z[7,7] += b.winding
    cells = []
    for j,p in enumerate(parts):
        L[j+2,j+2] += p.L*1e9
        Z[j+2,j+2] += p.R
        for hp,terms in ((1,p.rl),(0,p.rc)):
            cells.extend((j,t*1e9,w,hp) for t,w in terms)
    A = np.linalg.solve(L,d)
    # Minimum magnetic energy direction for a unit choke current at
    # constant load. Preserve total flux when reconstructing endpoints.
    w = A @ np.linalg.inv(d.T @ A)[:,1]
    params = coefficients(m,b)[0]
    return (params,b.saturation,L,Z,src,d,w,cap,r,np.array(cells,float).reshape(-1,4),
            m.R,np.ascontiguousarray(m.g),m.tau*1e9)


@njit(cache=True)
def flux(curve,i):
    area = 0.
    for k in range(1,len(curve)):
        x,u = curve[k-1]
        y,v = curve[k]
        h = min(i,y)-x
        area += h*(u+.5*h*(v-u)/(y-x))
        if i<=y:
            return area
    raise ArithmeticError("choke outside curve")


@njit(cache=True)
def cycle(start,events,model,step,record):
    params,curve,L,Z,src,d,w,cap,r,cells,R,g,tau = model
    vin,load,rs,ls,cin,rin,local,high,low,diode,drop,rg,cg,cq,beta,winding,choke,cout,rout,term = params
    x = start.copy()
    amps,V = x[:8],x[8:13]
    bus,q,gh,gl = x[13:17]
    mem = x[17:17+len(cells)]
    lowpass = x[17+len(cells):]
    ratio = w @ L @ w/choke
    rhs,mid = np.empty(8),np.empty(8)
    hp = np.empty(len(tau))
    caploss = np.empty(5)
    heat = net = mean = cu = 0.
    pmax = vmax = peak = swmax = -1e20
    pmin = vmin = valley = 1e20
    row = 0
    for j in range(len(events)-1):
        t,h0,l0 = events[j]
        end,h1,l1 = events[j+1]
        length = end-t
        hh,hl = (h1-h0)/length,(l1-l0)/length
        for segment in range(2):
            cut = min(48.,length)
            shift = cut if segment else 0.
            span = length-cut if segment else cut
            if span<=0:
                continue
            count = ceil(span/(step if segment else step*.25))
            dt = span/count
            a = .5*dt
            c = a/local
            decay = exp(-a/(rg*cg))
            alpha = tau/(tau+a)
            H = L/a
            A = Z+H+g.T @ (alpha.reshape(-1,1)*g)
            A[0,0] += c
            for k in range(5):
                A[k+2,k+2] += a/cap[k]
            damp = np.empty(len(cells))
            for k in range(len(cells)):
                idx,tm,res,highpass = cells[k]
                damp[k] = tm/(tm+a)
                u = int(idx)+2
                A[u,u] += res*(damp[k] if highpass else 1-damp[k])
            # Enforce output KCL and prescribe midpoint choke current.
            # Lagrange multipliers are output voltage and required SW drive.
            Y = np.linalg.inv(A)
            K = Y @ d
            B = np.linalg.inv(d.T @ K)
            W = K @ B
            P = Y-W @ K.T
            zb = c*(1-c*P[0,0])
            cross = c*W[0,1]
            for i in range(count):
                tm = shift+(i+.5)*dt
                uh,ul = h0+hh*tm,l0+hl*tm
                vh = uh-hh*rg*cg+(gh-uh+hh*(a+rg*cg))*decay
                vl = ul-hl*rg*cg+(gl-ul+hl*(a+rg*cg))*decay
                gh = uh+hh*(a-rg*cg)+(vh-uh+hh*rg*cg)*decay
                gl = ul+hl*(a-rg*cg)+(vl-ul+hl*rg*cg)*decay
                yh = max(0.,(vh-2)/3)**2/high
                yl = max(0.,(vl-2)/3)**2/low
                for k in range(8):
                    v = src[k]*vin
                    for u in range(8):
                        v += H[k,u]*amps[u]
                    rhs[k] = v
                rhs[0] -= bus
                for k in range(5):
                    rhs[k+2] -= V[k]
                for k in range(len(cells)):
                    idx,_,res,highpass = cells[k]
                    rhs[int(idx)+2] += (2*highpass-1)*res*damp[k]*mem[k]
                for k in range(len(tau)):
                    v = alpha[k]*lowpass[k]
                    for u in range(8):
                        rhs[u] += g[k,u]*v
                out0,drive = -load*B[0,0],-load*B[1,0]
                for k in range(8):
                    out0 -= W[k,0]*rhs[k]
                    drive -= W[k,1]*rhs[k]
                    v = -load*W[k,0]
                    for u in range(8):
                        v += P[k,u]*rhs[u]
                    mid[k] = v
                b0 = bus+c*mid[0]
                phi = flux(curve,amps[7])
                charge = q
                lo,hi = -1e4,1e4
                for it in range(40):
                    sw = charge+beta*charge**3
                    down = yl*sw+min(0.,sw+drop)/diode
                    # The high diode depends on the coupled bus voltage.
                    reverse = False
                    for trial in range(2):
                        y = yh+(1/diode if reverse else 0.)
                        gain = y/(1+zb*y)
                        base = gain*(b0-sw)+(drop/(diode*(1+zb*y)) if reverse else 0.)
                        il,jac = inverse_flux(curve,phi+a*(sw-drive+cross*base)/choke,
                                              a*(B[1,1]-gain*cross*cross)/choke)
                        ih = base+gain*cross*il
                        pin = b0+cross*il-zb*ih
                        if pin-sw>=-drop:
                            break
                        reverse = True
                    err = (charge-q)*cq/a+down+il-ih
                    if abs(err)<1e-10:
                        break
                    if err>0:
                        hi = charge
                    else:
                        lo = charge
                    slope = yl+gain+(1/diode if sw < -drop else 0.)+jac*a/choke*(1-cross*gain)**2
                    charge -= err/(cq/a+slope*(1+3*beta*charge**2))
                    if not lo<charge<hi:
                        charge = .5*(lo+hi)
                else:
                    raise ArithmeticError("joint switch residual")
                out = out0+B[0,1]*il-c*W[0,0]*ih
                for k in range(8):
                    mid[k] += W[k,1]*il+c*P[k,0]*ih
                copper = supply = 0.
                for k in range(8):
                    supply += mid[k]*src[k]
                    for u in range(8):
                        copper += mid[k]*R[k,u]*mid[u]
                for k in range(len(tau)):
                    v = -lowpass[k]
                    for u in range(8):
                        v += g[k,u]*mid[u]
                    hp[k] = alpha[k]*v
                    lowpass[k] += dt*hp[k]/tau[k]
                    copper += hp[k]**2
                for k in range(5):
                    V[k] += dt*mid[k+2]/cap[k]
                    caploss[k] = r[k]*mid[k+2]**2
                for k in range(len(cells)):
                    idx,tm0,res,highpass = cells[k]
                    u = int(idx)
                    ac = damp[k]*(mid[u+2]-mem[k])
                    mem[k] += dt*ac/tm0
                    caploss[u] += res*(ac if highpass else mid[u+2]-ac)**2
                ic = ih*(pin-sw)+down*sw+((uh-vh)**2+(ul-vl)**2)/rg
                wind = il*il*winding
                power = ic+wind+copper+caploss.sum()+rs*supply**2+term*mid[1]**2
                net += dt*(vin*supply+(uh*(uh-vh)+ul*(ul-vl))/rg-load*out-power)
                heat += dt*power
                cu += dt*copper
                mean += dt*out
                pmax,pmin = max(pmax,mid[1]),min(pmin,mid[1])
                vmax,vmin = max(vmax,out),min(vmin,out)
                peak,valley = max(peak,il),min(valley,il)
                swmax = max(swmax,sw)
                if len(record):
                    record[row,0] = dt
                    record[row,1] = t+tm
                    record[row,2] = out
                    record[row,3] = ic
                    record[row,4] = wind
                    record[row,5:10] = caploss
                    record[row,10:18] = mid
                    record[row,18:] = hp
                    row += 1
                bus,q = 2*pin-bus,2*charge-q
                target = 2*(flux(curve,il)+ratio*il)-(phi+ratio*amps[7])
                endpoint = inverse_flux(curve,target,ratio)[0]
                correction = endpoint-(2*il-amps[7])
                for k in range(8):
                    amps[k] = 2*mid[k]-amps[k]+correction*w[k]
    x[13],x[14],x[15],x[16] = bus,q,gh,gl
    T = events[-1,0]
    return x,np.array([heat/T,term*(pmax-pmin),cu/T,swmax,vmax-vmin,
                       mean/T,net/T,valley,peak]),row


def solve(b,field,step=.2,seed=None):
    if not np.isfinite(step) or step<=0 or field.R.shape!=(8,8):
        raise ValueError("expected positive step and eight joint ports")
    from integrals import reserve
    from broadband import GRANT
    # Four times finer on edges. Also budget for the shooting matrix.
    n = len(field.tau)+18
    segments = len(b.events(.3))
    count_bound = (b.period+3*48*segments)/step+2*segments
    reserve(GRANT,int(8*n*count_bound+64*n*n))
    model = compile_model(b,field)
    cells = model[9]
    x = np.zeros(18+len(cells)+len(field.tau))
    x[:8] = [5/b.vin,0.,0.,0.,0.,-.3,-.25,b.load-.55]
    x[8:17] = [b.vin-.02]*3+[b.target]*2+[b.vin-.02,-.05,0.,5.]
    x[-1] = (b.target+.18)/b.vin+b.dead/b.period
    if seed is not None:
        x[:17],x[-1] = seed[:17],seed[-1]
    empty = np.empty((0,0))
    def residual(y,h):
        end,data,_ = cycle(y[:-1],b.events(y[-1]),model,h,empty)
        return np.r_[end-y[:-1],data[5]-b.target],data
    slow = [0,2,3,4,5,7,8,9,10,11,12,-1]
    slow += [17+i for i,t in enumerate(cells[:,1]) if t>b.period/4]
    probe = 2. if step>=.2 else .4
    J = -np.eye(len(x))
    base,_ = residual(x,probe)
    for k in slow:
        y = x.copy()
        y[k] += 1e-5
        y[6] = y[7]-b.load-y[5]
        J[:,k] = (residual(y,probe)[0]-base)/1e-5
    r,data = residual(x,step)
    for _ in range(20):
        if max(abs(r))<2e-7 and abs(data[6])<1e-4 and data[7]>0:
            break
        dx = np.linalg.solve(J,-r)
        dx[6] = dx[7]-dx[5]
        x += dx
        new,data = residual(x,step)
        J += np.outer(new-r-J @ dx,dx)/(dx @ dx)
        r = new
    else:
        raise ArithmeticError(("periodic closure",max(abs(r)),data))
    events = b.events(x[-1])
    count = 2*len(events)+int(np.ceil((b.period+3*np.minimum(np.diff(events[:,0]),48.).sum())/step))
    rec = np.empty((count,18+len(field.tau)))
    _,data,n = cycle(x[:-1],events,model,step,rec)
    return x,data,rec[:n]
