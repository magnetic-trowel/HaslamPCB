# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Signed board and package loop models for the two bridge fixture."""
import numpy as np
from haslam.stage.loopfields import ReturnSheet,mutual,segments
from haslam.physics.copper_sheet import factor
from field19i import network
from trial19k import BANKS
from io import BytesIO


def ports(q,start,end):
    return [q+'.'+str(i) for i in range(start,end+1)]


def inject(src,dst):
    return {**dict.fromkeys(src,1/len(src)),**dict.fromkeys(dst,-1/len(dst))}


def solve_loops(pins,port,*,quick=True):
    def join(src,dst):
        return segments([pins[a] for a in src for b in dst],[pins[b] for a in src for b in dst],
                        np.full(len(src)*len(dst),1/(len(src)*len(dst))))
    def path(net,src,dst):
        return port(net,inject(src,dst))[0]
    victim=np.vstack([path('FB',['R7.1'],['U1.12']),join(['U1.12'],['U1.11']),
                      path('FBG',['U1.11'],['R7.2']),join(['R7.2'],['R7.1'])])
    results=[]
    for hi,lo,caps,rail,sw in BANKS:
        one=rail=='BUS'
        d,s=ports(hi,5,8),ports(hi,1,3)
        a,b=ports(lo,5,8),ports(lo,1,3)
        swflow=inject(s,a)
        bridge,potential=port(sw,swflow)
        shared=sum(potential[p]*q for p,q in swflow.items())
        feed=[inject([c+'.1'],d) for c in caps]
        ret=[inject(b,[c+'.2']) for c in caps]
        R=np.full((3,3),shared,dtype=float)
        loops=[]
        for i,c in enumerate(caps):
            rail_field,source=port(rail,feed[i])
            ground,voltage=port('GND',ret[i])
            for j in range(3):
                R[j,i]+=sum(source[p]*q for p,q in feed[j].items())+sum(voltage[p]*q for p,q in ret[j].items())
            loops.append(np.vstack([rail_field,join(d,s),bridge,join(a,b),ground,join([c+'.2'],[c+'.1'])]))
        # Project shared R and partial inductance into the three capacitor modes.
        if not np.allclose(R,R.T,atol=1e-7) or np.linalg.eigvalsh(R).min()<-1e-8:
            raise ArithmeticError('nonpassive or asymmetric loop')
        M=np.array([mutual(g,victim) for g in loops])
        if quick:
            # Thin return basis for L quadrature only.
            from haslam.stage.loopfields import compact
            loops=[compact(g,3.) for g in loops]
        L=np.empty((3,3))
        for i in range(3):
            for j in range(i+1):
                L[i,j]=L[j,i]=mutual(loops[i],loops[j])
        if np.linalg.eigvalsh(L).min() < -1e-7:
            raise ArithmeticError('indefinite L')
        gate=[]
        for net,driver,q,n,source,back in [
                ('GH'+sw[-1],'U1.27' if one else 'U1.19',hi,sw,s,'U1.28' if one else 'U1.18'),
                ('GL'+sw[-1],'U1.25' if one else 'U1.21',lo,'GND',b,'U1.22' if one else 'U1.17')]:
            gatepin=q+'.4'
            vec=np.vstack([path(net,[driver],[gatepin]),join([gatepin],source),
                           path(n,source,[back]),join([back],[driver])])
            gate.append(mutual(vec,victim))
        duty=14.2/23 if one else 13/14.2
        amp=23*2.86*.94/14.2 if one else 2.86
        C=10e-6 if one else 22e-6
        pickup=loss=0.
        series=[]
        for h in range(1,18):
            hz=250000*h
            jw=2j*np.pi*hz
            Z=R*factor(hz,.035)+jw*L*1e-9+np.eye(3)*(.004+jw*.8e-9+1/(jw*C))
            g=np.linalg.solve(Z,np.ones(3))
            sharing=g/g.sum()
            rms=np.sqrt(2)*amp*np.sin(np.pi*h*duty)/(np.pi*h)
            noise=float(abs(jw*rms*(M@sharing))*1e-3)
            watts=float(rms**2*(1/g.sum()).real)
            if abs(float(np.vdot(sharing,Z.real@sharing).real)*rms**2-watts)>1e-9:
                raise ArithmeticError('port work mismatch')
            pickup+=noise**2
            loss+=watts
            series.append([h,noise,watts,np.abs(sharing).tolist()])
        results.append(dict(rail=rail,ac_w=loss,pickup_uv=float(pickup**.5),gate_nh=gate,
                            mutual_nh=M.tolist(),L_nh=L.tolist(),spectrum=series))
    return results


def estimate(board,lines,width,vs,disk,zones):
    from collections import defaultdict
    pins={f.ref+'.'+p.number:(round(p.x*8)/8,round(p.y*8)/8,bool(p.drill))
          for f in board.footprints for p in f.pads}
    points={n:(x,y,0.) for n,(x,y,_) in pins.items()}
    taps=defaultdict(list)
    for f in board.footprints:
        for p in f.pads:
            taps[p.net].append(f.ref+'.'+p.number)
    region=board.outline[0]
    for void in zones:
        region=region.difference(void)
    plane=None
    def port(net,drive):
        nonlocal plane
        names=taps[net]
        xy=np.array([points[k] for k in names])
        ix=[i for i,t in enumerate(lines) if t[0]==net]
        tr=[lines[i] for i in ix]
        holes=[(v['x'],v['y'],v['drill']) for v in vs if v['net']==net]
        holes.extend((round(p.x*8)/8,round(p.y*8)/8,p.drill)
                     for f in board.footprints for p in f.pads if p.net==net and p.drill)
        if net=='GND':
            key=(net,region.wkb,xy.tobytes(),names,drive)
        else:
            key=('all-contacts',net,tr,width[ix].tobytes(),holes,names,xy.tobytes(),drive)
        def compute():
            nonlocal plane
            if net=='GND':
                if plane is None:
                    plane=ReturnSheet(region,.236,.0152)
                vec,volts=plane.port(xy,np.array([drive.get(k,0.) for k in names]))
                values=volts[plane.tree.query(xy[:,:2])[1]]
            else:
                src={k:np.ones(4)*v for k,v in drive.items()}
                flow,r,a,c,volts=network(tr,width[ix],holes,pins,src,basis='moments',contacts=names)
                vec=segments(a,c,flow[:,0])
                values=[volts.get((round(x*8,4),round(y*8,4),0),0.) for x,y,z in xy]
            return np.r_[values,vec.ravel()].astype('<f8').tobytes()
        raw=np.frombuffer(disk.fetch('port',key,compute),dtype='<f8')
        return raw[len(names):].reshape(-1,6),dict(zip(names,raw))
    return solve_loops(points,port)
