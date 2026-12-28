# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generic parts: the electrical values of a part of which only the class and a few facts are known (10 uH in a 4 x 4 mm body),
estimated from the full records as low, typical and high. Always an assumption, never a record.

    estimate('inductor','dcr_mohm',dict(inductance_uH=10,side_mm=4))     an Estimate, or a Refusal (false) that says why
    named('inductor','XAL4020-222MEC L_4x4mm')                           the record's own values when a text names its part number

How: every quantity follows a power law in the known facts, log y = b0 + sum b log x, fitted to the records of the class. Winding
resistance goes as inductance over area, saturation current as size over the root of the inductance; the records give the exponents.
What the law leaves over from record to record is read near the asked part: low and high are its weighted 5 % and 95 % points, typical its
weighted median. So the range is as wide as the records are there, and a bend the power law misses is taken up.

- One source is one vote, whatever number of values it has: the parts of a series share a core, a process and often a curve, and so do the
  series of several makers that print one table (`same_as` and `shared_as` in the records join them; a record without either stands for its
  own series).
- The votes fade smoothly with distance, exp(-d^2/2) of the distance to the source's nearest record, in the metric of the fit and in units
  of a bandwidth: WIDTH, or as much more as SERIES_MIN whole votes take. So a small step in a fact is a small step in the answer.
- A maker's parts lie above or below the law together. The law has a random part for the maker (_mixed); a part asked for is of a maker not seen,
  so its range holds the spread of the makers, estimated from as few as there are, on top of the residuals of the records within a maker.
- The quantiles are conformal: the unseen part counts as one more vote. With n votes the outermost one bounds a share 1/(n+1), so a
  5 % tail needs SERIES_MIN = 19; with fewer sources there is no range and the answer is a Refusal. As many must be left without the
  maker that has the most: where they are not (beads, bipolar transistors), the range cannot be tested on a maker it has not seen.
- No extrapolation in value or body (KEEP): a part outside the convex hull of the records' facts (in logarithms) is refused, though
  the records hold its value in other bodies and its body with other values. A rating, a height or the capacitance of a
  polarized capacitor beyond the records counts as the last one they hold beside the other facts, up to a factor HOLD (may_hold).
- Aluminium electrolytic cans are two populations (`general`): low-impedance series print an ESR or impedance at 100 kHz, general-purpose
  ones only a ripple current, from which their ESR follows by equal heating (_heating). Of a can whose series is not known the range
  covers both, and the typical value is their middle: the text does not say which, and this evens the odds.
- Two kinds of inductor and three of N-channel MOSFET are populations with laws of their own (`same`): a coil on a magnetic core or on none, and
  silicon, SiC or GaN. The records' own words tell them (core, semiconductor). Of a part whose text does not, the answer is the mixture, weighted
  by what boards hold at its value and size or its rating (populations), and Estimate.span says so with what would settle it.
- Which facts a law uses (LAWS) and which must be known is decided by leaving out whole sources and whole makers
  (tools/parts/generic_report.py).

A fact that no record or board states stays unknown: a Refusal is not a zero and not an infinity. An inductor without a saturation
current has an unknown one.
"""
from collections import Counter
from dataclasses import dataclass,replace
from functools import lru_cache
from math import exp, log, sqrt
from pathlib import Path
import re
from types import SimpleNamespace

import numpy as np

from . import library,packages,rowtable
from .board import diode_kind,plain,spelled_numbers

TAIL = .05                          # low and high are the 5 % and 95 % points, as in the evaluator's other class ranges
SERIES_MIN = round(1/TAIL)-1        # the fewest series whose outermost value can bound such a tail
WIDTH = .5                          # bandwidth of the weights: held-out scores are level from .25 to .7 and rise beyond (generic_report.py width)
NODES = (np.arange(16)+.5)/16          # shares at which the part of a maker not seen is taken, evenly
HOLD = 1.5                          # up to here 72-96 % of held-out ratings and heights beyond the records stay inside, then ever fewer (reach)


# ------------------------------------------------------------------ what a record says, by class
def _one(params,name):
    p = params.get(name,{})
    return next((float(p[n]) for n in ('typ','max','min') if p.get(n,0)>0),None)


def _of(p):
    """The record that stands for all that print this figure or curve (same_as, shared_as: docs, parts-library.md), None where none is named."""
    return (p or {}).get('shared_as') or (p or {}).get('same_as')


def _area(record):
    b = record['package'].get('body_mm')
    return b and b[0]*b[1]


def _at(curve,x):
    """The curve's value at x (log y), None outside it."""
    p = [q for q in (curve or {}).get('points',[]) if q[1]>0]
    if len(p)<2 or not p[0][0]<=x<=p[-1][0]:
        return None
    return exp(np.interp(x,[q[0] for q in p],[log(q[1]) for q in p]))


def maker(record):
    return re.split(r'[\s,(]',record['manufacturer'])[0].lower()


def series(record):
    """The product series a record belongs to: the first word of `family` with letters and digits, else its words before a comma,
    without the maker's name and remarks in brackets."""
    own = set(re.findall(r'\w+',record['manufacturer'].lower()))
    words = [w for w in re.split(r'[,;]',re.sub(r'\([^)]*\)?',' ',record.get('family') or record['mpn']).lower())[0].split() if w not in own]
    return next((w for w in words if re.search('[a-z]',w) and re.search(r'\d',w)),' '.join(words) or record['mpn'].lower())


MAGNETIC,COIL = 'magnetic core','no magnetic core'
MAGNETIC_RX = re.compile(r'ferrite|composite|powder|\biron\b|metal\b|alloy|resin|magnetic',re.I)
COIL_RX = re.compile(r'\bceramic\b|\bair[- ]?core|\bRF\b|thin[- ]film',re.I)


def core(record):
    """Whether an inductor's coil has a magnetic core: by the core its record names; else by the RF or ceramic chip its sheet calls it; else
    magnetic where it states a saturation current (nothing else saturates) or calls it a power inductor or choke. None where it says nothing
    (rows then asks the records whose numbers open alike). A magnetic core gives an inductance with far fewer turns, so the resistance of the
    two at one value and size is 50 times apart."""
    said = f"{record['summary']} {record.get('family') or ''}"
    if MAGNETIC_RX.search(said):
        return MAGNETIC
    if COIL_RX.search(said):
        return COIL
    if any(k.startswith(('isat','rated_current_saturation')) for k in record['params']) or re.search('power|choke',said,re.I):
        return MAGNETIC
    return None


def _inductor(r):
    p,b = r['params'],r['package'].get('body_mm')
    at = lambda key,crit,value: _one(p,key) if p.get(crit,{}).get('typ')==value else None      # ratings at one criterion only
    sat,rms = _one(p,'isat_30pct_A') or at('isat_A','isat_drop_pct',30),_one(p,'irms_40K_rise_A') or at('irms_A','irms_rise_K',40)
    yield dict(same=core(r),inductance_uH=_one(p,'inductance_uH'),side_mm=b and sqrt(b[0]*b[1]),height_mm=b and b[2],
               rated_A=min(sat,rms) if sat and rms else _one(p,'rated_current_A') if core(r)==COIL else None,
               dcr_mohm=_one(p,'dcr_mohm'),isat_A=sat,irms_A=rms,srf_MHz=_one(p,'srf_MHz'))


