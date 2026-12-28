# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for Murata radio-frequency chip inductors (LQW, LQG, LQP) from Murata's own published data.

    python partgen_murata_rf.py CACHE_DIR PART [PART ...] [--out records/inductor]

PART is a name of the SimSurfing product list (LQW15AN9N9J80); the record takes the name on the sheet, with its packing letter
(LQW15AN9N9J80D). Read per part: the list (rfinductor.csv), the row of the reference specification (tolerance, Q, DC resistance,
self-resonance, rated current), the characteristics service (L, Q, |Z| and resistance against frequency) and the SPICE netlist, which is
evaluated and compared with |Z|. The body and, on four sheets, the lands are pictures without text: they are written down in BODY and LANDS.
The meaning of the rated current, the measuring frequencies and the operating range are taken from the text of the sheet.
Every download is kept in CACHE_DIR and never committed.
"""
import argparse
import csv
import io
import json
import math
import re
import sys
import urllib.parse
import zipfile
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import figcurves
from haslam.parts import library as partlib
from partgen_murata import SERVICE,TWO_ENDS,Cache,chara_url,curves_of,sig
from partgen_murata_inductor import SHEET_URL,elements,solve
from ratings import define

LIST = 'https://ds.murata.co.jp/simsurfing_data/data/rfinductor.zip'
# sheet: length, width over everything, largest height (mm), read from the drawing in chapter 5
BODY = {'JELF243A-0024':(1.6,.8,1.),'JELF243A-0026':(1.6,.8,1.),'JELF243A-0050':(1.,.6,.6),'JELF243A-0051':(1.,.6,.6),'JELF243A-0082':(1.6,.8,.95),
        'JELF243A-0084':(2.09,1.53,1.52),'JELF243A-0085':(2.62,2.45,2.03),'JELF243A-0087':(1.,.55,.6),'JELF243A-0090':(.8,.4,.45),'JELF243A-0096':(1.,.6,.6),
        'JELF243A-0100':(1.,.6,.6),'JELF243A-0102':(1.65,.99,1.),'JELF243A-0109':(.53,.4,.45),'JELF243A-0111':(1.6,.8,1.),'JELF243A-0115':(2.09,1.53,1.52),
        'JELF243A-0167':(1.6,.85,1.),'JELF243A-9114':(1.,.6,.6),'JELF243A-9116':(1.6,.8,1.),'JELF243A-9133':(1.65,.99,1.),'JELF243A-9138':(1.,.6,.6),
        'JELF243A-9142':(1.,.6,.6),'JELF243B-0002':(1.6,.8,.95),'JELF243B-0009':(1.,.5,.55),'JELF243B-0010':(1.,.5,.55),'JELF243B-9101':(1.,.5,.55),
        'JELF243B-9110':(1.,.5,.55),'JELF243B-9117':(1.,.5,.65),'JELF243C-0014':(.4,.2,.22),'JELF243C-0015':(.6,.3,.33),'JELF243C-0016':(.6,.3,.33),
        'JELF243C-0018':(.6,.3,.33),'JELF243C-0021':(.6,.3,.42),'JELF243C-0023':(.4,.2,.32),'JELF243C-9101':(.6,.3,.33)}
NARROW = {'JELF243A-0050':(24,.5),'JELF243A-9114':(24,.5)}      # from this many nH on the winding is narrower
LANDS = {'JELF243A-0082':(.7,2.2,1.),'JELF243A-0084':(.76,2.8,1.78),'JELF243A-0085':(1.27,3.3,2.54),'JELF243A-0115':(.76,2.8,1.78)}
CASE = {'0402':'01005 (0402 metric)','0603':'0201 (0603 metric)','0804':'03015 (0804 metric)','1005':'0402 (1005 metric)','1608':'0603 (1608 metric)','2015':'0805 (2015 metric)','2520':'1008 (2520 metric)'}
CLEAR = .9                # a maximum counts when the curve falls below this share of it on both sides
LOSSLESS,ALONE = 1.5,2.   # a |Z| point that needs more than 1.5 times the largest Q of the part and is twice both its neighbours is an error of the measurement
KIND = {'LQW':'wire-wound','LQG':'multilayer ceramic','LQP':'film'}


def first_peak(points):
    """Index of the first maximum with clearly lower points on both sides, None where the curve has none (also: where it ends too early)."""
    y = [p[1] for p in points]
    for i in range(1,len(y)-1):
        if y[i-1]<=y[i]>y[i+1]:
            sides = 0
            for part in (y[i-1::-1],y[i+1:]):
                for v in part:
                    if v>y[i]:
                        break
                    if v<CLEAR*y[i]:
                        sides += 1
                        break
            if sides==2:
                return i


def reactance_zero(q):
    """MHz where the served Q, |reactance| over resistance, falls to zero and rises again: the resonance, None where it lies above the curve."""
    top = max(range(len(q)),key=lambda i:q[i][1])
    small = .02*q[top][1]
    first = next((i for i in range(top,len(q)) if q[i][1]<small),None)      # the first resonance; there may be more above it
    if first is None:
        return
    end = next((i for i in range(first,len(q)) if q[i][1]>=small),len(q))
    i = min(range(first,end),key=lambda i:q[i][1])
    if max(p[1] for p in q[i:])>5*q[i][1]:
        return q[i][0]


def pick(text,nh):
    """MHz for a part of nh out of 'f MHz lo nH to hi nH f MHz lo nH ...', or the single frequency."""
    found = re.findall(r'([\d.]+) MHz((?:,? ?[\d.]+ nH(?: to [\d.]+ nH)?)*)',text)
    if len(found)==1 and not found[0][1]:
        return float(found[0][0])
    for f,spans in found:
        for a,b in re.findall(r'([\d.]+) nH(?: to ([\d.]+) nH)?',spans):
            if float(a)-1e-9<=nh<=float(b or a)+1e-9:
                return float(f)


def sheet(code,pages):
    """What the text of a reference specification says for all its parts."""
    t = '\n'.join(pages)
    flat = re.sub(r'\s+',' ',t)
    out = dict(series=re.search(r'L[QD]\w+(?=□)',flat)[0],number=re.search(r'Spec No\.:\s*(\S+)',flat)[1],pages=len([p for p in pages if p.strip()]))
    m = re.search(r'Operating temperature range\s+(-\d+)°C to \+(\d+)°C( \(including self-generated heat\))?',flat)
    out['range'] = float(m[1]),float(m[2]),bool(m[3])
    head = flat[flat.index('Part Number and Rating'):][:900]
    m = re.search(r'\((MHz|GHz) min\.\)',head) or re.search(r'\((MHz|GHz)\)',head)
    out['srf_unit'] = m[1]
    out['srf'] = [q.lower() for q in re.findall(r'(Lower|Typical)\b',head[:head.index('(mA)')])] if '*Typical' in head else ['lower']
    if len(out['srf'])!=1+('*Typical' in head):
        raise ValueError(f'heading not understood: {head}')
    out['q'] = 'typ' if re.search(r'\(Typical',head) else 'min' if re.search(r'\bQ\b',head) else None
    if out['q']=='typ':
        out['q_MHz'] = float(re.search(r'\((\d+) MHz\)',head)[1])
    if 'Ω max.' not in head or '(mA)' not in head or '(nH)' not in head:
        raise ValueError(f'heading not understood: {head}')
    how = re.search(r'Measuring frequency: ?(.*?)Measuring conditions',flat)[1].replace(':','')
    m = re.match(r'Inductance (.*?)(?:\bQ (.*)|SRF.*)?$',how)
    out['l_at'],out['q_at'] = (m[1],m[2] or '') if m else (how,how)
    m = re.search(r'Product temperature rise: (\d+)°C max',flat) or re.search(r'temperature rise caused by self-generated heat shall be limited to (\d+)°C',flat)
    out['rise'] = float(m[1]) if m else None
    out['drop'] = 'Inductance change rate: within ±10%' in flat
    out['derated'] = 'derating is applied to the rated current based on the operating temperature' in flat
    out['land_page'] = next(i for i,p in enumerate(pages,1) if 'recommended land dimensions for reflow' in p)
    out['rate_page'] = next((i for i,p in enumerate(pages,1) if re.search(r'\d\.\d\s+Rated current',p)),None) or next((i for i,p in enumerate(pages,1) if 'shall be limited to' in p),None)
    out['derate_page'] = next((i for i,p in enumerate(pages,1) if 'derating is applied' in p),None)
    out['body_page'] = next(i for i,p in enumerate(pages,1) if 'Appearance and Dim' in p)
    if code in LANDS:
        out['lands'] = [(v,v) for v in LANDS[code]]
    else:
        body = re.sub(r'\s+',' ',pages[out['land_page']-1].split('recommended land dimensions for reflow')[1])
        out['lands'] = [(float(m[1]),float(m[2] or m[1])) for m in (re.search(rf'\b{k} ([\d.]+)(?: to ([\d.]+))? ',body) for k in 'abc')]
    return out


def record(part,rows,cache):
    r,sha,day = rows[part],rows['sha'],rows['day']
    src = [dict(id='list',kind='web',url=LIST,retrieved=day,sha256=sha,revision=f'SimSurfing RF-inductor product list rfinductor.csv inside rfinductor.zip, as served {day}; row {part}')]
    obj = r['reference_spec_en_object_key']
    name = obj.split('/')[-1]
    code = name.split('_')[0]
    _,sha,day = cache.get(name+'.pdf',SHEET_URL+urllib.parse.quote(obj))
    pages = cache.text(name+'.pdf')
    s = sheet(code,pages)
    src.append(dict(id='sheet',kind='datasheet',url=SHEET_URL+urllib.parse.quote(obj),retrieved=day,sha256=sha,revision=f"Murata reference specification {s['number']} ({s['pages']} pages)"))
    hits = [(i,m) for i,p in enumerate(pages,1) for l in p.splitlines() for m in [re.search(rf'({part}\w?)\s+([\d.]+)\s+(?:[A-Z]: ?)?±([\d.]+) ?(nH|%)\s+((?:- )?[\d. ]+?)(?:\s+(\d[A-Z]))?\s*$',l)] if m]
    if not hits:
        raise ValueError(f'no ratings row on {code}')
    page,m = hits[0]
    listed,nh,tol,unit,rest = m[1],float(m[2]),float(m[3]),m[4],[None if v=='-' else float(v) for v in m[5].split()]
    amps = float(r['RatedCurrent_mA'])
    n = len(s['srf'])+(3 if s['q'] else 2)              # Q, ohm, self-resonance once or twice, mA; the sheets for vehicles add an ESD rank
    esd = rest[n:] or ([m[6]] if m[6] else [])
    q = rest[0] if s['q'] else None
    ohm,ma,srf = rest[n-2-len(s['srf'])],rest[n-1],dict(zip(s['srf'],rest[n-1-len(s['srf']):n-1]))
    if len(rest) not in (n,n+1) or len(esd)>1 or ma!=amps or nh!=float(r['Inductance_nH']) or re.findall(r'[\d.]+|nH|%',r['Tolerance'])[1:]!=[unit] or float(re.search(r'[\d.]+',r['Tolerance'])[0])!=tol:
        raise ValueError(f'row {m[0].strip()!r} against the list: {amps:g} mA, {r["Inductance_nH"]} nH, {r["Tolerance"]}')
    row = f'p. {page} chapter 3, row {listed}'
    room = 'ordinary temperature (15 to 35 °C)'
    P,C,gaps,notes,models = {},{},[],[],[]
    fl = pick(s['l_at'],nh)
    if fl is None:
        gaps.append(dict(key='inductance_test_frequency_kHz',reason=f'the list of measuring frequencies in chapter 7 has no entry for {nh:g} nH'))
    pct = tol if unit=='%' else sig(100*tol/nh,3)
    P['inductance_uH'] = dict(typ=sig(nh/1e3,6),cond=(f'{fl:g} MHz, ' if fl else '')+f'no DC current, {room}; nominal value, tolerance ±{tol:g} {unit}',src='sheet',loc=row)
    P['inductance_tolerance_pct'] = dict(min=-pct,max=pct,cond=f'±{tol:g} {unit}'+(' as a share of the nominal value' if unit=='nH' else ''),src='sheet',loc=row)
    if fl:
        P['inductance_test_frequency_kHz'] = dict(typ=fl*1e3,cond='',src='sheet',loc='chapter 7, Inductance, measuring frequency')
    if q is not None:
        fq = s.get('q_MHz') or pick(s['q_at'],nh)
        if not fq:
            raise ValueError(f"no frequency for Q in {s['q_at']!r}")
        P['quality_factor_ratio'] = {s['q']:q,'cond':f'{fq:g} MHz, {room}','src':'sheet','loc':row}
    elif s['q']:
        notes.append('The sheet has a dash in place of a least Q for this value.')
    P['dcr_mohm'] = dict(max=sig(ohm*1e3),cond=f'DC, {room}',src='sheet',loc=row)
    warm = '; holds up to 85 °C, derated above' if s['derated'] else ''
    where = f"{row}; meaning p. {s['rate_page']}" if s['rise'] else row
    if s['rise']:
        P['irms_A'] = dict(max=sig(ma/1e3),cond=f"DC; product temperature rise at most {s['rise']:g} °C, board not stated"+(' and inductance change within ±10 %' if s['drop'] else '')+warm,src='sheet',loc=where)
    else:
        P['rated_current_A'] = dict(max=sig(ma/1e3),cond='DC; the sheet does not say which temperature rise it stands for',src='sheet',loc=row)
        gaps.append(dict(key='irms_A',reason='the sheet gives a rated current without the temperature rise it stands for: see rated_current_A'))
    if s['derated']:
        P['irms_125C_A'] = dict(max=sig(ma/2e3),cond='DC, operating temperature 125 °C; the chart falls in a straight line from 100 % at 85 °C to 50 %',src='sheet',loc=f"p. {s['derate_page']} derating chart")
    lo,hi,own = s['range']
    P['temperature_min_C'] = dict(min=lo,cond='operating temperature',src='sheet',loc='p. 1 chapter 3')
    P['temperature_max_C'] = dict(max=hi,cond='operating temperature'+(', including self-heating' if own else ''),src='sheet',loc='p. 1 chapter 3')
    if esd:
        notes.append(f'ESD rank {esd[0] if isinstance(esd[0],str) else int(esd[0])} of the sheet.')
    gaps.append(dict(key='isat_A',reason='neither the sheet nor SimSurfing rates the part by inductance change'+(', except that L stays within ±10 % at the rated current' if s['drop'] else '')))
    gaps.append(dict(key='inductance_vs_current',reason='SimSurfing serves no L against DC current for RF inductors and the sheet has no curve'))
    gaps.append(dict(key='loss_model',reason='no loss at large signals is published; for small signals take ac_resistance_vs_frequency'))

    def served(kind,what,axes):
        url = chara_url(part,kind)
        data,h,d = cache.get(f'{part}.{kind}.json',url)
        pts = [p for p in curves_of(data)[0][1] if not isinstance(p[0],str) and not isinstance(p[1],str)]
        a = json.loads(data)['JsonCharaData'][0]['charadata'][0]
        if (a['x_subunit']+a['x_unit'],a['y_subunit']+a['y_unit']) not in axes:
            raise ValueError(f"{kind}: axes {a['x_subunit']+a['x_unit']}, {a['y_subunit']+a['y_unit']}")
        src.append(dict(id='ss_'+kind,kind='characterization',url=url,retrieved=d,sha256=h,revision=f'Murata SimSurfing characteristics service, {part}, {what}'))
        return pts,a['y_subunit']+a['y_unit']

    small = 'no DC current, small signal, temperature not stated by the service; typical'
    l,u = served('l','L against frequency',[('MHz','nH'),('MHz','uH')])
    k = 1e-3 if u=='nH' else 1.
    keep = []
    for x,y in l:                                       # up to the resonance, where L changes its sign
        if y<=0:
            break
        keep.append((x,y*k))
    z,_ = served('z','|Z| against frequency',[('MHz','ohm')])
    qq,_ = served('q','Q against frequency',[('MHz','')])
    zero = reactance_zero(qq)
    qq = [p for p in qq if p[1]>0 and p[0]<=keep[-1][0]]
    rr,_ = served('r','resistance against frequency',[('MHz','ohm')])
    rr = [p for p in rr if p[1]>0]
    limit = {x:LOSSLESS*max(p[1] for p in qq)*2*math.pi*x*nh/1e3 for x,_ in z}
    high = next((i for i in range(1,len(z)-1) if z[i][1]>max(limit[z[i][0]],ALONE*z[i-1][1],ALONE*z[i+1][1])),None)
    if high is not None:
        x,y = z[high]
        bad = [p for p in z if p[1]>limit[p[0]] and p[0]<1.6*x]
        rest = [p for p in z if p not in bad]           # and a point that is alone below both its neighbours there
        bad = sorted(bad+[p for a,p,c in zip(rest,rest[1:],rest[2:]) if abs(p[0]/x-1)<.1 and ALONE*p[1]<min(a[1],c[1])])
        gaps.append(dict(key='impedance_peak_ohm',reason=f'the served |Z| jumps to {sig(y):g} ohm at {sig(x):g} MHz between {sig(z[high-1][1]):g} and {sig(z[high+1][1]):g} ohm at the served points beside it; that needs a Q of {y/(2*math.pi*x*nh/1e3):.0f} where the Q curve of the same part never exceeds {max(p[1] for p in qq):.0f}: an error of the measurement at the resonance'))
        notes.append(f"Left out of the |Z| and resistance curves near the resonance: {', '.join(f'{sig(p[0]):g} MHz' for p in bad)} (see the gap of impedance_peak_ohm). The served points beside it scatter too.")
        z = [p for p in z if p not in bad]
        rr = [p for p in rr if p[0] not in {q[0] for q in bad}]
    C['impedance_vs_frequency'] = dict(x='frequency_MHz',y='impedance_ohm',points=figcurves.within(z,.02,50),cond=f'{small}; about 50 vendor points spaced evenly in log f, and those that straight lines need to stay within 2 % of all {len(z)}',src='ss_z',loc='|Z| curve',method='vendor-data')
    i = None if high is not None else first_peak(z)     # the first resonance, not a higher one above it
    broad = high is None and i is None and zero is not None
    if broad:                                           # too flat for first_peak, but the reactance changes its sign just above the maximum
        i = max(range(len(z)),key=lambda i:z[i][1])
        broad = .8*zero<z[i][0]<=zero
        i = i if broad else None
    peak = z[i] if i is not None else None
    scale = 1e3 if s['srf_unit']=='GHz' else 1.
    least = sig(srf['lower']*scale)
    P['srf_MHz'] = dict(min=least,cond='self-resonant frequency',src='sheet',loc=row)
    if 'typical' in srf:
        P['srf_MHz'].update(typ=sig(srf['typical']*scale))
        P['srf_MHz']['cond'] += ', lower limit and typical value of the sheet'
    if peak:
        if 'typical' not in srf and peak[0]>=least:
            P['srf_MHz'].update(typ=sig(peak[0],3))
            P['srf_MHz']['cond'] += '; typical: frequency of the |Z| maximum of the SimSurfing curve'
            if broad:
                P['srf_MHz']['cond'] += f', which is broad; the reactance of the same part is zero at {zero:g} MHz'
        P['impedance_peak_ohm'] = dict(typ=sig(peak[1]),cond=f'at {sig(peak[0]):g} MHz, {small}',src='ss_z',loc='|Z| curve maximum',method='vendor-data')
        if peak[0]<least:
            notes.append(f'The |Z| curve peaks at {sig(peak[0],3):g} MHz, below the least self-resonant frequency of the sheet ({least:g} MHz). Both are Murata\'s; the measuring jigs differ.')
    elif high is not None:
        if zero and 'typical' not in srf and zero>=least:
            P['srf_MHz'].update(typ=sig(zero,3))
            P['srf_MHz']['cond'] += '; typical: where the SimSurfing Q curve, |reactance| over resistance, falls to zero (the |Z| maximum itself is not usable)'
    else:
        top = max(z,key=lambda p:p[1])
        P['srf_MHz']['cond'] += f'; the SimSurfing curve still rises at its end, {z[-1][0]:g} MHz' if top[0]>.98*z[-1][0] else f'; the SimSurfing curve is flat around {sig(top[1],3):g} ohm from {sig(next(p[0] for p in z if p[1]>.95*top[1]),3):g} MHz to its end at {z[-1][0]:g} MHz and shows no clear maximum'
    C['inductance_vs_frequency'] = dict(x='frequency_MHz',y='inductance_uH',points=figcurves.within(keep,.02,40,yd=5),cond=f'{small}; up to the resonance; about 40 vendor points spaced evenly in log f, and those that straight lines need to stay within 2 % of all {len(keep)}',src='ss_l',loc='L curve',method='vendor-data')
    if fl and keep[0][0]<=fl<=keep[-1][0]:
        v = float(np.interp(np.log(fl),np.log([p[0] for p in keep]),[p[1] for p in keep]))*1e3
        if abs(v/nh-1)*100>max(pct,2.):
            notes.append(f'The SimSurfing curve gives {sig(v,3):g} nH at {fl:g} MHz, outside the tolerance around the nominal {nh:g} nH.')
        if abs(v/nh-1)>.3:
            raise ValueError(f'L curve {v:.3g} nH at {fl:g} MHz')
    C['quality_factor_vs_frequency'] = dict(x='frequency_MHz',y='quality_factor_ratio',points=figcurves.within(qq,.02,40,.01),cond=f'{small}; up to the resonance; about 40 vendor points spaced evenly in log f, and those that straight lines need to stay within 2 % of all {len(qq)}, or within 1 % of the largest Q',src='ss_q',loc='Q curve',method='vendor-data')
    if q is not None and qq[0][0]<=fq<=qq[-1][0]:
        v = float(np.interp(np.log(fq),np.log([p[0] for p in qq]),[p[1] for p in qq]))
        if s['q']=='min' and v<q:
            notes.append(f'The SimSurfing curve gives Q = {sig(v,3):g} at {fq:g} MHz, below the least value of the sheet ({q:g}). Both are Murata\'s.')
    C['ac_resistance_vs_frequency'] = dict(x='frequency_kHz',y='resistance_mohm',points=figcurves.within([(x*1e3,y*1e3) for x,y in rr],.05,50),cond=f'real part of the impedance, {small}; about 50 vendor points spaced evenly in log f, and those that straight lines need to stay within 5 % of all {len(rr)}',src='ss_r',loc='R curve',method='vendor-data')

    url = SERVICE+f'ReqType=GetNetList&partnumbers={part}'
    text,h,d = cache.get(f'{part}.mod',url)
    text = text.decode('utf-8','replace')
    if '.SUBCKT' not in text.upper():
        gaps.append(dict(key='spice_model',reason='SimSurfing serves no SPICE netlist for this part'))
    else:
        rng = re.search(r'Frequency Range = (.*)',text)[1].strip()
        if not re.search(r'DC Bias Current = 0 ?A',text) or not re.search(r'Temperature = 25 ?degC',text):
            raise ValueError('conditions of the netlist')
        net = elements('\n'.join(x for x in text.splitlines() if not re.match(r'\s*[.*]',x)))
        src.append(dict(id='net',kind='model',url=url,retrieved=d,sha256=h,revision=f'Murata SPICE netlist for {part}, small signal, 0 A DC, 25 °C, {rng}'))
        low,high = (float(a)*{'k':1e-3,'M':1.,'G':1e3}[b] for a,b in re.findall(r'([\d.]+) ?([kMG])Hz',rng))
        ff = np.geomspace(low,high,4001)*1e6
        zz = np.abs(solve(net,ff))
        n = first_peak(list(zip(ff,zz)))
        if n is not None:
            P['srf_model_MHz'] = dict(typ=sig(ff[n]/1e6),cond='|Z| maximum of the netlist, 25 °C',src='net',loc='nodal analysis of the netlist',method='model')
        pts = [p for p in z if low<=p[0]<=min(high,.8*(peak or max(z,key=lambda p:p[1]))[0])]
        listing = '; '.join(f'{a} {b}-{c} {v:g}' for _,a,b,c,v in net)
        said = f'the part resonates near {(peak or max(z,key=lambda p:p[1]))[0]:g} MHz, so the netlist has no use below the resonance'
        if len(pts)>2:
            e = [v/y-1 for v,(x,y) in zip(np.abs(solve(net,[p[0]*1e6 for p in pts])),pts)]
            w = max(e,key=abs)
            said = f'from {pts[0][0]:g} MHz to {pts[-1][0]:g} MHz it stays within {100*abs(w):.0f} % of the |Z| curve'
            if abs(w)>.3:
                notes.append(f'The netlist misses the |Z| curve by {100*w:+.0f} % below the resonance; prefer the curve.')
        models.append(dict(kind='spice',url=url,note=f'Murata netlist (copyright Murata; file not committed), static, small signal, 0 A DC, 25 °C, {rng}. Elements (ohm, H, F): {listing}. Evaluated: '+(f'|Z| peak {sig(float(zz[n])):g} ohm at {sig(ff[n]/1e6):g} MHz' if n is not None else 'no |Z| peak inside its range')+f'; {said}.'))

    L,W,H = BODY[code]
    if code in NARROW and nh>=NARROW[code][0]:
        W = NARROW[code][1]
    a,b,c = (sig(sum(v)/2) for v in s['lands'])
    ranges = '' if all(v[0]==v[1] for v in s['lands']) else ', middle of the ranges '+', '.join(f'{n} {v[0]:g} to {v[1]:g}' for n,v in zip(('gap','overall','width'),s['lands']) if v[0]!=v[1])
    pad,x = sig((b-a)/2),sig((a+b)/4)
    case = CASE[r['SizeCode_mm']]
    package = dict(name=case,body_mm=[L,W,H],pins=dict(TWO_ENDS),lands_mm=[[1,-x,0,pad,c],[2,x,0,pad,c]],src='sheet',
                   loc=f"p. {s['land_page']} land drawing: gap {a:g}, {b:g} overall, {c:g} mm across{ranges}; body p. {s['body_page']} chapter 5, height is the maximum")
    kind = KIND[part[:3]]
    series = r['series'].replace('_',' ')
    rec = dict(schema=partlib.SCHEMA,mpn=listed,manufacturer='Murata',**{'class':'inductor'},status='research record',
               summary=f'Murata {series} {kind} RF chip inductor, {nh:g} nH ±{tol:g} {unit}, '+(f"Q at least {q:g} at {fq:g} MHz, " if s['q']=='min' and q is not None else '')+f'{ma/1e3:g} A, {ohm*1e3:g} mohm maximum, {case}',
               family=f'Murata {series} {kind} RF chip inductor',variants=[f'SimSurfing lists the part as {part}; the last letter is the packing code'],
               sources=src,package=package,params=P,curves=C,models=models,gaps=gaps,notes=notes+['Generated by partgen_murata_rf.py.'])
    if s['rise']:
        define(P,rise=s['rise'])
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    cache = Cache(a.cache)
    raw,sha,day = cache.get('rfinductor.zip',LIST)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows = {r['part_number']:r for r in csv.DictReader(io.TextIOWrapper(z.open('rfinductor.csv'),'utf-8-sig'))}
    rows.update(sha=sha,day=day)
    failed = 0
    for part in a.parts:
        try:
            rec = record(part,rows,cache)
            rec = json.loads(json.dumps(rec))
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError,AttributeError,StopIteration) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(rec['mpn']),rec)
        print(rec['mpn'],*rec['notes'][:-1])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
