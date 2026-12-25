# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Forward voltage and junction capacitance of a vendor's SPICE diode model, by PSpice's equations.

    cards = read(text)                      # the .model D cards of a model file; parallel in a subcircuit
    forward(cards, amps, celsius)           # terminal voltage carrying that current
    capacitance(cards, volts_reverse)       # depletion capacitance, F, at nominal temperature

Evaluated here rather than in ngspice because ngspice 41 does not give the PSpice answer for several
published diode cards: it limits VJ to 2 V and M to 0.9 (cards fitted with VJ 6-10 V and M 1.4-1.7
lose their capacitance curve), applies IKF by another high-injection law, and ignores T_MEASURED
and T_ABS. For a card with none of these the two agree (test_switches.py). Breakdown is left out.
"""
import math
import re

Q_K = 11604.518         # q/k, K/V
ZERO_C = 273.15
UNITS = {'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'meg':1e6,'g':1e9,'t':1e12}
ALIAS = {'cj0':'cjo','t_measured':'tnom'}


def number(s):
    m = re.fullmatch(r'([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)(meg|[fpnumkgt])?[a-z]*',s.lower())
    return float(m[1])*UNITS.get(m[2],1)


def read(text):
    """{name: {parameter: value}} for every .model ... D card; a value in braces (a subcircuit
    parameter) is left out."""
    lines = [l for l in text.replace('\r','').split('\n') if l.strip() and not l.lstrip().startswith('*')]
    joined = []
    for l in lines:
        if l.lstrip().startswith('+') and joined:
            joined[-1] += ' '+l.lstrip()[1:]
        else:
            joined.append(l)
    out = {}
    for l in joined:
        m = re.match(r'\s*\.model\s+(\S+)\s+d\b(.*)',l,re.I)
        if m:
            pairs = re.findall(r'(\w+)\s*=\s*([^\s(){}]+)',m[2])
            out[m[1]] = {ALIAS.get(k.lower(),k.lower()):number(v) for k,v in pairs}
    return out


def _current(c,v,celsius):
    """Current of one junction at junction voltage v (series resistance apart)."""
    t,tn = celsius+ZERO_C,c.get('tnom',27)+ZERO_C
    vt = t/Q_K
    eg,xti = c.get('eg',1.11),c.get('xti',3)
    def saturation(i,n):
        return i*math.exp((t/tn-1)*eg/(n*vt))*(t/tn)**(xti/n)
    n,nr = c.get('n',1),c.get('nr',2)
    normal = saturation(c.get('is',1e-14),n)*math.expm1(min(v/(n*vt),600))
    if c.get('ikf',0)>0 and normal>0:
        normal *= math.sqrt(c['ikf']/(c['ikf']+normal))
    if not c.get('isr',0):
        return normal
    recombination = saturation(c['isr'],nr)*math.expm1(min(v/(nr*vt),600))
    return normal+recombination*((1-v/c.get('vj',1))**2+0.005)**(c.get('m',.5)/2)


def _branch(c,v,celsius):
    """Current of one card at terminal voltage v."""
    r = c.get('rs',0)*(1+c.get('trs1',0)*(celsius-c.get('tnom',27)))
    lo,hi = min(v,0),max(v,0)
    for _ in range(80):
        mid = (lo+hi)/2
        if mid+r*_current(c,mid,celsius)>v:
            hi = mid
        else:
            lo = mid
    return _current(c,(lo+hi)/2,celsius)


def current(cards,v,celsius=25):
    return sum(_branch(c,v,celsius) for c in cards.values() if c.get('is',1e-14)>0)


def forward(cards,amps,celsius=25):
    lo,hi = 0.,5.
    while current(cards,hi,celsius)<amps:
        lo,hi = hi,2*hi
    for _ in range(60):
        mid = (lo+hi)/2
        lo,hi = (lo,mid) if current(cards,mid,celsius)>amps else (mid,hi)
    return (lo+hi)/2


def capacitance(cards,vr):
    return sum(c.get('cjo',0)*(1+vr/c.get('vj',1))**-c.get('m',.5) for c in cards.values())


def ngspice_differs(cards):
    """What ngspice 41 changes or ignores in these cards, as phrases."""
    out = []
    for name,c in cards.items():
        if c.get('cjo') and c.get('vj',1)>2:
            out.append(f"limits VJ {c['vj']:g} V to 2 V")
        if c.get('cjo') and c.get('m',.5)>.9:
            out.append(f"limits M {c['m']:g} to 0.9")
        if c.get('ikf',0)>0:
            out.append('applies IKF by a different high-injection law')
    return list(dict.fromkeys(out))