DIELECTRIC = re.compile(r'\b(C0G|COG|NP0|NPO|U2J|X[5678][PRSTL]|Y5V|Z5U)\b')
BIASES_V = (1,1.8,3.3,5,9,12,16,24)       # the bias curves are read here
LOSS_MIN = .01                          # a smaller loss than the curves resolve counts as this


CAN = re.compile(r'can (\d+(?:\.\d+)?) x (\d+(?:\.\d+)?)')
RIPPLE_AT_C = {'tantalum':85}              # the ambient at which most makers of a technology rate the ripple current, else 105 C


# Sheets of general-purpose aluminium electrolytics print no ESR and no impedance at 100 kHz. They are records too, by their ripple rating: makers
# rate the current that heats a can by the same few kelvin, so I^2 R at 100 kHz is a matter of the can (`_heating`, from the series that print
# both), and R follows from I. GENERAL marks them: a fact of the laws, e for such a series and 1 for one that prints its value (low impedance).
GENERAL = exp(1)


def _ripple(p,at):
    """(the ripple current at 100 kHz, A, the entry it comes from): the rating there, else that at 120 Hz times the sheet's factor for 100 kHz (or
    10 kHz, where that is its last)."""
    own,low = p.get(f'ripple_current_100kHz_{at}C_A',{}),p.get(f'ripple_current_120Hz_{at}C_A',{})
    if own:
        return _one({'x':own},'x'),own
    up = next((_one(p,k) for k in ('ripple_factor_100kHz_fraction','ripple_factor_10kHz_fraction') if k in p),None)
    return (_one({'x':low},'x')*up/(_one(p,'ripple_factor_120Hz_fraction') or 1),low) if low and up else (None,{})


def _heating(rows):
    """Fill in the ESR of the electrolytic cans that print a ripple current alone: I^2 R = b0 D^b1 H^b2 over those that print both, a series one vote."""
    can = [x for x in rows if x.get('general') and x.get('ripple_A') and x['area_mm2'] and x['height_mm']]
    both = [x for x in can if x['esr_100kHz_mohm']]
    if len(both)<3:
        return
    X = lambda q:np.array([[1,log(x['area_mm2'])/2,log(x['height_mm'])] for x in q])
    votes = Counter(x['series'] for x in both)
    w = np.sqrt([1/votes[x['series']] for x in both])
    b = np.linalg.lstsq(X(both)*w[:,None],w*np.log([x['ripple_A']**2*x['esr_100kHz_mohm'] for x in both]),rcond=None)[0]
    for x,p in zip(can,np.exp(X(can)@b)):
        if not x['esr_100kHz_mohm']:
            x.update(esr_100kHz_mohm=float(p)/x['ripple_A']**2,derived=True,of=dict(x['of'],esr_100kHz_mohm=x['of'].get('ripple_A')))


def _polar(r):
    p,b,kind = r['params'],r['package'].get('body_mm'),r['technology']
    can = CAN.search(r['package']['name'])               # nominal diameter and height, as footprints name them
    # many sheets of aluminium cans rate only the impedance at 100 kHz, which is not below the ESR and there nearly all of it
    esr = next((p[k] for k in ('esr_100kHz_mohm','impedance_100kHz_mohm') if k in p),{})
    amps,ripple = _ripple(p,RIPPLE_AT_C.get(kind,105)) if kind=='aluminium electrolytic' else (None,p.get(f'ripple_current_100kHz_{RIPPLE_AT_C.get(kind,105)}C_A',{}))
    yield dict(same=kind,capacitance_uF=_one(p,'capacitance_uF'),rated_V=_one(p,'rated_V'),area_mm2=float(can[1])**2 if can else _area(r),
               height_mm=float(can[2]) if can else b and b[2],smd='radial' not in r['package']['name'],
               esr_100kHz_mohm=_one({'x':esr},'x'),ripple_A=amps or _one({'x':ripple},'x'),
               general=(1. if esr else GENERAL) if kind=='aluminium electrolytic' else None,of=dict(esr_100kHz_mohm=_of(esr),ripple_A=_of(ripple)))


def _capacitor(r):
    return _polar(r) if r.get('technology') else _ceramic(r)


def _ceramic(r):
    p,c = r['params'],r.get('curves',{})
    kind = DIELECTRIC.search(f"{r.get('family')} {r.get('summary')}")
    if not kind:
        return
    rated,esr = _one(p,'rated_V'),c.get('esr_vs_frequency')
    row = dict(same='class 1' if kind[1] in ('C0G','COG','NP0','NPO','U2J') else 'class 2',capacitance_uF=_one(p,'capacitance_uF'),rated_V=rated,
               area_mm2=_area(r),esl_nH=_one(p,'esl_nH'),esr_mohm=esr and min(q[1] for q in esr['points'])*(1 if 'mohm' in esr['y'] else 1e3),
               of=dict(esr_mohm=_of(esr),esl_nH=_of(c.get('impedance_vs_frequency')) or _of(esr),loss_ratio=_of(c.get('capacitance_vs_dc_bias'))))
    # a maker's line of one dielectric, size and voltage is one source
    row['series'] = f"{kind[1]} {r['package']['name'][:4]} {rated:g} V"
    yield row
    bias = c.get('capacitance_vs_dc_bias')
    if row['same']=='class 2' and bias and bias['points'][0][0]<=.5:
        for v in BIASES_V:
            left = v<=rated and _at(bias,v)
            if left:
                yield dict(row,esl_nH=None,esr_mohm=None,bias_V=v,loss_ratio=max(bias['points'][0][1]/left-1,LOSS_MIN))


def _bead(r):
    p = r['params']
    yield dict(impedance_ohm=_one(p,'impedance_100MHz_ohm'),area_mm2=_area(r),rated_A=_one(p,'rated_current_A'),dcr_mohm=_one(p,'dcr_mohm'))


def _diode(r):
    p,cj = r['params'],r.get('curves',{}).get('cj_vs_vr')
    signal = re.search(r'switching|signal',r['summary'],re.I) and not re.search('rectifier',r['summary'],re.I)
    yield dict(same=(kind := diode_kind(r)),signal=None if kind!='PN' else SIGNAL if signal else 1.,vrrm_V=_one(p,'vrrm_V'),if_avg_A=_one(p,'if_avg_A'),area_mm2=_area(r),vf_V=_one(p,'vf_V'),
               cj_5V_pF=_at(cj,5),of=dict(cj_5V_pF=_of(cj)))


# Switching diodes (0.2 A) and rectifiers of one package are two populations, a factor 20 apart in capacitance; a text of a PN diode says which.
SIGNAL = exp(1)


def _zener(r):
    p = r['params']
    yield dict(vz_V=_one(p,'vz_V'),pd_W=_one(p,'pd_W'),area_mm2=_area(r),**{q:_one(p,q) for q in ('zz_ohm','cj_pF')})


SILICON = re.compile(r'(?<![a-z])silicon(?![a-z]| carbide)',re.I)
SEMICONDUCTORS = {'SiC':re.compile(r'silicon carbide|(?<![a-z])SiC(?![a-z])',re.I),'GaN':re.compile(r'gallium nitride|(?<![a-z])e?GaN(?![a-z])',re.I)}


