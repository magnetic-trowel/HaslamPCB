# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a ferrite bead record (class `ferrite_bead`) in a simulation.

    python -m haslam.parts.bead MPN [--amps 1]      # SPICE subcircuit at that DC current, with its largest error against the record

    circuit(record, amps)       # Circuit: RDC + C1 || (R1 || L1 + R2 || L2) + R3 || L3 || C3
    circuit(record, amps).z(f)  # its complex impedance in ohms
    subckt(record, amps)        # (SPICE text, [what was assumed]); pins: 1 2

At no bias the elements are fitted to impedance_vs_frequency, resistance_vs_frequency and reactance_vs_frequency (to |Z| alone where
the record lacks the other two, and |Z| with the one that is there where a curve ends early). All elements are positive, so the network is passive and stable. Under bias they are refitted to |Z|
between the record's impedance_vs_frequency_dc<current>A curves, staying close to the unbiased elements where |Z| leaves them free. Without
such curves a bias is refused: a bead can lose most of its impedance well below its rated current. Fitted inside the frequency range
of the curves only, under bias up to 1 GHz; below it the network continues as an inductance in series with the DC resistance. Small signal: the bias is a
DC current, not a ripple; tolerance (usually 25 %) and temperature are not modelled.
"""
import argparse
import re
import sys
from dataclasses import dataclass

import numpy as np

from . import library as partlib

BIASED = re.compile(r'impedance_vs_frequency_dc(\d+(?:p\d+)?)A')
BIAS_TOP = 1e9        # Hz. Above it curves under bias fall faster than any capacitance allows: the fixture, not the bead
START = [(c0,spread,where) for c0 in (1.,.3) for spread in (3.,8.) for where in (.3,3.)]      # of the search, relative to the peak

# the same under bias, added to the logarithms of the unbiased elements: a bead loses inductance first, then loss resistance
WARM = [(0,0,0,0,0,0,0,0),(0,-1,-1,-1,-1,-1,-1,0),(0,-2,-2,-2,-2,-2,-2,0),(0,0,-1,0,-1,0,-1,0),(0,-1,0,-1,0,-1,0,0)]


@dataclass
class Circuit:
    rdc: float           # ohm
    elements: np.ndarray # C1 (F), R1, R2 (ohm), L1, L2 (H), R3 (ohm), L3 (H), C3 (F)
    f: np.ndarray        # Hz, where the record gives |Z|
    z_record: np.ndarray # ohm, |Z| of the record there
    complex_fit: bool    # fitted to R (and X), not to |Z| alone

    def z(self,f):
        return self.rdc+network(np.log(self.elements),np.asarray(f,float))[0]

    def error(self):
        """Largest relative error of |Z| against the record."""
        return float(np.abs(np.abs(self.z(self.f))/self.z_record-1).max())


def network(logs,f):
    """(Z, dZ/d logs) of C1 || (R1 || L1 + R2 || L2) in series with R3 || L3 || C3."""
    s = 2j*np.pi*f
    c1,r1,r2,l1,l2,r3,l3,c3 = np.exp(logs)
    a,b,c = 1/(1/r1+1/(s*l1)),1/(1/r2+1/(s*l2)),1/(1/r3+1/(s*l3)+s*c3)
    ab = a+b
    m = 1/(1+s*c1*ab)
    k = m*m
    return ab*m+c,np.stack([-k*ab*ab*s*c1,k*a*a/r1,k*b*b/r2,k*a*a/(s*l1),k*b*b/(s*l2),c*c/r3,c*c/(s*l3),-c*c*s*c3],1)


def solve(f,target,rdc,starts,keep=None):
    """Least squares on the relative error of a complex target, or of |Z| for a real one; `keep` pulls towards the first start."""
    def parts(p):
        z,d = network(p,f)
        z = z+rdc
        if isinstance(target,tuple):          # |Z|, R and X, the last two with gaps (nan) where the record's curves end
            size,r,x = target
            m,has = np.abs(z),np.isfinite
            e = np.concatenate([(z.real-r)/size,(z.imag-x)/size,np.log(m/size)])
            d = np.concatenate([d.real/size[:,None],d.imag/size[:,None],(d/z[:,None]).real])
            use = np.concatenate([has(r),has(x),~(has(r)&has(x))])
            e,d = e[use],d[use]
        elif np.iscomplexobj(target):
            e,d = z/target-1,d/target[:,None]
            e,d = np.concatenate([e.real,e.imag]),np.concatenate([d.real,d.imag])
        else:
            e,d = np.log(np.abs(z)/target),(d/z[:,None]).real
        return (e,d) if keep is None else (np.concatenate([e,keep*(p-starts[0])]),np.concatenate([d,keep*np.eye(len(p))]))
    size = target[0] if isinstance(target,tuple) else np.abs(target)
    top = np.full(8,np.log(1e9))
    low = np.full(8,np.log(1e-18))
    low[[1,2,5]] = np.log(1e-6)                          # ohm. A smaller resistance is a short to the model and round-off to a simulator
    top[[3,4,6]] = np.log(30*size[0]/(2*np.pi*f[0]))     # H. A larger inductance is unseen in the data and would leave a resistor at DC
    best = None
    for p in starts:
        p = np.array(p,float)
        e,d = parts(p)
        cost,damp = e@e,1e-2
        for _ in range(400):
            h,g = d.T@d,d.T@e
            step = np.linalg.solve(h+damp*np.diag(np.diag(h)+1e-9*np.trace(h)),-g)
            q = np.clip(p+np.clip(step,-2,2),low,top)
            e2,d2 = parts(q)
            new = e2@e2
            if new<cost:
                done = cost-new<1e-7*cost
                p,e,d,cost,damp = q,e2,d2,new,max(damp/3,1e-9)
                if done:
                    break
            else:
                damp *= 4
                if damp>1e9:
                    break
        if best is None or cost<best[0]:
            best = cost,p
    return best[1]


def points(record,name):
    c = record['curves'][name]
    f,y = np.array(c['points'],float).T
    return f*{'frequency_Hz':1,'frequency_MHz':1e6}[c['x']],y


def biased(record):
    """{DC current in A: curve name} of the |Z| curves, the unbiased one at 0."""
    return {0.:'impedance_vs_frequency',**{float(m[1].replace('p','.')):k for k in record['curves'] for m in [BIASED.fullmatch(k)] if m}}


def z_at(record,amps):
    """(Hz, |Z| in ohm) at a DC current, between the record's curves on their common frequencies; never extrapolated."""
    curves = biased(record)
    if not 0<=amps<=max(curves):
        raise ValueError(f"{record['mpn']}: |Z| is known up to {max(curves):g} A DC, not at {amps:g} A")
    lo,hi = max(a for a in curves if a<=amps),min(a for a in curves if a>=amps)
    f,z = points(record,curves[lo])
    if lo==hi:
        return f,z
    g,y = points(record,curves[hi])
    keep = (f>=g[0])&(f<=g[-1])
    f,z = f[keep],z[keep]
    t = (amps-lo)/(hi-lo)
    return f,np.exp((1-t)*np.log(z)+t*np.interp(np.log(f),np.log(g),np.log(y)))


