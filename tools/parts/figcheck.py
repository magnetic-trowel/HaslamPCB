# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whether the digitized curves of a MOSFET record can be what their keys say.

    python figcheck.py [MPN ...]          (all transistor records without names)

`doubts` needs the record alone: on-resistance falls as the gate voltage rises and is higher when hot; diode current rises with the forward
voltage and stays near the rated current; capacitances fall, gate voltage rises along the charge; every curve at 25 C passes the values of the
table within ANCHOR, and one that ends before the table's gate voltage must at least lie on the right side of it. `misfit` compares the titles
of a figure's axes with the role it was given, `unlabelled` the temperatures with those printed at the curves. partgen_fet.add_curves refuses what either of them reports.
"""
import functools
import math
import re
import sys

import _haslam  # noqa: F401
import figcurves
import figvec
from haslam.parts import library as partlib

ANCHOR = .4              # a curve and the typical value of the table; also from the table's maximum upwards
STEP = .03               # a step against the direction of the curve, as a fraction of the value (reading error of close points)
# what the titles of the axes must say, (x, y); a title that is missing from the text layer is no proof either way
R = r'r[ _]*ds|on[- ]?(state )?resist|r[ _]*on\b|resistance|ds ?\(? ?on'
WORDS = dict(rds_t=(r'temp|t[ _]*[jac]\b|t[ _]*(ch|case)\b|°c|℃',R),rds_v=(r'gate|v[ _]*gs|v[ _]*\(?gs',R),cap=(r'drain|v[ _]*ds|voltage|v[ _]*r\b',r'capacit|c[ _]*(iss|oss|rss)|\bc\b.*pf|pf|nf'),
             gate=(r'charge|q[ _]*g|\bnc\b',r'gate|v[ _]*gs|voltage'),transfer=(r'gate|v[ _]*gs',r'drain|i[ _]*d\b|current'),diode=(r'diode|source|forward|v[ _]*(sd|ds|f|dsf)\b|voltage',r'source|reverse|forward|diode|i[ _]*(s|sd|f|dr|r)\b|current'))
# what they must not say
WRONG = dict(rds_t=(r'gate|charge|drain current',r'threshold|breakdown|v[ _]*gs ?\(?th|leakage'),rds_v=(r'drain current|i[ _]*d\b|temperature|charge',r'threshold|drain current|source current'),
             cap=(r'charge|current',r'resist|charge'),gate=(r'temperature|current',r'resist|capacit|threshold'),transfer=(r'temperature|charge|drain|source current',r'resist|capacit|source current'),diode=(r'gate|temperature|charge|capacit',r'resist|r[ _]*ds|capacit|drain current'))


def at(p,name):
    m = re.search(name+r' ([\d.]+) (m?)',p.get('cond','')+' ')
    return float(m[1])*(1e-3 if m[2] else 1) if m else None


def steps(c,sign):
    """The largest step of y against `sign`, as a fraction of the value before it; on a linear axis of at least 2 % of the largest."""
    y = [b for _,b in c['points']]
    least = 0 if 'logarithmic y' in c.get('uncertainty','') else .02*max(map(abs,y))
    return max([0.,*(-sign*(b-a)/max(abs(a),least) for a,b in zip(y,y[1:]) if a or least)])


def turns(c):
    """How often the curve changes direction by more than 2 %: a line read along both edges does so again and again."""
    way,n,last = 0,0,c['points'][0][1]
    for _,b in c['points'][1:]:
        d = (b>1.02*last)-(b<.98*last)
        if d:
            n += bool(way and d!=way)
            way = d
        if d or (b-last)*way>0:
            last = b
    return n


def highest_plateau(P,p):
    """(V, why): the highest gate voltage the transistor can need for the drain current of its gate-charge test. A row of the
    on-resistance table shows it carrying I at VGS; above the threshold the current rises at least in proportion to VGS - Vth, which bounds the voltage for
    any other current."""
    vth,i = P.get('vgs_th_V',{}),at(p,'ID')
    vth = vth.get('max') or vth.get('typ')
    if not vth or not i:
        return None
    rows = [(vth+(v-vth)*max(1,i/j),f'the table has it on at VGS {v:g} V with {j:g} A') for k,r in P.items()
            if re.fullmatch(r'rds_on_(\d+V\d*_)?mohm',k) and (v:=at(r,'VGS')) and (j:=at(r,'ID')) and v>vth]
    return min(rows,default=None)


def doubts(record):
    P,C,out = record['params'],record['curves'],[]
    points = lambda k:C[k]['points']
    hot = lambda k:float(m[1].replace('m','-')) if (m:=re.search(r'_(m?\d+)C',k)) else None
    typ = lambda p:p.get('typ')
    wide = re.search(r'(?i)\bgan\b|silicon carbide|\bsic\b',record.get('family','')+record.get('summary','')+record.get('technology',''))
    for k in C:
        if C[k].get('method')!='digitized' or len(points(k))<2:
            continue
        if k.startswith('rds_on_vs_vgs'):
            if (s:=steps(C[k],-1))>STEP:
                out.append((k,f'on-resistance rises by {s:.0%} with the gate voltage'))
        elif k.startswith('body_diode') and C[k].get('x')=='vsd_V':
            if (s:=steps(C[k],1))>STEP:
                out.append((k,f'diode current falls by {s:.0%} with the forward voltage'))
            v,i = points(k)[-1]
            if not wide and not .3<v<max(2.6,1.6*P.get('body_diode_vf_V',{}).get('max',0)):
                out.append((k,f'the diode curve ends at {v:g} V'))
            rated = max([p['max'] for q,p in P.items() if q in ('id_A','idm_A','ism_A','id_silicon_A','id_pulse_A','is_pulse_A','is_A','id_tc25_A') and 'max' in p],default=None)
            if rated and i>10*rated:
                out.append((k,f'the diode curve ends at {i:g} A, the largest rated current is {rated:g} A'))
        elif re.search('ciss|coss|crss|capacitance_vs_vds',k):
            if (s:=steps(C[k],-1))>2*STEP and not wide and not k.startswith('crss') or turns(C[k])>2:       # Crss of a superjunction part rises again
                out.append((k,f'capacitance rises by {s:.0%} with the voltage, {turns(C[k])} turns'))
        elif k=='gate_charge':
            if (s:=steps(C[k],1))>STEP:
                out.append((k,f'the gate voltage falls by {s:.0%} with the charge'))
        elif k.startswith('rds_on_vs_temperature') and C[k].get('y')=='rds_on_normalized_ratio' and not wide:
            a,b = points(k)[0],points(k)[-1]
            if b[0]>=100 and not 1.05<figcurves.value(points(k),100)<2.6 or steps(C[k],1)>STEP:
                out.append((k,'on-resistance does not rise with the temperature as silicon does'))
    if (c:=C.get('rds_on_vs_vgs_25C')) and c.get('method')=='digitized' and len(c['points'])>1:
        rows = [(at(p,'VGS'),p) for q,p in P.items() if re.fullmatch(r'rds_on_(\d+V\d*_)?mohm',q) and at(p,'VGS')]
        seen = False
        for v,p in rows:
            i,j = at(p,'ID'),at(c,'ID')
            got = figcurves.value(c['points'],v)
            top = typ(p) or p.get('max')
            if got is not None:
                seen = True
                lo = (1-ANCHOR)*top if typ(p) else .2*top
                heavy = i and j and j>2*i or v<.45*max(w for w,_ in rows)      # near the threshold the current decides
                if got<lo or got>(1+ANCHOR)*top and not heavy:
                    out.append(('rds_on_vs_vgs_25C',f'{got:.3g} mohm at {v:g} V, the table has {top:g} {"typ" if typ(p) else "max"}'))
            elif v>c['points'][-1][0] and c['points'][-1][1]<(1-ANCHOR)*top*(1 if typ(p) else .3) or v<c['points'][0][0] and c['points'][0][1]>(1+ANCHOR)*top and not (at(p,'ID') and at(c,'ID') and at(c,'ID')>1.5*at(p,'ID')):
                out.append(('rds_on_vs_vgs_25C',f'{c["points"][-1 if v>c["points"][-1][0] else 0][1]:.3g} mohm at the end of the curve, the table has {top:g} at {v:g} V'))
        if rows and not seen:
            out.append(('rds_on_vs_vgs_25C','UNANCHORED no gate voltage of the table lies on the curve'))
    if (c:=C.get('body_diode_25C')) and c.get('method')=='digitized' and (p:=P.get('body_diode_vf_V')) and p.get('method')!='digitized' and (i:=at(p,'I(?:S|SD|F|DR)')):
        got = figcurves.crossing(c['points'],i)
        top = typ(p) or p.get('max')
        if got is None and not c['points'][0][1]<=i<=c['points'][-1][1]:
            v = c['points'][-1][0]
            out.append(('body_diode_25C','UNANCHORED the current of the table does not lie on the curve') if i>c['points'][-1][1] and v<1.15*top or i<c['points'][0][1] and c['points'][0][0]>.5*top*(1 if typ(p) else .6) else
                       ('body_diode_25C',f'ends at {v:g} V {c["points"][-1][1]:g} A, the table has {top:g} V at {i:g} A'))
        elif got is not None and (typ(p) and abs(got/top-1)>.25 or got>1.1*(p.get('max') or 9)):
            out.append(('body_diode_25C',f'{got:.3g} V at {i:g} A, the table has {top:g}'))
    if (p:=P.get('vgs_plateau_V')) and p.get('method')=='digitized' and typ(p) and not wide and (most:=highest_plateau(P,p)) and typ(p)>most[0]:
        out.append(('vgs_plateau_V',f'{typ(p):g} V, but {most[1]}: at most {most[0]:.3g} V'))
    # the hotter curve is the higher one, and the diode the lower one at the foot
    fam = sorted((hot(k),k) for k in C if re.fullmatch(r'rds_on_vs_vgs_m?\d+C',k) and C[k].get('method')=='digitized')
    for (a,ka),(b,kb) in zip(fam,fam[1:]):
        v = min(points(ka)[-1][0],points(kb)[-1][0])
        x,y = figcurves.value(points(ka),v),figcurves.value(points(kb),v)
        if x and y and not wide and not x<y:
            out.append((kb,f'at {v:g} V the curve of {b:g} C is not above that of {a:g} C'))
    return out


@functools.lru_cache(8)
def _printed(pdf,page):
    return [q[:3] for q in figvec._words(pdf,page)]


def axes(pdf,page,frame):
    """The words printed below a frame and left of it: the titles of its axes, with the numbers and the captions left out."""
    x0,y0,x1,y1 = frame
    w,h = x1-x0,y1-y0
    words = _printed(str(pdf),page)
    captions = [y for x,y,t in words if re.match('(?i)fig',t) and x0-.4*w<x<x1]
    said = lambda inside:' '.join(t for x,y,t in words if inside(x,y) and re.search('[A-Za-z℃]',t) and not any(abs(y-v)<2 for v in captions)).lower()
    return said(lambda x,y:x0<x<x1+.05*w and y1+1<y<y1+.22*h),said(lambda x,y:x0-.32*w<x<x0-1 and y0-.05*h<y<y1+.03*h)


def misfit(role,titles):
    """Why a figure with these axis titles cannot be the one of `role`, or None; a role of its own word wins over a neighbour's."""
    for name,title,must,never in zip('xy',titles,WORDS[role],WRONG[role]):
        if title and re.search(never,title) and not re.search(must,title):
            return f'the {name} axis of the figure taken for {role} says "{title[:80]}"'
        if role=='rds_v' and name=='x' and re.search(r'drain current|i[ _]*d\b',title) and not re.search(r'gate|v[ _]*gs',title[:title.find(re.search(r'drain current|i[ _]*d\b',title)[0])]):
            return f'the x axis of the figure taken for rds_v says "{title[:80]}"'
    return None