def stated_semiconductor(text):
    """'SiC', 'GaN' or 'silicon' as a board's text says it last (the facts' word stands behind the board's own), or None."""
    said = [(m.start(),k) for k,rx in (*SEMICONDUCTORS.items(),('silicon',SILICON)) for m in rx.finditer(text)]
    return max(said)[1] if said else None


def semiconductor(text):
    """SiC or GaN where a text names it (a cascode by its high-voltage switch), else None: makers name these, and leave silicon unsaid."""
    return next((k for k,rx in SEMICONDUCTORS.items() if rx.search(text)),None)


def _mosfet(r):
    p = r['params']
    of = semiconductor(f"{r['summary']} {r.get('family') or ''}")
    yield dict(same=f"{r['polarity']}-channel"+(f" {of or 'silicon'}" if r['polarity']=='N' or of else ''),series=r['mpn'].lower(),vds_max_V=_one(p,'vds_max_V'),id_A=_one(p,'id_A'),area_mm2=_area(r),
               rds_on_mohm=_one(p,'rds_on_mohm'),coss_pF=_one(p,'coss_pF'))


def _protection(r):
    p = r['params']
    two = any(e[0]=='bidirectional' for e in r['topology']['elements'])
    yield dict(same='bidirectional' if two else 'unidirectional',vrwm_V=_one(p,'vrwm_V'),cj_pF=_one(p,'cj_pF'),vclamp_V=_one(p,'vclamp_V'))


READ = {'inductor':_inductor,'capacitor':_capacitor,'ferrite_bead':_bead,'diode':_diode,'zener':_zener,'mosfet':_mosfet,'protection':_protection}

# class -> {quantity: (facts its law uses where they are known, the first to be left out last; the sets of facts of which one must be known)}
LAWS = {
    'inductor': {'dcr_mohm':(('inductance_uH','side_mm','height_mm','rated_A'),(('inductance_uH',),)),
                 **{q:(('inductance_uH','side_mm','height_mm'),(('inductance_uH',),)) for q in ('isat_A','irms_A','srf_MHz')}},
    'capacitor': {'esr_mohm':(('capacitance_uF','area_mm2','rated_V'),(('capacitance_uF','area_mm2'),)),
                  'esl_nH':(('area_mm2','capacitance_uF','rated_V'),(('area_mm2','capacitance_uF'),)),
                  'loss_ratio':(('capacitance_uF','area_mm2','bias_V','rated_V'),(('capacitance_uF','area_mm2','bias_V'),)),
                  'esr_100kHz_mohm':(('area_mm2','height_mm','capacitance_uF','rated_V','general'),(('area_mm2','capacitance_uF'),('capacitance_uF','rated_V'))),
                  'ripple_A':(('area_mm2','height_mm','capacitance_uF','rated_V','general'),(('area_mm2','capacitance_uF'),('capacitance_uF','rated_V')))},
    'ferrite_bead': {'dcr_mohm':(('impedance_ohm','area_mm2','rated_A'),(('impedance_ohm','area_mm2'),('impedance_ohm','rated_A')))},
    'diode': {'cj_5V_pF':(('if_avg_A','vrrm_V','area_mm2','signal'),(('if_avg_A',),('area_mm2',))),
              'vf_V':(('vrrm_V','if_avg_A','area_mm2','signal'),(('vrrm_V',),('if_avg_A','area_mm2')))},
    'mosfet': {'rds_on_mohm':(('id_A','vds_max_V','area_mm2'),(('id_A',),('vds_max_V','area_mm2'))),
               'coss_pF':(('rds_on_mohm','id_A','vds_max_V','area_mm2'),(('rds_on_mohm',),('id_A',),('area_mm2',)))},
    'zener': {'zz_ohm':(('vz_V','pd_W','area_mm2'),(('vz_V',),)),'cj_pF':(('vz_V','pd_W','area_mm2'),(('vz_V','area_mm2'),('vz_V','pd_W')))},
    'protection': {'vclamp_V':(('vrwm_V','cj_pF'),(('vrwm_V',),))},       # arrays for fast lines spread more, to both sides
}

MARKS = ('general','signal')         # facts that name a population: 1 or e
KEEP = ('inductance_uH','capacitance_uF','side_mm','area_mm2','bias_V','vz_V','vrwm_V','general','signal')   # a part of this value or body the records do not hold is refused

# exponents that physics gives, for a law in just these facts; the records then give only what it leaves over. For one core shape scaled
# by its side a: L ~ N^2 a and R ~ N^2/a, so R ~ L/a^2; the current of a fixed heating I^2 R R_th with R_th ~ a^-0.577 (the size fit of
# haslam.excite.loads.RTH_P). Fitted exponents were no better on held-out series, and worse for bodies of 2-5 mm and above 8 mm.
FORMS = {('dcr_mohm','inductance_uH','side_mm'):(1,-2),('irms_A','inductance_uH','side_mm'):(-.5,1+.577/2)}


@lru_cache(maxsize=16)
def _table(kind,root):
    return rowtable.read(kind,root)


@lru_cache(maxsize=16)
def rows(kind,root=library.ROOT):
    """What the records of a class say, one dict a record (one a bias voltage besides, for a ceramic capacitor): from the generated table where it
    is that of today's records (haslam.parts.rowtable), else from them."""
    table = _table(kind,root)
    return table[0] if table else read_rows(kind,root)


def read_rows(kind,root=library.ROOT):
    """`rows`, read from the records."""
    out = []
    for path in sorted((Path(root)/kind).glob('*.json')):
        r = library.load(path)
        for x in READ[kind](r):
            of = {q:_of(r['params'].get(q)) for q in x}|x.get('of',{})
            out.append(dict(x,of=of,mpn=r['mpn'],maker=maker(r),series=f"{maker(r)} {x.get('series') or series(r)}",
                            package=plain(re.split(r'[ ,(]',r['package']['name'])[0])))
    if kind=='capacitor':
        _heating(out)
    if kind=='inductor':
        for x in out:
            if not x['same'] and len(alike := {y['same'] for y in out if y['same'] and _letters(y['mpn'],2)==_letters(x['mpn'],2)}) == 1 and _letters(x['mpn'],2):
                x['same'] = next(iter(alike))
    return out


# ------------------------------------------------------------------ the law and its spread
def _ids(names):
    seen = list(dict.fromkeys(names))
    at = {n:i for i,n in enumerate(seen)}
    return np.array([at[n] for n in names],int),seen


def _sources(series,evidence):
    """The independent sources among some records: their series, those that print one figure joined (union of what shares an evidence)."""
    parent = {}

    def root(a):
        while parent.setdefault(a,a)!=a:
            parent[a] = a = parent[parent[a]]
        return a
    for s,e in zip(series,evidence):
        parent[root(('series',s))] = root(('evidence',e))
    first = {}
    return [first.setdefault(root(('series',s)),s) for s in series]


