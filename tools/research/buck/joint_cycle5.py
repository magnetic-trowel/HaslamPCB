# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Constrained midpoint integration for a joint PCB impedance in SI."""
from math import ceil,exp
import numpy as np
from numba import njit
from cycle45 import inverse_flux,coefficients


def compile_model(b,m):
    # Feed, pickup, populated input paths, two outputs and choke.
    n = len(m.R)
    if (n<6 or len(b.networks[0].parts)!=n-5 or len(b.networks[1].parts)!=2):
        raise ValueError("port and bank sizes disagree")
    src = np.zeros(n)
    src[0] = 1.
    src[2:-3] = 1.
    d = np.zeros((n,2))
    d[-3:-1,0],d[-1] = 1.,[-1.,1.]
    parts = [p for bank in b.networks for p in bank.parts]
    cap = np.array([p.C*1e9 for p in parts])
    r = np.array([p.R for p in parts])
    L = m.L*1e9+b.ls*np.outer(src,src)
    Z = m.R+b.rs*np.outer(src,src)
    Z[1,1] += b.term
    Z[-1,-1] += b.winding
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
    n = len(src)
    nc = len(cap)
    pos = n+nc
    amps,V = x[:n],x[n:pos]
    bus,q,gh,gl = x[pos:pos+4]
    mem = x[pos+4:pos+4+len(cells)]
    lowpass = x[pos+4+len(cells):]
    ratio = w @ L @ w/choke
    rhs,mid = np.empty(n),np.empty(n)
    hp = np.empty(len(tau))
    caploss = np.empty(nc)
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
            for k in range(nc):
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
                for k in range(n):
                    v = src[k]*vin
                    for u in range(n):
                        v += H[k,u]*amps[u]
                    rhs[k] = v
                rhs[0] -= bus
                for k in range(nc):
                    rhs[k+2] -= V[k]
                for k in range(len(cells)):
                    idx,_,res,highpass = cells[k]
                    rhs[int(idx)+2] += (2*highpass-1)*res*damp[k]*mem[k]
                for k in range(len(tau)):
                    v = alpha[k]*lowpass[k]
                    for u in range(n):
                        rhs[u] += g[k,u]*v
                out0,drive = -load*B[0,0],-load*B[1,0]
                for k in range(n):
                    out0 -= W[k,0]*rhs[k]
                    drive -= W[k,1]*rhs[k]
                    v = -load*W[k,0]
                    for u in range(n):
                        v += P[k,u]*rhs[u]
                    mid[k] = v
                b0 = bus+c*mid[0]
                phi = flux(curve,amps[-1])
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
                for k in range(n):
                    mid[k] += W[k,1]*il+c*P[k,0]*ih
                copper = supply = 0.
                for k in range(n):
                    supply += mid[k]*src[k]
                    for u in range(n):
                        copper += mid[k]*R[k,u]*mid[u]
                for k in range(len(tau)):
                    v = -lowpass[k]
                    for u in range(n):
                        v += g[k,u]*mid[u]
                    hp[k] = alpha[k]*v
                    lowpass[k] += dt*hp[k]/tau[k]
                    copper += hp[k]**2
                for k in range(nc):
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
                    record[row,5:5+nc] = caploss
                    record[row,5+nc:5+pos] = mid
                    record[row,5+pos:] = hp
                    row += 1
                bus,q = 2*pin-bus,2*charge-q
                target = 2*(flux(curve,il)+ratio*il)-(phi+ratio*amps[-1])
                endpoint = inverse_flux(curve,target,ratio)[0]
                correction = endpoint-(2*il-amps[-1])
                for k in range(n):
                    amps[k] = 2*mid[k]-amps[k]+correction*w[k]
    x[pos],x[pos+1],x[pos+2],x[pos+3] = bus,q,gh,gl
    T = events[-1,0]
    return x,np.array([heat/T,term*(pmax-pmin),cu/T,swmax,vmax-vmin,
                       mean/T,net/T,valley,peak]),row


def solve(b,field,step=.2,seed=None,*,history=None):
    try:
        return _shoot(b,field,step,seed,history)
    except (ArithmeticError,ValueError,np.linalg.LinAlgError):
        if not history:
            raise
        history.clear()
        return _shoot(b,field,step,None,history)


def _shoot(b,field,step,seed,history,*,tol=2e-7):
    if not np.isfinite(step) or step<=0 or field.R.shape!=(len(field.R),)*2:
        raise ValueError("expected positive step and square port matrix")
    from integrals import reserve
    from broadband import GRANT
    # Four times finer on edges. Also budget for the shooting matrix.
    ports = len(field.R)
    end = 2*ports-3
    offset = end+4
    n = len(field.tau)+offset+1
    segments = len(b.events(.3))
    count_bound = (b.period+3*48*segments)/step+2*segments
    reserve(GRANT,int(8*n*count_bound+64*n*n))
    model = compile_model(b,field)
    cells = model[9]
    x = np.zeros(n+len(cells))
    x[0] = 5/b.vin
    x[ports-3:ports] = [-.3,-.25,b.load-.55]
    x[ports:end-2] = b.vin-.02
    x[end-2:end] = b.target
    x[end:offset] = [b.vin-.02,-.05,0.,5.]
    x[-1] = (b.target+.18)/b.vin+b.dead/b.period
    if seed is not None:
        stop = offset+len(cells) if history is not None else offset
        x[:stop],x[-1] = seed[:stop],seed[-1]
    empty = np.empty((0,0))
    rec = np.empty((int(np.ceil(count_bound)),n))
    def residual(y,h,log=empty):
        end,data,_ = cycle(y[:-1],b.events(y[-1]),model,h,log)
        return np.r_[end-y[:-1],data[5]-b.target],data
    slow = [0,*range(2,ports-2),*range(ports-1,end),-1]
    slow += [offset+i for i,t in enumerate(cells[:,1]) if t>b.period/4]
    probe = 2. if step>=.2 else .4
    J = -np.eye(len(x))
    # Only terminal and capacitor states have fixed coordinates across
    # hot re-diagonalizations. Rebuild modal rows and columns from -I.
    fixed = np.r_[0:offset+len(cells),-1]
    block = np.ix_(fixed,fixed)
    if history and history['J'].shape==(len(fixed),)*2:
        J[block] = history['J']
    else:
        base,_ = residual(x,probe)
        for k in slow:
            y = x.copy()
            y[k] += 1e-5
            y[ports-2] = y[ports-1]-b.load-y[ports-3]
            J[:,k] = (residual(y,probe)[0]-base)/1e-5
        if history is not None:
            history['J'] = J[block]
    r,data = residual(x,step,rec)
    for _ in range(20):
        if max(abs(r))<tol and abs(data[6])<1e-4 and data[7]>0:
            break
        dx = np.linalg.solve(J,-r)
        dx[ports-2] = dx[ports-1]-dx[ports-3]
        x += dx
        new,data = residual(x,step,rec)
        J += np.outer(new-r-J @ dx,dx)/(dx @ dx)
        r = new
    else:
        raise ArithmeticError(("periodic closure",max(abs(r)),data))
    events = b.events(x[-1])
    spans = np.diff(events[:,0])
    edges = np.minimum(spans,48.)
    count = int((np.ceil(edges/(step*.25))+np.ceil((spans-edges)/step)).sum())
    return x,data,rec[:count]