def milliamperes(role,titles):
    """Whether the current axis of a body-diode figure is printed in mA."""
    return role=='diode' and bool(re.search(r'\bma\b|milliamp',titles[1]))


def unlabelled(pdf,page,frame,temps):
    """The temperatures printed neither inside a frame or just right of it, nor in the legend below it, nor (25 C) in the heading of the page."""
    x0,y0,x1,y1 = frame
    w,h = x1-x0,y1-y0
    words = _printed(str(pdf),page)
    beside = ' '.join(t for x,y,t in words if x0<=x<=x1+.1*w and y0<=y<=y1-3)
    legend = ' '.join(t for x,y,t in words if x0-.2*w<=x<=x1+.1*w and y1<y<y1+.4*h)
    heading = re.search(r'25 ?(°|º|o|℃)? ?C?,? *unless +other ?wise',' '.join(t for _,_,t in words))
    def seen(t):
        n = str(t).replace('-','[-–−] ?')
        return re.search(r'(?<![\d.])'+n+r'(?!\d|\.\d)',beside) or re.search(r'T ?\w* ?= ?'+n+r'(?!\d)',legend) or t==25 and heading
    return [t for t in temps if t is not None and not seen(t)]


def main(argv):
    n = 0
    for path in sorted((partlib.ROOT/'mosfet').glob('*.json')):
        r = partlib.load(path)
        if (not argv or r['mpn'] in argv) and r.get('curves'):
            n += 1
            for k,why in doubts(r):
                print(r['manufacturer'][:14],'|',r['mpn'],'|',k,'|',why)
    print(n,'records with curves')


if __name__=='__main__':
    main(sys.argv[1:])