def quantile(values,weights,q,ascending=False):
    """Conformal quantile of weighted values: the unseen part has the weight of one source at distance 0 and lies beyond the end. It is the mean
    over the whole vote about the share q (at the outermost vote, that vote), so it moves smoothly with the weights and a gap between two
    values is no step. Infinite where the votes are too few to bound such a tail."""
    if q>.5:
        return -quantile(-values[::-1],weights[::-1],1-q,ascending)
    order = slice(None) if ascending else np.argsort(values,kind='stable')
    v,w = values[order],weights[order]
    c = np.cumsum(w)
    end = min(c[-1]/2+.5,c[-1]) if q==.5 else (c[-1]+1)*q
    if end<1-1e-6 and q<.5:
        return -np.inf
    if q<.5:
        end += min(.5,max(end-1,0))
    part = np.clip(np.minimum(c,end)-np.maximum(c-w,end-1),0,None)
    return float(part@v/part.sum())


def _points(v,w):
    """[typical, low, high] of weighted values."""
    order = np.argsort(v)
    return [quantile(v[order],w[order],q,True) for q in (.5,TAIL,1-TAIL)]


def may_hold(fact,same):
    """Whether a fact beyond the records may count as the last one they hold: a rating, a height, and the capacitance of a polarized capacitor,
    whose sheets end at the largest value of a can (90-100 % inside up to HOLD, generic_report.py reach)."""
    return fact not in KEEP or fact=='capacitance_uF' and (same or '').startswith(('aluminium','tantalum'))


def _mixed(X,y,w,m,sources,makers,form=None):
    """Least squares with a part for the maker: y = X b + maker[m] + rest, the parts random with a variance `ratio` times that between the sources of
    one maker, s2 (restricted maximum likelihood); records weigh w, a source one vote. form: exponents given, only the level is fitted.
    `new` tells what a maker not among them adds."""
    k = X.shape[1] if not form else 1
    fixed = np.array([0,*form]) if form else np.zeros(k)
    y = y-X@fixed
    X = X[:,:k]
    n,c,d = np.bincount(m,w,makers),np.zeros((makers,k)),np.bincount(m,w*y,makers)
    np.add.at(c,m,X*w[:,None])
    A,B,yy,free = (X*w[:,None]).T@X,(X*w[:,None]).T@y,w@y**2,max(sources-k,1)

    def solve(ratio):
        g = ratio/(1+ratio*n)
        M,v = A-(c*g[:,None]).T@c,B-c.T@(g*d)
        inv = np.linalg.pinv(M,hermitian=True)
        b,ev = inv@v,np.linalg.eigvalsh(M)
        left = max(yy-g@d**2-b@v,1e-12)
        return b,inv,left/free,free*log(left)+np.log1p(ratio*n).sum()+np.log(ev[ev>ev.max()*1e-9]).sum()
    from scipy.optimize import minimize_scalar          # (half a second to import: only who estimates pays)
    ratio = exp(minimize_scalar(lambda t:solve(exp(t))[3],bounds=(-8,5),method='bounded').x)
    ratio = ratio if solve(ratio)[3]<solve(0.)[3] else 0.
    b,inv,s2,_ = solve(ratio)
    maker = ratio*(d-c@b)/(1+ratio*n)

    def new(x):
        """(standard deviation, degrees of freedom) of what a maker not seen and the error of the law add at the facts x: a t distribution, by
        Satterthwaite's rule."""
        a,v = ratio*s2,s2*x[:k]@inv@x[:k]
        return sqrt(a+v),(a+v)**2/(a*a/max((n>0).sum()-1,1)+v*v/free)
    return dict(b=fixed+np.r_[b,np.zeros(len(fixed)-k)],maker=maker,rest=y-X@b-maker[m],ratio=ratio,s2=s2,new=new)


