# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DC curves and junction capacitance of a vendor's SPICE bipolar transistor, by the Gummel-Poon equations.

    cards = read(text)                          # {name: card} of the .model NPN and PNP cards; card['type'] is N or P
    active(card, amps, vce, celsius)            # (base current, VBE) at that collector current and VCE
    saturated(card, amps, ratio, celsius)       # (VCE(sat), VBE(sat)) at that collector current and IC/IB
    junction(card, 'c', volts_reverse)          # collector ('c') or emitter ('e') depletion capacitance, F
    pair = Darlington(q1, q2, area, r1, r2)     # a card in all but name: active() and saturated() take it

All voltages and currents are magnitudes: a PNP is computed as its NPN mirror. Terminal voltages include
RB (with its fall towards RBM), RC and RE. Transit times are not evaluated. A current the card
cannot carry raises ValueError. test_bjt.py checks active() and saturated() against ngspice.
"""
import math
import re

from scipy.optimize import least_squares

import _haslam  # noqa: F401
from haslam.parts.spicediode import Q_K,ZERO_C,number

DEFAULTS = dict([('is',1e-16),('bf',100),('nf',1),('br',1),('nr',1),('ise',0),('ne',1.5),('isc',0),('nc',2),('nk',.5),('rb',0),('rc',0),('re',0),
    ('eg',1.11),('xti',3),('xtb',0),('cje',0),('vje',.75),('mje',.33),('cjc',0),('vjc',.75),('mjc',.33),('tnom',27)])


def read(text):
    """The .model cards of the bipolar transistors in a model file, parameter names in lower case."""
    lines = [l for l in text.replace('\r','').split('\n') if l.strip() and not l.lstrip().startswith('*')]
    joined = []
    for l in lines:
        if l.lstrip().startswith('+') and joined:
            joined[-1] += ' '+l.lstrip()[1:]
        else:
            joined.append(l)
    out = {}
    for l in joined:
        m = re.match(r'\s*\.model\s+(\S+)\s+(npn|pnp)\b(.*)',l,re.I)
        if m:
            out[m[1]] = {**{k.lower():number(v) for k,v in re.findall(r'(\w+)\s*=\s*([^\s(){}]+)',m[3])},'type':m[2][0].upper()}
    return out


def _root(f,lo,hi,eps=1e-12):
    """Where the rising function f crosses zero: false position with bisection when it stalls."""
    a,b = f(lo),f(hi)
    if a>0 or b<0:
        raise ValueError(f'no crossing between {lo:g} and {hi:g}')
    for n in range(200):
        x = (lo+hi)/2 if n%3==2 or not math.isfinite(a+b) or a==b else lo-a*(hi-lo)/(b-a)
        y = f(x)
        if y==0:
            return x
        if y>0:
            hi,b = x,y
        else:
            lo,a = x,y
        if hi-lo<eps:
            break
    return (lo+hi)/2


def _first(f,lo,hi,step,eps=1e-12):
    """The first crossing above lo. Far above it a card's resistances carry currents no device reaches, and f turns back."""
    while lo<hi:
        if f(lo+step)>=0:
            return _root(f,lo,lo+step,eps)
        lo += step
    raise ValueError(f'no crossing below {hi:g}')


def _exp(x):
    return math.expm1(min(x,250))


def at(card,celsius):
    """The card's parameters moved to that temperature."""
    c = {**DEFAULTS,**card}
    t,tn = celsius+ZERO_C,c['tnom']+ZERO_C
    vt = t/Q_K
    grow = math.exp((t/tn-1)*c['eg']/vt)*(t/tn)**c['xti']
    beta = (t/tn)**c['xtb']
    return {**c,'vt':vt,'is':c['is']*grow,'bf':c['bf']*beta,'br':c['br']*beta,'ise':c['ise']*grow**(1/c['ne'])/beta,'isc':c['isc']*grow**(1/c['nc'])/beta}


def _inner(c,vbe,vbc):
    """(IC, IB) of the transistor inside its resistances."""
    f,r = c['is']*_exp(vbe/c['nf']/c['vt']),c['is']*_exp(vbc/c['nr']/c['vt'])
    leak = c['isc']*_exp(vbc/c['nc']/c['vt'])
    early = 1-(vbc/c['vaf'] if c.get('vaf') else 0)-(vbe/c['var'] if c.get('var') else 0)
    high = (f/c['ikf'] if c.get('ikf') else 0)+(r/c['ikr'] if c.get('ikr') else 0)
    qb = (1+max(1+4*high,0)**c['nk'])/2/max(early,1e-6)
    return (f-r)/qb-r/c['br']-leak,f/c['bf']+c['ise']*_exp(vbe/c['ne']/c['vt'])+r/c['br']+leak,qb