def circuit(record,amps=0.):
    dcr = record['params']['dcr_mohm']
    rdc = dcr.get('typ',dcr.get('max'))*1e-3
    f,z = points(record,'impedance_vs_frequency')
    if z.min()<rdc:                       # a rated maximum can lie above the measured sample
        rdc = .9*z.min()
    both = 'resistance_vs_frequency' in record['curves']
    if both:
        nothing = np.array([1.,2.]),np.full(2,np.nan)
        fr,r = points(record,'resistance_vs_frequency')
        fx,x = points(record,'reactance_vs_frequency') if 'reactance_vs_frequency' in record['curves'] else nothing
        keep = (f>=max(fr[0],fx[0])*(1-1e-9))&(f<=min(fr[-1],fx[-1])*(1+1e-9))
        if keep.all():
            g,target = f,np.interp(np.log(f),np.log(fr),r)+1j*np.interp(np.log(f),np.log(fx),x)
        else:                             # a figure without (negative) reactance: |Z| (and R) alone there
            g,target = f,(z,*(np.interp(np.log(f),np.log(u),v,np.nan,np.nan) for u,v in ((fr,r),(fx,x))))
    else:
        g,target = f,z
    top = int(np.argmax(z))
    peak,w0 = z[top],2*np.pi*f[top]
    first = [np.log([c0*1e-12,.6*peak,.6*peak,.6*peak/w0*spread**.5,.6*peak/w0*spread**1.5,peak/3,peak/3/(w0*where),1/(w0*where*peak)]) for c0,spread,where in START]
    p = solve(g,target,rdc,first)
    if amps:
        f,z = z_at(record,amps)
        f,z = f[f<=BIAS_TOP],z[f<=BIAS_TOP]
        p = solve(f,z,rdc,[p+np.array(d) for d in WARM],keep=.003)
    return Circuit(rdc,np.exp(p),f,z,both)


def subckt(record,amps=0.):
    c = circuit(record,amps)
    dcr,assumed = record['params']['dcr_mohm'],[]
    if 'typ' not in dcr:
        assumed.append('DC resistance at the data sheet maximum' if c.rdc==dcr['max']*1e-3 else 'DC resistance below the lowest |Z| of the curve: no typical value is given')
    if not c.complex_fit:
        assumed.append('fitted to |Z| alone: the split between resistance and reactance is that of a passive network with this |Z|')
    elif 'reactance_vs_frequency' not in record['curves']:
        assumed.append('fitted to |Z| and R: the sign of the reactance is that of a passive network')
    if amps:
        assumed.append(f'{amps:g} A DC: only |Z| is published under bias')
    name = ''.join(x if x.isalnum() else '_' for x in record['mpn'])
    out = ['* '+record['summary'],*('* assumed: '+x for x in assumed),
           f'* {c.f[0]/1e6:g} to {c.f[-1]/1e6:g} MHz, |Z| within {100*c.error():.2g} % of the record',f'.subckt {name} 1 2',f'Rdc 1 n1 {c.rdc:.6g}']
    c1,r1,r2,l1,l2,r3,l3,c3 = c.elements
    out += [f'{k} {v:.6g}' for k,v in (('C1 n1 n3',c1),('R1 n1 n2',r1),('L1 n1 n2',l1),('R2 n2 n3',r2),('L2 n2 n3',l2),('R3 n3 2',r3),('L3 n3 2',l3),('C3 n3 2',c3))]
    return '\n'.join(out+['.ends'])+'\n',assumed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--amps',type=float,default=0.,help='DC current through the bead')
    a = ap.parse_args(argv)
    print(subckt(partlib.load(partlib.ROOT/'ferrite_bead'/partlib.filename(a.mpn)),a.amps)[0],end='')


if __name__=='__main__':
    sys.exit(main())