class Law:
    """log quantity = b0 + sum b log fact over the records that hold them all. One vote a source: a series, or several that share a table."""

    def __init__(self,records,quantity,facts):
        self.quantity,self.facts = quantity,tuple(facts)
        self.form = FORMS.get((quantity,*self.facts))
        self.rows = [r for r in records if r.get(quantity) and all(r.get(f) for f in facts)]
        evidence = [(r.get('of') or {}).get(quantity) or r['mpn'] for r in self.rows]
        self.s,self.series = _ids(_sources([r['series'] for r in self.rows],evidence))
        self.m,self.makers = _ids([r['maker'] for r in self.rows])
        if not self.rows:
            return
        self.y = np.log([r[quantity] for r in self.rows])
        self.X = self.design(self.rows)
        # one figure is one piece of evidence whatever number of records prints it, and one source is one vote whatever its pieces
        e,_ = _ids(evidence)
        pieces = np.array([len(set(e[self.s==s])) for s in range(len(self.series))])
        self.w = 1/np.bincount(e)[e]/pieces[self.s]
        self.of = np.zeros((len(self.makers),len(self.series)),bool)                 # the sources a maker has part in
        self.of[self.m,self.s] = True
        k = self.X.shape[1]
        self.A,self.B = np.zeros((len(self.series),k,k)),np.zeros((len(self.series),k))
        wX = self.X*self.w[:,None]
        np.add.at(self.A,self.s,wX[:,:,None]*self.X[:,None,:])
        np.add.at(self.B,self.s,wX*self.y[:,None])
        self.free = np.array([False,*(may_hold(f,self.rows[0].get('same')) for f in self.facts)])

    def design(self,records):
        return np.array([[1,*(log(r[f]) for f in self.facts)] for r in records])

    def fit(self,out=None):
        """The law without the group `out` = ('series' or 'maker', index), which is then in nothing of it: what _mixed gives, and of the
        records kept the facts X, sources s, weights w, numbers `order`, the metric of the distances and the hull."""
        have = np.ones(len(self.series),bool)
        if out:
            have = ~self.of[out[1]] if out[0]=='maker' else np.arange(len(have))!=out[1]
        keep = have[self.s]
        order = np.flatnonzero(keep)[np.argsort(self.s[keep],kind='stable')]
        X,s,m,w = self.X[order],np.unique(self.s[order],return_inverse=True)[1],self.m[order],self.w[order]
        got = _mixed(X,self.y[order],w,m,have.sum(),len(self.makers),self.form)
        first = np.flatnonzero(np.r_[True,s[1:]!=s[:-1]])
        return SimpleNamespace(**got,X=X,s=s,first=first,w=w,names=np.flatnonzero(have),order=order,
                               metric=np.linalg.pinv(self.A[have].sum(0),hermitian=True)*have.sum(),corners=self.corners(X))

    @staticmethod
    def corners(X):
        """The records that span the hull of all (every one where they lie in a plane)."""
        from scipy.spatial import ConvexHull,QhullError
        X = np.unique(X.round(6),axis=0)
        try:
            return X[ConvexHull(X[:,1:]).vertices] if X.shape[1]>2 else X[[np.argmin(X[:,-1]),np.argmax(X[:,-1])]]
        except QhullError:
            return X

    def place(self,x,fitted,hold=None):
        """The facts x where they lie in the convex hull of the records' facts. Where only a fact that may be held (may_hold) takes them out of it,
        the nearest one that the records hold beside the others, up to a factor HOLD away; None where they hold none."""
        from scipy.optimize import nnls
        A = fitted.corners
        for stiff in (1.,1e-3) if self.free.any() else (1.,):
            scale = np.where(self.free,stiff,1.)
            share,off = nnls((A*scale).T,x*scale)
            at = share@A
            if np.abs(at-x)[~self.free].max()<2e-3 and (stiff<1 or off<2e-3):
                at = x if stiff==1. else np.where(self.free,at,x)
                return at if np.abs(at-x).max()<=log(hold or HOLD) else None
        return None

    @staticmethod
    def weights(x,fitted,width=None):
        """(weight of each source, of each record) at the facts x: exp(-d^2/2) of the distance d to the source's nearest record in units of
        the bandwidth, which is WIDTH or as much more as SERIES_MIN whole votes take."""
        d = fitted.X-x
        far = np.einsum('ij,jk,ik->i',d,fitted.metric,d)
        near = np.minimum.reduceat(far,fitted.first)
        width = WIDTH if width is None else width
        votes = lambda h:np.exp(-near/(2*h*h)).sum()
        if votes(width)<SERIES_MIN:
            a,b = width,width
            while votes(b)<SERIES_MIN and b<1e4:
                a,b = b,2*b
            for _ in range(40):
                h = sqrt(a*b)
                a,b = (h,b) if votes(h)<SERIES_MIN else (a,h)
            width = b
        K = np.exp(-(far-near[fitted.s])/(2*width*width))*fitted.w
        W = np.exp(-near/(2*width*width))
        return W,K*(W/np.add.reduceat(K,fitted.first))[fitted.s]

    def spread(self,x,fitted,width=None):
        """(log values, weights) of the parts that could be meant at the facts x, a maker not seen included; the weights sum to the votes."""
        w = self.weights(x,fitted,width)[1]
        near = w>w.max()*1e-5
        sd,free = fitted.new(x)
        from scipy.special import stdtrit          # (scipy costs more to import than this package: only who estimates pays)
        v = (fitted.rest[near][:,None]+sd*stdtrit(free,NODES)).ravel()
        return x@fitted.b+v,np.repeat(w[near]*(w.sum()/w[near].sum()/len(NODES)),len(NODES))

    def range(self,X,fitted,width=None):
        """log [typical, low, high] a row of facts."""
        return np.array([_points(*self.spread(x,fitted,width)) for x in X])

    def populations(self):
        """The `general` of the electrolytic cans the law is fitted to."""
        return {r['general'] for r in self.rows}

    def either(self,x,fitted):
        """(log [typical, low, high], where the facts were placed, weights of the sources) of an electrolytic can whose series is not known to be of low
        impedance or general purpose: the range holds the ranges of both, the typical value lies in their middle (the median of an even mixture).
        Where one population's records end before this part it counts at their end; where they hold no such body, as the other's moved by the law's
        own factor between them."""
        k = self.facts.index('general')+1
        X = [np.where(np.arange(len(x))==k,g,x) for g in (0.,log(GENERAL))]
        if not any(self.place(x,fitted) is not None for x in X):
            return None
        at = [self.place(x,fitted,np.inf) for x in X]
        out = [None if a is None else (self.range([a],fitted)[0],a,self.weights(a,fitted)[0]) for a in at]
        for i,sign in ((0,-1),(1,1)):
            if out[i] is None:
                out[i] = (out[1-i][0]+sign*fitted.b[k]*log(GENERAL),*out[1-i][1:])
        (a,at,u),(b,_,v) = out
        return np.array([(a[0]+b[0])/2,min(a[1],b[1]),max(a[2],b[2])]),at,(u+v)/2

    def refusal(self):
        """Why these records give no range, or None."""
        n = len(self.series)
        if len(self.makers)<2:
            return f"{n} independent series of {len(self.makers)} maker{'s'*(len(self.makers)!=1)}: how makers differ cannot be told"
        if n<SERIES_MIN:
            return f'{n} independent series; a {TAIL:.0%} tail needs {SERIES_MIN}'
        most = int(np.argmax(self.of.sum(1)))
        if n-self.of[most].sum()<SERIES_MIN:
            return (f'{self.of[most].sum()} of {n} independent series are {self.makers[most]}; without them no {TAIL:.0%} tail is left to test '
                    'the range on another maker')
        return None


# ------------------------------------------------------------------ answers
@dataclass(frozen=True)
class Estimate:
    kind: str
    quantity: str
    typ: float
    low: float
    high: float
    facts: tuple            # ((fact, value), ...) used
    near: tuple             # ((maker, votes), ...) of the weighted sources, the heaviest first
    of: int                 # independent sources the law is fitted to
    records: int            # and records
    held: tuple = ()        # ((fact, value), ...) as the part has them, where the records end before
    general: bool|None = None   # electrolytic cans: of the general-purpose series, of the low-impedance ones, or (None) of either
    kinds: tuple = ()           # ((population, share), ...) it covers, where the class has several (populations)
    span: str = ''              # that in words: which, on what evidence, and what would settle it

    @property
    def votes(self):
        return sum(n for _,n in self.near)

    @property
    def basis(self):
        """What it rests on, for an assumption's text."""
        held = dict(self.held)
        said = ' and '.join(f'{k} {v:.3g}'+(f' (for {held[k]:.3g}, beyond the records)' if k in held else '') for k,v in self.facts)
        return f"generic {self.kind}, no record of this part: from {said} by {self.records} records of {self.of} series, {self.nearby}{self.population}"

    @property
    def population(self):
        """Which population it speaks for, in words ('' where the class is one)."""
        if 'aluminium electrolytic' not in self.kind:
            return self.span
        return {None:'; low-impedance or general-purpose series unknown: the range covers both',True:'; for general-purpose series',
                False:'; for low-impedance series'}[self.general]

    @property
    def nearby(self):
        shown = [(m,round(n)) for m,n in self.near[:4] if n>=.5]
        return f"{self.votes:.0f} near ({', '.join(f'{m} {n}' for m,n in shown)}"+(f', {len(self.near)-len(shown)} more)' if len(self.near)>len(shown) else ')')


@dataclass(frozen=True)
class Refusal:
    reason: str

    def __bool__(self):
        return False


@lru_cache(maxsize=256)
def _law(kind,same,quantity,facts,root):
    law = Law([r for r in rows(kind,root) if r.get('same')==same],quantity,facts)
    why = law.refusal()
    return law,why,None if why else law.fit()


# ------------------------------------------------------------------ the populations a text leaves open
# What the numbered parts of 14,597 boards are, a board one vote. Inductors: 357 boards, 72 with a coil without a magnetic core; its share by a
# logistic regression on log inductance (uH) and log side (mm), or on inductance alone, with Jeffreys' prior; on boards left out a share said to be
# below 1 %, 1-20 %, 20-90 % and above 90 % was 0, 0, 71 and 99 %. N-channel MOSFETs: 1,093 boards with one rated up to 100 V, one of them GaN;
# in all 1,101, with 4 GaN and 1 SiC. Above 100 V only 8 have one, too few for a share.
COIL_SHARE = {True:(-2.68,-1.88,-4.29),False:(-4.98,-2.83)}      # with the side known: constant, log uH, log mm; without: constant, log uH
COIL_BOARDS = 357
FET_BOARDS = {True:dict(silicon=1092,GaN=1,SiC=0),False:dict(silicon=1096,GaN=4,SiC=1)}          # rated up to FET_KNOWN_V; of an unstated rating
FET_KNOWN_V = 100
SAID = {MAGNETIC:'a magnetic core',COIL:'no magnetic core (RF and air coils)','N-channel silicon':'silicon','N-channel GaN':'GaN','N-channel SiC':'SiC'}
SETTLES = {'inductor':"its part number, or `air core` or `ferrite` in its value, settles it",'mosfet':"its part number, or `silicon`, `SiC` or `GaN` in its value, settles it"}
KINDS = {'inductor':(MAGNETIC,COIL),'mosfet':('silicon','SiC','GaN')}        # as a board's facts name them (parts.<ref>.technology)