def _rb(c,ib,qb):
    rbm = c.get('rbm') or c['rb']
    if c.get('irb') and ib>0:
        x = ib/c['irb']
        z = (math.sqrt(1+144*x/math.pi**2)-1)/(24/math.pi**2*math.sqrt(x))
        return rbm+3*(c['rb']-rbm)*((math.tan(z)-z)/z/math.tan(z)**2 if z>1e-4 else 1/3)
    return rbm+(c['rb']-rbm)/qb


def _terminal(c,vbe,vbc):
    ic,ib,qb = _inner(c,vbe,vbc)
    return ic,ib,vbe+ib*_rb(c,ib,qb)+(ic+ib)*c['re'],vbe-vbc+ic*c['rc']+(ic+ib)*c['re']


def _vce(c,vbe,vce):
    """The operating point with that inner VBE and that terminal VCE."""
    return _terminal(c,vbe,_root(lambda v:vce-_terminal(c,vbe,v)[3],vbe-vce-1,vbe+.5))


def active(card,amps,vce,celsius=25):
    if isinstance(card,Darlington):
        return card.active(amps,vce,celsius)
    c = at(card,celsius)
    v = _first(lambda v:_log(_vce(c,v,vce)[0],amps),0,3.,.05)
    ic,ib,vbe,got = _vce(c,v,vce)
    _met(ic,amps,got,vce)
    return ib,vbe


def _met(ic,amps,got=0,vce=0):
    """Beyond what the resistances let through, currents are differences of huge numbers and a crossing is only rounding."""
    if not (abs(ic/amps-1)<1e-4 and abs(got-vce)<1e-4):
        raise ValueError(f'{amps:g} A is out of reach')


def _log(got,want):
    return math.log(max(got,1e-30)/want)


def saturated(card,amps,ratio,celsius=25):
    if isinstance(card,Darlington):
        return card.saturated(amps,ratio,celsius)
    c = at(card,celsius)
    def forced(vbe):
        def short(vbc):
            ic,ib,_ = _inner(c,vbe,vbc)
            return ib-ic/ratio
        if short(-1.)>0:                # gain below the ratio: too little current for this transistor to saturate at
            return 0.,0.,vbe,0.
        return _terminal(c,vbe,_root(short,-1.,vbe+.3))
    v = _first(lambda v:_log(forced(v)[0],amps),0,3.,.05)
    ic,_,vbe,vce = forced(v)
    _met(ic,amps)
    return vce,vbe


def junction(card,which,vr):
    c = {**DEFAULTS,**card}
    return c['cj'+which]*(1+vr/c['vj'+which])**-c['mj'+which]


class Darlington:
    """Two transistors with resistors from base to emitter: q1 drives q2, which is `area` times its card."""

    def __init__(self,q1,q2,area,r1,r2):
        self.q1,self.q2,self.area,self.r1,self.r2 = q1,q2,area,r1,r2

    def _solve(self,amps,vce,ratio,celsius):
        """(IB, VBE, VCE) at a total collector current, with either VCE or IC/IB given.

        Everything at the terminals is explicit in the inner junction voltages, so those are the unknowns."""
        a,b = at(self.q1,celsius),at(self.q2,celsius)
        def terminals(x):
            one,two = _terminal(a,x[0],x[1]),_terminal(b,x[2],x[3])
            return one,[two[0]*self.area,two[1]*self.area,two[2],two[3]]
        def miss(x):
            one,two = terminals(x)
            middle = one[0]+one[1]+one[2]/self.r1
            return [(one[3]+two[2]-two[3])/.1,(middle-two[1]-two[2]/self.r2)/(abs(middle)+two[1]+two[2]/self.r2+1e-15),(one[0]+two[0])/amps-1,
                (two[3]-vce)/.1 if ratio is None else (one[1]+one[2]/self.r1)*ratio/amps-1]
        v1,v2 = (c['nf']*c['vt']*math.log(amps/k/c['is']+1) for c,k in ((a,20),(b,self.area)))
        for off in ((vce,) if ratio is None else (.1,.5)):
            for up in (0,.05,.1,-.05):
                got = least_squares(miss,[v1+up,v1+up-max(off-v2,.1),v2+up,v2+up-(off if ratio is None else v2+off)],x_scale=.03,xtol=1e-14,ftol=1e-14,gtol=1e-14,max_nfev=400)
                if max(map(abs,got.fun))<1e-6:
                    one,two = terminals(got.x)
                    return float(one[1]+one[2]/self.r1),float(one[2]+two[2]),float(two[3])
        raise ValueError(f'{amps:g} A is out of reach')

    def active(self,amps,vce,celsius=25):
        return self._solve(amps,vce,None,celsius)[:2]

    def saturated(self,amps,ratio,celsius=25):
        _,vbe,vce = self._solve(amps,None,ratio,celsius)
        if vce>vbe:                     # the resistors take the base current
            raise ValueError(f'{amps:g} A at IC/IB {ratio:g} does not saturate the pair')
        return vce,vbe