# A GaN transistor needs its rated voltage as well, and for Coss its current or on-resistance: its package or its current alone does not tell a 100 V
# part from a 650 V one, and the class range then does better (tools/parts/generic_report.py qualify; docs/topics/data/generic-parts.md). Of a part whose text
# leaves the semiconductor open GaN stays one of the possible ones: without it the range would claim to know that it is none.
NEEDS = {'N-channel GaN':{'rds_on_mohm':(('id_A','vds_max_V'),('vds_max_V','area_mm2')),'coss_pF':(('rds_on_mohm','vds_max_V'),('id_A','vds_max_V'))}}


def needs(kind,quantity,same=None):
    """The sets of facts of which one must be known for an estimate of a part that is told to be of `same`."""
    return NEEDS.get(same,{}).get(quantity) or LAWS[kind][quantity][1]


def populations(kind,known,same=None):
    """(((population, share), ...) the commonest first, the evidence for the shares or '') of a part whose kind is open: an inductor whose core, or an
    N-channel MOSFET whose semiconductor is not told. None for any other. A share smaller than one board of the evidence is none.
    known['coil_odds']: what the words of a board's text do to the odds of a coil without a magnetic core (coil_odds)."""
    if kind=='inductor' and same is None and known.get('inductance_uH'):
        side = known.get('side_mm')
        b = COIL_SHARE[bool(side)]
        coil = 1/(1+exp(-b[0]-b[1]*log(known['inductance_uH'])-(b[2]*log(side) if side else 0))/(known.get('coil_odds') or 1))
        shares,boards = {MAGNETIC:1-coil,COIL:coil},COIL_BOARDS
    elif kind=='mosfet' and same=='N-channel':
        volts = known.get('vds_max_V')
        if volts and volts>FET_KNOWN_V:
            return tuple((f'N-channel {k}',1/3) for k in ('silicon','SiC','GaN')),''
        shares = FET_BOARDS[bool(volts)]
        boards = sum(shares.values())
        shares = {f'N-channel {k}':n/boards for k,n in shares.items()}
    else:
        return None
    shares = {k:v for k,v in shares.items() if v>1/boards}
    return (tuple(sorted(((k,v/sum(shares.values())) for k,v in shares.items()),key=lambda x:-x[1])),
            f"by the numbered {'inductors' if kind=='inductor' else 'N-MOSFETs'} of {boards:,} boards"+' and the words of its text'*(known.get('coil_odds',1)!=1))


def worth_asking(kind,known,same=None):
    """Whether to ask which population a part is of: a second one holds more than a range leaves out, or nothing tells how many it holds."""
    open_ = populations(kind,known,same)
    return bool(open_ and len(open_[0])>1 and (not open_[1] or open_[0][1][1]>TAIL))


def covers(shares,evidence,silent):
    """Whether an answer may leave out the populations that give none (`silent`): where the shares are known, up to the tail of a range; where they are
    not, a part no record is like is not expected."""
    left = sum(v for k,v in shares if k in silent)
    return left<1-1e-9 and (left<=TAIL or not evidence)


def _spanned(kind,quantity,shares,evidence,silent):
    """The words for Estimate.span."""
    share = lambda v:f"{v:.0%}".replace('%',' %') if .005<=v<=.995 else 'under 1 %' if v<.5 else 'over 99 %'
    if not evidence:
        said = [SAID[k] for k,_ in shares if k not in silent]
        out = f"; {', '.join(SAID[k] for k,_ in shares)} not stated, and boards do not tell which is common here: the range covers {' and '.join(said)} at even odds"
        return out+(f" (no comparable record of {' or '.join(SAID[k] for k,_ in shares if k in silent)})" if silent else '')+f'; {SETTLES[kind]}'
    if len(shares)==1:
        return f"; {SAID[shares[0][0]]} taken, {evidence}"
    out = f"; which kind is not stated: {', '.join(f'{SAID[k]} {share(v)}' for k,v in shares)} {evidence}; "
    if quantity=='isat_A':
        return out+f"the range is that of a magnetic core, without one nothing saturates; {SETTLES[kind]}"
    return out+('the range covers '+(' and '.join(SAID[k] for k,_ in shares) if not silent else
                                     ' and '.join(SAID[k] for k,_ in shares if k not in silent)+' only, no comparable record is of the other'))+f'; {SETTLES[kind]}'


def estimate(kind,quantity,known,same=None,root=library.ROOT):
    """The Estimate of a quantity, or a Refusal. known: {fact: value}, None where unknown; same: the kind of part within the class
    ('class 2', 'Schottky', 'aluminium polymer'), which only records of that kind answer for. An inductor without one, or an 'N-channel' MOSFET,
    is the mixture of its populations. A rating or a height beyond what the records hold beside this value and body counts as the last one they do
    (Estimate.held); a value or body beyond them (KEEP) is refused."""
    if known.get(quantity):
        return Refusal(f'{quantity} is stated')
    open_ = populations(kind,known,same)
    if not open_:
        got = _estimate(kind,quantity,known,same,root,needs(kind,quantity,same))
        return got if isinstance(got,Refusal) else replace(got[0],span=f'; {SAID[same]} by its text') if same in SAID else got[0]
    shares,evidence = open_
    got = {k:_estimate(kind,quantity,known,k,root) for k,_ in shares}
    silent = [k for k,e in got.items() if isinstance(e,Refusal)]
    whole = [k for k in silent if not (quantity=='isat_A' and k==COIL)]                # (without a magnetic core nothing saturates: no gap)
    if len(silent)==len(shares) or not covers(shares,evidence,whole):
        return next(got[k] for k,_ in shares if k in (whole or silent))
    there = [(k,v) for k,v in shares if k not in silent]
    total = sum(v for _,v in there)
    there = [(k,v/total) for k,v in there]
    first = got[there[0][0]][0]
    if len(there)>1:
        parts = [(v,*got[k][1]()) for k,v in there]
        votes = sum(v*w.sum() for v,_,w in parts)
        y = _points(np.concatenate([x for _,x,_ in parts]),np.concatenate([w*(v*votes/w.sum()) for v,_,w in parts]))
        near = Counter()
        for k,v in there:
            for maker_,n in got[k][0].near:
                near[maker_] += v*n
        first = replace(first,**dict(zip(('typ','low','high'),(float(exp(v)) for v in y))),near=tuple(near.most_common()),
                        of=sum(got[k][0].of for k,_ in there),records=sum(got[k][0].records for k,_ in there))
    return replace(first,kinds=tuple(there),span=_spanned(kind,quantity,shares,evidence,silent))


def _estimate(kind,quantity,known,same,root,needed=()):
    """(the Estimate from the records of one kind, a function that gives its Law.spread), or a Refusal."""
    if quantity=='isat_A' and same==COIL:
        return Refusal('isat_A: a coil without a magnetic core does not saturate')
    usable,needed = LAWS[kind][quantity][0],needed or LAWS[kind][quantity][1]
    split = same=='aluminium electrolytic' and 'general' in usable            # the two populations of electrolytic cans
    facts = tuple(f for f in usable if (known.get(f) or 0)>0 or split and f=='general')
    if not any(set(n)<=set(facts) for n in needed):
        return Refusal(f"{quantity} needs {' or '.join(' and '.join(n) for n in needed)}")
    law,why,fitted = _law(kind,same,quantity,facts,root)
    what = kind if kind=='inductor' else ' '.join(filter(None,(same if same not in SAID else 'N-channel',kind.replace('_',' '))))
    if known.get('signal'):
        what = f"{same} {'switching diode' if known['signal']>1 else 'rectifier'}"
    if why:
        return Refusal(f'{quantity} of {what}: {why}')
    either = split and not known.get('general')
    if either and len(alone := law.populations())==1:                      # the records hold one population: the answer is that one's, and says so
        known,either = dict(known,general=next(iter(alone))),False
    x = law.design([dict(known,general=1.) if either else known])[0]
    if either:
        got = law.either(x,fitted)
    else:
        at = law.place(x,fitted)
        got = at if at is None else (law.range([at],fitted)[0],at,law.weights(at,fitted)[0])
    if got is None:
        return Refusal(f"{quantity} of {what} with {', '.join(f'{f} {known[f]:.3g}' for f in facts if known.get(f))}: outside what the records cover")
    y,at,shares = got
    votes = Counter()
    for k,v in zip(fitted.names,shares):
        votes[law.series[k].split()[0]] += float(v)
    held = tuple((f,known[f]) for f,a,b in zip(facts,x[1:],at[1:]) if f not in MARKS and abs(a-b)>.01)
    return (Estimate(what,quantity,*(float(v) for v in np.exp(y)),
                     tuple((f,float(exp(a)) if f in dict(held) else known[f]) for f,a in zip(facts,at[1:]) if f not in MARKS),
                     tuple(votes.most_common()),len(law.series),len({r['mpn'] for r in law.rows}),held,known['general']>1 if split and not either else None),
            None if either else lambda:law.spread(at,fitted))


@lru_cache(maxsize=1024)
def _loss_table(known,same,root):
    """The estimates at the BIASES_V the records answer for: (voltages, [typical, low, high] none falling as the bias rises, the law's
    exponent of the bias, estimates); None without."""
    got = [(v,estimate('capacitor','loss_ratio',dict(known,bias_V=v),same,root)) for v in BIASES_V]
    got = [(v,e) for v,e in got if e]
    if not got:
        return None
    b = _law('capacitor',same,'loss_ratio',tuple(f for f,_ in got[0][1].facts),root)[2].b
    return (np.array([v for v,_ in got]),np.maximum.accumulate([[e.typ,e.low,e.high] for _,e in got]),
            max(b[1+[f for f,_ in got[0][1].facts].index('bias_V')],0.),got)


def bias_loss(known,same='class 2',root=library.ROOT):
    """The Estimate of a ceramic's loss ratio C(0)/C(V)-1 at known['bias_V'], continuous and never falling from 0 V up: the estimates at
    BIASES_V, joined by power laws, and beyond the first and last of them the law's own exponent. A Refusal does not depend on the bias."""
    v = known['bias_V']
    got = _loss_table(tuple((f,known[f]) for f in ('capacitance_uF','area_mm2','rated_V') if known.get(f)),same,root)
    if not got:
        return estimate('capacitor','loss_ratio',dict(known,bias_V=BIASES_V[0]),same,root)
    at,y,exponent,table = got
    end = min(max(v,at[0]),at[-1])
    typ,low,high = (float(exp(np.interp(log(end),np.log(at),np.log(c)))*(v/end)**exponent) for c in y.T)
    e = min(table,key=lambda t:abs(log(t[0]/end)))[1]
    return replace(e,typ=typ,low=low,high=high,facts=tuple((f,v if f=='bias_V' else x) for f,x in e.facts))


@lru_cache(maxsize=16)
def _numbers(kind,root):
    """{plain part number: path} of a class, from the file names: no record is opened."""
    return {plain(p.stem):p for p in (Path(root)/kind).glob('*.json')}


def path_of(kind,text,root=library.ROOT):
    """The record whose whole part number a text holds (the longest one), or None."""
    at = _numbers(kind,root)
    words = [w for t in re.split(r'[\s:,;()|]+',text or '') for w in (t,*re.split('[_/]',t))]+spelled_numbers(text)
    return at.get(max((w for w in map(plain,words) if w in at),key=len,default=None))


def named(kind,text,root=library.ROOT):
    """(what the record of a part says whose whole number a text holds, that record), else None: it goes before any estimate."""
    path = path_of(kind,text,root)
    if path is None:
        return None
    r = library.load(path)
    row = next((dict(x,mpn=r['mpn']) for x in READ[kind](r)),None)
    return row and (row,r)


def _letters(number,more):
    m = re.match(r'[\d.]*([A-Z]{3,})\d\w{%d,}'%more,number.upper())
    return m and m[1]


@lru_cache(maxsize=8)
def _openings(fact,root,kind='capacitor'):
    """{opening letters: the values of `fact` of the records whose numbers open with them}."""
    at = {}
    for r in rows(kind,root):
        if r.get(fact) and (k := _letters(r['mpn'].replace('-',''),2)):
            at.setdefault(k,set()).add(r[fact])
    return at


def by_opening(text,fact,root=library.ROOT,kind='capacitor'):
    """(value, word) of a `fact` that all records of a class (capacitors) share whose numbers open with the same three or more letters as a word of the text
    (EKMG160ELL101M: EKMG); None where none do or they differ. The word needs seven more characters: a distributor's order number has fewer."""
    for word in re.split(r'[\s:,;()|_/-]+',(text or '').upper()):
        if (k := _letters(word,6)) and len(got := _openings(fact,root,kind).get(k,()))==1:
            return next(iter(got)),word
    return None


def population(text,root=library.ROOT):
    """The `general` of the electrolytic series a part number in the text belongs to, by its opening letters; or what the text says itself
    (low ESR, general purpose). None where neither does."""
    if hit := by_opening(text,'general',root):
        return hit[0]
    if re.search(r'low[-_ ]?(?:esr|z(?![a-z])|imp)',text or '',re.I):
        return 1.
    return GENERAL if re.search(r'general[-_ ]purpose',text or '',re.I) else None


@lru_cache(maxsize=8)
def _series_words(kind,root):
    """{a series' word of letters and digits (XAL4020): the kinds of its records}."""
    at = {}
    for r in rows(kind,root):
        for w in r['series'].split()[1:]:
            if len(p := plain(w))>4 and re.search('[A-Z]{2}',p) and re.search(r'\d',p):
                at.setdefault(p,set()).add(r['same'])
    return at


# words that tell a core by themselves: an air core is none, ferrite is one, and a shield is magnetic material round the coil
CORE_WORDS = re.compile(r'(?P<coil>no[-_ ]magnetic[-_ ]core|(?<![a-z])air[-_ ]?core(?![a-z]))|(?P<core>magnetic[-_ ]core|(?<![a-z])(?:(?:semi[-_ ]?)?shielded|ferrite)(?![a-z]))',re.I)
# and those that only make one more likely: what a record's summary and family call the part, by how many series of either kind do so (coil_odds)
CALLED = {w:re.compile(rf'(?<![a-z]){w}(?![a-z])',re.I) for w in ('rf','ceramic','power')}
UNSHIELDED = re.compile(r'(?<![a-z])un-?shielded(?![a-z])',re.I)


def core_of(text,root=library.ROOT):
    """MAGNETIC or COIL where a board's text tells an inductor's core: as a fact says it (parts.<ref>.technology), else a series the records know
    (its number's opening letters, or its word in a footprint's name), else a word that tells it by itself (CORE_WORDS). None where it says
    neither, or both; coil_odds is what its other words tell."""
    text = re.sub(r'\S+:(?=\S)','',text or '')                # a footprint's library names a project, not the part
    if stated := re.findall(r'(no )?magnetic core',text,re.I):
        return COIL if stated[-1] else MAGNETIC
    if hit := by_opening(text,'same',root,'inductor'):
        return hit[0]
    known = _series_words('inductor',root)
    words = [w for whole in re.split(r'[\s:,;()|_/]+',text) for w in (whole,*whole.split('-'))]          # IHLP-2020, XAL4020-222
    said = [known[w] for w in map(plain,words) if w in known]
    if len(got := set().union(*said))==1:
        return next(iter(got))
    kinds = {m.lastgroup for m in CORE_WORDS.finditer(text)}
    return {'coil':COIL,'core':MAGNETIC}[kinds.pop()] if len(kinds)==1 else None


@lru_cache(maxsize=8)
def _called(root):
    """{kind of inductor: {series: (the CALLED words its records use, whether it says unshielded, or shielded)}}."""
    table = _table('inductor',root)
    called = table[1] if table else read_called(rows('inductor',root),root)
    return {kind:{of:tuple(map(set,x)) for of,x in at.items()} for kind,at in called.items()}


def read_called(inductors,root=library.ROOT):
    """`_called` from the records, its sets as sorted lists."""
    at = {MAGNETIC:{},COIL:{}}
    same = {r['mpn']:(r['same'],r['series']) for r in inductors}
    for path in sorted((Path(root)/'inductor').glob('*.json')):
        r = library.load(path)
        kind,of = same[r['mpn']]
        if kind in at:
            said = f"{r['summary']} {r.get('family') or ''}"
            words,open_,shut = at[kind].setdefault(of,(set(),set(),set()))
            words |= {w for w,rx in CALLED.items() if rx.search(said)}
            if UNSHIELDED.search(said):
                open_.add(1)
            elif re.search('shielded',said,re.I):
                shut.add(1)
    return {kind:{of:list(map(sorted,x)) for of,x in v.items()} for kind,v in at.items()}


def tables(root=library.ROOT):
    """{class: the text of its generated table}, from the records."""
    out = {}
    for kind in READ:
        got = read_rows(kind,root)
        out[kind] = rowtable.build(kind,got,read_called(got,root) if kind=='inductor' else None,root)
    return out


@lru_cache(maxsize=1024)
def coil_odds(text,root=library.ROOT):
    """How much the words of a board's text that do not tell a core by themselves move the odds that an inductor has none: the share of the series
    without one whose records' summary or family says these words over the share of those with one, each with one series more that does and one that does not (1 without
    such words). Unshielded: every coil without a magnetic core is, having no shield, and of the magnetic ones as many as their records say."""
    text = re.sub(r'\S+:(?=\S)','',text or '')
    words,at,odds = {w for w,rx in CALLED.items() if rx.search(text)},_called(root),1.
    share = lambda n,of:(n+1)/(of+2)
    if words:
        n = {k:sum(words<=w for w,*_ in v.values()) for k,v in at.items()}
        if any(n.values()):
            odds *= share(n[COIL],len(at[COIL]))/share(n[MAGNETIC],len(at[MAGNETIC]))
    if UNSHIELDED.search(text):
        said = [bool(o) for _,o,s in at[MAGNETIC].values() if o or s]
        odds /= share(sum(said),len(said))
    return odds


@lru_cache(maxsize=2)
def flattest(root=library.ROOT):
    """The most that an inductor's body side is over its height, in the records."""
    return max(r['side_mm']/r['height_mm'] for r in rows('inductor',root) if r.get('side_mm') and r.get('height_mm'))


@lru_cache(maxsize=4096)
def side_of(name,root=library.ROOT):
    """(body side in mm, word) of the inductors whose numbers open with a word of a footprint's name (L_Bourns-SRN6045: SRN6045), where all of them have
    one body to the 0.1 mm of the data sheets; None where none do or they differ."""
    for whole in re.split(r'[\s:,;()|_/]+',name or ''):
        parts = whole.split('-')
        for word in dict.fromkeys((plain(whole),*(plain('-'.join(parts[i:i+2])) for i in range(len(parts))),*map(plain,parts))):
            if not re.match(r'[A-Z]{2,}\d{4}',word):                       # maker's letters, then length and width or height
                continue
            sides = {round(r['side_mm'],1) for r in rows('inductor',root) if r['side_mm'] and plain(r['mpn']).startswith(word)}
            if len(sides)==1:
                return sides.pop(),word
    return None


@lru_cache(maxsize=8)
def _bodies(kind,root):
    """({package name: body areas (mm2) of a class's records}, {TO outline: those of all its variants})."""
    exact,outlines = {},{}
    for r in rows(kind,root):
        if r.get('area_mm2') and re.search('[A-Z]',r['package']):
            exact.setdefault(r['package'],[]).append(r['area_mm2'])
            if to := packages.outline(r['package']):
                outlines.setdefault(to,[]).append(r['area_mm2'])
    return exact,outlines


def package_area(kind,text,root=library.ROOT):
    """The body area (mm2) of the package a text names (SOT-23, D_SMA, TO-252-2): the dimensions the name states (packages.body), else the median
    over the records of the class in it, else over those of the other class; None where the text names none. A TO package is only read within its class, the
    records before the name: the sheets of one class draw it standing, of another lying."""
    exact,outlines = _bodies(kind,root)
    called = packages.names(re.sub(r'\S+:(?=\S)','',text or ''))          # a footprint's library names a project
    stated = [b for b in map(packages.body,(text or '').split()) if b]
    if stated and not any(map(packages.outline,called)):
        return stated[0][0]*stated[0][1]
    words = {plain(w) for w in re.split(r'[\s:_,;()/]+',text or '')}
    if hits := [w for w in exact if w in words]:
        return float(np.median(exact[max(hits,key=len)]))
    called = [n for c in called for n in packages.called(c)]
    for name in called:
        if got := exact.get(name) or outlines.get(packages.outline(name)):
            return float(np.median(got))
    if stated:
        return stated[0][0]*stated[0][1]
    for name in called:
        if not packages.outline(name) and (got := [a for k in ('mosfet','diode') if (Path(root)/k).is_dir() for a in _bodies(k,root)[0].get(name,())]):
            return float(np.median(got))
    return None
