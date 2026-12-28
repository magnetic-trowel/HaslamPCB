#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of linear regulators from the data sheet and, where the maker gives one, its readable SPICE model.

    python partgen_regulator.py CACHE all|MPN...

CACHE holds `ti/<file>.pdf`, `ti/models/<literature number>.zip`, `onsemi/<file>.pdf`, `st/<file>.pdf` and `lcsc/<part code>.pdf` with the address
of that copy in `<part code>.url`. Nothing is downloaded. Every number of a row must be printed on its page.

Row: `key|page|values|factor|cond[|printed unit[|note]]`. values is min/typ/max as printed. The factor may use
V, the nominal output voltage (`10*V` turns %/V into mV/V); a factor other than a power of ten makes the value
`computed` and its note keeps the printed numbers. `vout_V` also takes `±1.5%`, `±40mV`, `98.5%,101.5%`,
`-1%,+2%`, `-55mV,+50mV` and `0.98x,1.02x`. `dropout@A`, `ground@A` and `psrr@Hz` rows build the curves; the dropout at the highest current
becomes `dropout_mV`, the ground current at the lowest `quiescent_uA`, the first ripple rejection `psrr_dB`.
`body` is length, width and height in mm as printed on the page of `pkg`, `drawn` the same where that page has no text.
`pins` names the leads from 1 on; `-` is a number the package leaves out.
Figure: the curve is named by the value its last point must have, so a changed sheet stops the run.
"""
import argparse
import datetime
import functools
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import figcurves
import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import regulator
from partgen_fet import declared,page_count,sig,text
from partgen_ti_switcher import DS,JEDEC,PACKAGE,STOCK,ZIP,column,dual,library,quad

SOT223 = lambda x,w,h,xt,wt,ht:[*column(1,-x,2.3,3,w,h),['TAB',xt,0,wt,ht]]

# TI drawings the switcher generator does not have, and the lands other makers print
LANDS = {
 'DCY':('DCY0004A','SOT-223-4 (DCY0004A)',[6.5,3.5,1.8],SOT223(2.9,2.15,.95,2.9,2.15,3.25),'2.15 0.95 3.25 2.3 5.8'),
 'DRC':('DRC0010J','VSON-10 (DRC0010J)',[3,3,1],dual(10,2.8,.5,.6,.24,pad=(1.65,2.4)),'0.6 0.24 2.8 0.5 1.65 2.4'),
 'RGW':('RGW0020A','VQFN-20 (RGW0020A)',[5,5,1],quad(20,4.65,.65,.75,.31,3.15),'4.65 3.15 0.65 0.31 0.75'),
 'RGR':('RGR0020A','VQFN-20 (RGR0020A)',[3.5,3.5,1],quad(20,3.3,.5,.6,.24,2.05),'3.3 2.05 0.5 0.24 0.6'),
 'DRV':('DRV0006A','WSON-6 (DRV0006A)',[2,2,.8],dual(6,1.95,.65,.45,.3,pad=(1,1.6)),'0.45 0.3 0.65 1.95 1 1.6'),
 'DDC5':('DDC0005A','SOT-23-THIN-5 (DDC0005A)',[2.9,1.6,1.1],dual(5,2.7,.95,1.1,.6,left=3),'1.1 0.6 2.7 0.95'),
}
E = 'electrical characteristics table'
WHY = {
 'dropout_vs_current':'the tables give the dropout at fewer than two load currents and no figure of it was read',
 'ground_current_vs_current':'the tables give the ground current at fewer than two load currents and no figure of it was read',
 'psrr_vs_frequency':'the tables give the ripple rejection at fewer than two frequencies and no figure of it was read',
 'theta_ja_K_W':'not in the data sheet, which gives only a power rating',
 'current_limit_A':'the data sheet gives only the current into a short, current_short_A; at full output the part delivers at least iout_max_A',
 'tj_max_C':'the data sheet gives an ambient range and no junction limit',
}
ONLY_ABSOLUTE = 'the data sheet gives only the absolute maximum, tj_abs_max_C'
VIN_ABSOLUTE = 'the data sheet gives no operating range, only the absolute maximum, vin_abs_max_V; '
# What each sheet says about the series resistance of the output capacitor when it prints no limit, read on the pages that treat the capacitor
ESR = {
 'AP2112':'the sheet states no limit; it calls the part stable with 1.0 uF of ceramic, tantalum or aluminium (p. 1)',
 'AP2114':'the sheet states no limit; it calls the part stable with 4.7 uF of ceramic, tantalum or aluminium (p. 1)',
 'AP2204':'the sheet states no limit; it says only that ceramic capacitors can be used',
 'LD1117':'the sheet asks for 10 uF and states no limit for the resistance',
 'L78':'no output capacitor is needed for stability (p. 22)',
 'L78M':'no output capacitor is needed for stability (p. 18 note)',
 'XC6206':'the sheet states no limit; it calls the series compatible with low-ESR ceramic capacitors (p. 1)',
 'XC6210':'the sheet states no limit; it asks for a low-ESR ceramic capacitor',
 'XC6220':'the sheet states no limit; it calls the output stable with low-ESR capacitors (p. 9)',
 'MIC5501/2/3/4':'the sheet states no limit; it is designed for low-ESR ceramic capacitors and says that a high resistance may cause oscillation (p. 10)',
 'SPX3819':'the sheet states no limit',
 'SPX5205':'the sheet states no limit',
 'ME6211':'the sheet states no limit; it calls the series compatible with low-ESR ceramic capacitors (p. 1)',
 '78LXX':'the sheet states no limit; it only recommends bypass capacitors (p. 6 note 2)',
 'TLV755P':'the sheet states no limit; it asks for a ceramic capacitor (p. 15)',
 'TLV757P':'the sheet states no limit; it asks for a ceramic capacitor (p. 15)',
 'LM317':'the output capacitor is not needed for stability (p. 15)',
 'TPS7A30':'the sheet states no limit; it asks for ceramic capacitors and warns that a high resistance degrades the ripple rejection (p. 17)',
 'UA78L':'the part does not need a capacitor for stability (p. 4 note)',
 'uA78M':'the part does not need a capacitor for stability (p. 4 note)',
 'LM340, LM7805, LM7812, LM7815':'the part does not need an output capacitor for stability (p. 1)',
 'TPS7A26':'the sheet states no limit; it asks for a low-ESR ceramic capacitor',
 'HT75xx-1':'the sheet says nothing about it',
 'TLV743P':'the sheet states no limit; it calls the part stable with a 1 uF ceramic capacitor (p. 1)',
 'TPS7A05':'the sheet states no limit; it asks for a low-ESR ceramic capacitor',
 'TPS7A02':'the sheet states no limit; it asks for a low-ESR ceramic capacitor',
 'TPS7A47':'the sheet states no limit; it asks for a ceramic capacitor',
 'TPS745':'the sheet states no limit; it asks for a low-ESR ceramic capacitor',
 'NCP718':'the sheet asks for no minimum and states no maximum (p. 6)',
 'NCP164':'the sheet asks for no minimum and states no maximum (p. 7)',
 'TPS744':'the sheet calls the part stable with any type of capacitor and states no limit',
 'TPS748':'the sheet calls the part stable with any type of capacitor and states no limit',
 'L79':'the sheet states no limit',
 'L78L':'the sheet says that no external component is required (p. 1)',
 'L79L':'the sheet says nothing about it',
 'LM337':'the sheet asks for solid tantalum or aluminium and states no limit (p. 10)',
}
POINTS = {'dropout':('dropout_vs_current','dropout_max_vs_current','iout_A','dropout_mV'),
          'ground':('ground_current_vs_current','ground_current_max_vs_current','iout_A','ground_current_uA'),
          'psrr':('psrr_vs_frequency',None,'frequency_Hz','psrr_dB'),
          # borders of the region in which the regulator is stable: resistance of the output capacitor, or its capacitance
          'esr_max':('esr_max_vs_current',None,'iout_A','esr_ohm'),'esr_min':('esr_min_vs_current',None,'iout_A','esr_ohm'),
          'esr_max_c':('esr_max_vs_cout',None,'cout_uF','esr_ohm'),'esr_min_c':('esr_min_vs_cout',None,'cout_uF','esr_ohm'),
          'cout_min':('cout_min_vs_esr',None,'esr_ohm','cout_uF')}
MAKER = {'onsemi':'https://www.onsemi.com/pdf/datasheet/{}-d.pdf','st':'https://www.st.com/resource/en/datasheet/{}.pdf',
         'ablic':'https://www.ablic.com/en/doc/datasheet/voltage_regulator/{}_E.pdf','rohm':'https://fscdn.rohm.com/en/products/databook/datasheet/ic/power/linear_regulator/{}.pdf'}     # `at`: a folder of the maker's own copies
F = []


FACES = False


def fam(**k):
    F.append({**k,'faces':FACES})


def cell(pdf,line,vout):
    """One row to (key, param)."""
    key,page,values,factor,cond,*rest = line.split('|')
    kilo = [x.endswith('k') for x in values.split('/')]         # 33//2.2k: 33 mohm to 2.2 ohm, each as printed
    values = '/'.join(x.rstrip('k') for x in values.split('/'))
    unit,note = (rest+['',''])[:2]
    k = eval(factor,{'__builtins__':{}},{'V':vout})
    m = re.fullmatch(r'±([\d.]+)(%|mV|V)|([\d.]+)%,([\d.]+)%|([\d.]+)x,([\d.]+)x|-([\d.]+)%,\+([\d.]+)%|-([\d.]+)mV,\+([\d.]+)mV',values)
    if m:
        printed = [x for x in m.groups() if x and x not in ('%','mV','V')]
        declared(pdf,f"{key}|{page}|{'/'.join(printed)}|1|x")              # they must be on the page
        n = [float(x) for x in printed]
        if m[1]:
            d = vout*n[0]/100 if m[2]=='%' else n[0]/(1e3 if m[2]=='mV' else 1)
            low,high = vout-d,vout+d
        elif m[9]:
            low,high = vout-n[0]/1e3,vout+n[1]/1e3
        elif m[7]:
            low,high = vout*(1-n[0]/100),vout*(1+n[1]/100)
        else:
            low,high = (vout*x/(100 if m[3] else 1) for x in n)
        p = dict(min=sig(low,5),typ=vout,max=sig(high,5),cond=cond,src='ds',loc=f'p. {page} {E}',method='computed',note=f'limits printed as {values} of the nominal voltage')
        return key,p
    p = declared(pdf,f"{key}|{page}|{'/'.join((values+'//').split('/')[:3])}|1|{cond}")[key]
    if 'abs_max' in key and 'max' not in p:
        raise ValueError(f'{key}: an absolute maximum stands in the column max')
    for i,f in enumerate(('min','typ','max')):
        if f in p:
            q = k*(1e3 if i<len(kilo) and kilo[i] else 1)
            p[f] = sig(p[f]*q,4) if q!=1 else p[f]
    p['loc'] = f'p. {page} '+('absolute maximum ratings' if 'abs_max' in key else 'thermal data' if key.startswith(('theta','psi')) else 'output capacitor' if key.startswith('cout_') else E)
    if math.log10(abs(k))%1>1e-9:
        p.update(method='computed',note=f'printed as {values} {unit}; times {factor}'.replace('  ',' '))
    if note:
        p['note'] = '; '.join(x for x in (p.get('note'),note) if x)
    return key,p


def faces(line):
    """A row of theta_jc_K_W may name both faces: `case top; 5.1 at the pad` (or tab; `(p. 5)` when
    on another page), `exposed pad; 99 to the top`. One row for each: theta_jc_K_W
    ends at the soldered pad or tab, theta_jc_top_K_W at the top of the case."""
    if not line.startswith('theta_jc_K_W|') or ' top' not in line:
        return [line]
    key,page,values,factor,cond,*rest = line.split('|')
    of,other,at = re.match(r'(.*?)(?:; ([\d.]+) (?:at the (?:pad|tab)|to the top)(?: \(p\. (\d+)\))?)?$',cond).groups()
    pad,top = re.sub('case top','tab' if 'at the tab' in cond else 'exposed pad',of),re.sub('exposed pad','case top',of)
    here,there = (page,values),other and (at or page,f'/{other}/')
    both = [('theta_jc_K_W',here,pad),('theta_jc_top_K_W',there,top)] if 'exposed pad' in of else [('theta_jc_K_W',there,pad),('theta_jc_top_K_W',here,top)]
    return ['|'.join((k,x[0],x[1],factor,c,*rest)) for k,x,c in both if x]


def table(pdf,rows,vout,split=True):
    """Params and the curves the @ rows give."""
    params,at = {},{}
    for line in (y for x in rows.splitlines() if x.strip() for y in (faces(x.strip()) if split else [x.strip()])):
        key,p = cell(pdf,line,vout)
        name,_,x = key.partition('@')
        if x:
            at.setdefault(name,[]).append((float(x),p))
        else:
            params[key] = p
    curves = {}
    for name,pts in at.items():
        pts.sort(key=lambda t:t[0])
        lead = pts[-1] if name=='dropout' else pts[0]
        if name=='psrr':
            lead = min(pts,key=lambda t:abs(math.log(t[0]/1e3)))
            params['psrr_dB'],params['psrr_at_Hz'] = lead[1],dict(typ=lead[0],cond='frequency of psrr_dB',src='ds',loc=lead[1]['loc'])
        elif name=='dropout':
            params['dropout_mV'],params['dropout_at_A'] = lead[1],dict(typ=lead[0],cond='load current of dropout_mV',src='ds',loc=lead[1]['loc'])
        elif lead[0]<=1e-3:
            params['quiescent_uA'] = lead[1]
        typ,top,x,y = POINTS[name]
        for curve,field in ((typ,'typ'),(top,'max')):
            c = [[i,p[field]] for i,p in pts if field in p]
            if curve and len(c)>1:
                conds = list(dict.fromkeys(p['cond'] for i,p in pts if field in p))
                curves[curve] = dict(x=x,y=y,points=c,cond=conds[0] if len(conds)==1 else '; '.join(f'{i:g}: {p["cond"]}' for i,p in pts if field in p),
                                     src='ds',loc='; '.join(dict.fromkeys(p['loc'] for i,p in pts)),method='table')
    return params,curves


@functools.lru_cache(None)
def figures(pdf,page,read):
    return figvec.figures(pdf,page,tol=.03,**dict(read))


def readable(points,fig):
    """The drawn curve with as many points as reading it takes (figcurves.slack): straight lines from one to the
    next stay on it, and so do lines straight in log x where the figure's own x axis is logarithmic, since a reader may use either.
    On a linear axis a small value is held to the same share of itself as the largest."""
    line,share = figcurves.dense(points,fig),figcurves.accuracy(fig)[1]
    tol = figcurves.slack(fig,1,(lambda v:share*abs(v)) if fig['y']=='linear' else None)
    return (figcurves.either if fig['x']=='log' else figcurves.chords)(line,tol)


def figure(pdf,spec):
    """A curve of a vector figure: the one whose last point is `end`. `points` are corners read from the figure by eye instead,
    in the units of the curve, and `axes` (scale and ends of x, then of y) says what is straight between them; `tail` continues a
    curve whose last stretch the reader does not find."""
    if 'points' in spec:
        name,_,x,y = POINTS[spec['kind']]
        pts = spec['points']
        if 'axes' in spec:
            (sx,x0,x1),(sy,y0,y1) = spec['axes']
            pts = [(sig(a,4),sig(b,4)) for a,b in readable(pts,dict(x=sx,y=sy,limits=(x0,x1,y0,y1)))]
        return name,dict(x=x,y=y,points=[list(q) for q in pts],cond=spec['cond'],src='ds',loc=f"p. {spec['page']} {spec['title']}",method='digitized',
                         uncertainty=spec.get('uncertainty','corners read by eye from a bitmap figure; about 5 % on its logarithmic axis'))
    f = figures(pdf,spec['page'],tuple(spec.get('read',{}).items()))[spec['index']]
    if 'limits' not in f or any(abs(a-b)>.02*b for a,b in zip((f['limits'][1],max(map(abs,f['limits'][2:]))),spec['frame'])):
        raise ValueError(f"p. {spec['page']} figure {spec['index']}: axes {f.get('limits')}, expected up to {spec['frame']}")
    if spec.get('how')=='colour':
        found = {}
        for t in f['traces']:
            found.setdefault(t['colour'],[]).extend(t['points'])
        found = [sorted(p) for p in found.values()]
    else:
        found = figcurves.chains(f) if spec.get('how')=='chains' else figcurves.curves(f)
    x1,y1 = spec['end']
    hit = [c for c in found if abs(c[-1][0]/x1-1)<.01 and abs(c[-1][1]/y1-1)<.005]
    if len(hit)>1 and spec.get('overlap'):     # curves the figure draws on top of each other; the condition says so
        hit = [min(hit,key=lambda c:abs(c[-1][1]-y1))]
    if len(hit)!=1:
        raise ValueError(f"p. {spec['page']} figure {spec['index']}: {len(hit)} curves end at {spec['end']}")
    pts = []
    for x,y in hit[0]:
        x = max(x,0) if f['x']=='linear' else x
        if (y>=0 or f['limits'][2]<-1) and (not pts or x>pts[-1][0]):
            pts.append((x,y))
    pts,tol = readable(pts,f),figcurves.accuracy(f)[1]
    a,b = spec.get('scale',(1,1))
    out = []
    for x,y in pts:
        q = [sig(x*a,4),sig(y*b,4)]
        if not out or q[0]>out[-1][0]:
            out.append(q)
    out += [list(q) for q in spec.get('tail',[])]
    _,_,x,y = POINTS[spec['kind']]
    return POINTS[spec['kind']][0],dict(x=x,y=y,points=out,cond=spec['cond'],src='ds',loc=f"p. {spec['page']} {spec['title']}",method='digitized',
                                        uncertainty=f"vector figure; within about {max(100*(f['residual']+tol),.1):.1g} % of the axis range")


def stable(params,curves):
    """cout_esr_mohm from the borders of the stable region, where the text gives no number for that side: the resistances
    that are allowed at every load current, or every capacitance, of the figure."""
    p = dict(params.get('cout_esr_mohm',{}))
    for side,pick in (('min',max),('max',min)):
        c = next((c for k,c in curves.items() if k.startswith(f'esr_{side}_vs_')),None)
        if c is None or side in p:
            continue
        v = sig(1e3*pick(y for _,y in c['points']),3)
        if 'src' in p and p.get('method')!='digitized':
            p['note'] = '; '.join(x for x in (p.get('note'),f"{side} read from the figure: {c['loc']}, {c['cond']}") if x)
        else:
            p.update(cond=f"stable at every point of the figure: {c['cond']}",src='ds',loc=c['loc'],method='digitized',uncertainty=c['uncertainty'])
        p[side] = v
    if p:
        params['cout_esr_mohm'] = {**{k:p[k] for k in ('min','typ','max') if k in p},**{k:v for k,v in p.items() if k not in ('min','typ','max')}}


SUFFIX = {'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'meg':1e6,'':1.}
def spice(s):
    m = re.fullmatch(r'([-+]?[\d.]+(?:e[-+]?\d+)?)(meg|[fpnumk]?)\w*',s.strip().lower())
    return float(m[1])*SUFFIX[m[2]]


def model(path,number):
    """(params, curves, notes) of TI's behavioural LDO model: reference, output resistance, current limit, the
    dropout table and the two RC sections that make the ripple rejection. All its LDO libraries share the circuit."""
    lib,name = library(path)
    flat = re.sub(r'\s+',' ',lib)
    P,C,notes = {},{},[]
    def put(key,v,cond,where,how='model'):
        P['model_'+key] = dict(typ=sig(v,5),cond=cond,src='model',loc=f'{name}: {where}',method=how)
    if 'LP5907_1P8' in name:               # the one written with numbers in place of names
        val = lambda n:spice(re.search(rf'(?m)^{n} \S+ \S+ (\S+)',lib)[1])
        r1,c1,r2,c2,r5 = map(val,('R1','C1','R2','C2','R5'))
        put('psrr_ratio',r2/r1,'ripple rejection at low frequency, output over input','R2/R1','computed')
        put('pole_Hz',1/(6.28*r1*c1),'corner of R1 and C1, with the 6.28 of the other TI models','1/(6.28*R1*C1)','computed')
        put('zero_Hz',1/(6.28*r2*c2),'corner of R2 and C2','1/(6.28*R2*C2)','computed')
        put('rout_mohm',r5*1e3,'series output resistance','R5')
        put('ilim_A',spice(re.search(r'V\(VZZ\) \+ ([\d.e+-]+)',lib)[1])/r5,'output current limit','(V(VZZ) + 5.000e-3) over R5','computed')
        put('dropout_mV',spice(re.search(r'V\(VIN\) - ([\d.e+-]+)',lib)[1])*1e3,'constant, at any load current','MAX(V(VIN) - 1.200e-1, 0)')
    else:
        line = next((l for l in lib.splitlines() if re.match(r'(?i)X1 .*LDO_BASIC',l.strip())),None) or re.search(r'(?im)^\s*\.PARAM.*psrr=.*$',lib)[0]
        got = dict(re.findall(r'(\w+)\s*=\s*([^\s{]+)',line.lower()))
        extra = re.search(r'ZERO\*([\d.]+)\)',flat)
        extra = float(extra[1]) if extra else 1.
        put('psrr_ratio',spice(got['psrr']),'ripple rejection at low frequency, output over input',f"psrr={got['psrr']}")
        put('pole_Hz',spice(got['pole']),'above it the rejection falls',f"pole={got['pole']}")
        put('zero_Hz',spice(got['zero'])*extra,'corner of the section to the reference',f"zero={got['zero']}"+(f' times the {extra:g} in C_C2' if extra!=1 else ''),'model' if extra==1 else 'computed')
        if 'ROUT1' not in lib:
            put('rout_mohm',spice(got['rout'])*1e3,'series output resistance',f"rout={got['rout']}")
        put('ilim_A',spice(got['ilim']),'output current limit',f"ilim={got['ilim']}")
        t = re.search(r'E_\w*E\d+ \S*DROP 0 TABLE \{[^}]*\} \(((?: *\([^)]*\))+)',flat)
        if t:
            pts = [[sig(spice(x),4),sig(spice(y)*1e3,5)] for x,y in re.findall(r'\(([^,()]+),([^()]+)\)',t[1])]
            if len(pts)>1:
                C['dropout_vs_current_model'] = dict(x='iout_A',y='dropout_mV',points=pts,cond='dropout table of the model, constant outside it, typical',src='model',loc=f'{name}: the DROP table',method='model')
            else:
                put('dropout_mV',pts[0][1],f'at every load current; the table has the one point {pts[0][0]:g} A',f'DROP table (({t[1].strip(" ()")}))')
        else:
            put('dropout_mV',spice(got['drop'])*1e3,'constant, at any load current',f"drop={got['drop']}")
    r = [P['model_'+k]['typ'] for k in ('psrr_ratio','pole_Hz','zero_Hz')]
    fs = [10.,30.,100.,300.,1e3,2e3,3e3,5e3,1e4]
    C['psrr_vs_frequency_model'] = dict(x='frequency_Hz',y='psrr_dB',points=[[f,sig(regulator.model_psrr_dB(*r,f),4)] for f in fs],
        cond='closed form of the two RC sections of the model, no load dependence; the model input filter and output network, which matter above 10 kHz, are left out',
        src='model',loc=f'{name}: RINP, C_C1, PSRR*RINP, C_C2',method='computed')
    return P,C,name


def record(f,part,cache):
    mpn,vout = part['mpn'],part.get('v')
    ti = 'lib' in f or f['maker']=='Texas Instruments'
    pdf = cache/f.get('at','ti' if ti else 'lcsc')/(f['file']+'.pdf')
    date = lambda x:datetime.date.fromtimestamp(x.stat().st_mtime).isoformat()
    sha = lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
    first = text(pdf,1)
    if ti:
        m = re.search(r'\b(S[LNB]\w{5,7})\s*[-−]\s*([A-Z]+ \d{4})(?:\s*[-−]\s*REVISED ([A-Z]+ \d{4}))?',first)
        url,rev = DS.format(f['file']),re.sub(r'\s+',' ',m[0])
    else:
        url,rev = MAKER[f['at']].format(f['file']) if 'at' in f else pdf.with_suffix('.url').read_text().strip(),f['rev']
        if not any(rev.split(';')[0] in re.sub(r'\s+',' ',text(pdf,i)) for i in range(1,page_count(pdf)+1)):
            raise ValueError(f'{mpn}: revision {rev} is not printed')
    ds = dict(id='ds',kind='datasheet',url=url,revision=rev,retrieved=date(pdf),sha256=sha(pdf))
    if not ti and 'at' not in f:
        ds['note'] = f"copy of the maker's sheet kept by LCSC under {f['file']}"
    sources,models,notes,extra = [ds],[],list(f.get('notes',[]))+list(part.get('notes',[])),{}
    params,curves = table(pdf,f['rows']+'\n'+part.get('rows',''),vout,f['faces'])
    for spec in f.get('figures',[])+part.get('figures',[]):
        key,c = figure(pdf,spec)
        old = curves.pop(key,None)
        if old:
            curves[key.replace('_vs_','_table_vs_')] = old
            logx = c['x']=='frequency_Hz'
            far = [f'{x:g}: table {y:g}, figure {v:.4g}' for x,y in old['points'] if c['points'][0][0]<=x<=c['points'][-1][0]
                   for v in [partlib.interpolate(dict(curves={key:c}),key,x,logx=logx)]]
            if far:
                notes.append(f"{key}: table points against the figure ({old['y']} at {old['x']}) "+'; '.join(far)+'. The figure curve is used between them.')
        curves[key] = c
    if not f.get('esr_text'):          # the text gives the whole range, or a border holds under a condition only
        stable(params,curves)
    number,doubts = part.get('lib'),[dict(d) for d in f.get('doubts',[])+part.get('doubts',[])]
    if number:
        path = cache/'ti/models'/(number+'.zip')
        mp,mc,name = model(path,number)
        params.update(mp); curves.update(mc)
        sources.append(dict(id='model',kind='model',url=ZIP.format(number),revision=f'{number} {name}',retrieved=date(path),sha256=sha(path),note='plain text netlist'))
        models.append(dict(url=ZIP.format(number),kind='spice',note=f'{name}, transient PSpice model; readable, values in the model_ parameters and curves'))
        if 'dropout_mV' in params:
            at,p = params['dropout_at_A']['typ'],params['dropout_mV']
            c = mc.get('dropout_vs_current_model')
            v = figcurves.value(c['points'],at) if c else mp['model_dropout_mV']['typ']
            say = f'{v:.4g} mV' if v else f"no value (its table ends at {c['points'][-1][0]:g} A with {c['points'][-1][1]:g} mV)"
            say = f"Dropout at {at:g} A: data sheet {p.get('typ','-')} typ / {p.get('max','-')} max mV, maker's model {say}. The data sheet is used."
            if c and v and partlib.differs(p,dict(typ=v)) and (v>p.get('max',math.inf) or abs(v/p.get('typ',v)-1)>.1):
                doubts.append(dict(kind='model',keys=['dropout_mV','dropout_vs_current_model'],says=say,used='the data sheet value; the table of the model is kept beside it'))
            else:
                notes.append(say)
        if 'psrr_dB' in params and params['psrr_at_Hz']['typ']<=1e4:
            q = params['psrr_dB']
            v = regulator.model_psrr_dB(*(mp['model_'+k]['typ'] for k in ('psrr_ratio','pole_Hz','zero_Hz')),params['psrr_at_Hz']['typ'])
            say = f"Ripple rejection at {params['psrr_at_Hz']['typ']:g} Hz: data sheet {q.get('typ',q.get('min'))} dB, maker's model {v:.1f} dB."
            if abs(v-q.get('typ',q.get('min')))>6:         # a factor of two
                doubts.append(dict(kind='model',keys=['psrr_dB','psrr_vs_frequency_model'],says=say,used='the data sheet value; the curve of the model is kept beside it'))
            else:
                notes.append(say)
        notes += part.get('model_notes',f.get('model_notes',[]))
    for n in part.get('locked',[]):
        models.append(dict(url=ZIP.format(n),kind='spice',note='encrypted PSpice library: it runs in PSpice, its values cannot be read'))
        extra['model_values'] = 'the maker\'s model is encrypted, so no value could be read from it'
    models += [dict(url=ZIP.format(n),kind='spice',note=v) for n,v in part.get('linked',f.get('linked',{})).items()]
    pins = {str(i+1):x for i,x in enumerate(part.get('pins',f.get('pins')).split()) if x!='-'}
    pad = part.get('pad',f.get('pad'))               # the net the sheet gives the exposed pad
    pins = {k:pad if pad and x=='EP' else x for k,x in pins.items()}
    pk = part.get('pkg',f.get('pkg'))
    if isinstance(pk,str):
        drawing,name,body,lands,numbers = LANDS.get(pk) or PACKAGE[pk]
        page = next(i for i in range(page_count(pdf),0,-1) if drawing in (t:=text(pdf,i)) and 'LAND PATTERN EXAMPLE' in t and 'BOARD LAYOUT' in t)
        package = dict(name=name,body_mm=body,pins=pins,lands_mm=lands,src='ds',loc=f'p. {page} {drawing} land pattern')
    else:
        name,page,lands,numbers = pk
        package = dict(name=name,pins=pins,src='ds',loc=f'p. {page}')
        if lands:
            package.update(lands_mm=lands,loc=f'p. {page} recommended land pattern')
        else:
            extra['package.lands_mm'] = numbers
            numbers = ''
        if part.get('body',f.get('body')):
            package['body_mm'] = part.get('body',f.get('body'))      # longer side, shorter side, greatest height
    body = text(pdf,page)
    if size := part.get('body',f.get('body')):       # length, width, height on the drawing's page; two limits give their middle, those of the height the upper one
        for n in re.split('[ /]',size):
            if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)',body):
                raise ValueError(f'{mpn}: {n} is not on the drawing, p. {page}')
    size = size or part.get('drawn',f.get('drawn'))  # the drawing is a picture without text: read by eye
    if size:
        *sides,high = [[float(y) for y in x.split('/')] for x in size.split()]
        middle = [sig(sum(x)/len(x),4) for x in sides]
        package['body_mm'] = [*sorted(middle,reverse=True),max(high)] if f['faces'] else [*middle,sig(sum(high)/len(high),4)]
    for n in numbers.split():
        if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)',body):
            raise ValueError(f'{mpn}: {n} is not on the land drawing, p. {page}')
    if any(row[0]=='TAB' for row in lands or []) or part.get('tab',f.get('tab')):
        pins['TAB'] = part.get('tab',f.get('tab')) or 'OUT'
    elif package['name']=='SOT-89':                   # one piece of metal: the tab is the middle lead
        pins['TAB'] = pins['2']
        package['note'] = 'the tab is one piece with the middle lead'
    if 'exposed pad' in pins.values():
        package['note'] = 'the sheet gives the exposed pad no net'
    elif f.get('open'):
        package['note'] = f['open']
    elif f.get('silent') and 'SOT-89' in package['name']:
        package['note'] = 'the tab is one piece with the middle lead; the pin table does not name it'
    if pk=='DRV':
        pins['7'] = 'GND'
    case = params.get('theta_jc_K_W')
    if f['faces'] and case and not re.search('case|pad|tab|bottom|lead',case['cond']):
        metal = 'TAB' in pins or re.search(r'pad|TO-|PAK|SOT-?(223|89)|DFN|SON|QFN',package['name'])
        case['cond'] = '; '.join(x for x in (case['cond'],'junction to case'+('' if metal else ', face not stated')) if x)
    whole = first+''.join(text(pdf,i) for i in range(2,page_count(pdf)+1))
    code = part.get('printed',mpn)
    if code not in whole:
        raise ValueError(f'{mpn}: {code} is not in the data sheet')
    if part.get('order'):
        notes.append(part['order'])
    equations = {k:dict(src='ds',method='text',**v) for k,v in part.get('equations',{}).items()}
    out = 'adjustable output' if vout is None else f"{'-' if f.get('polarity')=='N' else ''}{vout:g} V fixed output"
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'regulator'},**({'polarity':f['polarity']} if 'polarity' in f else {}),status='research record',
               summary=f"{mpn.split('/')[0].split('#')[0]}: {f['summary'].format(out=out)}, {package['name']}.",family=f['family'],
               variants=[dict(mpn=q['mpn'],note='this record' if q is part else 'own record') for q in f['parts']],
               sources=sources,params=params,curves=curves,equations=equations,models=models,ambiguities=doubts,notes=notes,package=package)
    rec = {k:v for k,v in rec.items() if v}
    why = {**WHY,**({'tj_max_C':ONLY_ABSOLUTE} if 'tj_abs_max_C' in params else {}),**({'cout_esr_mohm':ESR[f['family']]} if f['family'] in ESR else {}),**f.get('gaps',{}),**part.get('gaps',{})}
    have = json.loads(json.dumps(rec))
    gaps = []
    for k in partlib.missing(have):
        if k not in why:
            raise ValueError(f'{mpn}: {k} is missing and no reason is given')
        gaps.append(dict(key=k,reason=why[k]))
    rec['gaps'] = gaps+[dict(key=k,reason=v) for k,v in extra.items()]+[STOCK]
    return json.loads(json.dumps(rec))


# ---------------------------------------------------------------- the parts
SOT25 = 'IN GND EN NC OUT'
DUAL_D = ('SOT-25 (SOT-23-5)',14,dual(5,2.4,.95,.8,.55,left=3),'3.20 1.60 0.55 0.80 2.40 0.95')
LOW = 'the sheet lists the dropout of this voltage as a constant because the input may not go below 2.5 V; it is not a property of the pass transistor'
fam(file='C51118',maker='Diodes Incorporated',family='AP2112',rev='DS39724 Rev. 2 - 2',pins=SOT25,pkg=DUAL_D,
 summary='600 mA CMOS low-dropout regulator with enable and output discharge, {out}, 2.5-6 V input, 55 uA quiescent current',
 rows='''vin_V|3|2.5//6.0|1|recommended operating conditions
vin_abs_max_V|3|//6.5|1|supply voltage
tj_max_C|3|//150|1|absolute maximum junction temperature; the sheet recommends TA -40 to 85 C and gives no recommended junction limit
theta_ja_K_W|3|/184/|1|SOT25, no heatsink''',
 parts=[dict(mpn=f'AP2112K-{v}TRG1',v=v,rows=f'''vout_V|{p}|98.5%,101.5%|1|1 to 30 mA, TA 25 C, VIN {vin} V
iout_max_A|{p}|600//|0.001|guaranteed minimum of the maximum output current
load_regulation_mV_A|{p}|/0.2/1|10*V|1 to 600 mA|%/A
line_regulation_mV_V|{p}|/0.02/0.1|10*V|30 mA, up to VIN 6 V|%/V
quiescent_uA|{p}|/55/80|1|no load, TA 25 C
current_short_A|{p}|/50/|0.001|output shorted; the limit folds back to this
psrr@100|{p}|/65/|1|100 mA, 0.5 Vpp ripple, VIN {vin} V
psrr@1000|{p}|/65/|1|100 mA, 0.5 Vpp ripple, VIN {vin} V
en_high_V|{p}|1.5//6.0|1|regulator on
en_low_V|{p}|0//0.4|1|regulator off
tsd_C|{p}|/160/|1|junction temperature rising
theta_jc_K_W|{p}|/96/|1|SOT25
cout_min_uF|1|/1.0/|1|stable with 1.0 uF of ceramic, tantalum or aluminium (features); the sheet states no lower limit
'''+'\n'.join(f'dropout@{a}|{p}|{d}|1|TA 25 C' for a,d in drop),
  **(dict(notes=[LOW]) if v<2 else dict(figures=[
   dict(kind='dropout',page=10,index=4,frame=(.6,350),end=(.5836,252.7),how='chains',read=dict(strokes=.6),cond='25 C',title='dropout voltage vs. output current, 25 C curve'),
   ]+([dict(kind='ground',page=10,index=5,frame=(.6,260),end=(.6008,213),cond='-40 C curve; the 25 and 85 C curves lie on it',title='ground current vs. output current')])) if v==3.3 else {}))
  for v,p,vin,drop in ((1.2,4,2.5,((.01,'/1000/1300'),(.3,'/1000/1300'),(.6,'/1000/1300'))),(1.8,5,2.8,((.01,'/500/700'),(.3,'/500/700'),(.6,'/500/700'))),
   *((v,p,vin,((.01,'/5/8'),(.3,'/125/200'),(.6,'/250/400'))) for v,p,vin in ((2.5,6,3.5),(2.6,7,3.6),(3.3,8,4.3))))],
 notes=['The current limit folds back: about 50 mA into a short, so a load that draws more while the output is low can keep the part from starting.'])

fam(file='C156285',maker='Diodes Incorporated',family='AP2127',rev='DS36478 Rev. 7 - 2',pins=SOT25,
 pkg=('SOT-23-5',22,dual(5,2.6,.95,1.0,.7,left=3),'3.600 1.600 0.700 1.000 0.950'),
 summary='300 mA CMOS low-dropout regulator with shutdown and output discharge, {out}, 2.5-6 V input, 60 uA quiescent current',
 rows='''vin_V|4|2.5//6|1|recommended operating conditions
vin_abs_max_V|4|//6.5|1|input voltage
tj_max_C|13|//125|1|operating junction temperature, thermal consideration text
tj_abs_max_C|4|//150|1|junction temperature
theta_ja_K_W|4|/250/|1|SOT-23-5
theta_jc_K_W|5|/150/|1|SOT-23-5, junction to case; face not stated
iout_max_A|5|300/400/|0.001|VIN = VOUT + 1 V, VOUT at 98 %
load_regulation_mV_A|5|/4/10|1/.299|1 to 300 mA|mV
quiescent_uA|5|/60/90|1|no load, VIN = VOUT + 1 V
current_short_A|5|/50/|0.001|output shorted; the limit folds back to this
psrr@100|5|/68/|1|1 Vpp ripple, VIN = VOUT + 1 V; load current not stated
psrr@1000|5|/68/|1|1 Vpp ripple, VIN = VOUT + 1 V; load current not stated
psrr@10000|5|/54/|1|1 Vpp ripple, VIN = VOUT + 1 V; load current not stated
cout_min_uF|12|1//|1|X7R or X5R ceramic, 1 uF or higher
en_high_V|5|1.5//|1|regulator on
en_low_V|5|//0.5|1|regulator off
tsd_C|5|/165/|1|junction temperature rising''',
 figures=[dict(kind='esr_max',page=11,points=[(0,50),(.01,50),(.02,75),(.03,75),(.04,200),(.3,200)],axes=(('linear',0,.3),('log',.01,1000)),cond='COUT 1 uF',title='Region of stable COUT ESR vs. output current, COUT 1 uF'),
  dict(kind='esr_min',page=11,points=[(0,.27),(.3,.27)],cond='COUT 1 uF; 0.09 ohm with 4.7 uF',title='Region of stable COUT ESR vs. output current, COUT 1 uF')],
 doubts=[dict(kind='figure',keys=['cout_esr_mohm','cout_min_uF','esr_min_vs_current'],says='p. 12 asks for an X7R or X5R ceramic capacitor of 1 uF or more; the stable region on p. 11 starts at 0.27 ohm with 1 uF and at 0.09 ohm with 4.7 uF, far above the resistance of such a capacitor.',used='both, as printed; the figure gives the limits in cout_esr_mohm')],
 parts=[dict(mpn=f'AP2127K-{v}TRG1',v=float(v),rows=f'''vout_V|5|98%,102%|1|1 to 300 mA, TA 25 C
line_regulation_mV_V|5|/0.5/5|1/(6-V-.5)|30 mA, VIN from VOUT + 0.5 V to 6 V|mV
dropout@0.3|5|{d}|1|TA 25 C''',**(dict(notes=['The dropout row of this voltage reflects the 2.5 V minimum input.']) if float(v)<2 else {}),
  **(dict(figures=[dict(kind='dropout',page=9,index=1,frame=(.3,.26),end=(.2999,.2004),how='chains',read=dict(strokes=.6),scale=(1,1000),cond='25 C, output 3.3 V',title='dropout voltage vs. output current, 25 C curve'),
   dict(kind='ground',page=8,index=2,frame=(.3,115),end=(.3,105),cond='-40 C curve, output 3.3 V; the 25 C curve is drawn dashed close to it',title='quiescent current vs. output current')]) if v=='3.3' else {}))
  for v,d in (('1.2','/1200/1300'),('1.5','/900/1000'),('1.8','/600/700'),('2.5','/170/300'),('2.8','/170/300'),('3.0','/170/300'),('3.3','/170/300'))]
 +[dict(mpn='AP2127K-ADJTRG1',pins='IN GND EN ADJ OUT',rows='''reference_V|5|0.784/0.8/0.816|1|1 to 300 mA, VIN = VOUT + 1 V
vout_V|5|0.8//4.75|1|from the reference to the highest voltage the sheet characterises
dropout@0.3|5|/170/300|1|TA 25 C, outputs of 2.5 V and more; lower outputs are held by the 2.5 V minimum input''',
  gaps=dict(line_regulation_mV_V='5 mV max (0.5 mV typ) from VOUT + 0.5 V to 6 V at 30 mA (p. 5): per volt it depends on the output that is set'),
  equations=dict(output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2), R1 from V_OUT to ADJ, R2 from ADJ to ground, 5 to 200 kohm',loc='p. 12 adjustable operation',check='R1 7.5 kohm, R2 15 kohm: 1.2 V, as in the table of the sheet')))],
 notes=['The current limit folds back to about 50 mA into a short.'])

AMS = {1.5:(3,'1.455/1.500/1.545','/0.6/6',2,'/6/20'),1.8:(3.3,'1.746/1.800/1.854','/0.6/6',2,'/6/20'),2.5:(4,'2.425/2.500/2.575','/0.6/6',2,'/6/20'),
       2.85:(4.35,'2.7645/2.850/2.9355','/0.6/6',3,'/6/20'),3.3:(4.8,'3.201/3.300/3.399','/1.0/10',3,'/7/25'),5.0:(6.5,'4.850/5.000/5.150','/1.0/10',3,'/10/35')}
fam(file='C6186',maker='Advanced Monolithic Systems',family='AMS1117',rev='AMS1117; undated',pins='GND OUT IN',tab='OUT',
 pkg=('SOT-223',1,None,'the sheet has the package outline and no land pattern'),
 summary='1 A bipolar low-dropout regulator, 1.1 V dropout, {out}, 15 V input, needs a 22 uF tantalum output capacitor',
 rows='''vin_abs_max_V|2|//15|1|input voltage
iout_max_A|1|//1|1|features; dropout and load regulation are specified to 0.8 A only
current_limit_A|3|900/1,100/1,500|0.001|VIN - VOUT 1.5 V
tj_max_C|2|-40//125|1|operating junction temperature
theta_ja_K_W|2|/90/|1|SOT-223 soldered to copper over a ground plane; 46 to more than 90 with the copper area
theta_jc_K_W|3|/15/|1|all packages
dropout@0.8|3|/1.1/1.3|1000|output 1 % low|V
cout_min_uF|4|22//|1|solid tantalum; stable for all operating conditions''',
 parts=[dict(mpn=f'AMS1117-{v}',v=v,rows=f'''vout_V|2|{o}|1|over the operating temperature range, no load
line_regulation_mV_V|2|{l}|1/10.5|VIN - VOUT 1.5 to 12 V, over temperature|mV
load_regulation_mV_A|{p}|{d}|1/.8|0 to 0.8 A, over temperature|mV
quiescent_uA|3|/5/11|1000|VIN - VOUT 1.5 V
psrr@120|3|60/{68 if v==5 else 72}/|1|1 A, 22 uF tantalum''') for v,(vin,o,l,p,d) in AMS.items()]
 +[dict(mpn='AMS1117',printed='AMS1117',pins='ADJ OUT IN',rows='''reference_V|2|1.2125/1.250/1.2875|1|between OUT and ADJ, over temperature
vout_V|2|1.250//|1|the reference; the upper end is the input less the dropout
iout_min_mA|3|/5/10|1|minimum load for regulation
adjust_current_uA|3|/55/120|1|over temperature
psrr@120|3|60/75/|1|1 A, VIN - VOUT 3 V, 22 uF tantalum, 10 uF at ADJ''',
  gaps=dict(line_regulation_mV_V='0.2 % max over VIN - VOUT 1.5 to 12 V (p. 2): in mV/V it depends on the output that is set',
            load_regulation_mV_A='0.4 % max from 10 mA to 0.8 A (p. 2): in mV/A it depends on the output that is set',
            quiescent_uA='an adjustable part has no ground pin; the minimum load is iout_min_mA and the ADJ current adjust_current_uA'),
  equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 55 uA typ',loc='p. 4 figure 2',check='R1 125 ohm, R2 205 ohm: 1.25*(1 + 1.64) + 0.011 = 3.31 V (computed)')))],
 gaps=dict(vin_V=VIN_ABSOLUTE+'it tests up to 12 V above the output (p. 2)',cout_esr_mohm='the sheet asks for solid tantalum and gives no resistance range; do not assume that a ceramic capacitor is stable'))

LD = {1.2:(9,'1.140/1.20/1.260','/0.035/0.2','10*V/12.25','%','/0.1/0.4','10*V/.79'),1.8:(10,'1.76//1.84','/1/6','1/4.7','mV','/1/10','1/.8'),2.5:(11,'2.45//2.55','/1/6','1/6.1','mV','/1/10','1/.8'),
      3.3:(12,'3.235//3.365','/1/6','1/10.25','mV','/1/10','1/.8'),5.0:(13,'4.9//5.1','/1/10','1/8.5','mV','/1/15','1/.8')}
LDROWS = '''vin_V|{p}|//15|1|operating input voltage
iout_max_A|{p}|800//|0.001|guaranteed output current
current_limit_A|{p}|800/950/1300|0.001|VIN - VOUT 5 V, TJ 25 C
dropout@0.1|{p}|/1/1.1|1000|TJ 0 to 125 C|V
dropout@0.5|{p}|/1.05/1.15|1000|TJ 0 to 125 C|V
dropout@0.8|{p}|/1.10/1.2|1000|TJ 0 to 125 C|V
psrr@120|{p}|60/75/|1|40 mA, 1 Vpp ripple, TJ 25 C
'''
fam(file='C86781',maker='STMicroelectronics',family='LD1117',rev='DocID2572 Rev 33',pins='GND OUT IN',tab='OUT',
 pkg=('SOT-223',7,None,'the land pattern was not taken from the sheet'),
 summary='800 mA bipolar low-dropout regulator, 1.1 V dropout, {out}, 15 V input',
 rows='''vin_abs_max_V|7|//15|1|DC input voltage; 18 V with less than 20 mA at the output
tj_max_C|7|0//125|1|standard version; the C version starts at -40 C
theta_ja_K_W|7|/110/|1|SOT-223
theta_jc_K_W|7|/15/|1|SOT-223
cout_min_uF|1|10//|1|a common 10 uF minimum capacitor is needed for stability''',
 parts=[dict(mpn=f'LD1117S{int(v*10)}TR',v=v,rows=LDROWS.format(p=p)+f'''vout_V|{p}|{o}|1|10 or 0 to 800 mA, TJ 0 to 125 C
line_regulation_mV_V|{p}|{l}|{lk}|over the specified input span, TJ 0 to 125 C|{u}
load_regulation_mV_A|{p}|{d}|{dk}|to 800 mA, TJ 0 to 125 C|{u}
'''+('iout_min_mA|9|/2/5|1|minimum load for regulation' if v==1.2 else f'quiescent_uA|{p}|/5/10|1000|TJ 0 to 125 C'),
  gaps=dict(quiescent_uA='this version is built like the adjustable one: the sheet gives a minimum load current (iout_min_mA) and no quiescent current') if v==1.2 else {})
  for v,(p,o,l,lk,u,d,dk) in LD.items()]
 +[dict(mpn='LD1117STR',pins='ADJ OUT IN',rows=LDROWS.format(p=14)+'''reference_V|14|1.225//1.275|1|between OUT and ADJ, 10 to 800 mA, TJ 0 to 125 C
vout_V|14|1.25//|1|the reference; the upper end is the input less the dropout
iout_min_mA|14|/2/5|1|VIN 15 V, minimum load for regulation
adjust_current_uA|14|/60/120|1|VIN up to 15 V''',
  gaps=dict(line_regulation_mV_V='0.2 % max over VIN - VOUT 1.5 to 13.75 V (p. 14): in mV/V it depends on the output that is set',
            load_regulation_mV_A='0.4 % max from 10 to 800 mA (p. 14): in mV/A it depends on the output that is set',
            quiescent_uA='an adjustable part has no ground pin; the minimum load is iout_min_mA and the ADJ current adjust_current_uA'),
  equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + R2*I_ADJ, R1 from OUT to ADJ (normally 120 ohm), R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 60 uA typ',loc='application text, adjustable output',check='R1 120 ohm, R2 200 ohm: 1.25*(1 + 1.667) + 0.012 = 3.35 V (computed)')))])

L78 = {5:(13,'4.75/5/5.25','7//25','/3/100','1/18','/100','62','0.75','2.2',35),12:(18,'11.4/12/12.6','14.5//30','//240','1/15.5','//240','55','0.35','2.2',35),
       6:(14,'5.7/6/6.3','8//25','//120','1/17','//120','59','0.55','2.2',35),8:(15,'7.6/8/8.4','10.5//25','//160','1/14.5','//160','56','0.45','2.2',35),
       9:(17,'8.55/9/9.45','11.5//26','//180','1/14.5','//180','55','0.40','2.2',35),15:(19,'14.25/15/15.75','17.5//30','//300','1/12.5','//300','54','0.23','2.2',35),
       18:(20,'17.1/18/18.9','21//33','//360','1/12','//360','53','0.20','2.1',35),24:(21,'22.8/24/25.2','27//38','//480','1/11','//480','50','0.15','2.1',40)}
fam(file='C310413',maker='STMicroelectronics',family='L78',rev='DS0422 - Rev 36',summary='1.5 A bipolar regulator with 2 V dropout, {out}',
 rows='',
 parts=[dict(mpn=m,v=float(v),pins='IN GND OUT',tab='GND',pkg=k,rows=f'''vin_V|{p}|{vi}|1|input range of the line regulation test, TJ 25 C
vin_abs_max_V|4|//{va}|1|DC input voltage
vout_V|{p}|{o}|1|5 mA to 1 A, TJ 0 to 125 C
iout_max_A|{p}|//1.5|1|load regulation test range; the sheet gives no rated current and limits it by temperature
line_regulation_mV_V|{p}|{l}|{lk}|500 mA, TJ 25 C|mV
load_regulation_mV_A|{p}|//{d.strip("/")}|1/1.495|5 mA to 1.5 A, TJ 25 C|mV
dropout@1|{p}|/2/|1000|TJ 25 C|V
quiescent_uA|{p}|//8|1000|TJ 25 C|mA|maximum; the sheet gives no typical value
current_limit_A|{p}|/{pk}/|1|peak, TJ 25 C; folds back with the input voltage
current_short_A|{p}|/{s}/|1|output shorted, VIN 35 V, TJ 25 C
psrr@120|{p}|{r}//|1|500 mA, TJ 0 to 125 C
iout_min_mA|{p}|//5|1|minimum load for regulation
tj_max_C|4|0//125|1|operating junction temperature
theta_ja_K_W|4|/{ja}/|1|{k[0]}
theta_jc_K_W|4|/{jc}/|1|{k[0]}''',**x) for v,(p,o,vi,l,lk,d,r,s,pk,va) in L78.items() for m,k,ja,jc,x in (
  (f'L78{v:02d}CV',('TO-220',4,None,'through-hole package'),50,5,{}),
  *([('L7805CDT-TR',('DPAK',4,None,'the land pattern was not taken from the sheet'),100,8,{})] if v==5 else []),
  *([(f'L78{v:02d}CD2T-TR',('D2PAK',4,None,'the land pattern was not taken from the sheet'),62.5,3,{})] if v!=18 else []))],
 gaps=dict(cout_min_uF='no output capacitor is needed for stability (p. 22); the tables are specified with 0.1 uF at the output and 0.33 uF at the input'))

XC = {1.8:('1.764/1.836','/45','150/390','350/780',.08,130),3.3:('3.234/3.366','/60','75/350','250/680',.2,100),5.0:('4.900/5.100','/80','50/290','175/600',.25,100)}
fam(file='C5446',maker='Torex Semiconductor',family='XC6206',rev='XC6206; undated',pins='VSS VOUT VIN',pkg=('SOT-23',2,None,'the land pattern was not taken from the sheet'),
 summary='CMOS low-dropout regulator without enable, {out}, 1.8-6 V input, 1 uA supply current',
 rows='''vin_V|4|1.8//6.0|1|electrical characteristics
vin_abs_max_V|3|//7.0|1|input voltage
quiescent_uA|4|/1.0/3.0|1|TA 25 C, no load
pd_W|3|//250|0.001|SOT-23, TA 25 C
line_regulation_mV_V|4|/0.05/0.25|10*V|30 mA, VIN up to 6 V|%/V''',
 parts=[dict(mpn=f'XC6206P{int(v*10)}2MR-G',printed='MR-G',v=v,rows=f'''vout_V|5|{o.replace('/','//')}|1|30 mA, VIN = VOUT + 1 V, TA 25 C, 2 % grade
iout_max_A|5|{int(i*1000)}//|0.001|guaranteed minimum of the maximum output current
load_regulation_mV_A|5|/{l}|1/.099|1 to 100 mA|mV
dropout@0.03|5|/{a}|1|TA 25 C, output 2 % low
dropout@0.1|5|/{b}|1|TA 25 C, output 2 % low
current_short_A|5|/{s}/|0.001|output shorted, VIN = VOUT + 1.5 V; the limit folds back to this''') for v,(o,l,a,b,i,s) in XC.items()],
 notes=['Order code from the scheme on p. 2: output voltage in tenths, 2 for 2 % accuracy, MR-G for SOT-23 without halogen.'],
 gaps=dict(psrr_dB='no ripple rejection in the tables; the figures were not read',psrr_vs_frequency='no ripple rejection in the tables; the figures were not read',
  cout_min_uF='the sheet says only that ceramic capacitors can be used; its test circuits use 1 uF'))

fam(file='C47719',maker='Torex Semiconductor',family='XC6210',rev='ETR0317_006',pins='VIN VSS CE NC VOUT',pkg=('SOT-25',5,None,'the land pattern was not taken from the sheet'),
 summary='700 mA CMOS low-dropout regulator with chip enable, {out}, 1.5-6 V input, 35 uA supply current',
 rows='''vin_V|5|1.5//6.0|1|electrical characteristics
vin_abs_max_V|4|//6.5|1|input voltage
pd_W|4|//250|0.001|SOT-25 in free air, TA 25 C; 0.6 W on the board of the sheet
iout_max_A|5|700//|0.001|guaranteed minimum of the maximum output current
load_regulation_mV_A|5|/15/60|1/.099|1 to 100 mA|mV
line_regulation_mV_V|5|/0.01/0.20|10*V|30 mA|%/V
quiescent_uA|5|/35/55|1|B type, no load
current_limit_A|5|700/800/|0.001|VIN = VOUT + 1 V
current_short_A|5|/50/|0.001|output shorted; the limit folds back to this
psrr@1000|5|/60/|1|30 mA, 0.5 Vpp ripple
cout_min_uF|9|1.0//|1|outputs of 1.8 to 5 V
en_high_V|5|1.3//6.0|1|regulator on
en_low_V|5|//0.25|1|regulator off
theta_ja_K_W|22|/166.67/|1|SOT-25 on the 40 x 40 mm board of the sheet, half of it copper on both faces
tj_max_C|22|//125|1|the junction limit behind the power ratings of that board''',
 parts=[dict(mpn='XC6210B332MR-G',printed='XC6210',v=3.3,rows='''vout_V|7|3.234//3.366|1|30 mA, VIN = VOUT + 1 V, TA 25 C
dropout@0.03|7|/15.0/23.0|1|TA 25 C, output 2 % low
dropout@0.1|7|/50.0/75.0|1|TA 25 C, output 2 % low''')],
 notes=['Order code from the scheme on p. 3: B is an active-high enable without pull-down, then the voltage in tenths and the package.'])

fam(file='C622474',maker='Microchip Technology',family='MIC5501/2/3/4',rev='DS20006006B',pins=SOT25,
 pkg=('SOT-23-5',16,dual(5,2.6,.95,1.0,.66,left=3),''),
 summary='300 mA CMOS low-dropout regulator with enable and output discharge, {out}, 2.5-5.5 V input, 38 uA ground current',
 rows='''vin_V|3|2.5//5.5|1|operating ratings
vin_abs_max_V|3|//6|1|supply voltage
vout_V|3|±3.0%|1|TJ -40 to 125 C
iout_max_A|3|//300|0.001|load regulation and dropout test range
line_regulation_mV_V|3|/0.02/0.3|10*V|100 uA|%/V
load_regulation_mV_A|3|/8/40|1/.2999|0.1 to 300 mA|mV
dropout@0.15|3|/80/190|1|typ 25 C, max -40 to 125 C
dropout@0.3|3|/160/380|1|typ 25 C, max -40 to 125 C
ground@0|3|/38/55|1|typ 25 C, max -40 to 125 C
ground@0.3|3|/42/65|1|typ 25 C, max -40 to 125 C
psrr@1000|3|/60/|1|1 uF output; the header current 100 uA
current_short_A|3|400/630/900|0.001|output shorted
tj_max_C|5|-40//125|1|operating junction temperature
theta_ja_K_W|5|/253/|1|SOT-23-5
cout_min_uF|10|1//|1|required for stability, low-ESR ceramic
en_high_V|3|1.2//|1|logic high
en_low_V|3|//0.2|1|logic low''',
 parts=[dict(mpn=f'MIC5504-{v}YM5-TR',v=float(v),printed='MIC5504-') for v in ('1.2','1.8','2.5','2.8','3.3')],
 notes=['Order code from the identification scheme: MIC5504, voltage, Y for the junction range, M5 for SOT-23-5, TR for 3000 on a reel.',
        'The lands are read from the drawing on p. 16, which is a picture: 0.66 x 1.00 mm pads, pitch 0.95 mm, rows 2.60 mm apart. Below 2.5 V output the 2.5 V minimum input sets the headroom.'])

M52 = '''vin_V|{p}|2.5//{hi}|1|operating ratings
vin_abs_max_V|{p}|-20//20|1|supply input voltage
tj_max_C|{p}|-40//125|1|junction temperature
'''
fam(file='C29613',maker='Microchip Technology (Micrel)',family='MIC5219',rev='M0371-061809',pins='IN GND EN BYP OUT',pkg=('SOT-23-5',2,None,'the land pattern was not taken from the sheet'),
 summary='500 mA peak bipolar low-dropout regulator with enable and reference bypass, {out}, 2.5-12 V input, 80 uA ground current',
 rows=M52.format(p=4,hi=12)+'''vout_V|4|±2%|1|TJ -40 to 125 C
iout_max_A|4|//500|0.001|peak; the sheet limits continuous current to what the package can dissipate, 150 to 200 mA as a guide
line_regulation_mV_V|4|/0.009/0.1|10*V|VIN from VOUT + 1 V to 12 V, max over temperature|%/V
load_regulation_mV_A|4|/0.05/0.7|10*V/.4999|0.1 to 500 mA, max over temperature|%
dropout@0.0001|4|/10/80|1|typ 25 C, max over temperature
dropout@0.05|4|/115/250|1|typ 25 C, max over temperature
dropout@0.15|4|/175/400|1|typ 25 C, max over temperature
dropout@0.5|4|/350/600|1|typ 25 C, max over temperature
ground@0.0001|4|/80/170|1|typ 25 C, max over temperature
ground@0.05|4|/350/900|1|typ 25 C, max over temperature
ground@0.15|4|/1.8/3.0|1000|typ 25 C, max over temperature|mA
ground@0.5|4|/12/25|1000|typ 25 C, max over temperature|mA
psrr@120|4|/75/|1|100 uA
current_short_A|4|/700/1000|0.001|output shorted
theta_ja_K_W|9|/220/|1|SOT-23-5, recommended minimum footprint; 170 with one square inch of 2 oz copper
theta_jc_K_W|9|/130/|1|SOT-23-5
cout_esr_mohm|9|//1|1000|about 1 ohm or less; the sheet warns that ultra-low-ESR capacitors can oscillate|ohm
en_high_V|4|2.0//|1|regulator on
en_low_V|4|//0.4|1|regulator off''',
 parts=[dict(mpn=f'MIC5219-{v}YM5',v=float(v),rows='cout_min_uF|9|'+('22' if float(v)<3 else '1')+'//|1|'+('outputs below 3 V, to limit the start-up overshoot' if float(v)<3 else 'without the bypass capacitor; 2.2 uF with 470 pF at BYP')) for v in ('2.5','2.8','3.0','3.3','5.0')])
fam(file='C37970',maker='Microchip Technology (Micrel)',family='MIC5205',rev='M9999-020806',pins='IN GND EN BYP OUT',pkg=('SOT-23-5',2,None,'the land pattern was not taken from the sheet'),
 summary='150 mA bipolar low-dropout regulator with enable and reference bypass, {out}, 2.5-16 V input, 80 uA ground current',
 rows=M52.format(p=3,hi=16)+'''vout_V|3|±2%|1|TJ -40 to 125 C
iout_max_A|3|//150|0.001|load regulation and dropout test range
line_regulation_mV_V|3|/0.004/0.05|10*V|VIN from VOUT + 1 V to 16 V, max over temperature|%/V
load_regulation_mV_A|3|/0.02/0.5|10*V/.1499|0.1 to 150 mA, max over temperature|%
dropout@0.0001|3|/10/70|1|typ 25 C, max over temperature
dropout@0.05|3|/110/230|1|typ 25 C, max over temperature
dropout@0.1|3|/140/300|1|typ 25 C, max over temperature
dropout@0.15|3|/165/350|1|typ 25 C, max over temperature
ground@0.0001|3|/80/150|1|typ 25 C, max over temperature
ground@0.05|3|/350/800|1|typ 25 C, max over temperature
ground@0.1|3|/600/1500|1|typ 25 C, max over temperature
ground@0.15|3|/1300/2500|1|typ 25 C, max over temperature
psrr@100|3|/75/|1|100 uA
current_short_A|3|/320/500|0.001|output shorted
theta_ja_K_W|8|/220/|1|SOT-23-5, recommended minimum footprint; 170 with square copper
theta_jc_K_W|8|/130/|1|SOT-23-5
cout_min_uF|8|1.0//|1|without the bypass capacitor; 2.2 uF with 470 pF at BYP
cout_esr_mohm|8|//5|1000|about 5 ohm or less; the sheet warns that ultra-low-ESR capacitors can ring|ohm
en_high_V|3|2.0//|1|regulator on
en_low_V|3|//0.4|1|regulator off''',
 parts=[dict(mpn=f'MIC5205-{v}YM5',v=float(v)) for v in ('2.5','2.8','3.0','3.3','3.6','5.0')])

MCP = [('1202',1.2),('1802',1.8),('2502',2.5),('3002',3.0),('3302',3.3),('5002',5.0)]
fam(file='C39051',maker='Microchip Technology',family='MCP1700',rev='DS20001826C',pins='GND VOUT VIN',
 pkg=('SOT-23',18,[['1',-1.15,-.95,1.05,.65],['2',-1.15,.95,1.05,.65],['3',1.15,0,1.05,.65]],''),
 summary='250 mA CMOS low-dropout regulator without enable, {out}, 2.3-6 V input, 1.6 uA quiescent current',
 rows='''vin_V|3|2.3//6.0|1|and at least VOUT + 3 % + dropout
vin_abs_max_V|3|//6.5|1|VDD
vout_V|3|±3.0%|1|TJ -40 to 125 C, 100 uA
load_regulation_mV_A|3|/1.0/1.5|{lr}|0.1 mA to the rated current|%
line_regulation_mV_V|3|/0.75/1.0|10*V|VIN from VOUT + 1 V to 6 V|%/V
quiescent_uA|3|/1.6/4|1|no load
current_limit_A|15|/550/|0.001|typical current limit, 25 C, text
current_short_A|3|/408/|0.001|output shorted, peak within 10 ms
tj_max_C|4|-40//125|1|operating junction temperature
theta_ja_K_W|4|/336/|1|SOT-23, JESD51-7 four-layer board
theta_jc_K_W|4|/110/|1|SOT-23
cout_min_uF|12|1.0//|1|for up to 250 mA
cout_esr_mohm|12|0//2.0|1000|tantalum, electrolytic or ceramic|ohm''',parts=[])
_m = F[-1]
_m['rows'],_rows = '',_m['rows']
_m['parts'] = [dict(mpn=f'MCP1700T-{c}E/TT',v=v,rows=_rows.format(lr='10*V/.2499' if v>=2.5 else '10*V/.1999')+('''
iout_max_A|3|250//|0.001|outputs of 2.5 V and more
dropout@0.25|3|/178/350|1|output 2 % low''' if v>=2.5 else '''
iout_max_A|3|200//|0.001|outputs below 2.5 V
dropout@0.2|3|/150/350|1|output 2 % low; the 2.3 V minimum input also holds''')) for c,v in MCP]
_m['gaps'] = dict(psrr_dB='the table has one value, 44 dB at 100 Hz, for the 1.2 V output only')
_m['notes'] = ['The lands are read from the drawing on p. 18, which is a picture: 0.65 x 1.05 mm pads, pitch 0.95 mm, rows 2.30 mm apart.']
_m['parts'][0]['rows'] += '\npsrr@100|4|/44/|1|50 mA, 100 mVpp ripple, no input capacitor'

NCP = {1.8:('1.760/1.8/1.840','/15/18',18),2.5:('2.450/2.5/2.550','/20/25',25),3.3:('3.235/3.3/3.365','/26/33',33),5.0:('4.900/5/5.100','/40/50',50)}
fam(file='C146799',maker='onsemi',family='NCP1117LP',rev='NCP1117LP; undated',pins='GND OUT IN',pkg=('SOT-223',13,SOT223(3.15,2.0,1.5,3.15,2.0,3.8),''),tab='OUT',
 summary='1 A low-dropout regulator with reduced quiescent current, 1.3 V dropout, {out}, 18 V input',
 rows='''vin_V|1|//18|1|operation up to 18 V input (features); tested to 12 V
vin_abs_max_V|2|-0.3//18|1|DC input voltage
iout_max_A|3|//1|1|load regulation test range
line_regulation_mV_V|3|//0.2|10*V/(12-V-1.5)|10 mA, VOUT + 1.5 V to 12 V, TJ 25 C|%
dropout@1|3|/1.3/1.4|1000|TA 25 C, output 100 mV low|V
current_limit_A|3|1.1//|1|VIN 7 V, TA 25 C
quiescent_uA|3|/550/700|1|VIN 12 V, 10 mA
iout_min_mA|3|/1/5|1|0 to 125 C, guaranteed by design; p. 1 says that the fixed versions need no minimum load
psrr@120|3|/60/|1|1 A, VIN = VOUT + 3 V, 25 uF tantalum
tj_max_C|2|0//125|1|operating junction temperature
tj_abs_max_C|2|-55//150|1|maximum junction temperature
theta_ja_K_W|2|/108/|1|100 x 100 mm board, 1 oz copper
theta_jc_K_W|2|/15/|1|junction to case
cout_min_uF|2|10//|1|for stability
cout_esr_mohm|2|20//20k|1|range for stability|mohm and ohm''',
 figures=[dict(kind='dropout',page=5,index=1,frame=(.9966,1.21),end=(.9963,1.198),scale=(1,1000),cond='TJ 25 C, output 100 mV low, 10 uF at input and output',title='Fig. 11 dropout voltage vs. output current'),
  dict(kind='cout_min',page=5,points=[(.001,48),(.0198,10),(.0332,.97),(.2262,.1014)],axes=(('log',.001,1),('log',.1,100)),uncertainty='corners of a vector figure',cond='least output capacitance for stability, ceramic; VIN 3 V, VOUT 1.25 V, 5 mA to 1 A, 10 uF ceramic at the input, TJ 25 C',title='Fig. 13 output capacitance vs. ESR')],
 doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 1 A and 25 C the table on p. 3 gives 1300 mV typical, figure 11 on p. 5 shows 1198 mV.',used='both, as printed: dropout_mV holds the table, the curve the figure')],
 parts=[dict(mpn=f'NCP1117LPST{n}T3G',v=v,rows=f'''vout_V|3|{o}|1|10 mA, TJ 25 C
load_regulation_mV_A|3|{l}|1/.99|10 mA to 1 A, TJ 25 C|mV''') for v,(o,l,n) in NCP.items()],
 notes=['The lands are read from the drawing on p. 13. The sheet asks for a capacitor with 20 mohm to 20 ohm: a ceramic capacitor alone is below that range.'])

WD = ('WDFN-6 2x2 (511BR)',31,dual(6,1.85,.65,.45,.4,pad=(1.12,1.72)),'')
fam(file='C892821',maker='onsemi',family='NCP730',rev='NCP730; undated',summary='150 mA low-dropout regulator with enable, {out}, 2.7-38 V input, ground current about 1 uA at no load',
 rows='''vin_V|4|2.7//38|1|recommended input voltage
vin_abs_max_V|4|//40|1|VIN
vout_V|4|-1%,+2%|1|TJ -40 to 125 C
iout_max_A|4|//150|0.001|load regulation and dropout test range
line_regulation_mV_V|4|//0.2|10*V/(38-V-1)|VIN from VOUT + 1 V to 38 V|%
load_regulation_mV_A|4|//0.4|10*V/.1499|0.1 to 150 mA|%
dropout@0.15|4|/290/480|1|output 100 mV low
current_limit_A|4|200/280/450|0.001|output 100 mV low
current_short_A|4|200/280/450|0.001|output at 0 V
psrr@10|4|/80/|1|10 mA, VIN = VOUT + 2 V
psrr@10000|4|/70/|1|10 mA, VIN = VOUT + 2 V
psrr@100000|5|/42/|1|10 mA, VIN = VOUT + 2 V
psrr@1000000|5|/48/|1|10 mA, VIN = VOUT + 2 V
tj_max_C|4|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
cout_min_uF|14|1//100|1|effective capacitance
cout_esr_mohm|14|1//200|1|range for stability
en_high_V|5|0.7/0.9/1.05|1|EN threshold, rising''',
 parts=[*(dict(mpn=f'NCP730ASN{n}0T1G',v=v,pins='IN GND EN NC OUT',pkg=('TSOP-5 (483)',30,None,'the footprint on p. 30 was not taken over'),rows='''theta_ja_K_W|4|/142/|1|TSOP-5, JESD51-7 board with 650 mm2 copper
ground@0|4|/1.3/2.5|1|VIN up to 38 V
ground@0.15|4|/325/450|1|TJ -40 to 125 C''') for n,v in (('33',3.3),('50',5.0))),
  *(dict(mpn=f'NCP730BMT{n}0TBG',v=v,pins='OUT NC GND EN PG IN GND',pkg=WD,rows='''theta_ja_K_W|4|/61/|1|WDFN6 2x2, JESD51-7 board with 650 mm2 copper
ground@0|4|/1.8/3.0|1|VIN up to 38 V
ground@0.15|4|/325/450|1|TJ -40 to 125 C''',notes=['The lands are read from the drawing on p. 31.']) for n,v in (('33',3.3),('50',5.0)))],
 notes=['The sheet prints a micro sign as m in places (mA, mF, mW for uA, uF, mohm); the units here follow the context and the feature list.'])

fam(file='C9055',maker='MaxLinear (Exar)',family='SPX3819',rev='Rev. 2.0.2',pins='VIN GND EN BYP VOUT',pkg=('SOT-23-5',3,None,'the land pattern was not taken from the sheet'),
 summary='500 mA bipolar low-dropout regulator with enable and reference bypass, {out}, 2.5-16 V input, 90 uA ground current',
 rows='''vin_V|2|2.5//16|1|operating ratings
vin_abs_max_V|2|-20//20|1|VIN, EN
vout_V|2|±2%|1|TJ -40 to 125 C
iout_max_A|2|//500|0.001|load regulation and dropout test range
line_regulation_mV_V|2|/0.04/0.2|10*V|VIN from VOUT + 1 V, max over temperature|%/V
load_regulation_mV_A|2|/0.05/0.4|10*V/.4999|0.1 to 500 mA|%
ground@0.0001|2|/90/190|1|typ 25 C, max over temperature
ground@0.05|2|/250/900|1|typ 25 C, max over temperature
ground@0.15|2|/1.0/2.5|1000|typ 25 C, max over temperature|mA
ground@0.5|2|/6.5/30.0|1000|typ 25 C, max over temperature|mA
psrr_dB|2|/70/|1|no frequency or load is given
current_short_A|3|/800/950|0.001|output shorted; max over temperature
tj_max_C|2|-40//125|1|operating junction temperature
theta_ja_K_W|2|/191/|1|SOT-23-5
en_high_V|3|2//|1|regulator on
en_low_V|3|//0.4|1|regulator off''',
 parts=[dict(mpn=f"SPX3819M5-L-{str(v).replace('.','-')}/TR",v=v,
   rows='' if v<=2 else '''dropout@0.0001|2|/10/80|1|typ 25 C, max over temperature
dropout@0.05|2|/125/250|1|typ 25 C, max over temperature
dropout@0.15|2|/180/450|1|typ 25 C, max over temperature
dropout@0.5|2|/340/700|1|typ 25 C, max over temperature''',
   gaps={k:'the dropout rows do not apply to outputs of 2 V or less (p. 3 note 2); the input must be at least 2.5 V' for k in ('dropout_mV','dropout_vs_current')} if v<=2 else {}) for v in (1.8,2.5,3.0,3.3,5.0)],
 gaps=dict(cout_min_uF='an output capacitor is required for stability and its value depends on the circuit and the load current: 2.2 uF of aluminium works in most, often 1 uF of tantalum (p. 7); no minimum is guaranteed',
  psrr_at_Hz='the sheet prints 70 dB without a frequency'))

RT = 'the package drawing was not taken over'
fam(file='C841192',maker='Richtek Technology',family='RT9080',rev='DS9080-05',pins=SOT25,pkg=('TSOT-23-5',2,None,RT),
 summary='600 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.2-5.5 V input, 2 uA quiescent current',
 rows='''vin_V|4|1.2//5.5|1|recommended operating conditions
vin_abs_max_V|4|//6.5|1|VIN
vout_V|4|±2%|1|1 mA, TA 25 C
iout_max_A|5|//600|0.001|load regulation and dropout test range
quiescent_uA|4|/2/4|1|no load, TA 25 C
line_regulation_mV_V|5|/0.13/0.35|10*V/3.7|1 mA, VIN 1.8 to 5.5 V|%
load_regulation_mV_A|5|/0.5/1|10*V/.599|1 to 600 mA|%
psrr@1000|5|/75/|1|VIN 3 V, VOUT 2.5 V, 50 mA, 1 uF
current_limit_A|5|610/1100/|0.001|output at 90 %
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/230.6/|1|TSOT-23-5, JESD51-7 four-layer board
theta_jc_K_W|4|/21.8/|1|TSOT-23-5
cout_min_uF|3|1//|1|effective capacitance
cout_esr_mohm|11|1//|1|the sheet gives the minimum and no maximum
en_high_V|5|0.9//|1|VIN 5 V
en_low_V|5|//0.4|1|VIN 5 V''',
 parts=[dict(mpn=f'RT9080-{n}GJ5',v=v,printed='RT9080',rows=f'dropout@0.6|4|{d}|1000|TA 25 C, output 2 % low|V',
  figures=([dict(kind='ground',page=7,index=5,frame=(1001.9,899.6),end=(603.4,768.2),scale=(.001,1),cond='VOUT 3.3 V, VIN 4.3 V, TA 25 C; the curves at -40 and 65 C lie within 3 % at full load',title='ground current vs. load current')] if v==3.3 else [])
   +([dict(kind='psrr',page=10,index=0,frame=(999513,100),end=(9.438e5,-29.52),scale=(1,-1),cond='VIN 3.3 V, VOUT 2.8 V, 1 uF, 50 mA',title='PSRR vs. frequency')] if v==2.8 else []))
  for n,v,d in (('12',1.2,'/0.71/1.03'),('18',1.8,'/0.57/0.83'),('28',2.8,'/0.36/0.63'),('33',3.3,'/0.31/0.53'))],
 notes=['Order code from the ordering information: two digits for the output voltage, G for the finish, J5 for TSOT-23-5.'])

fam(file='C47773',maker='Richtek Technology',family='RT9013',rev='DS9013-10',pins=SOT25,pkg=('SOT-23-5',1,None,RT),
 summary='500 mA CMOS low-dropout regulator with enable, {out}, 2.2-5.5 V input, 25 uA quiescent current',
 rows='''vin_V|3|2.2//5.5|1|recommended operating conditions
vin_abs_max_V|3|//6|1|supply input voltage
vout_V|3|±2%|1|10 mA, TA 25 C
quiescent_uA|3|/25/50|1|VEN 5 V, no load
line_regulation_mV_V|4|/0.01/0.2|10*V|1 mA, VIN from VOUT + 0.5 V to 5.5 V|%/V
psrr@10000|4|/50/|1|100 mA|dB|printed as -50 dB
tj_max_C|3|-40//125|1|recommended operating conditions
theta_ja_K_W|3|/250/|1|SOT-23-5, JESD51-3 low-conductivity board
theta_jc_K_W|3|/25/|1|SOT-23-5
cout_min_uF|8|1//|1|ceramic
cout_esr_mohm|8|5//|1|more than, ceramic
en_high_V|4|1.6//5.5|1|logic high
en_low_V|4|0//0.6|1|logic low''',
 figures=[dict(kind='esr_max',page=8,points=[(0,100),(.037,23.4),(.05,17.3),(.062,15.6),(.075,15.6),(.1,17.3),(.25,17.3),(.3,16.4)],axes=(('linear',0,.3),('log',.001,100)),cond='COUT 1 uF; the axis prints 0 where 10 belongs',title='Figure 1 region of stable COUT ESR vs. load current'),
  dict(kind='esr_min',page=8,points=[(0,.005),(.3,.005)],cond='COUT 1 uF',title='Figure 1 region of stable COUT ESR vs. load current')],
 parts=[dict(mpn=f'RT9013-{n}GB',v=v,printed='RT9013',rows=r,figures=f) for n,v,r,f in (
  ('18',1.8,'''iout_max_A|3|//400|0.001|load regulation test range for VIN 2.2 to 2.7 V; 500 mA from 2.7 V
load_regulation_mV_A|3|//0.6|10*V/.399|1 to 400 mA, VIN 2.2 to 2.7 V|%
dropout@0.4|3|/160/320|1|VIN 2.2 to 2.7 V, output 100 mV low
current_short_A|3|0.4/0.5/0.85|1|output shorted, VIN 2.2 to 2.6 V''',[]),
  *((n,v,'''iout_max_A|3|//500|0.001|load regulation test range for VIN 2.7 to 5.5 V
load_regulation_mV_A|3|//1|10*V/.499|1 to 500 mA, VIN 2.7 to 5.5 V|%
dropout@0.5|3|/250/400|1|VIN 2.7 to 5.5 V, output 100 mV low
current_short_A|3|0.5/0.6/0.85|1|output shorted, VIN 2.7 to 5.5 V''',
   [dict(kind='dropout',page=5,index=i,frame=(500,350),end=e,how='colour',read=dict(crossing=True),scale=(.001,1),tail=[(.5,231.)] if v==3.3 else [],cond=f'VOUT {v} V, 25 C'+('; the point at 0.5 A is read by eye' if v==3.3 else ''),title='dropout voltage vs. load current')]) for n,v,i,e in (('25',2.5,3,(500,247.7)),('33',3.3,2,(400.4,184.1)))))],
 notes=['Order code from the ordering information: two digits for the output voltage, G for the finish, B for SOT-23-5.'])

fam(file='C82942',maker='Nanjing Micro One Electronics',family='ME6211',rev='V14',pins='VIN VSS CE NC VOUT',pkg=('SOT23-5',4,None,RT),
 summary='CMOS low-dropout regulator with chip enable, {out}, 2-6 V input, 40-60 uA supply current',
 rows='''vin_V|1|2//6.0|1|operating voltage range (features); line regulation is tested to 6.5 V
vin_abs_max_V|5|//6.5|1|input voltage
pd_W|5|//300|0.001|SOT23''',
 parts=[dict(mpn='ME6211C33M5G-N',printed='ME6211C33',v=3.3,rows='''vout_V|8|0.98x,1.02x|1|30 mA, VIN = VOUT + 1 V, TA 25 C
iout_max_A|8|//500|0.001|maximum output current, VIN = VOUT + 1 V; a single number, not marked as a guarantee
load_regulation_mV_A|8|/9/|1/.099|1 to 100 mA|mV
dropout@0.1|8|/120/|1|TA 25 C
dropout@0.2|8|/260/|1|TA 25 C
quiescent_uA|8|/60/|1|VIN = VOUT + 1 V
line_regulation_mV_V|8|/0.05/|10*V|40 mA|%/V
en_high_V|8|1.0//|1|start up
en_low_V|9|//0.5|1|shut down
psrr@1000|9|/70/|1|10 mA, 1 Vpp ripple
psrr@10000|9|/62/|1|100 mA, 1 Vpp ripple
current_short_A|9|/150/|0.001|output shorted, VIN = VOUT + 1 V; the limit folds back to this'''),
  dict(mpn='ME6211C30M5G-N',printed='ME6211C30',v=3.0,rows='''vout_V|8|0.98x,1.02x|1|30 mA, VIN = VOUT + 1 V, TA 25 C
iout_max_A|8|//500|0.001|maximum output current, VIN = VOUT + 1 V; a single number, not marked as a guarantee
load_regulation_mV_A|8|/8/|1/.099|1 to 100 mA|mV
dropout@0.1|8|/100/|1|TA 25 C
dropout@0.2|8|/210/|1|TA 25 C
quiescent_uA|8|/60/|1|VIN = VOUT + 1 V
line_regulation_mV_V|8|/0.05/|10*V|40 mA|%/V
en_high_V|8|1.0//|1|start up
en_low_V|8|//0.5|1|shut down
psrr@1000|8|/70/|1|10 mA, 1 Vpp ripple
psrr@10000|8|/62/|1|100 mA, 1 Vpp ripple
current_short_A|8|/120/|0.001|output shorted, VIN = VOUT + 1 V; the limit folds back to this'''),
  dict(mpn='ME6211C25M5G-N',printed='ME6211C25',v=2.5,rows='''vout_V|7|0.98x,1.02x|1|30 mA, VIN = VOUT + 1 V, TA 25 C
iout_max_A|7|//400|0.001|maximum output current, VIN = VOUT + 1 V; a single number, not marked as a guarantee
load_regulation_mV_A|7|/9/|1/.099|1 to 100 mA|mV
dropout@0.1|7|/110/|1|TA 25 C
dropout@0.2|7|/220/|1|TA 25 C
quiescent_uA|7|/40/|1|VIN = VOUT + 1 V
line_regulation_mV_V|7|/0.04/|10*V|40 mA|%/V
en_high_V|7|1.0//|1|start up
en_low_V|7|//0.5|1|shut down
psrr@1000|7|/70/|1|10 mA, 1 Vpp ripple
psrr@10000|7|/62/|1|100 mA, 1 Vpp ripple
current_short_A|7|/120/|0.001|output shorted, VIN = VOUT + 1 V; the limit folds back to this''')],
 notes=['The junction limit is not stated: the sheet prints an operating temperature range up to 150 C.'],
 gaps=dict(cout_min_uF='the tables are specified with 1 uF at input and output; the sheet states no minimum'))

fam(file='C71136',maker='Unisonic Technologies',family='78LXX',rev='QW-R101-001.R',pins='OUT GND IN',pkg=('SOT-89',1,None,RT),
 summary='100 mA bipolar regulator with 1.7 V dropout, {out}, 7-20 V input',
 rows='''vin_V|3|7//20|1|range of the output voltage test
vin_abs_max_V|3|//30|1|outputs of 5 to 9 V
vout_V|3|4.75//5.25|1|1 to 40 mA, VIN 7 to 20 V, TJ 0 to 150 C
iout_max_A|3|//100|0.001|absolute maximum output current; load regulation is tested up to it
line_regulation_mV_V|3|/8/150|1/13|VIN 7 to 20 V, 40 mA, TJ 25 C|mV
load_regulation_mV_A|3|/15/60|1/.099|1 to 100 mA, TJ 25 C|mV
quiescent_uA|3|/2.0/5.5|1000|VIN 10 V, no load, TJ 25 C|mA
psrr@120|3|41/80/|1|VIN 8 to 20 V, 40 mA, TJ 25 C
dropout@0.04|3|/1.7/|1000|TJ 25 C; the load is the 40 mA of the table heading|V
pd_W|3|//350|0.001|SOT-89
tj_max_C|3|//150|1|junction temperature, absolute maximum''',
 parts=[dict(mpn='78L05G-AB3-R',printed='78LXX',v=5.0)],
 notes=['Order code from the ordering information on p. 1: G for halogen free, AB3 for SOT-89, R for tape and reel.'],
 gaps=dict(current_limit_A='the sheet gives no current limit',cout_min_uF='the tables are specified with 0.1 uF at the output (0.33 uF at the input); the sheet states no minimum'))

fam(file='C514420',maker='Analog Devices',family='LT3045',rev='Rev. B',pins='IN IN EN/UV PG ILIM PGFB SET GND OUTS OUT GND',pkg=('DFN-10 3x3 (DD)',2,None,RT),
 summary='500 mA low-noise, high-PSRR low-dropout regulator set by one resistor, {out} 0-15 V, 2-20 V input, needs a 10 uF ceramic output capacitor',
 rows='''vin_V|3|2//20|1|over the full operating temperature range
vin_abs_max_V|2|-22//22|1|IN
vout_V|3|0//15|1|VIN above VOUT
set_current_uA|3|98/100/102|1|SET pin, VIN 2 to 20 V, 1 to 500 mA, over the full operating temperature range
offset_mV|3|-2//2|1|VOUT less VSET, over the full operating temperature range
iout_max_A|3|//500|0.001|test range of the output voltage
line_regulation_mV_V|3|/0.5/3|0.001|of the offset; the SET current adds 0.5 typ, 2 max nA/V times the SET resistor|uV/V
load_regulation_mV_A|3|/0.1/0.5|1/.499|1 to 500 mA, of the offset|mV
dropout@0.05|3|/220/330|1|output 1 % low, max over temperature
dropout@0.3|3|/220/350|1|output 1 % low, max over temperature
dropout@0.5|3|/260/450|1|output 1 % low, max over temperature
ground@0.00001|3|/2.2/|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.001|3|/2.4/4|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.05|3|/3.5/5.5|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.1|3|/4.3/7|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.5|3|/15/25|1000|VIN at the nominal output voltage, the worst case|mA
psrr@120|3|/117/|1|500 mA, VIN - VOUT 2 V, output 1.3 V or more, 10 uF, CSET 4.7 uF
psrr@10000|3|/90/|1|500 mA, VIN - VOUT 2 V, output 1.3 V or more, 10 uF, CSET 0.47 uF
psrr@100000|3|/77/|1|500 mA, VIN - VOUT 2 V, output 1.3 V or more, 10 uF, CSET 0.47 uF
psrr@1000000|3|/76/|1|500 mA, VIN - VOUT 2 V, output 1.3 V or more, 10 uF, CSET 0.47 uF
psrr@10000000|3|/53/|1|500 mA, VIN - VOUT 2 V, output 1.3 V or more, 10 uF, CSET 0.47 uF
en_high_V|3|1.18/1.24/1.32|1|EN/UV trip point, rising
en_hysteresis_mV|3|/130/|1|EN/UV trip point
current_short_A|4|570/710/850|0.001|VIN 2 V, output shorted; 330 mA typ at VIN 20 V
tj_max_C|2|-40//125|1|E and I grade
theta_ja_K_W|2|/34/|1|DD package
theta_jc_K_W|2|/5.5/|1|DD package
cout_min_uF|1|10//|1|minimum output capacitor, ceramic, with less than 2 nH of series inductance
cout_esr_mohm|16|//20|1|below, for stability''',
 parts=[dict(mpn='LT3045EDD#PBF',equations=dict(output_setting=dict(expr='V_OUT = I_SET*R_SET, I_SET 100 uA, R_SET from SET to ground',loc='p. 1',check='R_SET 33.2 kohm: 100 uA * 33.2 kohm = 3.32 V (computed)')))])

# ---------------------------------------------------------------- Texas Instruments
TI = 'Texas Instruments'
at = lambda kind,page,index,frame,end,cond,title,**k:dict(kind=kind,page=page,index=index,frame=frame,end=end,scale=k.pop('scale',(.001,1)),cond=cond,title=title,**k)
LMQ = 'an adjustable part has no ground pin; the minimum load is iout_min_mA and the ADJ current adjust_current_uA'
fam(file='lm1117',maker=TI,family='LM1117',pins='GND OUT IN',tab='OUT',pkg='DCY',
 summary='800 mA bipolar low-dropout regulator, 1.2 V dropout, {out}, 15 V input',
 rows='''vin_V|4|//15|1|recommended operating conditions
vin_abs_max_V|4|//20|1|VIN to GND
tj_max_C|4|0//125|1|LM1117; the LM1117I starts at -40 C
theta_ja_K_W|4|/61.6/|1|DCY
theta_jc_K_W|4|/42.5/|1|DCY, case top
iout_max_A|5|//800|0.001|test range of the output voltage
dropout@0.1|6|/1.1/1.2|1000|typ 25 C, max 0 to 125 C, output 100 mV low|V
dropout@0.5|6|/1.15/1.25|1000|typ 25 C, max 0 to 125 C, output 100 mV low|V
dropout@0.8|6|/1.2/1.3|1000|typ 25 C, max 0 to 125 C, output 100 mV low|V
current_limit_A|6|800/1200/1500|0.001|VIN - VOUT 5 V, TJ 25 C
psrr@120|6|60/75/|1|VIN - VOUT 3 V, 1 Vpp ripple, min 0 to 125 C
cout_min_uF|15|10//|1|tantalum; 22 uF when the ADJ pin is bypassed
cout_esr_mohm|15|0.3//22|1000|range for stability|ohm''',
 parts=[dict(mpn=f'LM1117MPX-{v}/NOPB',v=float(v),lib=n,rows=f'''vout_V|5|{o}|1|0 to 800 mA, TJ 0 to 125 C
line_regulation_mV_V|5|/1/{l}|1/{k}|over the input span of the table, max 0 to 125 C|mV
load_regulation_mV_A|5|/1/{d}|1/.8|0 to 800 mA, max 0 to 125 C|mV
quiescent_uA|6|/5/10|1000|VIN up to 15 V, max 0 to 125 C|mA''') for v,n,o,l,k,d in (
   ('1.8','SNOM483','1.746/1.8/1.854',6,'6.8',10),('2.5','SNOM482','2.45/2.5/2.55',6,'6.1',10),('3.3','SNOM488','3.235/3.3/3.365',6,'10.25',10),('5.0','SNOM485','4.9/5/5.1',10,'8.5',15))]
 +[dict(mpn='LM1117MPX-ADJ/NOPB',lib='SNOM557',pins='ADJ OUT IN',rows='''reference_V|5|1.225/1.25/1.27|1|between OUT and ADJ, 10 to 800 mA, TJ 0 to 125 C
vout_V|5|1.25//|1|the reference; the upper end is the input less the dropout
iout_min_mA|6|/1.7/5|1|VIN 15 V, minimum load for regulation
adjust_current_uA|6|/60/120|1|max 0 to 125 C''',
  gaps=dict(line_regulation_mV_V='0.2 % max over VIN - VOUT 1.5 to 13.75 V (p. 5): in mV/V it depends on the output that is set',
   load_regulation_mV_A='0.4 % max from 10 to 800 mA (p. 5): in mV/A it depends on the output that is set',quiescent_uA=LMQ),
  equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 60 uA typ',loc='p. 11 external resistors',check='R1 121 ohm, R2 200 ohm: 1.25*(1 + 1.653) + 0.012 = 3.33 V (computed)')))],
 gaps=dict(ground_current_vs_current='the table gives the quiescent current at one load only'))

P11 = {'DTX':('TO-252-3 (NDP)','45.1','52.1','case top; 1.3 at the tab'),'SX':('TO-263-3 (KTT)','41.3','44.1','case top; 1.3 at the tab'),'T':('TO-220-3 (NDE)','23.8','16.6','case top; 1.5 at the tab'),'MPX':('DCY','61.6','42.5','case top')}
P11 = {k:dict(pkg='DCY' if v[0]=='DCY' else (v[0],3,None,RT),rows=f"theta_ja_K_W|4|/{v[1]}/|1|{v[0]}\ntheta_jc_K_W|4|/{v[2]}/|1|{v[0]}, {v[3]}\n") for k,v in P11.items()}
M11 = {'1.8':'SNOM483','2.5':'SNOM482','3.3':'SNOM488','5.0':'SNOM485','ADJ':'SNOM557'}
for grade,(q,low,ref,drop,(lref,ldref),kinds,volts) in {
  '':(5,0,'1.225/1.25/1.27',('1.2','1.25','1.3'),('0.2','0.4'),dict(DTX=('1.8','2.5','3.3','5.0','ADJ'),SX=('3.3','5.0','ADJ'),T=('2.5','3.3','5.0','ADJ')),
   {'1.8':('1.746/1.8/1.854',6,'6.8',10,10),'2.5':('2.45/2.5/2.55',6,'6.1',10,10),'3.3':('3.235/3.3/3.365',6,'10.25',10,10),'5.0':('4.9/5/5.1',10,'8.5',15,10)}),
  'I':(7,-40,'1.2/1.25/1.29',('1.3','1.35','1.4'),('0.3','0.5'),dict(MPX=('3.3','5.0','ADJ'),DTX=('3.3','5.0','ADJ')),
   {'3.3':('3.168/3.3/3.432',10,'10.25',15,15),'5.0':('4.8/5/5.2',15,'8.5',20,15)})}.items():
    span = f'{low} to 125 C'
    fam(file='lm1117',maker=TI,family='LM1117'+grade,pins='GND OUT IN',tab='OUT',
     summary='800 mA bipolar low-dropout regulator, 1.2 V dropout, {out}, 15 V input',
     rows=f'''vin_V|4|//15|1|recommended operating conditions
vin_abs_max_V|4|//20|1|VIN to GND
tj_max_C|4|{low}//125|1|recommended operating conditions
iout_max_A|{q}|//800|0.001|test range of the output voltage
dropout@0.1|{q+1}|/1.1/{drop[0]}|1000|typ 25 C, max {span}, output 100 mV low|V
dropout@0.5|{q+1}|/1.15/{drop[1]}|1000|typ 25 C, max {span}, output 100 mV low|V
dropout@0.8|{q+1}|/1.2/{drop[2]}|1000|typ 25 C, max {span}, output 100 mV low|V
current_limit_A|{q+1}|800/1200/1500|0.001|VIN - VOUT 5 V, TJ 25 C
psrr@120|{q+1}|60/75/|1|VIN - VOUT 3 V, 1 Vpp ripple, min {span}
cout_min_uF|15|10//|1|tantalum; 22 uF when the ADJ pin is bypassed
cout_esr_mohm|15|0.3//22|1000|range for stability|ohm''',
     parts=[dict(mpn=f'LM1117{grade}{k}-{v}/NOPB',v=float(v),lib=M11[v],pkg=P11[k]['pkg'],rows=P11[k]['rows']+f'''vout_V|{q}|{o}|1|0 to 800 mA, TJ {span}
line_regulation_mV_V|{q}|/1/{l}|1/{n}|over the input span of the table, max {span}|mV
load_regulation_mV_A|{q if grade else 5}|/1/{d}|1/.8|0 to 800 mA, max {span}|mV
quiescent_uA|{q+1}|/5/{i}|1000|VIN up to 15 V, max {span}|mA''') for k,vs in kinds.items() for v in vs if v!='ADJ' for o,l,n,d,i in [volts[v]]]
      +[dict(mpn=f'LM1117{grade}{k}-ADJ/NOPB',lib=M11['ADJ'],pins='ADJ OUT IN',pkg=P11[k]['pkg'],rows=P11[k]['rows']+f'''reference_V|{q}|{ref}|1|between OUT and ADJ, 10 to 800 mA, TJ {span}
vout_V|{q}|1.25//|1|the reference; the upper end is the input less the dropout
iout_min_mA|{q+1}|/1.7/5|1|VIN 15 V, minimum load for regulation
adjust_current_uA|{q+1}|/60/120|1|max {span}''',
       gaps=dict(line_regulation_mV_V=f'{lref} % max over VIN - VOUT 1.5 to 13.75 V (p. {q}): in mV/V it depends on the output that is set',
        load_regulation_mV_A=f'{ldref} % max from 10 to 800 mA (p. {q}): in mV/A it depends on the output that is set',quiescent_uA=LMQ),
       equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 60 uA typ',loc='p. 11 external resistors',check='R1 121 ohm, R2 200 ohm: 1.25*(1 + 1.653) + 0.012 = 3.33 V (computed)'))) for k,vs in kinds.items() if 'ADJ' in vs],
     gaps=dict(ground_current_vs_current='the table gives the quiescent current at one load only'))

fam(file='lp5907',maker=TI,family='LP5907',pins=SOT25,pkg='DBV5',
 summary='250 mA low-noise CMOS low-dropout regulator with enable and output discharge, {out}, 2.2-5.5 V input, 12 uA quiescent current',
 rows='''vin_V|5|2.2//5.5|1|TA 25 C
vin_abs_max_V|4|-0.3//6|1|input voltage
vout_V|5|±2%|1|1 to 250 mA, VIN from VOUT + 1 V to 5.5 V, TJ -40 to 125 C
iout_max_A|5|//250|0.001|maximum output current
line_regulation_mV_V|5|/0.02/|10*V|1 mA, VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|5|/0.001/|10000*V|1 to 250 mA|%/mA
ground@0|5|/12/25|1|TJ -40 to 125 C
ground@0.25|5|/250/425|1|TJ -40 to 125 C
dropout@0.1|5|/50/|1|output 100 mV low
dropout@0.25|5|//250|1|SOT-23, output 100 mV low, TJ -40 to 125 C
current_limit_A|5|250/500/|0.001|output 100 mV low, TA 25 C
psrr@100|5|/90/|1|20 mA
psrr@1000|5|/82/|1|20 mA
psrr@10000|5|/65/|1|20 mA
psrr@100000|5|/60/|1|20 mA
tj_max_C|6|-40//125|1|limits of the table; maximum operating junction temperature
theta_ja_K_W|5|/193.4/|1|DBV
theta_jc_K_W|5|/102.1/|1|DBV, case top
cout_min_uF|6|0.7/1/10|1|capacitance for stability
cout_esr_mohm|6|5//500|1|range for stability
en_high_V|6|1.2//|1|output enabled
en_low_V|6|//0.4|1|output disabled''',
 figures=[at('ground',7,5,(300,350),(300,309),'VIN 5.5 V, VOUT 2.8 V, 25 C','Fig. 5-5 ground current vs. output current',read=dict(crossing=True)),
  at('dropout',9,1,(250,140),(248.3,128.2),'VOUT 2.8 V, 25 C; the figure does not name the package','Fig. 5-18 dropout voltage vs. load current',read=dict(crossing=True))],
 parts=[dict(mpn=f'LP5907MFX-{v}/NOPB',v=float(v),lib=n) for v,n in (('1.8','SNVMAP9'),('2.5','SNVMBA6'),('3.3','SNVMBF1'))])

fam(file='tlv755p',maker=TI,family='TLV755P',pins=SOT25,pkg='DBV5',
 summary='500 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.45-5.5 V input, 25 uA quiescent current',
 rows='''vin_V|5|1.45//5.5|1|recommended operating conditions
vin_abs_max_V|4|//6.0|1|VIN
vout_V|5|±1.5%|1|TJ -40 to 125 C
iout_max_A|4|0//500|0.001|recommended operating conditions
load_regulation_mV_A|5|/0.060/|1000|0.1 to 500 mA, DBV|V/A
quiescent_uA|5|14/25/40|1|no load; min and typ 25 C, max -40 to 125 C
current_limit_A|5|560/720/865|0.001|VIN = VOUT + dropout + 0.25 V
current_short_A|5|/355/|0.001|output shorted
psrr@1000|6|/52/|1|50 mA, VIN = VOUT + 1 V
psrr@100000|6|/46/|1|50 mA, VIN = VOUT + 1 V
psrr@1000000|6|/52/|1|50 mA, VIN = VOUT + 1 V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/231.1/|1|DBV, JEDEC board; 100.8 on the maker's evaluation board
theta_jc_K_W|5|/118.4/|1|DBV, case top
cout_min_uF|15|0.47//|1|for stability
en_high_V|6|1//|1|enabled
en_low_V|6|//0.3|1|disabled''',
 figures=[at('ground',9,5,(500,800),(498.6,764.2),'one of the five curves between -40 and 125 C, which lie within a few per cent of each other','Fig. 5-17 ground pin current vs. output current')],
 parts=[dict(mpn=f'TLV755{n}PDBVR',v=v,lib=lib,rows=f"dropout@0.5|6|{d}|1|typ 25 C, max -40 to 125 C, output voltage band of the table"+("" if v<1.5 else "\nline_regulation_mV_V|5|/2/|1/(5-V)|VIN from VOUT + 0.5 V to 5.5 V|mV"),
   figures=[at('dropout',9,1,(500,200),(498.6,147.7),'VOUT 3.3 V, 25 C','Fig. 5-13 dropout voltage vs. output current')] if v==3.3 else [],
   gaps=dict(line_regulation_mV_V='the table gives line regulation only for outputs above 1.5 V') if v<1.5 else {})
  for n,v,lib,d in (('12',1.2,'SBVM832','/500/665'),('18',1.8,'SBVM840','/325/400'),('25',2.5,'SBVM821','/250/325'),('33',3.3,'SBVM831','/150/238'))])

LVD = ('dropout@0.2|5|/115/|1|output 2 % low\ndropout@0.5|5|/285/|1|output 2 % low\ndropout@0.8|5|/455/|1|output 2 % low\ndropout@1|5|/570/800|1|output 2 % low',
       'dropout@0.2|5|/90/|1|output 2 % low\ndropout@0.5|5|/230/|1|output 2 % low\ndropout@0.8|5|/365/|1|output 2 % low\ndropout@1|5|/455/700|1|output 2 % low')
fam(file='tlv1117lv',maker=TI,family='TLV1117LV',pins='GND OUT IN',tab='OUT',pkg='DCY',
 summary='1 A CMOS low-dropout regulator in the 1117 pinout, {out}, 2-5.5 V input, 50 uA quiescent current',
 rows='''vin_V|5|2//5.5|1|recommended operating conditions
vin_abs_max_V|4|//6|1|VIN
iout_max_A|4|0//1|1|recommended operating conditions
line_regulation_mV_V|5|/1/5|1/(5-V)|10 mA, VIN from VOUT + 0.5 V to 5.5 V|mV
load_regulation_mV_A|5|/1/35|1|0 to 1 A|mV
current_limit_A|5|1.1//|1|output at 90 %
quiescent_uA|5|/50/100|1|no load
psrr@100|5|/65/|1|VIN 3.3 V, VOUT 1.8 V, 500 mA
tj_max_C|5|-40//125|1|operating junction temperature
theta_ja_K_W|4|/62.9/|1|DCY
theta_jc_K_W|4|/47.2/|1|DCY, case top
cout_min_uF|13|0.5//|1|effective capacitance for stability''',
 figures=[at('ground',7,1,(999,600),(999.1,549.6),'25 C','Fig. 6-7 quiescent current vs. load')],
 parts=[dict(mpn=f'TLV1117LV{n}DCYR',v=v,locked=lib,rows=f"vout_V|5|{o}|1|TA 25 C\n"+LVD[v>=3.3],
   figures=[at('dropout',6,5,(999,600),(999.1,428.8),'25 C; the figure does not name the output voltage','Fig. 6-5 dropout voltage vs. output current')] if v==3.3 else [])
  for n,v,o,lib in (('12',1.2,'±40mV',['SLVM168']),('18',1.8,'±2%',['SLVM169']),('25',2.5,'±1.5%',[]),('28',2.8,'±1.5%',[]),('33',3.3,'±1.5%',['SLVM170']))],
 notes=['The dropout of outputs below 3.3 V was measured on the 2.5 V part (note 1 of the table).'],
 gaps=dict(cout_esr_mohm='stable with 0 ohm (p. 1); the sheet gives no upper limit'))

fam(file='tps7a20',maker=TI,family='TPS7A20',pins=SOT25,pkg='DBV5',
 summary='300 mA ultra-low-noise CMOS low-dropout regulator with enable and output discharge, {out}, 1.6-6 V input, 6.5 uA quiescent current',
 rows='''vin_V|5|1.6//6.0|1|recommended operating conditions
vin_abs_max_V|5|//6.5|1|VIN
iout_max_A|5|0//300|0.001|recommended operating conditions
line_regulation_mV_V|6|/0.03/|10*V|1 mA, VIN from VOUT + 0.3 V to 6 V|%/V
load_regulation_mV_A|6|/19/|1/.299|1 to 300 mA, DBV|mV
ground@0|6|/6.5/15|1|VIN 6 V; typ 25 C, max -40 to 125 C
ground@0.3|6|/2000/|1|VIN 6 V
current_limit_A|7|360/520/730|0.001|output at 90 %|mA|for outputs of 1.5 V and more the table has this row for the DQN package only
current_short_A|7|/160/|0.001|output shorted
psrr@100|7|/95/|1|20 mA, VIN = VOUT + 1 V
psrr@1000|7|/95/|1|20 mA, VIN = VOUT + 1 V
psrr@10000|7|/75/|1|20 mA, VIN = VOUT + 1 V
psrr@100000|7|/75/|1|20 mA, VIN = VOUT + 1 V
psrr@1000000|7|/45/|1|20 mA, VIN = VOUT + 1 V
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/187.1/|1|DBV
theta_jc_K_W|6|/85.5/|1|DBV, case top
cout_min_uF|5|0.47//200|1|effective capacitance for stability
cout_esr_mohm|5|//100|1|recommended operating conditions
en_high_V|7|0.9//|1|output enabled
en_low_V|7|//0.3|1|output disabled''',
 parts=[dict(mpn=f'TPS7A20{n}PDBVR',v=v,lib='SBVM961',rows=f"vout_V|6|{o}|1|1 to 300 mA, TJ -40 to 125 C, DBV\ndropout@0.3|6|//{d}|1|DBV, output 5 % low, TJ -40 to 125 C")
  for n,v,o,d in (('18',1.8,'±40mV',205),('25',2.5,'±40mV',145),('28',2.8,'±1.5%',145),('30',3.0,'±1.5%',145),('33',3.3,'±1.5%',145),('50',5.0,'±1.5%',145))],
 model_notes=['The model file is one for the whole family with the output voltage as a parameter.'])

fam(file='lp5912',maker=TI,family='LP5912',pins='OUT NC PG EN GND IN',pkg='DRV',
 summary='500 mA low-noise CMOS low-dropout regulator with enable and power good, {out}, 1.6-6.5 V input, 30 uA quiescent current',
 rows='''vin_V|4|1.6//6.5|1|recommended operating conditions
vin_abs_max_V|4|//7|1|VIN
iout_max_A|4|0//500|0.001|recommended operating conditions
line_regulation_mV_V|5|/0.8/|10*V|1 mA, VIN from VOUT + 0.5 V to 6.5 V|%/V
load_regulation_mV_A|5|/0.0022/|10000*V|1 to 500 mA|%/mA
current_limit_A|5|700/900/1100|0.001|output 100 mV low, TJ 25 C
ground@0|5|/30/55|1|TJ -40 to 125 C
ground@0.5|5|/400/600|1|TJ -40 to 125 C
psrr@100|6|/80/|1|20 mA
psrr@1000|6|/75/|1|20 mA
psrr@10000|6|/65/|1|20 mA
psrr@100000|6|/40/|1|20 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/71.2/|1|DRV, two thermal vias
theta_jc_K_W|4|/93.7/|1|DRV, case top; 11.2 at the pad
cout_min_uF|7|0.7/1/10|1|capacitance for stability
cout_esr_mohm|7|5//500|1|range for stability
en_high_V|6|1.3//|1|enabled
en_low_V|6|//0.3|1|disabled''',
 figures=[at('ground',11,0,(500,500),(498.6,376.1),'VOUT 3.3 V, 25 C','Fig. 19 ground current vs. output current')],
 parts=[dict(mpn=f'LP5912-{v}DRVR',v=float(v),lib=lib,rows=f"vout_V|5|{o}|1|1 to 500 mA, VIN from VOUT + 0.5 V to 6.5 V, TJ -40 to 125 C\ndropout@0.5|5|{d}|1|output 150 mV low, TJ -40 to 125 C",
  figures=[at('dropout',15,i,(500,225),(498.6,e),f'VOUT {fv} V, 25 C',f'Fig. {n} dropout voltage vs. output current'),
           at('psrr',11,j,(10010663,100),(9.626e6,pe),f'VOUT {fv} V, 20 mA, 25 C',f'Fig. {m} PSRR vs. frequency',scale=(1,-1))] if fv==v else [])
  for v,lib,o,d,fv,i,e,n,j,pe,m in (('1.8','SNVMAJ4','±3%','/170/250','1.8',1,150.3,44,3,-20.64,22),('2.5','SNVMBO4','±3%','/170/250','','','','','','',''),
   ('3.3','SNVMAJ2','±2%','/95/180','3.3',2,94.72,45,5,-21.29,24),('5.0','SNVMBO2','±2%','/95/180','','','','','','',''))],
 notes=['The printed line regulation, 0.8 %/V, does not fit the printed tolerance: over the input span of the tolerance row it alone would use more than the 2 or 3 %. Treat it as an upper bound.'])

fam(file='tlv700',maker=TI,family='TLV700',pins=SOT25,pkg='DDC5',
 summary='200 mA CMOS low-dropout regulator with enable, {out}, 2-5.5 V input, 31 uA quiescent current',
 rows='''vin_V|6|2//5.5|1|recommended operating conditions
vin_abs_max_V|5|//6|1|VIN
vout_V|6|±2%|1|TJ -40 to 125 C
iout_max_A|5|0//200|0.001|recommended operating conditions
line_regulation_mV_V|6|/1/5|1/(5.2-V)|10 mA, VIN from VOUT + 0.3 V to 5.5 V|mV
load_regulation_mV_A|6|/1/15|1/.2|0 to 200 mA|mV
current_limit_A|6|220//860|0.001|output at 90 %
ground@0|6|/31/55|1|TJ -40 to 125 C
ground@0.2|6|/270/|1|VIN = VOUT + 0.5 V
psrr@1000|6|/68/|1|VIN 2.3 V, VOUT 1.8 V, 10 mA
tj_max_C|6|-40//125|1|operating junction temperature
theta_ja_K_W|5|/235.9/|1|DDC
theta_jc_K_W|5|/61.9/|1|DDC, case top
cout_min_uF|13|0.1//|1|effective capacitance for stability
cout_esr_mohm|13|//200|1|maximum
en_high_V|6|0.9//|1|enabled
en_low_V|6|0//0.4|1|disabled''',
 parts=[dict(mpn=f'TLV700{n}DDCR',v=v,locked=lib,rows='' if v<2.35 else '''dropout@0.05|6|/43/|1|2.8 V part, output 2 % low
dropout@0.1|6|/85/|1|2.8 V part, output 2 % low
dropout@0.2|6|/175/250|1|2.35 V part, output 2 % low, TJ -40 to 125 C''',
  gaps=dict(dropout_mV='the sheet gives the dropout only for outputs of 2.35 V and more; below that the 2 V minimum input sets the headroom') if v<2.35 else {})
  for n,v,lib in (('12',1.2,[]),('18',1.8,['SLVM173']),('25',2.5,['SLVM174']),('28',2.8,[]),('30',3.0,[]),('33',3.3,['SLVM178']))])

fam(file='lp2985',maker=TI,family='LP2985',pins='IN GND ON/OFF BYPASS OUT',pkg='DBV5',
 summary='150 mA low-noise low-dropout regulator with shutdown and reference bypass, {out}, 2.5-16 V input, 69 uA ground current',
 rows='''vin_V|4|2.5//16|1|recommended operating conditions, new chip
vin_abs_max_V|4|//18|1|new chip; 16 V for the legacy chip
vout_V|5|±1%|1|1 to 150 mA, TJ -40 to 125 C, new chip
iout_max_A|4|0//150|0.001|recommended operating conditions
line_regulation_mV_V|5|/0.002/0.032|10*V|VIN from VOUT + 1 V to 16 V, max -40 to 125 C, new chip|%/V
dropout@0.001|6|/11.5/17|1|new chip; typ 25 C, max -40 to 125 C
dropout@0.01|6|/98/148|1|new chip; typ 25 C, max -40 to 125 C
dropout@0.05|6|/120/184|1|new chip; typ 25 C, max -40 to 125 C
dropout@0.15|6|/180/254|1|new chip; typ 25 C, max -40 to 125 C
ground@0|6|/69/123|1|new chip; typ 25 C, max -40 to 125 C
ground@0.001|6|/78/140|1|new chip; typ 25 C, max -40 to 125 C
ground@0.01|6|/175/250|1|new chip; typ 25 C, max -40 to 125 C
ground@0.05|6|/380/650|1|new chip; typ 25 C, max -40 to 125 C
ground@0.15|6|/765/1060|1|new chip; typ 25 C, max -40 to 125 C
psrr@1000|7|/78/|1|new chip, 10 nF bypass, 10 uF output
current_limit_A|7|300/350/|0.001|peak output current, output 5 % low, new chip
current_short_A|7|/375/|0.001|output shorted, new chip
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/178.6/|1|DBV, new chip
theta_jc_K_W|5|/77.9/|1|DBV, new chip, case top
cout_min_uF|4|1/2.2/200|1|new chip; the legacy chip needs 2.2 uF
cout_esr_mohm|4|0//1|1000|new chip|ohm
en_high_V|7|1.6//|1|output on, TJ -40 to 125 C
en_low_V|7|//0.15|1|output off, TJ -40 to 125 C''',
 parts=[dict(mpn=f'LP2985-{n}DBVR',v=v,lib=lib) for n,v,lib in (('18',1.8,'SNVMB86'),('25',2.5,'SNVMB91'),('30',3.0,'SNVMB88'),('33',3.3,'SNVMB89'),('50',5.0,'SNVMB92'))],
 notes=['TI ships two chips under this number. The record holds the new-chip rows; the legacy chip has more dropout (280 typ, 350 mV max at 150 mA) and 45 dB of ripple rejection.'],
 model_notes=['The models describe the legacy chip: compare their dropout with 280 mV and their ripple rejection with 45 dB, the legacy rows of the table.'],
 gaps=dict(load_regulation_mV_A='the table has no load regulation row; the tolerance holds from 1 to 150 mA'))

fam(file='lm317',maker=TI,family='LM317',pins='ADJ OUT IN',tab='OUT',pkg='DCY',
 summary='1.5 A bipolar regulator, {out} 1.25-37 V, 3-40 V from input to output',
 rows='''vin_minus_vout_V|6|3//40|1|recommended input-to-output differential
vout_V|6|1.25//37|1|recommended operating conditions
reference_V|8|1.2/1.25/1.3|1|between OUT and ADJ, 10 to 1500 mA, over the operating temperature range
iout_max_A|6|0.01//1.5|1|recommended operating conditions; the minimum is the load the part needs
iout_min_mA|8|/3.5/10|1|VIN - VOUT 40 V, minimum load for regulation
current_limit_A|8|1.5/2.2/|1|VIN - VOUT up to 15 V; 0.4 A typ at 40 V
adjust_current_uA|8|/50/100|1|over the operating temperature range
psrr@120|8|/65/|1|VOUT 10 V, no capacitor at ADJ, new chip; 80 dB typ with 10 uF
tj_max_C|6|0//125|1|recommended operating conditions
theta_ja_K_W|7|/59.6/|1|DCY, new chip
theta_jc_K_W|7|/39.3/|1|DCY, new chip, case top''',
 parts=[dict(mpn='LM317DCYR',lib='SLVMC40',equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 16 eq. 2',check='R1 240 ohm, R2 390 ohm: 1.25*(1 + 1.625) + 0.0195 = 3.30 V (computed)')))],
 gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',
  dropout_mV='the table gives no dropout; the sheet asks for 3 V from input to output',
  line_regulation_mV_V='0.07 %/V max (p. 8): in mV/V it depends on the output that is set',
  load_regulation_mV_A='1.5 % max from 10 mA to the maximum current (p. 8): in mV/A it depends on the output that is set',quiescent_uA=LMQ,
  cout_min_uF='the output capacitor is optional; it improves the transient response'))

fam(file='lm317',maker=TI,family='LM317',pins='ADJ OUT IN',tab='OUT',pkg=('TO-263-3 (KTT)',5,None,RT),
 summary='1.5 A bipolar regulator, {out} 1.25-37 V, 3-40 V from input to output',
 rows='''vin_minus_vout_V|6|3//40|1|recommended input-to-output differential
vout_V|6|1.25//37|1|recommended operating conditions
reference_V|8|1.2/1.25/1.3|1|between OUT and ADJ, 10 to 1500 mA, over the operating temperature range
iout_max_A|6|0.01//1.5|1|recommended operating conditions; the minimum is the load the part needs
iout_min_mA|8|/3.5/10|1|VIN - VOUT 40 V, minimum load for regulation
current_limit_A|8|1.5/2.2/|1|VIN - VOUT up to 15 V; 0.4 A typ at 40 V
adjust_current_uA|8|/50/100|1|over the operating temperature range
psrr@120|8|/65/|1|VOUT 10 V, no capacitor at ADJ, new chip; 80 dB typ with 10 uF
tj_max_C|6|0//125|1|recommended operating conditions
theta_ja_K_W|7|/41.0/|1|KTT, new chip
theta_jc_K_W|7|/43.6/|1|KTT, new chip, case top; 0.9 at the tab''',
 parts=[dict(mpn='LM317KTTR',lib='SLVMC40',equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 16 eq. 2',check='R1 240 ohm, R2 390 ohm: 1.25*(1 + 1.625) + 0.0195 = 3.30 V (computed)')))],
 gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',
  dropout_mV='the table gives no dropout; the sheet asks for 3 V from input to output',
  line_regulation_mV_V='0.07 %/V max (p. 8): in mV/V it depends on the output that is set',
  load_regulation_mV_A='1.5 % max from 10 mA to the maximum current (p. 8): in mV/A it depends on the output that is set',quiescent_uA=LMQ,
  cout_min_uF='the output capacitor is optional; it improves the transient response'))

fam(file='lm317',maker=TI,family='LM317',pins='ADJ OUT IN',tab='OUT',pkg=('TO-220-3 (KCS)',5,None,RT),
 summary='1.5 A bipolar regulator, {out} 1.25-37 V, 3-40 V from input to output',
 rows='''vin_minus_vout_V|6|3//40|1|recommended input-to-output differential
vout_V|6|1.25//37|1|recommended operating conditions
reference_V|8|1.2/1.25/1.3|1|between OUT and ADJ, 10 to 1500 mA, over the operating temperature range
iout_max_A|6|0.01//1.5|1|recommended operating conditions; the minimum is the load the part needs
iout_min_mA|8|/3.5/10|1|VIN - VOUT 40 V, minimum load for regulation
current_limit_A|8|1.5/2.2/|1|VIN - VOUT up to 15 V; 0.4 A typ at 40 V
adjust_current_uA|8|/50/100|1|over the operating temperature range
psrr@120|8|/57/|1|VOUT 10 V, no capacitor at ADJ, legacy chip; 64 dB typ with 10 uF
tj_max_C|6|0//125|1|recommended operating conditions
theta_ja_K_W|7|/23.5/|1|KCS, legacy chip
theta_jc_K_W|7|/15.9/|1|KCS, legacy chip, case top; 0.1 at the tab''',
 parts=[dict(mpn='LM317KCS',lib='SLVMC40',equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 16 eq. 2',check='R1 240 ohm, R2 390 ohm: 1.25*(1 + 1.625) + 0.0195 = 3.30 V (computed)')))],
 gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',
  dropout_mV='the table gives no dropout; the sheet asks for 3 V from input to output',
  line_regulation_mV_V='0.07 %/V max (p. 8): in mV/V it depends on the output that is set',
  load_regulation_mV_A='1.5 % max from 10 mA to the maximum current (p. 8): in mV/A it depends on the output that is set',quiescent_uA=LMQ,
  cout_min_uF='the output capacitor is optional; it improves the transient response'))

P29 = {'T':(('TO-220-3 (NDE)',3,None,RT),'23.3','16.1','NDE, case top; 1.1 at the tab'),'SX':(('TO-263-3 (KTT)',3,None,RT),'40.9','43.5','KTT, case top; 0.8 at the tab'),'IMP':('DCY','59.3','38.9','DCY, case top')}
for k,(pk,ja,jc,jw) in P29.items():
    fam(file='lm2940-n',maker=TI,family='LM2940-N',pins='IN GND OUT',tab='GND',pkg=pk,
     summary='1 A bipolar low-dropout regulator, 500 mV dropout, {out}, 26 V input',
     rows=f'''vin_abs_max_V|4|//60|1|LM2940-N, for at most 100 ms; the operating range ends at 26 V
tj_abs_max_C|4|//150|1|maximum junction temperature
iout_max_A|5|//1|1|test range of the output voltage
dropout@0.1|5|/110/200|1|typ 25 C, max over temperature
dropout@1|5|/0.5/1|1000|typ 25 C, max over temperature|V
ground@0.005|5|/10/20|1000|VIN VOUT + 2 V to 26 V, typ 25 C, max over temperature|mA
ground@1|5|/30/60|1000|VIN VOUT + 5 V, typ 25 C, max over temperature|mA
current_short_A|6|1.6/1.9/|1|output shorted, 25 C
theta_ja_K_W|5|/{ja}/|1|{jw.split(',')[0]}, board and heat sink as in the notes of the table
theta_jc_K_W|5|/{jc}/|1|{jw}
cout_min_uF|15|22//|1|over the whole operating range
cout_esr_mohm|15|100//1k|1|range for stability|mohm and ohm'''+('' if k=='IMP' else '\ntj_max_C|4|-40//125|1|recommended operating conditions'),
     figures=[dict(kind='esr_max',page=16,points=[(0,1.),(.12,1.),(.2,3.),(1,3.)],axes=(('linear',0,1),('log',.01,100)),cond='COUT 22 uF, VOUT 5 V',title='Figure 27 output capacitor ESR limits'),
      dict(kind='esr_min',page=16,points=[(0,.1),(.12,.1),(.2,.024),(1,.024)],axes=(('linear',0,1),('log',.01,100)),cond='COUT 22 uF, VOUT 5 V',title='Figure 27 output capacitor ESR limits')],
     parts=[dict(mpn=f'LM2940{k}-{n if k!="T" or "." in n else n+".0"}/NOPB',v=v,lib=lib,rows=f'''vin_V|{q}|{vi}//26|1|5 mA to 1 A
vout_V|{q}|{o}|1|5 mA to 1 A, over temperature
line_regulation_mV_V|{q}|/20/{l}|1/(24-V)|VIN VOUT + 2 V to 26 V, 5 mA, 25 C|mV
load_regulation_mV_A|{q}|/{d}|1/.95|50 mA to 1 A, max over temperature|mV
psrr@120|{q}|{r}/|1|100 mA, min over temperature''') for n,v,lib,q,vi,o,l,d,r in (
        ('5.0',5.0,'SNVMA79',5,'6.25','4.75/5/5.25',50,'35/80','54/72'),('8.0',8.0,'SNVMA80',5,'9.4','7.6/8/8.4',80,'55/130','48/66'),
        ('9.0',9.0,'SNVMA76',6,'10.5','8.55/9/9.45',90,'60/150','46/64'),('10',10.0,'SNVMA77',6,'11.5','9.5/10/10.5',100,'65/165','45/63'),
        ('12',12.0,'SNVMA78',7,'13.6','11.40/12/12.6',120,'55/200','48/66')) if (k,n)!=('IMP','8.0')],
     notes=['The output capacitor must have a series resistance of 100 mohm to 1 ohm (p. 15): a plain ceramic capacitor makes the regulator oscillate.'],
     gaps=dict(quiescent_uA='the smallest load of the table is 5 mA; the ground current there is in ground_current_vs_current')|dict(tj_max_C='the sheet gives this package a temperature range of -40 to 85 C (p. 4) without saying whether it is junction or ambient; the absolute maximum of the junction is tj_abs_max_C') if k=='IMP' else dict(quiescent_uA='the smallest load of the table is 5 mA; the ground current there is in ground_current_vs_current'))

for a,i,il,dro,parts in (('','800','800/950/1200','dropout@0.8|4|/1.10/1.20|1000|typ 25 C, max 0 to 125 C|V',(
      ('REG1117-2.85',2.85,'2.790/2.85/2.910',(1,7),5.75,(2,10),'4.05'),('REG1117-3.3',3.3,'3.240/3.30/3.360',(2,7),5.2,(3,12),'4.8'),('REG1117-5',5.,'4.900/5.00/5.100',(3,10),8.5,(3,15),'6.5'),('REG1117',None),('REG1117F-3.3/500',3.3,'3.240/3.30/3.360',(2,7),5.2,(3,12),'4.8'))),
     ('A','1','1000/1250/1600','dropout@1|4|/1.2/1.55|1000|typ 25 C, max 0 to 125 C|V',(
      ('REG1117A-1.8',1.8,'1.764/1.8/1.836',(1,7),6.2,(2,10),'3.8'),('REG1117A-2.5',2.5,'2.450/2.5/2.550',(1,7),5.5,(2,10),'4.5'),('REG1117A',None),
      ('REG1117FA-1.8KTTT',1.8,'1.764/1.8/1.836',(1,7),6.2,(2,10),'3.8'),('REG1117FA-2.5/500',2.5,'2.450/2.5/2.550',(1,7),5.5,(2,10),'4.5'),('REG1117FA-5.0/500',5.,'4.900/5.0/5.100',(3,10),8,(3,15),'7')))):
    F17 = lambda m:dict(pkg=('TO-263-3 (KTT)',3,None,RT),t='theta_ja_K_W|5|/65/|1|DDPAK, no heat sink\ntheta_jc_K_W|5|/3/|1|DDPAK, junction to tab, DC\n') if '1117F' in m else dict(pkg='DCY',t='theta_jc_K_W|5|/15/|1|SOT-223, junction to tab\n')
    fam(file='reg1117',maker=TI,family='REG1117'+a,pins='GND OUT IN',tab='OUT',
     summary=('800 mA' if not a else '1 A')+' bipolar low-dropout regulator, '+('1.1' if not a else '1.2')+' V dropout, {out}, 15 V input',
     rows=f'''vin_abs_max_V|2|//15|1|input voltage
tj_max_C|2|-40//125|1|operating junction temperature, absolute maximum ratings; the limits hold from 0 C
iout_max_A|4|//{i}|{.001 if not a else 1}|test range of the output voltage
dropout@0.1|4|/1.00/1.10|1000|typ 25 C, max 0 to 125 C|V
dropout@0.5|4|/1.05/1.15|1000|typ 25 C, max 0 to 125 C|V
{dro}
current_limit_A|5|{il}|0.001|VIN - VOUT 5 V, 25 C
psrr@120|5|/62/|1|VIN - VOUT 3 V, 1 Vpp ripple
cout_min_uF|8|/10/|1|recommended tantalum; or aluminium of 50 uF and more
cout_esr_mohm|8|//0.5|1000|less than|ohm''',
     parts=[dict(mpn=m,pkg=F17(m)['pkg'],v=v,rows=F17(m)['t']+f'''vin_V|4|{r[4]}//10|1|input span over which the output voltage is specified; 15 V is the absolute maximum
vout_V|4|{r[0]}|1|no load to full load, VIN up to 10 V, 0 to 125 C
line_regulation_mV_V|4|/{r[1][0]}/{r[1][1]}|1/{r[2]}|over the input span of the table, max 0 to 125 C|mV
load_regulation_mV_A|4|/{r[3][0]}/{r[3][1]}|1/{.8 if not a else 1}|no load to full load, max 0 to 125 C|mV
quiescent_uA|5|/4/10|1000|VIN - VOUT 5 V, max 0 to 125 C|mA''') for m,v,*r in parts if v]
      +[dict(mpn=m,pkg='DCY',pins='ADJ OUT IN',rows=F17(m)['t']+'''vin_minus_vout_V|4|1.4//10|1|span over which the reference is specified
reference_V|4|1.225/1.250/1.280|1|between OUT and ADJ, 10 mA to full load, VIN - VOUT 1.4 to 10 V, 0 to 125 C
vout_V|4|1.250//|1|the reference; the upper end is the input less the dropout
iout_min_mA|5|/1.7/5|1|VIN - VOUT 13.75 V, minimum load for regulation
adjust_current_uA|5|/50/120|1|max 0 to 125 C''',
       gaps=dict(vin_V='the span is given between input and output, vin_minus_vout_V; 15 V is the absolute maximum',line_regulation_mV_V='0.4 % max over VIN - VOUT 1.5 to 13.75 V (p. 4): in mV/V it depends on the output that is set',
        load_regulation_mV_A='0.4 % max from 10 mA to full load (p. 4): in mV/A it depends on the output that is set',quiescent_uA=LMQ),
       equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 8 figure 2',check='R1 115 ohm, R2 187 ohm: 1.25*(1 + 1.626) + 0.0094 = 3.29 V; the table of the sheet says 3.3 V'))) for m,v,*r in parts if not v],
     gaps=dict(ground_current_vs_current='the table gives the quiescent current at one load only',theta_ja_K_W='the sheet gives the thermal resistance to ambient for the DDPAK only'))

SPLIT = 'V_OUT = V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground and at most 237 kohm'
fam(file='tps7a49',maker=TI,family='TPS7A49',pins='OUT FB NC GND EN NR/SS DNC IN',tab='GND',
 summary='150 mA low-noise bipolar regulator with enable and soft start, {out} 1.2-33 V, 3-35 V input',
 rows='''vin_V|6|3//35|1|input voltage range
vin_abs_max_V|5|//36|1|IN to GND
reference_V|6|1.176/1.188/1.212|1|TJ 25 C, at the NR/SS pin; 1.185 V typ at FB
vout_V|6|1.185//33|1|from the feedback voltage to the recommended maximum
iout_max_A|5|0//150|0.001|recommended operating conditions
dropout@0.1|6|/260/|1|input at 95 % of the output
dropout@0.15|6|/333/600|1|input at 95 % of the output, max -40 to 125 C
current_limit_A|6|220/309/500|0.001|output at 90 %
ground@0|6|/49/100|1|max -40 to 125 C
ground@0.1|6|/800/|1|typ 25 C
shutdown_uA|6|/0.8/3|1|EN 0.4 V
psrr@120|6|/72/|1|VIN 6.2 V, VOUT 5 V, 10 uF, 10 nF at NR/SS and as feed-forward
en_high_V|6|2.1//|1|enabled
en_low_V|6|//0.4|1|disabled
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|6|{ja}|1|{pk}
theta_jc_K_W|6|{jc}|1|{pk}, case top
cout_min_uF|5|2.2//10|1|recommended operating conditions; ceramic
cout_esr_mohm|14|//200|1|less than, for stability''',parts=[],figures=[])
A49 = F.pop()
V49 = [at('dropout',8,2,(150.077,450),(149.965,333.979),'25 C','Figure 9 dropout voltage vs. output current'),
       at('ground',7,4,(150.077,2499.97),(149.964,1151.284),'25 C','Figure 5 ground current vs. output current')]
V30 = [at('dropout',9,2,(200.103,450),(199.953,350.457),'25 C','Figure 9 dropout voltage vs. output current'),
       at('ground',8,4,(200.103,2499.97),(199.953,1988.775),'25 C','Figure 5 ground current vs. output current')]
A30 = dict(A49,file='tps7a30',family='TPS7A30',polarity='N',
 summary='200 mA low-noise negative bipolar regulator with enable and soft start, {out} 1.2-33 V, 3-35 V input, all negative',
 rows='''vin_V|7|3//35|1|magnitude, input voltage
vin_abs_max_V|5|//36|1|magnitude, IN to GND
reference_V|7|1.166/1.179/1.202|1|magnitude, TJ 25 C, at the NR/SS pin; 1.176 V typ at FB
vout_V|7|1.176//33|1|magnitude, from the feedback voltage to the end of the range
iout_max_A|6|0//200|0.001|recommended operating conditions
dropout@0.1|7|/216/|1|input at 95 % of the output
dropout@0.2|7|/325/600|1|input at 95 % of the output, max -40 to 125 C
current_limit_A|7|220/330/500|0.001|output at 90 %
ground@0|7|/55/100|1|max -40 to 125 C
ground@0.1|7|/950/|1|typ 25 C
shutdown_uA|7|/1/3|1|EN +0.4 V or -0.4 V
psrr@120|7|/72/|1|VIN -6.2 V, VOUT -5 V, 10 uF, 10 nF at NR/SS and as feed-forward
en_high_V|7|2//15|1|positive enable; a negative one of -2 V down to the input works too
en_low_V|7|0//0.4|1|positive side; disabled down to -0.4 V
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|{ja}|1|{pk}
theta_jc_K_W|6|{jc}|1|{pk}, case top
cout_min_uF|6|2.2//10|1|recommended operating conditions; ceramic''',
 notes=['A negative regulator: input and output lie below ground. Every value here is a magnitude and `polarity` N carries the sign.'])
for f,m,lib,v in ((A49,'TPS7A4901','SBVM528',V49),(A30,'TPS7A3001',None,V30)):
    for k,ja,jc in (('DGN','/63.4/','/53/'),('DRB','/47.7/','/55.3/')):
        fam(**dict(f,rows=f['rows'].format(ja=ja,jc=jc,pk=k),figures=v,pkg=({'DGN':'HVSSOP-8-EP (DGN)','DRB':'VSON-8 (DRB)'}[k],4,None,RT),
         parts=[dict(mpn=m+k+'R',**(dict(lib=lib) if lib else {}),
          equations=dict(output_setting=dict(expr=SPLIT,loc='application section, setting the output voltage',check=f"R1 {'76.5' if m=='TPS7A4901' else '77.6'} kohm, R2 {'23.9' if m=='TPS7A4901' else '23.9'} kohm: {'1.185*(1 + 3.201) = 4.98' if m=='TPS7A4901' else '1.176*(1 + 3.247) = 4.99'} V (computed)")))],
         gaps=dict(line_regulation_mV_V=('0.086' if m=='TPS7A4901' else '0.14')+' % typ from VOUT + 1 V to 35 V: in mV/V it depends on the output that is set',
          load_regulation_mV_A='0.04 % typ over the load range: in mV/A it depends on the output that is set')))

P37 = {'ET':(('TO-220-3 (NDE)',3,None,RT),'77.9','35.5','NDE, no heat sink','case top; 1 at the tab'),'ESX':(('TO-263-3 (KTT)',3,None,RT),'41.8','43.5','KTT','case top'),'IMPX':('DCY','58.3','39.2','DCY','case top')}
for k,(pk,ja,jc,jw,jt) in P37.items():
    a,io = (400,.4) if k=='IMPX' else (500,.5)
    fam(file='lm2937',maker=TI,family='LM2937',pins='IN GND OUT',tab='GND',pkg=pk,
     summary=f'{a} mA bipolar low-dropout regulator, 500 mV dropout, {{out}}, 26 V input',
     rows=f'''vin_abs_max_V|4|//26|1|continuous; 60 V for 100 ms
tj_max_C|4|-40//{85 if k=='IMPX' else 125}|1|junction temperature, recommended operating conditions of this package
tj_abs_max_C|4|//150|1|maximum junction temperature
iout_max_A|5|//{a}|0.001|IOUT(MAX) of this package
theta_ja_K_W|4|/{ja}/|1|{jw}
theta_jc_K_W|4|/{jc}/|1|{jw.split(',')[0]}, {jt}
cout_min_uF|13|10//|1|over the whole operating temperature range
cout_esr_mohm|13|0.01//3|1000|range for stability|ohm''',
     figures=[dict(kind='esr_max',page=14,points=[(0,8.3),(.05,3.),(.5,3.)],axes=(('linear',0,.5),('log',.01,100)),cond='COUT 10 uF, VOUT 5 V; the stable region reaches down to the end of the axis, 0.01 ohm',title='Figure 19 ESR limits')],
     parts=[dict(mpn=f'LM2937{k if n!="10" or k!="ESX" else "ES"}-{n}/NOPB',v=v,rows=f'''vin_V|{q}|//26|1|maximum operational input voltage; at least VOUT + 1 V
vout_V|{q-(n=='10')}|{o}|1|5 mA to full load, over temperature
line_regulation_mV_V|{q-(n=='10')}|/{l}|1/(24-V)|VIN VOUT + 2 V to 26 V, 5 mA, max over temperature|mV
load_regulation_mV_A|{q}|/{d}|1/{io-.005:.3f}|5 mA to full load, max over temperature|mV
dropout@0.05|{q}|/110/250|1|max over temperature
dropout@{io}|{q}|/0.5/1|1000|max over temperature|V
ground@0.005|{q}|/2/10|1000|VIN VOUT + 2 V to 26 V, max over temperature|mA
ground@{io}|{q}|/10/20|1000|VIN VOUT + 5 V, max over temperature|mA
current_short_A|{q}|0.6/1/|1|output shorted''') for n,v,q,o,l,d in (('5.0',5.,5,'4.75/5/5.25','15/50','5/50'),('8.0',8.,5,'7.6/8/8.4','24/80','8/80'),('10',10.,6,'9.5/10/10.5','30/100','10/100'),
        ('12',12.,7,'11.4/12/12.6','36/120','12/120'),('15',15.,7,'14.25/15/15.75','45/150','15/150'))],
     gaps=dict(quiescent_uA='the smallest load of the table is 5 mA; the ground current there is in ground_current_vs_current',psrr_dB='the table gives no ripple rejection; the sheet has a figure of it that was not read'))

fam(file='lm78m',maker=TI,family='LM341, LM78M05',pins='IN GND OUT',tab='GND',
 summary='500 mA bipolar regulator, {out}, 35 V input',
 rows='''vin_V|4|//35|1|recommended operating conditions; at least VOUT + 1.8 V
vin_abs_max_V|4|//35|1|input voltage
iout_max_A|4|//0.5|1|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature''',
 parts=[dict(mpn=m+'/NOPB',v=v,pkg=(('TO-220-3 (NDE)' if pk=='NDE' else 'TO-252-3 (NDP)'),4,None,RT),rows=f'''theta_ja_K_W|5|{'/22.6/' if pk=='NDE' else '/38/'}|1|{pk}
theta_jc_K_W|5|{'/17.8/' if pk=='NDE' else '/48.4/'}|1|{pk}, case top; {'1.3' if pk=='NDE' else '4.4'} at the tab
vout_V|{q}|{o}|1|5 to 500 mA, -40 to 125 C
line_regulation_mV_V|{q}|//{l}|1/{n}|500 mA, over the input span of the table, 25 C|mV
load_regulation_mV_A|{q}|//{d}|1/.495|5 to 500 mA, 25 C|mV
quiescent_uA|{q}|/4/10|1000|500 mA, 25 C|mA
psrr@120|{q}|/{r}/|1|500 mA, 25 C''',notes=[f'The sheet asks for {w} V at the input to keep the line regulation at 500 mA (p. {q}), that is {w-v:.1f} V above the output.'])
   for m,pk,v,q,o,l,n,d,r,w in (('LM78M05CDTX','NDP',5.,5,'4.75/5/5.25',100,17.8,100,78,7.2),('LM78M05CT','NDE',5.,5,'4.75/5/5.25',100,17.8,100,78,7.2),('LM341T-5.0','NDE',5.,5,'4.75/5/5.25',100,17.8,100,78,7.2),
     ('LM341T-15','NDE',15.,6,'14.25/15/15.75',300,12.4,300,69,17.6))],
 gaps=dict(current_limit_A='the table gives none; the figure of the peak output current shows about 1 A at 25 C and 5 to 15 V across the part',
  dropout_mV='the table gives only the input voltage that keeps the line regulation at 500 mA (see the notes); figure 4 shows about 1.9 V at 500 mA',
  dropout_vs_current='the figure gives the dropout over temperature at 0, 250 and 500 mA; it is a bitmap and was not read',
  ground_current_vs_current='the table gives the quiescent current at one load, and at most 0.5 mA of change from 5 to 500 mA',
  cout_min_uF='stable without an output capacitor (p. 12)',cout_esr_mohm='stable without an output capacitor (p. 12)'))

fam(file='tlv733p',maker=TI,family='TLV733P',pins=SOT25,pkg='DBV5',
 summary='300 mA CMOS low-dropout regulator with enable and foldback current limit, stable without an output capacitor, {out}, 1.4-5.5 V input, 34 uA quiescent current',
 rows='''vin_V|6|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|5|//6.0|1|VIN
vout_V|6|±1.4%|1|TJ -40 to 125 C
iout_max_A|5|0//300|0.001|recommended operating conditions
line_regulation_mV_V|6|/1/|1|1 V input step|mV
load_regulation_mV_A|6|/25/|1/.299|1 to 300 mA, DBV|mV
quiescent_uA|6|/34/60|1|no load, TJ -40 to 125 C
psrr@100|6|/68/|1|VOUT 1.8 V, 300 mA
psrr@10000|6|/35/|1|VOUT 1.8 V, 300 mA
psrr@100000|6|/28/|1|VOUT 1.8 V, 300 mA
current_limit_A|6|360//700|0.001|folds back as the output falls
current_short_A|6|/{s}/|0.001|output shorted, {w} part
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/228.4/|1|DBV
theta_jc_K_W|5|/151.5/|1|DBV, case top
en_high_V|6|0.9//|1|enabled
en_low_V|6|//0.35|1|disabled''',parts=[],
 figures=[at('ground',9,1,(300,70),(299.2,59.6),'25 C','Fig. 14 ground pin current vs. output current')],
 gaps=dict(cout_min_uF='none is needed: the part is stable without an output capacitor (p. 16)',cout_esr_mohm='the part is stable without an output capacitor (p. 16)'))
_f = F[-1]
_f['rows'],_r = '',_f['rows']
_f['parts'] = [dict(mpn=f'TLV733{n}PDBVR',v=v,lib=lib,rows=_r.format(s=170 if v==3.3 else 150,w='3.3 V' if v==3.3 else '1.0 V')+f"\ndropout@0.3|6|{d}|1|output 2 % low, TJ -40 to 125 C, output voltage band of the table",figures=f) for n,v,lib,d,f in (
 ('12',1.2,'SBVM470','//450',[at('dropout',8,0,(300,400),(299.2,328.6),'VOUT 1.2 V, DBV, 25 C; the minimum input holds it up at low current','Fig. 7 dropout voltage vs. output current')]),
 ('18',1.8,'SBVM474','//300',[at('dropout',8,2,(300,275),(299.2,194.1),'VOUT 1.8 V, DBV, 25 C','Fig. 9 dropout voltage vs. output current')]),
 ('25',2.5,'SBVM473','//290',[]),
 ('33',3.3,'SBVM471','/125/270',[at('dropout',8,4,(300,300),(299.2,147.9),'VOUT 3.3 V, DBV, 25 C','Fig. 11 dropout voltage vs. output current')]))]

fam(file='ua78l',maker=TI,family='UA78L',pins='OUT GND IN',tab='GND',pkg=('SOT-89 (PK)',5,None,'the land drawing was not taken over'),
 summary='100 mA bipolar regulator with 1.7 V dropout, {out}',
 rows='''vin_abs_max_V|4|//45|1|new chip
iout_max_A|4|//100|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|new chip; the legacy C and AC parts start at 0 C
theta_ja_K_W|5|/54.7/|1|PK
theta_jc_K_W|5|/88.1/|1|PK, case top; 7.7 at the bottom''',
 parts=[dict(mpn='UA78L05ACPK',v=5.0,lib='SLVME11',rows='''vin_V|4|7//20|1|recommended operating conditions
vout_V|6|4.85//5.15|1|1 to 40 mA, VIN 7 to 20 V, TJ -40 to 125 C, new chip
line_regulation_mV_V|6|/32/33|1/13|VIN 7 to 20 V, TJ 25 C, new chip|mV
load_regulation_mV_A|6|/15/35|1/.099|1 to 100 mA, TJ 25 C, new chip|mV
psrr@120|6|48/55/|1|VIN 8 to 18 V, 40 mA, TJ 25 C, new chip
dropout@0.04|6|/1.7/|1000|TJ 25 C; the load is the 40 mA of the table heading|V
quiescent_uA|7|/3.53/3.95|1000|TJ 25 C, 40 mA, new chip|mA'''),
  dict(mpn='UA78L12ACPK',v=12.0,rows='''vin_V|4|14.5//27|1|recommended operating conditions
vout_V|7|11.65//12.35|1|1 to 40 mA, VIN 14 to 27 V, TJ -40 to 125 C, new chip
line_regulation_mV_V|7|/55/80|1/13|VIN 14 to 27 V, TJ 25 C, new chip|mV
load_regulation_mV_A|8|/22/70|1/.099|1 to 100 mA, TJ 25 C, new chip|mV
psrr@120|7|40/50/|1|VIN 15 to 25 V, 40 mA, TJ 25 C, new chip
dropout@0.04|8|/1.7/|1000|TJ 25 C; the load is the 40 mA of the table heading|V
quiescent_uA|8|/3.84/4.350|1000|TJ 25 C, 40 mA, new chip|mA''')],
 notes=['TI ships two chips under this number; the record holds the new-chip rows.'],
 gaps=dict(current_limit_A='the sheet gives no current limit',cout_min_uF='0.1 uF is recommended; the part does not need a capacitor for stability (p. 4 note)'))

fam(file='tps7a26',maker=TI,family='TPS7A26',pins='OUT NC PG EN GND IN',pkg='DRV',
 summary='500 mA CMOS low-dropout regulator with enable and power good, {out}, 2.4-18 V input, 2 uA quiescent current',
 rows='''vin_V|4|2.4//18|1|recommended operating conditions
vin_abs_max_V|4|//20|1|VIN
iout_max_A|4|0//500|0.001|recommended operating conditions
dropout@0.1|5|/92/145|1|TJ -40 to 125 C
dropout@0.25|5|/173/280|1|TJ -40 to 125 C
dropout@0.5|5|/355/590|1|TJ -40 to 125 C
current_limit_A|5|525/717/970|0.001|output at 90 %
ground@0|5|/2/4.5|1|TJ -40 to 125 C
ground@0.001|5|/15/|1|TJ 25 C
psrr@10|5|/75/|1|1 mA
psrr@100|5|/62/|1|1 mA
psrr@1000|5|/52/|1|1 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/73.3/|1|DRV
theta_jc_K_W|4|/90.6/|1|DRV, case top; 14.3 at the pad
cout_min_uF|4|1/2.2/100|1|recommended operating conditions
en_high_V|5|0.9//|1|enabled
en_low_V|5|//0.4|1|disabled''',
 figures=[at('dropout',6,5,(.5,600),(.4986,342.8),'VIN 2.4 V, 25 C; it is lower at higher input: 244 mV at 0.5 A and 18 V (Fig. 7)','Fig. 6 dropout voltage vs. output current',scale=(1,1)),
  at('ground',7,5,(.5,240),(.4986,136.3),'VOUT 1.24 V, 25 C','Fig. 12 ground current vs. output current',scale=(1,1))],
 parts=[dict(mpn='TPS7A2601DRVR',lib='SBVM940',pins='OUT FB PG EN GND IN',rows='''reference_V|5|1.228/1.24/1.252|1|FB, TJ -40 to 125 C
vout_V|4|1.24//|1|the upper end is the input less the dropout''',
  gaps=dict(line_regulation_mV_V='0.1 % max from VOUT + 0.8 V to 18 V (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.5 % max from 1 to 500 mA (p. 5): in mV/A it depends on the output that is set'),
  equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 1.24 V, R1 + R2 at most V_OUT/(100*I_FB)',loc='p. 21 eq. 10',check='R1 3.64 Mohm, R2 1.18 Mohm: 1.24*(1 + 3.085) = 5.07 V (computed); the example of the sheet is a 5 V output')))]
 +[dict(mpn=f'TPS7A26{n}DRVR',v=v,rows='''vout_V|5|±1%|1|TJ -40 to 125 C
line_regulation_mV_V|5|//0.1|10*V/(17.2-V)|1 mA, VIN from VOUT + 0.8 V to 18 V|%
load_regulation_mV_A|5|//0.5|10*V/.499|1 to 500 mA|%''') for n,v in (('18',1.8),('25',2.5),('33',3.3),('50',5.0))])

fam(file='tlv767',maker=TI,family='TLV767',pins='OUT SNS GND EN GND IN',pkg='DRV',
 summary='1 A low-dropout regulator with enable, {out}, 2.5-16 V input, 50-60 uA quiescent current',
 rows='''vin_V|5|2.5//16|1|recommended operating conditions; 0.8 A below 3 V
vin_abs_max_V|5|//18|1|VIN
iout_max_A|5|0//1|1|recommended operating conditions, VIN at least 3 V; 0.8 A below
dropout@0.8|6|/0.8/1.3|1000|VIN 2.5 to 3 V, output 5 % low, TJ -40 to 125 C|V
dropout@1|6|/0.9/1.4|1000|VIN at least 3 V, DRV package, output 5 % low, TJ -40 to 125 C|V
current_limit_A|6|1.1//1.6|1|output at 90 %, VIN at least 3 V
current_short_A|6|150/250/350|0.001|output shorted, DRV package
ground@1|6|/1.5/|1000|VIN at least 3 V|mA
psrr@120|6|/70/|1|VIN 3.3 V, VOUT 1.8 V, 300 mA
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/77.7/|1|DRV
theta_jc_K_W|6|/92.3/|1|DRV, case top; 18.9 at the pad
cout_min_uF|5|1/2.2/220|1|recommended operating conditions; 0.5 uF effective is the minimum
cout_esr_mohm|5|2//500|1|recommended operating conditions
en_high_V|6|1.2//|1|enabled
en_low_V|6|//0.4|1|disabled''',
 figures=[at('dropout',10,5,(1,1.4),(.9973,.9097),'VIN 3.0 V, TJ 25 C','Fig. 7-17 dropout voltage vs. output current',scale=(1,1e3)),
  at('ground',9,1,(1,2.5),(.9973,1.603),'VIN 3.0 V, TJ 25 C','Fig. 7-7 ground current vs. output current',scale=(1,1e3))],
 linked={'SLVMCY1':'TLV76701 transient model, plain text; its circuit differs from the other TI regulators and no value was taken from it','SLVMCY2':'encrypted PSpice library: it runs in PSpice, its values cannot be read'},
 parts=[dict(mpn='TLV76701DRVR',pins='OUT FB GND EN GND IN',rows='''vout_V|5|0.8//14.6|1|recommended operating conditions
reference_V|6|/0.8/|1|feedback voltage; -1 to 1 % over temperature
quiescent_uA|6|/50/80|1|no load''',gaps=dict(line_regulation_mV_V='0.02 %/V typ (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.1 typ, 0.5 %/A max (p. 6): in mV/A it depends on the output that is set'),
  equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.8 V, divider current at least 5 uA or a 10 pF feed-forward capacitor',loc='adjustable device feedback resistors',check='R1 31.25 kohm, R2 10 kohm: 0.8*(1 + 3.125) = 3.3 V (computed)')))]
 +[dict(mpn=f'TLV767{n}DRVR',v=v,rows='''vout_V|6|±1%|1|1 mA to 1 A, VIN at least 3 V, TJ -40 to 125 C
quiescent_uA|6|/60/95|1|no load, fixed output
line_regulation_mV_V|6|/0.02/|10*V|10 mA, VIN from VOUT + 1.5 V to 16 V|%/V
load_regulation_mV_A|6|/0.1/0.5|10*V|1 mA to 1 A, VIN at least 3 V|%/A''') for n,v in (('08',.8),('18',1.8),('28',2.8),('33',3.3),('50',5.0))])

fam(file='tlv702',maker=TI,family='TLV702',pins=SOT25,pkg='DBV5',
 summary='300 mA CMOS low-dropout regulator with enable, {out}, 2-5.5 V input, 35 uA quiescent current',
 rows='''vin_V|4|2//5.5|1|recommended operating conditions
vin_abs_max_V|4|//6|1|IN
vout_V|5|±2%|1|TJ -40 to 125 C
iout_max_A|4|0//300|0.001|recommended operating conditions
line_regulation_mV_V|5|/1/5|1/(5.5-V-.5)|10 mA, VIN from VOUT + 0.5 V to 5.5 V|mV
load_regulation_mV_A|5|/1/15|1/.3|0 to 300 mA|mV
dropout@0.3|5|/260/375|1|output 2 % low, TJ -40 to 125 C
current_limit_A|5|320/500/860|0.001|output at 90 %
ground@0|5|/35/55|1|TJ -40 to 125 C
ground@0.3|5|/370/|1|VIN = VOUT + 0.5 V
psrr@1000|5|/68/|1|VIN 2.3 V, VOUT 1.8 V, 10 mA
tj_max_C|5|-40//125|1|operating junction temperature
theta_ja_K_W|4|/249.2/|1|DBV
theta_jc_K_W|4|/136.4/|1|DBV, case top
en_high_V|5|0.9//|1|enabled
en_low_V|5|0//0.4|1|disabled
cout_min_uF|13|0.1/1/|1|0.1 uF effective is the minimum for stability; a 1 uF X5R or X7R part is recommended
cout_esr_mohm|13|//200|1|less than''',
 figures=[at('dropout',6,4,(300,300),(299.9,197.5),'VOUT 4.8 V, 25 C; it is higher at lower input: about 260 mV at 2.25 V and 0.3 A (Fig. 4)','Fig. 5 dropout voltage vs. output current'),
  at('ground',7,1,(300,450),(299.9,372.1),'VOUT 1.8 V, 25 C','Fig. 8 ground pin current vs. load current')],
 parts=[dict(mpn=f'TLV702{n}DBVR',v=v,locked=[lib]) for n,v,lib in (('12',1.2,'SLVM151'),('18',1.8,'SLVM152'),('25',2.5,'SLVM154'),('28',2.8,'SLVM155'),('30',3.0,'SLVM157'),('33',3.3,'SLVM159'))])

fam(file='C86534',maker='Torex Semiconductor',family='XC6220',rev='XC6220; undated',pins='VIN VSS CE NC VOUT',pkg=('SOT-25',4,None,RT),
 summary='1 A CMOS low-dropout regulator with enable and output discharge, {out}, 1.6-6 V input, 8 uA at light load, switches to its fast mode by itself',
 rows='''vin_V|5|1.6//6.0|1|recommended operating range
vin_abs_max_V|4|//6.5|1|VIN
iout_max_A|5|1000//|0.001|output current with VOUT held
line_regulation_mV_V|5|/0.01/0.20|10*V|input line|%/V
load_regulation_mV_A|5|/10/45|1/.29|10 to 300 mA|mV
ground@0.01|5|/50/108|1|high-speed mode
quiescent_uA|5|/8/18|1|power-save mode, 0.1 mA output
psrr@1000|6|/50/|1|30 mA
current_limit_A|6|1005/1200/|0.001|
current_short_A|6|/180/|0.001|output at ground
en_high_V|6|1.2//|1|CE high
en_low_V|6|//0.4|1|CE low
theta_ja_K_W|26|/166.67/|1|SOT-25 on the 40 x 40 mm board of the sheet, half of it copper on both faces
tj_max_C|26|//125|1|the junction limit behind the power ratings of that board''',
 parts=[dict(mpn=f'XC6220B{n}1MR-G',v=v,printed='XC6220',rows=f"""{'vout_V|5|±1%|1|30 mA' if v>2 else f'vout_V|7|{v-.02:.4f}/{v:.2f}/{v+.02:.4f}|1|high-speed mode'}
dropout@0.3|{p}|{d}|1|voltage chart
dropout@1|{p}|//{460 if v<1.5 else 655}|1|voltage chart
dropout_300mA_mV|{p}|{d}|1|0.3 A, the only current with a typical value
cout_min_uF|9|{c}//|1|recommended with 10 uF at the input; {w}""",
   figures=[at('dropout',15,0,(1000,600),(1001,264.2),'VOUT 5.0 V, 25 C','dropout voltage vs. output current, XC6220x501')] if v==5 else [])
  for n,v,p,d,c,w in (('12',1.2,7,'/150/215',47,'22 uF with 22 uF there, 47 uF with 4.7 uF'),('15',1.5,7,'/100/150',22,'10 uF with 22 uF there, 47 uF with 4.7 uF'),
   *((n,v,7,d,6.8,'6.8 uF with 22 uF there, 47 uF with 4.7 uF') for n,v,d in (('18',1.8,'/85/130'),('25',2.5,'/65/110'),('28',2.8,'/65/110'))),
   *((n,v,8,'/60/95',4.7,'4.7 uF with 22 uF there, 47 uF with 4.7 uF') for n,v in (('30',3.0),('33',3.3))),('50',5.0,8,'/53/85',10,'6.8 uF with 22 uF there, 47 uF with 4.7 uF'))],
 notes=['Type B: CE active high without a pull-down, output discharge through the internal switch. The regulator is in power-save mode at light load and changes to the high-speed mode by itself above a few milliamperes.'])

def ap2204(pk):
    return dict(K=dict(pins='IN GND EN NC OUT',pkg=('SOT-23-5',3,None,RT)),R=dict(pins='IN GND OUT',pkg=('SOT-89',3,None,RT)),RA=dict(pins='GND IN OUT',pkg=('SOT-89',3,None,RT)),RB=dict(pins='OUT GND IN',pkg=('SOT-89',3,None,RT)))[pk]
fam(file='C156303',maker='Diodes Incorporated',family='AP2204',rev='DS37168 Rev. 6 - 3',gaps=dict(current_limit_A='the sheet gives no current limit; iout_max_A is the current at which the output has fallen by 2 %'),
 summary='150 mA low-dropout regulator, {out}, 2.6-24 V input, 20 uA ground current; not recommended for new designs',
 rows='''vin_V|4|2.6//24|1|recommended operating conditions
vin_abs_max_V|4|//38|1|VIN
tj_max_C|4|-40//125|1|operating junction temperature
vout_V|5|98%,102%|1|over temperature
iout_max_A|5|150/200/|0.001|output 2 % low, VIN - VOUT 1 V
line_regulation_mV_V|5|/0.05/|10*V/(23-V)|VIN from VOUT + 1 V to 24 V|%
load_regulation_mV_A|5|/0.5/|10*V/.149|1 to 150 mA|%
dropout@0.0001|5|/100/150|1|TJ 25 C
dropout@0.05|5|/270/350|1|TJ 25 C
dropout@0.1|5|/320/460|1|TJ 25 C
dropout@0.15|5|/360/500|1|TJ 25 C
ground@0|5|/20/|1|
ground@0.0001|5|/50/|1|
ground@0.05|5|/0.5/|1000||mA
ground@0.1|5|/1.3/|1000||mA
ground@0.15|5|/2.5/|1000||mA
psrr@100|5|/60/|1|0.5 Vpp ripple, VIN = VOUT + 1 V
psrr@1000|5|/60/|1|0.5 Vpp ripple, VIN = VOUT + 1 V
cout_min_uF|5|/2.2/|1|the value the table is specified with; the sheet states no lower limit''',
 parts=[dict(mpn=f'AP2204{k}-{v}TRG1',v=float(v),rows=('en_high_V|5|2.0//|1|enable high\nen_low_V|5|//0.4|1|enable low\n' if k=='K' else '')+(
   'theta_ja_K_W|4|/250/|1|SOT-23-5\ntheta_jc_K_W|5|/43/|1|SOT-23-5' if k=='K' else 'theta_ja_K_W|4|/165/|1|SOT-89\ntheta_jc_K_W|5|/27/|1|SOT-89'),
   gaps={} if k=='K' else dict(en_high_V='the SOT-89 part has no enable pin'),**ap2204(k))
  for k,vs in (('K','1.5 1.8 2.5 2.8 3.0 3.3 5.0'),('R','1.5 1.8 2.5 2.8 3.0 3.3 5.0'),('RA','3.3 5.0'),('RB','3.3 5.0')) for v in vs.split()],
 notes=['The sheet marks the family as not recommended for new design. The SOT-89 pin order differs between AP2204R, AP2204RA and AP2204RB.'])

AP2210 = '''iout_max_A|{p}|300//|0.001|load regulation and dropout test current
line_regulation_mV_V|{p}|/1.5/4.5|1/(12.2-V)|VIN from VOUT + 1 V to 13.2 V|mV
load_regulation_mV_A|{p}|/1/6|1/.2999|0.1 to 300 mA|mV
dropout@0.0001|{p}|/15/50|1|TJ 25 C
dropout@0.05|{p}|/110/150|1|TJ 25 C
dropout@0.1|{p}|/140/250|1|TJ 25 C
dropout@0.15|{p}|/165/275|1|TJ 25 C
dropout@0.3|{p}|/250/400|1|TJ 25 C
ground@0.0001|{p}|/100/150|1|TJ 25 C
ground@0.05|{p}|/350/600|1|TJ 25 C
ground@0.15|{p}|/1.3/1.9|1000|TJ 25 C|mA
ground@0.3|{p}|/4/10|1000|TJ 25 C|mA
psrr@100|{p}|/75/|1|100 uA
current_short_A|{p}|/450/900|0.001|output at ground
'''
fam(file='C176959',maker='Diodes Incorporated',family='AP2210',rev='DS37517 Rev. 4 - 2',
 summary='300 mA low-dropout bipolar regulator, {out}, 2.5-13.2 V input, 250 mV dropout at 300 mA',
 rows='''vin_V|4|2.5//13.2|1|recommended operating conditions
vin_abs_max_V|4|//15|1|supply input
tj_max_C|4|-40//125|1|operating junction temperature
theta_ja_K_W|4|/200/|1|no heat sink
cout_min_uF|23|1.0//|1|without a bypass capacitor; 2.2 uF with 100 pF at BYP, the largest bypass capacitor allowed''',
 figures=[at('esr_max',22,1,(300,1001),(300,12.98),'COUT 1 uF, no bypass capacitor','ESR vs. output current, COUT 1 uF',scale=(.001,1)),
  at('esr_min',22,1,(300,1001),(300,.03292),'COUT 1 uF, no bypass capacitor','ESR vs. output current, COUT 1 uF',scale=(.001,1)),
  at('ground',20,2,(300,5),(300,3.23),'AP2210-3.0, 25 C; the table has 4 mA typ at 300 mA','ground pin current vs. output current',scale=(1e-3,1e3))],
 parts=[dict(mpn=f'AP2210{k}-{v}TRG1',v=float(v),pins='IN GND EN BYP OUT' if k=='K' else 'GND OUT IN',pkg=('SOT-23-5' if k=='K' else 'SOT-23-3',3,None,RT),
   rows=AP2210.format(p=p)+f'vout_V|{p}|±1%|1|100 uA, TJ 25 C; 2 % over temperature'+('\nen_high_V|6|2.0//|1|enabled\nen_low_V|6|//0.18|1|disabled, over temperature' if k=='K' else ''))
  for k in 'KN' for v,p in (('2.8',7),('3.0',9),('3.3',11),('3.6',13),('4.0',15),('5.0',17))])

HT75 = '''vin_V|{p}|//30|1|input voltage
vout_V|{p}|{vo}|1|VIN = VOUT + 2 V, 10 mA
line_regulation_mV_V|{p}|//0.2|10*V|VIN from VOUT + 1 V to 30 V, 1 mA|%/V
load_regulation_mV_A|{p}|/25/60|1/{dl}|1 mA to {hi} mA|mV
quiescent_uA|{p}|/2.5/4.0|1|no load
'''
fam(file='C14289',maker='Holtek Semiconductor',family='HT75xx-1',rev='2.81',pins='GND IN OUT',pkg=('SOT-89',4,None,RT),
 summary='CMOS regulator for battery supplies, {out}, 30 V input, 2.5 uA quiescent current',
 rows='''vin_abs_max_V|4|//33|1|supply voltage
theta_ja_K_W|5|//200|1|SOT-89, no air flow and no heat sink; the table prints a maximum only''',
 gaps=dict(current_limit_A='the sheet gives no current limit',psrr_dB='not specified',cout_min_uF='the sheet states no lower limit; every application circuit (p. 17) is drawn with 10 uF',tj_max_C='the sheet gives 150 C as the absolute maximum chip temperature (p. 5) and an ambient range of -40 to 85 C, no operating junction range'),
 parts=[dict(mpn=f'HT75{n}-1',v=v,rows=HT75.format(p=p,vo=vo,dl=(hi-1)/1e3,hi=hi)+f'iout_max_A|{p}|{io}/|0.001|output current\n'+dr.format(p=p))
  for n,v,p,vo,i,hi,io,dr in (('33',3.3,7,'3.201/3.300/3.399',100,50,'70/100','dropout@0.001|{p}|/25/55|1|output 2 % low'),
                    ('50',5.0,10,'4.850/5.000/5.150',150,70,'100/150','dropout@0.001|{p}|/25/55|1|output 2 % low'))],
 notes=['The only sheet available without a login is the Chinese edition. Dropout is specified at 1 mA only: at tens of milliamperes it is far higher and the sheet does not say by how much.'])

MCPK = {'CB':('SOT-23A','GND OUT IN',336,110),'MB':('SOT-89','GND IN OUT',180,None),'DB':('SOT-223','IN GND OUT',62,15)}
MCPT = {'CB':None,'MB':'IN','DB':'GND'}                      # the tab as in table 3-1 of the sheet
fam(file='C144183',maker='Microchip Technology',family='MCP1703A',rev='DS20005122B',
 summary='250 mA CMOS low-dropout regulator, {out}, 2.7-16 V input, 2 uA quiescent current',
 rows='''vin_V|3|2.7//16.0|1|input operating voltage; at least the output maximum plus the dropout maximum
vin_abs_max_V|3|//18|1|VDD
vout_V|3|±2.0%|1|100 uA, 25 C; 3 % over temperature
line_regulation_mV_V|3|/0.1/0.3|10*V|VIN from its minimum to 16 V|%/V
quiescent_uA|3|/2.0/5|1|no load
psrr@100|4|/35/|1|VOUT 5.0 V, 10 mA, no input capacitor
current_limit_A|16|/500/|0.001|typical current limit, 25 C, text
current_short_A|3|/400/|0.001|average current 10 ms after the short
tj_max_C|4|-40//125|1|operating junction temperature
cout_min_uF|13|1.0//22|1|output capacitance
cout_esr_mohm|13|0//2.0|1000|ceramic, tantalum or aluminium|ohm''',
 parts=[dict(mpn=f'MCP1703AT-{n}02E/{k}',v=v,printed=f'MCP1703AT-{n}02E',pins=pin,tab=MCPT[k],pkg=(pk,1,None,RT),
   rows=f'theta_ja_K_W|4|/{ja}/|1|{pk}, 4-layer board'+(f'\ntheta_jc_K_W|4|/{jc}/|1|{pk}' if jc else '')
   +('\niout_max_A|3|50/100/|0.001|VIN at least 2.7 V; 200 mA min with VIN of 3.45 V or more\nload_regulation_mV_A|3|/1.0/2.5|10*V/.199|1 to 200 mA|%' if v<2.5 else
     f'\niout_max_A|3|250//|0.001|VOUT of 2.5 V or more\nload_regulation_mV_A|3|/1.0/2.5|10*V/.249|1 to 250 mA|%\ndropout@0.25|4|{d}|1|output 2 % low, 25 C'),
   gaps={} if v>=2.5 else dict(dropout_mV='not specified below 2.5 V output, where the 2.7 V minimum input and the current table on p. 3 set the headroom'),
   figures=[at('dropout',7,1,(250,1),(250,.6082),'VOUT 2.5 V, 25 C','Figure 2-14 dropout voltage vs. load current',scale=(1e-3,1e3)),at('ground',5,3,(250,60),(250,21.86),'VOUT 2.5 V, VIN 3.5 V','Figure 2-5 ground current vs. load current')] if v==2.5 else
     [at('dropout',7,2,(250,.5),(250.5,.3538),'VOUT 5.0 V, 25 C','Figure 2-15 dropout voltage vs. load current',scale=(1e-3,1e3)),at('ground',5,3,(250,60),(250.5,22.82),'VOUT 5.0 V, VIN 6.0 V','Figure 2-5 ground current vs. load current')] if v==5 else
     [at('ground',5,1,(200,60),(200.4,31.07),'VOUT 1.2 V, VIN 2.7 V','Figure 2-4 ground current vs. load current')] if v==1.2 else [])
  for k,(pk,pin,ja,jc) in MCPK.items() for n,v,d in (('12',1.2,''),('15',1.5,''),('18',1.8,''),('25',2.5,'/750/1100'),('28',2.8,'/625/975'),('30',3.0,'/625/975'),('33',3.3,'/525/725'),('40',4.0,'/525/725'),('50',5.0,'/330/650'))],
 notes=['Package suffix: CB SOT-23A, MB SOT-89, DB SOT-223. The SOT-89 and SOT-223 pin orders differ.'])

fam(file='C500795',maker='Diodes Incorporated',family='AP7361C',rev='DS37274 Rev. 5 - 2',pins='IN GND OUT',tab='GND',pkg=('SOT-223',2,None,RT),
 summary='1 A CMOS low-dropout regulator, {out}, 2.2-6 V input, 60 uA quiescent current',
 rows='''vin_V|4|2.2//6.0|1|recommended operating conditions
vin_abs_max_V|4|//6.5|1|input voltage
iout_max_A|5|1.0//|1|VIN = VOUT + 1 V
line_regulation_mV_V|5|/0.01/0.1|10*V|VIN from VOUT + 1 V to 5.5 V, 100 mA, 25 C|%/V
quiescent_uA|5|/60/80|1|no load
current_limit_A|5|1.1/1.5/|1|VIN = VOUT + 1 V
current_short_A|5|/400/|0.001|output below 15 %
psrr@1000|5|/75/|1|100 mA
psrr@10000|5|/55/|1|100 mA
tj_max_C|4|-40//150|1|operating junction temperature, in the absolute maximum table
theta_ja_K_W|6|/110/|1|SOT-223, minimum recommended pads on an FR-4 board
cout_min_uF|2|2.2//|1|ceramic''',
 figures=[dict(kind='esr_max',page=12,points=[(0,10.),(1.,10.)],cond='-40 to 85 C; the stable region starts at 0 ohm',title='ESR vs. output current')],
 parts=[dict(mpn=f'AP7361C-{n}E-13',v=v,printed='AP7361C-XXE-13',rows=f"""vout_V|5|{'0.99x,1.01x' if v>=1.5 else '±0.015V'}|1|100 mA, 25 C
load_regulation_mV_A|5|//{1.5 if v<=1.2 else 1.0}|10*V/.999|1 mA to 1 A|%
dropout@0.3|5|{a}|1|output 2 % low
dropout@1|5|{b}|1|output 2 % low""") for n,v,a,b in (('12',1.2,'/500/540','/710/'),('15',1.5,'/200/250','/570/'),('18',1.8,'/200/250','/570/'),('25',2.5,'/200/250','/440/'),('28',2.8,'/90/140','/340/'),('33',3.3,'/90/140','/340/'))])

AP2114 = '''iout_max_A|{p}|1//|1|output 1.5 % low
load_regulation_mV_A|{p}|/0.2/1.0|10*V|1 mA to 1 A|%/A
line_regulation_mV_V|{p}|/0.02/0.1|10*V|VIN from VOUT + 1 V to 6 V, 30 mA|%/V
quiescent_uA|{p}|{iq}|1|no load
dropout@1|{p}|{d}|1|25 C
psrr@100|{p}|/{sr}/|1|100 mA
psrr@1000|{p}|/{sr}/|1|100 mA
current_short_A|{p}|/50/|0.001|output at ground
theta_jc_K_W|{p}|/50.9/|1|SOT-223
'''
fam(file='C150716',maker='BCD Semiconductor (Diodes Incorporated)',family='AP2114',rev='Rev. 2. 2',
 summary='1 A CMOS low-dropout regulator, {out}, 2.5-6 V input, fold-back to 50 mA into a short',
 rows='''vin_V|7|2.5//6.0|1|recommended operating conditions
vin_abs_max_V|7|//6.5|1|input voltage
theta_ja_K_W|7|/128/|1|SOT-223
cout_min_uF|1|/4.7/|1|stable with 4.7 uF ceramic, tantalum or aluminium''',
 gaps=dict(tj_max_C='150 C is the absolute maximum junction temperature (p. 7); the sheet gives an ambient range of -40 to 85 C and no operating junction range'),
 parts=[dict(mpn=f'AP2114{h}-{v}TRG1',v=float(v),pins=pin,tab='OUT' if h=='H' else 'GND',pkg=('SOT-223',2,None,RT),
   rows=AP2114.format(p=p,d=d,iq=iq,sr=sr)+f'vout_V|{p}|±1.5%|1|1 to 30 mA',
   figures=[at('ground',14,ix,fr,en,f'AP2114-{v}, TA -40 C; the 25 and 85 C curves lie on it','ground current vs. output current',scale=(1,1))] if ix is not None else [])
  for h,pin in (('H','GND OUT IN'),('HA','IN GND OUT')) for v,p,d,iq,sr,ix,fr,en in (('1.2',8,'/1200/1300','/60/75',68,0,(1,500),(1.002,295.4)),('1.5',9,'/800/1000','/60/75',68,None,0,0),
   ('1.8',10,'/500/700','/60/75',68,1,(1,400),(1.002,327)),('2.5',11,'/450/750','/60/80',65,2,(1,400),(1.002,327.2)),('3.3',12,'/450/750','/65/90',65,3,(1,500),(1.002,333.5)))],
 notes=['AP2114H has GND, OUT, IN on pins 1 to 3 and OUT on the tab; AP2114HA has IN, GND, OUT and GND on the tab (figure 2, p. 2).'])

fam(file='C915681',maker='STMicroelectronics',family='L78L',rev='DocID2145 Rev 26',gaps=dict(current_limit_A='internal limiting; the tables give no value',vin_V=VIN_ABSOLUTE+'it tests the 5 V part from 7 to 20 V (p. 16)'),pins='OUT GND IN',tab='GND',pkg=('SOT-89',4,None,RT),
 summary='100 mA bipolar regulator, {out}, 30 V input, 2 V dropout',
 rows='''vin_abs_max_V|5|//30|1|DC input voltage, outputs of 3.3 to 9 V
iout_max_A|5|//100|0.001|output current in the absolute maximum table
vout_V|16|4.8/5/5.2|1|TJ 25 C; 4.75 to 5.25 V over temperature
line_regulation_mV_V|16|//150|1/12.7|VIN 7.3 to 20 V, TJ 25 C|mV
load_regulation_mV_A|16|//60|1/.099|1 to 100 mA, TJ 25 C|mV
quiescent_uA|16|//6|1000|TJ 25 C|mA
psrr@120|16|41/49/|1|VIN 8 to 18 V, 40 mA
dropout@0.04|16|/2/|1000|the current is the general test current of the table|V
theta_ja_K_W|5|//55|1|SOT-89 with 6 cm2 of copper
theta_jc_K_W|5|//15|1|SOT-89
cout_min_uF|16|/0.1/|1|test circuit value; the sheet states no lower limit''',
 parts=[dict(mpn='L78L05ABUTR',v=5.0,rows='tj_max_C|5|-40//125|1|operating junction temperature'),dict(mpn='L78L05ACUTR',v=5.0,rows='tj_max_C|5|0//125|1|operating junction temperature')])

fam(file='tlv757p',maker=TI,family='TLV757P',pins=SOT25,pkg='DBV5',
 summary='1 A CMOS low-dropout regulator with enable and output discharge, {out}, 1.45-5.5 V input, 25 uA quiescent current',
 rows='''vin_V|4|1.45//5.5|1|recommended operating conditions
vin_abs_max_V|4|//6.0|1|supply voltage
vout_V|5|±1.5%|1|TJ -40 to 125 C
iout_max_A|4|0//1|1|recommended operating conditions
line_regulation_mV_V|5|/2/|1/(5-V)|VIN from VOUT + 0.5 V to 5.5 V|mV
load_regulation_mV_A|5|/0.060/|1000|0.1 mA to 1 A, DBV, VIN at least 2.4 V|V/A
quiescent_uA|5|/25/40|1|no load; typ 25 C, max -40 to 125 C
current_limit_A|5|1.2/1.55/1.78|1|VIN = VOUT + dropout + 0.25 V
current_short_A|5|/755/|0.001|output shorted
psrr@1000|6|/52/|1|50 mA, VIN = VOUT + 1 V
psrr@100000|6|/46/|1|50 mA, VIN = VOUT + 1 V
psrr@1000000|6|/52/|1|50 mA, VIN = VOUT + 1 V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/231.1/|1|DBV, JEDEC board; 100.8 on the maker's evaluation board
theta_jc_K_W|5|/118.4/|1|DBV, case top
cout_min_uF|4|1//200|1|recommended operating conditions; the text asks for 0.47 uF effective for stability (p. 15)
en_high_V|6|1//|1|enabled
en_low_V|6|//0.3|1|disabled''',
 figures=[at('ground',9,6,(1000,1400),(997.3,1153),'0 C; at 1 A 1103 uA at -40 C and 1304 uA at 125 C','Fig. 5-18 ground pin current vs. output current')],
 parts=[dict(mpn=f'TLV757{n}PDBVR',v=v,lib=lib,rows=f'dropout@1|6|{d}|1|typ 25 C, max -40 to 125 C, output voltage band of the table',
   figures=[at('dropout',9,2,(1000,400),(997.2,296.3),'VOUT 3.3 V, 25 C','Fig. 5-14 dropout voltage vs. output current')] if v==3.3 else [])
  for n,v,lib,d in (('12',1.2,'SBVM773','/1000/1100'),('15',1.5,'SBVM761','/700/850'),('18',1.8,'SBVM780','/650/800'),('25',2.5,'SBVM762','/500/650'),('28',2.8,'SBVM759','/500/650'),('30',3.0,'SBVM771','/500/650'),('33',3.3,'SBVM764','/300/475'))])

fam(file='tlv743p',maker=TI,family='TLV743P',pins=SOT25,pkg='DBV5',
 summary='300 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.4-5.5 V input, 34 uA quiescent current, fold-back current limit',
 rows='''vin_V|5|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|5|//6|1|VIN
vout_V|6|±1.4%|1|TJ -40 to 125 C
iout_max_A|5|0//300|0.001|recommended operating conditions
line_regulation_mV_V|6|/1/|1|for 1 V of input change from the nominal test input|mV
load_regulation_mV_A|6|/25/|1/.299|1 to 300 mA; the table prints 16 and 25 mV, both under the DBV package, and the larger is taken|mV
psrr@100|6|/68/|1|VOUT 1.8 V, 300 mA
psrr@10000|6|/35/|1|VOUT 1.8 V, 300 mA
psrr@100000|6|/28/|1|VOUT 1.8 V, 300 mA
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/228.4/|1|DBV
theta_jc_K_W|5|/151.5/|1|DBV, case top
quiescent_uA|6|/34/60|1|no load
current_limit_A|7|360//700|0.001|output current limit; folds back as the output falls
cout_min_uF|6|/1/|1|the value of the table and of the feature list; the sheet states no lower limit
en_high_V|6|0.9//|1|enabled
en_low_V|6|//0.35|1|disabled''',
 figures=[at('ground',10,1,(300,70),(299.2,59.6),'VOUT 1.8 V, 25 C','Fig. 14 ground pin current vs. output current')],
 parts=[dict(mpn=f'TLV743{n}PDBVR',v=v,lib=lib,rows=f'dropout@0.3|6|{d}|1|output 2 % low, TJ -40 to 125 C\ncurrent_short_A|7|/{170 if v==3.3 else 150}/|0.001|output shorted, {"3.3" if v==3.3 else "1"} V part',
   figures=[at('dropout',9,*f)] if f else [])
  for n,v,lib,d,f in (('12',1.2,'SBVM693','//450',(0,(300,400),(299.2,328.6),'VOUT 1.2 V, DBV, 25 C','Fig. 7 dropout voltage vs. output current')),
   ('15',1.5,'SBVM695','//400',None),('18',1.8,'SBVM697','//300',(2,(300,275),(299.2,194.1),'VOUT 1.8 V, DBV, 25 C','Fig. 9 dropout voltage vs. output current')),
   ('25',2.5,'SBVM700','//290',None),('28',2.8,'SBVM702','//290',None),('30',3.0,'SBVM705','//290',None),
   ('33',3.3,'SBVM708','/125/270',(4,(300,300),(299.2,147.9),'VOUT 3.3 V, DBV, 25 C; the table has 125 mV typ','Fig. 11 dropout voltage vs. output current')))])

fam(file='tps7a05',maker=TI,family='TPS7A05',pins=SOT25,pkg='DBV5',
 summary='200 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.4-5.5 V input, 1 uA quiescent current',
 rows='''vin_V|6|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|6|//6.0|1|IN
iout_max_A|6|0//200|0.001|recommended operating conditions
line_regulation_mV_V|7|/5/18|1/(5-V)|VIN from VOUT + 0.5 V to 5.5 V; typ over -40 to 85 C, max to 125 C|mV
load_regulation_mV_A|7|/20/55|1/.1999|0.1 to 200 mA, DBV; typ over -40 to 85 C, max to 125 C|mV
quiescent_uA|7|0.6/1/3|1|1 uA load; min and typ 25 C, max -40 to 125 C
current_limit_A|7|210/450/700|0.001|output at 90 %
current_short_A|7|65/150/|0.001|output at ground
psrr@1000|8|/40/|1|30 mA
psrr@500000|8|/30/|1|30 mA
psrr@1000000|8|/40/|1|30 mA
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/185.6/|1|DBV
theta_jc_K_W|6|/104.3/|1|DBV, case top
cout_min_uF|6|0.47/1/22|1|recommended operating conditions
en_high_V|8|0.9//|1|enabled
en_low_V|8|//0.4|1|disabled''',
 figures=[at('ground',10,4,(200,7),(199.5,5.943),'25 C','Fig. 5 ground current vs. output current up to 200 mA')],
 parts=[dict(mpn=f'TPS7A05{n}PDBVR',v=v,lib=lib,rows=f"vout_V|7|{'±3%' if v>=1 else '±30mV'}|1|TJ -40 to 125 C\ndropout@0.2|8|//{d}|1|output 5 % low, TJ -40 to 125 C",
   figures=[at('dropout',13,*f)] if f else [])
  for n,v,lib,d,f in (('08',.8,'SBVM795','1004',None),('10',1.0,'SBVM788','837',None),('12',1.2,'SBVM792','679',None),('15',1.5,'SBVM787','525',None),
   ('18',1.8,'SBVM794','382',(2,(200,600),(199.5,310.2),'VOUT 1.8 V, 25 C','Fig. 21 dropout voltage vs. output current')),('25',2.5,'SBVM786','308',None),
   ('30',3.0,'SBVM852','308',None),('33',3.3,'SBVM783','235',(3,(200,600),(199.5,235.6),'VOUT 3.3 V, 25 C; above the 235 mV maximum of the table at full load','Fig. 22 dropout voltage vs. output current')))])

fam(file='tps709',maker=TI,family='TPS709',pins=SOT25,pkg='DBV5',
 summary='150 mA low-dropout regulator with enable and reverse current protection, {out}, 2.7-30 V input, 1.3 uA quiescent current',
 rows='''vin_V|4|2.7//30|1|recommended operating conditions
vin_abs_max_V|4|//32|1|VIN
iout_max_A|5|//150|0.001|load regulation and dropout test range
line_regulation_mV_V|5|/3/10|1/(29-V)|VIN from VOUT + 1 V to 30 V|mV
load_regulation_mV_A|5|/20/50|1/.1499|0.1 to 150 mA|mV
current_limit_A|5|200/320/500|0.001|output at 90 %
ground@0.15|5|/350/|1|VIN = VOUT + 1 V
psrr@10|5|/80/|1|
psrr@100|5|/62/|1|
psrr@1000|5|/52/|1|
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/212.1/|1|DBV
theta_jc_K_W|4|/78.5/|1|DBV, case top
cout_esr_mohm|14|0//0.2|1000|range for stability|ohm
en_high_V|5|0.9//|1|enabled
en_low_V|5|//0.4|1|disabled''',
 figures=[at('ground',8,4,(160,600),(150,332.1),'TPS70912, 25 C ambient','Fig. 6-16 ground current vs. output current')],
 parts=[dict(mpn=f'TPS709{n}DBVR',v=v,rows=f"vout_V|5|{'±1%' if v>=3.3 else '±2%'}|1|TA -40 to 85 C\nground@0|5|{'/1.3/2.05' if v<=3.3 else '/1.4/2.25'}|1|no load\ncout_min_uF|14|{'1.5' if v>=1.5 else '2.0'}//47|1|effective capacitance for stability, outputs {'of 1.5 V and more' if v>=1.5 else 'below 1.5 V'}\n"+d,gaps=g,**m)
  for n,v,d,g,m in (('12',1.2,'',dict(dropout_mV='the table gives dropout for the 3.3, 5.0 and 6.5 V parts only; the 2.7 V minimum input sets the headroom of this one'),{}),
   ('18',1.8,'',dict(dropout_mV='the table gives dropout for the 3.3, 5.0 and 6.5 V parts only; the 2.7 V minimum input sets most of the headroom of this one'),{}),
   ('25',2.5,'',dict(dropout_mV='the table gives dropout for the 3.3, 5.0 and 6.5 V parts only, and it rises as the output voltage falls'),{}),
   ('30',3.0,'',dict(dropout_mV='the table gives dropout for the 3.3, 5.0 and 6.5 V parts only, and it rises as the output voltage falls'),{}),
   ('33',3.3,'dropout@0.05|5|/295/650|1|output 2 % low\ndropout@0.15|5|/960/1400|1|output 2 % low',{},dict(lib='SBVM571')),
   ('50',5.0,'dropout@0.05|5|/245/500|1|output 2 % low\ndropout@0.15|5|/690/1200|1|output 2 % low',{},{}))])

fam(file='tps7a47',maker=TI,family='TPS7A47',pins='OUT NC SENSE/FB 6P4V2 6P4V1 3P2V GND 1P6V 0P8V 0P4V 0P2V 0P1V EN NR IN IN NC NC NC OUT GND',pkg=('VQFN-20 (RGW), 5 x 5 mm; pin 21 is the thermal pad',3,None,RT),
 summary='1 A low-noise RF regulator, output 1.4-20.5 V set by pins or to 34 V by a divider, 3-35 V input, 4.2 uVrms noise',
 rows='''vin_V|5|3.0//35.0|1|recommended operating conditions
vin_abs_max_V|4|//36|1|IN
reference_V|6|/1.4/|1|FB; the output is within 1 % at 25 C and 2.5 % over line, load and temperature
iout_max_A|5|0//1.0|1|recommended operating conditions
psrr@1000|6|/78/|1|VIN 16 V, VOUT 15 V, 500 mA, 1 uF at NR
tj_max_C|6|-40//125|1|operating junction temperature
theta_ja_K_W|5|/32.5/|1|RGW
theta_jc_K_W|5|/27/|1|RGW, case top; 1.7 to the thermal pad
cout_min_uF|4|10/47/|1|10 uF is needed for stability, 47 uF ceramic recommended
en_high_V|6|2.0//|1|enabled
en_low_V|6|0.0//0.4|1|disabled''',
 figures=[at('ground',8,1,(1000,10),(999.9,6.122),'25 C','Fig. 5-7 ground current vs. output current',scale=(1e-3,1e3))],
 gaps=dict(line_regulation_mV_V='0.092 % of the output from VOUT + 1 V to 35 V, typ (p. 6): in mV/V it depends on the output that is set',
           load_regulation_mV_A='0.3 % of the output from 0 to 1 A, typ (p. 6): in mV/A it depends on the output that is set'),
 linked={'SBVM190':'TPS7A4700 transient model, plain text; its circuit differs from the other TI regulators and no value was taken from it'},
 parts=[dict(mpn='TPS7A4700RGWR',pins='OUT NC SENSE 6P4V2 6P4V1 3P2V GND 1P6V 0P8V 0P4V 0P2V 0P1V EN NR IN IN NC NC NC OUT GND',rows='vout_V|6|1.4//20.5|1|set by the pins; no divider mode\ndropout@1|6|/307/450|1|\ndropout@0.5|6|/216/|1|\nquiescent_uA|6|/0.58/1.0|1000|no load|mA\ncurrent_limit_A|6|1/1.26/|1|output at 90 %',
  equations=dict(output_setting=dict(expr='V_OUT = 1.4 V plus the sum of the setting pins tied to ground (their names give the voltages)',loc='ANY-OUT section',check='1P6V, 0P2V and 0P1V grounded: 3.3 V = 1.4 + 1.6 + 0.2 + 0.1 (computed)'))),
  dict(mpn='TPS7A4701RGWR',rows='vout_V|5|1.4//34.0|1|recommended operating conditions; up to 20.5 V with the setting pins\ndropout@1|6|/307/450|1|\ndropout@0.5|6|/216/|1|\nquiescent_uA|6|/0.58/1.0|1000|no load|mA\ncurrent_limit_A|6|1/1.26/|1|output at 90 %',
  equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 1.4 V; or 1.4 V plus the sum of the setting pins tied to ground',loc='adjustable operation and ANY-OUT sections',check='R1 25.7 kohm, R2 10 kohm: 1.4*(1 + 2.57) = 5.0 V (computed)')))])

fam(file='tps7a02',maker=TI,family='TPS7A02',pins=SOT25,pkg='DBV5',
 summary='200 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.5-6 V input, 25 nA quiescent current',
 rows='''vin_V|5|1.5//6.0|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|VIN
iout_max_A|5|0//200|0.001|recommended operating conditions
load_regulation_mV_A|6|/20/38|1/.199|1 to 200 mA, TJ -40 to 85 C; 50 mV max to 125 C|mV
quiescent_uA|6|/25/46|0.001|no load, 25 C; 60 nA max to 85 C
current_limit_A|6|240/450/750|0.001|output at 90 %
current_short_A|6|/65/|0.001|output at ground
psrr@1000|6|/55/|1|30 mA
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/181.9/|1|DBV
theta_jc_K_W|5|/53.0/|1|DBV, case top
cout_min_uF|5|1/1/22|1|recommended operating conditions; at least 0.5 uF effective
en_high_V|7|1.1//|1|enabled
en_low_V|7|//0.3|1|disabled''',
 figures=[at('ground',8,4,(200,500),(199.4,285.2),'VOUT 1.8 V, VIN 2.3 V, 25 C','Fig. 6-4 ground current vs. output current up to 200 mA')],
 parts=[dict(mpn=f'TPS7A02{n}PDBVR',v=v,lib='SBVM950',rows=f"vout_V|6|{'±1.5%' if v>=1.5 else '±20mV'}|1|TJ -40 to 125 C\nline_regulation_mV_V|6|//5|1/({6-max(v+.5,2.0):g})|VIN from {max(v+.5,2.0):g} to 6 V, TJ -40 to 125 C|mV\ndropout@0.2|6|//{d}|1|output 5 % low, TJ -40 to 125 C",
   figures=[at('dropout',13,2,(200,550),(199.4,303.0),'VOUT 1.8 V, 25 C','Fig. 6-32 dropout voltage vs. output current')] if v==1.8 else [])
  for n,v,d in (('12',1.2,'700'),('15',1.5,'560'),('18',1.8,'450'),('20',2.0,'450'),('22',2.2,'450'),('25',2.5,'360'),('28',2.8,'360'),('30',3.0,'360'),('33',3.3,'310'),('36',3.6,'310'))])

fam(file='tps745',maker=TI,family='TPS745',pins='OUT FB GND EN PG IN',pkg='DRV',
 summary='500 mA CMOS low-dropout regulator with enable and power good, {out}, 1.5-6 V input, 25 uA quiescent current',
 rows='''vin_V|4|1.5//6.0|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|VIN
vout_V|4|0.55//5.5|1|recommended operating conditions
reference_V|5|/0.55/|1|FB, 25 C; output within 0.7 % at 25 C and 1.5 % from -40 to 125 C
iout_max_A|4|0//500|0.001|recommended operating conditions
load_regulation_mV_A|5|/0.030/|1000|0.1 to 500 mA|V/A
dropout@0.5|5|/95/130|1|VOUT 3.3 V and above, output 5 % low; 102 typ, 140 max from 2.5 V; 140, 185 from 1.8 V; 180, 235 from 1.5 V; 285, 400 from 1.2 V
quiescent_uA|5|10/25/31|1|no load, 25 C; 35 max to 125 C
current_limit_A|5|530/720/865|0.001|output at 90 %
current_short_A|5|/350/|0.001|output at ground
psrr@1000|5|/50/|1|50 mA
psrr@100000|5|/45/|1|50 mA
psrr@1000000|5|/30/|1|50 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/80.3/|1|DRV
theta_jc_K_W|5|/98.7/|1|DRV, case top; 20.8 at the pad
cout_min_uF|4|1//220|1|recommended operating conditions; at least 0.47 uF derated
en_high_V|6|1.0//|1|enabled
en_low_V|6|//0.3|1|disabled''',
 figures=[at('dropout',7,3,(.5,160),(.4987,83.97),'VOUT 3.3 V, 25 C','Fig. 4 dropout voltage vs. output current',scale=(1,1)),
  at('ground',8,1,(.5,800),(.4987,785.4),'every temperature from -50 to 150 C, within 1 %','Fig. 8 ground current vs. output current',scale=(1,1),overlap=True)],
 parts=[dict(mpn='TPS74501PDRVR',lib='SBVM931',gaps=dict(line_regulation_mV_V='2 mV typ, 7.5 mV max from VOUT + 0.5 V to 6 V (p. 5): in mV/V it depends on the output that is set'),equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.55 V',loc='p. 5 feedback voltage',check='R1 100 kohm, R2 20 kohm: 0.55*(1 + 5) = 3.30 V (computed)')))])

fam(file='ua78m',maker=TI,family='uA78M',pins='INPUT COMMON OUTPUT',tab='COMMON',pkg=('TO-252-3 (KVU)',3,None,RT),
 summary='500 mA fixed bipolar regulator, {out}',
 rows='''vin_abs_max_V|4|//45|1|new chip
iout_max_A|4|//500|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|new chip''',
 parts=[dict(mpn=m,v=v,rows=r+('\ntheta_ja_K_W|5|/77.7/|1|DCY, new chip\ntheta_jc_K_W|5|/44.6/|1|DCY, new chip, case top' if 'DCY' in m else '\ntheta_ja_K_W|5|/32.1/|1|KVU, new chip\ntheta_jc_K_W|5|/40/|1|KVU, new chip, case top; 3.3 at the tab'),
   **(dict(pkg='DCY') if 'DCY' in m else {}),**(dict(lib='SLVME53') if v==5 else {}))
  for v,ms,r in ((3.3,('UA78M33CDCYR','UA78M33CKVURG3','UA78M33IKVURG3'),'''vin_V|4|5.3//30|1|recommended operating conditions, new chip
vout_V|5|3.1/3.3/3.5|1|5 to 350 mA, VIN 8 to 20 V, TJ -40 to 125 C, new chip
line_regulation_mV_V|5|/9/20|1/17|200 mA, VIN 8 to 25 V, TJ 25 C, new chip; 28 typ, 50 max from 5.3 V|mV
load_regulation_mV_A|5|/20/40|1/.495|5 to 500 mA, TJ 25 C, new chip|mV
psrr@120|5|56/62/|1|VIN 8 to 18 V, 300 mA, TJ 25 C, new chip
dropout@0.35|5|/2.0/|1000|TJ 25 C; the load is the 350 mA of the table heading|V
quiescent_uA|5|3.5/4.5/6|1000|TJ 25 C, 350 mA, new chip|mA
current_limit_A|5|/735/|0.001|peak output current, new chip
current_short_A|5|/400/|0.001|VIN 30 V, new chip'''),
   (5.0,('UA78M05CDCYR','UA78M05IDCYR','UA78M05CKVURG3','UA78M05IKVURG3'),'''vin_V|4|7//30|1|recommended operating conditions, new chip
vout_V|6|4.75//5.25|1|5 to 350 mA, VIN 7.2 to 20 V, TJ -40 to 125 C, new chip
line_regulation_mV_V|6|/13/30|1/17.8|200 mA, VIN 7.2 to 25 V, TJ 25 C, new chip|mV
load_regulation_mV_A|6|/25/60|1/.495|5 to 500 mA, TJ 25 C, new chip|mV
psrr@120|6|52/58/|1|VIN 8 to 18 V, 300 mA, TJ 25 C, new chip
dropout@0.35|6|/2.0/|1000|TJ 25 C; the load is the 350 mA of the table heading|V
quiescent_uA|6|3.5/4.5/6|1000|TJ 25 C, 350 mA, new chip|mA
current_limit_A|6|/760/|0.001|peak output current, new chip
current_short_A|6|/400/|0.001|VIN 30 V, new chip'''),
   (12.0,('UA78M12CKVURG3',),'''vin_V|4|14.5//30|1|recommended operating conditions, new chip
vout_V|9|11.4//12.6|1|5 to 350 mA, VIN 14.5 to 27 V, TJ 0 to 125 C
line_regulation_mV_V|9|/8/40|1/15.5|200 mA, VIN 14.5 to 30 V, TJ 25 C, new chip|mV
load_regulation_mV_A|9|/25/120|1/.495|5 to 500 mA, TJ 25 C, new chip|mV
psrr@120|9|42/80/|1|VIN 15 to 25 V, 300 mA, TJ 25 C, new chip
dropout@0.35|9|/2.0/|1000|TJ 25 C; the load is the 350 mA of the table heading|V
quiescent_uA|9|/4.8/6|1000|TJ 25 C, 350 mA|mA
current_limit_A|10|/760/|0.001|peak output current, new chip''')) for m in ms],
 notes=['TI ships two chips under this number; the record holds the new-chip rows.'],
 gaps=dict(cout_min_uF='0.1 uF is recommended, 470 uF is the maximum; the part does not need a capacitor for stability (p. 4 note)'))

fam(file='lm340',maker=TI,family='LM340, LM7805, LM7812, LM7815',pins='INPUT GND OUTPUT',tab='GND',pkg=('TO-220-3 (NDE)',3,None,RT),
 summary='1.5 A fixed bipolar regulator, {out}',
 rows='''vin_abs_max_V|4|//35|1|DC input voltage
current_limit_A|6|/2.4/|1|peak output current, TJ 25 C
tj_max_C|6|0//125|1|range over which the limits hold''',
 parts=[dict(mpn=m,v=v,rows=f'''vin_V|{p}|{lo}//{hi}|1|range of the output voltage limits
vout_V|{p}|{a}//{b}|1|5 mA to 1 A, at most 15 W, TJ 0 to 125 C
iout_max_A|{p}|//1.5|1|load regulation test range at 25 C; the voltage limits hold to 1 A
line_regulation_mV_V|{p}|/{lr}|1/{rng}|500 mA, TJ 25 C|mV
load_regulation_mV_A|{p}|/{ld}|1/1.495|5 mA to 1.5 A, TJ 25 C|mV
psrr@120|{p}|{rr}|1|1 A, TJ 25 C
dropout@1|{p}|/2/|1000|TJ 25 C|V
quiescent_uA|{p}|//8|1000|TJ 25 C, up to 1 A; 8.5 max over temperature|mA
current_short_A|{p}|/{sc}/|1|TJ 25 C
'''+th,**({} if pk=='NDE' else dict(pkg='DCY') if pk=='DCY' else dict(pkg=('TO-263-3 (KTT)',3,None,RT))))
  for v,p,lo,hi,a,b,lr,rng,ld,rr,sc,ms in ((5.0,6,'7.5',20,'4.75','5.25','3/50',18,'10/50','62/80/','2.1',(('LM7805CT/NOPB','NDE'),('LM7805MPX/NOPB','DCY'),('LM7805SX/NOPB','KTT'))),
   (12.0,7,'14.5',27,'11.4','12.6','4/120',15.5,'12/120','55/72/','1.5',(('LM7812CT/NOPB','NDE'),('LM7812SX/NOPB','KTT'))),
   (15.0,8,'17.5',30,'14.25','15.75','4/150',12.5,'12/150','54/70/','1.2',(('LM7815CT/NOPB','NDE'),)))
  for m,pk in ms for th in [{'NDE':'theta_ja_K_W|4|/23.9/|1|NDE\ntheta_jc_K_W|4|/1.7/|1|NDE, case bottom; 16.7 at the top','DCY':'theta_ja_K_W|4|/62.1/|1|DCY\ntheta_jc_K_W|4|/44/|1|DCY, case top','KTT':'theta_ja_K_W|4|/44.8/|1|KTT\ntheta_jc_K_W|4|/1.5/|1|KTT, case bottom; 45.6 at the top'}[pk]]],
 gaps=dict(cout_min_uF='0.1 uF is recommended for the transient response; the part does not need a capacitor for stability'))

# NCP1117: output at 25 C, over load and line; line and load regulation with their input spans; quiescent current; ripple rejection
N17 = {'15':(1.5,'1.485/1.500/1.515','/0.3/1.0','11.5-2.9','/2.3/5.5','/3.6/10','66/72/'),'18':(1.8,'1.782/1.800/1.818','/0.4/1.0','11.8-3.2','/2.6/6.0','/4.2/10','66/70/'),
       '20':(2.0,'1.970/2.000/2.030','/0.5/2.5','12-3.4','/3.0/6.0','/4.5/10','64/70/'),'25':(2.5,'2.475/2.500/2.525','/0.5/2.5','10-3.9','/3.3/7.5','/5.2/10','62/68/'),
       '33':(3.3,'3.267/3.300/3.333','/0.8/4.5','15-4.75','/4.3/10','/6.0/10','60/64/'),'50':(5.0,'4.950/5.000/5.050','/0.9/6.0','15-6.5','/6.7/15','/6.0/10','57/61/'),
       '12':(12.0,'11.880/12.000/12.120','/1.0/7.5','20-13.5','/16/28','/6.0/10','50/54/')}
DPAK_ON = ('DPAK (369C)',18,[['1',-4.39,-2.285,3.0,1.6],['3',-4.39,2.285,3.0,1.6],['TAB',2.79,0,6.2,5.8]],'')
def ncp1117(mpn,rows,**k):
    dp = 'DT' in mpn
    return dict(mpn=mpn,rows=rows+('\ntheta_ja_K_W|2|/67/|1|DPAK, minimum pad\ntheta_jc_K_W|2|/6.0/|1|DPAK' if dp else '\ntheta_ja_K_W|2|/160/|1|SOT-223, minimum pad\ntheta_jc_K_W|2|/15/|1|SOT-223'),
                pkg=DPAK_ON if dp else ('SOT-223 (318H)',17,SOT223(3.15,2.0,1.5,3.15,2.0,3.8),''),**k)
fam(file='ncp1117',at='onsemi',maker='onsemi',family='NCP1117',rev='August, 2021 - Rev. 31',pins='GND OUT IN',tab='OUT',
 summary='1 A bipolar low-dropout regulator, 1.07 V dropout at 0.8 A, {out}, 20 V input',
 rows='''vin_V|1|//20|1|operation to 20 V input (features); above 12 V the output current must not exceed 1 A
vin_abs_max_V|2|//20|1|input voltage
iout_max_A|1|//1.0|1|features: output current in excess of 1.0 A; the regulation limits hold to 0.8 A
dropout@0.1|3|/0.95/1.10|1000|output 100 mV low, max over temperature|V
dropout@0.5|3|/1.01/1.15|1000|output 100 mV low, max over temperature|V
dropout@0.8|3|/1.07/1.20|1000|output 100 mV low, max over temperature|V
current_limit_A|3|1000/1500/2200|0.001|VIN - VOUT 5 V, TA 25 C
ambient_max_C|2|0//125|1|operating ambient temperature
tj_abs_max_C|2|-55//150|1|maximum die junction temperature
cout_min_uF|9|4.7//|1|needed for stability
cout_esr_mohm|9|33//2.2k|1|the lower limit is printed as typical; figure 12 asks for more capacitance below it|mohm and ohm''',
 figures=[at('dropout',5,1,(999.655,1.4),(1000.,1.132),'25 C','Fig. 5 dropout voltage vs. output current',scale=(1e-3,1e3)),
  dict(kind='cout_min',page=6,points=[(.001,48),(.01,20.7),(.0723,2.1),(.2186,.994),(5.15,.994)],axes=(('log',.001,10),('log',.1,100)),uncertainty='corners of a vector figure',cond='least output capacitance for stability; VIN 3 V, VOUT 1.25 V, 5 mA to 1 A, 10 uF ceramic at the input, TJ 25 C',title='Fig. 12 output capacitance vs. ESR')],
 parts=[*(ncp1117(m,f'''vout_V|3|{o}|1|10 mA, TA 25 C
line_regulation_mV_V|3|{l}|1/({span})|no load, over the specified input span|mV
load_regulation_mV_A|3|{d}|1/.8|0 to 800 mA|mV
quiescent_uA|4|{q}|1000|VIN {span.split('-')[0]} V|mA
psrr@120|4|{rr}|1|VIN - VOUT 6.4 V, 500 mA''',v=v) for n,(v,o,l,span,d,q,rr) in N17.items() for m in (f'NCP1117ST{n}T3G',f'NCP1117DT{n}RKG')),
  *(ncp1117(m,'''reference_V|3|1.238/1.25/1.262|1|between OUT and ADJ, VIN - VOUT 2 V, 10 mA, TA 25 C
vout_V|3|1.25//|1|the reference; p. 1 gives a range up to 18.8 V
iout_min_mA|3|/0.8/5.0|1|VIN 15 V, minimum load for regulation
adjust_current_uA|4|/52/120|1|VIN 11.25 V, 800 mA
psrr@120|4|67/73/|1|VIN - VOUT 6.4 V, 500 mA''',pins='ADJ OUT IN',
   gaps=dict(line_regulation_mV_V='0.04 % typ, 0.1 % max, VIN 2.75 to 16.25 V (p. 3): in mV/V it depends on the output that is set',
             load_regulation_mV_A='0.2 % typ, 0.4 % max from 10 to 800 mA (p. 3): in mV/A it depends on the output that is set',quiescent_uA=LMQ),
   equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 52 uA typ',loc='application information, output voltage',check='R1 120 ohm, R2 200 ohm: 1.25*(1 + 1.667) + 0.010 = 3.34 V (computed)'))) for m in ('NCP1117STAT3G','NCP1117DTARKG'))],
 notes=['The lands are read from the drawings on p. 17 (SOT-223) and p. 18 (DPAK). A ceramic output capacitor alone is usually below the 33 mohm limit.'])

SN5 = lambda name,page=1:(name,page,None,'the land pattern was not taken from the sheet')
fam(file='ncp718',at='onsemi',maker='onsemi',family='NCP718',rev='September, 2023 - Rev. 11',pins=SOT25,pkg=SN5('TSOT-23-5 (419AE)',8),
 summary='300 mA CMOS low-dropout regulator with enable, {out}, 2.5-24 V input, 4 uA quiescent current',
 rows='''vin_V|3|2.5//24|1|operating input voltage
vin_abs_max_V|2|-0.3//24|1|VIN
vout_V|3|±2%|1|0.1 to 300 mA, VIN from VOUT + 1 V to 16 V, TJ -40 to 125 C
iout_max_A|3|//300|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|3|/10/|1/(16-V-1)|1 mA, VIN from VOUT + 1 V to 16 V|mV
load_regulation_mV_A|3|/10/|1/.2999|0.1 to 300 mA|mV
current_limit_A|3|300/800/|0.001|VIN = VOUT + 1 V
ground@0|3|/4.0/8.0|1|TJ -40 to 125 C
ground@0.01|3|/50/|1|typical
ground@0.3|3|/300/|1|typical
psrr@1000|3|/60/|1|VIN 3.5 V, VOUT 2.5 V, 1 mA, 1 uF
tj_max_C|3|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|2|/235/|1|TSOT-23-5
cout_min_uF|6|1//|1|the design value; no minimum resistance is needed
en_high_V|3|1.2//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 parts=[dict(mpn=f'NCP718{k}SN{n}T1G',v=v,rows=f'dropout@0.3|3|{d}|1|TSOT-23-5, output 3 % low',notes=['With active output discharge.' if k=='A' else 'Without output discharge.'])
        for n,v,d in (('250',2.5,'/320/490'),('300',3.0,'/295/465'),('330',3.3,'/275/440'),('500',5.0,'/250/380')) for k in 'AB'])

NCR = dict(gaps=dict(dropout_vs_current='the figures are of the chip-scale package, whose dropout is lower (p. 7 against the table); the table gives one load current'))
fam(file='ncp163',at='onsemi',maker='onsemi',family='NCP163',rev='June, 2024 - Rev. 16',pins=SOT25,pkg=SN5('SOT-23-5 (527AH)'),
 summary='250 mA low-noise low-dropout regulator with enable and output discharge, {out}, 2.2-5.5 V input, 92 dB ripple rejection at 1 kHz',
 rows='''vin_V|3|2.2//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
vout_V|3|±2%|1|0 to 250 mA, VIN from VOUT + 1 V to 5.5 V, TJ -40 to 125 C
iout_max_A|3|//250|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|3|/0.02/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|3|/0.008/0.015|10000*V|SOT-23-5, 1 to 250 mA|%/mA
current_limit_A|3|250/700/|0.001|output at 90 %
current_short_A|3|/690/|0.001|output at ground
quiescent_uA|3|/12/20|1|no load
psrr@100|3|/91/|1|20 mA
psrr@1000|3|/92/|1|20 mA
psrr@10000|3|/85/|1|20 mA
psrr@100000|3|/60/|1|20 mA
tj_max_C|3|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/218/|1|SOT-23-5, JESD51-7 board
cout_min_uF|14|0.7//|1|effective; 1 uF is recommended
cout_esr_mohm|14|//2|1000|no minimum is required|ohm
en_high_V|3|1.2//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 figures=[at('esr_max',8,5,(300,100),(250,2.1),'COUT 1 uF; no minimum is required','Fig. 26 maximum COUT ESR vs. load current')],
 notes=['The typical load regulation of the SOT-23-5 row, 0.008 %/mA, is 2 % at full load, as much as the whole tolerance; the figures on p. 5 and 6 show below 11 mV.'],
 parts=[dict(mpn=f'NCP163ASN{n}T1G',v=v,rows=f'dropout@0.25|3|{d}|1|SOT-23-5, output 100 mV low',figures=fg,
             **(dict(gaps=dict(ground_current_vs_current='the figures show 1.8, 3.3 and 5.0 V parts only (p. 6)')) if not fg else {}))
        for n,v,d,fg in (('180',1.8,'/205/280',[at('ground',6,2,(250.014,1499.91),(250.3,980.7),'VOUT 1.8 V, 25 C','Fig. 11 ground current vs. load current')]),
         ('280',2.8,'/120/190',[]),('300',3.0,'/115/185',[]),
         ('330',3.3,'/105/175',[at('ground',6,3,(250.001,1499.91),(250.3,996.6),'VOUT 3.3 V, 25 C','Fig. 12 ground current vs. load current')]))],
 gaps=dict(dropout_vs_current='the table gives one load current; the dropout figures do not name the package they were measured in'))

fam(file='ncp161',at='onsemi',maker='onsemi',family='NCP161',rev='May, 2024 - Rev. 20',pins=SOT25,pkg=SN5('SOT-23-5 (527AH)'),
 summary='450 mA low-noise low-dropout regulator with enable and output discharge, {out}, 1.9-5.5 V input, 98 dB ripple rejection at 1 kHz',
 rows='''vin_V|4|1.9//5.5|1|operating input voltage
vin_abs_max_V|3|-0.3//6|1|VIN
vout_V|4|±2%|1|VIN = VOUT + 1 V, TJ -40 to 125 C
iout_max_A|4|//450|0.001|range of the load regulation
line_regulation_mV_V|4|/0.02/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|4|/0.005/0.008|10000*V|SOT-23-5, 1 to 450 mA|%/mA
current_limit_A|4|450/700/|0.001|output at 90 %
current_short_A|4|/690/|0.001|output at ground
quiescent_uA|4|/18/23|1|no load
psrr@100|4|/91/|1|20 mA
psrr@1000|4|/98/|1|20 mA
psrr@10000|4|/82/|1|20 mA
psrr@100000|4|/48/|1|20 mA
tj_max_C|4|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/218/|1|SOT-23-5, JESD51-7 board
cout_min_uF|14|0.7//|1|effective; 1 uF is recommended
cout_esr_mohm|14|//2|1000|no minimum is required|ohm
en_high_V|4|1.2//|1|enabled
en_low_V|4|//0.4|1|disabled''',
 figures=[at('esr_max',11,3,(500,100),(450.1,1.799),'no minimum is required','Fig. 36 stability vs. ESR')],
 parts=[dict(mpn=f'NCP161ASN{n}T1G',v=v,rows=f'dropout@0.45|4|{d}|1|SOT-23-5, output 100 mV low',figures=fg,
             **(dict(gaps=dict(ground_current_vs_current='the figures show 1.8, 3.3 and 5.14 V parts only (p. 7)')) if not fg else {}))
        for n,v,d,fg in (('180',1.8,'/365/480',[at('ground',7,0,(499.972,2.),(446.0,1.255),'VOUT 1.8 V, 25 C','Fig. 15 ground current vs. load current',scale=(1e-3,1e3))]),
         ('280',2.8,'/260/345',[]),('300',3.0,'/240/330',[]),
         ('330',3.3,'/225/305',[at('ground',7,1,(500.018,2.),(446.1,1.221),'VOUT 3.3 V, 25 C','Fig. 16 ground current vs. load current',scale=(1e-3,1e3))]))],
 gaps=dict(dropout_vs_current='the table gives one load current; the figures on p. 7 (288 and 153 mV at 450 mA) match the chip-scale package, not the SOT-23-5'))

fam(file='ncp164',at='onsemi',maker='onsemi',family='NCP164',rev='February, 2025 - Rev. 2',pins='IN GND EN PG OUT',pkg=SN5('TSOP-5'),
 summary='300 mA low-noise low-dropout regulator with enable and power good, {out}, 1.6-5.5 V input, 85 dB ripple rejection at 1 kHz',
 rows='''vin_V|4|1.6//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
vout_V|4|±2%|1|0.1 to 300 mA, VIN from VOUT + 0.5 V to 5 V, TJ -40 to 150 C
iout_max_A|4|//300|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|4|/0.5/|1|VIN from VOUT + 0.5 V to 5 V
load_regulation_mV_A|4|/2/|1/.299|1 to 300 mA|mV
current_limit_A|4|350/560/|0.001|output at 90 %
current_short_A|4|/580/|0.001|output at ground
quiescent_uA|4|/30/40|1|no load
psrr@100|4|/83/|1|VOUT 3.3 V, 10 mA
psrr@1000|4|/85/|1|VOUT 3.3 V, 10 mA
psrr@10000|4|/80/|1|VOUT 3.3 V, 10 mA
psrr@100000|4|/61/|1|VOUT 3.3 V, 10 mA
tj_max_C|4|-40//150|1|range of the electrical characteristics
theta_ja_K_W|3|/158/|1|TSOP-5, simulated on a JEDEC high-K board
theta_jc_K_W|3|/155/|1|TSOP-5, case top; 102 at the bottom
cout_min_uF|7|1//|1|the design value; no minimum resistance is needed
en_high_V|4|0.7//|1|enabled
en_low_V|4|//0.2|1|disabled''',
 parts=[dict(mpn=f'NCP164ASN{n}T1G',v=v,rows=f'dropout@0.3|4|{d}|1|output 3 % low') for n,v,d in (('180',1.8,'/155/255'),('280',2.8,'/115/185'),('330',3.3,'/110/170'))])

fam(file='ncp114',at='onsemi',maker='onsemi',family='NCP114',rev='January, 2024 - Rev. 31',pins=SOT25,pkg=SN5('TSOP-5 (483)'),
 summary='300 mA CMOS low-dropout regulator with enable, {out}, 1.7-5.5 V input, 50 uA quiescent current',
 rows='''vin_V|3|1.7//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
iout_max_A|3|//300|0.001|range of the load regulation
line_regulation_mV_V|3|/0.01/0.1|10*V|VIN from VOUT + 0.5 V to 5.5 V|%/V
load_regulation_mV_A|3|/28/45|1/.299|TSOP-5, 1 to 300 mA|mV
current_limit_A|3|300/600/|0.001|output at 90 %
quiescent_uA|3|/50/95|1|no load
psrr@1000|3|/75/|1|VIN 3.6 V, VOUT 3.1 V, 150 mA
tj_max_C|3|-40//85|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|2|/236/|1|TSOP-5, 645 mm2 of 1 oz copper
cout_min_uF|13|0.22//|1|effective; 1 uF is recommended
cout_esr_mohm|13|//2|1000|no minimum is required|ohm
en_high_V|3|0.9//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 figures=[at('esr_max',9,3,(300,100.66),(300,1.996),'VIN 5.5 V, 1 uF ceramic at input and output; no minimum is required','Fig. 28 output capacitor ESR vs. output current')],
 parts=[dict(mpn=m,v=v,rows=f'vout_V|3|{o}|1|TJ -40 to 85 C\ndropout@0.3|3|{d}|1|TSOP-5, output 100 mV low',notes=['Without output discharge.' if 'B' in m else 'With active output discharge.'])
        for m,v,o,d in (('NCP114ASN150T1G',1.5,'±40mV','/380/485'),('NCP114ASN280T1G',2.8,'±2%','/170/255'),('NCP114ASN300T1G',3.0,'±2%','/160/245'),
                        ('NCP114ASN330T1G',3.3,'±2%','/150/225'),('NCP114BSN330T1G',3.3,'±2%','/150/225'))],
 gaps=dict(dropout_vs_current='the figures on p. 5 are of the UDFN package, whose dropout is lower; the table gives one load current'))

fam(file='ldl1117',at='st',maker='STMicroelectronics',family='LDL1117',rev='DS12022 - Rev 7',pins='GND OUT IN',tab='OUT',pkg=('SOT-223',14,None,'the land pattern was not taken from the sheet'),
 summary='1.2 A low-dropout regulator, 350 mV dropout, {out}, 2.6-18 V input, 250 uA quiescent current',
 rows='''vin_V|6|2.6//18|1|operating input voltage
vin_abs_max_V|5|-0.3//20|1|VIN
vout_V|6|±3%|1|10 mA, TJ -40 to 125 C; 2 % at 25 C
iout_max_A|6|//1.2|1|range of the load regulation
line_regulation_mV_V|6|/0.002/0.02|10*V|VIN from VOUT + 1 V to 18 V, 10 mA|%/V
load_regulation_mV_A|6|/5/15|1/1.19|10 mA to 1.2 A|mV
quiescent_uA|6|/250/500|1|0 to 1.2 A
current_limit_A|6|1.5/2/|1|output current; falls with the voltage across the part (figures 16 and 17)
psrr@120|6|/87/|1|VIN = VOUT + 1 V
psrr@1000|6|/80/|1|VIN = VOUT + 1 V
psrr@100000|6|/65/|1|VIN = VOUT + 1 V
tj_max_C|5|-40//125|1|operating junction temperature
theta_ja_K_W|5|/120/|1|SOT-223
theta_jc_K_W|5|/15/|1|SOT-223
cout_min_uF|7|/4.7/|1|the suggested value, with 1 uF at the input''',
 figures=[dict(kind='esr_max_c',page=12,points=[(3.3,6.1),(22,6.3)],axes=(('log',3.3,22),('log',.01,100)),cond='VOUT 1.2 V, at 100 kHz; the plan for 5 V has 10 ohm from 1 to 22 uF',title='Figure 21 stability plan'),
  dict(kind='esr_min_c',page=12,points=[(1,.02),(2.2,.021),(4.7,.0143),(10,.0177),(22,.0117)],axes=(('log',1,22),('log',.01,100)),cond='VOUT 5 V, at 100 kHz, 10 mA to 1.2 A; the plan for 1.2 V lies within 10 % of it and starts at 3.3 uF',title='Figure 20 stability plan')],
 parts=[dict(mpn=f'LDL1117S{n}R',v=v,rows='dropout@1.2|6|/350/600|1|output 100 mV low' if v>2.5 else '',
             gaps={} if v>2.5 else {k:'the sheet gives no dropout for outputs of 2.5 V and less; the input must be at least 2.6 V' for k in ('dropout_mV','dropout_vs_current')})
        for n,v in (('15',1.5),('18',1.8),('25',2.5),('30',3.0),('33',3.3),('50',5.0))],
 gaps=dict(ground_current_vs_current='the table gives one value for 0 to 1.2 A: 250 uA typ, 500 uA max'))

fam(file='lp5951',maker=TI,family='LP5951',pins=SOT25,pkg='DBV5',
 summary='150 mA CMOS low-dropout regulator with enable, {out}, 1.8-5.5 V input, 29 uA quiescent current',
 rows='''vin_V|5|1.8//5.5|1|input voltage
vin_abs_max_V|4|-0.3//6.5|1|IN
vout_V|5|-3.5%,+3.5%|1|1 mA, TJ -30 to 125 C; 2 % at 25 C
iout_max_A|5|//150|0.001|range of the load regulation
line_regulation_mV_V|5|/0.1/|10*V|VIN from VOUT + 1 V to 5.5 V, 1 mA|%/V
load_regulation_mV_A|5|/0.01/|10000*V|1 to 150 mA; printed with a minus sign|%/mA
ground@0|5|/29/55|1|VEN 0.9 V
ground@0.15|5|/33/70|1|VEN 0.9 V
current_short_A|5|150/400/|0.001|VIN = VOUT + 1 V
psrr@100|5|/60/|1|VIN = VOUT + 1 V
psrr@1000|5|/60/|1|VIN = VOUT + 1 V
psrr@10000|5|/50/|1|VIN = VOUT + 1 V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/195.6/|1|DBV
theta_jc_K_W|4|/108.3/|1|DBV, case top
cout_min_uF|6|0.7/1/47|1|real minimum, with tolerance, temperature and bias
cout_esr_mohm|6|0.003//0.300|1000|range for stability|ohm
en_high_V|5|0.9//|1|enabled
en_low_V|5|//0.4|1|disabled''',
 parts=[dict(mpn=f'LP5951MF-{v:.1f}/NOPB',v=v,rows='dropout@0.15|5|'+('/200/350' if v<2.5 else '//250')+'|1|output 100 mV low',
             gaps=dict(dropout_vs_current='the table gives one load current')) for v in (1.8,2.0,2.5,2.8,3.0,3.3)],
 doubts=[dict(kind='document',keys=['cout_esr_mohm'],says='The capacitor table on p. 6 allows 3 to 300 mohm, the text on p. 11 allows 3 to 500 mohm.',used='the narrower range of the table')],
 gaps=dict(current_limit_A='the sheet gives only the current into a short, current_short_A'))


NCF = 'given only as a figure: psrr_vs_frequency'
fam(file='C512101',maker='Microchip Technology (Micrel)',family='MIC5225',rev='M9999-072908-A',pins=SOT25,pkg=SN5('SOT-23-5 (M5)',2),
 summary='150 mA low-dropout regulator with enable, {out}, 2.3-16 V input, 29 uA ground current',
 rows='''vin_V|3|2.3//16|1|operating ratings
vin_abs_max_V|3|-20//18|1|VIN
vout_V|3|±2.0%|1|TJ -40 to 125 C; 1 % at 25 C
iout_max_A|3|//150|0.001|range of the load regulation
line_regulation_mV_V|3|/0.04/|10*V/(16-V-1)|VIN from VOUT + 1 V to 16 V|%
load_regulation_mV_A|3|/0.25/1|10*V/.1499|0.1 to 150 mA|%
dropout@0.0001|3|/50/|1|TA 25 C
dropout@0.05|3|/230/300|1|TA 25 C
dropout@0.15|3|/310/450|1|TA 25 C
ground@0.0001|3|/29/50|1|VIN = VOUT + 1 V
ground@0.05|3|/0.5/0.9|1000|VIN = VOUT + 1 V|mA
ground@0.15|3|/3/5|1000|VIN = VOUT + 1 V|mA
current_short_A|3|/300/500|0.001|output at ground
tj_max_C|3|-40//125|1|operating ratings
theta_ja_K_W|3|/235/|1|SOT-23-5, minimum footprint
cout_min_uF|7|1.0//|1|or greater
cout_esr_mohm|7|//300|1|recommended maximum
en_high_V|3|2.0//|1|enabled
en_low_V|3|//0.6|1|disabled''',
 figures=[at('dropout',4,1,(160.436,350.873),(150.,328.8),'25 C','typical characteristics, dropout voltage vs. output current'),
  at('ground',4,4,(160.436,3008.3),(150.,2900.),'VIN 4 V','typical characteristics, ground pin current vs. output current'),
  at('psrr',4,0,(1031.527,70.168),(999.1,59.9),'150 mA','typical characteristics, power supply rejection ratio',scale=(1000,1))],
 parts=[dict(mpn=f'MIC5225-{v:.1f}YM5',v=v) for v in (1.8,2.5,2.7,3.0,3.3,5.0)],
 doubts=[dict(kind='document',keys=['cout_min_uF'],says='The application text on p. 7 asks for 1.0 uF or more, the general description on p. 1 for 2.2 uF.',used='the 1.0 uF of the application text; 2.2 uF satisfies both'),
  dict(kind='figure',keys=['psrr_vs_frequency'],says='The frequency axis on p. 4 is printed in Hz with ticks from 0.01 to 1000; a rejection that falls from below 1 Hz is not plausible.',used='the ticks taken as kHz')],
 gaps=dict(psrr_dB=NCF))

X52 = {'1-2':1.2,'1-8':1.8,'2-5':2.5,'3-0':3.0,'3-3':3.3,'5-0':5.0}
fam(file='C6864',maker='MaxLinear (Exar)',family='SPX5205',rev='REV. K',pins='VIN GND EN BYP VOUT',pkg=('SOT-23-5',8,None,'the land pattern was not taken from the sheet'),
 summary='150 mA bipolar low-dropout regulator with enable and reference bypass, {out}, 2.5-16 V input, 70 uA ground current',
 rows='''vin_V|2|2.5//16|1|recommended operating conditions
vin_abs_max_V|2|-20//20|1|input supply voltage
vout_V|2|-2%,+2%|1|TJ -40 to 85 C; 1 % at 25 C
iout_max_A|2|//150|0.001|range of the load regulation
line_regulation_mV_V|2|/0.03/0.2|10*V|VIN from VOUT + 1 V to 16 V, max over temperature|%/V
load_regulation_mV_A|2|/0.1/0.5|10*V/.149|1 to 150 mA, max over temperature|%
ground@0.0001|2|/70/150|1|typ 25 C, max over temperature
ground@0.05|2|/350/800|1|typ 25 C, max over temperature
ground@0.1|2|/750/1500|1|typ 25 C, max over temperature
ground@0.15|2|/1300/2500|1|typ 25 C, max over temperature
psrr_dB|2|/70/|1|the sheet names no frequency
current_short_A|2|/360/500|0.001|output at ground
tj_max_C|2|-40//125|1|operating junction temperature
theta_ja_K_W|2|/220/|1|on a circuit board (note 1)
cout_min_uF|6|1//|1|tantalum; 2.2 uF aluminium works in most circuits; the sheet tells the designer to test on the bench
en_high_V|2|2.0//|1|enabled
en_low_V|2|//0.4|1|disabled''',
 parts=[dict(mpn=f'SPX5205M5-L-{n}/TR',v=v,rows='''dropout@0.0001|2|/30/70|1|typ 25 C, max over temperature
dropout@0.05|2|/140/230|1|typ 25 C, max over temperature
dropout@0.1|2|/180/300|1|typ 25 C, max over temperature
dropout@0.15|2|/210/350|1|typ 25 C, max over temperature''' if v>2 else '',
             gaps={} if v>2 else {k:'not specified below 2 V output (note 2); the input must be at least 2.5 V' for k in ('dropout_mV','dropout_vs_current')}) for n,v in X52.items()],
 gaps=dict(psrr_at_Hz='the sheet gives 70 dB and names no frequency'))

fam(file='C15651',maker='Richtek Technology',family='RT9193',rev='DS9193-16',pins='VIN GND EN BP VOUT',pkg=SN5('SOT-23-5',2),
 summary='300 mA low-noise CMOS low-dropout regulator with enable and reference bypass, {out}, 2.5-5.5 V input, 90 uA quiescent current',
 rows='''vin_V|3|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|3|//6|1|supply input voltage
vout_V|3|±2%|1|1 mA, TA 25 C
iout_max_A|3|//300|0.001|range of the load regulation
line_regulation_mV_V|3|//0.3|10*V/(5.5-V-1)|VIN from VOUT + 1 V to 5.5 V, 1 mA|%
load_regulation_mV_A|3|//0.6|10*V/.299|1 to 300 mA|%
quiescent_uA|3|/90/130|1|no load
current_limit_A|3|360/400/|0.001|load of 1 ohm
psrr@100|4|/70/|1|10 mA, 1 uF; printed as a negative gain
psrr@10000|4|/50/|1|10 mA, 1 uF; printed as a negative gain
tj_max_C|3|-40//125|1|recommended operating conditions
theta_ja_K_W|3|/250/|1|SOT-23-5, single-layer JESD51-3 board
theta_jc_K_W|3|/25/|1|SOT-23-5
cout_min_uF|8|1//|1|ceramic
cout_esr_mohm|8|1//|1|more than
en_high_V|4|1.2//|1|enabled
en_low_V|4|//0.4|1|disabled''',
 parts=[dict(mpn=f'RT9193-{n}GB',v=n/10,printed='RT9193-',rows='dropout@0.2|3|/170/200|1|output 100 mV low\ndropout@0.3|3|/220/300|1|output 100 mV low' if n>28 else '',
             gaps={} if n>28 else {k:'the sheet specifies the dropout only for outputs above 2.8 V' for k in ('dropout_mV','dropout_vs_current')}) for n in (15,18,25,28,30,33)],
 figures=[dict(kind='esr_max',page=8,points=[(0,100),(.05,9.5),(.1,9.5),(.15,8.1),(.3,8.)],axes=(('linear',0,.3),('log',.001,100)),cond='RT9193-15, 1 uF at input and output',title='Figure 1 region of stable COUT ESR vs. load current'),
  dict(kind='esr_min',page=8,points=[(0,.001),(.3,.001)],cond='RT9193-15, 1 uF at input and output',title='Figure 1 region of stable COUT ESR vs. load current')],
 notes=['The ordering information gives the pattern RT9193-<voltage>GB (G lead-free and halogen-free, B SOT-23-5) and does not list every part.'])

M02 = {'CB':('SOT-23A','GND OUT IN','336','110'),'MB':('SOT-89','GND IN OUT','153.3','100')}
fam(file='C33844',maker='Microchip Technology',family='MCP1702',rev='DS22008E',
 summary='250 mA CMOS low-dropout regulator, {out}, 2.7-13.2 V input, 2 uA quiescent current',
 rows='''vin_V|3|2.7//13.2|1|input operating voltage; at least the output maximum plus the dropout maximum
vin_abs_max_V|3|//14.5|1|VDD
vout_V|3|±2.0%|1|100 uA, 25 C; 3 % over temperature
line_regulation_mV_V|3|/0.1/0.3|10*V|VIN from its minimum to 13.2 V|%/V
quiescent_uA|3|/2.0/5|1|no load, max over temperature
psrr@100|4|/44/|1|VOUT 1.2 V, 50 mA, no input capacitor
current_limit_A|16|/500/|0.001|typical current limit, 25 C, text
current_short_A|3|/400/|0.001|average current 10 ms after the short
tj_max_C|5|-40//125|1|operating junction temperature
cout_min_uF|1|1.0//22|1|stable with
cout_esr_mohm|13|0//2.0|1000|ceramic, tantalum or aluminium|ohm''',
 parts=[dict(mpn=f'MCP1702T-{n}02E/{k}',v=v,printed='MCP1702T-',pins=pin,tab=MCPT[k],pkg=(pk,1,None,RT),
   rows=f'theta_ja_K_W|5|/{ja}/|1|{pk}, 4-layer board\ntheta_jc_K_W|5|/{jc}/|1|{pk}'
   +('\niout_max_A|3|50/100/|0.001|VIN at least 2.7 V; 200 mA min with VIN of 3.45 V or more\nload_regulation_mV_A|3|/1.0/2.5|10*V/.199|1 to 200 mA|%' if v<2.5 else
     f'\niout_max_A|3|250//|0.001|VOUT of 2.5 V or more\nload_regulation_mV_A|3|/1.0/2.5|10*V/.249|1 to 250 mA|%\ndropout@0.25|4|{d}|1|output 2 % low, 25 C'),
   gaps={} if v>=2.5 else dict(dropout_mV='not specified below 2.5 V output, where the 2.7 V minimum input and the current table on p. 3 set the headroom'),
   figures=[at('dropout',8,1,(250.043,1.),(250.,.6227),'VOUT 2.8 V, 25 C','Figure 2-14 dropout voltage vs. load current',scale=(1e-3,1e3)),
            at('ground',6,2,(250.048,120.043),(250.,98.4),'VOUT 2.8 V, VIN 3.8 V, 25 C','Figure 2-5 ground current vs. load current')] if v in (2.8,3.0) else
           [at('dropout',8,2,(250.043,.5),(250.,.3295),'VOUT 5.0 V, 25 C','Figure 2-15 dropout voltage vs. load current',scale=(1e-3,1e3)),
            at('ground',6,2,(250.048,120.043),(250.,104.3),'VOUT 5.0 V, VIN 6.0 V, 25 C','Figure 2-5 ground current vs. load current')] if v==5 else [])
  for k,(pk,pin,ja,jc) in M02.items() for n,v,d in (('12',1.2,''),('15',1.5,''),('18',1.8,''),('25',2.5,'/750/1100'),('28',2.8,'/625/975'),('30',3.0,'/625/975'),('33',3.3,'/525/725'),('40',4.0,'/525/725'),('50',5.0,'/330/650'))],
 notes=['Package suffix: CB SOT-23A, MB SOT-89. The part number is built from the ordering table; the sheet prints only examples.'])

M25 = {'DB':('SOT-223-3','62','15.0'),'AB':('TO-220-3','29.4','2.0')}
fam(file='C148031',maker='Microchip Technology',family='MCP1825S',rev='DS22056B',pins='IN GND OUT',tab='GND',
 summary='500 mA CMOS low-dropout regulator, 210 mV dropout, {out}, 2.1-6 V input, 120 uA quiescent current',
 rows='''vin_V|7|2.1//6.0|1|input operating voltage; at least the output maximum plus the dropout maximum
vin_abs_max_V|7|//6.5|1|VIN
vout_V|7|-2.5%,+2.5%|1|TJ -40 to 125 C; 0.5 % typical
iout_max_A|7|500//|0.001|VIN 2.1 to 6 V
line_regulation_mV_V|7|/0.05/0.16|10*V|VIN from its minimum to 6 V|%/V
load_regulation_mV_A|7|/0.5/1.0|10*V/.499|1 to 500 mA|%
dropout@0.5|8|/210/350|1|output 2 % low
quiescent_uA|7|/120/220|1|no load, max over temperature
current_short_A|7|/1.2/|1|peak
cout_esr_mohm|17|//1|1000|no greater than|ohm
psrr@100|9|/60/|1|0.1 mA, 4.7 uF, no input capacitor
tj_max_C|10|-40//125|1|operating junction temperature
cout_min_uF|1|1.0//|1|ceramic''',
 parts=[dict(mpn=f'MCP1825S-{n}02E/{k}',v=v,printed=f'MCP1825S-{n if n!="30" else "25"}02E',pkg=(pk,2,None,RT),rows=f'theta_ja_K_W|10|/{ja}/|1|{pk}, 4-layer board\ntheta_jc_K_W|10|/{jc}/|1|{pk}',
   figures=([at('dropout',14,0,(500.036,.3),(500.,.2281),'VOUT 2.5 V','Figure 2-19 dropout voltage vs. load current',scale=(1e-3,1e3)),
             at('ground',12,5,(600.051,250.),(601.2,195.8),'VOUT 2.5 V, VIN 3.0 V','Figure 2-12 ground current vs. load current')] if v==2.5 else
            [at('dropout',14,0,(500.036,.3),(500.,.2415),'curve of the 5.0 V part; that of the 2.5 V part ends 6 % lower','Figure 2-19 dropout voltage vs. load current',scale=(1e-3,1e3))] if v>2.5 else []))
  for k,(pk,ja,jc) in M25.items() for n,v in (('12',1.2),('18',1.8),('25',2.5),('30',3.0),('33',3.3),('50',5.0))],
 notes=['Package suffix: DB SOT-223-3, AB TO-220-3.'],gaps=dict(current_limit_A='the sheet gives only the peak current into a short, current_short_A'))

D24 = [at('dropout',14,0,(299.92,.2),(299.918,.1791),'VOUT 2.5 V and 5.0 V, whose curves nearly coincide, 25 C','Figure 2-19 dropout voltage vs. load current',scale=(1e-3,1e3))]
G24 = {3.0:at('ground',12,5,(299.984,250.),(299.984,153.88),'VOUT 3.0 V, VIN 3.5 V, 25 C','Figure 2-12 ground current vs. load current'),.8:at('ground',12,5,(299.984,250.),(299.984,146.15),'VOUT 0.8 V, VIN 2.1 V, 25 C','Figure 2-12 ground current vs. load current')}
P24 = {'MCP1824T':('OT','VIN GND SHDN {} VOUT',SN5('SOT-23-5',2),'256','81',''),'MCP1824':('DC','SHDN VIN GND VOUT {}',('SOT-223-5',2,None,RT),'62','15',''),'MCP1824S':('DB','VIN GND VOUT',('SOT-223-3',2,None,RT),'62','15','S')}
for m,(k,pins,pk,ja,jc,s3) in P24.items():
    fam(file='C83261',maker='Microchip Technology',family='MCP1824',rev='DS22070A',pins=pins.format('PWRGD'),pkg=pk,**({} if k=='OT' else dict(tab='GND')),
     summary='300 mA CMOS low-dropout regulator'+('' if s3 else ' with enable and power good')+', 200 mV dropout, {out}, 2.1-6 V input, 120 uA quiescent current',
     rows=f'''vin_V|7|2.1//6.0|1|input operating voltage; at least the output maximum plus the dropout maximum
vin_abs_max_V|7|//6.5|1|VIN
iout_max_A|7|300//|0.001|VIN 2.1 to 6 V
dropout@0.3|7|/200/320|1|output 2 % low
quiescent_uA|7|/120/220|1|no load, max over temperature
current_short_A|7|/720/|0.001|peak
psrr@100|9|/55/|1|10 mA, no input capacitor
tj_max_C|10|-40//125|1|operating junction temperature
theta_ja_K_W|10|/{ja}/|1|{pk[0]}, 4-layer board
theta_jc_K_W|10|/{jc}/|1|{pk[0]}
cout_min_uF|1|1.0//|1|ceramic
cout_esr_mohm|19|//1|1000|no greater than|ohm'''+('' if s3 else '''
shutdown_uA|7|/0.1/3|1|SHDN at ground'''),
     parts=[dict(mpn=f'{m}-{n}02E/{k}',v=v,printed=f'MCP1824{s3}-{n if s3=="" or n!="30" else "25"}02E',rows='''vout_V|8|-2.5%,+2.5%|1|TJ -40 to 125 C; 0.5 % typical
line_regulation_mV_V|7|/0.05/0.17|10*V|VIN from its minimum to 6 V|%/V
load_regulation_mV_A|7|/0.5/1.0|10*V/.299|1 to 300 mA|%''',figures=(D24 if v>=2.5 else [])+([G24[v]] if v in G24 else [])) for n,v in (('08',.8),('12',1.2),('18',1.8),('25',2.5),('30',3.0),('33',3.3),('50',5.0))]
      +([] if s3 else [dict(mpn=f'{m}-ADJE/{k}',printed='MCP1824-ADJE',pins=pins.format('ADJ'),rows='''reference_V|8|0.402/0.410/0.418|1|VIN 2.1 to 6 V, 1 mA
vout_V|7|0.8//5.0|1|output voltage range''',gaps=dict(line_regulation_mV_V='0.17 %/V max (p. 7): in mV/V it depends on the output that is set',load_regulation_mV_A='1 % max from 1 to 300 mA (p. 7): in mV/A it depends on the output that is set'),
       equations=dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R1/R2), R1 from VOUT to ADJ, R2 from ADJ to ground, V_ADJ 0.41 V',loc='p. 7 note 2',check='R1 70.5 kohm, R2 10 kohm: 0.41*(1 + 7.05) = 3.30 V (computed)')))]),
     notes=['Package suffix: OT SOT-23-5, DC SOT-223-5, DB SOT-223-3; T after the type number means tape and reel.','The enable levels are printed relative to the input: at least 45 % of VIN is high, at most 15 % is low.'] if not s3 else ['Package suffix: DB SOT-223-3.'],gaps=dict(current_limit_A='the sheet gives only the peak current into a short, current_short_A'))

A22 = {2.5:(7,'3.5','/1/13','/1/13'),2.8:(11,'3.8','/1/14','/1/14'),3.0:(13,'4','/1/14','/1/15'),3.3:(15,'4.3','/1/15','/1/17')}
fam(file='C150442',maker='Diodes Incorporated',family='AP2202',rev='DS38214 Rev. 6 - 2',pins='IN GND EN BYP OUT',pkg=SN5('SOT-23-5'),
 summary='150 mA bipolar low-dropout regulator with enable and reference bypass, {out}, 2.5-13.2 V input, 95 uA ground current',
 rows='''vin_V|4|2.5//13.2|1|recommended operating conditions
vin_abs_max_V|4|//15|1|supply input voltage
iout_max_A|1|//150|0.001|up to 150 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/200/|1|SOT-23-5, no heat sink
theta_jc_K_W|16|/63.4/|1|SOT-23-5
cout_min_uF|20|1.0//|1|without a bypass capacitor; 2.2 uF with 100 pF at BYP
en_high_V|16|2.0//|1|enabled
en_low_V|16|//0.4|1|disabled''',
 parts=[dict(mpn=f'AP2202K-{v:.1f}TRG1',v=v,rows=f'''vout_V|{p}|-2%,+2%|1|TJ -40 to 125 C; 1 % at 25 C
line_regulation_mV_V|{p}|{l}|1/(13.2-{vi})|VIN {vi} to 13.2 V, max over temperature|mV
load_regulation_mV_A|{p}|{d}|1/.1499|0.1 to 150 mA, max over temperature|mV
dropout@0.0001|{p}|/15/70|1|typ 25 C, max over temperature
dropout@0.05|{p}|/110/230|1|typ 25 C, max over temperature
dropout@0.1|{p}|/140/300|1|typ 25 C, max over temperature
dropout@0.15|{p}|/165/350|1|typ 25 C, max over temperature
ground@0|{p}|/95/150|1|typ 25 C, max over temperature
ground@0.0001|{p}|/98/160|1|typ 25 C, max over temperature
ground@0.05|{p}|/350/800|1|typ 25 C, max over temperature
ground@0.1|{p}|/600/1500|1|typ 25 C, max over temperature
ground@0.15|{p}|/1300/2500|1|typ 25 C, max over temperature
psrr@100|{p}|/75/|1|0.1 mA
current_short_A|{p}|/320/550|0.001|output at ground''') for v,(p,vi,l,d) in A22.items()],
 figures=[dict(kind='esr_max',page=19,points=[(0,99.5),(.06,99.5),(.081,51.3),(.116,31.2),(.131,27),(.15,24.6)],axes=(('linear',0,.15),('log',.01,100)),uncertainty='corners of a vector figure',cond='COUT 1.0 uF, no bypass capacitor',title='ESR vs. output current, COUT 1.0 uF'),
  dict(kind='esr_min',page=19,points=[(.000134,.045),(.00097,.0321),(.15,.0321)],uncertainty='corners of a vector figure',cond='COUT 1.0 uF, no bypass capacitor; below 0.13 mA the figure shows no stable resistance',title='ESR vs. output current, COUT 1.0 uF')])

A17 = {'15':(1.5,3,'1.470/1.500/1.530','/12/15'),'18':(1.8,3,'1.764/1.800/1.836','/15/18'),'25':(2.5,3,'2.450/2.500/2.550','/20/25'),
       '33':(3.3,3,'3.235/3.300/3.365','/26/33'),'50':(5.0,4,'4.900/5.000/5.100','/40/50')}
fam(file='C108785',maker='Diodes Incorporated',family='AP1117',rev='DS31009 Rev. 24 - 3',pins='GND OUT IN',tab='OUT',pkg=('SOT-223',1,None,RT),
 summary='1 A bipolar low-dropout regulator, 1.3 V dropout, {out}, 18 V input; not recommended for new designs',
 rows='''vin_abs_max_V|3|-0.3//18|1|DC supply voltage
iout_max_A|3|//1|1|range of the load regulation
line_regulation_mV_V|3|//0.2|10*V/(12-V-1.5)|10 mA, VIN from VOUT + 1.5 V to 12 V|%
dropout@0.8|4|/1.2/1.3|1000|output 1 % low, TJ 0 to 125 C|V
dropout@1|4|/1.3/1.4|1000|output 1 % low, TJ 0 to 125 C|V
psrr@180|4|/60/|1|1 A, VIN = VOUT + 3 V, 25 uF tantalum
tj_max_C|3|0//125|1|AP1117; the AP1117I starts at -40 C
theta_ja_K_W|4|/107/|1|SOT-223, 5 x 5 mm of 2 oz copper
theta_jc_K_W|4|/15/|1|SOT-223, thermal tab
cout_min_uF|2|4.7//|1|needed for stability
cout_esr_mohm|2|0.15//0.5|1000|range for stability|ohm
iout_min_mA|4|/5/10|1|minimum load for regulation, TJ 0 to 125 C
current_limit_A|4|1. 1//|1|VIN - VOUT 5 V||printed as "1. 1"''',
 doubts=[dict(kind='document',keys=['cout_esr_mohm','cout_min_uF'],says='The pin table on p. 2 asks for 0.15 to 0.5 ohm; the application text on p. 6 for less than 0.5 ohm and calls ceramic capacitors of 4.7 uF suitable. Aluminium needs at least 47 uF.',used='the range of the pin table; the text allows a ceramic capacitor')],
 parts=[dict(mpn=f'AP1117E{n}G-13',v=v,printed='AP1117E',rows=f'''vout_V|3|{o}|1|10 mA, TA 25 C
load_regulation_mV_A|{p}|{d}|1|0 to 1 A, TA 25 C''') for n,(v,p,o,d) in A17.items()],
 gaps=dict(quiescent_uA='the sheet gives no ground current; its "quiescent current" is the minimum load, iout_min_mA',vin_V=VIN_ABSOLUTE+'the output limits are tested up to 12 V (p. 3)'))
L61 = {'1.2':('1.150/1.2/1.240','2V','/1/50',2),'1.5':('1.436/1.5/1.555','2V','/14/55',2),'1.8':('1.725/1.8/1.860','2.3V','/15/60',2.3),
       '2':('1.920/2/2.060','2.5V','/15/65',2.5),'2.5':('2.415/2.5/2.575','3V','/20/80',3),'2.8':('2.706/2.8/2.884','3.3V','/20/86',3.3),
       '3':('2.900/3/3.090','3.5V','/20/90',3.5),'3.3':('3.190/3.3/3.400','3.8V','/20/100',3.8),'5':('4.850/5/5.120','5.5V','/25/150',5.5)}
fam(file='C399563',maker='Analog Devices (Linear Technology)',family='LT1761',rev='1761sff',esr_text=True,pins='IN GND SHDN BYP OUT',pkg=('TSOT-23-5 (S5)',2,None,'the land pattern was not taken from the sheet'),
 summary='100 mA micropower low-noise low-dropout regulator with shutdown and reference bypass, {out}, input to 20 V, 20 uA quiescent current',
 rows='''vin_V|4|2.3//20|1|range of the output tests; the minimum input at 100 mA is 1.8 V typ and 2.3 V max
vin_abs_max_V|2|-20//20|1|IN pin voltage
iout_max_A|5|//100|0.001|range of the load regulation
dropout@0.001|5|/0.10/0.19|1000|typ 25 C, max over temperature|V
dropout@0.01|5|/0.17/0.29|1000|typ 25 C, max over temperature|V
dropout@0.05|5|/0.24/0.38|1000|typ 25 C, max over temperature|V
dropout@0.1|5|/0.30/0.45|1000|typ 25 C, max over temperature|V
ground@0|6|/20/45|1|VIN at the nominal output voltage
ground@0.001|6|/55/100|1|VIN at the nominal output voltage
ground@0.01|6|/230/400|1|VIN at the nominal output voltage
ground@0.05|6|/1/2|1000|VIN at the nominal output voltage|mA
ground@0.1|6|/2.2/4|1000|VIN at the nominal output voltage|mA
psrr@120|6|55/65/|1|50 mA, 1.5 V across the regulator
current_short_A|6|/200/|0.001|VIN 7 V, output at ground
current_limit_A|6|110//|0.001|output 5 % low, VIN = VOUT + 1 V, at least 2.3 V
tj_max_C|2|-40//125|1|operating junction temperature, E and I grade
theta_ja_K_W|2|/250/|1|TSOT-23-5
cout_min_uF|14|1//|1|3.3 uF with the full 0.01 uF bypass capacitor
cout_esr_mohm|16|//3|1000|with a bypass capacitor and less than 4 uF there is also a minimum, esr_min_vs_cout|ohm
en_high_V|6|/0.8/2|1|threshold, off to on
en_low_V|6|0.25/0.65/|1|threshold, on to off''',
 figures=[dict(kind='esr_min_c',page=16,points=[(1,1.002),(1.11,.995),(1.209,.974),(1.298,.939),(1.457,.833),(1.633,.682),(1.868,.514),(2.253,.33),(2.812,.153),(3.136,.085),(3.465,.039),(3.771,.022)],axes=(('log',1,10),('linear',0,4)),uncertainty='vector figure',cond='bypass capacitor above 3300 pF; at 1 uF 0.52 ohm with 330 pF, 0.23 ohm with 100 pF, none without',title='Figure 2 stability')],
 parts=[dict(mpn=f'LT1761ES5-{n}#PBF',v=float(n),rows=f'''vout_V|4|{o}|1|over temperature, 1 to 100 mA, VIN from VOUT + 1 V (2.3 V min) to 20 V
line_regulation_mV_V|4|/1/10|1/(20-{vi})|VIN {vi} to 20 V, 1 mA|mV
load_regulation_mV_A|5|{l}|1/.099|1 to 100 mA; max over temperature|mV''') for n,(o,_,l,vi) in L61.items()])
fam(file='C461518',maker='Analog Devices (Linear Technology)',family='LT3042',rev='3042fb',pins='IN IN EN/UV PG ILIM PGFB SET GND OUTS OUT GND',
 summary='200 mA ultralow-noise RF regulator, output 0-15 V set by one resistor at SET, input to 20 V, 0.8 uVrms noise',
 rows='''vin_V|3|2//20|1|range of the output tests; the minimum input at 200 mA is 1.78 V typ and 2 V max
vin_abs_max_V|2|-22//22|1|IN pin voltage
vout_V|3|0//15|1|range of the set-current and offset tests
set_current_uA|3|98/100/102|1|2 to 20 V in, 0 to 15 V out, 1 to 200 mA
offset_mV|3|-2//2|1|VOUT - VSET, 2 to 20 V in, 0 to 15 V out, 1 to 200 mA
iout_max_A|3|//200|0.001|range of the load regulation
line_regulation_mV_V|3|/0.5/3|0.001|offset voltage only, 2 to 20 V in, 1 mA; the set current adds 0.5 nA/V typ times R_SET|uV/V
load_regulation_mV_A|3|/0.1/0.5|1/.199|offset voltage only, 1 to 200 mA; the set current adds 3 nA typ times R_SET|mV
dropout@0.05|3|/220/300|1|typ 25 C, max over temperature
dropout@0.15|3|/270/|1|25 C
dropout@0.2|3|/350/|1|25 C
ground@0.00001|3|/1.9/|1000|VIN at the nominal output voltage|mA
ground@0.001|3|/2/3.5|1000|VIN at the nominal output voltage|mA
ground@0.05|3|/3.2/5|1000|VIN at the nominal output voltage|mA
ground@0.1|3|/4.5/7|1000|VIN at the nominal output voltage|mA
ground@0.2|3|/7.6/13|1000|VIN at the nominal output voltage|mA
psrr@120|3|95/117/|1|200 mA, 2 V across the regulator, CSET 4.7 uF
psrr@10000|3|/91/|1|200 mA, 2 V across the regulator, CSET 0.47 uF
psrr@100000|3|/78/|1|200 mA, 2 V across the regulator, CSET 0.47 uF
psrr@1000000|3|/79/|1|200 mA, 2 V across the regulator, CSET 0.47 uF
psrr@10000000|3|/56/|1|200 mA, 2 V across the regulator, CSET 0.47 uF
current_short_A|4|220/270/320|0.001|VIN 2 V, output at ground; 180 mA typ at 20 V
iout_min_mA|4|//10|0.001|needed for outputs below 1 V|uA
tj_max_C|2|-40//125|1|operating junction temperature, E and I grade
cout_min_uF|12|4.7//|1|ceramic, with less than 2 nH of series inductance
cout_esr_mohm|15|//50|1|below, for stability
en_high_V|3|1.18/1.24/1.32|1|EN/UV trip point, rising
en_hysteresis_mV|3|/170/|1|EN/UV trip point''',
 parts=[dict(mpn=f'LT3042E{k}#PBF',equations=dict(output_setting=dict(expr='V_OUT = 100 uA*R_SET, R_SET from SET to ground',loc='p. 3 SET pin current',check='R_SET 33 kohm: 3.3 V (computed)')),
   pkg=(pk,2,None,'the land pattern was not taken from the sheet'),rows=f'theta_ja_K_W|2|/{ja}/|1|{pk}\ntheta_jc_K_W|2|/{jc}/|1|{pk}')
        for k,pk,ja,jc in (('DD','DFN-10 (DD), 3 x 3 mm; pin 11 is the thermal pad','34','5.5'),('MSE','MSOP-10 (MSE); pin 11 is the thermal pad','33','8'))])
L39 = '''vin_V|{p}|1.5//5.5|1|operating input voltage
vin_abs_max_V|4|-0.3//7|1|DC input voltage
iout_max_A|{p}|//1|1|range of the load regulation
line_regulation_mV_V|{p}|/0.01/|10*V|VIN from VOUT + 1 V to 5.5 V, 100 mA|%/V
load_regulation_mV_A|{p}|/0.002/|1e4*V|10 mA to 1 A|%/mA
ground@0|{p}|/20/50|1|typ 25 C, max -40 to 125 C
current_short_A|{q}|/2.5/|1|output at ground
theta_ja_K_W|4|/55/|1|DFN6, 3 x 3 mm
theta_jc_K_W|4|/10/|1|DFN6, 3 x 3 mm
tj_max_C|4|-40//125|1|operating junction temperature
cout_min_uF|{q}|1//|1|ceramic
cout_esr_mohm|15|0//150|1|range for stability
en_high_V|{q}|0.9//|1|enabled
en_low_V|{q}|//0.4|1|disabled
'''
fam(file='ld39100',at='st',maker='STMicroelectronics',family='LD39100',rev='DS6257 - Rev 9',pins='EN GND PG VOUT NC VIN GND',pkg=('DFN6 (3 x 3 mm); pin 7 is the exposed pad',1,None,'the land pattern was not taken from the sheet'),
 summary='1 A CMOS low-dropout regulator with enable and power-good, 200 mV dropout, {out}, 1.5-5.5 V input, 20 uA quiescent current',
 rows='',gaps=dict(current_limit_A='the sheet gives only the short-circuit current, current_short_A'),
 parts=[dict(mpn=f'LD39100PU{round(v*10)}R',v=v,rows=L39.format(p=7,q=8)+('vout_V|7|±30mV|1|-40 to 125 C, 10 mA; 20 mV at 25 C\n' if v<=1.5 else 'vout_V|7|-3.0%,+3.0%|1|-40 to 125 C, 10 mA; 2 % at 25 C\ndropout@1|7|/200/400|1|output 100 mV low, max -40 to 125 C\n')+'psrr@1000|7|/65/|1|VOUT 1.5 V, 10 mA\npsrr@10000|7|/62/|1|VOUT 1.5 V, 100 mA',
             gaps={k:'not specified for outputs of 1.5 V and below (note 2)' for k in ('dropout_mV','dropout_vs_current')} if v<=1.5 else {}) for v in (1.2,1.8,2.5,3.0,3.3)]+
  [dict(mpn='LD39100PUR',pins='EN GND PG VOUT ADJ VIN GND',rows='\n'.join(l for l in L39.format(p=5,q=6).splitlines() if '_regulation_' not in l)+'\nvout_V|5|0.8//|1|the reference; the upper end is the input less the dropout\nreference_V|5|776/800/824|0.001|ADJ, 10 mA, -40 to 125 C|mV\ndropout@1|5|/200/400|1|VOUT 1.5 V, output 100 mV low\npsrr@1000|5|/70/|1|VOUT 0.8 V, 10 mA\npsrr@10000|5|/65/|1|VOUT 0.8 V, 100 mA',
   gaps=dict(line_regulation_mV_V='0.01 % of the output per V, typ (p. 5): in mV/V it depends on the output that is set',
             load_regulation_mV_A='0.002 % of the output per mA, typ (p. 5): in mV/A it depends on the output that is set'),
   equations=dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R1/R2), R1 from OUT to ADJ, R2 from ADJ to ground, V_ADJ 0.8 V',loc='application information, adjustable version',check='R1 31.25 kohm, R2 10 kohm: 3.3 V (computed)')))])

# AZ1117: the C sheet prints its load regulation without a current range; its figure on p. 8 uses 10 to 800 mA
AZC = {'1.2':(5,'1.152/1.2/1.228'),'1.5':(5,'1.470/1.5/1.530'),'1.8':(6,'1.764/1.8/1.836'),'2.5':(6,'2.455/2.5/2.545'),'3.3':(7,'3.235/3.3/3.365'),'5.0':(7,'4.900/5.0/5.100')}
AZP = {'H':('SOT-223','GND OUT IN','OUT',100,15,'1.2/1.3'),'R':('SOT-89','GND OUT IN','OUT',150,30,None),'D':('TO-252-2','GND OUT IN','OUT',70,10,'1.3/1.4')}
AZGAP = {'load_regulation_mV_A':'in percent of an output that is set (p. 4 for AZ1117C, 0.4 % typ and 1 % max; p. 3 for AZ1117E, 0.2 %/A typ and 0.6 %/A max)',
  'line_regulation_mV_V':'in percent of an output that is set','quiescent_uA':'an adjustable part has no ground pin; the minimum load is iout_min_mA and the ADJ current adjust_current_uA'}
SETS = lambda i,loc:dict(output_setting=dict(expr=f'V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ {i} uA typ',loc=loc,check=f'R1 124 ohm, R2 768 ohm: 1.25*(1 + 6.194) + {i*768e-6:.3f} = {1.25*(1+768/124)+i*768e-6:.2f} V (computed)'))
azc = lambda k:f'''theta_ja_K_W|4|/{AZP[k][3]}/|1|{AZP[k][0]}, 10 x 10 mm of 2 oz copper with vias
theta_jc_K_W|4|/{AZP[k][4]}/|1|{AZP[k][0]}
'''+(f"dropout@0.8|4|/{AZP[k][5]}|1000|{AZP[k][0]}, output 1 % low, TJ 25 C|V\n" if AZP[k][5] else '')
fam(file='C92102',maker='Diodes Incorporated',family='AZ1117C',rev='DS36676 Rev. 5 - 2',tab='OUT',
 summary='800 mA bipolar low-dropout regulator, {out}, 15 V input, stable with ceramic capacitors',
 rows='''vin_V|4|//15|1|recommended operating conditions
vin_abs_max_V|4|//18|1|input voltage
tj_max_C|4|-20//125|1|recommended operating junction temperature
iout_max_A|4|//0.8|1|current of the dropout test; the sheet names no rated current
current_limit_A|4|1/1.35/|1|TJ 25 C
psrr@120|4|/70/|1|300 mA, 3 V across the part, 22 uF output
cout_min_uF|3|10//|1|required (note 4); the application circuit uses 22 uF
cout_esr_mohm|3|//20|1000|the output capacitor must stay below this|ohm''',
 parts=[dict(mpn=f'AZ1117C{k}-{v}TRG1',v=float(v),printed=f'AZ1117C{k}-{v}TRG1',pins=AZP[k][1],pkg=(AZP[k][0],2,None,'the land pattern was not taken from the sheet'),
   rows=azc(k)+f'''vout_V|{p}|{o}|1|10 mA, 1.5 to 10 V across the part, TJ -20 to 125 C
line_regulation_mV_V|{p}|/0.5/10|1/8.5|1.5 to 10 V across the part; typ 25 C, max over temperature|mV
load_regulation_mV_A|{p}|/2/15|1/.79|the table prints no current range; 10 to 800 mA is the range of the figure on p. 8|mV
quiescent_uA|{p}|/4/6|1000|no load|mA''') for k in 'HRD' for v,(p,o) in AZC.items()]
 +[dict(mpn=f'AZ1117C{k}-ADJTRG1',pins='ADJ OUT IN',pkg=(AZP[k][0],2,None,'the land pattern was not taken from the sheet'),rows=azc(k)+'''reference_V|4|1.225/1.250/1.270|1|1.5 to 10 V across the part, TJ -20 to 125 C
vout_V|4|1.250//|1|the reference; the upper end is the input less the dropout
iout_min_mA|4|/1.7/5|1|minimum load for regulation
adjust_current_uA|4|/60/120|1|TJ 25 C''',gaps=AZGAP,equations=SETS(60,'p. 3 typical application')) for k in 'HRD'],
 gaps=dict(dropout_mV='the table gives the dropout of the SOT-223 and TO-252 parts only (p. 4); the SOT-89 part has the same chip',dropout_at_A='the table gives the dropout of the SOT-223 and TO-252 parts only (p. 4)'))
fam(file='C108494',maker='Diodes Incorporated',family='AZ1117E',rev='DS37316 Rev. 3 - 2',tab='OUT',pkg=('SOT-223',1,None,'the land pattern was not taken from the sheet'),
 summary='1 A bipolar low-dropout regulator, 1.1 V dropout, {out}, 13 V input, stable with 1 uF ceramic capacitors',
 rows='''vin_V|2|//13|1|recommended operating conditions
vin_abs_max_V|2|//16|1|supply voltage
tj_max_C|2|-40//125|1|recommended operating junction temperature
iout_max_A|3|1//|1|minimum of the maximum output current
current_limit_A|3|1/1.3/|1|maximum output current row of the table, 1.5 V or more across the part
dropout@1|3|/1.1/1.3|1000|TA 25 C|V
psrr@120|3|/70/|1|100 mA, 2 V across the part, 1 Vpp ripple
psrr@1000|3|/70/|1|100 mA, 2 V across the part, 1 Vpp ripple
theta_ja_K_W|2|/65/|1|SOT-223, 16 x 12.5 mm of 2 oz copper with vias
theta_jc_K_W|3|/40/|1|SOT-223
cout_min_uF|2|1.0//|1|input and output, low-ESR ceramic allowed
cout_esr_mohm|2|//1.5|1000|the output capacitor must stay below this|ohm''',
 parts=[dict(mpn=f'AZ1117EH-{v}TRG1',v=float(v),pins='GND OUT IN',rows=f'''vout_V|3|{'96%,104%' if v=='1.2' else '98%,102%'}|1|10 mA, VIN from VOUT + 1.5 V to 12 V, TJ -40 to 125 C
load_regulation_mV_A|3|/0.2/0.6|10*V|1 mA to 1 A|%/A
line_regulation_mV_V|3|/0.001/0.04|10*V|30 mA, 1.5 to 10 V across the part|%/V
quiescent_uA|3|/3.5/6|1000|no load|mA''') for v in ('1.2','1.5','1.8','2.5','3.3','5.0')]
 +[dict(mpn='AZ1117EH-ADJTRG1',pins='ADJ OUT IN',rows='''reference_V|3|1.238/1.250/1.262|1|10 mA, TA 25 C; 2 % either way over temperature
vout_V|3|1.250//|1|the reference; the upper end is the input less the dropout
iout_min_mA|3|/2/5|1|minimum load for regulation, 1.5 to 10 V across the part
adjust_current_uA|3|/45/90|1|TA 25 C''',gaps=AZGAP,equations=SETS(45,'the relation of a floating regulator; adjust current from p. 3'))])

# ST's 78 and 79 families from the maker's own copies
L78L = {'33':(9,'3.135//3.465','5.4//20','150','1/14.6','60','6','41/49','2',30),'05':(10,'4.75//5.25','7.3//20','150','1/12.7','60','6','41/49','2',30),'06':(10,'5.7//6.3','8.5//20','150','1/11.5','60','6','39/46','1.7',30),
  '08':(11,'7.6//8.4','10.5//23','175','1/12.5','80','6','37/45','1.7',30),'09':(11,'8.55//9.45','11.5//23','225','1/11.5','80','6','37/44','1.7',30),'10':(12,'9.5//10.5','12.5//23','230','1/10.5','80','6','37/45','1.7',30),
  '12':(12,'11.4//12.6','14.5//27','250','1/12.5','100','6.5','37/42','1.7',35),'15':(13,'14.25//15.75','17.5//30','300','1/12.5','150','6.5','34/39','1.7',35),'18':(13,'17.1//18.9','22//33','320','1/11','170','6.5','33/38','1.7',40),
  '24':(14,'22.8//25.2','27//38','350','1/11','200','6.5','31/37','1.7',40)}
TO92,SO8,SOT89 = ('TO-92',3,None,'through-hole package'),('SO-8',3,None,'the land pattern was not taken from the sheet'),('SOT-89',3,None,'the land pattern was not taken from the sheet')
def small(p,vi,l,lk,d,q,r,dv,o,ja,jc,k,tj,at=4,svr=None,ma=None):
    return f'''vin_V|{p}|{vi}|1|input range of the line regulation test, TJ 25 C
vout_V|{p}|{o}|1|1 to 40 mA over the input range, over temperature
iout_max_A|{at}|//100|0.001|output current in the absolute maximum table
line_regulation_mV_V|{p}|//{l}|{lk}|TJ 25 C|mV
load_regulation_mV_A|{p}|//{d}|1/.099|1 to 100 mA, TJ 25 C|mV
quiescent_uA|{p}|//{q}|1000|TJ 25 C; maximum, the sheet gives no typical value|mA
psrr@120|{svr or p}|{r}/|1|40 mA, TJ 25 C
dropout@0.04|{svr or p}|/{dv}/|1000|the current is the general test current of the table|V
tj_max_C|{at}|{tj}//125|1|operating junction temperature
theta_ja_K_W|{at}|//{ja}|1|{k}
'''+(f"theta_jc_K_W|{at}|//{jc}|1|{k}\n" if jc else '')
L78LP = {'Z':('TO-92','OUT GND IN',None,200,None),'D':('SO-8','OUT GND GND NC NC GND GND IN',None,55,20),'U':('SOT-89','OUT GND IN','GND',55,15)}
L78LN = dict(cout_min_uF='the tables are specified with 0.1 uF at the output and 0.33 uF at the input; the sheet says no external components are required and states no minimum',
  current_limit_A='internal limiting; the tables give no value')
fam(file='l78l',at='st',maker='STMicroelectronics',family='L78L',rev='DS0424 - Rev 30',summary='100 mA bipolar regulator, {out}, about 2 V dropout',rows='',gaps=L78LN,
 parts=[dict(mpn=m,v=dict([('33',3.3)]).get(n) or float(n),pins=L78LP[k][1],tab=L78LP[k][2],pkg={'Z':TO92,'D':SO8,'U':SOT89}[k],
   rows=small(p,vi,l,lk,d,q,r,dv,o,L78LP[k][3],L78LP[k][4],L78LP[k][0],-40 if 'AB' in m else 0)+f'vin_abs_max_V|4|//{va}|1|DC input voltage')
  for m in 'L78L33ACZ L78L33ABUTR L78L33ACUTR L78L33ABD-TR L78L33ACD13TR L78L05ACZ L78L05ABZ L78L05ABD13TR L78L05ACD13TR L78L06ABUTR L78L06ACUTR L78L08ACZ L78L08ACUTR L78L08ABD13TR L78L09ABZ L78L09ACUTR L78L10ACUTR L78L12ACZ L78L12ABZ L78L12ABUTR L78L12ACUTR L78L12ACD13TR L78L15ACZ L78L15ACUTR L78L18ACUTR L78L24ACUTR'.split()
  for n in [m[4:6]] for k in [m[8]] for p,o,vi,l,lk,d,q,r,dv,va in [L78L[n]]])
NEG = ['A negative regulator: input and output lie below ground. Every value here is a magnitude and `polarity` N carries the sign.']
L79L = {'05':(6,'4.75//5.25','7//20','150','1/13','60','6','41/49',30,6),'12':(7,'11.4//12.6','14.5//27','250','1/12.5','100','6.5','37/42',35,7),'08':(6,'7.6//8.4','10.5//23','175','1/12.5','80','6','37/45',30,7)}
L79LP = {'Z':('TO-92','GND IN OUT',None,200,None),'D':('SO-8','OUT IN IN NC GND IN IN NC',None,55,20),'U':('SOT-89','GND IN OUT','IN',115,15)}
fam(file='l79l',at='st',maker='STMicroelectronics',family='L79L',polarity='N',rev='DocID2511 Rev 19',summary='100 mA negative bipolar regulator, {out}, 1.7 V dropout',rows='',gaps={**L78LN,'cout_min_uF':'the tables are specified with 0.1 uF at the output and 0.33 uF at the input; the sheet states no minimum'},notes=NEG,
 parts=[dict(mpn=m,v=float(n),pins=L79LP[k][1],tab=L79LP[k][2],pkg=(L79LP[k][0],4,None,'through-hole package' if k=='Z' else 'the land pattern was not taken from the sheet'),
   rows=small(p,vi,l,lk,d,q,r,'1.7',o,L79LP[k][3],L79LP[k][4],L79LP[k][0],-40 if 'AB' in m else 0,at=5,svr=sv)+f'vin_abs_max_V|5|//{va}|1|DC input voltage')
  for m in 'L79L05ACZ L79L05ABUTR L79L05ACUTR L79L05ABD13TR L79L05ACD13TR L79L08ACD13TR L79L12ACZ-TR L79L12ACUTR L79L12ACD13TR'.split() for n in [m[4:6]] for k in [m[8]] for p,o,vi,l,lk,d,q,r,va,sv in [L79L[n]]])
L79 = {5:(6,7,'4.75/5/5.25','7//25','100','1/18','100','1.4','1.8'),8:(7,7,'7.6/8/8.4','10.5//25','160','1/14.5','160','1.1','1.5'),12:(8,9,'11.4/12/12.6','14.5//30','240','1/15.5','240','1.1','1.0'),15:(10,10,'14.3/15/15.7','17.5//30','300','1/12.5','300','1.1','0.7')}
fam(file='l79',at='st',maker='STMicroelectronics',family='L79',polarity='N',rev='DS0428 - Rev 24',pins='GND IN OUT',tab='IN',summary='1.5 A negative bipolar regulator with 1.1 to 1.4 V dropout, {out}',rows='',notes=NEG,
 parts=[dict(mpn=m,v=float(v),pkg=k,rows=f'''vin_V|{p}|{vi}|1|input range of the line regulation test, TJ 25 C
vin_abs_max_V|4|//35|1|DC input voltage
vout_V|{p}|{o}|1|5 mA to 1 A, 15 W or less, TJ 0 to 125 C
iout_max_A|{p}|//1.5|1|load regulation test range; the sheet gives no rated current and limits it by temperature
line_regulation_mV_V|{p}|//{l}|{lk}|500 mA, TJ 25 C|mV
load_regulation_mV_A|{p}|//{d}|1/1.495|5 mA to 1.5 A, TJ 25 C|mV
dropout@1|{q}|/{dv}/|1000|TJ 25 C, output 100 mV low|V
quiescent_uA|{p}|//3|1000|TJ 25 C; maximum, the sheet gives no typical value|mA
current_short_A|{q}|/{s}/|1|short circuit current
psrr@120|{q}|54/60/|1|10 V of ripple, 500 mA
tj_max_C|4|0//150|1|operating junction temperature of the C grade
theta_ja_K_W|4|/{ja}/|1|{k[0]}
theta_jc_K_W|4|/{jc}/|1|{k[0]}''') for v,(p,q,o,vi,l,lk,d,dv,s) in L79.items() for m,k,ja,jc in (
  (f'L79{v:02d}CV',('TO-220',4,None,'through-hole package'),50,5),
  *([(f'L79{v:02d}CD2T-TR',('D2PAK',4,None,'the land pattern was not taken from the sheet'),62.5,3)] if v in (5,12) else []))],
 gaps=dict(cout_min_uF='the tables are specified with 1 uF at the output and 2.2 uF at the input; the sheet asks for the input capacitor for stability and for that at the output when the regulator is far from the supply filter (p. 11 note)'))
fam(file='lm337',at='st',maker='STMicroelectronics',family='LM337',polarity='N',rev='DocID2167 Rev 5',pins='ADJ IN OUT',tab='IN',pkg=('TO-220',5,None,'through-hole package'),summary='1.5 A adjustable negative bipolar regulator, {out}',
 rows='''vin_minus_vout_V|6|3//40|1|range of the reference voltage test
iout_max_A|5|//1.5|1|output current in the absolute maximum table
current_short_A|6|1.5/2.2/|1|up to 15 V across the part; 0.15 A min and 0.4 A typ at 40 V
reference_V|6|1.2/1.25/1.3|1|3 to 40 V across the part, 10 mA to full load, over temperature
vout_V|6|1.25//|1|the reference; the sheet states no upper end
iout_min_mA|6|/2.5/10|1|up to 40 V across the part; 6 mA maximum up to 10 V
adjust_current_uA|6|/65/100|1|TJ 0 to 150 C
psrr@120|6|66/77/|1|output -10 V, 10 uF at ADJ; 60 dB without
cout_min_uF|10|1//|1|solid tantalum; or 10 uF of aluminium
tj_max_C|5|0//125|1|operating junction temperature
theta_ja_K_W|5|//70|1|TO-220
theta_jc_K_W|5|//3|1|TO-220''',notes=NEG,
 parts=[dict(mpn='LM337SP',equations=dict(output_setting=dict(expr='|V_OUT| = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 65 uA typ',loc='the relation of a floating regulator; values from p. 6 table 4',check='R1 120 ohm, R2 1000 ohm: 1.25*(1 + 8.333) + 0.065 = 11.73 V (computed)')))],
 gaps=dict(line_regulation_mV_V='0.04 %/V max at 25 C and 0.07 %/V over temperature (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='70 mV max up to 5 V and 1.5 % above, over temperature (p. 6), from 10 mA to an IO(max) the table does not define',
  quiescent_uA='an adjustable part has no ground pin; the minimum load is iout_min_mA and the ADJ current adjust_current_uA',dropout_mV='the sheet has a figure of it and no table; the reference is specified from 3 V across the part',dropout_at_A='as dropout_mV',vin_V='the part floats: its limit is vin_minus_vout_V'))
L78M = {5:(7,'4.75/5/5.25','7//25','1/18','100','62','300',35),6:(8,'5.7/6/6.3','8//25','1/17','120','59','270',35),8:(9,'7.6/8/8.4','10.5//25','1/14.5','160','56','250',35),9:(10,'8.55/9/9.45','11.5//25','1/13.5','180','56','250',35),
  12:(12,'11.4/12/12.6','14.5//30','1/15.5','240','55','240',35),15:(13,'14.25/15/15.75','17.5//30','1/12.5','300','54','240',35),24:(14,'22.8/24/25.2','27//38','1/11','480','50','240',40)}
fam(file='l78m',at='st',maker='STMicroelectronics',family='L78M',rev='DS0425 - Rev 24',pins='IN GND OUT',tab='GND',summary='500 mA bipolar regulator with 2 V dropout, {out}',rows='',
 parts=[dict(mpn=m,v=float(v),pkg=k,rows=f'''vin_V|{p}|{vi}|1|input range of the line regulation test, 200 mA
vin_abs_max_V|5|//{va}|1|DC input voltage
vout_V|{p}|{o}|1|5 to 350 mA, TJ 25 C
iout_max_A|{p}|//500|0.001|load regulation test range; the sheet gives no rated current and limits it by temperature
line_regulation_mV_V|{p}|//100|{lk}|200 mA|mV
load_regulation_mV_A|{p}|//{d}|1/.495|5 to 500 mA, TJ 25 C|mV
dropout@0.35|{p}|/2/|1000|the current is the general test current of the table|V
quiescent_uA|{p}|//6|1000|maximum, the sheet gives no typical value|mA
current_short_A|{p}|/{s}/|0.001|output shorted, VIN 35 V
psrr@120|{p}|{r}//|1|300 mA
tj_max_C|5|0//150|1|operating junction temperature of the C grade
theta_ja_K_W|5|/{ja}/|1|{k[0]}
theta_jc_K_W|5|/{jc}/|1|{k[0]}''') for v,(p,o,vi,lk,d,r,s,va) in L78M.items() for m,k,ja,jc in (
  *([(f'L78M{v:02d}CV',('TO-220',5,None,'through-hole package'),50,5)] if v!=6 else []),(f'L78M{v:02d}CDT-TR',('DPAK',5,None,'the land pattern was not taken from the sheet'),100,8))],
 gaps=dict(cout_min_uF='no output capacitor is needed for stability (p. 18 note); the tables are specified with 0.1 uF at the output and 0.33 uF at the input'))

# LD1117: the packages and the C grade that C86781 above does not carry
LDC = {1.8:(16,'1.73//1.87','/1/30','1/4.7','/1/30'),2.5:(17,'2.4//2.6','/1/30','1/6.1','/1/30'),3.3:(18,'3.16//3.44','/1/30','1/10.25','/1/30'),5.0:(19,'4.8//5.2','/1/50','1/8.5','/1/50')}
LDPK = {'S':('SOT-223',110,15),'DT':('DPAK',100,8),'V':('TO-220',50,5)}
def ld1117(m,v,c):
    k = 'V' if m[6]=='V' else 'DT' if m[6]=='D' else 'S'
    n,ja,jc = LDPK[k]
    p,o,l,lk,d = LDC[v] if c else LD[v][:4]+(LD[v][5],)
    r = LDROWS.format(p=p)
    if c:
        r = r.replace('/1/1.1|1000|TJ 0 to 125 C','/1/1.1|1000|typ TJ 0 to 125 C, max -40 to 125 C').replace('/1.05/1.15|1000|TJ 0','/1.05/1.2|1000|max TJ -40').replace('/1.10/1.2|1000|TJ 0','/1.10/1.3|1000|max TJ -40')
    t = 'TJ -40 to 125 C' if c else 'TJ 0 to 125 C'
    return dict(mpn=m,v=v,pkg=(n,7,None,'through-hole package' if k=='V' else 'the land pattern was not taken from the sheet'),rows=r+f'''vout_V|{p}|{o}|1|0 to 800 mA, {t}
line_regulation_mV_V|{p}|{l}|{lk}|over the specified input span, {t}|mV
load_regulation_mV_A|{p}|{d}|1/.8|0 to 800 mA, {t}|mV
quiescent_uA|{p}|/5/10|1000|{t}
tj_max_C|7|{-40 if c else 0}//125|1|operating junction temperature
theta_ja_K_W|7|/{ja}/|1|{n}
theta_jc_K_W|7|/{jc}/|1|{n}''')
fam(file='ld1117',at='st',maker='STMicroelectronics',family='LD1117',rev='DocID2572 Rev 38',pins='GND OUT IN',tab='OUT',summary='800 mA bipolar low-dropout regulator, 1.1 V dropout, {out}, 15 V input',
 rows='''vin_abs_max_V|7|//15|1|DC input voltage; 18 V with less than 20 mA at the output
cout_min_uF|1|10//|1|needed for stability''',
 parts=[ld1117(m,int(re.search(r'\d\d(?=C|T|$)',m[7:])[0])/10,'C' in m[7:]) for m in 'LD1117DT18TR LD1117V18 LD1117DT25TR LD1117DT33TR LD1117V33 LD1117DT50TR LD1117V50 LD1117S18CTR LD1117DT18CTR LD1117S25CTR LD1117DT25CTR LD1117S33CTR LD1117DT33CTR LD1117V33C LD1117S50CTR LD1117DT50CTR LD1117V50C'.split()])

BIAS_NOTES = ['IN carries the load current; BIAS supplies the error amplifier and must be 2.7 V or V_OUT plus the bias dropout, whichever is higher. The dropout here is IN to OUT with enough bias; quiescent_uA is drawn from BIAS.',
 'The maker ships two chips under this number (the reel label tells which; M3 in the order code is the new one). Typical values are of the new chip; limits are the wider of the two unless the condition names the chip.']
fam(file='tps74401',maker=TI,family='TPS744',pins='OUT NC NC NC IN IN IN IN PG BIAS EN GND NC NC SS FB NC OUT OUT OUT GND',
 summary='3 A low-dropout regulator with separate bias supply, programmable soft start, enable and power good, {out} 0.8-3.6 V, 1.1-5.5 V input',notes=BIAS_NOTES,
 rows='''vin_V|1|1.1//5.5|1|input; at least VOUT plus dropout
vbias_V|4|2.7//5.5|1|BIAS; note 2, at least VOUT plus the bias dropout
vin_abs_max_V|4|-0.3//6|1|VIN, VBIAS, EN, PG, SS, FB
vout_V|4|0.8//3.6|1|recommended operating conditions
reference_V|5|0.796/0.8/0.804|1|FB, 25 C; output within 1 % over line, load and temperature
iout_max_A|4|0//3|1|recommended operating conditions
line_regulation_mV_V|5|/0.001/0.05|8|new chip, at an output of 0.8 V|%/V
load_regulation_mV_A|5|/0.09/|8|50 mA to 3 A, new chip, at an output of 0.8 V|%/A
dropout@3|6|/120/200|1|IN to OUT, VBIAS 1.62 V above VOUT, new chip; legacy chip 115 typ, 195 max
bias_dropout_V|6|//1.62|1|3 A, IN and BIAS together; 1.35 max at 1 A, 1.27 at 0.5 A, 1.16 at 0.1 A
quiescent_uA|6|/2/4|1000|into BIAS, 0 to 3 A
shutdown_uA|6|/1/100|1|EN at 0.4 V or less
current_limit_A|6|3.8//6|1|output at 80 %; new chip 3.9 to 5.5
psrr@1000|6|/60/|1|IN to OUT, 1.5 A, VIN 1.8 V, VOUT 1.5 V, new chip; 73 for the legacy chip
psrr@800000|6|/30/|1|as above
soft_start_current_uA|7|300/530/800|0.001|out of SS, new chip; 730 nA typ, 500 to 1000 for the legacy chip
cout_min_uF|4|2.2//|1|new chip; the legacy chip needs none
en_high_V|7|1.1//|1|enabled
en_low_V|7|//0.4|1|disabled
tsd_C|7|/165/|1|new chip; 155 for the legacy chip
tj_max_C|4|-40//125|1|recommended operating conditions''',
 parts=[dict(mpn='TPS74401RGWR',pkg='RGW',lib='SBVM619',equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.8 V, R2 at most 4.99 kohm',loc='p. 23 table 7-1',check='R1 3.57 kohm, R2 1.15 kohm: 0.8*(1 + 3.57/1.15) = 3.28 V (computed); the table has them for 3.3 V')),rows='theta_ja_K_W|5|/34.7/|1|RGW, new chip; 35.4 for the legacy chip\ntheta_jc_K_W|5|/3.6/|1|RGW, case bottom, new chip; 31 at the top'),
  dict(mpn='TPS74401RGRR',pkg='RGR',lib='SBVM619',equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.8 V, R2 at most 4.99 kohm',loc='p. 23 table 7-1',check='R1 3.57 kohm, R2 1.15 kohm: 0.8*(1 + 3.57/1.15) = 3.28 V (computed); the table has them for 3.3 V')),rows='theta_ja_K_W|5|/39.1/|1|RGR\ntheta_jc_K_W|5|/2.0/|1|RGR, case bottom; 29.3 at the top')])
fam(file='tps74801',maker=TI,family='TPS748',pins='OUT NC NC NC IN IN IN IN PG BIAS EN GND NC NC SS FB NC OUT OUT OUT GND',
 summary='1.5 A low-dropout regulator with separate bias supply, programmable soft start, enable and power good, {out} 0.8-3.3 V, 0.8-5.5 V input',notes=BIAS_NOTES,
 rows='''vin_V|1|0.8//5.5|1|input; at least VOUT plus dropout
vbias_V|4|2.7//5.5|1|BIAS; note 2, at least VOUT plus the bias dropout
vin_abs_max_V|4|-0.3//6|1|VIN, VBIAS, EN, PG, SS, FB
vout_V|4|0.8//3.3|1|recommended operating conditions
reference_V|6|0.796/0.8/0.804|1|FB, 25 C; output within 1 % (new chip), 2 % (legacy chip) over line, load and temperature
iout_max_A|4|0//1.5|1|recommended operating conditions
line_regulation_mV_V|6|/0.001/|8|new chip, at an output of 0.8 V; 0.03 %/V for the legacy chip|%/V
load_regulation_mV_A|6|/0.09/|8|50 mA to 1.5 A, at an output of 0.8 V|%/A
dropout@1.5|6|/50/165|1|IN to OUT, VBIAS 3.25 V above VOUT; new chip 100 max, legacy chip 60 typ
bias_dropout_V|6|/1.31/1.6|1|1.5 A, IN and BIAS together; 1.43 max for the new chip
quiescent_uA|6|/1/2|1000|into BIAS; 1.2 mA max for the new chip
shutdown_uA|6|/0.85/50|1|EN at 0.4 V or less; 2.75 max for the new chip
current_limit_A|6|2//5.5|1|output at 80 %
psrr@1000|6|/60/|1|IN to OUT, 1.5 A, VIN 1.8 V, VOUT 1.5 V
psrr@300000|6|/30/|1|as above
soft_start_current_uA|6|/530/|0.001|out of SS, new chip; 440 nA for the legacy chip
cout_min_uF|4|2.2//|1|recommended operating conditions
en_high_V|6|1.1//|1|enabled
en_low_V|6|//0.4|1|disabled
tsd_C|7|/165/|1|temperature rising
tj_max_C|4|-40//125|1|recommended operating conditions''',
 parts=[dict(mpn='TPS74801DRCR',pkg='DRC',pins='IN IN PG BIAS EN GND SS FB OUT OUT GND',lib='SBVM633',equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.8 V, R2 at most 4.99 kohm',loc='p. 23 table 7-1',check='R1 3.57 kohm, R2 1.15 kohm: 0.8*(1 + 3.57/1.15) = 3.28 V (computed); the table has them for 3.3 V')),rows='theta_ja_K_W|5|/47.2/|1|DRC, new chip; 44.2 for the legacy chip\ntheta_jc_K_W|5|/3.3/|1|DRC, case bottom, new chip; 63.7 at the top'),
  dict(mpn='TPS74801RGWR',pkg='RGW',lib='SBVM633',equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.8 V, R2 at most 4.99 kohm',loc='p. 23 table 7-1',check='R1 3.57 kohm, R2 1.15 kohm: 0.8*(1 + 3.57/1.15) = 3.28 V (computed); the table has them for 3.3 V')),rows='theta_ja_K_W|5|/34.7/|1|RGW, new chip; 35.6 for the legacy chip\ntheta_jc_K_W|5|/3.6/|1|RGW, case bottom, new chip; 31.0 at the top')])


E64 = lambda sign,r1,r2,v:dict(output_setting=dict(expr=f'V_OUT = {sign}1.22 V*(1 + R2/R1) {"-" if sign else "+"} 30 nA*R2, R1 from ADJ to ground, R2 from OUT to ADJ, R1 at most 250 kohm',loc='adjustable operation',check=f'R1 {r1} kohm, R2 {r2} kohm: {sign}{v} V (computed)'))
A61 = '''vout_V|1|1.22//20|1|adjustable range
reference_V|4|1.170/1.220/1.260|1|ADJ pin, over temperature, 1 to 100 mA
line_regulation_mV_V|4|/1/10|1/18|at an output of 1.22 V, VIN 2 to 20 V, 1 mA|mV
load_regulation_mV_A|5|/1/50|1/.099|at an output of 1.22 V, 1 to 100 mA; max over temperature|mV
adjust_current_uA|6|/30/100|0.001|out of ADJ'''
f61 = next(f for f in F if f['file']=='C399563')
f61['parts'] += [dict(mpn=f'LT1761ES5-{n}#PBF',pins=p,rows=A61,equations=E64('',100,170,3.3)) for n,p in (('BYP','IN GND BYP ADJ OUT'),('SD','IN GND SHDN ADJ OUT'))]
A64 = '''vin_V|3|2.8//20|1|magnitude, range of the output tests
vout_V|1|1.22//20|1|magnitude, adjustable range
reference_V|3|1.184/1.22/1.256|1|ADJ pin, magnitude, over temperature, 1 to 200 mA
line_regulation_mV_V|3|/1/12|1/17.2|at an output of -1.22 V, VIN -2.8 to -20 V, 1 mA|mV
load_regulation_mV_A|3|/2/15|1/.199|at an output of -1.22 V, 1 to 200 mA; max over temperature|mV
adjust_current_uA|4|/30/100|0.001|ADJ'''
D99 = dict(output_setting=dict(expr='V_OUT = V_REF*(R1 + R2)/R2, R1 from OUT to FB, R2 from FB to ground, V_REF 1.193 V',loc='adjustable version, application section',check='R1 100 kohm, R2 56.2 kohm: 1.193*156.2/56.2 = 3.32 V (computed)'))
L99 = {'01':320,'12':321,'13':322,'15':323,'18':324,'185':183,'195':220,'25':328,'27':330,'28':332,'285':333,'30':334,'315':335,'33':101,'42':337}
V99 = {'185':1.85,'195':1.95,'285':2.85,'315':3.15}
def tps799(code,pkg):
    v = None if code=='01' else V99.get(code) or int(code)/10
    drv = pkg=='DRV'
    rows = f'theta_ja_K_W|4|/{74.2 if drv else 225.3}/|1|{pkg}\ntheta_jc_K_W|4|/{58.8 if drv else 39.3}/|1|{pkg}, case top'+('; 7.2 at the pad' if drv else '')
    if v is None: rows += '\nreference_V|5|1.169/1.193/1.217|1|FB\nvout_V|5|1.193//|1|adjustable from VFB to 6.5 V less the dropout'
    else: rows += '\nvout_V|5|±2%|1|VIN from VOUT + 0.3 V to 6.5 V, 0.5 to 200 mA, TJ -40 to 125 C; 1 % at 25 C\nline_regulation_mV_V|5|/0.02/|10*V|VIN from VOUT + 0.3 V to 6.5 V|%/V\nload_regulation_mV_A|5|/0.002/|10000*V|0.5 to 200 mA|%/mA'
    gaps = {}
    if v is None: gaps = dict(line_regulation_mV_V='0.02 % per V typ (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.002 % per mA typ (p. 5): in mV/A it depends on the output that is set')
    if v and v<2.8: gaps['dropout_mV'] = 'not measured below 2.8 V out, where the 2.7 V minimum input decides (p. 5, note 1)'
    else: rows += '\ndropout@0.2|5|'+('/90/160|1|VIN = VOUT - 0.1 V' if v and v>3.3 else '/100/175|1|VIN = VOUT - 0.1 V'+('; 90 typ, 160 max from 3.3 V out' if v is None or v==3.3 else ''))
    fb = 'FB' if v is None else 'NR'
    return dict(mpn=f'TPS799{code}{pkg}R',v=v,pkg='DRV' if drv else 'DDC5',pins=f'OUT {fb} GND EN NC IN' if drv else f'IN GND EN {fb} OUT',rows=rows,gaps=gaps,locked=[f'SBVM{L99[code]}'],**(dict(equations=D99) if v is None else {}))
fam(file='tps799',maker=TI,family='TPS799',
 summary='200 mA low-noise low-dropout regulator with enable, {out}, 2.7-6.5 V input, 40 uA quiescent current',
 rows='''vin_V|4|2.7//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7.0|1|IN
iout_max_A|4|0.5//200|0.001|recommended operating conditions; 0.5 mA is the least load of the tolerance
quiescent_uA|5|/40/60|1|0.5 to 200 mA
shutdown_uA|5|/0.15/1|1|EN at or below 0.4 V
current_limit_A|5|220/400/600|0.001|output at 90 %
psrr@100|5|/70/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, CNR 10 nF
psrr@1000|5|/66/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, CNR 10 nF
psrr@10000|5|/51/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, CNR 10 nF
psrr@100000|5|/38/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, CNR 10 nF
tj_max_C|4|-40//125|1|recommended operating conditions
en_high_V|5|1.2//|1|enabled
en_low_V|5|0//0.4|1|disabled
uvlo_rising_V|5|1.90/2.20/2.65|1|VIN rising
thermal_shutdown_C|5|/165/|1|temperature rising
cout_min_uF|14|2.2//|1|ceramic, 2.2 uF or greater; the pin table on p. 3 asks for a total of 2.0 uF
cout_esr_mohm|14|//1.0|1000|less than, for stability|ohm''',
 parts=[tps799(c,p) for p,cs in (('DDC','12 13 15 18 185 25 27 28 285 30 315 33 42 01'),('DRV','12 18 195 27 28 285 33 01')) for c in cs.split()])

fam(file='C461512',maker='Analog Devices (Linear Technology)',family='LT1964',rev='1964fb',polarity='N',pkg=('SOT-23-5 (S5)',2,None,'the land pattern was not taken from the sheet'),
 summary='200 mA micropower low-noise negative low-dropout regulator, {out}, input to -20 V, 30 uA quiescent current',
 rows='''vin_abs_max_V|2|//20|1|magnitude, IN pin
iout_max_A|3|//200|0.001|range of the load regulation
dropout@0.001|3|/0.1/0.19|1000|typ 25 C, max over temperature|V
dropout@0.01|3|/0.15/0.25|1000|typ 25 C, max over temperature|V
dropout@0.1|3|/0.26/0.39|1000|typ 25 C, max over temperature|V
dropout@0.2|3|/0.34/0.49|1000|typ 25 C, max over temperature|V
ground@0|3|/30/70|1|VIN at the nominal output voltage
ground@0.001|3|/85/180|1|VIN at the nominal output voltage
ground@0.01|3|/300/600|1|VIN at the nominal output voltage
ground@0.1|3|/1.3/3|1000|VIN at the nominal output voltage|mA
ground@0.2|3|/2.5/6|1000|VIN at the nominal output voltage|mA
psrr@120|4|46/54/|1|200 mA, 1.5 V across the regulator
current_short_A|4|/350/|0.001|VIN -6 V, output at ground
current_limit_A|4|220//|0.001|output 0.1 V low, 1.5 V across the regulator
tj_max_C|2|-40//125|1|operating junction temperature, E and I grade
theta_ja_K_W|2|125//250|1|depending on the board
cout_min_uF|12|1//|1|
cout_esr_mohm|12|//3|1000|at the 1 uF minimum|ohm''',
 notes=['SHDN of the -SD and -5 versions works with either sign: on above 2.1 V or below -2.8 V, off within 0.25 V of ground. The -BYP version is always on.'],
 parts=[dict(mpn='LT1964ES5-SD#PBF',pins='GND IN SHDN ADJ OUT',rows=A64,equations=E64('-',100,170,3.3)),dict(mpn='LT1964ES5-BYP#PBF',pins='GND IN BYP ADJ OUT',rows=A64,equations=E64('-',100,170,3.3)),
  dict(mpn='LT1964ES5-5#PBF',v=5.,pins='GND IN BYP SHDN OUT',rows='''vin_V|3|6//20|1|magnitude, range of the output tests
vout_V|3|4.850/5/5.150|1|magnitude, over temperature, 1 to 200 mA
line_regulation_mV_V|3|/15/50|1/14.5|VIN -5.5 to -20 V, 1 mA|mV
load_regulation_mV_A|3|/15/50|1/.199|1 to 200 mA; max over temperature|mV''')])


# round 2: more makers and series
FACES = True                       # from here on the resistance to the case says to which face; see faces()
eyes = lambda kind,page,title,cond,points,x,y,**k:dict(kind=kind,page=page,title=title,cond=cond,points=[tuple(map(float,q.split(':'))) for q in points.split()],axes=(x,y),**k)
HZ = lambda a,b,top=100:((('log',a,b)),('linear',0,top))
TSOP5 = ('SOT-23-5 (TSOP-5, case 483)',17,dual(5,2.4,.95,1.0,.7,left=3),'')
NOLAND = 'the sheet has no land pattern'
BYEYE = 'read by eye from the figure, about 2 dB'

fam(file='C118233',maker='Seaward Electronics',family='SE5218',rev='4/19/2016',pins='VIN GND EN NC VOUT',pkg=('SOT-23-5',7,None,NOLAND),body='2.80/3.05 1.50/1.75 0.90/1.30',
 summary='500 mA CMOS low-dropout regulator with enable, {out}, up to 5.5 V input, 65 uA quiescent current',
 rows='''vin_V|2|2.8//5.5|1|operating input voltage
vin_abs_max_V|2|//6|1|input voltage
tj_max_C|2|0//125|1|operating junction temperature range
theta_ja_K_W|2|/230/|1|SOT-23-5L
line_regulation_mV_V|3|/1.0/|10*V|10 mA, 25 C|%/V
iout_max_A|3|//500|0.001|range of the load regulation
load_regulation_mV_A|3|/1.5/|10*V/.49|10 to 500 mA|%
dropout@0.01|3|/15/|1|25 C
dropout@0.15|3|/175/|1|25 C
dropout@0.25|3|/320/|1|25 C
dropout@0.4|3|/600/|1|25 C
ground@0|3|/65/|1|25 C
psrr@120|3|/59/|1|25 C
en_high_V|3|1.6//|1|enabled
en_low_V|3|//0.4|1|disabled
current_limit_A|3|/800/|0.001|25 C
cout_min_uF|6|1//|1|minimum for stability''',
 figures=[eyes('psrr',5,'PSRR (VOUT = 3.3 V)','VOUT 3.3 V, VIN 5 V, 1 Vpp','100:56.5 1000:56 3000:54 5000:52 10000:48',('log',100,10000),('linear',0,70),uncertainty=BYEYE),
  eyes('ground',5,'IQ vs IOUT','VIN 5 V, VOUT 3.3 V','0.01:67 0.1:73 0.2:79 0.3:87 0.35:91 0.4:96 0.5:105',('linear',0,.5),('linear',0,160),uncertainty='read by eye from the figure, about 2 uA')],
 parts=[dict(mpn=f'SE5218{s}LG-LF',v=v,rows=f'vout_V|3|{o}|1|10 mA, 25 C') for s,v,o in
        (('A',3.3,'3.234/3.3/3.366'),('B',2.8,'2.744/2.8/2.856'),('C',2.5,'2.450/2.5/2.550'),('D',1.8,'1.764/1.8/1.836'),('F',3.0,'2.940/3.0/3.060'))],
 notes=['The sheet is marked preliminary.'],gaps=dict(cout_esr_mohm='the sheet asks for 1 uF or more and states no limit for the resistance'))

fam(file='ncp115',pad='GND',at='onsemi',maker='onsemi',family='NCP115',rev='June, 2024 - Rev. 6',pins=SOT25,pkg=TSOP5,drawn='3.000 1.500 1.000',
 summary='300 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.7-5.5 V input, 50 uA quiescent current',
 rows='''vin_V|3|1.7//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
iout_max_A|3|//300|0.001|range of the load regulation
line_regulation_mV_V|3|/0.01/0.1|10*V|VIN from VOUT + 0.5 V to 5.5 V|%/V
load_regulation_mV_A|3|/28/45|1/.299|TSOP-5, 1 to 300 mA|mV
current_limit_A|3|300/600/|0.001|output at 90 %
quiescent_uA|3|/50/95|1|no load
psrr@1000|3|/70/|1|VIN 3.8 V, VOUT 3.5 V, 10 mA
tj_max_C|3|-40//85|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/162/|1|TSOP-5, 645 mm2 of 1 oz copper
cout_min_uF|2|1//|1|minimum value for stability
cout_esr_mohm|12|//1.8|1000|no minimum is required|ohm
en_high_V|3|0.9//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 figures=[at('esr_max',6,5,(299.96,100.04),(299.96,1.8005),'VOUT and input of the figure, 1 uF; no minimum is required','Figure 20 maximum COUT ESR vs. load current')],
 parts=[dict(mpn=f'NCP115ASN{k}T{t}G',v=v,rows=f'vout_V|3|{o}|1|TJ -40 to 85 C'+(f'\ndropout@0.3|3|{d}|1|TSOP-5, output 100 mV low' if d else ''),
   gaps=dict(dropout_vs_current='the figures on p. 5 are of the XDFN4 package, whose dropout is lower; the table gives one load current',**({} if d else {'dropout_mV':'the table gives no row for this output'})),figures=fg)
  for k,t,v,o,d,fg in (('180',1,1.8,'±40mV','/445/580',[eyes('psrr',8,'Figure 25','VOUT 1.8 V, VIN 2.8 V, 10 mA, 1 uF, no input capacitor','100:85 1000:74 4000:69 10000:62 100000:40 500000:25 700000:27 1000000:33 2000000:50 2700000:57 5000000:47 10000000:45',*HZ(100,1e7),uncertainty=BYEYE)]),
   ('280',2,2.8,'±2%','/270/340',[eyes('psrr',8,'Figure 26','VOUT 2.8 V, VIN 3.8 V, 10 mA, 1 uF, no input capacitor','100:79 1000:76 4000:69 10000:61 100000:40 500000:24 700000:26 1000000:33 2000000:50 2700000:60 5000000:48 10000000:44',*HZ(100,1e7),uncertainty=BYEYE)]),
   ('330',2,3.3,'±2%','/235/280',[eyes('psrr',8,'Figure 27','VOUT 3.3 V, VIN 4.3 V, 10 mA, 1 uF, no input capacitor','100:76 1000:75 4000:69 10000:61 100000:40 300000:28 500000:23 700000:24 1000000:31 2000000:47 2800000:59.5 5000000:49 10000000:44',*HZ(100,1e7),uncertainty=BYEYE)]),
   ('250',2,2.5,'±2%','',[]))])

fam(file='ncp186',pad='GND',open='the sheet recommends the exposed pad to GND and accepts it open (p. 2)',at='onsemi',maker='onsemi',family='NCP186',rev='September, 2022 - Rev. 7',pins='OUT OUT NC FB/ADJ GND EN IN IN EP',pkg=('DFN-8 (XDFN8 1.6 x 1.2 mm, case 711AS)',14,dual(8,1.05,.4,.35,.26,pad=(.44,1.44)),'1.44 0.35 1.40 0.44 0.40 0.26'),
 body='1.600 1.200 0.375',summary='1 A CMOS low-dropout regulator with enable and output discharge, {out}, 1.8-5.5 V input, 90 uA quiescent current',
 rows='''vin_V|3|1.8//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6.0|1|IN
vout_V|3|-2.0%,+1.0%|1|0 to 1 A, VIN from VOUT + 0.5 V to 5.5 V, TJ -40 to 125 C
iout_max_A|3|//1|1|range of the output accuracy
line_regulation_mV_V|3|/0.002/0.1|10*V|VIN from VOUT + 0.5 V to 5.0 V|%/V
load_regulation_mV_A|3|/0.7/5.0|1/.999|1 to 1000 mA|mV
current_limit_A|3|1100/1400/|0.001|output at 90 %
quiescent_uA|3|/90/140|1|no load
psrr@1000|3|/75/|1|VIN VOUT + 1 V, 30 mA
theta_ja_K_W|2|/111/|1|XDFN8
tj_max_C|3|-40//125|1|range of the guaranteed limits; 150 C is the absolute maximum
cout_min_uF|10|1//|1|minimum value given for stability
cout_esr_mohm|10|//0.5|1000|no minimum is required|ohm
en_high_V|3|1.0//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 parts=[dict(mpn=f'NCP186AMX{k}TAG',v=v,rows=f'dropout@1|3|{d}|1|XDFN8, output 100 mV low',figures=fg) for k,v,d,fg in (
  ('180',1.8,'/175/285',[at('ground',5,4,(1000.1,450.02),(999.84,386.46),'VOUT 1.8 V, 25 C','Figure 13 ground current vs. output current'),at('dropout',5,0,(1000.042,285.086),(1000,188.49),'VOUT 1.8 V, XDFN8, 25 C','Figure 9 dropout voltage vs. output current'),
     eyes('psrr',7,'Figure 22','VOUT 1.8 V, VIN 2.8 V, 1 uF','10:74 60:76 100:78 200:81 500:82 1000:80 3000:73 5000:69 10000:66 20000:64 40000:57 100000:43 200000:34 370000:30 600000:32 800000:37 1500000:31 2500000:40 3800000:52 6000000:44 10000000:35',*HZ(10,1e7,90),uncertainty=BYEYE)]),
  ('250',2.5,'/120/190',[]),('280',2.8,'/110/170',[]),
  ('330',3.3,'/95/145',[at('dropout',5,2,(1000.0949,145.0702),(1000.1,103.02),'VOUT 3.3 V, XDFN8, 25 C','Figure 11 dropout voltage vs. output current'),
     eyes('psrr',7,'Figure 22','VOUT 3.3 V, VIN 4.3 V, 1 uF','10:78 30:83 100:86 200:89 400:85 1000:82 3000:73 5000:69 10000:66 20000:63.5 40000:57 100000:43 200000:34 370000:30 600000:32 800000:37 1500000:31 2500000:40 3800000:52 6000000:44 10000000:35',*HZ(10,1e7,90),uncertainty=BYEYE)]))],
 gaps=dict(ground_current_vs_current='Figure 13 is of the 1.8 V version',psrr_vs_frequency='Figure 22 is of the 1.8 and 3.3 V versions',dropout_vs_current='Figures 9 and 11 are of the 1.8 and 3.3 V versions'))


LM317SET = dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 7 basic circuit operation',check='R1 240 ohm, R2 390 ohm: 1.25*(1 + 1.625) + 0.0195 = 3.30 V (computed)'))
D2PAK3 = lambda page:('TO-263-3 (D2PAK-3, case 936-03)',page,[['1',-6.326,-2.54,3.504,1.016],['3',-6.326,2.54,3.504,1.016],['TAB',3.888,0,8.38,10.49]],'')
TO92 = lambda page:('TO-92 (case 29-10)',page,None,'through-hole package')
fam(file='lm317',at='onsemi',maker='onsemi',family='LM317',rev='September, 2026 - Rev. 18',pins='ADJ OUT IN',tab='OUT',
 summary='1.5 A bipolar regulator, {out} 1.2-37 V, 3-40 V from input to output',
 rows='''vin_minus_vout_V|2|3.0//40|1|range over which the reference voltage is specified
vout_V|1|1.2//37|1|adjustment range
reference_V|2|1.2/1.25/1.3|1|between OUT and ADJ, 10 mA to 1.5 A, over the operating temperature range
iout_min_mA|2|/3.5/10|1|VIN - VOUT 40 V, minimum load for regulation
iout_max_A|2|1.5/2.2/|1|VIN - VOUT up to 15 V, T package; 0.4 A typ at 40 V
adjust_current_uA|2|/50/100|1|over the operating temperature range
psrr@120|2|/65/|1|VOUT 10 V, no capacitor at ADJ; 80 dB typ with 10 uF
theta_jc_K_W|2|/5.0/|1|junction to case''',
 figures=[eyes('psrr',6,'Figure 15 ripple rejection versus frequency','VOUT 10 V, VIN 15 V, 500 mA, 25 C, without capacitor at ADJ','10:51 100:67 200:67 400:65 1000:60 10000:50 20000:46 40000:39 100000:24 300000:17 1000000:11',*HZ(10,1e7),uncertainty=BYEYE),
  eyes('dropout',5,'Figure 10 dropout voltage','25 C, output 100 mV low; one point from each of the five curves over temperature','0.02:1540 0.2:1698 0.5:1800 1.0:2019 1.5:2230',('linear',0,1.5),('linear',0,3000),uncertainty='vector figure, about 20 mV; 40 mV for the 20 mA curve')],
 parts=[dict(mpn=m,pkg=pk,equations=LM317SET,rows=f'tj_max_C|2|{lo}//125|1|LM317{"B" if lo else ""}, note 1\ntheta_ja_K_W|2|/{ja}/|1|junction to ambient',**({'body':'9.804/10.236 9.042/9.347 4.318/4.572'} if 'D2' in m else {'body':'9.66/10.28 14.48/15.75 4.07/4.82'}))
  for m,lo,ja,pk in (('LM317D2TR4G',0,70,D2PAK3(13)),('LM317BD2TR4G',-40,70,D2PAK3(13)),('LM317TG',0,65,('TO-220-3 (case 221AB)',12,None,'through-hole package')),('LM317BTG',-40,65,('TO-220-3 (case 221AB)',12,None,'through-hole package')))],
 gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',
  dropout_mV='the table gives no dropout; dropout_vs_current is read from Figure 10',current_limit_A='iout_max_A holds the current at which the part limits, 2.2 A typ',
  line_regulation_mV_V='0.07 %/V max (p. 2): in mV/V it depends on the output that is set',
  load_regulation_mV_A='1.5 % max from 10 mA to 1.5 A (p. 2): in mV/A it depends on the output that is set',quiescent_uA=LMQ,ground_current_vs_current=LMQ,
  cout_min_uF='no output capacitor is needed for stability (p. 1 note)',cout_esr_mohm='no output capacitor is needed for stability (p. 1 note)'))

fam(file='ncp785a',at='onsemi',maker='onsemi',family='NCP785A',rev='March, 2023 - Rev. 3',pins='VIN GND VOUT',tab='GND',pkg=('SOT-89 (case 528AG)',10,None,'the middle land of the drawing is not a rectangle'),body='4.40/4.60 2.40/2.60 1.40/1.60',
 summary='10 mA linear regulator for inputs up to 450 V DC, {out}',
 rows='''vin_abs_max_V|2|-0.3//700|1|VIN; peak 650 V for 1 ms, non repeated for 1 s
iout_max_A|1|//10|0.001|guaranteed output current
psrr@1000|3|/70/|1|VIN 340 V with 1 Vpp, 100 uA
tj_max_C|3|-40//85|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|2|/79/|1|SOT-89
cout_min_uF|9|22//|1|minimum decoupling value
cout_esr_mohm|9|//0.5|1000|can be used safely from a few mohm|ohm''',
 parts=[dict(mpn=f'NCP785AH{k}T1G',v=v,rows=f'vin_V|{p}|{a}//450|1|DC input\nvout_V|{p}|{o}|1|100 uA, TJ -40 to 85 C\nload_regulation_mV_A|{p}|/{ld}/1.0|10*V/.0099|100 uA to 10 mA|%\nground@0|{p}|/{q}|1|no load\nground@0.01|{p}|//{g}|1|up to 10 mA'+(f'\nline_regulation_mV_V|{p}|/0.2/0.5|10*V/{450-a}|{a} to 450 V, 100 uA|%' if v<6 else ''),
   gaps={} if v<6 else dict(line_regulation_mV_V='0.1 typ and 0.5 max are printed in %/V, which over the 390 V range is no regulation at all; the 3.3 and 5 V tables have the same limits in %'))
  for k,v,p,a,o,ld,q,g in (('33',3.3,3,25,'3.135/3.3/3.465','0.6','7.5/14',15),('50',5.0,3,50,'4.75/5.0/5.25','0.62','16/21',23),('120',12.0,4,55,'11.4/12/12.6','0.66','17/22',25),('150',15.0,4,60,'14.25/15/15.75','0.66','18/22',25))],
 gaps=dict(dropout_mV='the sheet gives no dropout; vin_V has the least input of each version',dropout_vs_current='the sheet gives no dropout; vin_V has the least input of each version',current_limit_A='the sheet gives only a maximum output current of 10.5 mA (p. 3 and 4)',
  ground_current_vs_current='a maximum up to 10 mA is given; the figures are at no load'))

fam(file='lp2950',at='onsemi',maker='onsemi',family='LP2950',rev='February, 2023 - Rev. 35',
 summary='100 mA bipolar low-dropout regulator, {out}, up to 30 V input, 93 uA quiescent current',
 rows='''vin_abs_max_V|3|//30|1|input voltage
iout_max_A|4|//100|0.001|range of the output voltage specification
dropout@0.0001|5|/30/80|1|25 C
dropout@0.1|5|/350/450|1|25 C
ground@0.0001|5|/93/120|1|25 C
ground@0.1|5|/4.0/12|1000|25 C|mA
current_short_A|5|/220/300|0.001|output shorted to ground
ambient_max_C|3|-40//125|1|operating ambient temperature range
tj_abs_max_C|3|//150|1|maximum junction temperature
cout_min_uF|1|1.0//|1|required for stability''',
 figures=[eyes('dropout',7,'Figure 7 dropout voltage versus output current','25 C','0.00015:50 0.0005:90 0.001:118 0.002:150 0.005:180 0.01:200 0.03:270 0.1:378',('log',.0001,.1),('linear',0,400),uncertainty='read by eye from the figure, about 8 mV'),
  eyes('psrr',8,'Figure 13 ripple rejection','VIN 6 V, VOUT 5 V, 0.1 mA, 1 uF, 25 C','1:48 300:48 500:46 1000:39 2000:34.5 3000:34 6000:34 10000:35 100000:3',*HZ(1,1e5,80),uncertainty=BYEYE)],
 parts=[dict(mpn=m,v=v,pkg=pk,tab=tb,pins=pn,rows=f'vin_V|4|{vi}//30|1|range of the output voltage specification\nvout_V|4|{o}|1|0.1 to 100 mA, TA -40 to 125 C\nline_regulation_mV_V|5|/{ln}|10*V/{29-v:g}|VIN from VOUT + 1 V to 30 V|%\nload_regulation_mV_A|5|/{ld}|10*V/.0999|0.1 to 100 mA|%\ntheta_ja_K_W|3|/{ja}/|1|junction to ambient',**bd)
  for m,v,vi,o,ln,ld,ja,pk,tb,pn,bd in (
   *((f'LP2950{g}Z-{v:.1f}{"RAG"}',v,vi,o,ln,ld,160,TO92(17),None,'OUT GND IN',dict(drawn='4.90 3.90 8.00')) for g,v,vi,o,ln,ld in
     (('C',3.3,'4.3','3.221//3.379','0.08/0.20','0.13/0.20'),('C',5.0,'6.0','4.880//5.120','0.08/0.20','0.13/0.20'),('AC',3.3,'4.3','3.254//3.346','0.04/0.10','0.05/0.10'),('AC',5.0,'6.0','4.925//5.075','0.04/0.10','0.05/0.10'))),
   *((f'LP2950CDT-{v:.1f}RKG',v,vi,o,'0.08/0.20','0.13/0.20',92,('TO-252 (DPAK, case 369C)',20,DPAK_ON[2],''),'GND','IN GND OUT',dict(body='6.54 6.10 2.28')) for v,vi,o in ((3.3,'4.3','3.221//3.379'),(5.0,'6.0','4.880//5.120'))))],
 gaps=dict(psrr_dB='the table gives no ripple rejection; psrr_vs_frequency is read from Figure 13',cout_esr_mohm='no limit is printed; Figure 17 shows a 1 uF capacitor stable at any low resistance and, for 0.1 and 100 uF, unstable above about 30 ohm at 100 mA'))

fam(file='lm2931',at='onsemi',maker='onsemi',family='LM2931',rev='January, 2024 - Rev. 30',
 summary='100 mA bipolar low-dropout regulator for vehicle supplies, {out}, reverse polarity and overvoltage protection',
 rows='''vin_V|4|6.0//26|1|range of the output voltage specification; the part shuts down between 26 and 40 V
vin_abs_max_V|3|//40|1|continuous; 60 V for 100 ms and -50 V transient
iout_max_A|4|//100|0.001|range of the output voltage specification
line_regulation_mV_V|4|/4.0/30|1/20|VIN 6 to 26 V|mV
load_regulation_mV_A|4|/14/50|1/.095|5 to 100 mA|mV
dropout@0.01|4|/0.015/0.2|1000|25 C|V
dropout@0.1|4|/0.16/0.6|1000|25 C|V
ground@0.01|4|/0.4/1.0|1000|VIN 6 to 26 V, TA -40 to 125 C|mA
ground@0.1|4|/5.8/30|1000|VIN 14 V, 25 C|mA
psrr@120|4|60/90/|1|VIN 14 V, 10 mA, 100 uF
ambient_max_C|3|-40//125|1|operating ambient temperature range
tj_max_C|3|//150|1|operating die junction temperature, in the maximum ratings
cout_min_uF|10|10//|1|Figure 23: smaller values are not recommended, 22 uF is the optimum
cout_esr_mohm|8|//0.4|1000|output capacitor impedance for stable operation|ohm''',
 figures=[at('dropout',6,0,(99.9947,199.9879),(99.91,158.64),'VIN 14 V, 25 C, output 100 mV low','Figure 1 dropout voltage versus output current'),
  at('ground',7,1,(99.9918,8.0007),(99.546,5.7177),'VIN 14 V, VOUT 5 V, 25 C','Figure 8 bias current versus output current',scale=(.001,1000)),
  eyes('psrr',7,'Figure 11 ripple rejection versus frequency','VIN 14 V, VOUT 5 V, 500 ohm load, 100 uF with 0.3 ohm, 25 C','10:90 3000:90 10000:88 50000:78 100000:69 220000:59 400000:65 1000000:68 3000000:64 10000000:56',('log',10,1e7),('linear',55,95),uncertainty=BYEYE)],
 parts=[dict(mpn=m,v=5.0,rows=f'vout_V|4|{o}|1|VIN 6 to 26 V, up to 100 mA, TA -40 to 125 C\ntheta_ja_K_W|3|/{ja}/|1|{w}',pkg=pk,tab=tb,pins=pn,**bd) for m,o,ja,w,pk,tb,pn,bd in (
  ('LM2931Z-5.0RAG','4.50//5.50',178,'TO-92',TO92(16),None,'OUT GND IN',dict(drawn='4.90 3.90 8.00')),('LM2931AZ-5.0RAG','4.75//5.25',178,'TO-92',TO92(16),None,'OUT GND IN',dict(drawn='4.90 3.90 8.00')),
  ('LM2931DT-5.0G','4.50//5.50',92,'DPAK, vertical mounting',('TO-252 (DPAK, case 369C)',22,DPAK_ON[2],''),'GND','IN GND OUT',dict(body='6.54 6.10 2.28')),
  ('NCV2931ADT5.0RKG','4.75//5.25',92,'DPAK, vertical mounting',('TO-252 (DPAK, case 369C)',22,DPAK_ON[2],''),'GND','IN GND OUT',dict(body='6.54 6.10 2.28')),
  ('NCV2931AST-5T3G','4.75//5.25',242,'SOT-223',('SOT-223 (case 318H)',21,SOT223(3.15,2.0,1.5,3.15,2.0,3.8),''),'GND','IN GND OUT',dict(drawn='6.50 3.50 1.80')))],
 gaps=dict(quiescent_uA='the table gives the bias current at 10 and 100 mA only; ground_current_vs_current starts at 0.5 mA',current_limit_A='the sheet gives no current limit'))

MCDROP = [eyes('dropout',7,'Figure 4 dropout voltage versus junction temperature','25 C, output 2 % low; one point from each of the three curves','0.001:1510 0.04:1700 0.07:1860',('linear',0,.07),('linear',0,2500),uncertainty='vector figure, about 25 mV')]
fam(file='mc78l00a',at='onsemi',maker='onsemi',family='MC78L00A',rev='July, 2025 - Rev. 21',summary='100 mA bipolar regulator, {out}, about 1.7 V dropout',
 rows='iout_max_A|3|//100|0.001|range of the load regulation',figures=MCDROP,
 parts=[dict(mpn=m,v=v,pkg=pk,tab=tb,pins=pn,rows=f'{r}\ntj_max_C|{9 if v==5 or 8==v and "ACD" not in m else 10}|{lo}°//+125|1|operating junction temperature range'.replace('°','').replace('+','')+(f'\ntheta_ja_K_W|2|/{ja}/|1|{w}' if ja else ''),
   gaps={} if ja else dict(theta_ja_K_W='given as a figure over the copper length (Figure 8): 158 K/W without copper to 38 K/W with 50 mm'),**bd)
  for r5 in ['''vin_V|3|7.0//20|1|range of the output voltage specification, 1 to 40 mA
vin_abs_max_V|2|//30|1|input voltage of the 5 to 9 V versions
vout_V|3|4.75//5.25|1|VIN 7 to 20 V, 1 to 40 mA, over temperature
line_regulation_mV_V|3|/55/150|1/13|VIN 7 to 20 V, 40 mA, 25 C|mV
load_regulation_mV_A|3|/11/60|1/.099|1 to 100 mA, 25 C|mV
quiescent_uA|3|/3.8/6.0|1000|40 mA, 25 C|mA
dropout_mV|3|/1.7/|1000|25 C|V
dropout_at_A|3|/40/|0.001|test current of the table
psrr@120|3|41/49/|1|40 mA, VIN 8 to 18 V, 25 C''']
  for r12 in ['''vin_V|4|14.5//27|1|range of the output voltage specification, 1 to 40 mA
vin_abs_max_V|2|//35|1|input voltage of the 12 to 18 V versions
vout_V|4|11.4//12.6|1|VIN 14.5 to 27 V, 1 to 40 mA, over temperature
line_regulation_mV_V|4|/120/250|1/12.5|VIN 14.5 to 27 V, 40 mA, 25 C|mV
load_regulation_mV_A|4|/20/100|1/.099|1 to 100 mA, 25 C|mV
quiescent_uA|4|/4.2/6.5|1000|40 mA, 25 C|mA
dropout_mV|4|/1.7/|1000|25 C|V
dropout_at_A|4|/40/|0.001|test current of the table
psrr@120|4|37/42/|1|40 mA, VIN 15 to 25 V, 25 C''']
  for m,v,r,lo,ja,w,pk,tb,pn,bd in (
  ('MC78L05ACHT1G',5.0,r5,0,55,'SOT-89',('SOT-89 (case 528AG)',17,None,'the middle land of the drawing is not a rectangle'),'GND','OUT GND IN',dict(body='4.40/4.60 2.40/2.60 1.40/1.60')),
  ('MC78L05ABPRAG',5.0,r5,-40,200,'TO-92',TO92(14),None,'OUT GND IN',dict(drawn='4.90 3.90 8.00')),
  ('MC78L05ACPRAG',5.0,r5,0,200,'TO-92',TO92(14),None,'OUT GND IN',dict(drawn='4.90 3.90 8.00')),
  ('MC78L05ABDR2G',5.0,r5,-40,None,'',('SOIC-8 (case 751)',18,dual(8,5.5,1.27,1.52,.6),'7.0 4.0 1.52 0.6 1.270'),None,'OUT GND GND NC NC GND GND IN',dict(body='4.80/5.00 3.80/4.00 1.35/1.75')),
  ('MC78L12ABDR2G',12.0,r12,-40,None,'',('SOIC-8 (case 751)',18,dual(8,5.5,1.27,1.52,.6),'7.0 4.0 1.52 0.6 1.270'),None,'OUT GND GND NC NC GND GND IN',dict(body='4.80/5.00 3.80/4.00 1.35/1.75')),
  ('MC78L12ABPG',12.0,r12,-40,200,'TO-92',TO92(14),None,'OUT GND IN',dict(drawn='4.90 3.90 8.00')))],
 gaps=dict(cout_min_uF='no output capacitor is needed for stability (p. 2 note)',cout_esr_mohm='no output capacitor is needed for stability (p. 2 note)',
  current_limit_A='internal limiting; the tables give no value',ground_current_vs_current='the table gives the bias current at 40 mA and a change of at most 0.1 mA from 1 to 40 mA'))


fam(file='C622490',pad='GND',maker='Microchip Technology',family='MIC5528',rev='DS20005982B',pins='VOUT VOUT GND EN NC VIN EP',
 summary='500 mA CMOS low-dropout regulator with enable and output discharge, {out}, 2.5-5.5 V input, 38 uA quiescent current',
 rows='''vin_V|3|2.5//5.5|1|operating rating
vin_abs_max_V|3|-0.3//6|1|supply voltage
vout_V|3|±3.0%|1|-40 to 85 C
iout_max_A|3|//500|0.001|range of the load regulation
line_regulation_mV_V|3|/0.02/0.3|10*V|VIN from VOUT + 1 V to 5.5 V, 100 uA|%/V
load_regulation_mV_A|3|/14/65|1/.4999|0.1 to 500 mA|mV
dropout@0.15|3|/80/180|1|output 2 % low
dropout@0.5|3|/260/500|1|output 2 % low
ground@0|3|/38/55|1|-40 to 85 C
ground@0.5|3|/42/65|1|-40 to 85 C
psrr@100|3|/70/|1|100 mA
psrr@1000|3|/60/|1|100 mA
current_short_A|3|525/800/|0.001|output at 0 V
tj_max_C|5|-40//125|1|operating junction temperature range; 150 C is the maximum
cout_min_uF|13|2.2//|1|required for stability
en_high_V|3|1.2//|1|enabled
en_low_V|3|//0.2|1|disabled
discharge_ohm|3|/25/|1|VIN 3.6 V''',
 figures=[eyes('ground',6,'Figure 2-5 ground current vs. load current','VIN = VOUT + 1 V, VOUT 3.3 V','0:38 0.025:39.7 0.05:42 0.1:43.1 0.15:43.4 0.2:43.6 0.3:44.1 0.4:44.4 0.5:44.8',('linear',0,.5),('linear',0,46),uncertainty='read by eye from the figure, about 0.2 uA')],
 parts=[dict(mpn=m,v=v,pkg=(n,pg,dual(6,1.05,.4,.35,.18,pad=(.30,.94)),''),drawn=f'1.20 1.20 {h}',rows=f'theta_ja_K_W|5|/173/|1|XTDFN' if 'MX' in m else '',
   gaps={} if 'MX' in m else dict(theta_ja_K_W='the sheet gives only the XTDFN (173 K/W, p. 5)')) for m,v in
   (('MIC5528-1.2YMX-TR',1.2),('MIC5528-1.8YMX-T5',1.8),('MIC5528-2.8YMX-TR',2.8),('MIC5528-3.0YMX-T5',3.0),('MIC5528-3.3YMX-TR',3.3),('MIC5528-3.3YMT-TR',3.3))
   for n,pg,h in ((('DFN-6 (XTDFN 1.2 x 1.2 mm)',17,'0.40'),) if 'MX' in m else (('DFN-6 (TDFN 1.2 x 1.2 mm)',16,'0.55'),))],
 gaps=dict(cout_esr_mohm='the sheet states no limit; it is designed for low-ESR ceramic capacitors and says that a high resistance may cause oscillation (p. 13)'),
 notes=['Below 2.5 V output the dropout is the difference at the least input of 2.5 V (p. 4 note 3).'])

fam(file='C89886',maker='Microchip Technology (Micrel)',family='MIC5235',rev='M9999-051508',pins='IN GND EN NC OUT',pkg=('SOT-23-5 (M5)',9,None,NOLAND),drawn='2.90 1.60 1.10',
 summary='150 mA bipolar low-dropout regulator with enable and reverse battery protection, {out}, 2.3-24 V input, 18 uA quiescent current',
 rows='''vin_V|3|2.3//24|1|operating rating
vin_abs_max_V|3|-20//38|1|input supply voltage
vout_V|3|±2.0%|1|100 uA, TJ -40 to 125 C
iout_max_A|3|//150|0.001|range of the load regulation
line_regulation_mV_V|3|/0.04/|10*V/(23-V)|VIN from VOUT + 1 V to 24 V|%
load_regulation_mV_A|3|/0.25/1|10*V/.1499|0.1 to 150 mA|%
dropout@0.0001|3|/50/|1|typical at 25 C, maximum over TJ -40 to 125 C
dropout@0.05|3|/230/400|1|typical at 25 C, maximum over TJ -40 to 125 C
dropout@0.1|3|/270/450|1|typical at 25 C, maximum over TJ -40 to 125 C
dropout@0.15|3|/310/500|1|typical at 25 C, maximum over TJ -40 to 125 C
ground@0.0001|3|/18/35|1|typical at 25 C, maximum over TJ -40 to 125 C
ground@0.05|3|/0.35/0.7|1000|25 C|mA
ground@0.1|3|/1/2|1000|25 C|mA
ground@0.15|3|/2/4|1000|25 C|mA
current_short_A|3|/350/500|0.001|output at 0 V
tj_max_C|3|-40//125|1|junction temperature range
theta_ja_K_W|3|/235/|1|SOT-23-5
cout_min_uF|1|2.2//|1|required for stability
cout_esr_mohm|7|//3|1000|recommended maximum|ohm
en_high_V|3|2.0//|1|enabled
en_low_V|3|//0.6|1|disabled''',
 figures=[eyes('psrr',4,'Power Supply Rejection Ratio','150 mA','10:53 20:56 40:59 60:59 100:57 200:55 400:52 1000:45 3000:38.5 10000:34.5 30000:30 100000:25.5 200000:23.5 300000:29',*HZ(10,1e6,70),uncertainty='read by eye from the figure, about 1.5 dB; above 300 kHz it is not smooth and was left out')],
 parts=[dict(mpn=f'MIC5235-{v:.1f}YM5',v=v) for v in (1.8,2.5,3.0,3.3,5.0)],notes=['The table gives the ground current as the current of the regulator at the stated load.'],
 gaps=dict(psrr_dB='the table gives no ripple rejection; psrr_vs_frequency is read from the figure on p. 4'))

fam(file='C2798212',maker='STMicroelectronics',family='LD39015',rev='DocID14003 Rev 5',pins=SOT25,pkg=('SOT-23-5 (SOT23-5L)',12,dual(5,2.30,.95,1.20,.60,left=3),''),drawn='2.95 1.60 1.10',
 summary='150 mA CMOS low-dropout regulator with enable, {out}, 1.5-5.5 V input, 18 uA quiescent current',
 rows='''vin_V|7|1.5//5.5|1|operating input voltage
vin_abs_max_V|6|-0.3//7|1|DC input voltage
iout_max_A|7|//150|0.001|range of the load regulation
line_regulation_mV_V|7|/0.01/|10*V|VIN from VOUT + 1 V to 5.5 V, 1 mA|%/V
load_regulation_mV_A|7|/0.002/|1e4*V|1 to 150 mA|%/mA
ground@0|7|/18/50|1|typical at 25 C, maximum over TJ -40 to 125 C
ground@0.15|7|/38/70|1|up to 150 mA; typical at 25 C, maximum over TJ -40 to 125 C
psrr@1000|7|/65/|1|VOUT 1.5 V, VIN 2 V, 10 mA
psrr@10000|7|/62/|1|VOUT 1.5 V, VIN 2 V, 10 mA
current_short_A|8|/350/|0.001|output shorted
tj_max_C|6|-40//125|1|operating junction temperature range
theta_ja_K_W|6|/255/|1|SOT23-5L
theta_jc_K_W|6|/81/|1|SOT23-5L
cout_min_uF|8|1//|1|range of the output capacitor, up to 22 uF
en_high_V|8|0.9//|1|enabled
en_low_V|8|//0.4|1|disabled''',
 figures=[eyes('esr_max_c',9,'Figure 7 COUT stability region','VIN 1.5 to 5.5 V, 1 mA to 0.15 A, resistance at 100 kHz','0.5:2.0 1.2:2.0 2.3:2.07 12:2.07 22:2.11',('linear',0,25),('linear',0,2.4),uncertainty='read by eye from the figure, about 0.02 ohm'),
  eyes('dropout',9,'Figure 6 dropout voltage vs. output current','typical','0.002:1.5 0.015:10 0.033:23 0.055:39 0.1:67 0.15:102 0.2:137',('linear',0,.25),('linear',0,160),uncertainty='read by eye from the figure, about 1.5 mV'),
  eyes('psrr',9,'Figure 8 supply voltage rejection vs. frequency','10 mA, 0.1 Vpp ripple; output voltage not named','120:68.5 400:67 1000:65.5 4000:64 8000:62.5 12000:61 20000:55.5 30000:50 45000:44 100000:35',('log',100,1e5),('linear',0,75),uncertainty='read by eye from the figure, about 1 dB')],
 parts=[dict(mpn=f'LD39015M{k}R',v=v,rows=f'vout_V|7|{o}|1|1 mA, TJ -40 to 125 C'+('\ndropout@0.1|7|/80/100|1|TJ -40 to 125 C, output 100 mV low' if v>1.5 else ''),
   gaps={} if v>1.5 else dict(dropout_mV='the dropout is not specified for outputs up to 1.5 V (p. 8 note 3)')) for k,v,o in (('12',1.2,'±30mV'),('18',1.8,'±3.0%'),('25',2.5,'±3.0%'),('33',3.3,'±3.0%'))],
 notes=['The lower border of the stable region in Figure 7 lies near 0.05 ohm and at zero within the reading for 1 uF; it is not recorded.'])

fam(file='C2688245',maker='WPMtek',family='WL9003',rev='Ver1.53',pins='VIN GND EN NC VOUT',pkg=('SOT-23-5',3,None,NOLAND),
 summary='300 mA CMOS low-dropout regulator with enable, {out}, 2.0-6.0 V input, 35 uA quiescent current',
 rows='''tj_abs_max_C|4|//150|1|absolute maximum
ambient_max_C|4|//85|1|operating ambient temperature, from -40 C
vin_V|5|2.0//6.0|1|input voltage
vin_abs_max_V|4|-0.3//7.0|1|supply input voltage
vout_V|5|0.98x,1.02x|1|VIN = VOUT + 1 V, 10 mA, 25 C
iout_max_A|5|300//|0.001|VIN = VOUT + 1 V, 25 C
line_regulation_mV_V|5|/0.03/0.1|10*V|VIN from VOUT + 1 V to 5.5 V, 10 mA|%/V
load_regulation_mV_A|5|/20/30|1/.299|1 to 300 mA|mV
ground@0|5|/35/50|1|25 C
current_limit_A|5|/500/|0.001|25 C
current_short_A|5|/100/|0.001|output at 0 V
psrr@1000|5|/75/|1|VOUT 3.3 V, 20 mA
psrr@10000|5|/70/|1|VOUT 3.3 V, 20 mA
theta_ja_K_W|4|/250/|1|SOT23-5
cout_min_uF|9|1//|1|recommended, needed for stability
en_high_V|5|1.5//|1|enabled
en_low_V|5|//0.3|1|disabled''',
 parts=[dict(mpn='WL9003S5-33',v=3.3,rows='dropout@0.1|5|/75/95|1|VOUT 3.3 V, 25 C\ndropout@0.3|5|/210/300|1|VOUT 3.3 V, 25 C'),
        dict(mpn='WL9003S5-18',v=1.8,gaps=dict(dropout_mV='the table gives the 3.3 V version only',dropout_vs_current='the table and the figure on p. 7 are of the 3.3 V version'))],
 gaps=dict(tj_max_C='the sheet gives an ambient range of -40 to 85 C (p. 4); 150 C is the absolute maximum (tj_abs_max_C)',cout_esr_mohm='the sheet states no limit; it asks for a ceramic capacitor (p. 9)'))

fam(file='C75510',maker='Unisonic Technologies',family='LM317A',rev='QW-R101-026.G',pins='ADJ OUT IN',
 summary='1.5 A bipolar regulator, {out} 1.2-37 V, 3-40 V from input to output',
 rows='''tj_abs_max_C|3|//125|1|absolute maximum
ambient_max_C|3|//85|1|operating ambient temperature, from -40 C
vin_minus_vout_V|3|3//40|1|range over which the reference voltage is specified
vout_V|1|1.2//37|1|adjustment range
reference_V|3|1.20/1.25/1.30|1|between OUT and ADJ, 10 mA to 1.5 A, 25 C
iout_min_mA|3|/4.5/|1|VIN - VOUT 40 V, minimum load for regulation
iout_max_A|3|1.5/2.2/|1|VIN - VOUT 15 V; 0.4 A typ at 40 V
adjust_current_uA|3|/50/100|1|25 C
psrr@120|3|/65/|1|VOUT 10 V, no capacitor at ADJ; 80 dB typ with 10 uF''',
 parts=[dict(mpn=m,pkg=(n,1,None,NOLAND),rows=f'theta_ja_K_W|3|/{a}/|1|junction to ambient\ntheta_jc_K_W|3|/{c}/|1|junction to case',
   equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 4 Fig. 1',check='R1 240 ohm, R2 390 ohm: 1.25*(1 + 1.625) + 0.0195 = 3.30 V (computed)'))) for m,n,a,c in (('LM317AG-TN3-R','TO-252',103,12),('LM317AG-AA3-R','SOT-223',140,'23.5'))],
 tab='NOT NAMED',notes=['The sheet names no signal for the tab: check before the tab is connected to a net.'],
 gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',dropout_mV='the sheet gives no dropout',dropout_vs_current='the sheet gives no dropout',
  current_limit_A='iout_max_A holds the current at which the part limits, 2.2 A typ',line_regulation_mV_V='0.04 %/V max (p. 3): in mV/V it depends on the output that is set',
  load_regulation_mV_A='0.5 % max from 10 mA to 1.5 A (p. 3): in mV/A it depends on the output that is set',quiescent_uA=LMQ,ground_current_vs_current=LMQ,
  tj_max_C='the sheet gives an operating range of -40 to 85 C and 125 C as the absolute maximum (tj_abs_max_C) of the junction (p. 3)',cout_min_uF='the sheet asks for an output capacitor only to improve the transient response (p. 4)',cout_esr_mohm='the sheet says nothing about it'))


fam(file='C460382',maker='Diodes Incorporated',family='AP7335',rev='DS32259 Rev. 3 - 2',pins=SOT25,pkg=('SOT-25 (SOT-23-5)',14,dual(5,2.7,.95,1.05,.6,left=3),''),drawn='2.9/3.1 1.5/1.7 1.0/1.3',
 summary='300 mA CMOS low-dropout regulator with enable, {out}, 2-6 V input, 35 uA quiescent current',
 rows='''tj_abs_max_C|3|//150|1|absolute maximum
ambient_max_C|3|//85|1|operating ambient temperature, from -40 C
vin_V|3|2//6|1|recommended operating conditions
vin_abs_max_V|3|//6.5|1|input voltage
iout_max_A|3|//300|0.001|recommended operating conditions
theta_ja_K_W|4|/187/|1|SOT25
quiescent_uA|4|/35/80|1|no load
psrr@1000|4|/65/|1|50 mA
current_short_A|4|/140/|0.001|output shorted
current_limit_A|4|400/600/|0.001|
cout_min_uF|10|1//|1|ceramic, ensures stability
cout_esr_mohm|10|15//|1|given for 1 uF; the upper border is in esr_max_vs_current
en_high_V|4|1.4//|1|enabled
en_low_V|4|//0.4|1|disabled''',
 figures=[eyes('esr_max',10,'Region of stable COUT ESR vs. load current','VIN 4.3 V, CIN = COUT = 1 uF','0:10 0.1:10 0.15:5 0.3:5',('linear',0,.3),('log',.001,100),uncertainty='read by eye from the figure, about 15 %')],
 parts=[dict(mpn='AP7335-WG-7',printed='AP7335',pins='IN GND EN ADJ OUT',rows='vout_V|10|0.8//5.0|1|adjustable operation\nreference_V|4|/0.8/|1|at ADJ, 25 C\ndropout@0.3|4|/170/300|1|VOUT below 2.5 V',
   equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 0.8 V, R2 below 80 kohm',loc='p. 10',check='R1 249 kohm, R2 80 kohm: 0.8*(1 + 3.1125) = 3.29 V (computed)')),
   figures=[eyes('psrr',7,'PSRR, VOUT 0.8 V','VIN 2.25 V + 0.5 Vpp, VOUT 0.8 V, 50 mA, no input capacitor','100:75.5 700:76 1000:75 2000:69.5 4000:63 10000:54 20000:45.5 40000:36 100000:26',*HZ(100,1e5,80),uncertainty='read by eye from the figure, about 2 dB; the decades of its frequency axis are not evenly spaced')],
   gaps=dict(line_regulation_mV_V='0.20 %/V max (p. 4): in mV/V it depends on the output that is set',load_regulation_mV_A='0.6 % max from 1 to 300 mA (p. 4): in mV/A it depends on the output that is set',dropout_vs_current='the figures are of the 1.8 and 3.3 V outputs')),
  *[dict(mpn=f'AP7335-{k}WG-7',printed='AP7335',v=v,rows=f'vout_V|4|±2%|1|TA -40 to 85 C\nline_regulation_mV_V|4|/0.02/0.20|10*V|VIN from VOUT + 1 V to 5.5 V|%/V\nload_regulation_mV_A|4|-0.6//0.6|10*V/.299|1 to 300 mA|%\ndropout@0.3|4|{d}|1|VOUT {s} 2.5 V',figures=g,gaps=x)
   for k,v,d,s,g,x in (('18',1.8,'/170/300','below',[eyes('dropout',9,'Dropout voltage vs. output current, VOUT 1.8 V','25 C','0:0 0.05:28 0.1:57 0.15:86 0.2:114 0.25:140 0.3:167',('linear',0,.3),('linear',0,250),uncertainty='read by eye from the figure, about 4 mV'),
      eyes('psrr',7,'PSRR, VOUT 1.8 V','VIN 2.8 V + 0.5 Vpp, 50 mA, no input capacitor','100:72.5 700:72 1000:71 2000:65.5 4000:58.5 10000:49.5 20000:41 40000:34 100000:25.5',*HZ(100,1e5,80),uncertainty='read by eye from the figure, about 2 dB; the decades of its frequency axis are not evenly spaced')],{}),
     ('28',2.8,'/150/200','from',[],dict(dropout_vs_current='the figures are of the 1.8 and 3.3 V outputs',psrr_vs_frequency='the figures are of the 0.8, 1.2, 1.8 and 3.3 V outputs')),
     ('33',3.3,'/150/200','from',[eyes('dropout',9,'Dropout voltage vs. output current, VOUT 3.3 V','25 C','0:0 0.05:23 0.1:47 0.15:71 0.2:97 0.25:122 0.3:146',('linear',0,.3),('linear',0,250),uncertainty='read by eye from the figure, about 4 mV'),
      eyes('psrr',7,'PSRR, VOUT 3.3 V','VIN 4.3 V + 0.5 Vpp, 50 mA, no input capacitor','100:69.5 400:68 600:66.5 1000:65 2000:61 4000:56 10000:50.5 20000:47 40000:44.5 100000:38',*HZ(100,1e5,80),uncertainty='read by eye from the figure, about 2 dB; the decades of its frequency axis are not evenly spaced')],{}))]],
 gaps=dict(tj_max_C='the sheet recommends TA -40 to 85 C and gives no junction limit but the absolute maximum (tj_abs_max_C) of 150 C (p. 3)',ground_current_vs_current='the sheet gives the no-load value only'))

fam(file='C460383',maker='Diodes Incorporated',family='AP7343',rev='DS37952 Rev. 10 - 2',pins='VIN GND EN NC VOUT',pkg=('SOT-25 (SOT-23-5)',17,dual(5,2.4,.95,.8,.55,left=3),'3.20 1.60 0.55 0.80 2.40 0.95'),drawn='2.90/3.10 1.50/1.70 1.00/1.40',
 summary='300 mA CMOS low-dropout regulator with enable, {out}, 1.7-5.25 V input, 35 uA quiescent current',
 rows='''vin_V|3|1.7//5.25|1|recommended operating conditions
vin_abs_max_V|3|//6.0|1|input voltage
iout_max_A|4|300//|0.001|25 C
tj_max_C|3|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/179/|1|SOT25
theta_jc_K_W|4|/52/|1|SOT25
line_regulation_mV_V|4|/0.02/0.1|10*V|VIN from VOUT + 1 V to 5.25 V, 1 mA|%/V
load_regulation_mV_A|4|/15/30|1/.299|1 to 300 mA|mV
quiescent_uA|4|/35/60|1|no load
current_short_A|4|/55/|0.001|output shorted to ground; the limit folds back to this
cout_esr_mohm|12|0.01//10|1000|borders of the hatched region, 1 to 300 mA, -40 to 85 C, read by eye from the figure|ohm
en_high_V|4|1.3//5.25|1|enabled
en_low_V|4|0//0.5|1|disabled''',
 parts=[dict(mpn=f'AP7343{a}-{k}W5-7',v=v,rows=f'vout_V|4|{o}|1|25 C, VIN VOUT + 1 V\ndropout@0.3|4|{d}|1000|SOT25, output 2 % low|V'+('\npsrr@1000|4|/75/|1|30 mA, 0.2 Vpp' if v>=1.8 else ''),figures=g,gaps=x,notes=[n])
  for a,n in (('','No output discharge; the AP7343D has it.'),('D','Discharges the output with 30 ohm typ when disabled (p. 4); the AP7343 does not.')) for k,v,o,d,g,x in (('12',1.2,'±20mV','/0.46/0.72',[],dict(psrr_dB='the table gives it for outputs from 1.8 V',dropout_vs_current='the figures are of the 1.8, 2.8 and 3.3 V versions',psrr_vs_frequency='the figures are of the 1.8, 2.8 and 3.3 V versions')),
   ('18',1.8,'±20mV','/0.30/0.41',[at('dropout',7,0,(300.0144,399.9384),(299.97,330.82),'VOUT 1.8 V, 25 C','Dropout voltage vs. output current'),at('psrr',7,3,(1000155.7509,119.9877),(1.0011e6,41.681),'VOUT 1.8 V, 30 mA','Ripple rejection vs. frequency',scale=(1,1))],{}),
   ('28',2.8,'0.99x,1.01x','/0.25/0.32',[at('dropout',7,1,(300.0055,300.0028),(300.07,228.61),'VOUT 2.8 V, 25 C','Dropout voltage vs. output current'),at('psrr',7,4,(1000062.6613,119.9888),(1.0011e6,41.163),'VOUT 2.8 V, 30 mA','Ripple rejection vs. frequency',scale=(1,1))],{}),
   ('33',3.3,'0.99x,1.01x','/0.22/0.31',[at('dropout',7,2,(299.9936,299.9352),(300.05,207.21),'VOUT 3.3 V, 25 C','Dropout voltage vs. output current'),at('psrr',7,5,(1000155.751,119.9901),(1.0011e6,42.858),'VOUT 3.3 V, 30 mA','Ripple rejection vs. frequency',scale=(1,1))],{})) if not (a and v==1.2)],
 gaps=dict(current_limit_A='the sheet gives only the fold-back short current',ground_current_vs_current='the sheet gives the current without load only',cout_min_uF='the sheet states no minimum; it is characterised with 1 uF'))

fam(file='C146366',maker='Toshiba',family='TCR2EF',rev='2014-03-01',pins='VIN GND CONTROL NC VOUT',pkg=('SOT-25 (SMV, SC-74A)',14,None,NOLAND),drawn='2.9 1.6 1.1',
 summary='200 mA CMOS low-dropout regulator with enable and output discharge, {out}, up to 5.5 V input, 35 uA quiescent current',
 rows='''tj_abs_max_C|2|//150|1|absolute maximum
ambient_max_C|2|//85|1|operating ambient temperature, from -40 C
vin_V|4|1.5//5.5|1|1 mA
vin_abs_max_V|2|//6.0|1|input voltage
iout_max_A|2|//200|0.001|absolute maximum; the characteristics are given up to 150 mA
line_regulation_mV_V|4|/1/15|1/(5-V)|VIN from VOUT + 0.5 V to 5.5 V, 1 mA|mV
load_regulation_mV_A|4|/15/30|1/.149|1 to 150 mA|mV
quiescent_uA|4|/35/60|1|no load
cout_esr_mohm|6|//10|1000|recommended for a ceramic capacitor|ohm
en_high_V|4|1.0//5.5|1|enabled
en_low_V|4|0//0.4|1|disabled''',
 parts=[dict(mpn=f'TCR2EF{k},LM(CT',printed=f'TCR2EF{k}',v=v,order='The sheet names the part without the packing code LM(CT; distributors list it with the code.',rows=f'vout_V|4|{o}|1|50 mA\ndropout@0.15|4|{d}|1|25 C'+('\npsrr@1000|4|/73/|1|10 mA, 500 mVpp' if v==2.5 else ''),figures=g,gaps=x)
  for k,v,o,d,g,x in (('12',1.2,'±18mV','/380/570',[eyes('dropout',9,'4) Dropout voltage vs. output current, VOUT 1.2 V','typical','0:0 0.04:97 0.08:195 0.12:292 0.16:390 0.2:497',('linear',0,.2),('linear',0,500),uncertainty='read by eye from the figure, about 5 mV'),
     eyes('psrr',11,'8) Ripple rejection ratio vs. frequency, VOUT 1.2 V','VIN 2.2 V, 500 mVpp, 10 mA, 25 C, 1 uF','10:80 30:86 100:89 300:91 1000:90 3000:84 10000:72 30000:58 100000:44',*HZ(10,1e5),uncertainty=BYEYE)],{}),
   ('18',1.8,'±1.0%','/230/310',[eyes('dropout',9,'4) Dropout voltage vs. output current, VOUT 1.8 V','typical','0:0 0.04:64 0.08:127 0.12:189 0.16:250 0.2:313',('linear',0,.2),('linear',0,500),uncertainty='read by eye from the figure, about 5 mV')],dict(psrr_vs_frequency='the figures are of the 1.2 and 3.0 V versions')),
   ('25',2.5,'±1.0%','/180/230',[eyes('dropout',9,'4) Dropout voltage vs. output current, VOUT 2.5 V','typical','0:0 0.08:100 0.12:147 0.16:192 0.2:235',('linear',0,.2),('linear',0,500),uncertainty='read by eye from the figure, about 5 mV')],dict(psrr_vs_frequency='the figures are of the 1.2 and 3.0 V versions')),
   ('30',3.0,'±1.0%','/150/200',[eyes('dropout',9,'4) Dropout voltage vs. output current, VOUT 3.0 V','typical','0:0 0.08:90 0.12:132 0.16:177 0.2:227',('linear',0,.2),('linear',0,500),uncertainty='read by eye from the figure, about 5 mV'),
     eyes('psrr',11,'8) Ripple rejection ratio vs. frequency, VOUT 3.0 V','VIN 4.0 V, 500 mVpp, 10 mA, 25 C, 1 uF','10:69.5 30:72 100:75.5 300:75.5 1000:69.5 3000:62 10000:54 30000:50 100000:43.5',*HZ(10,1e5),uncertainty=BYEYE)],{}),
   ('33',3.3,'±1.0%','/150/200',[],dict(psrr_vs_frequency='the figures are of the 1.2 and 3.0 V versions',dropout_vs_current='the figures are of the 1.2, 1.8, 2.5 and 3.0 V versions')))],
 gaps=dict(tj_max_C='the sheet gives an ambient range of -40 to 85 C; 150 C is the absolute maximum (tj_abs_max_C) (p. 2)',theta_ja_K_W='the sheet gives a power rating only: 580 mW on a 25.4 mm square board (p. 2)',psrr_dB='the table value, 73 dB at 1 kHz, is of the 2.5 V version',
  current_limit_A='no table value; the output characteristics on p. 11 bend at 0.37 to 0.48 A',ground_current_vs_current='the sheet gives the no-load value only',cout_min_uF='the sheet states no minimum; it is characterised with 1 uF'))

fam(file='C387705',maker='LowPowerSemi',family='LP3993',rev='LP3993-00',
 notes=['The sheet is marked preliminary, April 2017.'],summary='200 mA low-dropout regulator, {out}, up to 24 V input, 5 uA quiescent current',
 rows='''tj_abs_max_C|3|//150|1|absolute maximum
vin_abs_max_V|3|-0.3//30|1|supply input voltage
iout_max_A|4|/200/|0.001|output loading current
line_regulation_mV_V|4|//0.2|10*V/(11-V)|VIN from VOUT + 1 V to 12 V, 1 mA|%
load_regulation_mV_A|4|//2|10*V/.149|1 to 150 mA|%
quiescent_uA|4|/5/|1|no load
current_short_A|4|250//|0.001|load 1 ohm
cout_min_uF|5|10//|1|ceramic, ensures stability
cout_esr_mohm|5|25//|1|given for a 10 uF ceramic capacitor''',
 parts=[dict(mpn=f'LP3993-{k}{c}F',v=v,pins=p,pkg=pk,drawn=b,rows='vin_V|4|//24|1|the least input is VOUT + 1 V\nvout_V|4|±2%|1|1 mA, 25 C'+('\ndropout@0.1|4|/300/|1|25 C' if v==3.3 else ''),gaps={} if v==3.3 else dict(dropout_mV='the table gives the 3.3 V version only'))
  for c,p,pk,b in (('B3','GND VOUT VIN',('SOT-23-3',7,None,NOLAND),'2.692/3.099 1.397/1.803 0.889/1.295'),('X3','GND VIN VOUT',('SOT-89',6,None,NOLAND),'4.394/4.597 2.388/2.591 1.397/1.600')) for k,v in (('33',3.3),('50',5.0))],
 gaps=dict(tj_max_C='the sheet contradicts itself: operating junction range -40 to 85 C (p. 3), maximum operating junction temperature 125 C (p. 5); absolute maximum (tj_abs_max_C) 150 C',dropout_vs_current='the sheet has no figures',psrr_dB='the sheet gives no value',psrr_vs_frequency='the sheet has no figures',ground_current_vs_current='the sheet has no figures'))

fam(file='C379349',maker='Runic Technology',family='RS3236',rev='REV A.3',pins='IN GND EN BP OUT',
 summary='500 mA CMOS low-dropout regulator with enable and noise bypass pin, {out}, 1.7-7.5 V input, 15 uA quiescent current',
 rows='''tj_abs_max_C|4|//150|1|absolute maximum
vin_V|4|1.7//7.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//8|1|input voltage
iout_max_A|5|500//|0.001|25 C
vout_V|5|±2.5%|1|0.1 mA, 25 C
line_regulation_mV_V|5|/0.1/0.2|10*V|VIN from VOUT + 0.5 V to 7.5 V, 1 mA|%/V
load_regulation_mV_A|5|/20/40|1/.2999|0.1 to 300 mA, 1 uF|mV
quiescent_uA|5|/15/20|1|no load
current_limit_A|5|500/800/|0.001|25 C
psrr@217|5|/74/|1|30 mA, 0.01 uF at BP, 0.2 Vpp; 72 dB without a capacitor at BP
psrr@1000|5|/70/|1|30 mA, 0.2 Vpp, with or without a capacitor at BP
en_high_V|5|2.3//|1|VIN 7.5 V, the worst case; 1.4 V at VIN 1.7 V
en_low_V|5|//0.4|1|VIN 1.7 V, the worst case; 0.8 V at VIN 7.5 V''',
 figures=[eyes('ground',8,'Ground current vs load current','25 C, output voltage not named','0.005:50 0.02:148 0.04:245 0.06:308 0.08:338 0.1:347 0.13:350 0.17:343 0.2:345 0.3:333 0.4:324 0.5:324',('linear',0,.5),('linear',50,400),uncertainty='read by eye from the figure, about 8 uA')],
 parts=[dict(mpn=f'RS3236-{v}{c}',v=v,pkg=pk,body=b,rows=th+('\ndropout@0.3|5|/450/550|1|25 C, output 100 mV low' if v==3.3 else ''),gaps={} if v==3.3 else dict(dropout_mV='the table gives the 3.3 V version only'))
  for v,c,pk,b,th in [(v,'YF5',('SOT-23-5',9,dual(5,2.59,.95,.99,.69,left=3),'2.59 0.99 0.95 0.69 1.90'),'2.820/3.020 1.500/1.700 1.050/1.250','theta_ja_K_W|4|/268/|1|SOT23-5\ntheta_jc_K_W|4|/171.8/|1|SOT23-5, case top\ntheta_jb_K_W|4|/64.5/|1|SOT23-5') for v in (1.2,1.8,2.5,3.3)]
   +[(3.3,'YC5',('SC-70-5 (SOT-353)',10,dual(5,1.9,.65,.75,.4,left=3),'1.9 0.65 0.75 0.4 1.30'),'2.000/2.200 1.150/1.350 0.900/1.100','theta_ja_K_W|4|/185.6/|1|SOT353\ntheta_jc_K_W|4|/104.3/|1|SOT353, case top\ntheta_jb_K_W|4|/54.5/|1|SOT353')]],
 gaps=dict(tj_max_C='the recommended junction range ends at 85 C, which looks like an ambient limit (p. 4); 150 C is the absolute maximum (tj_abs_max_C)',dropout_vs_current='the sheet has no figure of the dropout',psrr_vs_frequency='the sheet has no figure of the rejection',
  cout_min_uF='the sheet states no minimum; it is characterised with 1 uF',cout_esr_mohm='the sheet states no limit; it asks for a ceramic capacitor'))

fam(file='C236669',maker='Microne',family='ME6212',rev='V02',pins='VIN VSS CE NC VOUT',pkg=('SOT-23-5',9,None,NOLAND),body='2.7/3.10 1.30/1.80 0.9/1.3',
 summary='350 mA CMOS low-dropout regulator with enable, {out}, 2.0-6.0 V input, 50 uA quiescent current',
 rows='''vin_V|1|2.0//6.0|1|input voltage range
vin_abs_max_V|4|//6.5|1|input voltage''',
 parts=[dict(mpn=f'ME6212C{k}M5G',v=v,rows=f"""iout_max_A|{p}|/{i}/|0.001|VIN = VOUT + 1 V, 25 C
vout_V|{p}|0.98x,1.02x|1|30 mA, VIN = VOUT + 1 V, 25 C
load_regulation_mV_A|{p}|/{l}/|1/.099|1 to 100 mA|mV
line_regulation_mV_V|{p}|/0.05/|10*V|40 mA, VIN from VOUT + 1 V to 6.0 V|%/V
quiescent_uA|{p}|/{q}/|1|VIN = VOUT + 1 V
dropout@0.1|{p}|/{a}/|1|output 2 % low
dropout@0.2|{p}|/{b}/|1|output 2 % low
psrr@1000|{p}|/65/|1|10 mA, VIN = VOUT + 1 V, 1 Vpp
psrr@10000|{p}|/57/|1|100 mA, VIN = VOUT + 1 V, 1 Vpp
en_high_V|{p}|1.0//|1|enabled
en_low_V|{p}|//0.5|1|disabled"""+('\ncurrent_short_A|6|14/28/50|0.001|VIN 4.3 V, output at 0 V' if v==3.3 else ''))
  for k,v,p,i,l,q,a,b in (('18',1.8,4,250,9,50,200,400),('28',2.8,5,350,7,60,110,220),('30',3.0,5,350,8,60,100,210),('33',3.3,6,350,9,50,120,260))],
 gaps=dict(tj_max_C='the sheet gives an operating temperature of -40 to 150 C as an absolute maximum and does not say of what (p. 4)',theta_ja_K_W='the sheet gives a power rating of 250 mW only (p. 4)',current_limit_A='the sheet gives only a typical maximum output current and, for the 3.3 V version, the short-circuit current',
  ground_current_vs_current='the sheet gives one value, with no load named',cout_min_uF='the sheet states no minimum; it is characterised with 1 uF',cout_esr_mohm='the sheet states no limit; it asks for a ceramic capacitor (p. 1)'))

fam(file='C427602',maker='Microne',family='ME6217',rev='V02',pins='VIN VSS CE NC VOUT',pkg=('SOT-23-5',8,None,NOLAND),drawn='2.9 1.6 1.1',
 summary='800 mA CMOS low-dropout regulator with enable, {out}, 2.0-6.5 V input, 100 uA quiescent current',
 rows='''ambient_max_C|2|//85|1|operating ambient temperature, from -40 C
vin_V|4|2.0//6.5|1|input voltage
vin_abs_max_V|2|//7.0|1|input voltage
iout_max_A|4|/800/|0.001|VIN from VOUT + 1 V; guaranteed by design
vout_V|4|0.99x,1.01x|1|100 mA, VIN = VOUT + 1 V, 25 C
load_regulation_mV_A|4|/10/50|1/.299|1 to 300 mA|mV
line_regulation_mV_V|4|/0.1/0.3|10*V|100 mA, VIN from VOUT + 0.5 V to 6.5 V|%/V
quiescent_uA|4|/100/130|1|no load
current_short_A|4|/350/|0.001|output at 0 V
cout_min_uF|6|4.7//|1|recommended against oscillation
cout_esr_mohm|6|//0.5|1000|recommended against oscillation|ohm
en_high_V|4|1.5//|1|enabled
en_low_V|4|//0.3|1|disabled''',
 parts=[dict(mpn=f'ME6217C{k}M5G',printed='ME6217',order='The sheet gives the code by its selection guide (p. 1).',v=v,rows=f'dropout@0.3|4|{d}|1|output 2 % low\npsrr@1000|4|/{r}/|1|100 mA, VIN 6 V, 0.5 Vrms',figures=g,gaps={} if g else dict(dropout_vs_current='the figure is of the 5.0 V version')) for k,v,d,r,g in (('18',1.8,'/200/260',70,[]),('33',3.3,'/100/180',65,[]),
  ('50',5.0,'/100/180',65,[eyes('dropout',7,'(2) Output current vs. dropout voltage, ME6217C50P5G','25 C','0.1:30 0.2:62 0.3:95 0.4:128 0.5:162 0.6:196 0.7:236 0.8:300',('linear',0,.8),('linear',0,350),uncertainty='read by eye from the figure, about 6 mV; the axis is printed in V and must be mV')]))],
 gaps=dict(tj_max_C='the sheet gives an operating range of -40 to 85 C and no junction limit (p. 2)',theta_ja_K_W='the sheet gives no thermal resistance',current_limit_A='the sheet gives only the short-circuit current',ground_current_vs_current='the sheet gives the no-load value only',psrr_vs_frequency='the sheet has no figure of the rejection'))

fam(file='C35259',maker='Microne',family='ME6206',rev='Ver 12',pins='VSS VOUT VIN',
 summary='300 mA CMOS low-dropout regulator, {out}, up to 6 V input, 8 uA quiescent current',
 rows='''ambient_max_C|2|//85|1|operating ambient temperature, from -25 C
vin_abs_max_V|2|//6.5|1|input voltage''',
 parts=[dict(mpn=f'ME6206A{k}{c}G',printed='ME6206A'+k,order='The sheet gives the code without the final G; distributors list it with the letter.',v=v,pkg=pk,drawn=b,rows=f"""vin_V|{p}|//6|1|input voltage
iout_max_A|{p}|/{i}/|0.001|VIN = VOUT + 1 V
vout_V|{p}|0.98x,1.02x|1|10 mA, VIN = VOUT + 1 V, 25 C
load_regulation_mV_A|{p}|/{l}/|1/{dl}|1 to {'100' if v>2 else '80'} mA|mV
line_regulation_mV_V|{p}|/{r}/|10*V|VIN from VOUT + 1 V to 6 V|%/V
quiescent_uA|{p}|/{q}/|1|VIN = VOUT + 1 V
dropout@{x1}|{p}|/180/|1|output 2 % low
dropout@{x2}|{p}|/{d2}/|1|output 2 % low
psrr@1000|{p}|/{s}/|1|10 mA, VIN = VOUT + 1 V, 1 Vpp
current_short_A|{p}|/{sh}/|0.001|VIN = VOUT + 1.5 V, output at 0 V
current_limit_A|{p}|/{li}/|0.001|25 C""",figures=[eyes('dropout',7,'(3) Dropout voltage vs. output current, ME6206A30','25 C','0:0 0.04:75 0.08:161 0.12:228 0.16:307 0.2:385',('linear',0,.2),('linear',0,450),uncertainty='read by eye from the figure, about 8 mV')] if v==3 else [])
  for c,pk,b in (('M3',('SOT-23-3',8,None,NOLAND),'2.9 1.5 1.1'),('X',('SOT-23',9,None,NOLAND),'2.90 1.30 1.05')) for k,v,p,i,l,dl,r,q,x1,x2,d2,s,sh,li in (('18',1.8,3,120,12,.079,'0.1',7,.02,.05,360,45,25,400),('30',3.0,4,300,14,.099,'0.03',8,.08,.2,380,50,30,500),('33',3.3,5,300,14,.099,'0.03',9,.08,.2,380,50,30,500))],
 gaps=dict(tj_max_C='the sheet gives an operating range of -25 to 85 C and no junction limit (p. 2)',theta_ja_K_W='the sheet gives a power rating of 300 mW only (p. 2)',ground_current_vs_current='the sheet gives one value, with no load named',psrr_vs_frequency='the sheet has no figure of the rejection',
  cout_min_uF='the sheet states no minimum; it is characterised with 1 uF',cout_esr_mohm='the sheet states no limit'))


fam(file='C117478',maker='Torex Semiconductor',family='XC6221',rev='ETR0328_015',pins='VIN VSS CE NC VOUT',pkg=('SOT-25 (SOT-23-5)',19,None,'the sheet has land patterns for the USP-4 and USPN-4 only (p. 20)'),drawn='2.9 1.6 1.1',
 summary='200 mA CMOS low-dropout regulator with enable, {out}, 1.6-6.0 V input, 25 uA quiescent current',
 rows='''ambient_max_C|4|//85|1|operating ambient temperature, from -40 C
vin_V|5|1.6//6.0|1|input voltage
vin_abs_max_V|4|-0.3//6.5|1|input voltage
iout_max_A|5|200/250/|0.001|VIN = VOUT + 1.0 V
line_regulation_mV_V|5|/0.01/0.20|10*V|10 mA, up to 6.0 V|%/V
load_regulation_mV_A|5|/10/40|1/.0999|0.1 to 100 mA|mV
quiescent_uA|5|/25/50|1|VIN = VOUT + 1.0 V
current_limit_A|5|200/250/|0.001|25 C
current_short_A|5|/30/|0.001|output shorted to VSS
psrr@1000|5|/70/|1|30 mA, VIN = VOUT + 1.0 V, 0.5 Vpp
en_high_V|5|1.2//6.0|1|enabled
en_low_V|5|//0.3|1|disabled''',
 parts=[dict(mpn=f'XC6221{a}{k}2MR-G',printed='XC6221'+a,order='The sheet builds the code from its ordering table (p. 3).',v=v,rows=f'vout_V|{p}|{lo}/{v:.2f}/{hi}|1|standard accuracy, 10 mA, 25 C\ndropout@0.1|{p}|{d}|1|output 2 % low\ncout_min_uF|8|{c}//|1|needed for phase compensation, except in the USPN-4',figures=g,gaps=x,notes=[n])
  for a,n in (('A','No pull-down at CE and no output discharge.'),('B','No pull-down at CE; the output is discharged through 780 ohm typ when disabled (p. 5).'))
  for k,v,p,lo,hi,d,c,g,x in (('13',1.3,6,'1.2700','1.3300','/230/410','2.2',[],dict(psrr_vs_frequency='the figures are of the 1.8 and 3.0 V versions',dropout_vs_current='the figures are of the 1.8 and 3.0 V versions')),
   ('18',1.8,6,'1.7700','1.8300','/125/210','1.0',[eyes('dropout',13,'(3) Dropout voltage vs. output current, XC6221x182','25 C','0:0 0.05:62 0.1:123 0.15:187 0.2:247',('linear',0,.2),('linear',0,400),uncertainty='read by eye from the figure, about 5 mV'),
      eyes('psrr',18,'(11) Ripple rejection rate, XC6221x182','VIN 2.8 V, 0.5 Vpp, 30 mA, 25 C','10:72.5 100:73 300:73 600:71 1000:70 2000:66 5000:64 10000:60.5 30000:49 60000:42 100000:38.5 200000:34.5 280000:32 400000:37 580000:54 700000:45 1000000:38',*HZ(10,1e6,80),uncertainty=BYEYE)],{}),
   ('30',3.0,7,'2.9400','3.0600','/80/140','1.0',[eyes('dropout',13,'(3) Dropout voltage vs. output current, XC6221x302','25 C','0:0 0.05:39 0.1:79 0.15:117 0.2:156',('linear',0,.2),('linear',0,400),uncertainty='read by eye from the figure, about 5 mV'),
      eyes('psrr',18,'(11) Ripple rejection rate, XC6221x302','VIN 4.0 V, 0.5 Vpp, 30 mA, 25 C','10:69.5 100:71 500:70.3 900:70 1500:68 3000:63 10000:53.5 20000:47 50000:38 100000:32.5 170000:29 250000:33 400000:45 600000:58 750000:48 1000000:39',*HZ(10,1e6,80),uncertainty=BYEYE)],{}),
   ('33',3.3,7,'3.2340','3.3660','/80/140','1.0',[],dict(psrr_vs_frequency='the figures are of the 1.8 and 3.0 V versions',dropout_vs_current='the figures are of the 1.8 and 3.0 V versions')))],
 gaps=dict(tj_max_C='the sheet gives an ambient range of -40 to 85 C; the dissipation is rated to 125 C (p. 22)',theta_ja_K_W='166.67 K/W for the SOT-25 on a 40 x 40 mm board stands in a picture on p. 22, not in the text',ground_current_vs_current='the sheet gives one value, with no load named',cout_esr_mohm='the sheet states no limit; it asks for a low-ESR ceramic capacitor'))

fam(file='C67402',maker='MaxLinear (Exar)',family='SPX1117',rev='Rev. 2.1.0',tab='VOUT',pkg=('SOT-223',9,None,NOLAND),drawn='6.30/6.70 3.30/3.70 1.50/1.70',
 summary='800 mA bipolar low-dropout regulator, 1.1 V dropout, {out}, up to 20 V input',
 rows='''vin_abs_max_V|2|//20|1|input supply voltage
tj_max_C|2|-40//125|1|operating junction temperature range
iout_max_A|2|//800|0.001|range over which the output voltage is specified
dropout@0.1|2|/1.00/1.20|1000|VOUT 1 % low, over the junction temperature range|V
dropout@0.5|2|/1.05/1.25|1000|VOUT 1 % low, over the junction temperature range|V
dropout@0.8|2|/1.10/1.30|1000|VOUT 1 % low, over the junction temperature range|V
current_limit_A|2|1.0/1.5/2.0|1|VIN - VOUT 5 V
psrr@120|2|60/75/|1|VIN - VOUT 2 V, 1 Vpp
cout_min_uF|6|2.2//|1|tantalum or ceramic; 10 uF for aluminium
cout_esr_mohm|6|//0.5|1000|recommended value|ohm''',
 parts=[dict(mpn='SPX1117M3-L/TR',pins='ADJ VOUT VIN',rows='vin_minus_vout_V|2|//18.8|1|absolute maximum input to output voltage\nvout_V|7|1.25//15|1|adjustment range\nreference_V|2|1.225/1.250/1.270|1|5 to 800 mA, VIN - VOUT 1.4 to 10 V, over the junction temperature range\nadjust_current_uA|2|/50/120|1|over the junction temperature range',
   equations=dict(output_setting=dict(expr='V_OUT = V_REF*(R1 + R2)/R1 + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 7',check='R1 240 ohm, R2 390 ohm: 1.25*2.625 + 0.0195 = 3.30 V (computed)')),
   figures=[eyes('psrr',7,'Fig. 20 ripple rejection','VIN 3.3 V, VOUT 1.8 V (adjustable), 200 mA','10:70 100:85 1000:70 10000:58 100000:50 200000:28 300000:35 500000:35',*HZ(10,1e6,90),uncertainty='the marked points, read by eye, about 1 dB')],
   gaps=dict(vin_V='the sheet specifies the input-to-output difference; see dropout_mV and vin_minus_vout_V',line_regulation_mV_V='3 mV typ and 7 mV max up to 12 V (p. 2): in mV/V it depends on the output that is set',load_regulation_mV_A='6 mV typ and 12 mV max from 5 to 800 mA (p. 2): in mV/A it depends on the output that is set',quiescent_uA=LMQ,ground_current_vs_current=LMQ)),
  *[dict(mpn=f'SPX1117M3-L-{k}/TR',v=v,pins='GND VOUT VIN',rows=f'vin_V|2|//{hi}|1|end of the range of the output voltage specification\nvout_V|2|{o}|1|over the junction temperature range\nline_regulation_mV_V|2|/3/7|1/(10.5-V)|VIN from VOUT + 1.5 V to 12 V, 5 mA|mV\nload_regulation_mV_A|2|/6/12|1/.795|5 to 800 mA, over the junction temperature range|mV\nquiescent_uA|2|/5/10|1000|over the junction temperature range|mA',figures=[eyes('dropout',4,'Fig. 5 dropout voltage vs. output current','SPX1117M3-L-3-3, 25 C','0.1:1040 0.3:1050 0.5:1060 0.6:1075 0.7:1090 0.8:1115 0.9:1150 1.0:1190',('linear',0,1),('linear',900,1300),uncertainty='read by eye from the figure, about 10 mV')] if v==3.3 else [],
   gaps=dict(ground_current_vs_current='the sheet gives one value, with no load named',psrr_vs_frequency='Fig. 20 is of the adjustable version'))
   for k,v,o,hi in (('1-8',1.8,'1.764/1.800/1.836',10),('2-5',2.5,'2.450/2.500/2.550',10),('3-3',3.3,'3.234/3.300/3.366',10),('5-0',5.0,'4.900/5.000/5.100',12))]],
 notes=['The junction-to-ambient resistance is 46 to 85 K/W by copper area (p. 8 Table 1, a picture).'],
 gaps=dict(theta_ja_K_W='46 to 85 K/W by copper area, in a table that is a picture (p. 8)'))

fam(file='C665666',maker='Analog Devices (Linear Technology)',family='LT1962',rev='1962fb',pkg=('MSOP-8 (MS8)',16,dual(8,4.211,.65,.889,.42),'0.889 0.42 5.10 0.65'),drawn='3.00 3.00 0.86',
 summary='300 mA micropower low-noise low-dropout regulator with shutdown, {out}, up to 20 V input, 30 uA quiescent current',
 rows='''vin_abs_max_V|2|-20//20|1|IN pin voltage; the input-to-output difference is limited to 20 V as well
tj_max_C|2|-40//125|1|operating junction temperature range
theta_ja_K_W|2|/125/|1|MS8
iout_max_A|2|//300|0.001|range over which the output voltage is specified
dropout@0.01|3|/0.10/0.21|1000|typ 25 C, max over temperature; 0.15 V max at 25 C|V
dropout@0.05|3|/0.15/0.28|1000|typ 25 C, max over temperature; 0.20 V max at 25 C|V
dropout@0.1|3|/0.18/0.33|1000|typ 25 C, max over temperature; 0.24 V max at 25 C|V
dropout@0.3|3|/0.27/0.43|1000|typ 25 C, max over temperature; 0.33 V max at 25 C|V
ground@0|3|/30/75|1|VIN = VOUT, over temperature
ground@0.001|3|/65/120|1|VIN = VOUT, over temperature
ground@0.05|3|/1.1/1.6|1000|VIN = VOUT, over temperature|mA
ground@0.1|3|/2/3|1000|VIN = VOUT, over temperature|mA
ground@0.3|3|/8/12|1000|VIN = VOUT, over temperature|mA
psrr@120|3|55/65/|1|VIN - VOUT 1.5 V, 0.5 Vpp, 300 mA
current_limit_A|3|320//|0.001|VIN = VOUT + 1 V, output 0.1 V low, over temperature
current_short_A|3|/700/|0.001|VIN 7 V, output at 0 V
cout_min_uF|11|3.3//|1|recommended to prevent oscillations
cout_esr_mohm|11|//3|1000|recommended for 3.3 uF|ohm
en_high_V|3|/0.8/2|1|threshold, off to on
en_low_V|3|0.25/0.65/|1|threshold, on to off''',
 figures=[at('dropout',4,0,(300.0003,400.129),(299.63,280.97),'25 C','Typical dropout voltage'),
  at('ground',8,2,(299.9898,8.0024),(298.85,5.9733),'VIN = VOUT + 1 V','GND pin current vs. load current',scale=(.001,1000)),
  eyes('psrr',9,'Input ripple rejection','300 mA, VIN = VOUT + 1 V, 50 mVrms, 10 uF, no bypass capacitor','10:60 100:61.5 200:60 500:52 1000:46 3000:38 6000:35 10000:38 22000:44 50000:40 100000:34 300000:27 1000000:22',*HZ(10,1e6,80),uncertainty=BYEYE)],
 parts=[dict(mpn='LT1962EMS8#TRPBF',pins='OUT ADJ BYP GND SHDN NC NC IN',rows='vin_V|2|2.3//20|1|the minimum operating voltage is 1.8 V typ and 2.3 V max at 300 mA\nvout_V|11|1.22//20|1|adjustment range\nreference_V|3|1.190/1.220/1.250|1|1 to 300 mA, VIN 2.3 to 20 V, over temperature',
   equations=dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R2/R1) + I_ADJ*R2, R2 from OUT to ADJ, R1 from ADJ to ground, V_ADJ 1.22 V, I_ADJ 30 nA',loc='p. 12 Figure 2',check='R1 249 kohm, R2 422 kohm: 1.22*2.695 + 0.0127 = 3.30 V (computed)')),
   gaps=dict(line_regulation_mV_V='1 mV typ and 5 mV max from 2 to 20 V at the ADJ pin (p. 3): it rises with the output that is set',load_regulation_mV_A='2 mV typ and 6 mV max from 1 to 300 mA at the ADJ pin (p. 3): it rises with the output that is set')),
  *[dict(mpn=f'LT1962EMS8-{k}#TRPBF',v=v,pins='OUT SENSE BYP GND SHDN NC NC IN',rows=f'vin_V|2|{a}//20|1|range of the output voltage specification\nvout_V|2|{o}|1|1 to 300 mA, over temperature\nline_regulation_mV_V|3|/1/5|1/{20-v-.5:g}|VIN from {v+.5:g} to 20 V, 1 mA, over temperature|mV\nload_regulation_mV_A|3|{l}|1/.299|1 to 300 mA, typ 25 C, max over temperature|mV')
   for k,v,a,o,l in (('1.8',1.8,2.8,'1.755/1.800/1.845','/4/18'),('2.5',2.5,3.5,'2.435/2.500/2.565','/5/25'),('3.3',3.3,4.3,'3.220/3.300/3.380','/7/33'),('5',5.0,6,'4.875/5.000/5.125','/12/50'))]])


fam(file='C5329418',maker='Diodes Incorporated',family='AP7370',rev='DS41820 Rev. 2 -3',
 summary='300 mA low-dropout regulator, {out}, 3.2-18 V input, 1.5 uA quiescent current',
 rows='''vin_V|2|3.2//18|1|recommended operating conditions
vin_abs_max_V|2|//20|1|supply input voltage
tj_max_C|2|-40//125|1|recommended operating conditions
line_regulation_mV_V|3|/0.05/|10*V|10 mA, up to 18 V|%/V
quiescent_uA|3|/1.5/2.5|1|no load, TA -40 to 85 C''',
 parts=[dict(mpn=f'AP7370-{k}{c}',printed='AP7370-XX'+c,v=v,pins=p,pkg=pk,drawn=b,**({'tab':'GND'} if c=='Y-13' else {}),
   rows=th+'\n'+('vout_V|3|99%,101%|1|TA -40 to 85 C, 10 mA\niout_max_A|3|//300|0.001|range of the load regulation, VIN = VOUT + 2 V\nload_regulation_mV_A|3|/0.5/|10*V/.299|1 to 300 mA, VIN = VOUT + 2 V|%\ncurrent_limit_A|3|350//|0.001|output 2 % low, VIN = VOUT + 2.5 V\nground@0.3|3|/250/300|1|TA -40 to 85 C' if v>2.5 else 'vout_V|3|98%,102%|1|TA -40 to 85 C, 10 mA\niout_max_A|3|//150|0.001|range of the load regulation, VIN = VOUT + 3 V\nload_regulation_mV_A|3|/0.5/|10*V/.149|1 to 150 mA, VIN = VOUT + 3 V|%\ncurrent_limit_A|3|200//|0.001|output 2 % low, VIN = VOUT + 3 V\nground@0.15|3|/250/300|1|TA -40 to 85 C')+(f'\ndropout@0.1|3|{d}|1|output 2 % low, TA -40 to 85 C' if d else ''),
   figures=g,gaps={} if g else dict(dropout_mV='valid only from 2.8 V up because of the least input voltage (p. 3 note 6)',dropout_vs_current='valid only from 2.8 V up because of the least input voltage (p. 3 note 6)',ground_current_vs_current='the figures are of the 3.3 and 5 V versions',psrr_dB='the figure is of the 3.3 V version'))
  for c,p,pk,b,th in (('SA-7','GND VOUT VIN',('SOT-23',15,[['1',-1.0,-.95,.9,.8],['2',-1.0,.95,.9,.8],['3',1.0,0,.9,.8]],'2.0 0.8 1.35 0.9 2.9'),'2.80/3.00 1.20/1.40 0.890/1.00','theta_ja_K_W|2|/205/|1|SOT23\ntheta_jc_K_W|2|/37/|1|SOT23'),
    ('Y-13','VOUT GND VIN',('SOT-89',14,None,'the middle land of the pattern on p. 15 is not a rectangle'),'4.40/4.60 2.40/2.60 1.40/1.60','theta_ja_K_W|2|/126/|1|SOT89\ntheta_jc_K_W|2|/26/|1|SOT89'),
    ('W5-7','VIN GND NC NC VOUT',('SOT-25 (SOT-23-5)',15,dual(5,2.4,.95,.8,.55,left=3),'3.20 1.60 0.55 0.80 2.40 0.95'),'2.90/3.10 1.50/1.70 1.00/1.40','theta_ja_K_W|2|/155/|1|SOT25\ntheta_jc_K_W|2|/23/|1|SOT25'))
  for k,v,d,g in (('18',1.8,None,[]),('33',3.3,'/500/600',[eyes('dropout',5,'Dropout voltage vs output current (VOUT = 3.3 V)','25 C','0.005:110 0.02:155 0.05:245 0.1:460 0.15:690 0.2:915 0.25:1180 0.3:1430',('linear',0,.3),('linear',0,1800),uncertainty='read by eye from the figure, about 25 mV'),
      eyes('ground',7,'Ground current vs output current (VIN = 5.3 V, VOUT = 3.3 V)','VIN 5.3 V','0:1.5 0.02:37 0.03:45 0.06:67 0.1:95 0.15:125 0.2:152 0.24:180 0.28:212 0.3:248',('linear',0,.3),('linear',0,330),uncertainty='read by eye from the figure, about 5 uA'),
      eyes('psrr',8,'PSRR vs frequency','VIN 5.3 V, 0.5 Vpp, VOUT 3.3 V, 10 mA','10:78 20:77 100:62 300:52 1000:45 3000:38 10000:28 20000:20 50000:6 100000:17 200000:27',('log',10,2e5),('linear',0,100),uncertainty=BYEYE)]),
    ('50',5.0,'/450/550',[eyes('dropout',5,'Dropout voltage vs output current (VOUT = 5 V)','25 C','0.01:110 0.05:220 0.1:360 0.15:520 0.2:710 0.25:890 0.3:1080',('linear',0,.3),('linear',0,1800),uncertainty='read by eye from the figure, about 25 mV'),
      eyes('ground',7,'Ground current vs output current (VIN = 7 V, VOUT = 5 V)','VIN 7 V','0:1.5 0.02:33 0.03:45 0.06:68 0.1:95 0.15:123 0.2:153 0.24:175 0.28:202 0.3:220',('linear',0,.3),('linear',0,330),uncertainty='read by eye from the figure, about 5 uA')])) if (k,c) not in (('18','W5-7'),('18','Y-13'))],
 notes=['The sheet is marked not recommended for new design, use AP7375.','The current limit falls with the input voltage: about 390 mA at 5.3 V, 200 mA at 10 V and 80 mA at 18 V for the 3.3 V version (p. 5 figure).'],
 gaps=dict(psrr_dB='no table value; the figure is of the 3.3 V version',psrr_vs_frequency='the figure is of the 3.3 V version',cout_min_uF='the sheet states no minimum; it is characterised with 1 uF',cout_esr_mohm='the sheet states no limit; it is compatible with low-ESR ceramic capacitors (p. 1)'))


LMGAP = lambda p,line,load,cout,**k:dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',
  dropout_mV='the table gives no dropout; dropout_vs_current is read from the figure',current_limit_A='iout_max_A holds the current at which the part limits',
  line_regulation_mV_V=f'{line} (p. {p}): in mV/V it depends on the output that is set',load_regulation_mV_A=f'{load} (p. {p}): in mV/A it depends on the output that is set',
  quiescent_uA=LMQ,ground_current_vs_current=LMQ,**cout,**k)
LMOUT = lambda p:dict(cout_min_uF=f'the sheet calls the part stable without an output capacitor and advises 1 uF tantalum or 25 uF aluminium against ringing (p. {p})',cout_esr_mohm=f'the sheet calls the part stable without an output capacitor (p. {p})')
TO220 = lambda page:('TO-220-3 (case 221AB)',page,None,'through-hole package')
fam(file='lm337',at='onsemi',maker='onsemi',family='LM337',polarity='N',rev='October, 2021 - Rev. 11',pins='ADJ IN OUT',tab='IN',
 summary='1.5 A adjustable negative bipolar regulator, {out} -1.2 to -37 V, 3-40 V from input to output',
 rows='''vin_minus_vout_V|2|3.0//40|1|range over which the reference voltage is specified
vout_V|1|1.2//37|1|adjustment range
reference_V|2|1.20/1.25/1.30|1|10 mA to the maximum current, over the operating temperature range
iout_min_mA|2|/2.5/10|1|up to 40 V across the part; 1.5 typ and 6.0 max up to 10 V
iout_max_A|2|/1.5/2.2|1|up to 15 V across the part, T package
adjust_current_uA|2|/65/100|1|over the operating temperature range
psrr@120|2|/60/|1|VOUT -10 V, no capacitor at ADJ; 66 min and 77 typ with 10 uF
cout_min_uF|7|1.0//|1|tantalum; or 10 uF of aluminium; necessary for stability''',
 figures=[eyes('dropout',5,'Figure 8 dropout voltage','VOUT -5 V, 25 C; one point from each of the five curves over temperature','0.02:1590 0.2:1700 0.5:1920 1.0:2130 1.5:2380',('linear',0,1.5),('linear',0,3000),uncertainty='read by eye from the figure, about 40 mV'),
  eyes('psrr',6,'Figure 13 ripple rejection versus frequency','VIN -15 V, VOUT -10 V, 500 mA, 25 C, without capacitor at ADJ','10:62 100:54 1000:46 3000:41 10000:35 100000:22.5 1000000:10',*HZ(10,1e7),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 2 gives 60 dB typical at 120 Hz without a capacitor at ADJ, Figure 13 on p. 6 shows about 54 dB at 100 Hz.',used='both, as printed: psrr_dB holds the table, the curve the figure')],
 notes=NEG,
 parts=[dict(mpn=m,pkg=pk,body=b,rows=f'tj_max_C|2|{lo}//125|1|LM337{"B" if lo else ""}\ntheta_ja_K_W|2|/{ja}/|1|junction to ambient\ntheta_jc_K_W|2|/{jc}/|1|junction to case',
   equations=dict(output_setting=dict(expr='|V_OUT| = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 65 uA typ',loc='p. 7 basic circuit operation',check='R1 120 ohm, R2 1000 ohm: 1.25*(1 + 8.333) + 0.065 = 11.73 V (computed)')))
  for m,lo,ja,jc,pk,b in (('LM337D2TR4G',0,70,'5.0',D2PAK3(10),'9.804/10.236 9.042/9.347 4.318/4.572'),('LM337BD2TR4G',-40,70,'5.0',D2PAK3(10),'9.804/10.236 9.042/9.347 4.318/4.572'),
   ('LM337TG',0,65,'5.0',TO220(9),'9.66/10.28 14.48/15.75 4.07/4.82'),('LM337BTG',-40,65,'5.0',TO220(9),'9.66/10.28 14.48/15.75 4.07/4.82'))],
 gaps=LMGAP(2,'0.07 %/V max over temperature','70 mV max up to 5 V and 1.5 % above, over temperature',dict(cout_esr_mohm='no number; the text warns that ceramic and other low-ESR capacitors can make the part unstable (p. 7)')))

fam(file='lm317l',at='onsemi',maker='onsemi',family='LM317L',rev='March, 2026 - Rev. 15',
 summary='100 mA bipolar regulator, {out} 1.2-37 V, 3-40 V from input to output',
 rows='''vin_minus_vout_V|3|3.0//40|1|range over which the reference voltage is specified
vout_V|1|1.2//37|1|adjustment range
reference_V|3|1.20/1.25/1.30|1|between OUT and ADJ, 10 to 100 mA, over the operating temperature range
iout_min_mA|3|/3.5/10|1|VIN - VOUT 40 V, minimum load for regulation
iout_max_A|3|100/200/|0.001|VIN - VOUT up to 6.25 V, Z package; 20 mA typ at 40 V
adjust_current_uA|3|/50/100|1|over the operating temperature range
psrr@120|3|60/80/|1|VOUT 1.2 V''',
 figures=[eyes('dropout',5,'Figure 9 dropout voltage','25 C; one point from each of the two curves over temperature','0.005:1470 0.1:1890',('linear',0,.1),('linear',0,2500),uncertainty='read by eye from the figure, about 30 mV'),
  eyes('psrr',6,'Figure 11 ripple rejection versus frequency','VIN 5 V with 1 V of ripple, VOUT 1.25 V, 40 mA','15:70 30:78 60:82 150:83.5 1000:81.5 5000:79 10000:76 20000:70 30000:60 60000:48 100000:41 300000:28',*HZ(10,1e6),uncertainty=BYEYE)],
 parts=[dict(mpn=m,pkg=pk,pins=pn,equations=LM317SET,rows=f'tj_max_C|10|{lo}//125|1|ordering table\ntheta_ja_K_W|2|/{ja}/|1|junction to ambient\ntheta_jc_K_W|2|/{jc}/|1|junction to case',**bd)
  for m,lo,ja,jc,pk,pn,bd in (
   *((m,lo,180,45,('SOIC-8 (case 751)',15,dual(8,5.5,1.27,1.52,.6),'7.0 4.0 1.52 0.6 1.270'),'VIN VOUT VOUT ADJ NC VOUT VOUT NC',dict(body='4.80/5.00 3.80/4.00 1.35/1.75')) for m,lo in (('LM317LDR2G',0),('LM317LBDR2G',-40))),
   *((m,lo,160,83,TO92(12),'ADJ VOUT VIN',dict(drawn='4.90 3.90 8.00')) for m,lo in (('LM317LZRAG',0),('LM317LBZRAG',-40))))],
 gaps=LMGAP(3,'0.07 %/V max over temperature','70 mV max up to 5 V and 1.5 % above, over temperature',LMOUT(7)))

fam(file='lm317m',at='onsemi',maker='onsemi',family='LM317M',rev='December, 2024 - Rev. 27',pins='ADJ VOUT VIN',tab='VOUT',
 summary='500 mA bipolar regulator, {out} 1.2-37 V, 3-40 V from input to output',
 figures=[eyes('dropout',7,'Figure 10 dropout voltage','25 C; one point from each of the two curves over temperature','0.1:1880 0.5:2075',('linear',0,.5),('linear',0,2500),uncertainty='read by eye from the figure, about 30 mV'),
  eyes('psrr',7,'Figure 12 ripple rejection versus frequency','VIN 5 V with 1 V of ripple, VOUT 1.25 V, 40 mA','17:71 30:77 60:81 200:83 1000:81.5 5000:80 10000:77 20000:70 30000:59 60000:50 100000:43 300000:28',*HZ(10,1e6),uncertainty=BYEYE)],
 rows='',
 parts=[dict(mpn=m,pkg=pk,**({'drawn':b} if 'ST' in m else {'body':b}),equations=LM317SET,rows=f'''vin_minus_vout_V|{p}|3.0//40|1|range over which the reference voltage is specified
vout_V|1|1.2//37|1|adjustment range
reference_V|{p}|{r}|1|between OUT and ADJ, 10 mA to 0.5 A, over the operating temperature range
iout_min_mA|{p}|/3.5/10|1|VIN - VOUT 40 V, minimum load for regulation
iout_max_A|{p}|0.5/0.9/|1|VIN - VOUT up to 15 V
adjust_current_uA|{p}|/50/100|1|over the operating temperature range
psrr@120|{p}|/65/|1|VOUT 10 V, no capacitor at ADJ
tj_max_C|{p}|{lo}//125|1|operating junction temperature range
theta_ja_K_W|2|/{ja}/|1|junction to ambient
theta_jc_K_W|2|/{jc}/|1|junction to case''',gaps=dict(line_regulation_mV_V=f'a limit in %/V over temperature (p. {p}): in mV/V it depends on the output that is set',load_regulation_mV_A=f'a limit in mV up to 5 V and in % above (p. {p}): in mV/A it depends on the output that is set'))
  for m,p,r,lo,ja,jc,pk,b in (
   *((m,p,r,lo,92,5.0,('TO-252 (DPAK, case 369C)',16,DPAK_ON[2],''),'6.54 6.10 2.28') for m,p,r,lo in (('LM317MDTRKG',3,'1.20/1.25/1.30',0),('LM317MBDTRKG',3,'1.20/1.25/1.30',-40),('LM317MABDTRKG',4,'1.225/1.250/1.275',-40))),
   *((m,3,'1.20/1.25/1.30',lo,245,15,('SOT-223 (case 318E)',14,SOT223(3.15,2.0,1.5,3.15,2.0,3.8),''),'6.30/6.70 3.30/3.70 1.50/1.75') for m,lo in (('LM317MSTT3G',0),('LM317MBSTT3G',-40))),
   ('LM317MTG',3,'1.20/1.25/1.30',0,70,5.0,TO220(13),'9.66/10.28 14.48/15.75 4.07/4.82'))],
 gaps=LMGAP(3,'','',LMOUT(9)))

fam(file='ncp715',at='onsemi',maker='onsemi',family='NCP715',rev='August, 2024 - Rev. 8',
 summary='50 mA CMOS regulator, {out}, up to 24 V input, 3.2 uA ground current',
 rows='''vin_abs_max_V|3|-0.3//24|1|input voltage
cout_min_uF|2|0.47//|1|needed for stability
tj_abs_max_C|3|//150|1|absolute maximum''',
 parts=[dict(mpn=f'NCP715{c}{k}T{t}G',v=v,pins=pn,pkg=pk,drawn=b,
   rows=f'vin_V|{p}|{vi}//24|1|operating input voltage{", up to 10 mA; 3.0 V from 10 to 50 mA" if v<2 else ""}\nvout_V|{p}|{o}|1|1 to 50 mA\niout_max_A|1|//50|0.001|output current of the title\ncurrent_limit_A|{p}|{il}|0.001|printed as maximum output current\nline_regulation_mV_V|{p}|{ln}|1/{24-l0:g}|{l0:g} to 24 V, 1 mA|mV\nload_regulation_mV_A|{p}|{ld}|1/.05|0 to 50 mA|mV\nquiescent_uA|{p}|/3.2/4.2|1|0 to 50 mA, TA -40 to 85 C; 5.8 max at 24 V\nground@0.05|{p}|/3.2/4.2|1|0 to 50 mA, TA -40 to 85 C; 5.8 max at 24 V\npsrr@100000|{p}|/{ps}/|1|1 mA, 10 uF, 200 mVpp\ntheta_ja_K_W|3|/{ja}/|1|{w}'+(f'\ndropout@0.05|{p}|{d}|1|output 3 % low' if d else ''),
   figures=fg,gaps={} if d else dict(dropout_mV='not characterized for the 1.8 V version (p. 6 note 11)',dropout_vs_current='not characterized for the 1.8 V version (p. 6 note 11)',psrr_vs_frequency='not digitized for the 1.8 V version'))
  for c,t,pn,pk,b,ja,w in (('SQ',2,'NC GND NC IN OUT',('SC-70-5 (SC-88A, case 419A)',20,dual(5,1.9,.65,.5,.4,left=3),''),'1.80/2.20 1.15/1.35 0.80/1.10',390,'SC-70-5'),
    ('SN',1,'GND IN OUT NC NC',('SOT-23-5 (TSOP-5, case 483)',21,dual(5,2.4,.95,1.0,.7,left=3),''),'2.850/3.150 1.350/1.650 0.900/1.100',250,'TSOP-5'))
  for k,v,p,vi,o,il,l0,ln,ld,ps,d,fg in (('18',1.8,6,2.8,'1.764/1.8/1.836','100//200',3.0,'/3/','/10/',60,None,[]),
   ('25',2.5,7,3.5,'2.45/2.5/2.55','100//200',3.5,'/3/','/10/',60,'/260/450',[at('dropout',13,2,(49.8961,400.819),(49.896,254.62),'25 C','dropout voltage vs. output current, VOUT 2.5 V'),
     eyes('psrr',15,'Figure 24','VOUT 2.5 V, 50 mA','100:62 300:58.5 1000:49 2000:41.5 4000:33 6000:28.5 10000:27.5 20000:28 50000:31 100000:35 200000:42 400000:49 700000:57 1000000:64.5',*HZ(100,1e6),uncertainty=BYEYE)]),
   ('33',3.3,9,4.3,'3.234/3.3/3.366','100//200',4.3,'/3/10','/10/',60,'/230/350',[at('dropout',13,3,(49.8967,400.722),(49.897,216.75),'25 C','dropout voltage vs. output current, VOUT 3.3 V'),
     eyes('psrr',15,'Figure 25','VOUT 3.3 V, 50 mA','100:56 300:48 1000:37 2000:30 4000:23 6000:21.5 10000:23 50000:28 100000:33 200000:39 400000:46 700000:54 1000000:62',*HZ(100,1e6),uncertainty=BYEYE)]),
   ('50',5.0,10,6.0,'4.9/5.0/5.1','90//200',6.0,'/3/10','/10/30',56,'/230/350',[at('dropout',13,4,(49.9036,400.8249),(49.945,203.85),'25 C','dropout voltage vs. output current, VOUT 5.0 V'),
     eyes('psrr',15,'Figure 26','VOUT 5.0 V, 50 mA','100:56 300:52 1000:43 2000:36.5 4000:30 5000:29.5 10000:30.5 30000:30.5 60000:33 100000:35.5 200000:42 400000:50 700000:60 1000000:68',*HZ(100,1e6),uncertainty=BYEYE)]))],
 gaps=dict(cout_esr_mohm='the sheet asks for no minimum and gives no maximum; ceramic capacitors of 0.47 to 10 uF are stable (p. 18)',ground_current_vs_current='one limit for 0 to 50 mA is given'))

fam(file='ncp551',at='onsemi',maker='onsemi',family='NCP551',rev='January, 2026 - Rev. 20',pins='VIN GND EN NC VOUT',pkg=('SOT-23-5 (TSOP-5, case 483)',14,dual(5,2.4,.95,1.0,.7,left=3),''),drawn='2.850/3.150 1.350/1.650 0.900/1.100',
 summary='150 mA CMOS low-dropout regulator with enable, {out}, up to 12 V input, 4 uA quiescent current',
 rows='''vin_abs_max_V|2|0//12|1|input voltage
iout_max_A|3|150//|0.001|output 3 % below its value at 100 mA
load_regulation_mV_A|3|/40/65|1/.14|10 to 150 mA|mV
current_short_A|4|160/350/600|0.001|output shorted
quiescent_uA|3|/4.0/8.0|1|1 to 150 mA
theta_ja_K_W|2|/250/|1|100 mm2 of 1 oz copper
tj_max_C|2|//150|1|operating junction temperature in the maximum ratings
cout_min_uF|1|0.1//|1|stable with ceramic capacitors from this value
cout_esr_mohm|9|//3.0|1000|from a few mohm up|ohm
en_high_V|3|1.3//|1|enabled
en_low_V|3|//0.3|1|disabled''',
 parts=[dict(mpn=f'NCP551SN{k}T1G',v=v,rows=f'vin_V|3|//12|1|upper end of the line regulation test; the sheet has no operating range\nvout_V|3|{o}|1|10 mA, TA -40 to 85 C\nline_regulation_mV_V|3|/10/30|1/{11-v:g}|VIN from VOUT + 1 V to 12 V, 10 mA|mV\ndropout@0.01|3|{d}|1|output 3 % low',figures=fg,gaps={} if fg else dict(ground_current_vs_current='the figures are of the 2.8 and 3.3 V versions'))
  for k,v,o,d,fg in (('18',1.8,'1.728/1.8/1.872','/130/220',[]),('25',2.5,'2.400/2.5/2.600','/130/220',[]),
   ('28',2.8,'2.716/2.8/2.884','/40/150',[at('ground',6,0,(150.0006,3.35),(149.54,3.3009),'VOUT 2.8 V','ground pin current versus output current')]),
   ('33',3.3,'3.201/3.3/3.399','/40/150',[at('ground',6,1,(149.9972,3.45),(149.5,3.3988),'VOUT 3.3 V','ground pin current versus output current')]),('50',5.0,'4.850/5.0/5.150','/40/150',[]))],
 gaps=dict(psrr_dB='the sheet gives no ripple rejection',psrr_vs_frequency='the sheet gives no ripple rejection',dropout_vs_current='the figures are over temperature at up to 150 mA and were not digitized; the table gives 10 mA',current_limit_A='the sheet gives the short-circuit current only'))


_t7 = [f for f in F if f['file']=='tlv700'][0]
fam(**{**_t7,'pkg':('SC-70-5 (DCK0005A)',34,dual(5,2.2,.65,.95,.4,left=3),'0.95 0.4 2.2 0.65'),'drawn':'1.85/2.15 1.1/1.4 1.1',
 'rows':_t7['rows'].replace('/235.9/|1|DDC','/307.6/|1|DCK').replace('/61.9/|1|DDC','/79.1/|1|DCK'),
 'parts':[dict(p,mpn=p['mpn'].replace('DDCR','DCKR')) for p in _t7['parts']]})
_t7 = [f for f in F if f['file']=='tlv755p'][0]
fam(**{**_t7,'pins':'OUT GND EN IN','tab':'GND','drawn':'1.0 1.0 0.4',
 'pkg':('X2SON-4 (DQN0004A)',41,None,'the land pattern (p. 42) has four lands with a cut corner around a square pad turned by 45 degrees; rectangles do not describe it'),
 'rows':_t7['rows'].replace('/0.060/|1000|0.1 to 500 mA, DBV','/0.036/|1000|0.1 to 500 mA, DQN').replace("/231.1/|1|DBV, JEDEC board; 100.8 on the maker's evaluation board",'/168.4/|1|DQN, JEDEC board').replace('/118.4/|1|DBV, case top','/139.1/|1|DQN, case top; 88.4 at the pad'),
 'parts':[dict(p,mpn=p['mpn'].replace('DBVR','DQNR')) for p in _t7['parts'] if p['v']!=2.5]})
del _t7

fam(file='C73103',maker='Microchip Technology (Micrel)',family='MIC5365',rev='Revision 3.1',pins='VIN GND EN NC VOUT',
 summary='150 mA CMOS low-dropout regulator with enable, {out}, 2.5-5.5 V input, 29 uA ground current',
 rows='''vin_V|6|2.5//5.5|1|operating ratings
vin_abs_max_V|6|0//6|1|supply voltage
vout_V|6|±3%|1|TJ -40 to 125 C; 2 % at 25 C
iout_max_A|1|150//|0.001|guaranteed output current of the title page
line_regulation_mV_V|6|/0.02/0.3|10*V/(4.5-V)|VIN from VOUT + 1 V to 5.5 V, 0.1 mA|%
load_regulation_mV_A|6|/0.3/1|10*V/.1499|0.1 to 150 mA|%
ground@0|6|/29/39|1|VIN = VOUT + 1 V
psrr@1000|6|/80/|1|up to 1 kHz, 1 uF, 0.1 mA
psrr@10000|6|/65/|1|1 to 10 kHz, 1 uF, 0.1 mA
current_short_A|6|200/325/550|0.001|printed as current limit, output at 0 V
tj_max_C|6|-40//125|1|operating ratings
cout_min_uF|10|1//|1|needed for stability
en_high_V|6|1.2//|1|enabled
en_low_V|6|//0.2|1|disabled''',
 parts=[dict(mpn=f'MIC{s}-{v}{c}',v=v,pkg=pk,drawn=b,family='MIC'+s,
   rows=f'theta_ja_K_W|6|/{ja}/|1|{w}'+('' if v<2.5 else f'\ndropout@0.05|6|{"/55/110" if v>=2.8 else "/60/135"}|1|output 2 % low\ndropout@0.15|6|{"/155/310" if v>=2.8 else "/180/380"}|1|output 2 % low'),
   figures=[eyes('dropout',7,'Dropout Voltage vs. Load Current','VOUT 3.3 V, 1 uF','0.05:53 0.1:106 0.15:159',('linear',0,.15),('linear',0,160),uncertainty='read by eye from the figure, about 3 mV'),
     eyes('ground',7,'Ground Current vs. Load Current','VOUT 3.3 V, VIN 4.3 V, 1 uF','0:29.7 0.01:34.6 0.02:35.2 0.05:35.3 0.15:35.4',('linear',0,.15),('linear',28,40),uncertainty='read by eye from the figure, about 0.3 uA')] if v==3.3 else
     [eyes('psrr',7,'Power Supply Rejection Ratio','VOUT 2.5 V, VIN 3.5 V, 150 mA, 1 uF','10:61 100:61 1000:60 5000:58 10000:54 30000:46 100000:37 300000:28 1000000:17',*HZ(10,1e6,110),uncertainty='read by eye from the figure, about 3 dB')] if v==2.5 else [],
   notes=['The MIC5366 differs by the discharge switch at the output, 30 ohm typical when disabled (p. 6).'] if s=='5366' else [],
   gaps=dict(dropout_mV='for outputs below 2.5 V the 2.5 V minimum input sets the headroom (p. 6 note 7)',dropout_vs_current='for outputs below 2.5 V the 2.5 V minimum input sets the headroom (p. 6 note 7)') if v<2.5 else {})
  for s,c,vs in (('5365','YC5',(1.2,1.8,2.5,2.8,3.0,3.3)),('5365','YD5',(1.8,3.3)),('5366','YC5',(3.3,))) for v in vs
  for pk,b,ja,w in [(('SC-70-5 (C5)',18,None,NOLAND),'1.80/2.25 1.15/1.35 0.80/1.10','256.5','SC-70-5') if c=='YC5' else
     (('TSOT-23-5 (D5)',19,None,'the numbers of the land pattern (land 1.00, gap 2.60, overall 3.63 mm) do not add up'),'2.90 1.60 1.00',253,'Thin SOT23-5')]],
 gaps=dict(cout_esr_mohm='the sheet advises against high-ESR capacitors and gives no limit (p. 10)',psrr_vs_frequency='the figure is of the 2.5 V part (p. 7)',ground_current_vs_current='the figure is of the 3.3 V part (p. 7)',dropout_vs_current='the figure is of the 3.3 V part (p. 7)'))

fam(file='C12051',maker='STMicroelectronics',family='LD1086',rev='DocID6739 Rev 35',tab='OUT',summary='1.5 A bipolar low-dropout regulator, {out}, up to 30 V input',
 pkg=('TO-252 (DPAK)',27,[['1',-3.95,-2.286,2.8,1.5],['3',-3.95,2.286,2.8,1.5],['TAB',2.30,0,6.1,6.3]],''),drawn='6.40/6.60 6.00/6.20 2.20/2.40',
 rows='''vin_abs_max_V|7|//30|1|DC input voltage
tj_max_C|7|-40//125|1|operating junction temperature range
theta_ja_K_W|7|/100/|1|DPAK
theta_jc_K_W|7|/8/|1|DPAK''',
 figures=[eyes('dropout',18,'Figure 11 dropout voltage vs. output current','TJ 25 C','0.05:1100 0.5:1160 1:1220 1.5:1280',('linear',0,1.5),('linear',0,1500),uncertainty='read by eye from the figure, about 30 mV')],
 parts=[dict(mpn=f'LD1086DT{t}TR',v=v,pins='GND OUT IN',
   rows=f'''vin_V|{p}|{lo}//30|1|range over which the output voltage is specified at 1.5 A
vout_V|{p}|{o}|1|0 to 1.5 A, TA -40 to 125 C
iout_max_A|{p}|0//1.5|1|range of the output voltage and load regulation rows
line_regulation_mV_V|{p}|{ln}|1/{dv}|0 mA, over the input range of the row, TA -40 to 125 C|mV
load_regulation_mV_A|{p}|{ld}|1/1.5|0 to 1.5 A, TA -40 to 125 C|mV
dropout@1.5|{p}|/1.3/1.5|1000|TA -40 to 125 C|V
quiescent_uA|{p}|/5/10|1000|VIN up to 30 V|mA
current_short_A|{p}|1.5/2/|1|VIN - VOUT 5 V
psrr@120|{p}|{ps}|1|1.5 A, 25 uF
cout_min_uF|1|10//|1|needed for stability''',gaps=dict(cout_esr_mohm='the stability figures are of the adjustable, 2.85 V and 12 V parts (p. 19, 20)'))
  for t,v,p,lo,o,ln,dv,ld,ps in (('18',1.8,9,3.4,'1.764/1.8/1.836','/0.4/4',11.6,'/1/16','60/82/'),('25',2.5,10,4.1,'2.45/2.5/2.55','/0.4/4',13.9,'/1/16','60/81/'),
   ('33',3.3,11,4.9,'3.234/3.3/3.366','/1/6',13.1,'/7/25','60/79/'),('50',5.0,12,6.6,'4.9/5/5.1','/1/10',13.4,'/10/35','60/75/'))]
 +[dict(mpn='LD1086DTTR',pins='ADJ OUT IN',equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1), R1 from OUT to ADJ, R2 from ADJ to ground',loc='p. 8 Figure 3',check='R1 120 ohm, R2 200 ohm: 1.25*(1 + 1.667) = 3.33 V (computed)')),
   rows='''vin_V|15|2.85//30|1|range over which the reference voltage is specified at 1.5 A
vout_V|15|1.25//|1|the reference; the upper end is the input less the dropout
reference_V|15|1.225/1.25/1.275|1|between OUT and ADJ, 10 mA to 1.5 A, TA -40 to 125 C
iout_max_A|15|0.01//1.5|1|range of the reference voltage row|A
iout_min_mA|15|/3/10|1|VIN 30 V, minimum load for regulation
dropout@1.5|15|/1.3/1.5|1000|TA -40 to 125 C|V
current_short_A|15|1.5/2.3/|1|VIN - VOUT 5 V
adjust_current_uA|15|/40/120|1|VIN 4.25 V, 10 mA
psrr@120|15|60/88/|1|1.5 A, 25 uF at the output and at ADJ
cout_min_uF|1|10//|1|needed for stability''',
   gaps=dict(line_regulation_mV_V='0.035 % typ, 0.2 % max from 2.8 to 16.5 V (p. 15): in mV/V it depends on the output that is set',
    load_regulation_mV_A='0.2 % typ, 0.4 % max from 0 to 1.5 A (p. 15): in mV/A it depends on the output that is set',quiescent_uA=LMQ,ground_current_vs_current=LMQ,
    cout_esr_mohm='only Figure 21 (p. 19) shows it: stable from about 0.5 to 6 ohm for 1 to 22 uF'))],
 gaps=dict(ground_current_vs_current='Figure 15 (p. 18) shows no curve',psrr_vs_frequency='the frequency axis of Figure 18 (p. 19) is printed in kHz up to 10000, which does not fit the 120 Hz row of the table; not digitized',current_limit_A='given as a short-circuit current: current_short_A'))

fam(file='mc33269',at='onsemi',maker='onsemi',family='MC33269',rev='October, 2021 - Rev. 29',tab='VOUT',summary='800 mA bipolar low-dropout regulator, {out}, up to 20 V input',
 rows='''vin_abs_max_V|2|//20|1|supply input voltage
tj_max_C|2|-40//150|1|operating die junction temperature range
dropout@0.5|2|/1.0/1.25|1000|TA -40 to 125 C|V
dropout@0.8|2|/1.1/1.35|1000|TA -40 to 125 C|V
current_limit_A|2|800//|0.001|VIN - VOUT 10 V
iout_max_A|2|0//800|0.001|largest current of the output voltage and dropout rows
psrr@120|2|55//|1|500 mA, 10 Vpp
cout_min_uF|6|10//|1|needed for stability
cout_esr_mohm|6|0.2//10|1000|needed for stability; a ceramic capacitor close to the output can make the part oscillate|ohm''',
 parts=[dict(mpn=m,v=v,pkg=pk,pins='GND VOUT VIN' if v else 'ADJ VOUT VIN',body=b if 'DT' in m else None,drawn=None if 'DT' in m else b,
   rows=f'theta_ja_K_W|2|/{ja}/|1|{w}\ntheta_jc_K_W|2|/{jc}/|1|{w}\n'+(f'''vout_V|2|{o}|1|over line, load and temperature, to 800 mA
vin_minus_vout_V|2|{"1.35//8.0" if v==12 else "1.35//10"}|1|range over which the output voltage is specified at 800 mA
line_regulation_mV_V|2|//0.3|10*V/(18.5-V)|10 mA, VIN from VOUT + 1.5 V to 20 V, TA 25 C|%
load_regulation_mV_A|2|//0.5|10*V/.79|10 to 800 mA, VIN = VOUT + 3 V, TA 25 C|%
quiescent_uA|2|{q}|1000|fixed outputs|mA''' if v else '''vin_minus_vout_V|2|1.35//10|1|range over which the reference voltage is specified at 800 mA
vout_V|2|1.25//|1|the reference; the upper end is the input less the dropout
reference_V|2|1.225/1.25/1.275|1|between VOUT and ADJ, over line, load and temperature
adjust_current_uA|2|//120|1|TA -40 to 125 C
iout_min_mA|2|//8.0|1|minimum required load current; printed in the min column: the part needs at least this'''),
   figures=[eyes('dropout',4,'Figure 2 dropout voltage versus output load current','TA 25 C','0:967 0.58:1009 1:1037',('linear',0,1),('linear',500,1500),uncertainty='read from the drawn curve, about 5 mV'),
     eyes('psrr',4,'Figure 6 ripple rejection versus frequency' if v else 'Figure 7 ripple rejection versus frequency',*((('VOUT 12 V, VIN 15 V, 800 mA','100:67 500:60 4000:60 6300:58 10000:53 20000:43 50000:33 100000:27.7') if v==12 else (f'VOUT 3.3 V or 5.0 V, VIN = VOUT + 3 V, 800 mA','100:69.6 200:69.5 1000:66.5 2000:66.3 3800:68.2 6000:66 10000:60 20000:55 50000:47 100000:38')) if v else ('VOUT 5.0 V, VIN 8 V, 800 mA, 22 uF at ADJ','100:69.5 500:68 1000:66 2000:66 4000:67 7000:66 10000:62.5 20000:59 50000:50 100000:43')),*HZ(100,1e5,70),uncertainty=BYEYE)],
   gaps=dict(vin_V='given as a range above the output voltage, vin_minus_vout_V, and the 20 V maximum input') if v else dict(vin_V='the limit is on the input-to-output difference, 1.35 to 10 V at 800 mA, and the 20 V maximum input (p. 2)',line_regulation_mV_V='0.3 % max from VOUT + 1.5 V to 20 V (p. 2): in mV/V it depends on the output that is set',
     load_regulation_mV_A='0.5 % max from 10 to 800 mA (p. 2): in mV/A it depends on the output that is set',quiescent_uA=LMQ,ground_current_vs_current=LMQ),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from VOUT to ADJ, R2 from ADJ to ground',loc='p. 6 Figure 12',check='R1 120 ohm, R2 200 ohm: 1.25*(1 + 1.667) = 3.33 V, plus at most 0.024 V from I_ADJ (computed)')))
  for m,v,o,q in (('MC33269DTRKG',None,'',''),('MC33269DTRK-3.3G',3.3,'3.23/3.3/3.37','/5.5/8.0'),('MC33269DTRK-5.0G',5.0,'4.90/5.0/5.10','//20'),('NCV33269DTRK-12G',12,'11.76/12/12.24','//20'),('MC33269ST-3.3T3G',3.3,'3.23/3.3/3.37','/5.5/8.0'))
  for pk,b,ja,jc,w in [(('TO-252 (DPAK, case 369C)',10,DPAK_ON[2],''),'6.54 6.10 2.28',92,'6.0','DPAK') if 'DT' in m else (('SOT-223 (case 318E)',8,None,'the sheet has no drawing of this package'),None,156,15,'SOT-223')]],
 gaps=dict(ground_current_vs_current='the sheet gives no curve'))


fam(file='tps7a45',maker=TI,family='TPS7A45',tab='GND',notes=['The tab is pin 6 of the drawing and of the land pattern; it is listed under both names.'],drawn='6.4/6.6 3.4/3.6 1.8',
 pkg=('SOT-223-6 (DCQ0006A)',34,[*column(1,-3,1.27,5,2.05,.65),['6',3,0,2.05,3.2]],'2.05 0.65 3.2 1.27 6'),
 summary='1.5 A bipolar low-dropout regulator with shutdown, {out}, up to 20 V input, 1 mA quiescent current',
 rows='''vin_abs_max_V|4|-20//20|1|IN
iout_max_A|5|//1.5|1|range of the output voltage rows
ground@0|6|/1/1.5|1000|TJ -40 to 125 C, VIN = VOUT + 1 V|mA
ground@0.001|6|/1.1/1.6|1000|TJ -40 to 125 C, VIN = VOUT + 1 V|mA
ground@0.1|6|/3.3/3.5|1000|TJ -40 to 125 C, VIN = VOUT + 1 V|mA
ground@0.5|6|/15/17|1000|TJ -40 to 125 C, VIN = VOUT + 1 V|mA
ground@1.5|6|/80/90|1000|TJ -40 to 125 C, VIN = VOUT + 1 V|mA
dropout@0.001|6|/0.02/0.06|1000|typ 25 C, max -40 to 125 C|V
dropout@0.1|6|/0.085/0.13|1000|typ 25 C, max -40 to 125 C|V
dropout@0.5|6|/0.17/0.250|1000|typ 25 C, max -40 to 125 C|V
dropout@1.5|6|/0.300/0.450|1000|typ 25 C, max -40 to 125 C|V
psrr@120|6|/68/|1|0.75 A, VIN - VOUT 1.5 V, 0.5 Vpp
current_limit_A|6|1.6//|1|VIN = VOUT + 1 V, TJ -40 to 125 C
current_short_A|6|/2/|1|VIN 7 V, VOUT 0 V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/50.5/|1|DCQ
theta_jc_K_W|5|/31.1/|1|DCQ, case top
theta_jb_K_W|5|/5.1/|1|DCQ
cout_min_uF|3|10//|1|needed to prevent oscillation
cout_esr_mohm|17|//3|1000|advised with the 10 uF minimum|ohm
en_high_V|4|2//20|1|SHDN, output on
en_low_V|4|//0.25|1|SHDN, output off''',
 figures=[at('dropout',8,0,(1.6,500),(.99998,262.69),'TA 25 C','Figure 1 dropout voltage vs output current',scale=(1,1),tail=[(1.5,345)]),
  eyes('ground',10,'Figure 13 ground current vs output current','VIN = VOUT + 1 V','0:900 0.2:3700 0.4:7300 0.6:13000 0.8:20500 1.0:29000 1.2:40000 1.5:58000',('linear',0,1.6),('linear',0,80000),uncertainty='read by eye from the figure, about 1 mA')],
 parts=[dict(mpn=f'TPS7A45{n}DCQR',v=v,pins=f'SHDN IN GND OUT {"SENSE" if v else "ADJ"} GND',
   rows=f'vin_V|5|{lo}//20|1|range over which the output voltage is specified up to 1.5 A\n'+(f'vout_V|5|{o}|1|1 mA to 1.5 A, TJ -40 to 125 C\nline_regulation_mV_V|5|{ln}|1/(20-{l0})|1 mA, VIN from {l0} to 20 V, TJ -40 to 125 C|mV\nload_regulation_mV_A|6|{ld}|1/1.499|1 mA to 1.5 A; typ 25 C, max -40 to 125 C|mV'
     if v else 'reference_V|5|1.174/1.21/1.246|1|1 mA to 1.5 A, TJ -40 to 125 C\nadjust_current_uA|6|/3/7|1|25 C, into the ADJ pin\nvout_V|3|1.21//20|1|output voltage range'),
   gaps={} if v else dict(line_regulation_mV_V='1.5 mV typ, 3 mV max from 2.21 to 20 V with ADJ at OUT (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='2 mV typ, 18 mV max over temperature with ADJ at OUT (p. 6): in mV/A it depends on the output that is set'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from ADJ to ground, R2 from OUT to ADJ, V_REF 1.21 V, I_ADJ 3 uA typ, R1 at most 4.17 kohm',loc='p. 18 equation 5',check='R1 4.12 kohm, R2 7.15 kohm: 1.21*(1 + 1.7354) + 0.0215 = 3.33 V (computed)')))
  for n,v,lo,o,ln,l0,ld in (('01',None,2.5,'','',0,''),('18',1.8,2.8,'1.737/1.8/1.854','/2.5/7',2.3,'/2/20'),('25',2.5,3.5,'2.412/2.5/2.575','/3/10',3,'/2.5/30'),('33',3.3,4.3,'3.2/3.3/3.4','/3.5/10',3.8,'/3/70'))],
 gaps=dict(psrr_vs_frequency='Figure 24 (p. 11) names neither the output voltage nor the load current'),
 doubts=[dict(kind='figure',keys=['ground_current_vs_current','ground_current_table_vs_current'],says='At 1.5 A the table on p. 6 gives 80 mA typical over the full temperature range, Figure 13 on p. 10 shows 58 mA.',used='both, as printed: the curve holds the figure, the _table_ curve the table')])

fam(file='tps7a03',maker=TI,family='TPS7A03',pins=SOT25,pkg='DBV5',
 summary='200 mA nanopower CMOS low-dropout regulator with enable and output discharge, {out}, 1.5-6 V input, 0.2 uA quiescent current',
 rows='''vin_V|5|1.5//6.0|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|VIN
iout_max_A|5|0//200|0.001|recommended operating conditions
load_regulation_mV_A|6|/20/50|1/.199|1 to 200 mA; typ 25 C, max -40 to 125 C|mV
quiescent_uA|6|/200/300|0.001|no load; typ 25 C, max -40 to 85 C|nA
current_limit_A|6|240/450/750|0.001|output at 90 %
current_short_A|6|/65/|0.001|output shorted
psrr@1000|6|/55/|1|30 mA
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/181.9/|1|DBV
theta_jc_K_W|5|/53.0/|1|DBV, case top
theta_jb_K_W|5|/88.1/|1|DBV
cout_min_uF|5|0.5//22|1|effective capacitance for stability
en_high_V|7|1.1//|1|enabled
en_low_V|7|//0.3|1|disabled''',
 parts=[dict(mpn=f'TPS7A03{n}PDBVR',v=v,rows=f'vout_V|6|{"±20mV" if v<1.5 else "±1.5%"}|1|TJ -40 to 125 C\nline_regulation_mV_V|6|//5|1/({"4" if v<=1.5 else "5.5-V"})|VIN from {"2 V" if v<=1.5 else "VOUT + 0.5 V"} to 6 V|mV\ndropout@0.2|6|//{d}|1|output 5 % low, TJ -40 to 125 C',
   figures=[eyes('psrr',15,'Figure 5-44 PSRR vs frequency and output current','VOUT 1.8 V, VIN 2.8 V, 1 uF, 1 to 200 mA','1000:55 2000:49.5 10000:45.5 50000:41.5 100000:39 200000:31 500000:20',*HZ(10,1e7),uncertainty='read by eye from the figure, about 2 dB; below 1 kHz the curves are noisy')] if v==1.8 else [])
  for n,v,d in (('09',.9,1100),('18',1.8,450),('25',2.5,360),('30',3.0,360),('33',3.3,310))],
 gaps=dict(cout_esr_mohm='the sheet asks for low-ESR ceramic capacitors and gives no limit',ground_current_vs_current='given as a share of the load: 1 % typ from 20 uA to 1 mA, 0.25 % to 100 mA, 0.15 % above (p. 6)',
  dropout_vs_current='the table gives the maximum at 200 mA only'))

fam(file='tlv707',maker=TI,family='TLV707',pins='OUT GND EN IN',tab='GND',drawn='1.0 1.0 0.4',
 pkg=('X2SON-4 (DQN0004A)',43,None,'the land pattern (p. 44) has four lands with a cut corner around a square pad turned by 45 degrees; rectangles do not describe it'),
 summary='200 mA CMOS low-dropout regulator with enable and output discharge, {out}, 2-5.5 V input, 25 uA quiescent current',
 rows='''vin_V|4|2.0//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.0|1|IN
vout_V|5|±1.5%|1|TJ -40 to 85 C
iout_max_A|4|0//200|0.001|recommended operating conditions
load_regulation_mV_A|5|/10/20|1/.15|0 to 150 mA|mV
quiescent_uA|5|/25/50|1|no load
current_limit_A|5|240/300/450|0.001|output at 90 %
psrr@100|5|/70/|1|VIN 3.3 V, VOUT 2.8 V, 30 mA
psrr@10000|5|/55/|1|VIN 3.3 V, VOUT 2.8 V, 30 mA
psrr@1000000|5|/50/|1|VIN 3.3 V, VOUT 2.8 V, 30 mA
tj_max_C|4|-40//125|1|recommended operating conditions; the table holds to 85 C
theta_ja_K_W|4|/208.1/|1|DQN
theta_jc_K_W|4|/108.8/|1|DQN, case top; 110.2 at the pad
theta_jb_K_W|4|/159.4/|1|DQN
cout_min_uF|19|0.1//|1|effective capacitance for stability
cout_esr_mohm|19|//200|1|maximum
en_high_V|5|0.9//|1|enabled
en_low_V|5|0//0.4|1|disabled''',
 parts=[dict(mpn=f'TLV707{n}PDQNR',v=v,rows='' if not a else f'dropout@0.03|5|/{a}/|1|output 2 % low\ndropout@0.15|5|{b}|1|output 2 % low',
   figures=[at('ground',9,5,(200,1200),(199.98,672.8),'TJ 25 C, VOUT 1.2 V','Fig. 6-23 ground pin current vs output current')] if v==1.2 else [],
   gaps={} if a else dict(dropout_mV='the sheet gives the dropout only for outputs above 2.0 V; below that the 2 V minimum input sets the headroom',dropout_vs_current='the sheet gives the dropout only for outputs above 2.0 V'))
  for n,v,a,b in (('12',1.2,0,''),('18',1.8,0,''),('25',2.5,50,'/250/300'),('33',3.3,45,'/220/270'))],
 gaps=dict(line_regulation_mV_V='1 mV typ, 5 mV max (p. 5); the row does not name the input span',ground_current_vs_current='the figures are of the 1.2 V, 2.8 V and 5 V parts (p. 9, 10)'))

fam(file='C46243',maker='STMicroelectronics',family='LD3985',rev='DocID9587 Rev 15',pins='VIN GND INH BYPASS VOUT',
 summary='150 mA low-noise BiCMOS low-dropout regulator with inhibit and reference bypass, {out}, 2.5-6 V input, 85 uA quiescent current',
 rows='''vin_V|7|2.5//6|1|operating input voltage
vin_abs_max_V|6|-0.3//6|1|DC input voltage; 6.5 V for 200 ms
iout_max_A|1|//150|0.001|guaranteed output current
ground@0|7|/85/150|1|typ 25 C, max -40 to 125 C
ground@0.15|7|/170/250|1|0 to 150 mA; typ 25 C, max -40 to 125 C
current_short_A|7|/600/|0.001|output shorted
current_limit_A|8|300/550/|0.001|peak output current, output 5 % low
psrr@1000|8|/60/|1|50 mA, VIN = VOUT + 0.25 V
psrr@10000|8|/50/|1|50 mA, VIN = VOUT + 0.25 V
tj_max_C|6|-40//125|1|operating junction temperature range
theta_ja_K_W|6|/255/|1|SOT23-5L and TSOT23-5L
theta_jc_K_W|6|/81/|1|SOT23-5L and TSOT23-5L
cout_min_uF|8|1//22|1|range of the table; note 6 allows 30 % tolerance
cout_esr_mohm|8|5//5000|1|range of the table
en_high_V|8|1.2//|1|INH, output on
en_low_V|8|//0.4|1|INH, output off''',
 parts=[dict(mpn=f'LD3985{k}{n}R',v=v,**({'pkg':('SOT-23-5 (SOT23-5L)',15,dual(5,2.3,.95,1.2,.6,left=3),''),'drawn':'2.95 1.60 0.90/1.45'} if k=='M' else {'pkg':('TSOT-23-5 (TSOT23-5L)',17,None,NOLAND+' for this package'),'drawn':'2.9 1.6 1.1'}),
   rows=(f'vout_V|7|{"±75mV" if v<2.5 else "±3%"}|1|TJ -40 to 125 C\nline_regulation_mV_V|7|//{"0.19" if v>4.5 else "0.1"}|10*V|VIN from VOUT + 0.5 V to 6 V, TJ -40 to 125 C|%/V\nload_regulation_mV_A|7|{"/0.002/0.008" if v<2.5 else "/0.0025/0.005"}|10000*V|1 to 150 mA, TJ -40 to 125 C|%/mA'
    +('' if v<2.5 else '\ndropout@0.001|7|/0.4/2|1|typ 25 C, max -40 to 125 C, output 100 mV low\ndropout@0.05|7|/20/35|1|typ 25 C, max -40 to 125 C, output 100 mV low\ndropout@0.1|7|/45/70|1|typ 25 C, max -40 to 125 C, output 100 mV low\ndropout@0.15|7|/60/100|1|typ 25 C, max -40 to 125 C, output 100 mV low')),
   gaps=dict(dropout_mV='the dropout row does not apply below 2.5 V of input (p. 8 note 3); the minimum input sets the headroom',dropout_vs_current='the dropout row does not apply below 2.5 V of input (p. 8 note 3)') if v<2.5 else {})
  for k,n,v in (('M','18',1.8),('M','25',2.5),('M','30',3.0),('M','33',3.3),('M','47',4.7),('G','25',2.5),('G','33',3.3))],
 doubts=[dict(kind='figure',keys=['psrr_vs_frequency'],says='The table on p. 8 gives 60 dB at 1 kHz and 50 dB at 10 kHz; Figure 18 on p. 11, of a 1.35 V part, stays between 63 and 69 dB up to 10 kHz.',used='the table')])

fam(file='C98193',maker='STMicroelectronics',family='LD1117A',rev='DocID7194 Rev 26',tab='VOUT',
 summary='1 A bipolar low-dropout regulator, {out}, 15 V input',
 rows='''vin_abs_max_V|5|//15|1|DC input voltage
tj_max_C|5|0//125|1|operating junction temperature range
cout_min_uF|1|10//|1|needed for stability''',
 parts=[dict(mpn=m,v=v,pins='GND VOUT VIN' if v else 'ADJ VOUT VIN',pkg=pk,drawn=b,rows=f'''theta_ja_K_W|5|/{ja}/|1|{w}
theta_jc_K_W|5|/{jc}/|1|{w}
vin_V|{p}|{lo}//10|1|lower end of the output voltage row at 1 A; operating input voltage
dropout@0.1|{q}|/1/1.10|1000|TJ 0 to 125 C|V
dropout@0.5|{q}|/1.05/1.15|1000|TJ 0 to 125 C|V
dropout@1|{q}|/1.15/1.30|1000|TJ 0 to 125 C|V
psrr@120|{q}|{ps}|1|40 mA, VIN - VOUT 3 V, 1 Vpp
iout_max_A|{r}|1000//|0.001|output current, VIN - VOUT 5 V, TJ 25 C
'''+(f'''vout_V|{p}|{o}|1|0 to 1 A, TJ 0 to 125 C
line_regulation_mV_V|{p}|/1/6|1/(8-{lo})|no load, VIN from {lo} to 8 V|mV
load_regulation_mV_A|{p}|/1/10|1|0 to 1 A|mV
quiescent_uA|{p}|/5/10|1000|no load|mA''' if v else '''vout_V|8|1.25//|1|the reference; the upper end is the input less the dropout
reference_V|8|1.2//1.3|1|between VOUT and ADJ, 10 mA to 1 A, TJ 0 to 125 C
adjust_current_uA|9|/60/120|1|VIN up to 10 V
iout_min_mA|9|/2/5|1|VIN 10 V, minimum load for regulation'''),
   gaps={} if v else dict(quiescent_uA=LMQ,ground_current_vs_current=LMQ,line_regulation_mV_V='1 mV typ, 6 mV max from 2.75 to 8 V (p. 8): in mV/V it depends on the output that is set',load_regulation_mV_A='1 mV typ, 10 mV max from 0 to 1 A (p. 9): in mV/A it depends on the output that is set'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from VOUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 60 uA typ',loc='p. 12 application note',check='R1 120 ohm, R2 200 ohm: 1.25*(1 + 1.667) + 0.012 = 3.35 V (computed)')))
  for m,v in (('LD1117AS12TR',1.2),('LD1117AS18TR',1.8),('LD1117AS33TR',3.3),('LD1117ASTR',None),('LD1117ADT12TR',1.2),('LD1117ADT18TR',1.8),('LD1117ADT33TR',3.3),('LD1117ADT-TR',None),('LD1117AV33',3.3))
  for p,q,r,lo,o,ps in [{1.2:(7,7,7,2.75,'1.152/1.2/1.248','60/80/'),1.8:(7,8,7,3.3,'1.728//1.872','60/80/'),3.3:(8,8,8,4.75,'3.168//3.432','60/75/'),None:(8,9,9,2.75,'','60/80/')}[v]]
  for pk,b,ja,jc,w in [(('SOT-223',15,None,'the sheet has no land pattern for this package'),'6.30/6.70 3.30/3.70 1.80',110,15,'SOT-223') if 'AS' in m else
    (('TO-252 (DPAK)',18,[['1',-3.95,-2.286,2.8,1.5],['3',-3.95,2.286,2.8,1.5],['TAB',2.30,0,6.1,6.3]],''),'6.40/6.60 6.00/6.20 2.20/2.40',100,8,'DPAK') if 'ADT' in m else (('TO-220-3',14,None,'through-hole package'),'10/10.40 15.25/15.75 4.40/4.60',50,5,'TO-220')]],
 gaps=dict(cout_esr_mohm='the sheet gives no limit',ground_current_vs_current='the sheet gives no curve',current_limit_A='iout_max_A holds the output current row, 1200 mA typical in the tables that give one'))


# the onsemi three-terminal regulators: C grade unless the order code says otherwise
def on78(p,vi,o,line,span,ld,ls,q,r,nz):
    return f'''vin_V|{p}|{vi}|1|input range of the output voltage row
vout_V|{p}|{o}|1|5 mA to {'1 A, 15 W or less' if ls!=.495 else '350 mA'}, over the operating temperature range
line_regulation_mV_V|{p}|{line}|1/{span}|{'200 mA, TJ 25 C' if ls==.495 else 'TJ 25 C' if p>3 else '1 A, over temperature'}|mV
load_regulation_mV_A|{p}|{ld}|1/{ls}|{'5 to 500 mA, TJ 25 C' if ls==.495 else '5 mA to 1.5 A, TJ 25 C' if ls==1.495 else '5 mA to 1 A, over temperature'}|mV
quiescent_uA|{p}|{q}|1000|{'TJ 25 C' if ls==.495 else 'over temperature'}|mA
psrr@120|{p}|{r}|1|{'300 mA, TJ 25 C' if ls==.495 else '500 mA'}
noise_uV|{p}|{'/%s/|1'%nz if ls==.495 else f'/10/|{nz}'}|rms, 10 Hz to 100 kHz, TA 25 C{'' if ls==.495 else '; printed as 10 uV per volt of output'}
dropout@{'0.35' if ls==.495 else '1.0'}|{p}|/2.0/|1000|TJ 25 C{'; at the general test current of the table' if ls==.495 else ''}|V'''
fam(file='mc78m00',at='onsemi',maker='onsemi',family='MC78M00',rev='November, 2021 - Rev. 29',pins='IN GND OUT',tab='GND',summary='500 mA bipolar regulator with 2 V dropout, {out}',
 rows='''vin_abs_max_V|2|//35|1|input voltage, parts of 5 to 18 V
iout_max_A|1|//500|0.001|with adequate heatsinking
current_limit_A|2|/700/|0.001|peak output current, TJ 25 C; the same in every table
current_short_A|2|/350/|0.001|TJ 25 C, VIN 35 V; the same in every table
theta_jc_K_W|2|/5.0/|1|junction to case''',
 figures=[eyes('dropout',8,'Figure 5 dropout voltage versus junction temperature','25 C, output 100 mV low; one point from each of the three curves over temperature','0.01:1350 0.1:1580 0.5:1860',('linear',0,.5),('linear',0,2500),uncertainty='read by eye from the figure, about 30 mV'),
  eyes('ground',8,'Figure 9 bias current versus output current','TJ 25 C, 5 V across the part','0.01:3140 0.1:3130 0.4:3120',('log',.01,10),('linear',0,5000),uncertainty='read by eye from the figure, about 50 uA')],
 parts=[dict(mpn=m,v=float(v),pkg=pk,body=b,rows=on78(*k)+f'\ntheta_ja_K_W|2|/{ja}/|1|junction to air\ntj_max_C|2|0//125|1|range of the electrical tables, C grade; 150 C is the maximum rating')
  for v,k in {5:(2,'7.0//20','4.75//5.25','/3.0/50',18,'/20/100',.495,'/3.2/6.0','62/80/',40),8:(3,'10.5//23','7.6//8.4','/6.0/50',14.5,'/25/160',.495,'/3.2/6.0','56/80/',52),
   9:(4,'11.5//23','8.55//9.45','/6.0/50',13.5,'/25/180',.495,'/3.2/6.0','56/80/',52),12:(4,'14.5//27','11.4//12.6','/8.0/50',15.5,'/25/240',.495,'/3.2/6.0','55/80/',75),
   15:(5,'17.5//30','14.25//15.75','/10/50',12.5,'/25/300',.495,'/3.2/6.0','54/70/',90),18:(5,'21//33','17.1//18.9','/10/50',12,'/30/360',.495,'/3.2/6.5','53/70/',100)}.items()
  for m,pk,b,ja in [(f'MC78M{v:02d}CDTRKG',(DPAK_ON[0],13,*DPAK_ON[2:]),'6.54 6.10 2.28',92)]+([(f'MC78M{v:02d}CTG',TO220(12),'9.66/10.28 14.48/15.75 4.07/4.82',70)] if v in (5,12) else [])],
 gaps={'cout_esr_mohm':'the sheet says nothing about it','cout_min_uF':'the sheet says no external components are required (p. 1)','psrr_vs_frequency':'Figure 6 (p. 8) shows two curves that carry the same label; not digitized'})
fam(file='mc7800',at='onsemi',maker='onsemi',family='MC7800',rev='November, 2021 - Rev. 29',pins='IN GND OUT',tab='GND',summary='1 A bipolar regulator with 2 V dropout, {out}',
 rows='''vin_abs_max_V|1|//35|1|input voltage, parts of 5 to 18 V
iout_max_A|3|//1.0|1|largest current of the output voltage row; the text says in excess of 1.0 A with adequate heatsinking
current_limit_A|3|/2.2/|1|peak output current, TJ 25 C; the same in every table
theta_jc_K_W|1|/5.0/|1|junction to case''',
 figures=[eyes('dropout',20,'Figure 14 input output differential','25 C, output 2 % low; one point from each of the five curves over temperature','0:950 0.02:1500 0.2:1620 0.5:1760 1.0:2040',('linear',0,1),('linear',0,2500),uncertainty='read by eye from the figure, about 30 mV')],
 parts=[dict(mpn=m,v=float(v),pkg=pk,body=b,rows=on78(*k)+f'\ncurrent_short_A|{k[0]}|/{s}/|1|TA 25 C, VIN 35 V\ntj_max_C|{k[0]}|0//125|1|range of the electrical tables, C grade; 150 C is the maximum rating\ntheta_ja_K_W|{"1" if ja!=70 else "20"}|/{ja}/|1|{"junction to ambient" if ja!=70 else "free air, no copper: left end of Figure 15"}',
   **(dict(figures=[eyes('psrr',17,'Figure 4 ripple rejection as a function of frequency','VIN 8.0 to 18 V, 500 mA, TA 25 C','10:80 20:77 50:71.8 100:68.8 200:69.3 400:72 1000:75 2000:74 4000:69.5 6000:68.5 10000:70.5',*HZ(10,1e4,80),uncertainty='read by eye from the figure, about 1 dB')],
    doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 3 gives 83 dB typical at 120 Hz, Figure 4 on p. 17 shows about 69 dB there.',used='both, as printed: psrr_dB holds the table, the curve the figure')]) if v==5 else {}))
  for v,s,k in ((5,.6,(3,'7.0//20','4.75/5.0/5.25','/0.5/20',12.5,'/1.3/25',.995,'/3.2/6.5','62/83/',5)),(8,.2,(5,'10.5//23','7.6/8.0/8.4','/6.0/32',14.5,'/1.4/35',1.495,'/3.3/8.0','56/62/',8)),
   (9,.2,(7,'11.5//24','8.55/9.0/9.45','/6.2/32',15,'/1.5/35',1.495,'/3.4/8.0','56/61/',9)),(12,.2,(9,'14.5//27','11.4/12/12.6','/3.8/24',15.5,'/8.1/60',1.495,'/3.4/6.5','55/60/',12)),
   (15,.2,(11,'17.5//30','14.25/15/15.75','/8.5/30',12.1,'/1.8/55',1.495,'/3.5/6.5','54/58/',15)))
  for m,pk,b,ja in [(f'MC78{v:02d}CTG',TO220(25),'9.66/10.28 14.48/15.75 4.07/4.82',65)]+([(f'MC78{v:02d}CDTRKG',(DPAK_ON[0],26,*DPAK_ON[2:]),'6.54 6.10 2.28',92),(f'MC78{v:02d}CD2TR4G',D2PAK3(28),'9.804/10.236 9.042/9.347 4.318/4.572',70)] if v in (5,12) else [])],
 gaps={'cout_esr_mohm':'the sheet says nothing about it','cout_min_uF':'not needed for stability; values below 0.1 uF could cause instability (p. 1)','psrr_vs_frequency':'Figure 4 (p. 17) holds for 8 to 18 V of input: the 5 V part'})
def on79(p,vi,o,line,span,ld,ls,q,r,nz,m):
    return f'''vin_V|{p}|{vi}|1|input range of the output voltage row
vout_V|{p}|{o}|1|5 mA to {'350 mA' if m else '1 A, 15 W or less'}, over the operating temperature range
line_regulation_mV_V|{p}|{line}|1/{span}|{'350 mA' if m else '500 mA'}, TJ 25 C|mV
load_regulation_mV_A|{p}|{ld}|1/{ls}|5 mA to {'500 mA' if m else '1.5 A'}, TJ 25 C|mV
quiescent_uA|{p}|{q}|1000|TJ 25 C|mA
psrr@120|{p}|{r}|1|{'350 mA' if m else '20 mA'}
noise_uV|{p}|/{nz}/|1|rms, 10 Hz to 100 kHz, TA 25 C
dropout@{'0.5' if m else '1.0'}|{p}|/{'1.1' if m else '1.3'}/|1000|TJ 25 C|V'''
fam(file='mc7900',at='onsemi',maker='onsemi',family='MC7900',polarity='N',rev='October, 2021 - Rev. 21',pins='GND IN OUT',tab='IN',summary='1 A negative bipolar regulator with 1.3 V dropout, {out}',notes=NEG,
 rows='''vin_abs_max_V|2|//35|1|input voltage, parts of 5 to 18 V
iout_max_A|2|//1.0|1|largest current of the output voltage row; the same in every table
theta_jc_K_W|2|/5.0/|1|junction to case''',
 parts=[dict(mpn=m,v=float(v),pkg=pk,body=b,rows=on79(*k,0)+f'\ntheta_ja_K_W|2|/{ja}/|1|junction to ambient\ntj_max_C|{k[0]}|{lo}//125|1|range of the electrical tables; 150 C is the maximum rating')
  for v,k in {5:(2,'7.0//20','4.75//5.25','/35/100',18,'/11/100',1.495,'/4.3/8.0','/70/',40),12:(5,'14.5//27','11.4//12.6','/55/240',15.5,'/46/240',1.495,'/4.4/8.0','/61/',75),15:(6,'17.5//30','14.25//15.75','/57/300',12.5,'/68/300',1.495,'/4.4/8.0','/60/',90)}.items()
  for m,pk,b,ja,lo in [(f'MC79{v:02d}CTG',TO220(13),'9.66/10.28 14.48/15.75 4.07/4.82',65,0),(f'MC79{v:02d}BTG',TO220(13),'9.66/10.28 14.48/15.75 4.07/4.82',65,-40)]
   +([({12:'MC7912BD2TR4G',15:'MC7915CD2TR4G'}[v],D2PAK3(14),'9.804/10.236 9.042/9.347 4.318/4.572',70,-40 if v==12 else 0)] if v>5 else [])],
 gaps={'cout_esr_mohm':'the sheet says nothing about it','cout_min_uF':'1.0 uF in the application circuit (p. 1): it improves stability and the transient response; the sheet states no minimum','psrr_vs_frequency':'Figure 4 (p. 8) was measured on the 6 V part','current_limit_A':'no table row; Figure 3 (p. 8) shows a peak output current of about 2.1 A at 7.5 V across the part'})
fam(file='mc79m00',at='onsemi',maker='onsemi',family='MC79M00',polarity='N',rev='February, 2026 - Rev. 16',pins='GND IN OUT',tab='IN',summary='500 mA negative bipolar regulator with 1.1 V dropout, {out}',notes=NEG,
 rows='''vin_abs_max_V|2|//35|1|input voltage
iout_max_A|2|//500|0.001|load regulation test range; the same in every table''',
 parts=[dict(mpn=m,v=float(v),pkg=pk,body=b,rows=on79(*k,1)+f'\ntheta_ja_K_W|2|/{ja}/|1|junction to ambient\ntheta_jc_K_W|2|/{jc}/|1|junction to case\ntj_max_C|2|{lo}//125|1|range of the electrical tables; 150 C is the maximum rating')
  for v,k in {5:(2,'7.0//25','4.75//5.25','/7.0/50',18,'/30/100',.495,'/4.3/8.0','54/66/',40),8:(3,'10.5//25','7.6/8.0/8.4','/5.0/80',14.5,'/30/100',.495,'//8.0','54/63/',60),
   12:(3,'14.5//30','11.4//12.6','/5.0/80',15.5,'/30/240',.495,'/4.4/8.0','54/60/',75),15:(4,'17.5//30','14.25//15.75','/5.0/80',12.5,'/30/240',.495,'/4.4/8.0','54/60/',90)}.items()
  for m,pk,b,ja,jc,lo in [(f'MC79M{v:02d}CDTRKG',(DPAK_ON[0],10,*DPAK_ON[2:]),'6.54 6.10 2.28',92,'6.0',0)]+([(f'MC79M{v:02d}BDTRKG',(DPAK_ON[0],10,*DPAK_ON[2:]),'6.54 6.10 2.28',92,'6.0',-40)] if v in (5,12) else [])],
 gaps={'current_limit_A':'the sheet gives neither a limit nor a current into a short','cout_esr_mohm':'the sheet says nothing about it','cout_min_uF':'1.0 uF in the application circuit (p. 1): it improves stability and the transient response; the sheet states no minimum'})


fam(file='C29149',maker='Analog Devices',family='ADP150',rev='Rev. 0',summary='150 mA ultralow-noise CMOS low-dropout regulator with enable, {out}, 2.2-5.5 V input, 9 uVrms noise',
 pkg=('SOT-23-5 (TSOT, UJ-5)',18,None,NOLAND),body='2.90 1.60 1.00',pins='VIN GND EN NC VOUT',
 rows='''vin_V|3|2.2//5.5|1|TJ -40 to 125 C
vin_abs_max_V|5|-0.3//6.5|1|VIN to GND
vout_V|3|-2.5%,+1.5%|1|0.1 to 150 mA, VIN from VOUT + 0.4 V to 5.5 V, TJ -40 to 125 C; 1 % either way at 10 mA and 25 C
iout_max_A|1|150//|0.001|maximum output current
current_limit_A|3|190/260/400|0.001|output 10 % low, TA 25 C
ground@0|3|/10/22|1|typ 25 C, max TJ -40 to 125 C
shutdown_uA|3|/0.2/1.0|1|EN low; typ 25 C, max TJ -40 to 125 C
ground@0.0001|3|/20/40|1|typ 25 C, max TJ -40 to 125 C
ground@0.01|3|/60/100|1|typ 25 C, max TJ -40 to 125 C
ground@0.15|3|/220/320|1|typ 25 C, max TJ -40 to 125 C
dropout@0.01|3|/10/35|1|typ 25 C, max TJ -40 to 125 C; for outputs above 2.2 V
dropout@0.15|3|/105/160|1|typ 25 C, max TJ -40 to 125 C; for outputs above 2.2 V
line_regulation_mV_V|3|//0.05|10*V|TJ -40 to 125 C, magnitude|%/V
load_regulation_mV_A|3|/0.003/0.0075|10000*V|0.1 to 150 mA; typ 25 C, max TJ -40 to 125 C|%/mA
uvlo_rising_V|3|//1.96|1|TJ -40 to 125 C
en_high_V|3|1.2//|1|EN
en_low_V|3|//0.4|1|EN
noise_uV|3|/9/|1|rms, 10 Hz to 100 kHz, VIN 5 V
psrr@10000|4|/70/|1|10 mA, VIN = VOUT + 0.5 V
psrr@100000|4|/55/|1|10 mA, VIN = VOUT + 0.5 V
cout_min_uF|4|0.7//|1|over the full range of operating conditions, TA -40 to 125 C
cout_esr_mohm|4|0.001//0.2|1000|input and output capacitor|ohm
tj_max_C|5|-40//125|1|operating junction temperature
tsd_C|3|/150/|1|TJ rising
theta_ja_K_W|5|/170/|1|4-layer board''',
 figures=[eyes('ground',7,'Figure 9 ground current vs load current','VOUT 3.3 V, VIN 3.7 V','0.0001:24 0.001:35 0.01:65 0.03:105 0.06:148 0.1:186 0.15:231',('log',1e-5,1),('linear',0,250),uncertainty='read by eye from the figure, about 4 uA')],
 parts=[dict(mpn=f'ADP150AUJZ-{v:.1f}-R7',v=v,figures=([eyes('dropout',8,'Figure 12 dropout voltage vs load current','VOUT 3.3 V; the axis is labelled mA','0.001:4.7 0.003:5.5 0.01:8 0.02:12.5 0.03:16.5 0.05:23.8 0.07:31.5 0.1:47.8 0.12:58 0.15:71',('log',.001,1),('linear',0,80),uncertainty='read by eye from the figure, about 1 mV')] if v==3.3 else [])+
   ([eyes('psrr',p,t,f'VIN {vi} V, 150 mA, 1 uF in and out, 50 mV of ripple',c,*HZ(10,1e7),uncertainty=BYEYE)] if c else []),
   doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='The table on p. 3 gives 105 mV typical at 150 mA, Figure 12 on p. 8 shows about 71 mV there.',used='both, as printed: dropout_mV holds the table, the curve the figure')] if v==3.3 else [],
   gaps={'psrr_vs_frequency':'the figures were drawn for 1.8, 2.8 and 3.3 V'} if not c else {})
  for v,vi,p,t,c in ((1.8,2.3,8,'Figure 15 power supply rejection ratio vs frequency','10:60.5 100:59.3 1000:60.3 3000:59.5 10000:53 30000:46 100000:42.5 200000:41.5 300000:37 500000:32.5 1000000:30 2000000:34 3800000:47.5 10000000:27.5'),(2.5,0,0,'',''),
   (2.8,3.3,8,'Figure 16 power supply rejection ratio vs frequency','10:56 1000:55.8 10000:57 25000:58.5 40000:56 100000:49 200000:44.5 500000:36 1000000:32.7 2000000:35.5 3000000:44 4000000:51 10000000:31'),(3.0,0,0,'',''),
   (3.3,3.8,9,'Figure 17 power supply rejection ratio vs frequency','10:61 100:60.7 1000:61.7 3000:61.7 10000:60.5 30000:55 100000:50 200000:48 300000:44.5 500000:39 1000000:35 2000000:38 3000000:46 3800000:53.5 10000000:33'))])

_I = '0.0001:{} 0.001:{} 0.01:{} 0.02:{} 0.05:{} 0.07:{} 0.1:{} 0.2:{}'
def adp7118(mpn,v,pk):
    k = dict(U=dict(pkg=('SOT-23-5 (TSOT, UJ-5)',23,None,NOLAND),body='2.90 1.60 1.00',pins='VIN GND EN SENSE VOUT',rows='theta_ja_K_W|5|/170/|1|4-layer board'),
     R=dict(pkg=('SO-8 (SOIC with exposed pad, RD-8-1)',22,None,NOLAND),body='4.90 3.90 1.75',pins='VOUT VOUT SENSE GND EN SS VIN VIN GND',rows='theta_ja_K_W|5|/52.7/|1|4-layer board\ntheta_jc_K_W|5|/41.5/|1|4-layer board'),
     C=dict(pkg=('DFN-6 (LFCSP 2x2, CP-6-3)',22,None,NOLAND),body='2.00 2.00 0.55',pins='VOUT SENSE GND EN SS VIN GND',rows='theta_ja_K_W|5|/72.1/|1|4-layer board\ntheta_jc_K_W|5|/42.3/|1|4-layer board'))[pk]
    if not v: k['pins'] = k['pins'].replace('SENSE','ADJ')
    fig = []
    if v in (3.3,5.0):
        a = v==5.0
        fig = [eyes('dropout',8 if a else 9,f'Figure {13 if a else 22} dropout voltage vs load current',f'VOUT {v} V','0.005:20 0.008:18.5 0.01:20.5 0.02:30 0.05:52 0.1:105 0.15:160 0.2:208' if a else '0.005:17 0.008:15 0.01:18 0.02:32 0.04:49 0.06:67 0.08:92 0.1:120 0.15:182 0.2:243',('log',.001,1),('linear',0,250 if a else 300),uncertainty='read by eye from the figure, about 4 mV'),
         eyes('ground',7 if a else 9,f'Figure {10 if a else 20} ground current vs load current',f'VOUT {v} V',_I.format(*((57,63.5,79,89,107,116,135,182) if a else (51,57,73,82,104,110,130,177))),('log',1e-4,1),('linear',0,200),uncertainty='read by eye from the figure, about 3 uA')]
    if v in (1.8,3.3,5.0):
        n,p,c = {5.0:(30,11,'10:81 100:90 300:95 1000:96 10000:97 25000:110 40000:88 100000:65 300000:52 1000000:48.5 2000000:47.5 4500000:53 10000000:39'),3.3:(28,10,'10:80.5 100:90 1000:95.5 10000:95.5 25000:117 40000:93 100000:67 300000:54.5 1000000:48 3000000:48 4500000:53 10000000:40'),
                 1.8:(26,10,'5:75 10:79 100:87 400:93 1000:91 3000:82 10000:78 50000:77 100000:68 300000:50 1000000:47 3000000:49 4500000:54 10000000:42')}[v]
        fig.append(eyes('psrr',p,f'Figure {n} power supply rejection ratio vs frequency at several headroom voltages',f'VOUT {v} V, 2.0 V from input to output',c,*HZ(1 if v==1.8 else 10,1e7,120),uncertainty='read by eye between curves that lie close together, about 4 dB'))
    rows = k.pop('rows')+('''
vout_V|3|±1.8%|1|0.1 to 200 mA, VIN from VOUT + 1 V to 20 V, TJ -40 to 125 C; 0.8 % at 10 mA and 25 C
line_regulation_mV_V|3|//0.015|10*V|VIN from VOUT + 1 V to 20 V, TJ -40 to 125 C, magnitude|%/V
load_regulation_mV_A|3|/0.002/0.004|10000*V|0.1 to 200 mA|%/mA''' if v else '''
vout_V|1|1.2//|1|the reference; the upper end is the input less the dropout
reference_V|23|/1.2/|1|output with ADJ at VOUT; its accuracy is 1.8 % over temperature (p. 3)''')
    return dict(mpn=mpn,v=v,figures=fig,rows=rows,**k,gaps={**({} if v else dict(line_regulation_mV_V='0.015 %/V max (p. 3): in mV/V it depends on the output that is set',load_regulation_mV_A='0.002 %/mA typ, 0.004 max (p. 3): in mV/A it depends on the output that is set')),
      **({} if v in (1.8,3.3,5.0) else dict(psrr_vs_frequency='the figures were drawn for 1.8, 3.3 and 5 V'))},
      equations={} if v else dict(output_setting=dict(expr='V_OUT = 1.2 V*(1 + R1/R2) + I_SENSE*R1, R1 from VOUT to ADJ, R2 from ADJ to ground',loc='p. 13 Figure 43',check='R1 10 kohm, R2 10 kohm: 2.4 V, plus 0.0001 V from 10 nA (computed)')))
fam(file='C194022',maker='Analog Devices',family='ADP7118',rev='Rev. 0',summary='200 mA low-noise CMOS low-dropout regulator with enable, {out}, 2.7-20 V input, 11 uVrms noise',
 notes=['The copy is the Chinese edition of the sheet, a translation of revision 0; its tables and figures carry the numbers of the original.'],
 rows='''vin_V|3|2.7//20|1|input voltage range
vin_abs_max_V|5|-0.3//24|1|VIN to GND
iout_max_A|1|//200|0.001|maximum output current
current_limit_A|3|250/360/460|0.001|output 10 % low
quiescent_uA|3|/50/140|1|no load; typ 25 C, max TJ -40 to 125 C
shutdown_uA|3|/1.8/10|1|EN low; typ VIN 6 V 25 C, max TJ -40 to 125 C
ground@0.01|3|/80/190|1|typ 25 C, max TJ -40 to 125 C
ground@0.2|3|/180/320|1|typ 25 C, max TJ -40 to 125 C
dropout@0.01|3|/30/60|1|typ 25 C, max TJ -40 to 125 C; for outputs above 2.7 V
dropout@0.2|3|/200/420|1|typ 25 C, max TJ -40 to 125 C; for outputs above 2.7 V
uvlo_rising_V|3|//2.69|1|input rising
en_high_V|3|1.15/1.22/1.30|1|EN rising
en_low_V|3|1.06/1.12/1.18|1|EN falling
noise_uV|3|/11/|1|rms, 10 Hz to 100 kHz, every output option
psrr@10000|3|/88/|1|VIN 7 V, VOUT 5 V
psrr@100000|3|/68/|1|VIN 7 V, VOUT 5 V
psrr@1000000|3|/50/|1|VIN 7 V, VOUT 5 V
cout_min_uF|4|1.5//|1|over all operating conditions, TA -40 to 125 C
cout_esr_mohm|4|0.001//0.3|1000|input and output capacitor|ohm
tj_abs_max_C|5|//150|1|absolute maximum junction temperature; the tables hold to 125 C
tsd_C|3|/150/|1|TJ rising''',
 parts=[adp7118(*x) for x in (('ADP7118AUJZ-R7',None,'U'),('ADP7118AUJZ-1.8-R7',1.8,'U'),('ADP7118AUJZ-2.5-R7',2.5,'U'),('ADP7118AUJZ-3.3-R7',3.3,'U'),('ADP7118AUJZ-5.0-R7',5.0,'U'),
  ('ADP7118ARDZ-R7',None,'R'),('ADP7118ARDZ-3.3-R7',3.3,'R'),('ADP7118ARDZ-5.0-R7',5.0,'R'),('ADP7118ACPZN-R7',None,'C'),('ADP7118ACPZN-3.3-R7',3.3,'C'),('ADP7118ACPZN-5.0-R7',5.0,'C'))])

_SGMD = {.8:'940/1200',1.2:'590/800',1.8:'320/420',2.5:'215/280',2.8:'215/280',3.3:'190/250',5.0:'165/210'}
fam(file='C92402',maker='SG Micro',family='SGM2036',rev='NOVEMBER 2017',summary='300 mA CMOS low-dropout regulator with enable, noise bypass pin and output discharge, {out}, 1.6-5.5 V input',
 rows='''vin_V|4|1.6//5.5|1|recommended operating conditions
vin_abs_max_V|14|//6.0|1|absolute maximum input voltage, from the application note
iout_max_A|6|300//|0.001|maximum output current, 25 C
current_limit_A|6|360/560/|0.001|25 C
current_short_A|6|/200/|0.001|output shorted, 25 C
quiescent_uA|6|/20/26|1|no load, EN at VIN, 25 C
shutdown_uA|6|/0.01/1|1|EN low, TA -40 to 85 C
en_high_V|6|1.5//|1|EN
en_low_V|6|//0.4|1|EN
psrr@217|6|/80/|1|30 mA, VIN = VOUT + 1 V, 1 uF, no bypass capacitor
psrr@1000|6|/75/|1|30 mA, VIN = VOUT + 1 V, 1 uF, no bypass capacitor
noise_uV|6|/75/|1|rms, 10 Hz to 100 kHz, VOUT 1.8 V, 30 mA, bypass 0.01 uF; 200 without it
discharge_ohm|6|/50/|1|EN low, VIN 4.0 V
tj_abs_max_C|4|//150|1|absolute maximum junction temperature
tsd_C|7|/140/|1|thermal shutdown''',
 parts=[dict(mpn=f'SGM2036-{"ADJ" if not v else f"{v:.1f}"}Y{pk}5G/TR',v=v,pkg=pg,body=b,pins='IN GND EN '+('BP' if v else 'FB')+' OUT',
   rows=f'theta_ja_K_W|4|/{ja}/|1|\n'+(f'''vout_V|6|±2.5%|1|0.1 mA, 25 C
dropout@0.3|6|/{_SGMD[v]}|1|output 100 mV low, 25 C
line_regulation_mV_V|6|/0.01/{"0.06" if 1.8<=v<=3.3 else "0.1"}|10*V|1 mA, VIN from VOUT + 0.5 V to 5.5 V, 25 C|%/V
load_regulation_mV_A|6|/12/40|1/.2999|0.1 to 300 mA, 25 C|mV''' if v else '''vout_V|1|0.8//5.0|1|adjustable range
reference_V|6|0.78/0.8/0.82|1|FB, 0.1 mA, 25 C
load_regulation_mV_A|6|/0.5/10|1/.2999|0.1 to 300 mA, 25 C|mV'''),
   figures=[eyes('dropout',12,'Dropout voltage vs. output current',f'VOUT {v} V, 25 C','0:0 0.1:102 0.2:203 0.3:305' if v==1.8 else '0:0 0.1:61 0.2:122 0.3:184',('linear',0,.3),('linear',0,500 if v==1.8 else 250),uncertainty='read by eye from the figure, about 4 mV'),
     eyes('ground',12,'Ground pin current vs. output current',f'VOUT {v} V, 25 C','0:20 0.05:50 0.1:76 0.2:124 0.3:170' if v==1.8 else '0:20 0.05:52 0.1:79 0.2:128 0.3:173',('linear',0,.3),('linear',0,200),uncertainty='read by eye from the figure, about 3 uA')] if v in (1.8,3.3) else [],
   gaps={} if v else dict(dropout_mV='given by output voltage, 165 mV typ from 3.6 V to 940 mV at 0.8 V (p. 6)',dropout_at_A='as dropout_mV',line_regulation_mV_V='0.01 %/V typ (p. 6): in mV/V it depends on the output that is set'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, R2 160 kohm',loc='p. 8 note',check='R1 200 kohm, R2 160 kohm: 1.8 V (computed)')))
  for pk,pg,b,ja,vs in (('N',('SOT-23-5',17,dual(5,2.59,.95,.99,.69,left=3),'2.59 0.95 0.99 0.69'),'2.820/3.020 1.500/1.700 1.050/1.250',285,(.8,1.2,1.8,2.5,2.8,3.3,5.0,None)),
    ('C',('SC-70-5 (SC70-5)',16,dual(5,1.9,.65,.75,.4,left=3),'1.9 0.65 0.75 0.4'),'2.000/2.200 1.150/1.350 0.900/1.100',330,(1.8,3.3))) for v in vs],
 gaps={'cout_min_uF':'the tables and circuits use 1 uF; the sheet states no minimum','cout_esr_mohm':'the sheet says nothing about it','psrr_vs_frequency':'the table has two frequencies; the two curves of each figure (p. 10) cannot be told apart safely'})


fam(file='C3750265',maker='ROHM Semiconductor',family='BUxxSD5',rev='2016.05.31 Rev.003',summary='500 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.7-6 V input',pins='VIN GND STBY NC VOUT',
 pkg=('SOT-23-5 (SSOP5)',16,None,NOLAND),drawn='2.9 1.6 1.25',
 rows='''vin_V|3|1.7//6.0|1|recommended operating ratings
vin_abs_max_V|3|-0.3//6.5|1|maximum power supply voltage range
iout_max_A|3|//500|0.001|recommended operating ratings
vout_V|4|0.98x,1.02x|1|1 mA, TA -40 to 105 C, limits as factors of the nominal voltage
current_limit_A|4|/800/|0.001|output 2 % low, 25 C
current_short_A|4|/180/|0.001|output shorted, 25 C
quiescent_uA|4|/33/80|1|no load, TA -40 to 105 C
shutdown_uA|4|//2.0|1|STBY at 0 V
load_regulation_mV_A|4|/2.5/25|1/.499|1 to 500 mA, TA -40 to 105 C|mV
psrr@1000|4|/68/|1|10 mA, 25 C
noise_uV|4|/30/|1|rms, 10 Hz to 100 kHz, 25 C; the sheet prints 10 to 100kHz
discharge_ohm|4|20/50/80|1|STBY at 0 V, VIN 4.0 V
en_high_V|4|1.1//|1|STBY, output on
en_low_V|4|//0.5|1|STBY, output off, 25 C
cout_min_uF|3|0.47/1.0/|1|ceramic; the minimum must hold with temperature, bias and ageing
tj_abs_max_C|3|//125|1|maximum junction temperature
theta_ja_K_W|12|/185.2/|1|70 x 70 x 1.6 mm board, two layers''',
 figures=[eyes('esr_max',11,'Figure 26 stability area characteristics','0.47 uF in and out, TA -40 to 105 C; stable below the border','0.005:20 0.02:5 0.1:3.2 0.3:2.6 0.5:2',('linear',0,.5),('log',.01,100),uncertainty='read by eye from the figure, about 20 %')],
 parts=[dict(mpn=m,v=v,rows=r,figures=[eyes('ground',p,f'Figure {n} circuit current vs. output current',f'VIN {vi} V, 25 C',g,('linear',0,.2),('linear',0,100),uncertainty='read by eye from the figure, about 2 uA')])
  for m,v,r,p,n,vi,g in (('BU18SD5WG-TL',1.8,'dropout@0.1|4|/150/290|1|TA -40 to 105 C\nline_regulation_mV_V|4|/4/10|1/3|10 mA, VIN 3.0 to 6.0 V|mV',6,7,3.5,'0:36 0.05:53 0.1:66 0.15:78 0.2:91'),
   ('BU33SD5WG-TR',3.3,'dropout@0.1|4|/85/150|1|TA -40 to 105 C\nline_regulation_mV_V|4|/6/15|1/2.2|10 mA, VIN 3.8 to 6.0 V|mV',9,18,4.3,'0:37 0.05:52 0.1:65 0.15:78 0.2:90'))],
 gaps=dict(dropout_vs_current='the table has one load current, 100 mA'))

_M55 = ('0:70 0.005:107 0.05:142 0.1:180 0.15:213 0.2:241 0.25:270 0.3:298','0.01:12 0.1:95 0.2:187 0.3:280','0.01:12 0.1:83 0.2:165 0.3:250')
fam(file='C625396',maker='Microchip Technology',family='MCP1755',rev='DS20005160B',summary='300 mA CMOS low-dropout regulator with current foldback, {out}, 3.6-16 V input, 68 uA quiescent current',
 rows='''vin_V|5|3.6//16.0|1|input operating voltage
vin_abs_max_V|5|//17.6|1|input voltage
iout_max_A|5|300//|0.001|maximum output current
vout_V|6|±2.0%|1|1 mA, TJ -40 to 125 C
quiescent_uA|5|/68/100|1|no load
shutdown_uA|5|/0.1/4|1|SHDN at ground
ground@0.3|5|/300/400|1|TJ -40 to 125 C
current_limit_A|5|/450/|0.001|soft limit: 10 ms after the load is applied, output at 0.1 V or more; foldback below
current_short_A|5|/30/|0.001|foldback current, output at ground
line_regulation_mV_V|6|/0.01/0.05|10*V|VIN from VOUT + 1 V to 16 V, magnitude|%/V
load_regulation_mV_A|6|/0.1/0.5|10*V/.299|1 to 300 mA, magnitude|%
dropout@0.3|6|/300/500|1|output 2 % low
uvlo_rising_V|6|/3.0/|1|VIN rising
psrr@1000|8|/80/|1|VOUT 5 V, 100 mA, VIN 1.5 V or more above the output
cout_min_uF|1|1.0//|1|stable with ceramic, tantalum or aluminium
cout_esr_mohm|17|//2|1000|electrolytic output capacitor|ohm
tj_max_C|8|-40//150|1|operating temperature range; the limits of the table hold to 125 C
tsd_C|8|/150/|1|thermal shutdown''',
 parts=[dict(mpn=f'MCP1755{s}T-{c}02E/{pk}',v=v,pkg=pg,pins=pins,tab=tab,drawn=dr,body=None,
   rows=f'theta_ja_K_W|8|/{ja}/|1|{pg[0]}'+('\nen_high_V|6|2.4//|1|SHDN, output on\nen_low_V|6|//0.8|1|SHDN, output off' if not s else ''),
   figures=[eyes('ground',9,'Figure 2-4 ground current vs. load current','VOUT 3.3 V, 25 C',_M55[0],('linear',0,.3),('linear',0,350),uncertainty='read by eye from the figure, about 5 uA')]
    +([eyes('dropout',*x,'25 C',y,('linear',0,.3),('linear',0,z),uncertainty='read by eye from the figure, about 8 mV') for x,y,z in [((10,'Figure 2-12 dropout voltage vs. load current'),_M55[1],600) if v==3.3 else ((11,'Figure 2-13 dropout voltage vs. load current'),_M55[2],500)]] if v>3 else [])
    +([eyes('psrr',p,f'Figure {n} power supply ripple rejection vs. frequency',f'VOUT {v} V, VIN {vi} V, 300 mA, 1 V of ripple, no input capacitor',q,*HZ(10,1e5,140 if v<2 else 100),uncertainty='read by eye from the figure, about 3 dB')
      for n,p,vi,q in [('2-24',12,'4.1','10:58 50:65 100:72 200:84 400:95 1000:96 2000:95 5000:84 10000:72 30000:52 60000:40 100000:36') if v<2 else ('2-25',13,'6.5','10:50 30:52 100:60 200:71 420:87 700:75 1000:70 10000:52 30000:40 60000:33.5 100000:33.5')]] if v!=3.3 else []),
   doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 8 gives 80 dB typical at 1 kHz with 5 V out and 100 mA; Figure 2-25 on p. 13 shows about 70 dB there at 10 mA and at 300 mA.',used='both, as printed: psrr_dB holds the table, the curve the figure')] if v==5 else [],
   gaps={} if v!=3.3 else dict(psrr_vs_frequency='the figures were drawn for 1.8 and 5 V'),
   notes=['The marking table names the die by voltage: 1.8, 3.3 and 5.0 V are the stock versions.'])
  for s,pk,pg,pins,tab,dr,ja in (('','OT',('SOT-23-5 (OT)',33,dual(5,2.8,.95,1.1,.6,left=3),'2.80 0.95 1.10 0.60'),'VIN GND SHDN PWRGD VOUT',None,'2.90 1.60 1.45',256),
   ('S','DB',('SOT-223 (DB)',28,SOT223(3.05,1.9,.95,3.05,1.9,3.25),''),'VIN GND VOUT','GND','6.50 3.50 1.80',62),
   ('','DC',('SOT-223-5 (DC)',30,[*column(1,-3,1.27,5,2.0,.65),['TAB',3,0,2.0,3.2]],''),'SHDN VIN GND VOUT PWRGD','GND','6.50 3.50 1.80',62))
  for c,v in (('18',1.8),('33',3.3),('50',5.0))])

fam(file='C90364',maker='Infineon Technologies',family='TLE42754',rev='Rev. 1.2, 2014-07-03',summary='450 mA automotive bipolar low-dropout regulator with delayed reset output, {out}, 5.5-42 V input, reverse-polarity proof',
 rows='''vin_V|8|5.5//42|1|functional range
vin_abs_max_V|7|-42//45|1|I
vout_V|11|4.9/5.0/5.1|1|1 to 450 mA, VIN 9 to 28 V, TJ -40 to 150 C
iout_max_A|11|//450|0.001|largest current of the output voltage rows
current_limit_A|11|450//1100|0.001|output at 4.8 V
line_regulation_mV_V|11|/5/15|1/24|5 mA, VIN 8 to 32 V|mV
load_regulation_mV_A|11|/15/30|1/.395|5 to 400 mA, VIN 8 V; magnitude|mV
dropout@0.3|11|/250/500|1|output 100 mV low
ground@0.001|14|/150/200|1|TJ 25 C
ground@0.25|14|/5/10|1000|TJ -40 to 150 C|mA
ground@0.4|14|/15/25|1000|TJ -40 to 150 C|mA
psrr@100|11|/60/|1|0.5 Vpp
cout_min_uF|8|22//|1|for stability; allows for a capacitance tolerance of 30 %
cout_esr_mohm|8|//3|1000|for stability, at 10 kHz|ohm
tj_max_C|7|-40//150|1|junction temperature
tsd_C|11|151//200|1|TJ rising''',
 figures=[eyes('dropout',13,'Dropout voltage versus junction temperature','25 C; one point from each of the four curves over temperature','0.01:29 0.1:120 0.3:234 0.4:302',('linear',0,.4),('linear',0,500),uncertainty='read by eye from the figure, about 8 mV'),
  eyes('psrr',12,'Power supply ripple rejection versus ripple frequency','TJ 25 C, 10 mA, 22 uF ceramic, VIN 13.5 V, 0.5 Vpp','10:83 50:85.5 100:84 300:77 1000:69 3000:57 10000:46 20000:45 100000:47.5 1000000:50.5',*HZ(10,1e6),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 11 gives 60 dB typical at 100 Hz, the figure on p. 12 shows about 84 dB there at 10 mA.',used='both, as printed: psrr_dB holds the table, the curve the figure')],
 parts=[dict(mpn=m,v=5.0,pkg=pg,pins=pins,**t,drawn=dr,rows=f'theta_ja_K_W|9|/{ja}/|1|2s2p board\ntheta_jc_K_W|9|/{jc}/|1|junction to case') for m,pg,pins,t,dr,ja,jc in (
  ('TLE42754D',('DPAK-5 (PG-TO252-5)',25,None,NOLAND),'I RO - D Q',dict(tab='GND'),'6.5 6.22 2.3',27,'3.7'),('TLE42754G',('TO-263-5 (PG-TO263-5)',26,None,NOLAND),'I RO GND D Q',dict(tab='GND'),'10 9.25 4.4',22,'3.7'),
  ('TLE42754E',('HTSSOP-14 (PG-SSOP-14 exposed pad)',27,None,NOLAND),'NC RO NC GND NC D NC NC Q NC NC NC I NC GND',{},'4.9 3.9 1.7',43,'7'))])

def ld1117utc(code,v,p,o,vi,sp,l,ls,ld,ls2):
    return dict(mpn=f'LD1117AG-{code}-AA3-A-R',printed='LD1117',order='The sheet builds the code from its key (p. 1): A for 1 A, G for halogen free, the voltage, AA3 for SOT-223, pin assignment A, R for reel.',v=v,
      pins=('ADJ' if not v else 'GND')+' OUT IN',rows=(f'''vin_V|{p}|{vi}|1|input range of the output voltage row; the operating input goes to 15 V
vout_V|{p}|{o}|1|to 1 A, over the input range, TJ 0 to 125 C
quiescent_uA|{p}|/5/10|1000|TJ 0 to 125 C|mA
line_regulation_mV_V|{p}|{l}|1/{sp}|{ls}|mV
load_regulation_mV_A|{p}|{ld}|{ls2}|no load to 1 A|mV
''' if v else '''vout_V|9|1.25//|1|the reference; the upper end is the input less the dropout
reference_V|9|1.225/1.25/1.275|1|between OUT and ADJ, 10 mA to 1 A, VIN - VOUT 1.4 to 10 V, TJ 0 to 125 C
vin_minus_vout_V|9|1.4//10|1|range over which the reference voltage is specified
adjust_current_uA|9|/60/120|1|TJ 0 to 125 C
iout_min_mA|9|/2/5|1|VIN 15 V, minimum load current
''')+f'''current_limit_A|{p}|1000//|0.001|5 V across the part, TJ 25 C
psrr@120|{p}|60/75/|1|40 mA, 3 V across the part, 1 Vpp, TJ 25 C
dropout@0.1|{p}|/1.00/1.10|1000|TJ 0 to 125 C|V
dropout@0.5|{p}|/1.15/1.25|1000|TJ 0 to 125 C|V
dropout@1|{p}|/1.20/1.30|1000|TJ 0 to 125 C|V''',
      gaps={} if v else dict(vin_V='the limits are on the input-to-output difference, 1.4 to 10 V, and 15 V at the input (p. 4)',line_regulation_mV_V='0.2 % max from 1.5 to 13.75 V across the part (p. 9): in mV/V it depends on the output that is set',
        load_regulation_mV_A='0.4 % max from 10 mA to 1 A (p. 9): in mV/A it depends on the output that is set',quiescent_uA=LMQ,ground_current_vs_current=LMQ),
      equations={} if v else dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground',loc='p. 12 application note',check='R1 120 ohm, R2 200 ohm: 1.25*(1 + 1.667) + 0.012 = 3.35 V (computed)')))
fam(file='C81768',maker='Unisonic Technologies',family='LD1117A',rev='QW-R102-006.AO',tab='NOT NAMED',pkg=('SOT-223',1,None,'the sheet has no drawing of the package'),summary='1 A bipolar low-dropout regulator, {out}, up to 15 V input',
 notes=['The sheet names no signal for the tab: check before the tab is connected to a net.'],
 rows='''vin_abs_max_V|4|//18|1|DC input voltage
iout_max_A|1|//1.0|1|output current of the A version
tj_max_C|4|-20//125|1|recommended operating junction temperature
theta_ja_K_W|4|/165/|1|SOT-223
theta_jc_K_W|4|/15/|1|SOT-223''',
 parts=[ld1117utc(*x) for x in (('AD',None,9,0,0,0,0,0,0,0),('12',1.2,5,'1.176/1.200/1.224','2.7//8',5.3,'/1/6','10 mA','/1/10','1/.99'),('18',1.8,6,'1.764/1.800/1.836','3.3//8',4.7,'/1/6','no load','/1/10','1'),
   ('33',3.3,8,'3.234/3.300/3.366','4.75//10',10.25,'/1/6','no load, VIN to 15 V','/1/10','1'),('50',5.0,9,'4.900/5.000/5.100','6.5//15',8.5,'/1/10','no load','/1/15','1'))],
 gaps=dict(cout_min_uF='the tables use 10 uF; the figure of the safe area against ESR (p. 15) shows about 1.3 uF at zero ESR',cout_esr_mohm='the figure on p. 15 shows the part stable for every ESR up to 10 ohm from about 1.3 uF',
  psrr_vs_frequency='the figure (p. 13) was drawn with 22 uF at the ADJ pin and names no voltage'))


fam(file='tlv713',maker=TI,family='TLV713P',pins=SOT25,pkg='DBV5',
 summary='150 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.4-5.5 V input, stable without capacitors, fold-back current limit',
 rows='''vin_V|6|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|6|-0.3//6|1|VIN
iout_max_A|6|0//150|0.001|recommended operating conditions
load_regulation_mV_A|7|/10/30|1/.15|0 to 150 mA|mV
ground@0|7|/50/75|1|no load
shutdown_uA|7|/0.1/1|1|EN at most 0.4 V, VIN 2.0 to 5.5 V, TJ 25 C
psrr@100|7|/70/|1|VIN 3.3 V, VOUT 2.8 V, 30 mA
psrr@10000|7|/55/|1|VIN 3.3 V, VOUT 2.8 V, 30 mA
psrr@1000000|7|/55/|1|VIN 3.3 V, VOUT 2.8 V, 30 mA
current_limit_A|7|180//|0.001|VIN 0.5 V above the output, TJ -40 to 85 C; folds back as the output falls
current_short_A|7|/40/|0.001|output at ground
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/249/|1|DBV
theta_jc_K_W|6|/172.7/|1|DBV, case top
cout_min_uF|6|0/0.1/100|1|recommended operating conditions; stable without an output capacitor
en_high_V|7|0.9//|1|enabled
en_low_V|7|0//0.4|1|disabled''',
 gaps={'cout_esr_mohm':'the sheet states no limit; the part is stable with any output capacitor or none (p. 1)'},
 figures=[at('ground',9,0,(160,80),(149.98,70.938),'VOUT 1.8 V, 25 C','Figure 7 ground pin current vs output current')],
 doubts=[dict(kind='figure',keys=['psrr_vs_frequency'],says='The table on p. 7 gives 55 dB typical at 10 kHz and 30 mA (2.8 V part); Figures 9 and 10 on p. 9 (1.8 V part) show about 45 dB there.',used='the table')],
 parts=[dict(mpn=f'TLV713{n}PDBVR',v=v,rows=f"vout_V|7|{'±1.5%' if v>=1.2 else '±50mV'}|1|TJ -40 to 125 C\nline_regulation_mV_V|7|/1/5|1/{5.5-max(v+.5,2):g}|VIN from {max(v+.5,2):g} to 5.5 V|mV\n"+(f'dropout@0.03|7|/{a}/|1|output 2 % low\n' if a else '')+f'dropout@0.15|7|{d}|1|output 2 % low, TJ -40 to 125 C',
   figures=[at('dropout',8,*g)] if g else [])
  for n,v,a,d,g in (('12',1.2,None,'/600/1020',None),('18',1.8,70,'/350/695',(3,(150,500),(149.59,357.8),'VOUT 1.8 V, 25 C','Figure 4 1.8-V dropout voltage vs output current')),('25',2.5,50,'/246/565',None),('28',2.8,50,'/246/565',None),
   ('33',3.3,46,'/230/540',(4,(150,400),(149.59,233.12),'VOUT 3.3 V, 25 C','Figure 5 3.3-V dropout voltage vs output current')))])

fam(file='tps763',maker=TI,family='TPS763',pkg='DBV5',
 summary='150 mA low-dropout regulator with enable, {out}, 2.7-10 V input, 65 uA quiescent current',
 rows='''vin_V|4|2.7//10|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|new chip; 10 V for the legacy chip
iout_max_A|4|0//150|0.001|recommended operating conditions
dropout@0.001|9|/11.5/14|1|new chip, TJ 25 C
dropout@0.05|9|/120/145|1|new chip, TJ 25 C; 184 mV max over temperature
dropout@0.075|9|/135/155|1|new chip, TJ 25 C; 195 mV max over temperature
dropout@0.1|9|/145/165|1|new chip, TJ 25 C; 215 mV max over temperature
dropout@0.15|9|/180/198|1|new chip, TJ 25 C; 254 mV max over temperature
ground@0|7|/65/125|1|new chip
ground@0.15|7|/765/890|1|new chip, 1 to 150 mA, TJ 25 C; 1060 uA max over temperature
shutdown_uA|8|/1.12/2.75|1|EN below 0.15 V, new chip
psrr@1000|8|/58/|1|new chip, 4.7 uF at the output, TJ 25 C
current_short_A|7|/0.8/1.05|1|output at 0 V, new chip
tj_max_C|4|-40//150|1|recommended operating conditions, new chip; 125 C for the legacy chip and in the electrical tables
theta_ja_K_W|5|/178.6/|1|DBV, new chip
theta_jc_K_W|5|/77.9/|1|DBV, new chip, case top
cout_min_uF|4|1/2.2/220|1|recommended operating conditions, new chip; 4.7 uF for the legacy chip
cout_esr_mohm|4|0//1|1000|new chip; the legacy chip needs 0.3 to 10 ohm|ohm
en_high_V|8|0.85//1.6|1|new chip, high level
en_low_V|8|0.15//0.72|1|new chip, low level''',
 figures=[eyes('dropout',13,'Figure 5-19 TPS76333 dropout voltage vs load current','VOUT 3.3 V, 25 C, new chip','0:2 0.01:96 0.025:107 0.15:172',('linear',0,.16),('linear',0,250),uncertainty='read by eye from the figure, about 3 mV'),
  eyes('ground',12,'Figure 5-16 ground pin current vs load current','VIN 4.3 V, VOUT 3.3 V, 25 C, new chip','0:65 0.002:115 0.02:218 0.04:325 0.05:370 0.06:435 0.08:605 0.09:645 0.1:673 0.12:710 0.15:757',('linear',0,.16),('linear',0,1200),uncertainty='read by eye from the figure, about 15 uA'),
  eyes('psrr',13,'Figure 5-23 ripple rejection versus output capacitor','4.7 uF, new chip; the output voltage and the load current are not named','30:79 200:78 400:75 1000:71 2000:65 5000:56 10000:50.5 20000:47.5 40000:47.5 100000:48.5 200000:47.5 300000:49 600000:57 1000000:61 2000000:64 3500000:69 6000000:60 10000000:52',*HZ(10,1e7,120),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_vs_frequency','psrr_dB'],says='The table on p. 8 gives 58 dB typical at 1 kHz, Figure 5-23 on p. 13 shows about 71 dB.',used='psrr_dB holds the table; the curve holds the figure')],
 gaps=dict(load_regulation_mV_A='the table has no load regulation row; the tolerance holds from 1 to 150 mA'),
 notes=['TI ships two chips under this number. The record holds the new-chip rows; the legacy chip takes 10 V at most, drops 300 mV typ at 150 mA (3.3 V part) and draws 85 uA.'],
 parts=[dict(mpn='TPS76301DBVR',pins='IN GND EN FB OUT',rows='''vout_V|4|1.2//6.5|1|recommended operating conditions, new chip
reference_V|26|/1.192/|1|feedback voltage; the table gives no row for it''',
   gaps=dict(line_regulation_mV_V='0.01 %/V max from VOUT + 1 V to 10 V (p. 7): in mV/V it depends on the output that is set'),
   equations=dict(output_setting=dict(expr='V_OUT = 0.995*V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_REF 1.192 V, R2 169 kohm',loc='p. 26 equation 7',check='R1 301 kohm, R2 169 kohm: 0.995*1.192*(1 + 1.7811) = 3.30 V (computed)')))]
  +[dict(mpn=f'TPS763{n}DBVR',v=v,pins=SOT25,rows=f'vout_V|{p}|{o}|1|1 to 150 mA, TJ -40 to 125 C, new chip\nline_regulation_mV_V|7|//0.01|10*V|VIN from VOUT + 1 V, at least 3.5 V, to 10 V, new chip|%/V')
   for n,v,p,o in (('18',1.8,6,'1.764/1.8/1.836'),('25',2.5,6,'2.45/2.5/2.55'),('28',2.8,6,'2.744/2.8/2.856'),('30',3.0,7,'2.94/3/3.06'),('33',3.3,7,'3.234/3.3/3.366'),('50',5.0,7,'4.9/5/5.1'))])

LANDS.update({
 'DRB8A':('DRB0008A','VSON-8 (DRB0008A)',[3,3,1],dual(8,2.8,.65,.6,.31,pad=(1.5,1.75)),'0.6 0.31 0.65 2.8 1.5 1.75'),
 'DCQ':('DCQ0006A','SOT-223-6 (DCQ0006A)',[6.5,3.5,1.8],[*column(1,-3,1.27,5,2.05,.65),['6',3,0,2.05,3.2]],'2.05 0.65 3.2 1.27 6')})
DCQ6 = 'The tab is pin 6 of the drawing and of the land pattern; it is listed under both names.'
TWOCHIPS = ['TI ships two chips under this number. The record holds the new-silicon values where the sheet tells them apart.']
PSRR24 = lambda page:eyes('psrr',page,'Figure 5-24 ripple rejection vs frequency','100 mA, 10 uF at the output, new silicon','10:64 500:64.5 1000:66.5 1500:65 3000:53 10000:38 30000:27 70000:18.5 110000:17 200000:20 1000000:43 2000000:52.5 4000000:42 10000000:35',*HZ(10,1e7,90),uncertainty=BYEYE)
SPLIT204 = lambda p:dict(output_setting=dict(expr='V_OUT = 1.204 V*(R1 + R2)/R2, R1 from OUT to FB, R2 from FB to ground',loc=f'p. {p} adjustable-voltage version',check='R1 52.3 kohm, R2 30.1 kohm: 1.204*(82.4/30.1) = 3.30 V (computed)'))
fam(file='tps737',maker=TI,family='TPS737',notes=TWOCHIPS,
 summary='1 A NMOS low-dropout regulator with enable and reverse current protection, {out}, 2.2-5.5 V input, 122 mV dropout at 1 A',
 rows='''vin_V|6|2.2//5.5|1|also at least VOUT + the dropout
vin_abs_max_V|4|-0.3//6|1|VIN
iout_max_A|4|0//1|1|recommended operating conditions
ground@0.01|6|/400/|1|10 mA
quiescent_uA|6|/400/|1|ground current at 10 mA, which the sheet calls the quiescent current
ground@1|6|/880/|1|new silicon; 1300 for the legacy silicon
shutdown_uA|6|/20/|0.001|EN at most 0.5 V|nA
psrr@100|6|/58/|1|1 A
psrr@10000|6|/37/|1|1 A
current_limit_A|6|1.05/1.6/2.2|1|output at 90 %; folds back as the output falls
current_short_A|6|/510/|0.001|output at 0 V, new silicon
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|3|1.0//|1|any type, required for stability
en_high_V|6|1.7//|1|enabled
en_low_V|6|0//0.5|1|disabled''',
 figures=[eyes('ground',9,'Figure 5-12 ground pin current vs output current','VIN 3.3 V, 25 C, new silicon','0:355 0.02:370 0.1:432 0.15:462 0.25:515 0.4:613 0.5:655 1:958',('linear',0,1),('linear',0,2500),uncertainty='read by eye from the figure, about 20 uA'),PSRR24(11)],
 gaps=dict(cout_esr_mohm='the sheet states no limit; the output capacitor may be of any type (p. 3)'),
 parts=[dict(mpn=f'TPS737{n}{k}R',v=v,pkg=P,tab='GND' if k=='DCQ' else None,notes=[DCQ6] if k=='DCQ' else [],
   pins={'DCQ':'IN OUT GND {} EN GND','DRB':'OUT NC {} GND EN NC NC IN GND','DRV':'OUT {} GND EN NC IN'}[k].format('NR' if v else 'FB'),
   rows={'DCQ':'theta_ja_K_W|4|/76/|1|DCQ, new silicon\ntheta_jc_K_W|4|/46.6/|1|DCQ, new silicon, case top','DRB':'theta_ja_K_W|4|/49.4/|1|DRB, new silicon\ntheta_jc_K_W|4|/76.6/|1|DRB, new silicon, case top; 3.8 at the pad','DRV':'theta_ja_K_W|4|/67.3/|1|DRV, new silicon\ntheta_jc_K_W|4|/100.8/|1|DRV, new silicon, case top; 4.7 at the pad'}[k]
    +('' if v and v<2.3 else '\ndropout@1|6|/122/250|1|input 0.1 V below the nominal output, new silicon; 130 typ, 500 max for the legacy silicon')+('\nvout_V|6|±1.5%|1|VIN from VOUT + 0.5 V to 5.5 V, 10 mA to 1 A, TJ -40 to 125 C, new silicon; 3 % for the legacy silicon\nline_regulation_mV_V|6|/0.01/|10*V|VIN from VOUT + 0.5 V to 5.5 V|%/V\nload_regulation_mV_A|6|/0.0005/|1e4*V|10 mA to 1 A; 0.002 %/mA from 1 mA|%/mA'
      if v else f"\nreference_V|6|{'1.198/1.204/1.21' if k=='DCQ' else '1.192/1.204/1.216'}|1|TJ 25 C, {k}\nvout_V|1|1.20//5.5|1|adjustable range; the table ends it at 5.5 V less the dropout"),
   gaps=(dict(dropout_mV='not measured below 2.3 V of output, where the minimum input sets the headroom (p. 7 note 5)') if v<2.3 else {}) if v else dict(line_regulation_mV_V='0.01 %/V typ (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.0005 %/mA typ from 10 mA to 1 A (p. 6): in mV/A it depends on the output that is set'),
   figures=[] if v and v<2.3 else [eyes('dropout',8,'Figure 5-6 dropout voltage vs output current','25 C, new silicon','0:0 1:121',('linear',0,1),('linear',0,200),uncertainty='read by eye from the figure, about 2 mV; a straight line')],
   equations={} if v else SPLIT204(18))
  for n,v,k,P in (('01',None,'DCQ','DCQ'),('01',None,'DRB','DRB8A'),('01',None,'DRV','DRV'),('18',1.8,'DCQ','DCQ'),('18',1.8,'DRB','DRB8A'),('25',2.5,'DCQ','DCQ'),('33',3.3,'DCQ','DCQ'),('33',3.3,'DRV','DRV'))])

fam(file='tps736',maker=TI,family='TPS736',notes=TWOCHIPS,
 summary='400 mA NMOS low-dropout regulator with enable and reverse current protection, {out}, 1.7-5.5 V input, 75 mV dropout, stable without capacitors',
 rows='''vin_V|6|1.7//5.5|1|also at least VOUT + the dropout
vin_abs_max_V|4|-0.3//6|1|VIN
iout_max_A|4|0//400|0.001|recommended operating conditions
ground@0.01|6|/400/630|1|10 mA, new silicon
quiescent_uA|6|/400/630|1|ground current at 10 mA, which the sheet calls the quiescent current, new silicon
ground@0.4|6|/800/1000|1|TJ -40 to 125 C
shutdown_uA|6|/0.02/1|1|EN at most 0.5 V, new silicon
psrr@100|6|/58/|1|400 mA
psrr@10000|6|/37/|1|400 mA
current_limit_A|6|500//800|0.001|output at 90 %, new silicon; 400 mA min for the legacy silicon; folds back as the output falls
current_short_A|6|/450/|0.001|output at 0 V
tj_max_C|4|-40//125|1|recommended operating conditions
en_high_V|6|1.7//|1|enabled
en_low_V|6|0//0.5|1|disabled''',
 figures=[eyes('ground',8,'Figure 5-12 ground pin current vs output current','VIN 4 V, 25 C, new silicon','0:400 0.01:430 0.1:500 0.2:562 0.4:680',('linear',0,.4),('linear',0,1000),uncertainty='read by eye from the figure, about 10 uA'),PSRR24(10)],
 gaps=dict(cout_min_uF='none is needed: the output is stable without a capacitor (p. 3)',cout_esr_mohm='the sheet states no limit; the output is stable without a capacitor (p. 3)'),
 parts=[dict(mpn=f'TPS736{n}{k}R',v=v,pkg=P,tab='GND' if k=='DCQ' else None,notes=[DCQ6] if k=='DCQ' else [],
   pins={'DCQ':'IN OUT GND {} EN GND','DRB':'OUT NC {} GND EN NC NC IN GND','DBV':'IN GND EN {} OUT'}[k].format('NR' if v else 'FB'),
   rows={'DCQ':'theta_ja_K_W|4|/76/|1|DCQ, new silicon\ntheta_jc_K_W|4|/46.6/|1|DCQ, new silicon, case top','DRB':'theta_ja_K_W|4|/49.4/|1|DRB, new silicon\ntheta_jc_K_W|4|/76.6/|1|DRB, new silicon, case top; 3.8 at the pad','DBV':'theta_ja_K_W|4|/185.2/|1|DBV, new silicon\ntheta_jc_K_W|4|/82.9/|1|DBV, new silicon, case top'}[k]
    +('' if v and v<1.8 else '\ndropout@0.4|6|/75/200|1|input 0.1 V below the nominal output')+('\nvout_V|6|±1%|1|VIN from VOUT + 0.5 V to 5.5 V, 10 to 400 mA, TJ -40 to 125 C\nline_regulation_mV_V|6|/0.01/|10*V|VIN from VOUT + 0.5 V to 5.5 V|%/V\nload_regulation_mV_A|6|/0.0005/|1e4*V|10 to 400 mA; 0.002 %/mA from 1 mA|%/mA'
      if v else '\nreference_V|6|1.198/1.204/1.210|1|TJ 25 C\nvout_V|1|1.20//5.5|1|adjustable range; the table ends it at 5.5 V less the dropout'),
   gaps=(dict(dropout_mV='not measured below 1.8 V of output, where the minimum input sets the headroom (p. 6 note 5)') if v<1.8 else {}) if v else dict(line_regulation_mV_V='0.01 %/V typ (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.0005 %/mA typ from 10 to 400 mA (p. 6): in mV/A it depends on the output that is set'),
   doubts=[] if v and v<1.8 else [dict(kind='figure',keys=['dropout_vs_current','ground_current_vs_current'],says='At 400 mA the table on p. 6 gives 75 mV and 800 uA typical for both chips; Figures 5-6 and 5-12 show 48 mV and 680 uA (VIN 4 V) for the new one.',used='dropout_mV and quiescent_uA hold the table; the curves hold the figures')],
   figures=[] if v and v<1.8 else [eyes('dropout',7,'Figure 5-6 dropout voltage vs output current','VOUT 2.5 V, 25 C, new silicon','0:0 0.4:48.5',('linear',0,.4),('linear',0,100),uncertainty='read by eye from the figure, about 1 mV; a straight line')],
   equations={} if v else SPLIT204(17))
  for n,v,k,P in (('01',None,'DBV','DBV5'),('01',None,'DCQ','DCQ'),('01',None,'DRB','DRB8A'),('15',1.5,'DBV','DBV5'),('18',1.8,'DBV','DBV5'),('25',2.5,'DBV','DBV5'),('33',3.3,'DBV','DBV5'),('33',3.3,'DCQ','DCQ'))])

fam(file='tps723',maker=TI,family='TPS723',polarity='N',pkg='DBV5',
 summary='200 mA low-noise negative low-dropout regulator with enable, {out}, 2.7-10 V input, all negative',
 rows='''vin_V|5|2.7//10|1|magnitude, input voltage
vin_abs_max_V|4|//11|1|magnitude, IN
iout_max_A|4|0//200|0.001|recommended operating conditions
dropout@0.2|5|/140/245|1|new chip, output at 96 %; 280 typ, 500 max for the legacy chip
ground@0|6|/30.0/55|1|new chip; 130 typ, 200 max for the legacy chip
ground@0.2|6|/290/450|1|new chip; 350 typ, 500 max for the legacy chip
shutdown_uA|6|/0.7/2.0|1|EN from -0.4 to 0.4 V, new chip
psrr@1000|6|/65/|1|200 mA, 10 uF at input and output
psrr@10000|6|/48/|1|200 mA, 10 uF at input and output
noise_uV|6|/60/|1|rms, 10 Hz to 100 kHz, VOUT 2.5 V, 200 mA, 10 nF at NR, 1 uF at the output
current_limit_A|5|300/385/485|0.001|output at 85 %, new chip; 800 mA max for the legacy chip
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/153.7/|1|DBV, new chip
theta_jc_K_W|5|/73.4/|1|DBV, new chip, case top
cout_min_uF|4|2.2//100|1|recommended operating conditions; the text accepts half of it as effective value
cout_esr_mohm|4|//0.5|1000|new chip|ohm
en_high_V|6|1.5//|1|positive enable; a negative one of -1.5 V or beyond works too
en_low_V|6|//0.4|1|positive side; disabled down to -0.4 V''',
 figures=[eyes('dropout',8,'Figure 5-8 dropout voltage vs output current','25 C, new chip','0:0 0.2:123',('linear',0,.2),('linear',0,220),uncertainty='read by eye from the figure, about 2 mV; a straight line'),
  eyes('ground',9,'Figure 5-15 ground current vs output current','25 C, new chip','0:28 0.002:60 0.01:87 0.025:115 0.05:145 0.1:200 0.14:237 0.15:250 0.2:292',('linear',0,.2),('linear',0,400),uncertainty='read by eye from the figure, about 5 uA')],
 notes=NEG+['TI ships two chips under this number. The record holds the new-chip rows where the sheet tells them apart.'],
 parts=[dict(mpn='TPS72301DBVR',pins='GND IN EN FB OUT',rows='''vout_V|4|1.186//10|1|magnitude, recommended operating conditions
reference_V|5|1.1836/1.186/1.1883|1|magnitude, feedback voltage, TJ 25 C, new chip''',
   gaps=dict(line_regulation_mV_V='0.003 %/V typ for the new chip (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.0001 %/mA typ for the new chip (p. 5): in mV/A it depends on the output that is set'),
   equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB -1.186 V, R2 at most 118.6 kohm for the new chip',loc='p. 29 and p. 26 equation 4',check='R1 76.8 kohm, R2 23.7 kohm: 1.186*(1 + 3.2405) = 5.03 V in magnitude (computed)'))),
  dict(mpn='TPS72325DBVR',v=2.5,pins='GND IN EN NR OUT',rows='''vout_V|5|±1.6%|1|magnitude, 10 uA to 200 mA, VIN from 10 V to VOUT + 0.5 V in magnitude, TJ -40 to 125 C, new chip
line_regulation_mV_V|5|/0.003/|10*V|VIN from 3.0 to 10 V in magnitude, new chip|%/V
load_regulation_mV_A|5|/0.0001/|1e4*V|0 to 200 mA, new chip|%/mA''')])

KVU3 = dict(pkg=('TO-252-3 (KVU0003A)',30,[['1',-4.2,-2.29,2.75,1],['3',-4.2,2.29,2.75,1],['TAB',2.5,0,6.15,5.55]],'2.75 1 6.15 5.55 4.58 4.2 2.5'),drawn='6.35/6.70 5.97/6.22 2.52')
fam(file='tlv761',maker=TI,family='TLV761',pins='GND OUT IN',tab='OUT',
 summary='1 A linear regulator in the 1117 pinout, {out}, 2.5-18 V input, 65 uA quiescent current',
 rows='''vin_V|4|2.5//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
iout_max_A|4|0//1|1|VIN at least 3 V; 0.8 A below that
current_limit_A|5|1.1//1.6|1|output at 90 %, VIN at least 3.0 V; folds back as the output falls
current_short_A|5|150/250/350|0.001|output at 0 V
ground@0|5|/65/100|1|no load
psrr@120|5|/70/|1|VIN 3.3 V, VOUT 1.8 V, 300 mA
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|4|1/2.2/220|1|recommended operating conditions; 0.47 uF effective is needed
cout_esr_mohm|4|2//500|1|recommended operating conditions
uvlo_rising_V|5|/2.2/2.4|1|VIN rising''',
 figures=[eyes('ground',6,'Figure 5-5 ground current vs output current','VIN at least 3.0 V, 25 C','0:65 0.05:570 0.1:840 0.2:1000 0.3:1110 0.5:1260 0.7:1400 1:1610',('linear',0,1),('linear',0,2500),uncertainty='read by eye from the figure, about 40 uA'),
  eyes('psrr',8,'Figure 5-17 ripple rejection vs load','VOUT 1.8 V, VIN 3.3 V, 300 mA','30:81 100:76 300:71 1000:67 5000:62 10000:60 30000:54 100000:47 300000:40 1000000:38 1500000:40 2000000:44 3000000:34 5000000:23 10000000:16',*HZ(10,1e7,100),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_vs_frequency','psrr_dB'],says='The table on p. 5 gives 70 dB typical at 120 Hz and 300 mA, Figure 5-17 on p. 8 about 75 dB.',used='psrr_dB holds the table; the curve holds the figure')],
 parts=[dict(mpn=m,v=v,rows=f"vout_V|5|{'±1.75%' if v<=9 else '±1.5%'}|1|1 mA to 1 A, VIN at least 3.0 V, TJ -40 to 125 C\nload_regulation_mV_A|5|/0.1/0.75|10*V|1 mA to 1 A, VIN at least 3.0 V|%/A\n"
    +(f'line_regulation_mV_V|5|/0.02/|10*V|VIN from VOUT + 1.5 V to 18 V, 10 mA|%/V\n' if v<=9 else 'line_regulation_mV_V|5|/9.9/|1/(18-V-1.5)|VIN from VOUT + 1.5 V to 18 V, 10 mA|mV\n')
    +('dropout@1|5|/0.9/1.6|1000|input at 95 % of the output, VIN at least 3.0 V|V\n' if v>=2.5 else '')+('theta_ja_K_W|5|/95.4/|1|DCY\ntheta_jc_K_W|5|/55.6/|1|DCY, case top' if 'DCY' in m else 'theta_ja_K_W|5|/67.2/|1|KVU\ntheta_jc_K_W|5|/71.8/|1|KVU, case top; 40.5 at the tab'),
   figures=[eyes('dropout',8,'Figure 5-14 dropout voltage vs output current','VIN at least 3.0 V, 25 C','0:0 0.02:125 0.1:160 0.2:215 0.3:270 0.4:335 0.5:405 0.6:500 0.7:590 0.8:690 0.9:800 1:905',('linear',0,1),('linear',0,1400),uncertainty='read by eye from the figure, about 15 mV')] if v>=2.5 else [],
   gaps={} if v>=2.5 else dict(dropout_mV='not measured below 2.5 V of output; the 2.5 V minimum input sets the headroom (p. 5)'),
   **(KVU3 if 'KVU' in m else dict(pkg='DCY')))
  for m,v in (('TLV76112DCYR',1.2),('TLV76118DCYR',1.8),('TLV76125DCYR',2.5),('TLV76133DCYR',3.3),('TLV76133KVUR',3.3),('TLV76150DCYR',5.0),('TLV76150KVUR',5.0),('TLV761C0DCYR',12.0))])


LANDS.update({
 'RGW20B':('RGW0020B','VQFN-20 (RGW0020B)',[5,5,1],quad(20,4.65,.65,.75,.31,2.2),'4.65 2.2 0.65 0.31 0.75'),
 'DGN8C':('DGN0008C','HVSSOP-8 with pad (DGN0008C)',[3,3,1.1],dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 0.65 4.4 2 3')})
fam(file='tps731',maker=TI,family='TPS731',pkg='DBV5',notes=TWOCHIPS,
 summary='150 mA NMOS low-dropout regulator with enable and reverse current protection, {out}, 1.7-5.5 V input, 30 mV dropout, stable without capacitors',
 rows='''vin_V|5|1.7//5.5|1|also at least VOUT + the dropout
vin_abs_max_V|4|-0.3//6|1|VIN
iout_max_A|4|0//150|0.001|recommended operating conditions
shutdown_uA|5|/0.02/1|1|EN at most 0.5 V, new silicon
psrr@100|5|/58/|1|150 mA
psrr@10000|5|/37/|1|150 mA
current_limit_A|5|150/360/500|0.001|output at 90 %; folds back as the output falls
current_short_A|5|/200/|0.001|output at 0 V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/185.2/|1|DBV, new silicon
theta_jc_K_W|4|/82.9/|1|DBV, new silicon, case top
en_high_V|5|1.7//|1|enabled
en_low_V|5|0//0.5|1|disabled''',
 gaps=dict(cout_min_uF='none is needed: the output is stable without a capacitor (p. 3)',cout_esr_mohm='the sheet states no limit; the output is stable without a capacitor (p. 3)'),
 parts=[dict(mpn=f'TPS731{n}DBVR',v=v,pins=f"IN GND EN {'NR' if v else 'FB'} OUT",
   rows=(f'quiescent_uA|5|/580/700|1|ground current at 10 mA, which the sheet calls the quiescent current, 5 V part, new silicon\nground@0.01|5|/580/700|1|10 mA, 5 V part, new silicon\nground@0.15|5|/700/850|1|5 V part, new silicon\n' if v==5 else
     'quiescent_uA|5|/400/630|1|ground current at 10 mA, which the sheet calls the quiescent current, new silicon\nground@0.01|5|/400/630|1|10 mA, new silicon\nground@0.15|5|/550/750|1|TJ -40 to 125 C\n')
    +('' if v and v<1.8 else 'dropout@0.15|5|/30/100|1|input 0.1 V below the nominal output\n')
    +('vout_V|5|±1%|1|VIN from VOUT + 0.5 V to 5.5 V, 10 to 150 mA, TJ -40 to 125 C\nline_regulation_mV_V|5|/0.01/|10*V|VIN from VOUT + 0.5 V to 5.5 V|%/V\nload_regulation_mV_A|5|/0.0005/|1e4*V|10 to 150 mA; 0.002 %/mA from 1 mA|%/mA'
      if v else 'reference_V|5|1.198/1.204/1.210|1|TJ 25 C\nvout_V|1|1.2//5.5|1|adjustable range; the table ends it at 5.5 V less the dropout'),
   figures=[] if v and v<1.8 else [eyes('dropout',6,'Figure 5-6 dropout voltage vs output current','VOUT 2.5 V, 25 C, new silicon','0:0 0.15:18',('linear',0,.15),('linear',0,50),uncertainty='read by eye from the figure, about 1 mV; a straight line')],
   doubts=[] if v and v<1.8 else [dict(kind='figure',keys=['dropout_vs_current','dropout_mV'],says='At 150 mA the table on p. 5 gives 30 mV typical for both chips, Figure 5-6 on p. 6 shows 18 mV for the new one.',used='dropout_mV holds the table; the curve holds the figure')],
   gaps=(dict(dropout_mV='not measured below 1.8 V of output, where the minimum input sets the headroom (p. 5 note 4)') if v<1.8 else {}) if v else dict(line_regulation_mV_V='0.01 %/V typ (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.0005 %/mA typ from 10 to 150 mA (p. 5): in mV/A it depends on the output that is set'),
   equations={} if v else SPLIT204(16))
  for n,v in (('01',None),('15',1.5),('18',1.8),('25',2.5),('30',3.0),('33',3.3),('50',5.0))])

fam(file='tps717',maker=TI,family='TPS717',pkg='DCK',
 summary='150 mA low-noise CMOS low-dropout regulator with enable, {out}, 2.5-6.5 V input, 67 dB ripple rejection at 100 kHz',
 rows='''vin_V|5|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|VIN
iout_max_A|5|0//150|0.001|recommended operating conditions
ground@0.0001|6|/45/80|1|0.1 mA
ground@0.15|6|/100/|1|150 mA
shutdown_uA|6|/0.20/1.5|1|EN at most 0.4 V, VIN 2.5 to 4.5 V, TJ -40 to 85 C
psrr@100|6|/70/|1|VIN 3.8 V, VOUT 2.8 V, 150 mA, 10 nF at NR
psrr@1000|6|/70/|1|VIN 3.8 V, VOUT 2.8 V, 150 mA, 10 nF at NR
psrr@10000|6|/67/|1|VIN 3.8 V, VOUT 2.8 V, 150 mA, 10 nF at NR
psrr@100000|6|/67/|1|VIN 3.8 V, VOUT 2.8 V, 150 mA, 10 nF at NR
psrr@1000000|6|/45/|1|VIN 3.8 V, VOUT 2.8 V, 150 mA, 10 nF at NR
current_limit_A|6|200/325/575|0.001|output at 90 %
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/279.2/|1|DCK
theta_jc_K_W|5|/57.5/|1|DCK, case top
cout_min_uF|5|1//100|1|recommended operating conditions
cout_esr_mohm|16|//1|1000|output capacitor, maximum|ohm
uvlo_rising_V|6|/2.45/2.49|1|VIN rising
en_high_V|6|1.2//|1|enabled, VIN up to 5.5 V; 1.25 V above
en_low_V|6|0//0.4|1|disabled''',
 figures=[at('ground',8,2,(150,150),(149.75,109.22),'25 C','Figure 9 ground pin current vs output current')],
 parts=[dict(mpn=f'TPS717{n}DCKR',v=v,pins=f"IN GND EN {'NR' if v else 'FB'} OUT",
   rows=('' if v and v<2.6 else 'dropout@0.15|6|/170/300|1|input 0.1 V below the nominal output\n')
    +('vout_V|6|±3.0%|1|VIN from VOUT + 0.5 V to 6.5 V, 0 to 150 mA, TJ -40 to 125 C\nline_regulation_mV_V|6|/125/|0.001|VIN from VOUT + 0.5 V to 6.5 V, 5 mA|uV/V\nload_regulation_mV_A|6|/70/|1|0 to 150 mA; printed in uV/mA'
      if v else 'reference_V|6|/0.793/|1|feedback voltage, 5 mA; 2 % either way over temperature\nvout_V|1|0.9//6.2|1|adjustable range; the table ends it at 6.5 V less the dropout\nline_regulation_mV_V|6|/125/|0.001|VOUT 2.8 V, 5 mA|uV/V\nload_regulation_mV_A|6|/70/|1|VOUT 2.8 V, 0 to 150 mA; printed in uV/mA'),
   figures=[] if v and v<2.6 else [eyes('dropout',7,'Figure 6 dropout voltage vs output current','VOUT 2.8 V, 25 C','0:0 0.15:168',('linear',0,.15),('linear',0,250),uncertainty='read by eye from the figure, about 3 mV; a straight line')],
   gaps=dict(dropout_mV='not measured below 2.6 V of output, where the minimum input sets the headroom (p. 6 note 3)') if v and v<2.6 else {},
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.793 V, R2 160 to 320 kohm for a 1 uF output capacitor',loc='pin functions, p. 4, and p. 16',check='R1 806 kohm, R2 255 kohm: 0.793*(1 + 3.1608) = 3.30 V (computed)')))
  for n,v in (('01',None),('12',1.2),('15',1.5),('18',1.8),('25',2.5),('28',2.8),('30',3.0),('33',3.3))])

fam(file='tps782',maker=TI,family='TPS782',
 summary='150 mA low-dropout regulator with enable, {out}, 2.2-5.5 V input, 0.42 uA quiescent current',
 rows='''vin_V|4|2.2//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|input
vout_V|5|±3%|1|VIN from VOUT + 0.5 V to 5.5 V, 0 to 150 mA, TJ -40 to 125 C
iout_max_A|4|0//150|0.001|recommended operating conditions
ground@0|5|/0.42/1.3|1|no load
ground@0.15|5|/8/|1|150 mA
shutdown_uA|5|/18/130|0.001|EN at most 0.4 V, TJ -40 to 100 C|nA
psrr@10|5|/40/|1|VIN 4.3 V, VOUT 3.3 V, 150 mA
psrr@100|5|/20/|1|VIN 4.3 V, VOUT 3.3 V, 150 mA
psrr@1000|5|/15/|1|VIN 4.3 V, VOUT 3.3 V, 150 mA
current_limit_A|5|150/230/400|0.001|output at 90 %
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|3|1//|1|small ceramic capacitor needed for stability, given as 1 uF
en_high_V|3|1.2//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 gaps=dict(line_regulation_mV_V='the table gives 1 % typ over the input range (p. 5), not a slope',load_regulation_mV_A='the table gives 2 % typ from 0 to 150 mA (p. 5), printed with either sign, not a slope',cout_esr_mohm='the sheet states no limit'),
 parts=[dict(mpn=f'TPS782{n}{k}R',v=v,pkg={'DDC':'DDC5','DRV':'DRV'}[k],pins={'DDC':'IN GND EN GND OUT','DRV':'OUT NC GND EN GND IN'}[k],
   rows={'DDC':'theta_ja_K_W|4|/193.0/|1|DDC\ntheta_jc_K_W|4|/40.1/|1|DDC, case top','DRV':'theta_ja_K_W|4|/65.9/|1|DRV\ntheta_jc_K_W|4|/87.3/|1|DRV, case top; 6.1 at the pad'}[k]+('\ndropout@0.15|5|/130/250|1|input at 95 % of the output' if v>2.3 else ''),
   figures=[at('dropout',6,3,(150,250),(149.82,134.08),'2.7 V part, 25 C','Figure 4 dropout voltage vs output current')] if v>2.3 else [],
   **({} if v>2.3 else dict(gaps=dict(dropout_mV='not measured at 2.3 V of output and below, where the minimum input sets the headroom (p. 5 note 1)'))))
  for n,v,k in (('18',1.8,'DDC'),('25',2.5,'DDC'),('27',2.7,'DDC'),('28',2.8,'DDC'),('30',3.0,'DDC'),('33',3.3,'DDC'),('18',1.8,'DRV'),('30',3.0,'DRV'))])

fam(file='tps7a7001',maker=TI,family='TPS7A7001',pkg='DDA8',pins='NC EN IN NC NC OUT FB GND GND',
 summary='2 A low-dropout regulator with enable, {out} 0.5-5 V, 1.425-6.5 V input',
 rows='''vin_V|5|1.425//6.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|IN
vout_V|6|0.5//5.0|1|range over which the dropout is specified
reference_V|6|0.490/0.500/0.510|1|VIN 3.3 V, 10 mA, FB at OUT
iout_max_A|5|0//2|1|recommended operating conditions
dropout@1|6|//200|1|FB at ground, VOUT 0.5 to 5.0 V
dropout@1.5|6|//300|1|FB at ground, VOUT 0.5 to 5.0 V
dropout@2|6|//380|1|FB at ground, VOUT 0.5 to 5.0 V
quiescent_uA|6|//3|1000|VIN 3.3 V, 50 ohm from OUT to GND|mA
shutdown_uA|6|//5|1|VIN 6.5 V, EN 0 V
current_limit_A|6|2.1//|1|VIN 1.425 V, output at 90 %
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/46.4/|1|DDA
theta_jc_K_W|5|/54.2/|1|DDA, case top; 6.8 at the pad
cout_min_uF|5|4.7/10/200|1|recommended operating conditions; above 47 uF with a 220 pF feed-forward capacitor
cout_esr_mohm|10|//1|1000|output capacitor, maximum; Figures 1 and 2 (p. 7) show 1 mohm as the lower border above 50 mA|ohm
en_high_V|6|1.1//|1|enabled
en_low_V|6|0//0.5|1|disabled''',
 figures=[at('dropout',7,2,(2,400),(2,93.801),'VOUT 3.3 V, 25 C','Figure 3 dropout voltage vs output current',scale=(1,1))],
 gaps=dict(line_regulation_mV_V='0.2 typ, 0.4 %/V max (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.25 typ, 0.75 %/A max (p. 6): in mV/A it depends on the output that is set',psrr_dB='the sheet gives no ripple rejection'),
 parts=[dict(mpn='TPS7A7001DDAR',equations=dict(output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, R2 27 to 33 kohm',loc='p. 10 equation 1',check='R1 169 kohm, R2 30.1 kohm: 0.5*(1 + 5.6146) = 3.31 V (computed); the table has them for 3.3 V')))])

fam(file='tps7a7200',maker=TI,family='TPS7A7200',
 summary='2 A low-dropout regulator with enable, power good and soft start, {out} 0.9-5 V by resistors or 0.9-3.5 V by pins, 1.425-6.5 V input',
 rows='''vin_V|4|1.425//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN
vout_V|4|0.9//5|1|recommended operating conditions; by the setting pins up to 3.5 V
reference_V|6|/0.5/|1|SS pin voltage, the reference of the feedback loop
iout_max_A|4|0//2|1|recommended operating conditions
dropout@2|6|//180|1|FB at ground, VOUT up to 3.3 V; 470 mV above
quiescent_uA|6|//4|1000|ground current at 25 mA, VIN 6.5 V, VOUT 0.9 V|mA
ground@2|6|/2.6/|1000|full load|mA
shutdown_uA|6|/0.1/5|1|VIN 6.5 V, EN below 0.5 V
current_limit_A|6|2.4/3.1/|1|VIN 3.3 V, output at 90 % of 0.9 V
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|4|4.7//200|1|recommended operating conditions; above 47 uF with a 220 pF feed-forward capacitor
cout_esr_mohm|24|//1|1000|output capacitor, maximum|ohm
en_high_V|6|1.1//|1|enabled
en_low_V|6|0//0.5|1|disabled''',
 figures=[at('dropout',7,5,(2,300),(2.0034,81.233),'VIN 1.5 V, 25 C','Figure 5-5 dropout voltage vs output current',scale=(1,1))],
 gaps=dict(line_regulation_mV_V='0.01 %/V typ (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.1 %/A typ (p. 6): in mV/A it depends on the output that is set',
  psrr_dB='no table row; Figure 5-21 (p. 10) draws two of its four curves in the same colour'),
 parts=[dict(mpn=m,pkg=k,pins=p,rows=t,equations=dict(output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, R2 27 to 33 kohm; or 0.5 V plus the sum of the names of the setting pins that are grounded, with SNS at OUT and FB open',loc='p. 20 and p. 12',check='R1 169 kohm, R2 30.1 kohm: 0.5*(1 + 5.6146) = 3.31 V; 400 mV, 800 mV and 1.6 V pins grounded: 3.3 V (computed)')))
  for m,k,p,t in (('TPS7A7200RGWR','RGW20B','OUT SNS FB PG 50mV 100mV 200mV GND 400mV 800mV 1.6V NC SS EN IN IN IN GND OUT OUT GND','theta_ja_K_W|5|/35.7/|1|RGW\ntheta_jc_K_W|5|/33.6/|1|RGW, case top; 3.8 at the pad'),
   ('TPS7A7200RGTR','RGT','SNS FB PG 50mV 100mV 200mV GND 400mV 800mV 1.6V SS EN IN IN OUT OUT GND','theta_ja_K_W|5|/44.6/|1|RGT\ntheta_jc_K_W|5|/54.3/|1|RGT, case top; 3.8 at the pad'))])

fam(file='tps7a91',maker=TI,family='TPS7A91',pkg='DSK',pins='OUT OUT FB GND PG SS_CTRL EN NR/SS IN IN GND',
 summary='1 A low-noise low-dropout regulator with enable, power good and soft start, {out} 0.8-5.2 V, 1.4-6.5 V input, 4.7 uVrms noise',
 rows='''vin_V|4|1.4//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7.0|1|IN, PG, EN
vout_V|4|0.8//5.2|1|recommended operating conditions; within 1 % over line, load and temperature
reference_V|5|/0.8/|1|FB
iout_max_A|4|0//1|1|recommended operating conditions
dropout@1|5|//200|1|VIN at least 1.4 V, FB 3 % low
quiescent_uA|5|/2.1/3.5|1000|ground current at 5 mA, VIN 6.5 V|mA
ground@1|5|//4|1000|VIN 1.4 V, 1 A|mA
shutdown_uA|5|/0.1/15|1|VIN 6.5 V, EN 0.4 V
current_limit_A|5|1.5/1.7/1.9|1|output at 90 %, VIN = VOUT + 300 mV
noise_uV|5|/4.7/|1|rms, 10 Hz to 100 kHz, VIN 1.8 V, VOUT 0.8 V, 1 A, 10 nF at NR/SS and as feed-forward
psrr@500000|5|/39/|1|VIN 3.8 V, VOUT 3.3 V, 750 mA, 10 nF at NR/SS and as feed-forward
uvlo_rising_V|5|/1.31/1.39|1|VIN rising
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/62.5/|1|DSK
theta_jc_K_W|4|/59.7/|1|DSK, case top; 7.8 at the pad (p. 5)
cout_min_uF|4|10//|1|recommended operating conditions
en_high_V|5|1.1//|1|enabled
en_low_V|5|0//0.4|1|disabled''',
 figures=[at('dropout',10,2,(1000,200),(997.2,128.8),'VIN 5.5 V, 25 C','Figure 5-14 dropout voltage vs output current'),
  at('ground',11,1,(1000,4),(997.17,2.444),'VIN 1.4 V, 25 C','Figure 5-19 ground current vs output current',scale=(.001,1e3)),
  eyes('psrr',8,'Figure 5-6 PSRR vs frequency and output current','VIN 3.8 V, VOUT 3.3 V, 1 A, 10 uF at the output, 10 nF at NR/SS and as feed-forward','10:53 30:55 60:62 100:66 1000:66 3000:64 6000:62 10000:58 30000:50 100000:43 200000:38 400000:35 600000:39 1000000:48 1300000:51 2000000:42 4000000:26 10000000:14',*HZ(10,1e7,90),uncertainty=BYEYE)],
 gaps=dict(line_regulation_mV_V='0.005 %/V typ (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.02 %/A typ (p. 5): in mV/A it depends on the output that is set',cout_esr_mohm='the sheet states no limit; it is designed for low-ESR ceramic capacitors (p. 22)'),
 parts=[dict(mpn='TPS7A9101DSKR',equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_REF 0.8 V, divider current at least 5 uA',loc='p. 20 equation 3',check='R1 36.5 kohm, R2 11.8 kohm: 0.8*(1 + 3.0932) = 3.27 V (computed)')))])

fam(file='tps735',maker=TI,family='TPS735',
 summary='500 mA low-noise CMOS low-dropout regulator with enable, {out}, 2.7-6.5 V input, 45 uA ground current',
 rows='''vin_V|6|2.7//6.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|VIN
iout_max_A|5|0//500|0.001|recommended operating conditions
quiescent_uA|7|/45/65|1|ground pin current, 10 to 500 mA
shutdown_uA|7|/0.15/1|1|EN at 0 V
psrr@100|7|/66/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, 10 nF at NR
psrr@1000|7|/68/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, 10 nF at NR
psrr@10000|7|/44/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, 10 nF at NR
psrr@100000|7|/22/|1|VIN 3.85 V, VOUT 2.85 V, 100 mA, 10 nF at NR
current_limit_A|7|800/1170/1900|0.001|output at 90 %, VIN = VOUT + 0.9 V
tj_max_C|7|-40//125|1|range of the electrical table
cout_min_uF|5|2//|1|recommended operating conditions
cout_esr_mohm|14|//1|1000|output capacitor, maximum|ohm
uvlo_rising_V|7|1.9/2.2/2.65|1|VIN rising
en_high_V|7|1.2//|1|enabled
en_low_V|7|//0.4|1|disabled'''.replace('vin_V|6|','vin_V|5|'),
 figures=[at('ground',8,4,(500,60),(499.57,42.462),'25 C','Figure 5 ground pin current vs output current'),
  eyes('psrr',9,'Figure 8 power-supply ripple rejection vs frequency','VIN - VOUT 1 V, 100 mA, 10 nF at NR','10:61 30:65 100:66.5 1000:68 2000:68 3000:62 5000:55 10000:45 20000:34 40000:25 70000:22 100000:21.5 200000:24 300000:37 1000000:37 2000000:43 3000000:53 5000000:43 10000000:31',*HZ(10,1e7,90),uncertainty=BYEYE)],
 parts=[dict(mpn=f'TPS735{n}{k}R',v=v,pkg=P,pins={'DRB':'OUT NC {} GND EN NC NC IN GND','DRV':'OUT {} GND EN NC IN'}[k].format('NR' if v else 'FB'),
   rows={'DRB':'theta_ja_K_W|6|/52.2/|1|DRB\ntheta_jc_K_W|6|/59.4/|1|DRB, case top; 11.8 at the pad','DRV':'theta_ja_K_W|6|/65.1/|1|DRV\ntheta_jc_K_W|6|/85.6/|1|DRV, case top; 5.8 at the pad'}[k]
    +('' if v and v<2.8 else '\ndropout@0.5|7|/280/500|1|input 0.1 V below the nominal output')
    +(f"\nvout_V|7|{'±2%' if v>2.2 else '±3%'}|1|VIN from VOUT + 0.5 V to 6.5 V, 1 to 500 mA, TJ -40 to 125 C\nline_regulation_mV_V|7|/0.02/|10*V|VIN from VOUT + 0.5 V to 6.5 V|%/V\nload_regulation_mV_A|7|/0.005/|1e4*V|0.5 to 500 mA|%/mA" if v else
      '\nreference_V|7|1.196/1.208/1.220|1|feedback voltage, TJ 25 C\nvout_V|7|1.208//6|1|from the feedback voltage to the end of the range'),
   figures=[] if v and v<2.8 else [eyes('dropout',9,'Figure 7 dropout voltage vs output current','25 C','0:0 0.5:288',('linear',0,.5),('linear',0,400),uncertainty='read by eye from the figure, about 4 mV; a straight line')],
   gaps=(dict(dropout_mV='not measured below 2.8 V of output, where the minimum input sets the headroom (p. 7 note 2)') if v<2.8 else {}) if v else dict(line_regulation_mV_V='0.02 %/V typ (p. 7): in mV/V it depends on the output that is set',load_regulation_mV_A='0.005 %/mA typ (p. 7): in mV/A it depends on the output that is set'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = 1.208 V*(R1 + R2)/R2, R1 from OUT to FB, R2 from FB to ground',loc='p. 13 figure 16',check='R1 191 kohm, R2 110 kohm: 1.208*(301/110) = 3.31 V (computed)')))
  for n,v,k,P in (('01',None,'DRB','DRB8A'),('01',None,'DRV','DRV'),('12',1.2,'DRB','DRB8A'),('15',1.5,'DRB','DRB8A'),('25',2.5,'DRB','DRB8A'),('33',3.3,'DRB','DRB8A'),('33',3.3,'DRV','DRV'))])

fam(file='tps7a16',maker=TI,family='TPS7A16',
 summary='100 mA 60 V low-dropout regulator with enable and power good, {out}, 3-60 V input, 5 uA quiescent current',
 rows='''vin_V|5|3//60|1|recommended operating conditions
vin_abs_max_V|5|-0.3//62|1|IN
iout_max_A|6|0.01//100|0.001|range of the accuracy and load rows; the lower end is 10 uA, printed so
dropout@0.02|6|/60/|1|VIN 4.5 V, 5 V output
dropout@0.1|6|/265/500|1|VIN 4.5 V, 5 V output
quiescent_uA|6|/5/15|1|10 uA load, VIN 3 to 60 V
shutdown_uA|6|/0.59/5|1|EN 0.4 V
psrr@100|6|/50/|1|VIN 3 V, VOUT at the reference, 10 uF
current_limit_A|6|101/225/400|0.001|output at 90 %, VIN 3 V
tj_max_C|5|-40//125|1|recommended operating conditions
cout_min_uF|4|2.2//|1|output pin to ground, for stability
en_high_V|6|1.2//|1|enabled
en_low_V|6|//0.3|1|disabled'''.replace('iout_max_A|6|0.01//100','iout_max_A|6|//100').replace('; the lower end is 10 uA, printed so',''),
 figures=[at('dropout',7,3,(100,1000),(100,262.35),'25 C','Figure 4 dropout voltage vs output current'),
  at('ground',7,2,(100,100),(99,47.184),'25 C','Figure 3 ground current vs output current'),
  eyes('psrr',8,'Figure 11 power-supply rejection ratio','VIN 3 V, VOUT 1.2 V, 10 uF; the load current is not named','10:45 30:53 100:50 300:42 1000:33 3000:25 10000:17 20000:18.5 45000:10 100000:26',*HZ(10,1e5),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['ground_current_vs_current'],says='The table on p. 6 gives 5 uA of ground current at 100 mA, Figure 3 on p. 7 shows 47 uA there.',used='the figure for the curve; the table value at 100 mA is left out')],
 gaps=dict(line_regulation_mV_V='the table gives 1 % typ from 3 to 60 V (p. 6), not a slope',load_regulation_mV_A='the table gives 1 % typ from 10 uA to 100 mA (p. 6), printed with either sign, not a slope',cout_esr_mohm='the sheet states no limit; it asks for low-ESR capacitors (p. 14)'),
 parts=[dict(mpn=f'TPS7A16{n}{k}R',v=v,pkg=P,pins=f"OUT {'DNC' if v else 'FB'} PG GND EN NC DELAY IN GND",
   rows={'DGN':'theta_ja_K_W|6|/66.2/|1|DGN\ntheta_jc_K_W|6|/45.9/|1|DGN, case top; 14.9 at the pad','DRB':'theta_ja_K_W|6|/44.5/|1|DRB\ntheta_jc_K_W|6|/49.5/|1|DRB, case top; 4.7 at the pad'}[k]
    +('\nvout_V|6|±2%|1|VIN from VOUT + 0.5 V to 60 V, 10 uA to 100 mA, TJ -40 to 125 C' if v else '\nreference_V|6|1.169/1.193/1.217|1|TJ 25 C, VIN 3 V, 10 uA\nvout_V|5|1.169//18.5|1|recommended operating conditions'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_REF 1.193 V',loc='p. 14 equation 1',check='R1 3.4 Mohm, R2 1.07 Mohm: 1.193*(1 + 3.1776) = 4.98 V (computed); the table has them for 5 V')))
  for n,v,k,P in ((a,b,k,P) for a,b in (('01',None),('33',3.3),('50',5.0)) for k,P in (('DGN','DGN8C'),('DRB','DRB')))])

fam(file='tps74901',maker=TI,family='TPS749',notes=BIAS_NOTES,
 summary='3 A low-dropout regulator with separate bias supply, programmable soft start, enable and power good, {out} 0.8-3.6 V, 120 mV dropout',
 rows='''vin_V|4|//5.5|1|recommended operating conditions; at least VOUT plus the dropout
vbias_V|4|2.7//5.5|1|BIAS, at least VOUT plus the bias dropout (note 2)
vin_abs_max_V|4|-0.3//6|1|VIN, VBIAS
vout_V|4|0.8//3.6|1|recommended operating conditions
reference_V|5|0.798/0.802/0.806|1|FB, 25 C; output within 1 % (new chip), 2 % (legacy chip) over line, load and temperature
iout_max_A|4|0//3|1|recommended operating conditions
line_regulation_mV_V|5|/0.001/|8|new chip, at an output of 0.8 V; 0.03 %/V for the legacy chip|%/V
load_regulation_mV_A|5|/0.09/|8|50 mA to 3 A, at an output of 0.8 V|%/A
dropout@3|5|/120/280|1|IN to OUT, VBIAS 3.25 V above VOUT; 200 max for the new chip
bias_dropout_V|5|/1.31/1.75|1|3 A, IN and BIAS together, legacy chip; 1.45 typ, 1.6 max for the new chip
quiescent_uA|5|/1/2|1000|into BIAS; 1.2 mA max for the new chip|mA
shutdown_uA|5|/0.85/2.75|1|EN at 0.4 V or less, new chip; 50 max for the legacy chip
current_limit_A|5|3.9/4.6/5.5|1|output at 80 %, RGW
psrr@1000|6|/60/|1|IN to OUT, 1.5 A, VIN 1.8 V, VOUT 1.5 V
psrr@300000|6|/30/|1|IN to OUT, 1.5 A, VIN 1.8 V, VOUT 1.5 V
soft_start_current_uA|6|/530/|0.001|out of SS, new chip; 440 nA for the legacy chip|nA
cout_min_uF|4|2.2//|1|recommended operating conditions
en_high_V|6|1.1//5.5|1|enabled
en_low_V|6|0//0.4|1|disabled
tsd_C|6|/165/|1|temperature rising
tj_max_C|4|-40//125|1|recommended operating conditions''',
 figures=[at('dropout',9,2,(3,180),(3.0013,114.78),'25 C, legacy chip','Figure 5-9 VIN dropout voltage vs IOUT and temperature',scale=(1,1))],
 gaps=dict(cout_esr_mohm='the sheet states no limit; it asks for low-ESR ceramic capacitors (p. 20)'),
 parts=[dict(mpn=m,pkg=k,pins=p,rows=t,equations=dict(output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, R2 at most 4.99 kohm',loc='p. 24 table 7-2',check='R1 3.57 kohm, R2 1.15 kohm: 0.8*(1 + 3.57/1.15) = 3.28 V (computed); the table has them for 3.3 V')))
  for m,k,p,t in (('TPS74901RGWR','RGW','OUT NC NC NC IN IN IN IN PG BIAS EN GND NC NC SS FB NC OUT OUT OUT GND','theta_ja_K_W|5|/34.7/|1|RGW, new chip; 38.1 for the legacy chip\ntheta_jc_K_W|5|/31/|1|RGW, new chip, case top; 3.6 at the pad'),
   ('TPS74901DRCR','DRC','IN IN PG BIAS EN GND SS FB OUT OUT GND','theta_ja_K_W|5|/47.2/|1|DRC, new chip; 48.1 for the legacy chip\ntheta_jc_K_W|5|/63.7/|1|DRC, new chip, case top; 3.3 at the pad'))])


XDFN4_ON = lambda p: ('XDFN-4 (1.0 x 1.0 mm, case 711AJ)',p,None,'the footprint has four lands with a cut corner around a square pad turned by 45 degrees; rectangles do not describe it')
XDFN4PINS = 'OUT GND EN IN EP'
fam(file='ncp167',pad='GND',at='onsemi',maker='onsemi',family='NCP167',rev='May, 2023 - Rev. 5',pins=XDFN4PINS,pkg=XDFN4_ON(12),drawn='0.90/1.10 0.90/1.10 0.33/0.43',
 summary='700 mA low-noise low-dropout regulator with enable, {out}, 1.9-5.5 V input, 85 dB ripple rejection at 1 kHz',
 rows='''vin_V|3|1.9//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
vout_V|3|±2%|1|VIN from VOUT + 1 V to 5.5 V, 0 to 700 mA, TJ -40 to 125 C
iout_max_A|3|//700|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|3|/0.02/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|3|/0.002/|10000*V|XDFN4, 1 to 700 mA|%/mA
current_limit_A|3|800/1000/|0.001|output at 90 %
current_short_A|3|/1050/|0.001|output at ground
quiescent_uA|3|/9.7/18|1|no load
shutdown_uA|3|/0.01/1|1|EN at 0.4 V or less, VIN 4.8 V
psrr@100|3|/83/|1|VOUT 3.3 V, 20 mA
psrr@1000|3|/85/|1|VOUT 3.3 V, 20 mA
psrr@10000|3|/80/|1|VOUT 3.3 V, 20 mA
psrr@100000|3|/63/|1|VOUT 3.3 V, 20 mA
noise_uV|3|/8.5/|1|rms, 10 Hz to 100 kHz, 20 mA
tj_max_C|3|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|2|/198/|1|XDFN4, JESD51-7 board
cout_min_uF|7|0.7//|1|effective; 1 uF is recommended
cout_esr_mohm|7|//1.7|1000|no minimum is required|ohm
en_high_V|3|1.2//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 parts=[dict(mpn=f'NCP167{a}MX{n}TBG',v=v,rows=f'dropout@0.7|3|{d}|1|output 100 mV low' if d else '',figures=fg,doubts=db,
    notes=['With active output discharge (version A).' if a=='A' else 'Without active output discharge (version B).'],
    gaps={} if d else dict(dropout_mV='the table gives 1.8 V and 3.3 V outputs only (315 and 190 mV typ at 700 mA, p. 3)'))
  for a,n,v,d,fg,db in (
   ('A','180',1.8,'/315/450',[at('dropout',4,3,(.7999,.4999),(.74692,.38211),'VOUT 1.8 V, 25 C','Figure 6 dropout voltage vs. output current',scale=(1,1000))],
     [dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 700 mA the table on p. 3 gives 315 mV typical, Figure 6 on p. 4 shows about 358 mV; the sheet does not say which package the figure is of.',used='dropout_mV holds the table; the curve holds the figure')]),
   ('A','280',2.8,'',[],[]),
   ('A','285',2.85,'',[at('dropout',4,4,(.7999,.3),(.74575,.22503),'VOUT 2.85 V, 25 C','Figure 7 dropout voltage vs. output current',scale=(1,1000)),
     eyes('ground',4,'Figure 5 ground current vs. output current','VIN 3.85 V, VOUT 2.85 V, 25 C','0.0001:12 0.0003:35 0.0006:95 0.001:105 0.003:130 0.01:170 0.03:245 0.1:400 0.3:680 0.7:1180',('log',1e-6,1),('linear',0,1800),uncertainty='read by eye from the figure, about 10 % above 1 mA')],[]),
   ('A','300',3.0,'',[],[]),
   *((a,'330',3.3,'/190/290',[at('dropout',4,5,(.7999,.3),(.74448,.21371),'VOUT 3.3 V, 25 C','Figure 8 dropout voltage vs. output current',scale=(1,1000)),
     eyes('psrr',6,'Figure 15 power supply rejection ratio vs. current','VIN 3.8 V, VOUT 3.3 V, 20 mA, 1 uF; the axis is printed in kHz with values that can only be Hz','100:83 1000:83 10000:82 20000:77 50000:67 100000:62 200000:60 300000:58 500000:55 700000:45 1000000:39 1500000:40 2000000:44 3000000:52 4300000:62 6000000:52 10000000:44',*HZ(100,1e7,100),uncertainty=BYEYE)],[]) for a in 'AB'),
   ('A','350',3.5,'',[],[]))])

fam(file='ncp160',pad='GND',at='onsemi',maker='onsemi',family='NCP160',rev='July, 2024 - Rev. 21',pins=XDFN4PINS,pkg=XDFN4_ON(21),drawn='0.90/1.10 0.90/1.10 0.33/0.43',
 summary='250 mA low-noise low-dropout regulator with enable, {out}, 1.9-5.5 V input, 98 dB ripple rejection at 1 kHz',
 rows='''vin_V|4|1.9//5.5|1|operating input voltage
vin_abs_max_V|3|-0.3//6|1|VIN
vout_V|4|±2%|1|VIN = VOUT + 1 V, 0 to 250 mA, TJ -40 to 125 C
iout_max_A|4|//250|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|4|/0.02/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|4|/0.001/|10000*V|1 to 250 mA|%/mA
current_limit_A|4|250/700/|0.001|output at 90 %
current_short_A|4|/690/|0.001|output at ground
quiescent_uA|4|/18/23|1|no load
shutdown_uA|4|/0.01/1|1|EN at 0.4 V or less, VIN 4.8 V
psrr@100|4|/91/|1|20 mA
psrr@1000|4|/98/|1|20 mA
psrr@10000|4|/82/|1|20 mA
psrr@100000|4|/48/|1|20 mA
noise_uV|4|/10/|1|rms, 10 Hz to 100 kHz, 250 mA; 14 at 1 mA
tj_max_C|4|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/198.1/|1|XDFN4, JESD51-7 board
cout_min_uF|14|0.7//|1|effective; 1 uF is recommended
cout_esr_mohm|14|//2|1000|no minimum is required|ohm
en_high_V|4|1.2//|1|enabled
en_low_V|4|//0.4|1|disabled''',
 figures=[at('esr_max',11,3,(300,100),(249.98,2.1002),'no minimum is required','Figure 37 stability vs. ESR')],
 parts=[dict(mpn=f'NCP160{a}MX{n}TBG',v=v,rows=f'dropout@0.25|4|{d}|1|output 100 mV low',figures=fg,notes=['With active output discharge (version A).' if a=='A' else 'Without active output discharge (version B).'])
  for a,n,v,d,fg in (('A','180',1.8,'/180/250',[at('ground',6,5,(250,1.5),(250.28,.83954),'VOUT 1.8 V, 25 C','Figure 14 ground current vs. load current',scale=(1e-3,1e3)),at('dropout',7,2,(250,250),(250.29,159.6),'VOUT 1.8 V, 25 C','Figure 17 dropout voltage vs. load current')]),
   ('A','250',2.5,'/110/175',[]),('A','280',2.8,'/95/160',[]),('B','280',2.8,'/95/160',[]),('A','285',2.85,'/95/160',[]),('A','300',3.0,'/90/155',[]),
   ('A','330',3.3,'/80/145',[at('ground',7,0,(250,1.5),(250.28,.81477),'VOUT 3.3 V, 25 C','Figure 15 ground current vs. load current',scale=(1e-3,1e3)),at('dropout',7,3,(250,150),(250.33,83.758),'VOUT 3.3 V, 25 C','Figure 18 dropout voltage vs. load current')]),
   ('A','500',5.0,'/75/105',[]))])

fam(file='ncp110',pad='GND',at='onsemi',maker='onsemi',family='NCP110',rev='July, 2024 - Rev. 13',pins=XDFN4PINS,pkg=XDFN4_ON(16),drawn='0.90/1.10 0.90/1.10 0.33/0.43',
 summary='200 mA low-noise low-dropout regulator with enable and output discharge, {out}, 1.1-5.5 V input, 95 dB ripple rejection at 1 kHz',
 rows='''vin_V|3|1.1//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
iout_max_A|3|//200|0.001|range of the load regulation
line_regulation_mV_V|3|/0.02/|10*V|VIN from VOUT + 0.5 V to 5.5 V|%/V
load_regulation_mV_A|3|/0.001/|10000*V|1 to 200 mA|%/mA
current_limit_A|3|225/300/|0.001|output at 90 %
current_short_A|3|/300/|0.001|output at ground
quiescent_uA|3|/20/25|1|no load
shutdown_uA|3|/0.01/1.0|1|EN at 0.2 V or less, VIN 1.1 V
psrr@100|3|/90/|1|20 mA, VIN = VOUT + 0.3 V
psrr@1000|3|/95/|1|20 mA, VIN = VOUT + 0.3 V
psrr@10000|3|/85/|1|20 mA, VIN = VOUT + 0.3 V
psrr@100000|3|/55/|1|20 mA, VIN = VOUT + 0.3 V
noise_uV|3|/8.8/|1|rms, 10 Hz to 100 kHz
tj_max_C|3|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|2|/208/|1|XDFN4, JESD51-7 board
cout_min_uF|12|0.6//|1|effective; 1 uF is recommended
cout_esr_mohm|12|//1.6|1000|no minimum is required|ohm
en_high_V|3|0.7//|1|enabled
en_low_V|3|//0.2|1|disabled''',
 figures=[at('esr_max',6,3,(200,100),(199.98,1.7016),'VOUT 1.2 V','Figure 18 maximum COUT ESR vs. output current')],
 parts=[dict(mpn=f'NCP110AMX{n}TBG',v=v,rows=f"vout_V|3|{a}|1|VIN = VOUT + 0.3 V and at least 1.1 V, TJ -40 to 125 C"+d,figures=fg,gaps={} if d else dict(dropout_mV='the table has no row for this output; the 1.1 V minimum input sets the headroom'))
  for n,v,a,d,fg in (('080',.8,'±30mV','',[]),('100',1.0,'±30mV','',[]),
   ('105',1.05,'±30mV','\ndropout@0.05|3|/40/70|1|output 2 % low\ndropout@0.1|3|/70/130|1|output 2 % low',[eyes('psrr',8,'Figure 22 PSRR vs. frequency','VIN 1.35 V, VOUT 1.05 V, 20 mA, 1 uF','10:75 30:78 100:87 1000:85 5000:86 10000:83 30000:72 100000:58 200000:47 500000:39 1000000:38 2000000:40 3200000:51 10000000:33',*HZ(10,1e7,120),uncertainty=BYEYE)]),
   ('120',1.2,'±30mV','\ndropout@0.11|3|/60/140|1|output 2 % low\ndropout@0.2|3|/110/190|1|output 2 % low',[at('dropout',5,0,(200,160),(200,106.71),'VOUT 1.2 V, 25 C, chip-scale package','Figure 9 dropout voltage vs. output current'),
     eyes('ground',4,'Figure 8 ground current vs. output current','VOUT 1.2 V, 25 C','0.000001:20 0.00001:21 0.00005:24 0.0001:29 0.0002:50 0.0003:90 0.0004:150 0.0006:175 0.001:185 0.003:225 0.01:275 0.03:350 0.1:530 0.2:680',('log',1e-6,1),('log',10,1000),uncertainty='read by eye from the figure, about 7 %'),
     eyes('psrr',8,'Figure 23 PSRR vs. frequency','VIN 1.5 V, VOUT 1.2 V, 20 mA, 1 uF','10:75 30:78 100:95 200:97 1000:92 5000:90 10000:85 30000:72 100000:57 200000:52 400000:43 600000:35 2000000:36 3500000:51 10000000:32',*HZ(10,1e7,120),uncertainty=BYEYE)]),
   ('180',1.8,'±2%','\ndropout@0.2|3|/65/120|1|output 2 % low',[eyes('psrr',8,'Figure 24 PSRR vs. frequency','VIN 2.1 V, VOUT 1.8 V, 20 mA, 1 uF','10:78 30:82 100:92 200:95 1000:91 5000:89 10000:83 30000:70 100000:60 300000:52 600000:36 1000000:33 2000000:37 3500000:50 6000000:38 10000000:32',*HZ(10,1e7,120),uncertainty=BYEYE)]),
   ('280',2.8,'±2%','\ndropout@0.2|3|/45/100|1|output 2 % low',[]))])

fam(file='ncp703',at='onsemi',maker='onsemi',family='NCP703',rev='September, 2022 - Rev. 4',pins=SOT25,pkg=('SOT-23-5 (TSOP-5, case 483)',17,dual(5,2.4,.95,1.0,.7,left=3),''),
 summary='300 mA low-noise low-dropout regulator with enable and output discharge, {out}, 2-5.5 V input, 12 uA quiescent current',
 rows='''vin_V|3|2.0//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
vout_V|3|±2%|1|VIN from VOUT + 0.5 V to 5.5 V, 0 to 300 mA, TJ -40 to 125 C
iout_max_A|3|//300|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|3|/600/|0.001|VIN from VOUT + 0.5 V to 5.5 V, 10 mA; 450 up to 4.5 V|uV/V
load_regulation_mV_A|3|/20/|1|0 to 300 mA; printed in uV/mA
current_limit_A|3|310/450/750|0.001|output at 90 %
current_short_A|14|/520/|0.001|output at ground
quiescent_uA|3|/12/20|1|no load
ground@0.3|3|/200/|1|300 mA
shutdown_uA|3|/0.55/2|1|EN at 0 V, VIN 2 to 4.5 V, TJ -40 to 85 C
psrr@100|3|/70/|1|VIN 3 V, VOUT 2.5 V, 300 mA
psrr@1000|3|/68/|1|VIN 3 V, VOUT 2.5 V, 300 mA
psrr@10000|3|/53/|1|VIN 3 V, VOUT 2.5 V, 300 mA
noise_uV|3|/13/|1|rms, 100 Hz to 100 kHz, VOUT 2.5 V, VIN 3 V, 300 mA
uvlo_rising_V|3|1.2/1.6/1.9|1|VIN rising
tj_max_C|3|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/241/|1|TSOP-5, 645 mm2 of 1 oz copper
cout_min_uF|13|0.1//|1|effective; 1 uF is recommended
cout_esr_mohm|13|//900|1|no minimum is required
en_high_V|3|0.9//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 figures=[eyes('esr_max',9,'Figure 34 output capacitor ESR vs. output current','COUT 1 uF, the lower of two nearly equal curves (0.8 V and 3.3 V outputs)','0.0035:9.91 0.0044:7.07 0.0065:4.42 0.01:3.0 0.017:1.95 0.0278:1.49 0.04:1.30 0.0658:1.17 0.1:1.135 0.147:1.08 0.21:1.0 0.3:0.903',('linear',0,.3),('log',.1,10),uncertainty='points of the vector curve, about 1 %')],
 gaps=dict(dropout_mV='the table gives a 2.5 V output only: 180 mV typ, 300 mV max at 300 mA (p. 3), a voltage that is not in the order table'),
 parts=[dict(mpn=f'NCP703SN{n}T1G',v=v,figures=fg,doubts=[dict(kind='figure',keys=['ground_current_vs_current'],says='At 300 mA the table on p. 3 gives 200 uA of ground current, Figure 7 on p. 5 shows about 245 uA.',used='the curve holds the figure, the table curve the table')] if fg else [])
  for n,v,fg in (('18',1.8,[]),('28',2.8,[]),('30',3.0,[]),('33',3.3,[at('ground',5,1,(300,350.1),(294.28,244.59),'VOUT 3.3 V','Figure 7 ground current vs. output current'),
   eyes('psrr',9,'Figure 31 power supply rejection ratio','VIN 3.8 V, VOUT 3.3 V, 300 mA, 1 uF','10:57 30:63 60:75 100:85 200:76 500:70 1000:64 3000:55 10000:43 30000:33 100000:24 200000:20 400000:19.5 1000000:23 2000000:33 2700000:41 5000000:26 10000000:22',*HZ(10,1e7,100),uncertainty=BYEYE)]))])

MC275 = {'DT':(('TO-252 (DPAK, case 369C)',11,DPAK_ON[2],''),'6.54 6.10 2.28','VIN GND VOUT',92,'6.0','DPAK','GND'),
 'D':(('SO-8 (SOIC-8, case 751)',14,[[str(i+1),-2.75 if i<4 else 2.75,round((1.5-(i if i<4 else 7-i))*-1.27,4),1.52,.6] for i in range(8)],''),'4.80/5.00 3.80/4.00 1.35/1.75','VIN GND GND NC NC GND GND VOUT',160,'25','SOIC-8',None),
 'ST':(('SOT-223 (case 318E)',10,None,'the sheet has no drawing of this package'),None,'VIN GND VOUT',245,'15','SOT-223','GND')}
fam(file='mc33275',at='onsemi',maker='onsemi',family='MC33275',rev='January, 2022 - Rev. 21',
 summary='300 mA bipolar low-dropout regulator, {out}, up to 13 V input, 125 uA quiescent current',
 rows='''vin_V|3|//12|1|end of the line regulation range; at least VOUT + the dropout
vin_abs_max_V|2|//13|1|VCC
iout_max_A|2|//300|0.001|maximum rating
line_regulation_mV_V|3|/2.0/10|1/(11-V)|VIN from VOUT + 1 V to 12 V, 250 mA, 25 C|mV
load_regulation_mV_A|3|/5.0/25|4|0 to 250 mA, 25 C|mV
dropout@0.01|3|/25/100|1|output 100 mV low, maximum over TJ -40 to 125 C
dropout@0.1|3|/115/200|1|output 100 mV low, maximum over TJ -40 to 125 C
dropout@0.25|3|/220/400|1|output 100 mV low, maximum over TJ -40 to 125 C
dropout@0.3|3|/260/500|1|output 100 mV low, maximum over TJ -40 to 125 C
quiescent_uA|3|/125/200|1|no load, VIN = VOUT + 1 V; 1500 typ when the input is 0.5 V below the output
current_short_A|3|/450/|0.001|output shorted; the sheet calls it the current limit
psrr@120|3|65/75/|1|VIN from VOUT + 1.5 V to VOUT + 5.5 V
noise_uV|3|/160/|1|rms, 10 Hz to 100 kHz, 50 mA, 1 uF; 46 with 200 uF
tj_abs_max_C|2|//150|1|maximum rating; the limits hold from -40 to 125 C
cout_esr_mohm|8|//8|1000|output capacitor, maximum above 100 mA, read from Figure 16; about 45 ohm at 20 mA|ohm''',
 figures=[eyes('ground',6,'Figure 10 ground pin current versus ambient temperature','VIN not named, 25 C','0.05:1000 0.1:2100 0.25:6600',('linear',0,.3),('linear',0,8000),uncertainty='read by eye from the figure, about 100 uA'),
  eyes('esr_max',8,'Figure 16 ESR for VOUT 3.0 V','VOUT 3.0 V, 1 uF at input and output','0.01:100 0.02:45 0.04:20 0.06:12 0.1:8.5 0.3:8',('linear',0,.3),('log',.1,100),uncertainty='read by eye from the figure, about 15 %'),
  eyes('psrr',7,'Figure 14 ripple rejection','250 mA; the voltages are not named','100:65.5 300:65.5 500:65 1000:63 2000:59 5000:52 10000:47 20000:40 50000:28 100000:18',*HZ(100,1e5,70),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 3 gives 75 dB typical and 65 dB minimum at 120 Hz, Figure 14 on p. 7 shows about 66 dB there.',used='psrr_dB holds the table; the curve holds the figure')],
 gaps=dict(current_limit_A='the table gives the current into a shorted output only (450 mA typ, p. 3)',en_high_V='the part has no enable pin'),
 parts=[dict(mpn=m,v=v,pkg=MC275[k][0],body=MC275[k][1],pins=MC275[k][2],tab=MC275[k][6],
   rows=f'vout_V|3|{o}|1|0 to 100 mA, TJ -40 to 125 C; 1 % at 25 C and 0 to 250 mA\ncout_min_uF|8|{c}//|1|output to ground, for stability; 0.68 recommended when it is far from the part\ntheta_ja_K_W|2|/{MC275[k][3]}/|1|{MC275[k][5]}\ntheta_jc_K_W|2|/{MC275[k][4]}/|1|{MC275[k][5]}',
   notes=['The order table names case 369A for this part; the drawing in the sheet is of case 369C.'] if k=='DT' else [])
  for m,v,k,o,c in (('MC33275DT-2.5RKG',2.5,'DT','2.450//2.550','0.33'),('MC33275D-3.0R2G',3.0,'D','2.940//3.060','0.33'),('MC33275D-3.3R2G',3.3,'D','3.234//3.366','0.33'),('MC33275DT-3.3RKG',3.3,'DT','3.234//3.366','0.33'),('MC33275ST-3.3T3G',3.3,'ST','3.234//3.366','0.33'),('NCV33275ST3.3T3G',3.3,'ST','3.234//3.366','0.33'),
   ('MC33275D-5.0R2G',5.0,'D','4.900//5.100','0.22'),('MC33275DT-5.0RKG',5.0,'DT','4.900//5.100','0.22'),('MC33275ST-5.0T3G',5.0,'ST','4.900//5.100','0.22'),('NCV33275ST-5.0T3G',5.0,'ST','4.900//5.100','0.22'))])

fam(file='ncp711',at='onsemi',maker='onsemi',family='NCP711',rev='February, 2025 - Rev. 4',pkg=('SOT-23-5 (TSOP-5, case 483)',10,dual(5,2.4,.95,1.0,.7,left=3),''),drawn='2.850/3.150 1.350/1.650 0.900/1.100',
 summary='100 mA low-dropout regulator with enable, {out}, 2.7-18 V input, 1.3 uA quiescent current',
 rows='''vin_V|4|2.7//18|1|recommended input voltage
vin_abs_max_V|4|-0.3//22|1|VIN
iout_max_A|4|//100|0.001|range of the load regulation
dropout@0.1|5|/215/355|1|output 100 mV low
quiescent_uA|4|/1.3/2.5|1|no load, VIN up to 18 V
ground@0.1|4|/325/450|1|100 mA
shutdown_uA|4|/0.35/1.5|1|EN at 0 V, VIN 18 V
current_limit_A|4|140/250/450|0.001|output 100 mV low
current_short_A|5|140/250/450|0.001|output at ground
psrr@10|5|/80/|1|VIN = VOUT + 2 V, 10 mA
psrr@10000|5|/70/|1|VIN = VOUT + 2 V, 10 mA
psrr@100000|5|/42/|1|VIN = VOUT + 2 V, 10 mA
psrr@1000000|5|/48/|1|VIN = VOUT + 2 V, 10 mA
noise_uV|5|/240/|1|rms, 10 Hz to 100 kHz, 5 V output
uvlo_rising_V|5|1.6/1.95/2.6|1|VIN rising
tj_max_C|4|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|4|/178/|1|TSOP-5, JESD51-7 board
theta_jc_K_W|4|/93/|1|TSOP-5, case top
en_high_V|5|1.05//|1|highest rising threshold
en_low_V|5|//0.7|1|lowest rising threshold; the hysteresis of 0.01 to 0.2 V comes off it''',
 gaps=dict(cout_min_uF='no minimum is stated; the table holds for 1 uF of effective capacitance (p. 4)',cout_esr_mohm='the sheet states no limit',line_regulation_mV_V='at most 0.2 % of the output from VOUT + 1 V to 18 V (p. 4), not a slope',load_regulation_mV_A='at most 0.4 % of the output from 0.1 to 100 mA (p. 4), not a slope'),
 parts=[dict(mpn=f'NCP711ASN{n}T1G',v=v,pins=f"IN GND EN {'NC' if v else 'ADJ'} OUT",rows='vout_V|4|-1%,+2%|1|TJ -40 to 125 C; 1 % up to 85 C' if v else 'reference_V|4|/1.2/|1|ADJ pin; -1 to +2 % over temperature\nvout_V|1|1.2//17|1|adjustable range',
      equations={} if v else dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R1/R2) + I_ADJ*R1, R1 from OUT to ADJ, R2 from ADJ to ground, V_ADJ 1.2 V',loc='p. 2',check='R1 2.4 Mohm, R2 750 kohm: 1.2*4.2 = 5.04 V (computed); figure 2 has them for 5 V')))
  for n,v in (('ADJ',None),('300',3.0),('330',3.3),('500',5.0))])

fam(file='ncp731',at='onsemi',maker='onsemi',family='NCP731',rev='December, 2022 - Rev. 3',pkg=('MSOP-8 with pad (case 846AT)',17,dual(8,4.4,.65,1.4,.45,pad=(1.57,1.89)),''),drawn='3.00 3.00 1.10',
 summary='150 mA low-noise low-dropout regulator with enable and soft start, {out}, 2.7-38 V input, 48 uA quiescent current',
 rows='''vin_V|4|2.7//38|1|recommended input voltage
vin_abs_max_V|3|-0.3//40|1|IN
iout_max_A|4|0.1//150|0.001|range of the output accuracy
dropout@0.15|4|/230/480|1|output 100 mV low
quiescent_uA|4|/48/100|1|no load, VIN up to 38 V
ground@0.15|4|/400/|1|150 mA
shutdown_uA|4|/0.07/1.0|1|EN at 0 V, VIN 38 V
current_limit_A|4|210/295/450|0.001|output 100 mV low
current_short_A|4|210/365/450|0.001|output at ground
psrr@10|4|/80/|1|VIN = VOUT + 2 V, 10 mA
psrr@10000|4|/70/|1|VIN = VOUT + 2 V, 10 mA
psrr@100000|4|/42/|1|VIN = VOUT + 2 V, 10 mA
psrr@1000000|4|/48/|1|VIN = VOUT + 2 V, 10 mA
uvlo_rising_V|4|2.43/2.55/2.69|1|VIN rising
tj_max_C|4|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/44/|1|JEDEC board, 645 mm2 of copper
theta_jc_K_W|3|/99/|1|case top; 19 at the pad
cout_min_uF|14|1//1000|1|effective
cout_esr_mohm|14|1//50|1|output capacitor
en_high_V|4|1.1//|1|highest rising threshold
en_low_V|4|//0.7|1|lowest rising threshold; the hysteresis of 0.02 to 0.2 V comes off it''',
 figures=[at('ground',5,1,(150,350),(149.77,327.03),'VIN = VOUT + 1 V, 25 C','Figure 7 ground current vs. load'),
  eyes('dropout',6,'Figure 15 dropout voltage vs. IOUT','25 C, all versions','0:0 0.15:240',('linear',0,.16),('linear',0,500),uncertainty='read by eye from the figure, about 10 mV; a straight line')],
 gaps=dict(line_regulation_mV_V='no row; the output accuracy covers the input range (p. 4)',load_regulation_mV_A='no row; the output accuracy covers 0.1 to 150 mA (p. 4)'),
 parts=[dict(mpn=f'NCP731ADN{n}R2G',v=v,pins=f"OUT {'FF' if v else 'ADJ'} NC GND EN SS NC IN GND",
   rows=('vout_V|4|±1.5%|1|VIN from VOUT + 1 V to 38 V, 0.1 to 150 mA, TJ -40 to 125 C' if v else 'reference_V|4|/1.2/|1|ADJ pin\nvout_V|4|1.2//35|1|adjustable range\nnoise_uV|4|/15/|1|rms, 10 Hz to 100 kHz, VOUT 3.3 V, 10 nF feed-forward'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R1/R2) + I_ADJ*R1, R1 from OUT to ADJ, R2 from ADJ to ground, V_ADJ 1.2 V',loc='p. 14',check='R1 85.5 kohm, R2 27 kohm: 1.2*4.1667 = 5.00 V (computed); figure 59 has them for 5 V')))
  for n,v in (('ADJ',None),('330',3.3),('500',5.0))])


fam(file='C526385',maker='Diodes Incorporated',family='AP7366',drawn='2.90/3.10 1.50/1.70 1.00/1.40',rev='DS41529 Rev. 4 - 3',pins=SOT25,pkg=('SOT-23-5 (SOT25)',13,dual(5,2.4,.95,.8,.55,left=3),''),
 notes=['The maker marks this part as not recommended for new designs and names AP7366EA in its place.'],
 summary='600 mA low-dropout regulator with enable, {out}, 2.2-6 V input, 60 uA quiescent current',
 rows='''vin_V|3|2.2//6|1|recommended operating conditions
vin_abs_max_V|3|//6.5|1|IN
iout_max_A|3|0//600|0.001|recommended operating conditions
quiescent_uA|4|/60/80|1|no load
shutdown_uA|4|/0.05/1.0|1|EN at 0 V
line_regulation_mV_V|4|/0.01/0.1|10*V|VIN from VOUT + 1 V|%/V
psrr@1000|4|/75/|1|100 mA
psrr@10000|4|/55/|1|100 mA
current_limit_A|4|0.66/1.0/|1|
current_short_A|4|/250/|0.001|output shorted
tj_abs_max_C|3|//150|1|absolute maximum
theta_ja_K_W|5|/169/|1|SOT25
theta_jc_K_W|5|/31/|1|SOT25
cout_min_uF|8|2.2//|1|output capacitor
cout_esr_mohm|8|10//300|1|output capacitor
en_high_V|4|1.0//|1|enabled
en_low_V|4|//0.3|1|disabled''',
 gaps=dict(load_regulation_mV_A='the table gives limits of 1 % (1.5 % up to 1.2 V) from 1 to 600 mA (p. 4), not a slope'),
 parts=[dict(mpn=f'AP7366-{n}W5-7',v=v,rows=f'vout_V|4|{a}|1|10 mA, TA 25 C\ndropout@0.3|4|{d}|1|output 2 % low\ndropout@0.6|4|{e}|1|output 2 % low')
  for n,v,a,d,e in (('12',1.2,'±0.015V','/480/700','/800/1000'),('18',1.8,'0.99x,1.01x','/160/250','/320/420'),('25',2.5,'0.99x,1.01x','/125/190','/250/380'),('28',2.8,'0.99x,1.01x','/115/180','/230/350'),('33',3.3,'0.99x,1.01x','/105/160','/210/320'))])


NDP3 = ('TO-252-3 (NDP0003B)',35,[['1',-4.38,-2.285,2.15,1.3],['3',-4.38,2.285,2.15,1.3],['TAB',2.285,0,5.7,5.5]],'4.38 2.285 2.15 1.3 5.7 5.5 4.57')
NDC5 = ('SOT-223 (5 pins, NDC0005A)',33,[[str(i+1),-3.15,round((i-1.5)*1.5,3),1.5,1.0] for i in range(4)]+[['TAB',3.15,0,1.5,3.3]],'')
NGG6 = ('WSON-6 (NGG0006A)',37,dual(6,2.8,.95,.6,.35,pad=(1.6,2.1)),'')
fam(file='lp38693',maker=TI,family='LP3869x',
 summary='500 mA CMOS low-dropout regulator, {out}, 2.7-10 V input, 55 uA quiescent current',
 rows='''vin_V|4|2.7//10|1|recommended operating conditions; at least VOUT + 0.5 V
vin_abs_max_V|4|-0.3//12|1|every pin
vout_V|5|±4%|1|0.1 mA to 0.5 A, VIN from VOUT + 1 V to 10 V, over the operating temperature; 2 % at 25 C
iout_max_A|5|//0.5|1|range of the output accuracy and load regulation
line_regulation_mV_V|5|/0.03/0.1|10*V|VIN from VOUT + 0.5 V to 10 V, 25 mA, maximum over temperature|%/V
load_regulation_mV_A|5|/1.8/5|10*V|1 mA to 0.5 A, maximum over temperature|%/A
quiescent_uA|6|/55/100|1|0.1 mA to 0.5 A, VIN up to 10 V, maximum over temperature
current_limit_A|6|/850/|0.001|foldback limit with less than 4 V from input to output; 350 above 5 V
psrr@120|6|/55/|1|VIN = VOUT + 2 V
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|16|1//|1|ceramic, for stability; 10 in the tables
cout_esr_mohm|16|5//500|1|output capacitor''',
 parts=[dict(mpn=f'{m}-{v:.1f}/NOPB',v=v,pkg=pk,drawn=dr,pins=pins,**({'tab':'GND'} if tab else {}),notes=['The sheet numbers the tab as pin 5.'] if 'MP' in m else [],
   rows=th+(f'\ndropout@0.1|5|{d[0]}|1|output 100 mV low, maximum over temperature\ndropout@0.5|5|{d[1]}|1|output 100 mV low, maximum over temperature' if d else '')
    +('\nshutdown_uA|6|/0.001/1|1|EN at 0.4 V or less\nen_high_V|6|1.8//|1|enabled, VIN 4 V; 3 at 6 V, 4 at 10 V\nen_low_V|6|//0.4|1|disabled' if en else ''),
   gaps={**({} if d else dict(dropout_mV='no row for this output; the 2.7 V minimum input sets the headroom')),**({} if en else dict(en_high_V='this version has no enable pin'))},
   figures=[eyes('psrr',7,'Figure 4 ripple rejection','VIN 5.3 V, VOUT 3.3 V, 10 uF, 10 mA','10:50 100:49.5 300:47 1000:43 3000:36 10000:28 20000:23.5 50000:27 100000:24.5',*HZ(10,1e5,60),uncertainty=BYEYE)] if v==3.3 else [])
  for m,pk,dr,pins,tab,en,th in (
   ('LP38691DT',NDP3,None,'OUT GND IN',1,0,'theta_ja_K_W|5|/50.5/|1|TO-252, JEDEC high-K board\ntheta_jc_K_W|5|/52.6/|1|TO-252, case top; 1.5 at the tab'),
   ('LP38693MP',NDC5,'6.5 3.56 1.8','EN NC OUT IN',1,1,'theta_ja_K_W|5|/68.5/|1|SOT-223, JEDEC high-K board\ntheta_jc_K_W|5|/52.2/|1|SOT-223, case top'),
   ('LP38693SD',NGG6,'3.0 3.0 0.8','IN GND EN OUT SNS IN GND',0,1,'theta_ja_K_W|5|/50.6/|1|WSON, JEDEC high-K board\ntheta_jc_K_W|5|/44.4/|1|WSON, case top; 5.4 at the pad'))
  for v,d in ((1.8,None),(2.5,('/80/145','/430/725')),(3.3,('/65/110','/330/550')),(5.0,('/45/100','/250/450')))])

fam(file='lp3990',maker=TI,family='LP3990',pkg='DBV5',pins='IN GND EN NC OUT',
 summary='150 mA CMOS low-dropout regulator with enable, {out}, 2-6 V input, 43 uA quiescent current',
 rows='''vin_V|4|2//6|1|recommended operating conditions; at least VOUT + 0.5 V
vin_abs_max_V|4|-0.3//6.5|1|input
vout_V|5|±4%|1|over line and load, TJ -40 to 125 C, SOT-23; 1.5 % at 1 mA and 25 C
iout_max_A|5|//150|0.001|maximum output current
line_regulation_mV_V|5|/0.02/0.1|10*V|VIN from VOUT + 1 V to 6 V|%/V
quiescent_uA|5|/43/80|1|no load
ground@0|5|/43/80|1|no load
ground@0.15|5|/65/120|1|150 mA
shutdown_uA|5|/0.002/0.2|1|EN at 0.4 V
current_short_A|5|/550/1000|0.001|output at 0 V, VIN 6 V
psrr@1000|5|/55/|1|1 to 150 mA
psrr@10000|5|/35/|1|150 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/165.2/|1|DBV
theta_jc_K_W|4|/69.9/|1|DBV, case top
cout_min_uF|6|0.7/1/500|1|the lower limit over the full junction temperature range
cout_esr_mohm|6|5//|1|output capacitor; no upper limit is stated
en_high_V|6|0.95//|1|enabled
en_low_V|6|//0.4|1|disabled''',
 figures=[at('ground',7,1,(150,80.11),(149.46,61.166),'25 C, VOUT 1.5 V','Figure 2 ground current vs load current')],
 gaps=dict(current_limit_A='the table gives the current into a short only (550 mA typ, p. 5)'),
 parts=[dict(mpn=f'LP3990MF-{v:.1f}/NOPB',v=v,rows=('dropout@0.15|5|/120/200|1|output 100 mV low; for outputs above 2 V\n' if v>2 else '')+f"load_regulation_mV_A|5|{'/0.002/0.005' if v>=2 else '/0.003/0.008'}|10000*V|1 to 150 mA, SOT-23|%/mA",
   gaps={} if v>2 else dict(dropout_mV='the table gives it for outputs above 2 V only (p. 5 note 4); the 2 V minimum input sets the headroom'))
  for v in (1.2,1.8,2.5,2.8,3.3)])

fam(file='tps7a8101',maker=TI,family='TPS7A81',pkg='DRB8A',pins='OUT OUT FB GND EN NR IN IN GND',
 summary='1 A low-noise low-dropout regulator with enable and soft start, {out} 0.8-6 V, 2.2-6.5 V input, 82 dB ripple rejection at 1 kHz',
 rows='''vin_V|4|2.2//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN
vout_V|5|0.8//6|1|adjustable range
reference_V|5|0.79/0.8/0.81|1|internal reference
iout_max_A|4|0//1|1|recommended operating conditions
line_regulation_mV_V|5|/150/|0.001|VIN from VOUT + 0.5 V to 6.5 V, 100 mA|uV/V
load_regulation_mV_A|5|/2/|1|100 mA to 1 A; printed in uV/mA
dropout@0.5|5|//250|1|FB at ground, VIN at least 2.2 V
dropout@0.75|5|//350|1|FB at ground, VIN at least 2.5 V
dropout@1|5|//500|1|FB at ground, VIN at least 2.5 V
current_limit_A|5|1100/1400/2000|0.001|output at 85 %, VIN at least 3.3 V
quiescent_uA|5|/60/100|1|ground current at 1 mA
ground@1|5|/350/|1|1 A
shutdown_uA|5|/0.2/2|1|EN at 0.4 V or less, 0 to 85 C
psrr@100|5|/80/|1|VIN 4.3 V, VOUT 3.3 V, 750 mA
psrr@1000|5|/82/|1|VIN 4.3 V, VOUT 3.3 V, 750 mA
psrr@10000|5|/78/|1|VIN 4.3 V, VOUT 3.3 V, 750 mA
psrr@100000|5|/60/|1|VIN 4.3 V, VOUT 3.3 V, 750 mA
psrr@1000000|5|/54/|1|VIN 4.3 V, VOUT 3.3 V, 750 mA
noise_uV|5|/23.5/|1|rms, 100 Hz to 100 kHz, VOUT 3.3 V, 100 mA, 470 nF at NR and across R1
uvlo_rising_V|5|1.86/2/2.10|1|VIN rising
tj_max_C|5|-40//125|1|operating junction temperature
theta_ja_K_W|4|/47.8/|1|DRB; the table heads the column DRV
theta_jc_K_W|4|/53.9/|1|DRB, case top; 7.4 at the pad
cout_min_uF|3|4.7//|1|any type of capacitor, for stability
cout_esr_mohm|13|//1|1000|output capacitor, maximum|ohm
en_high_V|5|1.35//|1|enabled; 1.2 with VIN up to 3.6 V
en_low_V|5|0//0.4|1|disabled''',
 figures=[at('dropout',7,1,(1000,500),(999.81,213),'25 C','Figure 8 dropout voltage vs load current')],
 parts=[dict(mpn='TPS7A8101DRBR',equations=dict(output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground',loc='p. 14 equation 2',check='R1 31.25 kohm, R2 10 kohm: 0.8*4.125 = 3.30 V (computed)')))])

fam(file='tps730',maker=TI,family='TPS730',notes=TWOCHIPS,
 summary='200 mA CMOS low-dropout regulator with enable, {out}, 2.7-5.5 V input',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|new chip; 6 for the legacy chip
iout_max_A|4|0//200|0.001|recommended operating conditions
current_limit_A|5|320//460|0.001|output at 90 %, new chip
current_short_A|5|/175/|0.001|output at 0 V, new chip
quiescent_uA|5|/250/1000|1|ground current from 0 to 200 mA, new chip; 170 typ, 220 max for the legacy chip
shutdown_uA|5|/0.01/1|1|EN at 0 V, new chip
psrr@100|6|/65/|1|200 mA, new chip
psrr@10000|6|/49/|1|200 mA, new chip; 70 for the legacy chip
psrr@100000|6|/39/|1|200 mA, new chip
uvlo_rising_V|6|1.32//1.6|1|VIN rising, new chip; 2.25 to 2.65 for the legacy chip
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|4|2.2/10/|1|recommended operating conditions; 4.7 for outputs below 1.8 V
en_high_V|6|0.85//|1|enabled, new chip; 1.7 for the legacy chip
en_low_V|6|0//0.425|1|disabled, new chip; 0.7 for the legacy chip''',
 gaps=dict(cout_esr_mohm='the sheet states no limit'),
 parts=[dict(mpn=f'TPS730{n}DBVR',v=v,pkg='DBV5' if v else 'DBV6',pins='IN GND EN NC OUT' if v else 'IN GND EN NC FB OUT',
   rows=(f'theta_ja_K_W|5|/182.3/|1|DBV, 5 pins, new chip\ntheta_jc_K_W|5|/114.8/|1|DBV, 5 pins, new chip, case top\nvout_V|5|±2%|1|0 to 200 mA, VIN from VOUT + 1 V to 5.5 V, TJ -40 to 125 C\nline_regulation_mV_V|5|/0.05/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V\nload_regulation_mV_A|5|/5/|5|0 to 200 mA|mV' if v else
     'theta_ja_K_W|5|/171.7/|1|DBV, 6 pins, new chip\ntheta_jc_K_W|5|/110.8/|1|DBV, 6 pins, new chip, case top\nreference_V|5|1.201/1.225/1.25|1|FB\nvout_V|4|//5|1|recommended operating conditions; from the feedback voltage of 1.225 V\nload_regulation_mV_A|5|/5/|5|0 to 200 mA|mV')
    +('' if v and v<2.7 else '\ndropout@0.2|5|/120/210|1|input 0.1 V below the nominal output'),
   figures=[] if v and v<2.7 else [eyes('dropout',10,'Figure 5-24 dropout voltage vs output current','25 C, new chip, VOUT 2.8 V','0:0 0.032:30 0.2:40',('linear',0,.2),('linear',0,80),uncertainty='read by eye from the figure, about 1 mV')],
   doubts=[] if v and v<2.7 else [dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 200 mA the table on p. 5 gives 120 mV typical without naming a chip, Figure 5-24 on p. 10 shows about 40 mV for the new chip and Figure 5-23 about 155 mV for the legacy one.',used='dropout_mV holds the table; the curve holds the new-chip figure')],
   gaps=(dict(dropout_mV='not measured for this output, where the 2.7 V minimum input sets the headroom (p. 6 note 2)') if v<2.7 else {}) if v else dict(line_regulation_mV_V='0.05 %/V typ (p. 5): in mV/V it depends on the output that is set'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_REF 1.225 V',loc='p. 17 equation 1',check='R1 51 kohm, R2 30.1 kohm: 1.225*(1 + 1.6944) = 3.30 V (computed)')))
  for n,v in (('01',None),('18',1.8),('25',2.5),('28',2.8),('285',2.85),('30',3.0),('33',3.3),('47',4.7))])

fam(file='tps7a33',maker=TI,family='TPS7A33',polarity='N',pkg='RGW',notes=NEG,pins='OUT NC FB NC NC NC GND NC NC NC NC NC EN NR/SS IN IN NC NC NC OUT GND',
 summary='1 A low-noise negative low-dropout regulator with enable and soft start, {out} 1.2-33 V, 3-35 V input, all negative',
 rows='''vin_V|6|3//35|1|magnitude, input voltage
vin_abs_max_V|5|//36|1|magnitude, IN to GND
reference_V|6|1.157/1.175/1.192|1|magnitude, TJ 25 C, FB
vout_V|6|1.175//33.2|1|magnitude, from the reference to the end of the range; 2.5 % over line, load and temperature
iout_max_A|5|0//1|1|recommended operating conditions
dropout@0.5|6|/290/|1|input at 95 % of the output
dropout@1|6|/325/800|1|input at 95 % of the output
current_limit_A|6|/1900/|0.001|output at 90 %
ground@0|6|/210/350|1|no load
ground@0.5|6|/5/|1000|500 mA|mA
shutdown_uA|6|/1/3|1|EN +0.4 V or -0.4 V
psrr@10000|6|/72/|1|VIN -6.2 V, VOUT -5 V, 22 uF, 10 nF at NR/SS and as feed-forward
noise_uV|6|/16/|1|rms, 10 Hz to 100 kHz, VIN -3 V, output at the reference, 22 uF, 10 nF at NR/SS
en_high_V|6|2//10|1|positive enable; a negative one of -2 V down to the input works too
en_low_V|6|0//0.4|1|positive side; disabled down to -0.4 V
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/33.7/|1|RGW
theta_jc_K_W|5|/30.4/|1|RGW, case top; 2.4 at the pad
cout_min_uF|5|10/47/|1|recommended operating conditions; ceramic''',
 figures=[eyes('dropout',8,'Figure 9 dropout voltage vs output current','25 C','0:3 0.025:60 0.05:84 0.1:117 0.2:168 0.4:255 0.6:336 0.8:417 1:475',('linear',0,1),('linear',0,1000),uncertainty='points of the vector curve, about 1 mV'),
  eyes('psrr',9,'Figure 17 power-supply rejection ratio vs IOUT','1 A, 22 uF, 10 nF at NR/SS; the voltages are not named','10:70 100:71 1000:71 5000:73 12000:82 30000:67 100000:52 250000:48 500000:50 1000000:58 1700000:69 3000000:55 10000000:33',*HZ(10,1e7,110),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 1 A the table on p. 6 gives 325 mV typical, Figure 9 on p. 8 shows 475 mV at 25 C.',used='dropout_mV holds the table; the curve holds the figure')],
 gaps=dict(line_regulation_mV_V='0.14 % typ from VOUT + 1 V to 35 V (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.4 % typ from 1 mA to 1 A (p. 6): in mV/A it depends on the output that is set',cout_esr_mohm='the sheet states no limit; it asks for low-ESR capacitors'),
 parts=[dict(mpn='TPS7A3301RGWR',equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_REF -1.175 V, at least 5 uA through the divider',loc='p. 15 equation 2',check='R1 200 kohm, R2 110 kohm: 1.175*(1 + 1.8182) = 3.31 V in magnitude (computed); the table has them for -3.3 V')))])

fam(file='lp2981',maker=TI,family='LP2981',pkg='DBV5',pins='IN GND ON/OFF NC OUT',notes=TWOCHIPS,
 summary='100 mA low-dropout regulator with enable, {out}, 2.5-16 V input, 69 uA quiescent current',
 rows='''vin_V|4|2.5//16|1|recommended operating conditions, new chip
vin_abs_max_V|3|-0.3//18|1|new chip; 16 for the legacy chip
vout_V|5|±1%|1|1 to 100 mA, TJ -40 to 125 C, new chip; the legacy chip has 3.5 %, 2.5 % in the A grade
iout_max_A|4|0//100|0.001|recommended operating conditions
line_regulation_mV_V|5|/0.002/0.014|10*V|VIN from VOUT + 1 V to 16 V, 25 C, new chip|%/V
load_regulation_mV_A|5|/0.1/0.5|10*V|1 to 100 mA, TJ -40 to 125 C, new chip|%/A
dropout@0.001|5|/11.5/14|1|output 100 mV low, 25 C, new chip
dropout@0.025|5|/110/132|1|output 100 mV low, 25 C, new chip
dropout@0.1|5|/160/175|1|output 100 mV low, 25 C, new chip; 218 max to 125 C
ground@0|6|/69/95|1|no load, 25 C, new chip
ground@0.001|6|/78/110|1|25 C, new chip
ground@0.025|6|/225/295|1|25 C, new chip
ground@0.1|6|/620/790|1|25 C, new chip
shutdown_uA|6|/1.12/2.75|1|ON/OFF below 0.15 V, VIN 16 V, TJ -40 to 125 C, new chip
current_limit_A|7|/350/|0.001|peak output current with the output 5 % low, new chip
current_short_A|6|/150/|0.001|output shorted
psrr@1000|7|/75/|1|10 uF at the output, new chip; 63 for the legacy chip
uvlo_rising_V|6|/2.2/2.4|1|VIN rising, new chip
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/178.6/|1|DBV, new chip
theta_jc_K_W|4|/77.9/|1|DBV, new chip, case top
cout_min_uF|4|1/2.2/200|1|new chip; at least 1 uF effective. 3.3 for the legacy chip
cout_esr_mohm|4|0//1|1000|new chip; the legacy chip needs the resistance range drawn in the application section|ohm
en_high_V|6|1.6//|1|on
en_low_V|6|//0.15|1|off''',
 figures=[eyes('dropout',9,'Figure 5-9 dropout voltage vs load current','25 C, VOUT 3.3 V, new chip','0:0 0.01:97 0.025:108 0.1:145',('linear',0,.1),('linear',0,300),uncertainty='read by eye from the figure, about 4 mV'),
  eyes('ground',9,'Figure 5-11 ground pin current vs load current','25 C, VOUT 3.3 V, new chip','0:75 0.002:115 0.01:160 0.02:215 0.03:265 0.04:315 0.05:365 0.06:430 0.07:520 0.08:600 0.09:640 0.1:670',('linear',0,.1),('linear',0,1200),uncertainty='read by eye from the figure, about 15 uA')],
 parts=[dict(mpn=f'LP2981{g}-{n}DBVR',v=v,notes=['The A grade differs from the standard one in the output tolerance of the legacy chip only.'] if g else []) for g in ('','A') for n,v in (('28',2.8),('30',3.0),('33',3.3),('50',5.0))])


fam(file='ncp708',pad='GND',open='the exposed pad is connected to GND inside; the sheet allows it open on the board (p. 2)',at='onsemi',maker='onsemi',family='NCP708',rev='February, 2026 - Rev. 3',pins='EN GND NC OUT SNS IN EP',pkg=('DFN-6 (UDFN6 3 x 3 mm, case 517DD)',10,dual(6,2.7,.95,.6,.45,pad=(1.8,2.6)),''),drawn='3.00 3.00 0.45/0.55',
 summary='1 A low-noise low-dropout regulator with enable and output sense, {out}, 2.4-5.5 V input',
 rows='''vin_V|4|2.4//5.5|1|operating input voltage
vin_abs_max_V|3|-0.3//6|1|VIN
vout_V|4|3.25/3.3/3.35|1|VIN from VOUT + 0.3 V to 5.25 V, 0 to 1 A, TJ -40 to 125 C
iout_max_A|4|//1|1|range of the output accuracy and load regulation
line_regulation_mV_V|4|/2/|1/(5.25-3.6)|VIN 3.6 to 5.25 V, 10 mA|mV
load_regulation_mV_A|4|/2/|1|0 to 1 A
dropout@1|4|/220/330|1|output 100 mV low
current_limit_A|4|1.1//|1|output at 90 %
quiescent_uA|4|/180/230|1|no load
ground@1|4|/200/|1|1 A
shutdown_uA|4|/0.1/1|1|EN at 0 V, VIN 2 to 5.5 V
psrr@1000|4|/70/|1|VIN 3.8 V, 100 mA
noise_uV|4|/100/|1|rms, 200 Hz to 100 kHz, VIN 3.6 V, 100 mA
uvlo_rising_V|4|1.2/1.6/1.9|1|VIN rising
tj_max_C|4|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|3|/55/|1|3 x 3 mm package; the sheet calls it WDFN6
cout_min_uF|8|4.7//|1|ceramic; output to ground
en_high_V|4|0.9//|1|enabled
en_low_V|4|//0.4|1|disabled''',
 figures=[at('dropout',5,1,(1000,285),(1000.2,229.04),'25 C','Figure 6 dropout voltage vs. output current'),
  at('ground',5,2,(1000,200),(999.98,184.8),'25 C','Figure 7 ground current vs. output current'),
  eyes('psrr',6,'Figure 15 power supply rejection ratio','VIN 3.8 V, 30 mA, 4.7 uF','10:77 20:78.5 40:79 60:77.5 150:78 400:73 600:70 1000:65 2000:60 5000:53 10000:48 40000:38.5 100000:32 200000:25 330000:20 370000:29 430000:22 500000:19.5 1000000:34',*HZ(10,1e6,90),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 4 gives 70 dB at 1 kHz and 100 mA, Figure 15 on p. 6 shows about 65 dB at 30 mA.',used='psrr_dB holds the table; the curve holds the figure')],
 gaps=dict(cout_esr_mohm='no limit is stated; a large ESR of a tantalum capacitor may cause oscillation (p. 8)'),
 parts=[dict(mpn='NCP708MU330TAG',v=3.3)])

fam(file='ncp699',at='onsemi',maker='onsemi',family='NCP699',rev='February, 2026 - Rev. 9',pins=SOT25,pkg=('SOT-23-5 (TSOP-5, case 483)',10,dual(5,2.4,.95,1.0,.7,left=3),''),drawn='2.850/3.150 1.350/1.650 0.900/1.100',
 summary='150 mA low-dropout regulator with enable, {out}, 2.1-6 V input, 40 uA quiescent current',
 rows='''vin_V|2|2.1//6.0|1|maximum ratings table, which gives a range
vin_abs_max_V|2|//6.0|1|Vin
iout_max_A|3|//150|0.001|range of the load regulation
load_regulation_mV_A|3|/0.3/0.8|1000|1 to 150 mA|mV/mA
quiescent_uA|3|/40/90|1|1 mA to the full load, TA -40 to 85 C; the sheet gives one value for all loads
ground@0.001|3|/40/90|1|TA -40 to 85 C
ground@0.15|3|/40/90|1|TA -40 to 85 C
shutdown_uA|3|/0.03/1.0|1|enable at 0 V, TA -40 to 85 C
current_limit_A|3|150/240/|0.001|VIN 2 V above the output, or 6 V from 4 V output on
current_short_A|3|150/300/600|0.001|output at ground
psrr@120|3|/55/|1|15 mA
psrr@1000|3|/50/|1|15 mA
noise_uV|3|/100/|1|rms, 100 Hz to 100 kHz, 30 mA, 1 uF
theta_ja_K_W|2|/250/|1|100 mm2 of 1 oz copper
tj_abs_max_C|2|//150|1|maximum rating; the limits hold at 25 C, some from -40 to 85 C ambient
en_high_V|3|0.95//|1|output on
en_low_V|3|//0.3|1|output off''',
 gaps=dict(cout_min_uF='no minimum is stated; the table holds for 1 uF (p. 3)',cout_esr_mohm='the sheet states no limit'),
 parts=[dict(mpn=f'NCP699SN{n}T1G',v=v,rows=f"vout_V|3|{L}|1|10 mA, TA -40 to 85 C\ndropout@0.15|3|/{a}/{b}|1|output 3 % low\nline_regulation_mV_V|3|/1.0/3.0|1|"+('VIN 5.5 to 6 V, 10 mA' if v>4.4 else 'VIN from VOUT + 1 V to 6 V, 10 mA'),
   figures=[eyes('psrr',4,'Figure 7 ripple rejection vs. frequency','VIN 4 V, 30 mA, 1 uF; output voltage not named','105:63 350:60.5 1000:53 4000:41 10000:32.5 30000:21.5 45000:19 60000:18.5 72000:18.7 85000:20.5 110000:21.5 160000:21.9 300000:22 400000:22.5 600000:25 1000000:29',*HZ(100,1e6,70),uncertainty=BYEYE)] if v==3.0 else [])
  for n,v,a,b,L in (('18',1.8,570,620,'1.746/1.8/1.854'),('29',2.9,350,420,'2.813/2.9/2.987'),('30',3.0,340,400,'2.910/3.0/3.090'),('33',3.3,320,360,'3.201/3.3/3.399'),('34',3.4,300,360,'3.298/3.4/3.502'),('50',5.0,240,300,'4.850/5.0/5.150'))])

NCP170PSRR = lambda fig,v,vin,pts: eyes('psrr',15,f'Figure {fig} PSRR vs. frequency',f'VIN {vin} V, VOUT {v} V, 150 mA, 1 uF',pts,*HZ(100,1e6,70 if fig==23 else 80),uncertainty=BYEYE)
for p170,n,v,lim,vin,sc,psrr,noise,drop,fg in ((3,'120',1.2,'1.176//1.224',2.5,225,57,85,None,[NCP170PSRR(21,1.2,2.2,'100:65 200:64.5 300:63.8 1000:58 2000:50 5000:40 10000:31 20000:24 40000:21.5 80000:22 120000:20.5 200000:19 300000:22 1000000:36'),at('ground',14,3,(200,70),(150.77,68.43),'VIN 2.5 V, VOUT 1.2 V, 25 C','Figure 18 ground current vs. output current')]),
  (4,'150',1.5,'1.470//1.530',2.5,225,57,90,None,[]),
  (5,'180',1.8,'1.764//1.836',2.8,225,57,95,(350,480),[at('dropout',13,2,(150,450),(150.02,346.5),'VOUT 1.8 V, 25 C','Figure 11 dropout voltage vs. output current'),NCP170PSRR(22,1.8,2.8,'100:68 200:66.5 500:62.5 1000:58.5 2000:50 5000:39.5 10000:31.5 20000:24.5 40000:23 80000:23 120000:21.5 200000:18.5 300000:21 1000000:36')]),
  (7,'250',2.5,'2.450//2.550',3.5,225,57,125,(240,330),[at('dropout',13,3,(150,300),(149.98,225.32),'VOUT 2.5 V, 25 C','Figure 12 dropout voltage vs. output current'),at('ground',14,4,(200,80),(150.62,69.762),'VIN 3.5 V, VOUT 2.5 V, 25 C','Figure 19 ground current vs. output current')]),
  (8,'280',2.8,'2.744//2.856',3.8,195,40,125,(210,300),[]),
  (9,'300',3.0,'2.94//3.06',4.0,195,47,120,(190,260),[at('dropout',13,4,(150,250),(150,187.54),'VOUT 3.0 V, 25 C','Figure 13 dropout voltage vs. output current'),NCP170PSRR(23,3.0,4.0,'100:64 300:57 1000:46.5 3000:40 5000:36.5 10000:31 20000:26 40000:23.5 80000:23.5 120000:21 200000:18 260000:18 400000:25 1000000:36')]),
  (10,'330',3.3,'3.234//3.366',4.3,195,41,125,(180,250),[])):
    fam(file='ncp170',pad='GND',at='onsemi',maker='onsemi',family='NCP170',rev='September, 2022 - Rev. 24',pins=XDFN4PINS,pkg=XDFN4_ON(26),drawn='0.90/1.10 0.90/1.10 0.33/0.43',
     summary='150 mA low-dropout regulator with enable and output discharge, {out}, 2.2-5.5 V input, 0.5 uA quiescent current',
     rows=f'''vin_V|{p170}|2.2//5.5|1|operating input voltage
vin_abs_max_V|2|//6.0|1|VIN
vout_V|{p170}|{lim}|1|VIN {vin} V, 1 mA, TJ -40 to 85 C; 1 % at 25 C
iout_max_A|{p170}|//150|0.001|range of the load regulation
line_regulation_mV_V|{p170}|/0.05/0.20|10*V|1 mA|%/V
quiescent_uA|{p170}|/0.5/0.9|1|no load
shutdown_uA|{p170}|/0.1/0.5|1|EN at 0 V, 25 C
current_short_A|{p170}|/{sc}/|0.001|output at ground
psrr@1000|{p170}|/{psrr}/|1|VIN {'2.2' if v==1.2 else vin} V, 150 mA
noise_uV|{p170}|/{noise}/|1|rms, VIN 5.5 V, 1 mA{'; 100 Hz to 1 MHz' if v<1.6 else ''}
tj_max_C|{p170}|-40//85|1|range of the electrical characteristics; 150 C is the absolute maximum
theta_ja_K_W|2|/250/|1|XDFN4
cout_min_uF|21|1.0//10|1|ceramic
en_high_V|{p170}|1.2//|1|enabled
en_low_V|{p170}|//0.4|1|disabled'''+(f'\ndropout@0.15|{p170}|/{drop[0]}/{drop[1]}|1|150 mA' if drop else '')+(f'\nload_regulation_mV_A|{p170}|/1/|1/0.15|0 to 150 mA; -20 to 20 mV are the limits|mV' if v!=1.5 else ''),
     gaps=dict(cout_esr_mohm='no minimum is required and no maximum is stated (p. 21)',current_limit_A='the table gives the current into a shorted output only',**(dict(load_regulation_mV_A='the table gives the limits only, -20 to 20 mV over 0 to 150 mA (p. 4)') if v==1.5 else {}),**({} if drop else dict(dropout_mV=f'the sheet does not characterize it for this output (p. {p170})'))),
     parts=[dict(mpn=f'NCP170AMX{n}TCG',v=v,figures=fg)])

NCP171PSRR = lambda fig,v,vin,pts: eyes('psrr',14 if fig==51 else 15,f'Figure {fig} PSRR vs. frequency in active mode',f'VIN {vin} V, VOUT {v} V, 80 mA, 1 uF',pts,*HZ(10,1e7,100),uncertainty=BYEYE)
fam(file='ncp171',pad='GND',at='onsemi',maker='onsemi',family='NCP171',rev='October, 2022 - Rev. 3',pins='ECO OUT IN EN EP',pkg=('XDFN-4 (1.2 x 1.2 mm, case 711BC)',21,None,'the footprint has four lands with a cut corner around a pad turned by 45 degrees; rectangles do not describe it'),drawn='1.15/1.25 1.15/1.25 0.35/0.45',
 summary='80 mA low-dropout regulator with enable and a 50 nA low-power mode for loads to 5 mA, {out}, 1.7-5.5 V input',
 rows='''vin_V|4|1.7//5.5|1|operating input voltage
vin_abs_max_V|3|//6.0|1|VIN
vout_V|4|±3%|1|active mode, 0 to 80 mA, TJ -40 to 85 C; 2 % at 25 C
iout_max_A|4|//80|0.001|active mode; 5 mA in low-power mode
line_regulation_mV_V|4|/10/|1/(5.5-(V+0.5 if V>1.2 else 1.7))|active mode, 1 mA, VIN from VOUT + 0.5 V and at least 1.7 V to 5.5 V|mV
load_regulation_mV_A|4|/10/|1000/79|active mode, 1 to 80 mA|mV
current_limit_A|4|140/170/|0.001|active mode, output at 90 %; 9 mA min, 15 mA typ in low-power mode
quiescent_uA|4|/55/95|1|active mode, no load; 0.05 typ, 0.15 max in low-power mode
ground@0|4|/55/95|1|active mode
ground@0.001|5|/120/|1|active mode
ground@0.01|5|/190/|1|active mode
ground@0.08|5|/420/|1|active mode
shutdown_uA|4|/30/|0.001|enable at 0.4 V or less, VIN 5.5 V|nA
psrr@1000|5|/65/|1|active mode, 10 mA, VIN = VOUT + 1 V and at least 2 V
noise_uV|5|/54/|1|rms, 10 Hz to 100 kHz, active mode, VOUT 0.8 V, 80 mA
theta_ja_K_W|3|/170/|1|XDFN4, 800 mm2 of 2 oz copper, simulated
tj_abs_max_C|3|//85|1|maximum rating
cout_max_uF|6|//4.7|1|largest output capacitor for stable operation
en_high_V|5|1.2//|1|enabled
en_low_V|5|//0.4|1|disabled''',
 gaps=dict(cout_min_uF='1 uF ceramic is called sufficient; no lower limit is stated (p. 6)',cout_esr_mohm='no limit is stated; a high ESR may cause oscillation (p. 6)'),
 notes=['The ECO pin selects the mode: at the output voltage the part is active, at ground it is in the low-power mode with the lower output voltage.'],
 parts=[dict(mpn=f'NCP171AMX{n}TCG',v=v,rows=f'dropout@0.08|4|/{d[0]}/{d[1]}|1|active mode, output 3 % low' if d else '',figures=fg,gaps={} if d else dict(dropout_mV='not defined below 1.8 V (p. 4)'),notes=[f'In low-power mode the output is {off} mV lower.'],
    **(dict(doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says=f'The table on p. 5 gives 65 dB at 1 kHz for all versions, the figure of this version shows about {ps} dB.',used='psrr_dB holds the table; the curve holds the figure')]) if ps else {}))
  for n,v,off,d,ps,fg in (('080075',.8,50,None,72,[NCP171PSRR(51,.8,1.8,'10:82.5 150:82.5 300:79.5 1000:72 3000:64 10000:55 50000:42 100000:34 150000:24.5 300000:22.5 700000:16.5 1000000:20 1800000:35 2600000:51 4000000:40 10000000:28')]),
   ('120100',1.2,200,None,None,[]),
   ('180175',1.8,50,(81,110),76,[at('dropout',13,5,(80,100),(79.998,74.358),'active mode, VOUT 1.8 V, 25 C','Figure 45 dropout vs. output current in active mode'),NCP171PSRR(53,1.8,2.8,'10:84.5 60:83.5 500:83 700:81.5 1000:76 2000:68 10000:54 50000:40 90000:33 140000:25 250000:23 600000:15.5 1000000:20 1800000:35 2600000:49 4000000:40 10000000:29')]),
   ('250245',2.5,50,(51,80),None,[]),
   ('280275',2.8,50,(47,75),67,[at('dropout',14,1,(80,70),(79.999,46.282),'active mode, VOUT 2.8 V, 25 C','Figure 47 dropout vs. output current in active mode'),NCP171PSRR(55,2.8,3.8,'10:82 60:81.5 100:79 300:73 1000:67 3000:62.5 5000:60 10000:54 50000:40 100000:29 300000:22 600000:15.5 1000000:20 1800000:35 2600000:50 4000000:41 10000000:31')]),
   ('330325',3.3,50,(41,55),None,[]),('330310',3.3,200,(41,55),None,[at('dropout',14,3,(80,55),(80.004,44.435),'active mode, 25 C','Figure 49 dropout vs. output current in active mode')]))])

for n176,v,d in (('100',1.0,None),('120',1.2,None),('180',1.8,(200,275)),('300',3.0,(110,165)),('330',3.3,(110,165))):
    low = v<1.8
    pg = 3 if low else 4
    fam(file='ncp176',pad='GND',open='the sheet recommends the exposed pad to GND and accepts it open (p. 2)',at='onsemi',maker='onsemi',family='NCP176',rev='September, 2022 - Rev. 7',pins='OUT FB GND EN NC IN EP',pkg=('DFN-6 (XDFN6 1.2 x 1.2 mm, case 711AT)',12,dual(6,1.03,.4,.37,.24,pad=(.4,1.08)),''),drawn='1.15/1.25 1.15/1.25 0.30/0.45',
     summary='500 mA low-dropout regulator with enable, output discharge and output sense, {out}, 1.4-5.5 V input, 60 uA quiescent current',
     rows=f'''vin_V|{pg}|1.4//5.5|1|input voltage{'; at least 1.8 V for the full load' if low else ''}
vin_abs_max_V|2|-0.3//6.0|1|IN
iout_max_A|{pg}|//500|0.001|range of the load regulation
line_regulation_mV_V|{pg}|/0.02/0.1|10*V|VIN from VOUT + 0.5 V to 5.25 V|%/V
load_regulation_mV_A|{pg}|/1/5.0|1000/499|1 to 500 mA|mV
current_limit_A|{pg}|500//|0.001|output 100 mV low
current_short_A|{pg}|550/750/|0.001|output at ground
quiescent_uA|{pg}|/60/90|1|no load
shutdown_uA|{pg}|/0.05/1|1|EN at 0 V
psrr@1000|{pg}|/75/|1|30 mA, VIN = VOUT + 1 V, 3 V up to a 2 V output
noise_uV|{pg}|/{40 if low else 20}/|{v}|rms, 10 Hz to 100 kHz|uV per volt of output
theta_ja_K_W|2|/123/|1|1.2 x 1.2 mm package
tj_max_C|{pg}|-40//85|1|range of the electrical characteristics
cout_esr_mohm|10|//0.5|1000|no minimum is required|ohm
en_high_V|{pg}|1.0//|1|enabled
en_low_V|{pg}|//0.4|1|disabled'''+(f'\ndropout@0.5|4|/{d[0]}/{d[1]}|1|output 3 % low' if d else '')+('\nvout_V|3|-55mV,+50mV|1|1 mA, TJ -40 to 85 C; 18 mV either way at 25 C' if low else '\nvout_V|4|±1.5%|1|1 mA, TJ -40 to 85 C; 0.8 % at 25 C'),
     gaps=dict(cout_min_uF='no minimum is stated; the table holds for 1 uF',**({} if d else dict(dropout_mV='not given below a 1.4 V output (p. 3)'))),
     figures=[at('dropout',6,0,(500,275),(500.05,190.35),'VOUT 1.8 V, 25 C','Figure 8 dropout voltage vs. output current'),at('ground',7,2,(500,300),(500.02,245.14),'VOUT 1.8 V, 25 C','Figure 15 ground current vs. output current')] if v==1.8 else [at('dropout',6,2,(500,165),(500.05,102.27),'VOUT 3.3 V, 25 C','Figure 10 dropout voltage vs. output current')] if v==3.3 else [],
     parts=[dict(mpn=f'NCP176AMX{n176}TCG',v=v,figures=[eyes('psrr',8,'Figure 21 power supply rejection ratio',f'VIN {v+(1.2 if v==1.8 else 1):g} V, VOUT {v:g} V, 30 mA, 1 uF',q,*HZ(10,1e7,90),uncertainty=BYEYE)] if (q:={1.8:'10:73 100:75.5 500:74 1000:73 3000:71 6000:68 10000:64.5 40000:54 100000:45 200000:38 300000:35 1000000:33 1500000:34.5 2500000:43 3500000:53 5000000:46 7000000:44 10000000:40',3.3:'10:74 100:74.5 500:75 1000:74.5 3000:72.5 6000:69 10000:65 40000:55 100000:46 200000:38 300000:34.5 1000000:32.5 1500000:33.5 2500000:41 3500000:53 5000000:46 7000000:44 10000000:40'}.get(v)) else [])])

fam(file='ncp177',pad='GND',at='onsemi',maker='onsemi',family='NCP177',rev='September, 2022 - Rev. 8',pins=XDFN4PINS,pkg=XDFN4_ON(11),drawn='0.90/1.10 0.90/1.10 0.33/0.43',
 summary='500 mA low-dropout regulator with enable and output discharge, {out}, 1.6-5.5 V input, 60 uA quiescent current',
 rows='''vin_V|3|1.6//5.5|1|input voltage; at least 1.75 V for the full load
vin_abs_max_V|2|-0.3//6.0|1|IN
iout_max_A|3|//500|0.001|range of the load regulation
line_regulation_mV_V|3|/0.02/0.1|10*V|VIN from VOUT + 0.5 V to 5.25 V|%/V
load_regulation_mV_A|3|/1/10|1000/499|1 to 500 mA, VIN 1.75 V or more|mV
current_limit_A|3|510/800/|0.001|output 100 mV low, VIN 1.75 V or more
current_short_A|3|510/800/|0.001|output at ground, VIN 1.75 V or more
quiescent_uA|3|/60/90|1|no load
shutdown_uA|3|/0.1/1|1|EN at 0 V
psrr@1000|3|/75/|1|30 mA, VIN = VOUT + 1 V, 3 V up to a 2 V output
noise_uV|3|/54/|1|rms, 10 Hz to 100 kHz
theta_ja_K_W|2|/223/|1|XDFN4
tj_max_C|3|-40//85|1|range of the electrical characteristics
cout_esr_mohm|8|//0.5|1000|no minimum is required|ohm
en_high_V|3|1.0//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 gaps=dict(cout_min_uF='no minimum is stated; the table holds for 1 uF (p. 3)'),
 parts=[dict(mpn=f'NCP177AMX{n}TCG',v=v,rows=('vout_V|3|-2.0%,+1.0%|1|1 mA, TJ -40 to 85 C; 0.8 % at 25 C' if v>1.7 else 'vout_V|3|-2.5%,+1.5%|1|1 mA, TJ -40 to 85 C; 1.2 % at 25 C')+(f'\ndropout@0.5|3|/{d[0]}/{d[1]}|1|output 3 % low' if d else ''),
   figures=fg,gaps={} if d or fg else dict(dropout_mV='not given below a 1.4 V output (p. 3)'))
  for n,v,d,fg in (('070',.7,None,[]),('090',.9,None,[]),('100',1.0,None,[]),('110',1.1,None,[]),('120',1.2,None,[]),('125',1.25,None,[]),('150',1.5,(295,380),[]),
   ('180',1.8,(200,285),[at('dropout',4,5,(500,275),(500.04,196.56),'VOUT 1.8 V, 25 C','Figure 8 dropout voltage vs. output current'),eyes('ground',6,'Figure 15 ground current vs. output current','VOUT 1.8 V, 25 C; the curves of -40 to 85 C fall together above 100 mA','0.001:94 0.1:179.6 0.1296:194 0.1638:207 0.25:236 0.3688:267 0.5:298.9',('linear',0,.5),('linear',0,350),uncertainty='points of the vector curves, about 2 %'),
     eyes('psrr',7,'Figure 21 power supply rejection ratio','VIN 3 V, VOUT 1.8 V, 1 uF; load not named','10:73 100:75.5 500:74 1000:73 3000:71 6000:67.5 10000:64 40000:54 100000:45 200000:37.5 300000:35 1000000:33 1500000:35 2500000:44 3500000:53 5000000:46 7000000:44 10000000:40',*HZ(10,1e7,90),uncertainty=BYEYE)]),
   ('330',3.3,(110,175),[at('dropout',5,1,(500,165),(500.04,102.26),'VOUT 3.3 V, 25 C','Figure 10 dropout voltage vs. output current'),
     eyes('psrr',7,'Figure 21 power supply rejection ratio','VIN 4.3 V, VOUT 3.3 V, 1 uF; load not named','10:74 100:74.5 500:75 1000:74.5 3000:72.5 6000:69 10000:65 40000:55 100000:46 200000:38 300000:34.5 1000000:32.5 1500000:33.5 2500000:41 3500000:53 5000000:46 7000000:44 10000000:40',*HZ(10,1e7,90),uncertainty=BYEYE)]))])

fam(file='ncp187',pad='GND',at='onsemi',maker='onsemi',family='NCP187',rev='July, 2025 - Rev. 5',pins='IN EN GND PG {} OUT EP',
 summary='1.2 A low-dropout regulator with enable, power good and output discharge, {out}, 1.5-5.5 V input, 30 uA quiescent current',
 rows='''vin_V|3|1.5//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
iout_max_A|3|//1.2|1|range of the output accuracy
line_regulation_mV_V|3|/40/|0.001|VIN from VOUT + 1 V to 5.5 V, 1 mA|uV/V
load_regulation_mV_A|3|/2/|1|0 to 1.2 A; printed in uV/mA
current_limit_A|3|1300/1750/|0.001|the sheet calls it the maximum output current
current_short_A|3|/1850/|0.001|short circuit
quiescent_uA|3|/30/45|1|no load
ground@1.2|3|/2/|1000|1.2 A|mA
shutdown_uA|3|/0.1/5.0|1|EN at 0 V
psrr@1000|3|/75/|1|VIN 3.5 V, VOUT 2.5 V, 10 mA
noise_uV|3|/15/|1|rms, 10 Hz to 100 kHz, VOUT 1.8 V, 10 mA
theta_ja_K_W|2|/51/|1|WDFN6 and WDFNW6
tj_max_C|3|-40//125|1|range of the electrical characteristics
en_high_V|3|0.9//|1|enabled
en_low_V|3|//0.3|1|disabled''',
 figures=[eyes('psrr',6,'Figure 14 power supply rejection ratio','VOUT 1.8 V, 10 mA, 10 uF; the caption names this voltage','10:91 100:91 400:90 700:87 1000:85 1500:82 3000:80 5000:81 8000:84.5 10000:78 20000:62 40000:49 100000:36 160000:33 220000:35 340000:42 450000:38 650000:35.5 1000000:37.5 2000000:44 2700000:50 3300000:57 5000000:46 10000000:35.5',*HZ(10,1e7,100),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 3 gives 75 dB at 1 kHz for a 2.5 V output with 1 uF, Figure 14 on p. 6 shows about 85 dB for 1.8 V with 10 uF.',used='psrr_dB holds the table; the curve holds the figure')],
 gaps=dict(cout_min_uF='a 10 uF ceramic capacitor is asked for; no lower limit is stated (p. 2)',cout_esr_mohm='no minimum is required and no maximum is stated (p. 6)'),
 parts=[dict(mpn=f'NCP187{m}',v=v,pins=f"IN EN GND PG {'SNS' if v else 'FB/ADJ'} OUT EP",drawn='1.90/2.10 1.90/2.10 0.70/0.80',
   pkg=('WDFN-6 (WDFNW6 2 x 2 mm, case 511DW)',11,dual(6,1.82,.65,.48,.35,pad=(.95,1.65)),'') if 'MTW' in m else ('WDFN-6 (2 x 2 mm, case 511BR)',10,dual(6,1.85,.65,.45,.4,pad=(1.12,1.72)),''),
   rows=(f"vout_V|3|{'±35mV' if v<1.7 else '±2%'}|1|VIN from VOUT + 1 V to 5.5 V, 0 to 1.2 A, TJ -40 to 125 C" if v else 'reference_V|3|/0.8/|1|adjustable version; 35 mV either way below 1.7 V\nvout_V|3|0.8//|1|lowest output, the reference')+(f'\ndropout@1.2|3|/{d[0]}/{d[1]}|1|output 3 % low' if d else ''),
   gaps={} if d else dict(dropout_mV=('the table has no row for this output (p. 3)' if v else 'depends on the output voltage: 325 mV typ at 1.2 V, 150 mV at 3.3 V, 120 mV at 5 V, all at 1.2 A (p. 3)')),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_FIX*(1 + R1/R2), R1 from OUT to SNS, R2 from SNS to ground, V_FIX 0.8 V; keep R1 and R2 below 500 kohm',loc='p. 7',check='0.8 V reference at R1/R2 = 3.5: 0.8*4.5 = 3.6 V (computed), the example of the sheet')))
  for m,v,d in (('AMTADJTAG',None,None),('AMT120TAG',1.2,(325,495)),('AMT300TAG',3.0,None),('AMT330TAG',3.3,(150,220)),('AMTWADJTAG',None,None),('AMTW080TAG',.8,None))])

fam(file='ncp189',pad='GND',at='onsemi',maker='onsemi',family='NCP189',rev='April, 2024 - Rev. 2',pkg=('WDFN-6 (WDFNW6 2 x 2 mm, case 511DW)',12,dual(6,1.82,.65,.48,.35,pad=(.95,1.65)),''),drawn='1.90/2.10 1.90/2.10 0.70/0.80',
 summary='500 mA low-noise low-dropout regulator with enable, power good and controlled start, {out}, 1.6-5.5 V input, 85 dB ripple rejection at 1 kHz',
 rows='''vin_V|3|1.6//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
iout_max_A|3|//0.5|1|range of the output accuracy
line_regulation_mV_V|3|/0.5/|1|VIN from VOUT + 0.5 V to 5.5 V
load_regulation_mV_A|3|/2/|1000/499|1 to 500 mA|mV
current_limit_A|3|/750/850|0.001|output at 90 %; the sheet gives no minimum
current_short_A|3|/750/|0.001|output at ground
quiescent_uA|3|/35/55|1|no load
shutdown_uA|3|/0.1/3.5|1|EN at 0.4 V or less
psrr@1000|4|/85/|1|VOUT 3.3 V, 100 mA
psrr@10000|4|/75/|1|VOUT 3.3 V, 100 mA
psrr@100000|4|/53/|1|VOUT 3.3 V, 100 mA
psrr@1000000|4|/40/|1|VOUT 3.3 V, 100 mA
theta_ja_K_W|3|/60/|1|2s2p board, 1 in2 of 1 oz copper, simulated
theta_jc_K_W|3|/6.9/|1|exposed pad; 167 to the top
tj_max_C|3|-40//125|1|range of the electrical characteristics
en_high_V|3|1//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 gaps=dict(cout_min_uF='a 4.7 uF ceramic capacitor or more is recommended; no lower limit is stated (p. 9)',cout_esr_mohm='no minimum is required and no maximum is stated (p. 9)'),
 parts=[dict(mpn=f'NCP189CMTW{n}TAG',v=v,pins=f"OUT {'SNS' if v else 'FB/ADJ'} GND EN PG IN EP",
   rows=('vout_V|3|±1%|1|VIN from VOUT + 0.5 V to 5.5 V, 0.1 mA to 0.5 A, TJ -40 to 125 C\nnoise_uV|4|/10/|1|rms, 10 Hz to 100 kHz, 100 mA' if v else 'reference_V|3|0.594/0.6/0.606|1|VIN 1.6 to 5.5 V, 0.1 mA to 0.5 A\nvout_V|10|0.6//5.0|1|adjustable range')+(f'\ndropout@0.5|3|/{d[0]}/{d[1]}|1|500 mA' if d else ''),
   gaps={} if d else dict(dropout_mV='the table starts at a 1.5 V output (p. 3)' if v else 'depends on the output voltage: 109 mV typ at 1.5 V, 65 mV at 3.3 V, 58 mV at 5 V, all at 500 mA (p. 3)'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = V_FIX*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FIX 0.6 V; R1 and R2 from 1 kohm to 220 kohm',loc='p. 10',check='0.6 V reference at R1/R2 = 5: 0.6*6 = 3.6 V (computed), the example of the sheet')))
  for n,v,d in (('ADJ',None,None),('120',1.2,None),('180',1.8,(93,152)),('330',3.3,(65,108)))])


fam(file='ncp702',at='onsemi',maker='onsemi',family='NCP702',rev='February, 2026 - Rev. 4',
 summary='200 mA low-noise low-dropout regulator with enable and output discharge, {out}, 2-5.5 V input, 10 uA quiescent current',
 rows='''vin_V|3|2.0//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
vout_V|3|±2%|1|VIN from VOUT + 0.3 V to 5.5 V, 0 to 200 mA, TJ -40 to 125 C
iout_max_A|3|//200|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|3|/440/|0.001|VIN from VOUT + 0.3 V to 5.5 V, 10 mA; 290 up to 4.5 V|uV/V
load_regulation_mV_A|3|/13/|1|0 to 200 mA; printed in uV/mA
current_limit_A|3|220/385/550|0.001|output at 90 %
quiescent_uA|3|/10/16|1|no load
ground@0|3|/10/16|1|no load
ground@0.002|3|/60/|1|2 mA
ground@0.2|3|/160/|1|200 mA
shutdown_uA|3|/0.01/1|1|EN at 0.4 V or less, VIN 4.5 V
psrr@100|3|/70/|1|VIN 3 V, VOUT 2.5 V, 150 mA
psrr@1000|3|/68/|1|VIN 3 V, VOUT 2.5 V, 150 mA
psrr@10000|3|/53/|1|VIN 3 V, VOUT 2.5 V, 150 mA
noise_uV|3|/11/|1|rms, 100 Hz to 100 kHz, VOUT 2.5 V, VIN 3 V, 200 mA
uvlo_rising_V|3|1.2/1.6/1.9|1|VIN rising
tj_max_C|3|-40//125|1|range of the electrical characteristics; 150 C is the absolute maximum
cout_esr_mohm|15|//700|1|no minimum is required
en_high_V|3|0.9//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 gaps=dict(cout_min_uF='a small 1 uF ceramic capacitor is asked for; no lower limit is stated (p. 2)'),
 parts=[dict(mpn=m,v=v,pins=SOT25 if 'SN' in m else 'OUT NC GND EN NC IN',drawn='2.850/3.150 1.350/1.650 0.900/1.100' if 'SN' in m else '1.50 1.50 0.35/0.45',
   pkg=('SOT-23-5 (TSOP-5, case 483)',20,dual(5,2.4,.95,1.0,.7,left=3),'') if 'SN' in m else ('DFN-6 (XDFN6 1.5 x 1.5 mm, case 711AE)',21,[[str(i+1),-.485 if i==0 else -.535 if i<3 else .535,round((1-(i if i<3 else 5-i))*-.5,4),.83 if i==0 else .73,.35] for i in range(6)],''),
   rows=f"theta_ja_K_W|3|/{224 if 'SN' in m else 149}/|1|645 mm2 of 1 oz copper",
   gaps=dict(dropout_mV='the table gives a 2.5 V output only: 140 mV typ, 200 mV max at 200 mA (p. 3), a voltage that is not in the order table'+('; the curve has the 3.3 V output' if v==3.3 else '')),
   figures=[at('dropout',7,3,(200,140),(199.64,92.999),'VOUT 3.3 V, 25 C','Figure 18 dropout voltage vs. output current'),
     eyes('psrr',6,'Figure 11 power supply rejection ratio','VIN 3.8 V, VOUT 3.3 V, 200 mA, 1 uF, no input capacitor','10:53 30:62 80:74 150:80 250:83 400:81 1000:72 3000:61 10000:51.5 30000:44 100000:37 200000:32 500000:23 1000000:16 2000000:25 4000000:42 4800000:47 6000000:37 10000000:32',*HZ(10,1e7,110),uncertainty=BYEYE)] if v==3.3 else [])
  for m,v in (('NCP702SN30T1G',3.0),('NCP702SN33T1G',3.3),('NCP702MX30TCG',3.0))])


DFN6_15_ON = [[str(i+1),-.485 if i==0 else -.535 if i<3 else .535,round((1-(i if i<3 else 5-i))*-.5,4),.83 if i==0 else .73,.35] for i in range(6)]
fam(file='ncp700b',at='onsemi',maker='onsemi',family='NCP700B',rev='February, 2025 - Rev. 3',
 summary='200 mA low-noise low-dropout regulator with enable and noise bypass pin, {out}, 2.5-5.5 V input, 82 dB ripple rejection at 1 kHz',
 rows='''vin_V|4|2.5//5.5|1|input voltage range
vin_abs_max_V|3|-0.3//6|1|IN
vout_V|4|±2.5%|1|VIN from VOUT + 0.5 V to 5.5 V, 1 to 200 mA, TJ -40 to 125 C
iout_max_A|4|//200|0.001|range of the output accuracy
line_regulation_mV_V|4|/0.6/4|1/(5-V)|VIN from VOUT + 0.5 V to 5.5 V, 1 mA|mV
load_regulation_mV_A|4|/0.2/5|5|0 to 200 mA|mV
current_limit_A|4|200/310/470|0.001|output 100 mV low
current_short_A|4|205/320/490|0.001|output at ground
quiescent_uA|4|/70/110|1|no load
ground@0|4|/70/110|1|no load
ground@0.2|4|/75/130|1|200 mA
shutdown_uA|4|/0.1/1|1|EN at 0 V
psrr@1000|4|/82/|1|VOUT 1.8 V, VIN 2.8 V, 150 mA
noise_uV|4|/15/|1|rms, 10 Hz to 100 kHz, VOUT 1.8 V, 150 mA, 10 nF bypass; 10 with 100 nF
tj_max_C|4|-40//125|1|operating junction temperature
en_high_V|4|1.2//|1|enabled
en_low_V|4|//0.4|1|disabled''',
 gaps=dict(cout_min_uF='1 uF or more is recommended; no lower limit is stated (p. 17)'),
 parts=[dict(mpn=m,v=v,pins='IN GND EN BYP OUT' if 'SN' in m else 'IN GND OUT BYP NC EN',drawn='2.850/3.150 1.350/1.650 0.900/1.100' if 'SN' in m else '1.50 1.50 0.70/0.80',
   pkg=('SOT-23-5 (TSOP-5, case 483)',21,dual(5,2.4,.95,1.0,.7,left=3),'') if 'SN' in m else ('WDFN-6 (1.5 x 1.5 mm, case 511BJ)',22,DFN6_15_ON,''),
   rows=f"theta_ja_K_W|3|/{204 if 'SN' in m else 185}/|1|645 mm2 of 1 oz copper\ndropout@0.2|4|/{d}/{x}|1|output 100 mV low",
   gaps=dict(cout_esr_mohm='no figure is stated in words; the curve of Figure 56 (p. 16) ends near 1.5 ohm for 3.3 V and 1.3 ohm for 2.8 V at 200 mA'),
   figures=[at('dropout',6,i,(200,180),(p,q),f'VOUT {v} V, 25 C',f'Figure {i+6} dropout voltage vs. output current')]
    +([at('ground',16,1,(200,100),(199.39,78.377),'VOUT 3.3 V, 25 C','Figure 52 quiescent current vs. output current')] if v==3.3 else [])
    +([eyes('psrr',7,'Figure 14 PSRR vs. frequency','VIN 3.3 V, VOUT 2.8 V, 200 mA, 1 uF, 10 nF bypass','10:62 30:67 100:73 200:79 300:85.5 500:79.5 1000:73 3000:63.5 10000:53 30000:43.5 100000:34 200000:29.5 350000:27.5 450000:22 600000:20.5 1000000:28',*HZ(10,1e6,110),uncertainty=BYEYE)] if v==2.8 else []))
  for m,v,d,x,i,p,q in (('NCP700BSN30T1G',3.0,115,190,2,199.96,115.47),('NCP700BSN33T1G',3.3,110,185,3,200.11,110.84),('NCP700BMT28TBG',2.8,120,205,1,199.94,124.08),('NCP700BMT33TBG',3.3,110,185,3,200.11,110.84))])

SOT223_LANDS_ON = [['1',-3.15,-2.3,2.0,1.5],['2',-3.15,0,2.0,1.5],['3',-3.15,2.3,2.0,1.5],['TAB',3.15,0,2.0,3.8]]
fam(file='ncv8664',at='onsemi',maker='onsemi',family='NCV8664',rev='August, 2024 - Rev. 20',pins='VIN GND VOUT',tab='GND',
 summary='150 mA automotive low-dropout regulator, {out}, up to 45 V input, 21 uA quiescent current',
 rows='''vin_V|2|4.5//45|1|operating range; the output accuracy holds from 6 to 28 V
vin_abs_max_V|2|-42//45|1|DC
vout_V|3|4.900/5.000/5.100|1|0.1 to 150 mA, VIN 6 to 28 V, TJ -40 to 150 C
iout_max_A|3|//150|0.001|range of the output accuracy
line_regulation_mV_V|3|/5.0/25|1/22|VIN 6 to 28 V, 5 mA|mV
load_regulation_mV_A|3|/5.0/35|1000/149|1 to 150 mA|mV
dropout@0.1|3|/265/500|1|output 100 mV low
dropout@0.15|3|/315/600|1|output 100 mV low
quiescent_uA|3|/21/29|1|100 uA load, 25 C
ground@0.0001|3|/21/29|1|100 uA, 25 C
ground@0.05|3|/1.3/3|1000|50 mA|mA
ground@0.15|3|/8.0/15|1000|150 mA|mA
current_limit_A|3|150//500|0.001|VOUT 4.5 V
current_short_A|3|100//500|0.001|output at ground
psrr@100|3|/67/|1|0.5 V ripple
cout_min_uF|3|10//|1|0.1 to 150 mA
cout_esr_mohm|3|//9.0|1000|output capacitor, 0.1 to 150 mA|ohm
tj_max_C|2|-40//150|1|operating range''',
 figures=[at('dropout',6,0,(200,.45),(150.3,.31222),'25 C','Figure 10 dropout voltage vs. output load',scale=(.001,1000)),at('ground',5,2,(200,9),(149.83,7.1892),'VIN 13.5 V, 25 C','Figure 6 current consumption vs. output load',scale=(.001,1000)),
  eyes('esr_max',5,'Figure 4 ESR characterization, 5.0 V version','VIN 13.5 V, 10 or 22 uF','0.02463:382.8 0.03015:100.2 0.03624:29.1 0.04489:16.1 0.06306:10.9 0.09604:9.41 0.131:10.85 0.1635:15.2 0.1752:18.2',('linear',0,.18),('log',.01,1000),uncertainty='points of the vector curve, about 5 %')],
 gaps=dict(en_high_V='the part has no enable pin',noise_uV='the sheet gives no output noise'),
 parts=[dict(mpn=m,v=5.0,pkg=p,drawn=b,rows=f'theta_ja_K_W|2|//{a}|1|100 mm2 of 1 oz copper\ntheta_jc_K_W|2|//{c}|1|junction to case')
  for m,p,b,a,c in (('NCV8664DT50RKG',('TO-252 (DPAK, case 369C)',14,DPAK_ON[2],''),'6.54 6.10 2.28','101','9.0'),('NCV8664ST50T3G',('SOT-223 (case 318E)',12,SOT223_LANDS_ON,''),'6.30/6.70 3.30/3.70 1.50/1.75','99','17'))])

fam(file='ncv4274',at='onsemi',maker='onsemi',family='NCV4274A',rev='July, 2024 - Rev. 17',pins='VIN GND VOUT',tab='GND',
 summary='400 mA automotive low-dropout regulator, {out}, up to 40 V input, 145 to 190 uA quiescent current',
 rows='''vin_abs_max_V|2|-42//45|1|voltage at I; 60 V for a transient
iout_max_A|4|//400|0.001|range of the output accuracy, up to 28 V input; 200 mA up to 40 V
line_regulation_mV_V|4|/10/25|1/20|VIN 12 to 32 V, 5 mA|mV
load_regulation_mV_A|4|/7/20|1000/395|5 to 400 mA|mV
current_limit_A|4|400/600/|0.001|VIN 13.5 V
psrr@100|4|/60/|1|0.5 V ripple
cout_min_uF|14|2.2//|1|guaranteed over the operating temperature
cout_esr_mohm|14|//2.5|1000|output capacitor|ohm
tj_max_C|3|-40//150|1|operating range''',
 notes=['The maker numbers this version with an A; it has tighter output limits than the discontinued NCV4274.'],
 gaps=dict(en_high_V='the part has no enable pin',noise_uV='the sheet gives no output noise'),
 parts=[dict(mpn='NCV4274ADT50RKG',v=5.0,pkg=('TO-252 (DPAK, case 369C)',18,DPAK_ON[2],''),drawn='6.54 6.10 2.28',
   rows='vin_V|3|5.5//40|1|operating range\nvout_V|4|4.9/5.0/5.1|1|5 to 400 mA, VIN 6 to 28 V, TJ -40 to 150 C\nquiescent_uA|4|/190/250|1|1 mA load\nground@0.001|4|/190/250|1|1 mA\nground@0.25|4|/10/15|1000|250 mA|mA\nground@0.4|4|/20/35|1000|400 mA|mA\ndropout@0.25|4|/250/500|1|input held at 5 V\ntheta_ja_K_W|3|//70|1|minimal footprint\ntheta_jc_K_W|3|//4|1|junction to case',
   figures=[at('dropout',8,5,(400,600),(399.58,366.31),'25 C','Figure 19 drop voltage vs. output current'),at('ground',8,3,(600,60),(560.73,49.62),'VIN 13.5 V, 25 C','Figure 17 current consumption vs. output current',scale=(.001,1000))]),
  dict(mpn='NCV4274AST33T3G',v=3.3,pkg=('SOT-223 (case 318E)',16,SOT223_LANDS_ON,''),drawn='6.30/6.70 3.30/3.70 1.50/1.75',
   rows='vin_V|3|4.5//40|1|operating range\nvout_V|4|3.23/3.3/3.37|1|5 to 400 mA, VIN 4.5 to 28 V, TJ -40 to 150 C\nquiescent_uA|4|/145/250|1|1 mA load\nground@0.001|4|/145/250|1|1 mA\nground@0.25|4|/13/20|1000|250 mA|mA\nground@0.4|4|/30/45|1000|400 mA|mA\ndropout@0.25|4|//1.27|1000|the 4.5 V minimum input less the lowest output|V\ntheta_ja_K_W|3|/169.7/|1|5 mm2 of 1 oz copper',
   figures=[at('ground',10,3,(600,60),(566.71,52.171),'VIN 13.5 V, 25 C','Figure 25 current consumption vs. output current',scale=(.001,1000))],
   doubts=[dict(kind='figure',keys=['ground_current_vs_current'],says='At 400 mA the table on p. 4 gives 30 mA of ground current, Figure 25 on p. 10 shows about 25 mA.',used='the curve holds the figure, the row values are in the table')])])

DPAK5_ON = ('TO-252-5 (DPAK-5 center lead crop, case 175AA)',11,[['1',-4.2,-2.28,2.2,.8],['2',-4.2,-1.14,2.2,.8],['4',-4.2,1.14,2.2,.8],['5',-4.2,2.28,2.2,.8],['TAB',2.1,0,6.4,5.8]],'')
fam(file='ncp5500',at='onsemi',maker='onsemi',family='NCP5500',rev='June, 2024 - Rev. 13',
 summary='500 mA low-dropout regulator, {out}, 2.5-16 V input',
 rows='''vin_V|3|2.5//16|1|operating range; at least the output plus the dropout
vin_abs_max_V|3|-0.3//18|1|Vin
iout_max_A|4|//500|0.001|range of the output accuracy
ground@0.1|4|/300/500|1|100 mA
ground@0.5|4|/10/20|1000|500 mA|mA
current_limit_A|4|500/700/900|0.001|output at 90 %
psrr@120|4|/75/|1|load not named
psrr@1000|4|/75/|1|100 mA
psrr@10000|4|/70/|1|100 mA
noise_uV|4|/35/|1|rms, 10 Hz to 100 kHz, VOUT 1.25 V, 100 mA; 18 at 1 mA
tj_abs_max_C|3|//150|1|maximum rating; the limits hold from -40 to 85 C ambient''',
 gaps=dict(cout_min_uF='no lower limit is stated; the table holds for 4.7 uF, the stability figures cover 1 to 10 uF (p. 7)',cout_esr_mohm='the limit depends on the load: see the curve',quiescent_uA='the sheet starts at a 100 mA load: 300 uA typ (p. 4)'),
 parts=[dict(mpn=m,v=v,pins={'01':'VIN GND VOUT','DT':'EN IN - OUT '+('NC' if v else 'FB/ADJ'),'DA':'IN GND GND OUT FB/ADJ GND GND EN'}[k],tab=None if k=='DA' else 'GND',
   pkg={'01':('TO-252 (DPAK, case 369C)',12,DPAK_ON[2],''),'DT':DPAK5_ON,'DA':('SO-8 (SOIC-8, case 751)',14,MC275['D'][0][2],'')}[k],drawn={'01':'6.54 6.10 2.28','DT':'6.35/6.73 5.97/6.22 2.19/2.38','DA':'4.80/5.00 3.80/4.00 1.35/1.75'}[k],
   rows=(f"theta_ja_K_W|3|/80/|1|650 mm2 of 1 oz copper" if k=='DA' else 'theta_ja_K_W|3|/60/|1|650 mm2 of 1 oz copper\ntheta_jc_K_W|3|/5.2/|1|junction to case')
     +('' if k=='01' else f"\nshutdown_uA|4|/30/50|1|disabled\nen_high_V|4|2.0//|1|enabled\nen_low_V|4|//0.4|1|disabled")
     +(f"\nvout_V|4|{o}|1|1 to 500 mA, TA -40 to 85 C; 2.9 % at 25 C and 50 mA\nline_regulation_mV_V|4|/0.1/1.0|10*V/(15-V)|VIN from VOUT + 1 V to 16 V, 50 mA|%\nload_regulation_mV_A|4|/0.35/1.0|10*V/0.499|1 to 500 mA|%" if v else '\nreference_V|4|1.189/1.25/1.311|1|ADJ pin on the output, 1 to 500 mA\nvout_V|3|1.25//5.0|1|adjustable range')
     +('\ndropout@0.5|4|//1073|1|set by the 2.5 V minimum input' if v==1.5 else '\ndropout@0.001|4|/5/90|1|output 2 % low\ndropout@0.5|4|/230/700|1|output 2 % low'),
   gaps={**({} if v else dict(line_regulation_mV_V='0.1 % typ, 1 % max of the output from 2.5 V or VOUT + 1 V to 16 V (p. 4), not a slope',load_regulation_mV_A='0.35 % typ, 1 % max of the output from 1 to 500 mA (p. 4), not a slope')),**({'en_high_V':'the NCP5501 has no enable pin'} if k=='01' else {})},
   figures=fg,equations={} if v else dict(output_setting=dict(expr='V_OUT = V_ADJ*(R1 + R2)/R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_ADJ 1.25 V',loc='p. 9',check='R1 16.4 kohm, R2 10 kohm: 1.25*2.64 = 3.30 V (computed)')))
  for m,v,k,o,fg in (
   ('NCP5501DT33RKG',3.3,'01','3.138/3.3/3.462',[at('dropout',5,5,(600,500),(498.38,240.62),'25 C','Figure 8 dropout voltage vs. output current'),eyes('esr_max',7,'Figure 18 output capacitor ESR stability vs. output current','1 to 10 uF, VOUT 3.3 V','0.01987:11.4 0.02427:9.79 0.03006:8.42 0.04027:7.07 0.05639:6.19 0.08562:5.27 0.125:4.77 0.2244:4.69 0.3997:4.98 0.4159:4.89 0.4363:6.57 0.4787:8.95 0.4947:8.87',('linear',0,.5),('linear',0,12),uncertainty='points of the vector curve, about 1 %')]),
   ('NCP5501DT50RKG',5.0,'01','4.755/5.0/5.245',[at('dropout',5,4,(700,500),(499.96,258.73),'25 C','Figure 7 dropout voltage vs. output current'),eyes('esr_max',7,'Figure 17 output capacitor ESR stability vs. output current','1 to 10 uF, VOUT 5 V','0.01815:9.95 0.02361:8.96 0.03018:7.58 0.03529:6.64 0.04555:5.68 0.06512:4.91 0.1231:4.48 0.1828:4.09 0.3218:4.07 0.4387:4.02 0.4988:5.09',('linear',0,.5),('linear',0,10),uncertainty='points of the vector curve, about 1 %')]),
   ('NCP5500DT15RKG',1.5,'DT','1.427/1.5/1.574',[eyes('esr_max',7,'Figure 19 output capacitor ESR stability vs. output current','1 to 10 uF, VOUT 1.5 V','0.01788:9.98 0.02739:8.41 0.0346:7.33 0.05593:6.12 0.1149:4.6 0.164:3.87 0.22:3.47 0.3318:3.05 0.3802:3.56 0.3962:4.3 0.4174:6.01 0.451:9.96',('linear',0,.5),('linear',0,10),uncertainty='points of the vector curve, about 1 %'),
      eyes('psrr',7,'Figure 15 ripple rejection vs. frequency','VIN 6 V, VOUT 1.5 V, 500 mA','10:74 500:75 700:73.5 1000:70 2000:63.5 5000:59.5 10000:58.5 17000:59.5 26000:63.5 32000:61 50000:50 100000:38',*HZ(10,1e5,90),uncertainty=BYEYE)]),
   ('NCP5500DTADJRKG',None,'DT',None,None),('NCP5500DADJR2G',None,'DA',None,None))
  for fg in [fg if fg is not None else [eyes('esr_max',7,'Figure 20 output capacitor ESR stability vs. output current','1 to 10 uF, VOUT 1.25 V','0.01134:9.34 0.01575:6.96 0.02609:5.07 0.0407:4.3 0.08164:3.71 0.2252:3.54 0.4111:3.74 0.4228:4.69 0.4505:6.33 0.4652:6.86 0.4799:8.5 0.4959:9.06',('linear',0,.5),('linear',0,10),uncertainty='points of the vector curve, about 1 %'),
      eyes('psrr',7,'Figure 16 ripple rejection vs. frequency','VIN 6 V, VOUT 1.25 V, 500 mA','10:74 700:73.5 1000:70 2000:64.5 5000:60 10000:58 20000:57.5 32000:55 50000:48.5 100000:36',*HZ(10,1e5,90),uncertainty=BYEYE)]]])


SET1225 = lambda loc:dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_REF 1.2246 V typ',loc=loc,check='R1 57.9 kohm, R2 30.1 kohm: 1.2246*(1 + 1.9236) = 3.58 V (computed); the table there has them for 3.6 V'))
fam(file='tps793',maker=TI,family='TPS793',notes=TWOCHIPS,
 summary='200 mA CMOS low-dropout regulator with enable, {out}, 2.7-5.5 V input',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|new chip; 6 for the legacy chip
iout_max_A|4|0//200|0.001|recommended operating conditions
current_limit_A|6|320//460|0.001|output at 90 %, new chip
current_short_A|6|/175/|0.001|output at 0 V, new chip
quiescent_uA|5|/250/1000|1|ground current from 0 to 200 mA, new chip; 170 typ, 220 max for the legacy chip
shutdown_uA|6|/0.01/1|1|EN at 0 V
psrr@100|7|/65/|1|200 mA, new chip
psrr@10000|7|/49/|1|200 mA, new chip
psrr@100000|7|/39/|1|200 mA, new chip
noise_uV|6|/69/|1|rms, 100 Hz to 100 kHz, 200 mA, new chip
uvlo_rising_V|7|1.32//1.6|1|VIN rising, new chip
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|4|2.2/10/|1|recommended operating conditions
en_high_V|6|0.85//|1|enabled, new chip; 1.7 for the legacy chip
en_low_V|6|0//0.425|1|disabled, new chip; 0.7 for the legacy chip''',
 gaps=dict(cout_esr_mohm='the sheet states no limit'),
 parts=[dict(mpn=f'TPS793{n}DBVR',v=v,pkg='DBV5' if v else 'DBV6',pins='IN GND EN NC OUT' if v else 'IN GND EN NC FB OUT',
   rows=(f'theta_ja_K_W|5|/182.3/|1|DBV, 5 pins, new chip\ntheta_jc_K_W|5|/114.8/|1|DBV, 5 pins, new chip, case top\nvout_V|5|{o}|1|0 to 200 mA, VIN from VOUT + 1 V to 5.5 V\nline_regulation_mV_V|5|/0.05/0.12|10*V|VIN from VOUT + 1 V to 5.5 V|%/V\nload_regulation_mV_A|5|/5/|5|0 to 200 mA|mV' if v else
     'theta_ja_K_W|5|/171.7/|1|DBV, 6 pins, new chip\ntheta_jc_K_W|5|/110.8/|1|DBV, 6 pins, new chip, case top\nreference_V|6|1.201/1.225/1.25|1|FB\nvout_V|1|1.22//5.5|1|adjustable output range on the first page\nload_regulation_mV_A|5|/5/|5|0 to 200 mA|mV')
    +(f'\ndropout@0.2|7|{d}|1|input 0.1 V below the nominal output' if d else ''),
   figures=[eyes('psrr',11,'Figure 5-19 ripple rejection vs frequency','200 mA, VIN 3.8 V, 10 uF, 25 C, new chip','10:67 100:64 1000:54 3000:51.5 10000:49 30000:44 100000:38.5 300000:35 1000000:28 1600000:26 2500000:27 4000000:22',*HZ(10,1e7,80),uncertainty=BYEYE)]
    +([eyes('dropout',12,'Figure 5-30 dropout voltage vs output current','25 C, new chip','0:0 0.031:30 0.1:33 0.2:40',('linear',0,.2),('linear',0,80),uncertainty='read by eye from the figure, about 1 mV')] if d else []),
   doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says=f'At 200 mA the table on p. 7 gives {d.split("/")[1]} mV typical without naming a chip, Figure 5-30 on p. 12 shows about 40 mV for the new chip and Figure 5-29 about 155 mV for the legacy one.',used='dropout_mV holds the table; the curve holds the new-chip figure')] if d else [],
   gaps=(dict(dropout_mV='not measured for this output, where the 2.7 V minimum input sets the headroom') if v<2.7 else {}) if v else dict(line_regulation_mV_V='0.05 %/V typ (p. 5): in mV/V it depends on the output that is set',dropout_mV='given for the 2.8, 3.0 and 3.3 V versions only (p. 7)'),
   equations={} if v else SET1225('p. 20 equation 1'))
  for n,v,o,d in (('01',None,'',''),('18',1.8,'1.764/1.8/1.836',''),('25',2.5,'2.45/2.5/2.55',''),('28',2.8,'2.744/2.8/2.856','/120/200'),('30',3.0,'2.94/3/3.06','/112/200'),('33',3.3,'3.234/3.3/3.366','/112/180'))])

fam(file='tps786',maker=TI,family='TPS786',
 summary='1.5 A low-noise CMOS low-dropout regulator with enable, {out}, 2.7-5.5 V input',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|IN
iout_max_A|4|0//1.5|1|recommended operating conditions
current_short_A|6|2.4//4.2|1|output at 0 V
quiescent_uA|6|/260/385|1|ground current from 0 to 1.5 A
shutdown_uA|6|/0.07/1|1|EN at 0 V
psrr@100|6|/52/|1|3.0 V version, 1.5 A
psrr@10000|6|/49/|1|3.0 V version, 1.5 A
psrr@100000|6|/32/|1|3.0 V version, 1.5 A
noise_uV|6|/49/|1|rms, 100 Hz to 100 kHz, 1.5 A, 3.0 V version, 0.01 uF at NR
uvlo_rising_V|6|2.25//2.65|1|VIN rising
tj_max_C|4|-40//125|1|recommended operating conditions
load_regulation_mV_A|6|/7/|1/1.5|0 to 1.5 A|mV
cout_min_uF|1|1//|1|the family is stable with a small 1 uF ceramic capacitor; 2.2 uF for the adjustable version without its feed-forward capacitor
en_high_V|6|1.7//|1|enabled
en_low_V|6|0//0.7|1|disabled''',
 figures=[eyes('psrr',8,'Figure 9 ripple rejection vs frequency','3.0 V version, 1.5 A, VIN 4 V, 10 uF, 0.01 uF at NR','1:56 10:51 100:50 1000:50 10000:50 20000:43 50000:39 100000:31 200000:27 300000:20 1000000:18 2000000:9 10000000:2.5',*HZ(1,1e7,80),uncertainty=BYEYE)],
 gaps=dict(line_regulation_mV_V='the table on p. 6 prints 5 typ and 12 max in %/V, which cannot be the unit meant; no value was taken',cout_esr_mohm='Figures 19 to 21 on p. 10 draw the stable region against the load; they were not taken over'),
 parts=[dict(mpn=m,v=v,pkg=p,tab='GND' if p=='DCQ' else None,notes=[DCQ6] if p=='DCQ' else [],pins=('EN IN GND OUT {} GND' if p=='DCQ' else 'IN IN OUT OUT {} GND NC EN GND').format('NR' if v else 'FB'),
   rows=('theta_ja_K_W|5|/54.2/|1|DCQ\ntheta_jc_K_W|5|/33.3/|1|DCQ, case top' if p=='DCQ' else 'theta_ja_K_W|5|/41.1/|1|DRB\ntheta_jc_K_W|5|/49.1/|1|DRB, case top; 5.2 at the pad')
    +(f'\nvout_V|6|±{3 if v==5 else 2}%|1|0 to 1.5 A, VIN from VOUT + 1 V to 5.5 V' if v else '\nreference_V|6|1.200/1.225/1.250|1|FB\nvout_V|1|1.2//5.5|1|adjustable output range on the first page')+(f'\ndropout@1.5|6|{d}|1|input 0.1 V below the nominal output' if d else ''),
   figures=[eyes('dropout',9,'Figure 17 dropout voltage vs output current','3.0 V version, 25 C','0:3 0.2:55 0.4:107 0.6:159 0.8:211 1:263 1.2:315 1.5:392',('linear',0,1.5),('linear',0,600),uncertainty='read by eye from the figure, about 4 mV')] if n=='30' else [],
   gaps=dict(dropout_mV='given for the 2.8, 3.0, 3.3 and 5 V versions only (p. 6)') if not d else {},
   equations={} if v else SET1225('p. 13 equation 1'))
  for n,v,p,m,d in (('01',None,'DCQ','TPS78601DCQR',''),('01',None,'DRB','TPS78601DRBR',''),('18',1.8,'DCQ','TPS78618DCQR',''),('25',2.5,'DCQ','TPS78625DCQR',''),('28',2.8,'DCQ','TPS78628DCQR','/410/580'),('30',3.0,'DCQ','TPS78630DCQR','/390/550'),('33',3.3,'DCQ','TPS78633DCQR','/340/510'))])

fam(file='tps796',maker=TI,family='TPS796',
 summary='1 A low-noise CMOS low-dropout regulator with enable, {out}, 2.7-6 V input',
 rows='''vin_V|5|2.7//6.0|1|recommended operating conditions, new chip; 5.5 for the legacy chip
vin_abs_max_V|4|-0.3//6.5|1|new chip; 6 for the legacy chip
iout_max_A|5|0//1|1|recommended operating conditions
current_limit_A|6|1.04//1.65|1|output at 90 %, new chip
current_short_A|6|/550/|0.001|output at 0 V, new chip; 2.4 to 4.2 A for the legacy chip
quiescent_uA|6|/700/1100|1|ground current from 0 to 1 A, new chip; 265 typ, 385 max for the legacy chip
shutdown_uA|6|/0.07/1|1|EN at 0 V
psrr@100|6|/74/|1|1 A, new chip
psrr@10000|6|/49/|1|1 A, new chip; 53 for the legacy chip
psrr@100000|6|/42/|1|1 A
noise_uV|6|/78/|1|rms, 10 Hz to 100 kHz, 1 A, new chip; 41 from 100 Hz with 0.01 uF at NR for the legacy chip
uvlo_rising_V|7|1.28//1.62|1|VIN rising, new chip; 2.25 to 2.65 for the legacy chip
tj_max_C|5|-40//125|1|recommended operating conditions
load_regulation_mV_A|6|/5/|1|0 to 1 A|mV
cout_min_uF|5|1//200|1|recommended operating conditions; at least 0.47 uF effective
en_high_V|7|0.85//|1|enabled, new chip; 1.7 for the legacy chip
en_low_V|7|//0.425|1|disabled, new chip; 0.7 for the legacy chip''',
 figures=[eyes('psrr',10,'Figure 5-18 ripple rejection vs frequency','3.3 V version, 1 A, 10 uF, new chip','10:55 30:63 100:77 300:65 1000:54 3000:50.5 10000:49 30000:47 100000:43 300000:35 1000000:28 2000000:26 3000000:35 5000000:17',*HZ(10,1e7,100),uncertainty=BYEYE)],
 gaps=dict(cout_esr_mohm='the stable regions on p. 13 are those of the legacy chip and were not taken over'),
 parts=[dict(mpn=f'TPS796{n}{p}R',v=v,pkg=p,tab='GND' if p=='DCQ' else None,notes=TWOCHIPS+([DCQ6] if p=='DCQ' else []),pins=('EN IN GND OUT {} GND' if p=='DCQ' else 'IN IN OUT OUT {} GND NC EN GND').format('NR/NC' if v else 'FB'),
   rows=('theta_ja_K_W|5|/71.1/|1|DCQ, new chip\ntheta_jc_K_W|5|/41.6/|1|DCQ, new chip, case top; 6 at the tab' if p=='DCQ' else 'theta_ja_K_W|5|/54.7/|1|DRB, new chip\ntheta_jc_K_W|5|/76.1/|1|DRB, new chip, case top; 16.7 at the pad')
    +(f'\nvout_V|6|±{"3.0" if v==5 else "2.0"}%|1|0 to 1 A, VIN from VOUT + 1 V to 5.5 V\nline_regulation_mV_V|6|/0.05/0.12|10*V|VIN from VOUT + 1 V to 5.5 V|%/V' if v else '\nreference_V|6|1.2/1.225/1.25|1|FB\nvout_V|6|1.225//5.5|1|output range; the upper end is less the dropout')+(f'\ndropout@1|6|{d}|1|input 0.1 V below the nominal output' if d else ''),
   figures=[eyes('dropout',12,'Figure 5-30 dropout voltage vs output current','25 C, new chip','0:0 0.035:31 0.1:34 0.2:41 0.3:53 0.4:68 0.5:85 0.6:102 0.8:136 1:170',('linear',0,1),('linear',0,250),uncertainty='read by eye from the figure, about 3 mV')] if n=='33' else [],
   doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 1 A the table on p. 6 gives 220 mV typical without naming a chip, Figure 5-30 on p. 12 shows about 170 mV for the new chip.',used='dropout_mV holds the table; the curve holds the new-chip figure')] if n=='33' else [],
   gaps=dict(dict(dropout_mV='given for the 2.8, 3.0, 3.3 and 5 V versions only (p. 6)') if not d else {},**({} if v else dict(line_regulation_mV_V='0.05 %/V typ (p. 6): in mV/V it depends on the output that is set'))),
   equations={} if v else SET1225('p. 21 equation 2'))
  for n,v,p,d in (('01',None,'DCQ',''),('01',None,'DRB',''),('18',1.8,'DCQ',''),('25',2.5,'DCQ',''),('28',2.8,'DCQ','/270/365'),('30',3.0,'DCQ','/250/345'),('33',3.3,'DCQ','/220/325'),('50',5.0,'DCQ','/220/300'),('50',5.0,'DRB','/220/300'))])

fam(file='lp3985',maker=TI,family='LP3985',pkg='DBV5',pins='IN GND EN BYPASS OUT',
 summary='150 mA low-noise CMOS low-dropout regulator with enable and bypass pin, {out}, 2.5-6 V input',
 rows='''vin_V|4|2.5//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|IN and EN
vout_V|5|±3%|1|1 mA, TJ -40 to 125 C; 2 % at 25 C
iout_max_A|4|//150|0.001|recommended operating conditions
load_regulation_mV_A|5|/0.0025/0.005|10000*V|1 to 150 mA, SOT-23|%/mA
psrr@1000|5|/50/|1|50 mA, VIN 0.2 V above the output
psrr@10000|5|/40/|1|50 mA, VIN 0.2 V above the output
dropout@0.001|5|/0.4/2|1|output 100 mV low
dropout@0.05|5|/20/35|1|output 100 mV low
dropout@0.1|5|/45/70|1|output 100 mV low
dropout@0.15|5|/60/100|1|output 100 mV low
current_limit_A|5|300/550/|0.001|peak output current with the output 5 % low
current_short_A|5|/600/|0.001|output grounded, steady state
shutdown_uA|5|/0.003/1.5|1|EN at 0.4 V
en_high_V|5|1.4//|1|VIN 2.5 to 6 V
en_low_V|5|//0.4|1|VIN 2.5 to 6 V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/220/|1|DBV
theta_jc_K_W|4|/79.8/|1|DBV, case top
cout_min_uF|15|1//|1|ceramic; 1 uF, 30 % tolerance
cout_esr_mohm|16|5//500|1|suitable range of a ceramic capacitor''',
 parts=[dict(mpn=f'LP3985IM5X-{n}/NOPB',v=v,rows=('ground@0|5|/100/165|1|no load\nground@0.15|5|/155/250|1|0 to 150 mA\nline_regulation_mV_V|5|//0.19|10*V|VIN from VOUT + 0.5 V to 6 V|%/V' if v>4.6 else 'ground@0|5|/85/150|1|no load\nground@0.15|5|/140/200|1|0 to 150 mA\nline_regulation_mV_V|5|//0.1|10*V|VIN from VOUT + 0.5 V to 6 V|%/V')+('\nnoise_uV|5|/30/|1|rms, 10 Hz to 100 kHz, 1 uF' if v==2.5 else ''),
   figures=[] if v>4.6 else [eyes('ground',7,'Figure 5 ground current vs load current','25 C, VIN 0.5 V above the output','0:86 0.025:99 0.05:110 0.075:121 0.1:130 0.125:138 0.15:145',('linear',0,.15),('linear',70,150),uncertainty='read by eye from the figure, about 1 uA')]) for n,v in (('2.5',2.5),('285',2.85),('2.8',2.8),('3.0',3.0),('3.3',3.3),('4.7',4.7),('5.0',5.0))])

fam(file='lm3480',maker=TI,family='LM3480',pins='OUT IN GND',pkg='DBZ',
 summary='100 mA bipolar regulator in SOT-23, {out}, 30 V input',
 rows='''vin_V|4|0//30|1|recommended operating conditions; VOUT + 1.5 V for regulation
vin_abs_max_V|4|-0.3//35|1|IN to GND
iout_max_A|5|//100|0.001|test range of the output voltage
dropout@0.01|5|/0.7/0.9|1000|25 C; 1 V max to 125 C|V
dropout@0.1|5|/0.9/1.1|1000|25 C; 1.2 V max to 125 C|V
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/269.6/|1|DBZ
theta_jc_K_W|4|/141.1/|1|DBZ, case top
cout_min_uF|11|0.1//|1|input and output, for stability''',
 gaps=dict(cout_esr_mohm='the sheet states no limit; a very high resistance worsens the transient response (p. 11)',current_limit_A='the tables give none',psrr_vs_frequency='the sheet gives no ripple rejection',psrr_dB='the sheet gives no ripple rejection'),
 parts=[dict(mpn=f'LM3480IM3X-{n}/NOPB',v=v,rows=f'''vout_V|{p}|{o}|1|1 to 100 mA, VIN 1.5 V above the output, 25 C; {w} over TJ
quiescent_uA|{p}|/2/4|1000|no load, max to 125 C|mA
line_regulation_mV_V|{p}|//{l}|1/(28.5-V)|VIN from VOUT + 1.5 V to 30 V, 1 mA, 25 C|mV
load_regulation_mV_A|{p}|//{d}|1/.09|10 to 100 mA, 25 C|mV
noise_uV|{p}|/{q}/|1|rms, 10 Hz to 100 kHz, VIN 10 V''',
   figures=[eyes('ground',7,'Figure 5 ground pin current vs load current','the output voltage is not named','0:1735 0.02:1630 0.04:1590 0.06:1500 0.08:1395 0.1:1290',('linear',0,.1),('linear',1200,1800),uncertainty='read by eye from the figure, about 10 uA')])
  for n,v,p,o,w,l,d,q in (('3.3',3.3,5,'3.17/3.3/3.43','3.14 to 3.46',10,20,100),('5.0',5.0,5,'4.8/5/5.2','4.75 to 5.25',12,20,150),('12',12.0,6,'11.52/12/12.48','11.4 to 12.6',14,36,360),('15',15.0,6,'14.4/15/15.6','14.25 to 15.75',16,45,450))])

fam(file='lp2980-n',maker=TI,family='LP2980',pkg='DBV5',pins='IN GND ON/OFF NC OUT',notes=TWOCHIPS,
 summary='50 mA low-dropout regulator with enable, {out}, 2.5-16 V input, 69 uA quiescent current',
 rows='''vin_V|3|2.5//16|1|recommended operating conditions, new chip
vin_abs_max_V|3|-0.3//18|1|new chip; 16 for the legacy chip
iout_max_A|3|0//50|0.001|recommended operating conditions
line_regulation_mV_V|4|/0.002/0.014|10*V|VIN from VOUT + 1 V to 16 V, 25 C, new chip|%/V
dropout@0.001|5|/11.5/14|1|output 100 mV low, 25 C, new chip
dropout@0.01|5|/98/115|1|output 100 mV low, 25 C, new chip
dropout@0.05|5|/120/145|1|output 100 mV low, 25 C, new chip; 184 max to 125 C
ground@0|6|/69/95|1|no load, 25 C, new chip
ground@0.001|6|/78/110|1|25 C, new chip
ground@0.01|6|/175/210|1|25 C, new chip
ground@0.05|6|/380/440|1|25 C, new chip
shutdown_uA|6|/1.12/2.25|1|ON/OFF below 0.18 V, TJ -40 to 125 C, new chip
current_limit_A|6|110/150/|0.001|peak output current with the output 5 % low
current_short_A|6|/150/|0.001|output shorted, steady state
psrr@1000|6|/75/|1|10 uF at the output, new chip; 63 for the legacy chip
psrr@100000|6|/45/|1|50 mA, new chip
uvlo_rising_V|6|/2.2/2.4|1|VIN rising
tj_max_C|3|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/178.6/|1|DBV, new chip
theta_jc_K_W|4|/77.9/|1|DBV, new chip, case top
cout_min_uF|3|1/2.2/200|1|new chip; at least 1 uF effective. 2.2 for the legacy chip
cout_esr_mohm|3|0//1|1000|new chip|ohm
en_high_V|6|1.6//|1|on, new chip
en_low_V|6|//0.15|1|off, new chip''',
 gaps=dict(load_regulation_mV_A='the table gives only the total tolerance from 1 to 50 mA'),
 parts=[dict(mpn=f'LP2980{g}IM5X-{n}/NOPB',v=v,rows='vout_V|4|±1.0%|1|1 to 50 mA, TJ -40 to 125 C, new chip; the legacy chip has '+('2.5 %' if g else '3.5 %')+('\nnoise_uV|6|/50/|1|rms, 10 Hz to 100 kHz, 2.2 uF, 50 mA, new chip' if v==3.3 else ''),notes=['The A grade differs from the standard one in the output tolerance of the legacy chip only.'] if g else []) for g,vs in (('',('2.5','3.0','3.3','5.0')),('A',('2.5','3.0','3.3','4.7','5.0'))) for n in vs for v in [float(n)]])

fam(file='lp2950-n',maker=TI,family='LP2950',
 summary='100 mA low-dropout regulator with three pins, {out}, 30 V input, 75 uA quiescent current',
 rows='''vin_V|5|//30|1|recommended operating conditions
vin_abs_max_V|5|-0.3//30|1|input supply voltage
iout_max_A|7|//100|0.001|test range of the output voltage
dropout@0.0001|7|/50/80|1|25 C; 150 max to 125 C
dropout@0.1|7|/380/450|1|25 C; 600 max to 125 C
ground@0.0001|7|/75/120|1|25 C; 140 max to 125 C
ground@0.1|7|/8/12|1000|25 C; 14 max to 125 C|mA
current_short_A|8|/160/200|0.001|output at 0 V, 25 C
tj_max_C|5|-40//125|1|recommended operating conditions
cout_esr_mohm|21|0.05//5|1000|useful range with 2.2 uF; a ceramic capacitor needs a series resistor of about 0.1 to 2 ohm|ohm''',
 figures=[eyes('dropout',11,'Figure 6-12 dropout voltage vs output current','25 C','0.0001:50 0.0003:75 0.001:108 0.003:150 0.01:200 0.03:275 0.1:375',('log',1e-4,.1),('linear',0,500),uncertainty='read by eye from the figure, about 8 mV'),
  eyes('psrr',13,'Figure 6-22 ripple rejection vs frequency','5 V version, 100 mA, VIN 6 V, 1 uF','10:64 100:65 300:66 1000:61 3000:51 10000:36 30000:18 100000:12 200000:12 500000:22 800000:40',*HZ(10,1e6,80),uncertainty=BYEYE)],
 gaps=dict(psrr_dB='the table gives none; the curve of the 5 V version does'),
 parts=[dict(mpn=f'LP2950{g}-{v}/NOPB',v=float(v),pkg=p,drawn=dr,pins=pn,**tb,rows=th+f'''
vout_V|7|{o}|1|100 uA to 100 mA, up to 125 C; {w} at 25 C
line_regulation_mV_V|7|{l}|10*V/(29-V)|VIN from VOUT + 1 V to 30 V, 25 C; percent of the output over the whole span|%
load_regulation_mV_A|7|{d}|10*V/.0999|100 uA to 100 mA, 25 C|%
cout_min_uF|{'22|1' if v=='5.0' else '20|2.2'}//|1|{'tantalum, ceramic or aluminium' if v=='5.0' else 'recommended for the 3 and 3.3 V versions'}''')
  for g,p,dr,pn,tb,th in (('CDTX',('TO-252-3 (NDP)',51,[['1',-4.38,-2.285,2.15,1.3],['3',-4.38,2.285,2.15,1.3],['TAB',2.285,0,5.7,5.5]],'4.38 2.285 2.15 1.3 4.57 5.7 5.5'),'6.73 6.22 2.55','IN GND OUT',dict(tab='GND'),'theta_ja_K_W|6|/51.3/|1|NDP\ntheta_jc_K_W|6|/53.5/|1|NDP, case top; 2.2 at the tab'),
    ('CZ',('TO-92 (LP)',3,None,'through-hole package'),None,'OUT GND IN',{},'theta_ja_K_W|6|/157.4/|1|LP\ntheta_jc_K_W|6|/81.2/|1|LP, case top'),('ACZ',('TO-92 (LP)',3,None,'through-hole package'),None,'OUT GND IN',{},'theta_ja_K_W|6|/157.4/|1|LP\ntheta_jc_K_W|6|/81.2/|1|LP, case top'))
  for v,(oa,wa,oc,wc) in {'3.0':('2.958/3/3.042','2.985 to 3.015','2.928/3/3.072','2.970 to 3.030'),'3.3':('3.254/3.3/3.346','3.284 to 3.317','3.221/3.3/3.379','3.267 to 3.333'),'5.0':('4.925/5/5.075','4.975 to 5.025','4.88/5/5.12','4.95 to 5.05')}.items()
  for o,w,l,d in [(oa,wa,'/0.03/0.11','/0.04/0.1') if g=='ACZ' else (oc,wc,'/0.04/0.2','/0.1/0.2')]])

# TO-263 of the KTT0003B and KTT0005B drawings: 14.17 from the leads to the far edge of the tab, which is 10.8 wide over its last 1.91 and 8.33 before
DDPAK = lambda n,pitch:[*[[str(i+1),-7.085,sig((i-(n-1)/2)*pitch,4),2.16,1.07] for i in range(n)],['TAB',2.635,0,5.08,8.33],['TAB',6.13,0,1.91,10.8]]
BIGKTT = lambda page:('TO-263-3 (KTT)',page,DDPAK(3,2.54),'14.17 6.99 1.91 10.8 8.33 2.16 1.07 2.54')
for f,i,(ka,kc),(na,nc),lim,q in (('lm1085','3',('40.6','43.0'),('22.8','15.6'),'3.2/5.5/',(6,)),('lm1084','5',('40.4','42.6'),('22.7','15.5'),'5.5/8.0/',(6,))):
    F85 = f=='lm1085'
    jt = '0.7' if F85 else '2.7'
    fam(file=f,maker=TI,family=f.upper(),pins='GND OUT IN',tab='OUT',
     summary=i+' A bipolar low-dropout regulator, 1.3 V dropout, {out}',
     rows=f'''iout_max_A|{5}|//{i}|1|current of the dropout test
dropout@{i}|5|/1.3/1.5|1000|output 1 % low, TJ -40 to 125 C|V
cout_min_uF|11|10//|1|tantalum; 50 uF aluminium
tj_max_C|4|-40//125|1|{'recommended operating conditions' if F85 else 'control section, recommended operating conditions; 150 for the output section'}''',
     figures=[eyes('dropout',7,'Figure '+('1 dropout voltage vs output current' if F85 else '5-1 dropout voltage')+', middle curve','25 C','0:920 0.5:960 1:1000 1.5:1055 2:1110 2.5:1175 3:1250' if F85 else '0:920 1:975 2:1035 3:1095 4:1165 5:1270',('linear',0,float(i)),('linear',0,2000),uncertainty='read by eye from the figure, about 20 mV')],
     gaps=dict(cout_esr_mohm='the sheet asks for the resistance of a tantalum or aluminium capacitor and states no limits'),
     notes=[] if F85 else ['theta_jc_K_W is of the output section, in which the loss arises; the control section has 0.65 K/W (p. 5).'],
     parts=[dict(mpn=f'{f.upper()}{k}-{v}/NOPB',pkg=BIGKTT(31) if k=='ISX' or k=='IS' else ('TO-220-3 (NDE)',3,None,'through-hole package'),drawn='10.41 8.64 4.64' if k!='IT' else None,
       **(dict(v=float(v)) if v!='ADJ' else dict(pins='ADJ OUT IN')),
       rows=(f'theta_ja_K_W|{4 if F85 else 5}|/{ka}/|1|KTT\ntheta_jc_K_W|{4 if F85 else 5}|/{kc}/|1|KTT, case top; {jt} at the tab' if k!='IT' else f'theta_ja_K_W|{4 if F85 else 5}|/{na}/|1|NDE\ntheta_jc_K_W|{4 if F85 else 5}|/{nc}/|1|NDE, case top; {jt} at the tab')
        +f'\ncurrent_limit_A|6|{lim}|1|'+('VIN - VOUT 5 V' if v in('ADJ','5.0','12') else 'VIN 8 V')+', TJ -40 to 125 C'
        +('''\nvin_minus_vout_V|4|//29|1|absolute maximum input-to-output differential
vout_V|5|1.250//|1|the reference; the upper end is the input less the dropout
reference_V|5|1.225/1.250/1.270|1|between OUT and ADJ, 10 mA to full load, TJ -40 to 125 C
iout_min_mA|6|/%s/10.0|1|VIN - VOUT 25 V, minimum load for regulation
adjust_current_uA|6|/55/120|1|max TJ -40 to 125 C
psrr@120|6|60/75/|1|full load, 25 uF, 25 uF at ADJ, VIN - VOUT 3 V'''%('5.0' if F85 else '5') if v=='ADJ' else
         f'''\nvin_V|5|{vi}|1|test range of the output voltage; at most {dm} V above the output
vout_V|5|{o}|1|0 to full load, TJ -40 to 125 C
line_regulation_mV_V|5|{l}|{ls}|over the input range, TJ -40 to 125 C|mV
load_regulation_mV_A|5|{d}|1/{i}|0 to full load, TJ -40 to 125 C|mV
quiescent_uA|6|/5.0/10.0|1000|{qc}|mA
psrr@120|6|{r}|1|full load, 25 uF'''),
       gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',line_regulation_mV_V='0.2 % max over VIN - VOUT 1.5 to 15 V (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.4 % max from 10 mA to full load (p. 5): in mV/A it depends on the output that is set',quiescent_uA=LMQ) if v=='ADJ' else {},
       equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 55 uA typ',loc='p. 11 output voltage'+('' if F85 else ''),check='R1 121 ohm, R2 200 ohm: 1.25*(1 + 1.653) + 0.011 = 3.33 V (computed)')) if v=='ADJ' else {})
      for k,v,vi,dm,o,l,ls,d,r,qc in [(k,v,*t) for k,vs in ((('ISX',('3.3','5.0','ADJ')),('IT',('3.3','5.0','12','ADJ'))) if F85 else (('ISX',('3.3','5.0','ADJ')),('IT',('3.3','5.0','ADJ')))) for v in vs
        for t in [{'3.3':('4.8//15','27','3.235/3.300/3.365','/1.0/6','1/10.2','/7/20','60/72/','VIN 18 V'),'5.0':('6.5//20','25','4.900/5.000/5.100','/1.0/10','1/13.5','/10/35','60/68/','VIN up to 20 V'),'12':('13.5//25','18','11.760/12.000/12.240','/2.0/25','1/11.5','/24/72','54/60/','VIN up to 25 V'),'ADJ':('',)*8}[v]]]])

fam(file='lm350-n',maker=TI,family='LM350',pins='ADJ OUT IN',tab='OUT',pkg=('TO-220-3 (NDE)',1,None,'through-hole package'),
 summary='3 A bipolar regulator, {out} 1.2-33 V, 3-35 V from input to output',
 rows='''vin_minus_vout_V|3|3//35|1|range of the reference voltage test; 35 V is also the absolute maximum
vout_V|1|1.2//33|1|output range
iout_max_A|3|//3|1|range of the reference voltage test, up to 30 W
iout_min_mA|3|/3.5/10|1|VIN - VOUT 35 V, minimum load for regulation
current_limit_A|3|3.0/4.5/|1|VIN - VOUT up to 10 V
adjust_current_uA|3|/50/100|1|over the operating temperature range
psrr@120|3|/65/|1|VOUT 10 V, no capacitor at ADJ; 86 dB typ with 10 uF
theta_ja_K_W|3|/50/|1|NDE, no heat sink
theta_jc_K_W|3|/3/4|1|NDE, junction to case''',
 figures=[eyes('dropout',4,'Figure 6 dropout voltage','25 C, output 100 mV low; one point from each of the five curves over temperature','0.02:1470 0.2:1540 0.5:1680 2:1980 3:2330',('linear',0,3),('linear',500,3000),uncertainty='read by eye from the figure, about 30 mV')],
 gaps=dict(vin_V='the limit is on the input-to-output difference, vin_minus_vout_V; the part has no ground pin',quiescent_uA=LMQ,
  cout_min_uF='the part is stable without one; 1 uF of tantalum or 25 uF of aluminium stops the ringing that 500 to 5000 pF can cause (p. 6)',cout_esr_mohm='the output capacitor is optional',dropout_mV='the table gives no dropout; the curve does'),
 parts=[dict(mpn=f'LM350{g}T/NOPB',rows=f'reference_V|3|{r}|1|between OUT and ADJ, 10 mA to 3 A, over the operating temperature range\ntj_max_C|2|{t}//125|1|operating junction temperature',
   gaps=dict(line_regulation_mV_V=f'{a} %/V max over temperature (p. 3): in mV/V it depends on the output that is set',load_regulation_mV_A=f'{b} % max from 10 mA to 3 A over temperature (p. 3): in mV/A it depends on the output that is set'),
   equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R2/R1) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 1.25 V, I_ADJ 50 uA typ',loc='p. 6 equation 1',check='R1 240 ohm, R2 390 ohm: 1.25*(1 + 1.625) + 0.0195 = 3.30 V (computed)')))
  for g,r,t,a,b in (('A','1.225/1.250/1.270','-40','0.05','1'),('','1.20/1.25/1.30','0','0.07','1.5'))])


LANDS |= {'NGT':('NGT0008A','WSON-8 (NGT0008A)',[4,4,.8],dual(8,3.8,.8,.6,.3,pad=(2.6,3)),'0.6 0.3 0.8 3.8 2.6 3'),
 'DRB8J':('DRB0008J','VSON-8 (DRB0008J)',[3,3,1],dual(8,2.8,.65,.6,.31,pad=(1.65,2.4)),'0.6 0.31 0.65 2.8 1.65 2.4')}
KTT5N = lambda page:('TO-263-5 (KTT)',page,DDPAK(5,1.7),'')      # the drawing is a picture without text
fam(file='tlv758p',maker=TI,family='TLV758P',
 summary='500 mA CMOS low-dropout regulator with enable and output discharge, {out} 0.55-5.5 V, 1.5-6 V input, 25 uA quiescent current',
 rows='''vin_V|5|1.5//6.0|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|IN
vout_V|5|0.55//5.5|1|recommended operating conditions
reference_V|6|/0.55/|1|FB, TJ 25 C; 1.5 % over temperature
iout_max_A|5|0//500|0.001|recommended operating conditions
dropout@0.5|6|/95/130|1|outputs of 3.3 to 5.5 V, output at 95 %; 285 typ, 400 max at 1.2 to 1.5 V
ground@0|6|10/25/31|1|no load, TJ 25 C
shutdown_uA|6|/0.1/1|1|EN up to 0.3 V
current_limit_A|6|530/720/865|0.001|VIN 1 V above the output, output at 90 %
current_short_A|6|/350/|0.001|output at 0 V
psrr@1000|6|/50/|1|50 mA, VIN 1 V above the output
psrr@100000|6|/45/|1|50 mA, VIN 1 V above the output
psrr@1000000|6|/30/|1|50 mA, VIN 1 V above the output
noise_uV|6|/53/|1|rms, 10 Hz to 100 kHz, VOUT 0.9 V
uvlo_rising_V|6|1.21/1.33/1.47|1|VIN rising
tj_max_C|5|-40//125|1|recommended operating conditions
cout_min_uF|5|1//220|1|recommended operating conditions; at least 0.47 uF effective
en_high_V|6|1.0//|1|EN high
en_low_V|6|//0.3|1|EN low''',
 figures=[at('dropout',7,4,(.5,160),(0.49866,83.973),'25 C, VOUT 3.3 V','Figure 5-4 3.3 V dropout voltage vs output current',scale=(1,1)),
  eyes('ground',8,'Figure 5-8 ground current vs output current','the curves over temperature lie within about 3 % of each other above 0.05 A','0.0013:187 0.05:416 0.1:495 0.2:592 0.3:665 0.4:728 0.5:786',('linear',0,.5),('linear',0,800),uncertainty='read from the figure, about 10 uA')],
 gaps=dict(line_regulation_mV_V='2 mV typ, 7.5 mV max from VOUT + 0.5 V to 6 V (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.030 V/A typ (p. 6) without the output it holds for',cout_esr_mohm='the sheet states no limit; it asks for ceramic capacitors'),
 parts=[dict(mpn=m,pkg=k,pins=p,rows=t,equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.55 V',loc='p. 16 equation 2',check='R1 150 kohm, R2 30 kohm: 0.55*(1 + 5) = 3.30 V (computed)')))
  for m,k,p,t in (('TLV75801PDBVR','DBV5','IN GND EN FB OUT','theta_ja_K_W|5|/176.9/|1|DBV\ntheta_jc_K_W|5|/95.3/|1|DBV, case top'),('TLV75801PDRVR','DRV','OUT FB GND EN DNC IN GND','theta_ja_K_W|5|/80.3/|1|DRV\ntheta_jc_K_W|5|/98.7/|1|DRV, case top; 20.8 at the pad'))])

_784 = '''vin_V|{r}|1.65//6.0|1|recommended operating conditions
vin_abs_max_V|{a}|-0.3//6.5|1|IN
iout_max_A|{r}|0//300|0.001|recommended operating conditions
ground@0|{e}|15/25/30|1|no load, TJ 25 C
tj_max_C|{r}|-40//150|1|recommended operating conditions
cout_min_uF|{r}|1//200|1|recommended operating conditions; at least 0.47 uF effective
cout_esr_mohm|{r}|0.001//1|1000|recommended operating conditions|ohm
uvlo_rising_V|{e}|1.32/1.42/1.6|1|VIN rising
load_regulation_mV_A|{e}|//10|1/.3|0.1 to 300 mA, TJ to 150 C|mV
noise_uV|{e}|/30/|1|rms, 10 Hz to 100 kHz, VOUT 1.2 V
psrr@100000|{e}|/{p}/|1|300 mA, VIN 1 V above the output
psrr@1000000|{e}|/30/|1|300 mA, VIN 1 V above the output
en_high_V|{e}|0.85//|1|EN high
en_low_V|{e}|//0.425|1|EN low'''
SET12 = lambda loc:dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2) + I_FB*R1, R1 from OUT to FB, R2 from FB to ground, V_FB 1.2 V',loc=loc,check='R1 53.6 kohm, R2 30.9 kohm: 1.2*(1 + 1.7346) = 3.28 V (computed)'))
fam(file='tps784',maker=TI,family='TPS784',pkg='DBV5',pins='IN GND EN FB OUT',
 summary='300 mA CMOS low-dropout regulator with enable, {out} 1.2-5.5 V, 1.65-6 V input, 25 uA quiescent current',
 rows=_784.format(r=5,a=4,e=6,p=49)+'''
vout_V|5|1.2//5.5|1|recommended operating conditions; 1 % from TJ 85 to 150 C, 0.75 % below
reference_V|6|1.182/1.2/1.218|1|FB
dropout@0.3|6|//115|1|outputs of 2.5 to 5.0 V, output at 95 %; 140 max from 1.8 V, 175 from 1.5 V, 300 from 1.2 V
shutdown_uA|6|/0.15/1|1|EN up to 0.3 V, max TJ up to 85 C; 3 max to 150 C
current_limit_A|6|320//460|0.001|output at 90 %
current_short_A|6|/175/|0.001|output at 0 V
psrr@1000|6|/52/|1|300 mA, VOUT 3.3 V, VIN 1 V above
theta_ja_K_W|5|/170.8/|1|DBV
theta_jc_K_W|5|/93.1/|1|DBV, case top''',
 figures=[at('dropout',8,6,(.3,200),(0.29918,61.705),'25 C, VOUT 3.3 V; 91 mV at 0.3 A for 1.8 V','Figure 6-6 dropout voltage vs output current',scale=(1,1)),
  eyes('ground',9,'Figure 6-8 ground current vs output current','25 C','0.0001:28 0.0005:31 0.0009:153 0.0013:181 0.0025:202 0.006:237 0.01:264 0.03:343 0.07:423 0.15:510 0.3:611',('log',1e-4,.4),('linear',0,700),uncertainty='points of the vector curve, the fourth of seven over temperature, about 5 uA')],
 gaps=dict(line_regulation_mV_V='0.3 mV typ from VOUT + 0.5 V to 6 V (p. 6): in mV/V it depends on the output that is set'),
 parts=[dict(mpn='TPS78401DBVR',equations=SET12('p. 18 equation 2'))])

fam(file='tps784-q1',maker=TI,family='TPS784-Q1',
 summary='300 mA automotive CMOS low-dropout regulator with enable, {out}, 1.65-6 V input, 25 uA quiescent current',
 rows=_784.format(r=6,a=5,e=7,p=45)+'''
ground@0.0005|7|/33/43|1|TJ 25 C
shutdown_uA|7|/0.01/0.05|1|EN up to 0.3 V, TJ 25 C; 3 max to 150 C
current_limit_A|7|320//420|0.001|output at 90 %
current_short_A|7|/162.5/|0.001|output at 0 V
psrr@1000|7|/60/|1|300 mA, VIN 1 V above the output''',
 figures=[eyes('ground',11,'Figure 6-14 ground current vs output current','25 C','0.0001:28 0.0034:208 0.3:598.7',('log',1e-4,.4),('linear',0,700),uncertainty='points of the vector curve, the fourth of seven over temperature, about 5 uA')],
 parts=[dict(mpn=f'TPS784{n}Q{"W" if k=="DRB" else ""}{k}RQ1',v=v,pkg='DBV5' if k=='DBV' else 'DRB8J',pins=('IN GND EN {} OUT' if k=='DBV' else 'OUT {} NC NC GND NC EN IN GND').format('NC' if v else 'FB'),
   rows=('theta_ja_K_W|6|/170.8/|1|DBV\ntheta_jc_K_W|6|/93.1/|1|DBV, case top' if k=='DBV' else 'theta_ja_K_W|6|/61.8/|1|DRB\ntheta_jc_K_W|6|/74.1/|1|DRB, case top; 18.1 at the pad')
    +f'\ndropout@0.3|7|//{d}|1|output at 95 %'+('\nvout_V|7|±1.7%|1|1 to 300 mA, VIN from VOUT + 0.5 V to 6 V, TJ -40 to 150 C; 0.5 % at 25 C\nline_regulation_mV_V|7|/0.3/|1/(5.5-V)|VIN from VOUT + 0.5 V to 6 V|mV' if v else '\nvout_V|6|1.2//5.5|1|recommended operating conditions; 1.7 % over temperature\nreference_V|7|1.182/1.2/1.218|1|FB'),
   figures=[at('dropout',*f,(0.29918,y),'25 C, output of this version',t,scale=(1,1))] if v in(1.8,3.3,5.0) else [] ,
   gaps={} if v else dict(line_regulation_mV_V='0.3 mV typ from VOUT + 0.5 V to 6 V (p. 7): in mV/V it depends on the output that is set'),equations={} if v else SET12('p. 28 equation 2'))
  for k,vs in (('DBV',('01','12','15','18','25','28','30','33','50')),('DRB',('01','12','15','18','25','30','33','50'))) for n in vs for v in [None if n=='01' else int(n)/10]
  for d in ['115' if v is None or v>=2.5 else '140' if v==1.8 else '175' if v==1.5 else '320' if k=='DRB' else '300']
  for f,y,t in [{1.8:((10,5,(.3,200)),90.511,'Figure 6-11 dropout voltage vs output current'),3.3:((10,6,(.3,200)),61.709,'Figure 6-12 dropout voltage vs output current'),5.0:((11,1,(.3,200)),60.282,'Figure 6-13 dropout voltage vs output current')}.get(v,(None,None,None))]])

fam(file='lp5900',maker=TI,family='LP5900',pkg=('WSON-6 (NGF)',3,None,'the sheet has no land pattern for it'),pins='OUT NC GND EN NC IN GND',
 summary='150 mA ultra-low-noise CMOS low-dropout regulator with enable, {out}, 2.5-5.5 V input, 25 uA quiescent current',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|IN
vout_V|5|±2%|1|1 to 150 mA, VIN from VOUT + 1 V to 5.5 V, TJ -40 to 125 C
iout_max_A|4|0//150|0.001|recommended operating conditions
line_regulation_mV_V|5|/0.05/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|5|/0.001/|10000*V|1 to 150 mA|%/mA
dropout@0.15|5|/80/150|1|output 100 mV low, max to 125 C
ground@0|5|/25/50|1|input current less the load, max to 125 C
ground@0.15|5|/160/230|1|input current less the load, max to 125 C
shutdown_uA|5|/0.003/1|1|EN at 0.3 V, max to 125 C
current_short_A|5|/300/|0.001|output at 0 V
psrr@100|5|/85/|1|150 mA
psrr@1000|5|/75/|1|150 mA
psrr@10000|5|/65/|1|150 mA
psrr@50000|5|/52/|1|150 mA
psrr@100000|5|/40/|1|150 mA
noise_uV|5|/6.5/|1|rms, 10 Hz to 100 kHz, VIN 4.2 V, 150 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/79.8/|1|NGF
theta_jc_K_W|4|/84.4/|1|NGF, case top; 11.2 at the pad
cout_min_uF|6|0.33/0.47/10|1|for stability, TJ -40 to 125 C
cout_esr_mohm|6|5//500|1|input and output capacitor
en_high_V|5|1.2//|1|VIN 2.5 to 5.5 V
en_low_V|5|//0.4|1|VIN 2.5 to 5.5 V''',
 parts=[dict(mpn=f'LP5900SDX-{n}/NOPB',v=float(n)) for n in ('1.8','2.5','2.7','2.8','3.0','3.3')])

fam(file='lp38503-adj',maker=TI,family='LP3850x',pkg=KTT5N(27),tab='GND',
 summary='3 A CMOS low-dropout regulator, {out} 0.6-5 V, 2.7-5.5 V input',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|IN
vout_V|4|0.6//5|1|recommended operating conditions
reference_V|5|0.584/0.605/0.626|1|ADJ, 10 mA to 3 A, TJ 25 C; 0.575 to 0.635 V over temperature, the A grade 0.587 to 0.623 V
iout_max_A|4|0//3|1|recommended operating conditions
dropout@3|5|/420/550|1|output 2 % low, TJ 25 C; 665 max over temperature
quiescent_uA|5|/2/4|1000|ground current from 10 mA to 3 A, TJ 25 C|mA
current_limit_A|5|/6/|1|peak output current with the output 5 % low
current_short_A|5|/6/|1|output at 0 V
psrr@120|6|/58/|1|3 A, VIN 3 V
psrr@1000|6|/56/|1|3 A, VIN 3 V
noise_uV|6|/100/|1|rms, 100 Hz to 100 kHz, 10 uF ceramic
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/41.8/|1|KTT
theta_jc_K_W|4|/45.0/|1|KTT, case top; 2.4 at the tab
cout_min_uF|15|10//|1|any type of capacitor, 20 % tolerance''',
 figures=[eyes('dropout',7,'Figure 6 dropout voltage vs load current','25 C','0:0 1:140 2:280 3:420',('linear',0,3.5),('linear',0,600),uncertainty='read by eye from the figure, about 10 mV'),
  eyes('ground',7,'Figure 3 ground current vs load current','25 C','0:1300 0.25:1600 0.5:1700 1:1820 2:2060 2.8:2220 3:2320',('linear',0,3),('linear',0,3000),uncertainty='read by eye from the figure, about 40 uA')],
 gaps=dict(line_regulation_mV_V='0.04 %/V typ (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.12 %/A typ (p. 5): in mV/A it depends on the output that is set',cout_esr_mohm='the sheet sets no lower and no upper limit (p. 16)'),
 parts=[dict(mpn=m,pins=p,rows=r,gaps=g,equations=dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R1/R2) + I_ADJ*R1, R1 from OUT to ADJ, R2 from ADJ to ground and at most 10 kohm, V_ADJ 0.605 V',loc='p. 16 setting the output voltage',check='R1 44.2 kohm, R2 10 kohm: 0.605*(1 + 4.42) + 50 nA*44.2 kohm = 3.28 V (computed)')))
  for m,p,r,g in (('LP38503TSX-ADJ/NOPB','NC IN GND OUT ADJ','',dict(shutdown_uA='no enable pin')),('LP38501TSX-ADJ/NOPB','EN IN GND OUT ADJ','shutdown_uA|5|/0.025/0.125|1|EN low, TJ 25 C; 15 max over temperature\nen_high_V|5|1.4//|1|output on\nen_low_V|5|//0.65|1|output off',{}))])

fam(file='lp3878-adj',maker=TI,family='LP3878',pins='BYPASS N/C GROUND IN OUT ADJ N/C SHUTDOWN GND',
 summary='800 mA low-noise low-dropout regulator with shutdown and bypass pin, {out} 1-5.5 V, 2.5-16 V input',
 rows='''vin_V|4|2.5//16|1|recommended operating conditions
vin_abs_max_V|4|-0.3//16|1|IN
reference_V|5|0.98/1.00/1.02|1|ADJ, 1 to 800 mA, VIN 3 to 6 V, 25 C; 0.97 to 1.03 V over temperature
iout_max_A|4|//800|0.001|recommended operating conditions
dropout@0.0001|5|/1/2|1|VOUT 3.8 V, 25 C
dropout@0.2|5|/150/200|1|VOUT 3.8 V, 25 C; 300 max to 125 C
dropout@0.8|5|/475/600|1|VOUT 3.8 V, 25 C; 1100 max to 125 C
ground@0.0001|5|/180/200|1|25 C
ground@0.2|5|/1.5/2|1000|25 C|mA
ground@0.8|5|/5.5/8.5|1000|25 C; 15 max to 125 C|mA
current_limit_A|5|/1200/|0.001|peak output current with the output 5 % low
current_short_A|5|/1300/|0.001|steady state into a short
psrr@1000|5|/60/|1|1 mA
noise_uV|5|/18/|1|rms, 100 Hz to 100 kHz, 10 nF at BYPASS
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|14|10//|1|ceramic, 20 % tolerance
en_high_V|5|1.6//|1|output on, to 125 C
en_low_V|5|//0.04|1|output off with at most 10 uA of input current, to 125 C; 0.6 with 50 uA''',
 figures=[eyes('psrr',7,'Figure 9 ripple rejection','800 mA, VIN 3.3 V, VOUT 1 V, 10 uF','10:68 100:69 1000:69 3000:67 10000:57 30000:42 100000:25 130000:18 200000:24 1000000:28',*HZ(10,1e6),uncertainty=BYEYE)],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='At 1 kHz the table on p. 5 gives 60 dB, Figures 8 and 9 on p. 7 show about 70 dB.',used='psrr_dB holds the table; the curve holds the figure')],
 gaps=dict(line_regulation_mV_V='0.007 %/V typ (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='not in the table; it is part of the tolerance of the ADJ voltage',cout_esr_mohm='Figure 28 on p. 14 shades a stable region without printed limits; the text says that a ceramic capacitor lies in it'),
 parts=[dict(mpn=m,pkg=k,rows=r+'\nvout_V|1|1//5.5|1|output range on the first page',equations=dict(output_setting=dict(expr='V_OUT = V_ADJ*(1 + R1/R2), R1 from OUT to ADJ, R2 from ADJ to ground, V_ADJ 1.00 V',loc='p. 16 equation 3',check='R1 23.2 kohm, R2 10 kohm: 1.00*(1 + 2.32) = 3.32 V (computed)')))
  for m,k,r in (('LP3878MRX-ADJ/NOPB','DDA8','theta_ja_K_W|4|/42.5/|1|DDA\ntheta_jc_K_W|4|/54.0/|1|DDA, case top; 3.6 at the pad'),('LP3878SDX-ADJ/NOPB','NGT','theta_ja_K_W|4|/38.1/|1|NGT\ntheta_jc_K_W|4|/27.9/|1|NGT, case top; 4.5 at the pad'))])

fam(file='lp3883',maker=TI,family='LP3883',pkg=KTT5N(19),pins='SHUTDOWN INPUT GND OUTPUT BIAS',tab='GND',
 summary='3 A low-dropout regulator with a bias supply and shutdown, {out}, input down to the output plus 0.21 V',
 rows='''vin_V|2|//5.5|1|operating ratings; the lower end is the output plus the dropout
vin_abs_max_V|2|-0.3//+6|1|IN
vbias_V|2|4.5//6|1|operating ratings
iout_max_A|2|//3|1|operating ratings
line_regulation_mV_V|3|/0.01/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|3|/0.04/0.06|10*V|10 mA to 3 A|%/A
dropout@3|3|/210/270|1|output 2 % low, 25 C; 420 max over temperature
quiescent_uA|3|/3/7|1000|from the input, 10 mA to 3 A, 25 C; the bias supply takes 1 typ, 2 max|mA
shutdown_uA|3|/0.03/1|1|from the input, shutdown at 0.3 V, 25 C; as much from the bias supply
current_short_A|3|/6/|1|output at 0 V
psrr@120|3|/80/|1|from the input, VIN 1 V above the output
psrr@1000|3|/65/|1|from the input, VIN 1 V above the output
noise_uV|3|/150/|1|rms, 10 Hz to 100 kHz, VOUT 1.8 V
tj_max_C|2|-40//+125|1|operating ratings
theta_ja_K_W|2|/40/|1|KTT on at least 1.5 square inches of copper
cout_min_uF|9|4.7//|1|tantalum
en_high_V|3|1.3//|1|output on
en_low_V|3|//0.3|1|output off''',
 figures=[eyes('dropout',4,'Figure 3 dropout vs load current','25 C, bias 5 V','0:0 1:70 2:140 3:210',('linear',0,3.5),('linear',0,350),uncertainty='read by eye from the figure, about 5 mV')],
 gaps=dict(cout_esr_mohm='Figure 33 on p. 9 draws a lower limit that rises with the load; ceramic capacitors are not suitable; the curve was not taken over',theta_jc_K_W='not in the sheet'),
 parts=[dict(mpn='LP3883ESX-1.2/NOPB',v=1.2,rows='vout_V|3|1.198/1.216/1.234|1|10 mA to 3 A, 25 C; 1.186 to 1.246 V over temperature'),dict(mpn='LP3883ES-1.5/NOPB',v=1.5,rows='vout_V|3|1.478/1.5/1.522|1|10 mA to 3 A, 25 C; 1.455 to 1.545 V over temperature')])

fam(file='tps7a7100',maker=TI,family='TPS7A7100',
 summary='1 A low-dropout regulator with enable, power good and soft start, {out} 0.9-5 V by resistors or 0.9-3.5 V by pins, 1.425-6.5 V input',
 rows='''vin_V|4|1.425//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN
vout_V|4|0.9//5|1|recommended operating conditions; by the setting pins up to 3.5 V
reference_V|6|/0.5/|1|SS pin voltage, the reference of the feedback loop
iout_max_A|4|0//1|1|recommended operating conditions
dropout@1|6|//140|1|FB at ground, VOUT up to 3.3 V; 350 mV above
quiescent_uA|6|//4|1000|ground current at 25 mA, VIN 6.5 V, VOUT 0.9 V|mA
ground@1|6|/1.8/|1000|full load|mA
shutdown_uA|6|/0.1/5|1|VIN 6.5 V, EN below 0.5 V
current_limit_A|6|1.1/1.6/|1|VIN 3.3 V, output at 90 % of 0.9 V
noise_uV|6|/39.57/|1|rms, 100 Hz to 100 kHz, VIN 1.5 V, VOUT 1.2 V, 1 A
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|4|4.7//200|1|recommended operating conditions; above 47 uF with a 220 pF feed-forward capacitor
cout_esr_mohm|24|//1|1000|output capacitor, maximum|ohm
en_high_V|6|1.1//|1|enabled
en_low_V|6|0//0.5|1|disabled''',
 figures=[eyes('dropout',7,'Figure 5-5 dropout voltage vs output current','25 C, VIN 1.5 V','0:0 0.2:8 0.4:16 0.6:25 0.8:33 1:41',('linear',0,1),('linear',0,200),uncertainty='read by eye from the figure, about 3 mV'),
  eyes('ground',9,'Figure 5-13 ground pin current vs output current','25 C, VIN 1.8 V, VOUT 1.5 V','0:950 0.2:1150 0.6:1480 1:1800',('linear',0,1),('linear',0,5000),uncertainty='read by eye from the figure, about 60 uA')],
 gaps=dict(line_regulation_mV_V='0.01 %/V typ (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.1 %/A typ (p. 6): in mV/A it depends on the output that is set',
  psrr_dB='no table row; Figure 5-21 (p. 10) draws two of its four curves in nearly the same colour'),
 parts=[dict(mpn=m,pkg=k,pins=p,rows=t,equations=dict(output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, R2 27 to 33 kohm; or 0.5 V plus the sum of the names of the setting pins that are grounded, with SNS at OUT and FB open',loc='p. 20 and p. 12',check='R1 169 kohm, R2 30.1 kohm: 0.5*(1 + 5.6146) = 3.31 V; 400 mV, 800 mV and 1.6 V pins grounded: 3.3 V (computed)')))
  for m,k,p,t in (('TPS7A7100RGWR','RGW20B','OUT SNS FB PG 50mV 100mV 200mV GND 400mV 800mV 1.6V NC SS EN IN IN IN GND OUT OUT GND','theta_ja_K_W|5|/35.7/|1|RGW\ntheta_jc_K_W|5|/33.6/|1|RGW, case top; 3.8 at the pad'),
   ('TPS7A7100RGTR','RGT','SNS FB PG 50mV 100mV 200mV GND 400mV 800mV 1.6V SS EN IN IN OUT OUT GND','theta_ja_K_W|5|/44.6/|1|RGT\ntheta_jc_K_W|5|/54.3/|1|RGT, case top; 3.8 at the pad'))])


fam(file='tl1963a',maker=TI,family='TL1963A',notes=TWOCHIPS,
 summary='1.5 A low-noise low-dropout regulator with enable and reverse current protection, {out}, 2.4-20 V input, 340 mV dropout at 1.5 A',
 rows='''vin_V|5|2.4//20|1|recommended operating conditions, new chip; VOUT plus dropout to 20 V for the legacy chip
vin_abs_max_V|5|-0.3//20.2|1|new chip; -20 to 20 V for the legacy chip
iout_max_A|5|0//1.5|1|recommended operating conditions
dropout@0.001|8|/0.0015/0.06|1000|25 C
dropout@0.1|8|/0.025/0.17|1000|25 C
dropout@0.5|8|/0.12/0.27|1000|25 C
dropout@1.5|8|/0.34/0.45|1000|25 C; 0.55 V max over TJ -40 to 125 C
current_limit_A|9|1.6//|1|output 10 % low, TJ -40 to 125 C, new chip; 2 A typ at 25 C
quiescent_uA|8|//1.2|1000|no load, TJ -40 to 125 C, new chip; 1 mA typ, 1.5 mA max for the legacy chip
ground@1.5|8|//1.25|1000|TJ -40 to 125 C, new chip; 80 mA typ for the legacy chip
shutdown_uA|8|//1.5|1|SHDN at 0 V, VIN 6 V, 25 C, new chip
psrr@120|8|53/60/|1|0.75 A, VIN 1.5 V above the output, new chip
noise_uV|8|/23/|1|rms, 10 Hz to 100 kHz, 1.5 A, output at the reference, new chip
tj_max_C|5|-40//125|1|recommended operating conditions
cout_min_uF|6|10//|1|recommended operating conditions
cout_esr_mohm|6|//3|1000|new chip; at least 10 mohm
en_high_V|8|/0.9/2|1|SHDN, off to on
en_low_V|8|0.25/0.75/|1|SHDN, on to off''',
 parts=[dict(mpn=f'TL1963A{n}{k}R',v=v,pkg='DCQ' if k=='DCQ' else ('TO-263-5 (KTT)',56,[*column(1,-5.3,1.7,5,3.4,1),['TAB',5.3,0,8.6,10.7]],''),tab='GND',notes=[DCQ6] if k=='DCQ' else [],
   pins='SHDN IN GND OUT {}'.format('SENSE' if v else 'ADJ')+(' GND' if k=='DCQ' else ''),
   rows=('theta_ja_K_W|6|/50.5/|1|DCQ\ntheta_jc_K_W|6|/31.1/|1|DCQ, case top' if k=='DCQ' else 'theta_ja_K_W|6|/32.9/|1|KTT\ntheta_jc_K_W|6|/37.6/|1|KTT, case top; 1.0 at the pad')
    +(f'\nvout_V|7|{r}|1|1 mA to 1.5 A, VIN from VOUT + 1 V to 20 V, TJ -40 to 125 C, new chip' if v else '\nreference_V|7|1.192/1.21/1.228|1|ADJ, 1 mA to 1.5 A, TJ -40 to 125 C, new chip\nvout_V|1|1.21//20|1|output range; the upper end is less the dropout|~')
    +'\nload_regulation_mV_A|7|%s|1/1.499|1 mA to 1.5 A at 25 C, new chip: %s mV over 1.499 A|mV'%(l,l.strip('/')),
   figures=([eyes('psrr',20,'Figure 5-34 ripple rejection vs frequency','3.3 V output, 500 mA, 10 uF, new chip','200:75 400:68 1000:59 3000:49.5 10000:45 30000:43 100000:39 400000:36 1000000:43 3000000:25 10000000:19',*HZ(10,1e7,100),uncertainty=BYEYE)] if n=='-33' else [])
    +[eyes('dropout',13,'Figure 5-2 dropout voltage vs output current','25 C, new chip','0:5 0.5:117 1:230 1.5:347',('linear',0,1.5),('linear',0,600),uncertainty='read by eye from the figure, about 5 mV')],
   doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 8 gives 60 dB typical at 120 Hz with 0.75 A, Figure 5-34 on p. 20 shows about 80 dB there with 0.5 A.',used='psrr_dB holds the table; the curve holds the figure from 200 Hz up')] if n=='-33' else [],
   gaps=dict(line_regulation_mV_V=f'{g} mV typ over the whole input range (p. 7)'),
   equations={} if v else dict(output_setting=dict(expr='V_OUT = 1.21 V*(1 + R2/R1) + I_ADJ*R2, R2 from OUT to ADJ, R1 from ADJ to ground, R1 below 4.17 kohm',loc='p. 32 equation 9',check='R1 4.0 kohm, R2 4.22 kohm: 1.21*2.055 + 3 uA*4.22 kohm = 2.50 V (computed), as in the example there')))
  for n,v,k,r,l,g in (('',None,'DCQ','','/2.5/','1.0'),('',None,'KTT','','/2.5/','1.0'),('-18',1.8,'DCQ','1.773/1.8/1.827','/3.5/','2.5'),('-33',3.3,'DCQ','3.25/3.3/3.35','/6.5/','2.5'),('-33',3.3,'KTT','3.25/3.3/3.35','/6.5/','2.5'))])


_v = [f for f in F if f['file']=='ncp551'][0]
fam(**{**_v,'family':'NCV551','summary':_v['summary'].replace('low-dropout regulator','low-dropout regulator for automotive use'),
 'parts':[dict(p,mpn=p['mpn'].replace('NCP','NCV'),rows=p['rows'].replace('TA -40 to 85 C','TA -40 to 125 C')) for p in _v['parts']]})
_v = [f for f in F if f['file']=='ncp114'][0]
fam(**{**_v,'pins':'OUT GND EN IN','tab':'GND','pkg':('UDFN-4 (1.0 x 1.0 mm, case 517CU)',18,None,'the footprint has four lands with a cut corner around a square pad turned by 45 degrees; rectangles do not describe it'),'body':'1.00 1.00 0.60',
 'rows':_v['rows'].replace('/28/45|1/.299|TSOP-5','/12/30|1/.299|UDFN4').replace('/236/|1|TSOP-5','/170/|1|UDFN4'),
 'figures':_v['figures'],
 'parts':[dict(mpn=f'NCP114AMX{k}TCG',v=v,rows=f'vout_V|3|{o}|1|TJ -40 to 85 C'+(f'\ndropout@0.3|3|{d}|1|UDFN4, output 100 mV low' if d else ''),notes=['With active output discharge.'],
    figures=[at('dropout',5,3,(300,200),(300.03,155.22),'VOUT 2.8 V, UDFN4, 25 C','Figure 12 dropout voltage vs. output current'),
      eyes('psrr',9,'Figure 25 power supply rejection ratio','2.8 V output, VIN 3.8 V, 150 mA, 1 uF','100:77 300:74 1000:73 3000:66 10000:55 30000:43 100000:32 200000:28 400000:30 1000000:45 2000000:41 4000000:35 10000000:32',*HZ(100,1e7,100),uncertainty=BYEYE)] if v==2.8 else [],
    gaps={**({} if d else dict(dropout_mV='the table has no row for this voltage; it gives 365 mV typ at 1.5 V, 245 at 1.85 V and 155 at 2.8 V (p. 3)',dropout_vs_current='the figures are of the 2.8 and 3.45 V versions')),**({} if v==2.8 else dict(dropout_vs_current='the figures are of the 2.8 and 3.45 V versions'))})
   for k,v,o,d in (('120',1.2,'±40mV',''),('150',1.5,'±40mV','/365/460'),('180',1.8,'±40mV',''),('250',2.5,'±2%',''),('280',2.8,'±2%','/155/230'),('330',3.3,'±2%','/135/200'))],'gaps':{}})
_v = [f for f in F if f['file']=='ncp186'][0]
fam(**{**_v,'parts':[dict(mpn='NCP186AMX120TAG',v=1.2,rows='dropout@1|3|/405/585|1|XDFN8, output 100 mV low')]})
_v = [f for f in F if f['file']=='tlv755p' and f['pkg']=='DBV5'][0]
fam(**{**_v,'pkg':'DRV','pins':'OUT NC GND EN NC IN',
 'rows':_v['rows'].replace('/0.060/|1000|0.1 to 500 mA, DBV','/0.044/|1000|0.1 to 500 mA, DRV').replace("/231.1/|1|DBV, JEDEC board; 100.8 on the maker's evaluation board",'/100.2/|1|DRV, JEDEC board').replace('/118.4/|1|DBV, case top','/108.5/|1|DRV, case top; 34.7 at the pad'),
 'parts':[dict(p,mpn=p['mpn'].replace('DBVR','DRVR')) for p in _v['parts']]})
_v = [f for f in F if f['file']=='tps7a05'][0]
fam(**{**_v,'summary':_v['summary'].replace(' with enable and output discharge',''),'pins':'GND OUT IN','pkg':('SOT-23-3 (DBZ0003A)',47,[['1',-1.05,-.95,1.3,.6],['2',-1.05,.95,1.3,.6],['3',1.05,0,1.3,.6]],'1.3 0.6 0.95 2.1'),'drawn':'2.80/3.04 1.2/1.4 1.12',
 'rows':'\n'.join(r for r in _v['rows'].split('\n') if not r.startswith('en_')).replace('/20/55|1/.1999|0.1 to 200 mA, DBV','/27/62|1/.1999|0.1 to 200 mA, DBZ').replace('/185.6/|1|DBV','/267.3/|1|DBZ').replace('/104.3/|1|DBV','/103.5/|1|DBZ'),
 'parts':[dict(mpn=f'TPS7A05{n}PDBZR',v=v,rows=f'vout_V|7|±3%|1|TJ -40 to 125 C\ndropout@0.2|8|//{d}|1|DBZ, output 5 % low, TJ -40 to 125 C') for n,v,d in (('18',1.8,'392'),('33',3.3,'245'))],
 'gaps':{**_v.get('gaps',{}),'dropout_vs_current':'the figures do not name the package, and the DBZ package has its own limits in the table'}})
fam(file='tlv741p',maker=TI,family='TLV741P',pins=SOT25,pkg='DBV5',
 summary='150 mA CMOS low-dropout regulator with enable, output discharge and foldback current limit, {out}, 1.4-5.5 V input, 50 uA quiescent current',
 rows='''vin_V|4|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN
vout_V|5|±1.5%|1|TJ -40 to 125 C; 1 % at 25 C from 1.8 V, 20 mV below
iout_max_A|4|0//150|0.001|recommended operating conditions
load_regulation_mV_A|5|/10/30|1/.15|0 to 150 mA|mV
quiescent_uA|5|/50/75|1|no load
shutdown_uA|5|/0.1/1|1|EN at most 0.4 V, 25 C
current_limit_A|6|180//|0.001|TJ -40 to 85 C
current_short_A|6|/40/|0.001|output at 0 V
psrr@100|5|/70/|1|2.8 V output, 30 mA
psrr@10000|5|/55/|1|2.8 V output, 30 mA
psrr@1000000|5|/55/|1|2.8 V output, 30 mA
noise_uV|5|/73/|1|rms, 100 Hz to 100 kHz, 1.8 V output, 10 mA
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/249/|1|DBV
theta_jc_K_W|4|/172.7/|1|DBV, case top
cout_min_uF|4|1//100|1|recommended operating conditions
en_high_V|6|0.9//|1|enabled
en_low_V|6|//0.4|1|disabled''',
 gaps=dict(cout_esr_mohm='the sheet names no limit',psrr_vs_frequency='Figures 9 and 10 (p. 8) are of the 1.8 V version'),
 parts=[dict(mpn=f'TLV741{n}PDBVR',v=v,rows=f'dropout@0.15|5|{d}|1|output 2 % low, TJ -40 to 125 C\nline_regulation_mV_V|5|/1/5|1/{5.5-max(v+.5,2):g}|VIN from VOUT + 0.5 V, at least 2 V, to 5.5 V|mV',
   figures={1.8:[at('dropout',7,3,(150,500),(149.59,357.8),'VOUT 1.8 V, 25 C','Figure 4 dropout voltage vs. output current'),at('ground',8,0,(160,80),(149.98,70.938),'VOUT 1.8 V, 25 C','Figure 7 ground pin current vs. output current'),
      eyes('psrr',8,'Figure 9 power-supply rejection ratio','1.8 V output, 30 mA, 1 uF','100:78 300:72 1000:62 3000:52 10000:45 30000:36 100000:27 300000:36 1000000:55 1700000:65 4000000:53 10000000:46',*HZ(10,1e7,100),uncertainty=BYEYE)],
     3.3:[at('dropout',7,4,(150,400),(149.59,233.12),'VOUT 3.3 V, 25 C','Figure 5 dropout voltage vs. output current')]}.get(v,[]),
   gaps={**({} if v in (1.8,3.3) else dict(dropout_vs_current='Figures 4 and 5 are of the 1.8 and 3.3 V versions')),**({} if v==1.8 else dict(ground_current_vs_current='Figure 7 is of the 1.8 V version'))})
  for n,v,d in (('12',1.2,'/600/1020'),('18',1.8,'/350/695'),('25',2.5,'/246/565'),('28',2.8,'/246/565'),('33',3.3,'/230/540'))])


fam(file='C723793',maker='Heermicr',family='HE9073',rev='Ver1.3',pins='GND VOUT VIN',drawn='2.82/3.02 1.50/1.70 1.05/1.25',
 summary='500 mA low-dropout regulator, {out}, 2-7 V input, 0.3 uA quiescent current',
 rows='''vin_V|4|2.0//7.0|1|recommended operating conditions
vin_abs_max_V|4|-0.3//9.0|1|VIN
vout_V|5|±1.0%|1|1 mA, VIN = VOUT + 1 V, 25 C
iout_max_A|5|/500/|0.001|a typical value, input 0.5 V above the output
dropout@0.1|5|/100/120|1|VOUT 3.3 V, output 2 % low
dropout@0.2|5|/200/250|1|VOUT 3.3 V, output 2 % low
load_regulation_mV_A|5|/20/30|1/.299|1 to 300 mA|mV
line_regulation_mV_V|5|/0.1/0.15|10*V|1 mA, VIN from VOUT + 0.5 V to 7 V|%/V
current_limit_A|5|/550/|0.001|VIN 5 V
current_short_A|5|/90/|0.001|1 ohm load
quiescent_uA|5|/0.3/0.7|1|no load
shutdown_uA|5|//0.1|1|disabled
psrr@1000|5|/70/|1|100 mA
psrr@10000|5|/65/|1|100 mA
noise_uV|5|/100/|1|rms, 10 Hz to 100 kHz, 1 uF
tsd_C|5|/160/|1|
tj_max_C|4|-40//125|1|recommended operating junction temperature
cout_min_uF|8|10//|1|the sheet asks for at least this; its circuit on p. 1 shows 4.7 uF or more''',
 figures=[eyes('dropout',6,'5 Dropout Voltage vs Load Current','25 C; the voltage of the part is not given','0.01:20 0.05:60 0.1:120 0.15:180 0.2:240 0.25:300 0.3:370 0.35:455 0.4:540 0.45:645 0.5:770',('linear',0,.6),('linear',0,900),uncertainty='read by eye from the figure, about 10 mV'),
  eyes('psrr',6,'6 PSRR','VIN 5 V; output and load are not given','100:71 1000:70 5000:68 10000:65 100000:48 300000:38 500000:40',*HZ(100,1e6,80),uncertainty=BYEYE)],
 gaps=dict(cout_esr_mohm='the sheet states no limit; it calls the output stable with low-ESR capacitors (p. 8)',ground_current_vs_current='the sheet gives the current without load only'),
 parts=[dict(mpn=f'HE9073A{k}{p}',v=v,pkg=(n,pg,None,'the sheet has no land pattern'),rows=f'theta_ja_K_W|4|/{th}/|1|{n}, JESD51-7'+(e if p=='M5R' else ''),**({'pins':'VIN GND CE NC VOUT'} if p=='M5R' else {}))
  for p,n,pg,th,e,ks in (('MR','SOT-23-3',10,250,'',(('18',1.8),('28',2.8),('30',3.0),('33',3.3),('50',5.0))),
   ('M5R','SOT-23-5',9,220,'\nen_high_V|5|1.2//|1|enabled, VIN 5 V\nen_low_V|5|//0.4|1|disabled, VIN 5 V',(('18',1.8),('30',3.0),('33',3.3)))) for k,v in ks])

fam(file='C604041',maker='onsemi',family='NCV8163',rev='September, 2022',pins=SOT25,pkg=(TSOP5[0],15,TSOP5[2],TSOP5[3]),drawn='3.000 1.500 1.000',
 summary='250 mA automotive low-noise low-dropout regulator with enable and output discharge, {out}, 2.2-5.5 V input, 92 dB ripple rejection at 1 kHz',
 rows='''vin_V|3|2.2//5.5|1|operating input voltage
vin_abs_max_V|2|-0.3//6|1|VIN
iout_max_A|3|//250|0.001|range of the output accuracy and load regulation
line_regulation_mV_V|3|/0.02/|10*V|VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|3|/0.008/0.015|10000*V|TSOP-5, 1 to 250 mA|%/mA
current_limit_A|3|250/700/|0.001|output at 90 %
current_short_A|3|/690/|0.001|output at ground
quiescent_uA|3|/12/20|1|no load
psrr@100|3|/91/|1|20 mA
psrr@1000|3|/92/|1|20 mA
psrr@10000|3|/85/|1|20 mA
psrr@100000|3|/60/|1|20 mA
noise_uV|3|/6.5/|1|rms, 10 Hz to 100 kHz, 250 mA; 8.0 at 1 mA
tj_max_C|2|-40//+125|1|recommended operating junction temperature
theta_ja_K_W|3|/218/|1|TSOP-5, JESD51-7 board
cout_min_uF|12|0.7//|1|effective; 1 uF is recommended
cout_esr_mohm|12|//2|1000|no minimum is required|ohm
en_high_V|3|1.2//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 figures=[at('esr_max',7,5,(299.98,99.96),(249.97,2.1026),'COUT 1 uF; no minimum is required','Fig. 26 maximum COUT ESR vs. load current')],
 notes=['The typical load regulation of the TSOP-5 row, 0.008 %/mA, is 2 % at full load, as much as the whole tolerance.'],
 parts=[dict(mpn=f'NCV8163ASN{n}T1G',v=v,rows=f'vout_V|3|{t}|1|0 to 250 mA, VIN from VOUT + 1 V to 5.5 V, TJ -40 to 125 C'+(f'\ndropout@0.25|3|{d}|1|TSOP-5, output 100 mV low' if d else ''),
   figures=([at('ground',5,g[0],(250.01,1499.9),(250.3,g[1]),f'VOUT {v} V, 25 C',f'Fig. {g[2]} ground current vs. load current')] if g else []),
   gaps=dict(dropout_vs_current='the dropout figures are of the XDFN4 package, whose dropout is lower; the table gives one load current',**({} if g else {'ground_current_vs_current':'the figures show 1.8, 3.3 and 5.0 V parts only (p. 5)'}),**({} if d else {'dropout_mV':'the table gives no row for this output'})))
  for n,v,t,d,g in (('180',1.8,'±2%','/205/280',(2,980.68,11)),('280',2.8,'±2%','/120/190',None),('300',3.0,'±2%','/115/185',None),('330',3.3,'±2%','/105/175',(3,996.58,12)),('500',5.0,'±2%','',(4,1017.6,13)))])

fam(file='C2969807',maker='STMicroelectronics',family='LDK130',rev='DocID024210 Rev 8',pins='IN GND EN BYP OUT',pkg=('SOT23-5L',18,dual(5,2.3,.95,1.2,.6,left=3),''),body='2.95 1.60 0.90/1.45',
 summary='300 mA low-dropout regulator with enable and noise bypass pin, {out}, 1.9-5.5 V input, 30 uA quiescent current',
 rows='''vin_V|9|1.9//5.5|1|operating input voltage
vin_abs_max_V|8|//7|1|DC input voltage
vout_V|9|±2.0%|1|1 mA, TJ 25 C; 3 % over -40 to 125 C
iout_max_A|1|//300|0.001|guaranteed output current
line_regulation_mV_V|9|/0.05/|10*V|1 mA, VIN from VOUT + 1 V to 5.5 V|%/V
load_regulation_mV_A|9|/0.006/|10000*V|1 to 300 mA|%/mA
dropout@0.1|9|/100/|1|VOUT 2.5 V, output 100 mV low
dropout@0.3|9|/200/400|1|VOUT 2.5 V, output 100 mV low, limit over -40 to 125 C
psrr@1000|9|/55/|1|10 mA, 120 Hz to 10 kHz, VIN = VOUT + 0.5 V
quiescent_uA|9|/30/60|1|no load
ground@0.3|9|/70/120|1|-40 to 125 C
shutdown_uA|9|//1|1|disabled
current_short_A|9|/450/|0.001|output shorted
tsd_C|9|/160/|1|
tj_max_C|8|//125|1|operating junction temperature, from -40 C
theta_ja_K_W|8|/160/|1|SOT23-5L
theta_jc_K_W|8|/68/|1|SOT23-5L
cout_min_uF|9|1//|1|output capacitor
cout_max_uF|9|//22|1|output capacitor
cout_esr_mohm|14|0//10|1000|Figure 24 stability region of the fixed parts, 1 to 22 uF|ohm
en_high_V|9|1.2//|1|enabled, -40 to 125 C
en_low_V|9|//0.4|1|disabled, -40 to 125 C''',
 figures=[eyes('psrr',13,'Figure 20 SVR vs. frequency (VO = 2.5 V)','VOUT 2.5 V, VIN 3 V, 10 mA, 10 nF at BYP','100:59 1000:58.5 10000:57.5 20000:55 30000:52.5 100000:51',*HZ(100,1e5,80),uncertainty=BYEYE)],
 notes=['Without a capacitor at BYP Figure 20 shows less rejection: about 57 dB at 100 Hz, 49 dB at 1 kHz, 34 dB at 10 kHz and 31 dB at 100 kHz.','The stability region of Figure 24 reaches from 0 to 10 ohm of output capacitor ESR over 1 to 22 uF.','The noise is given per volt of output: 51 uVrms/V, 10 Hz to 100 kHz, 10 mA, VOUT 2.5 V, 10 nF at BYP (p. 9).'],
 parts=[dict(mpn=f'LDK130M{k}',v=v,**({'notes':['Automotive grade, AEC-Q100 grade 1.']} if k[-1]=='Y' else {})) for k,v in (('08R',.8),('10R',1.0),('12R',1.2),('15R',1.5),('18R',1.8),('25R',2.5),('33R',3.3),('28RY',2.8),('33RY',3.3))])

fam(file='C2835815',silent=True,maker='Nanjing Micro One Electronics',family='ME6208',rev='V08',pins='VSS VOUT VIN',pkg=('SOT-23-3',8,None,'the sheet has no land pattern'),drawn='2.80/3.10 1.50/1.80 1.05/1.45',
 summary='150 mA high-input-voltage CMOS low-dropout regulator, {out}, up to 18 V input, 3 uA quiescent current',
 rows='''ambient_max_C|4|//85|1|operating ambient temperature, from -45 C
vin_V|4|//18|1|input voltage; the absolute maximum is the same number
vin_abs_max_V|4|//18|1|input voltage
iout_max_A|4|150//|0.001|VIN = VOUT + 2 V; at least this much
dropout@0.05|4|/250/|1|output 2 % low, 25 C
dropout@0.1|4|/500/|1|output 2 % low, 25 C
dropout@0.2|4|/1000/|1|output 2 % low, 25 C
load_regulation_mV_A|4|/10/|1/.099|1 to 100 mA|mV
line_regulation_mV_V|4|/0.05/|10*V|10 mA, VIN from VOUT + 2 V to 18 V|%/V
quiescent_uA|4|/3/5|1|VIN = VOUT + 2 V''',
 gaps=dict(cout_min_uF='the sheet states no minimum; its circuit and tests use 10 uF (p. 1)',cout_esr_mohm='the sheet states no limit; it says that a ceramic capacitor can be used (p. 1)',current_limit_A='the sheet gives no current limit, and none into a short',psrr_dB='the sheet gives no ripple rejection',ground_current_vs_current='the sheet gives the current without load only'),
 parts=[dict(mpn=f'ME6208A{k}G',v=v,rows=f'vout_V|4|{lo}x,{hi}x|1|10 mA, VIN = VOUT + 2 V, 25 C\ntheta_ja_K_W|4|/{th}/|1|{n}',
   figures=[at('dropout',6,1,(200.001,1199.49),(199.73,1044),'VOUT 5.0 V, 25 C','(3) output current vs. dropout voltage')],**e)
  for k,v,lo,hi,th,n,e in [(f'{x}M3',y,a,b,230,'SOT23-3',{}) for x,y,a,b in (('30',3.0,'0.99','1.01'),('33',3.3,'0.99','1.01'),('36',3.6,'0.98','1.02'),('44',4.4,'0.98','1.02'),('50',5.0,'0.99','1.01'))]+
   [(f'{x}P',y,a,b,100,'SOT89-3',dict(pkg=('SOT-89-3',9,None,'the sheet has no land pattern'),pins='VSS VIN VOUT',tab='VIN',drawn='4.40/4.60 2.30/2.60 1.40/1.60')) for x,y,a,b in (('30',3.0,'0.99','1.01'),('40',4.0,'0.98','1.02'))]])

fam(file='C193687',maker='SGMICRO',family='SGM2007',rev='REV. B',pins='IN GND EN BP OUT',pkg=('SOT-23-5',10,None,'the sheet has no land pattern'),drawn='2.82/3.02 1.50/1.70 1.05/1.25',
 summary='300 mA low-noise CMOS low-dropout regulator with enable and noise bypass pin, {out}, 2.5-5.5 V input, 77 uA quiescent current',
 rows='''vin_V|3|2.5//5.5|1|operating input voltage
vin_abs_max_V|2|//6|1|IN to GND|~
vout_V|3|-3%,+3%|1|1 to 300 mA, VIN from VOUT + 0.5 V to 5.5 V, 25 C
iout_max_A|3|300//|0.001|maximum output current; at least this much
current_limit_A|3|310/750/|0.001|
line_regulation_mV_V|3|/0.03/0.15|10*V|1 mA, VIN from VOUT + 0.5 V (2.5 V at least) to 5.5 V|%/V
load_regulation_mV_A|3|/0.0008/0.002|10000*V|0.1 to 300 mA|%/mA
quiescent_uA|3|/77/145|1|no load
ground@0.3|3|/200/|1|
shutdown_uA|3|/0.01/1|1|disabled, 25 C
noise_uV|3|/30/|1|rms, 10 Hz to 100 kHz, 10 nF at BP, 10 uF at the output
psrr@100|3|/78/|1|50 mA, 0.1 uF at BP, 1 uF at the output
psrr@1000|3|/73/|1|50 mA, 0.1 uF at BP, 1 uF at the output
tj_abs_max_C|2|//150|1|absolute maximum|~
tsd_C|3|/160/|1|
theta_ja_K_W|2|/250/|1|SOT23-5|~
en_high_V|3|2.0//|1|enabled
en_low_V|3|//0.4|1|disabled''',
 figures=[eyes('psrr',8,'Power-Supply Rejection Ratio vs. Frequency','50 mA, VIN = VOUT + 1 V, 0.1 uF at BP, 1 uF at the output','10:79 100:75.5 1000:73 10000:60 50000:47 100000:41 200000:37 400000:42 1000000:53',*HZ(10,1e6),uncertainty=BYEYE)],
 gaps=dict(cout_min_uF='the sheet states no minimum; its circuit and tests use 1 uF (p. 4)',cout_esr_mohm='the sheet states no limit'),
 parts=[dict(mpn=f'SGM2007-{v:.1f}XN5/TR',v=v,rows='dropout@0.3|3|/300/380|1|output 100 mV low' if v>=2.5 else '',
   figures=([eyes('ground',5,'Ground Pin Current vs. Load Current',f'VOUT {v} V, 25 C',g,('linear',0,.3),('linear',70,200),uncertainty='read by eye from the figure, about 2 uA'),
     eyes('dropout',6,'Dropout Voltage vs. Load Current',f'VOUT {v} V, 25 C',d,('linear',0,.3),('linear',0,440 if v==2.8 else 360),uncertainty='read by eye from the figure, about 5 mV')] if g else []),
   gaps={} if g else {**({'dropout_mV':'the sheet gives dropout for outputs of 2.5 V and more only'} if v<2.5 else {}),'dropout_vs_current':'the figures show the 2.8 and 3.3 V parts only (p. 6)','ground_current_vs_current':'the figure shows the 2.8 and 3.3 V parts only (p. 5)'})
  for v,g,d in ((1.8,'',''),(2.5,'',''),(3.0,'',''),(2.8,'0:79 0.1:124 0.15:145 0.2:161 0.3:189','0:0 0.15:157 0.3:315'),(3.3,'0:82 0.1:129 0.15:150 0.2:167 0.3:193','0:0 0.15:148 0.3:295'))])

S25D = ('SOT-23-5 (SOT25)',17,dual(5,2.4,.95,.8,.55,left=3),'3.20 1.60 0.55 0.80 2.40 0.95')
fam(file='C5944186',maker='Diodes Incorporated',family='AP7375',rev='DS44490 Rev. 7 - 2',
 summary='300 mA high-input-voltage CMOS low-dropout regulator, {out}, 3-45 V input, 2.1 uA quiescent current',
 rows='''vin_V|4|3.0//45|1|recommended operating conditions
vin_abs_max_V|3|-0.3//55|1|VIN
vout_V|4|98%,102%|1|10 mA, VIN 12 V, 25 C
iout_max_A|4|300/350/|0.001|output current
dropout@0.01|4|/35/50|1|output 0.1 V low, 25 C
dropout@0.1|4|/350/360|1|output 0.1 V low, 25 C
load_regulation_mV_A|4|/0.02/0.025|10000*V|1 to 100 mA, VIN 12 V|%/mA
line_regulation_mV_V|4|/0.01/0.02|10*V|1 mA, VIN from VOUT + 0.5 V to 45 V|%/V
quiescent_uA|4|/2.1/5|1|no load, VIN 12 V
current_limit_A|4|/500/|0.001|
psrr@1000|4|/85/|1|10 mA, VIN 12 V, VOUT 3.3 V
tsd_C|4|/150/|1|
tj_max_C|4|-40//125|1|recommended operating conditions
cout_min_uF|4|1/10/|1|recommended operating conditions; 10 uF is typical''',
 gaps=dict(cout_esr_mohm='the sheet states no limit; its table uses a ceramic capacitor',ground_current_vs_current='the sheet gives the current without load only'),
 parts=[dict(mpn=f'AP7375-{n}{c}',v=v,pins=pins,pkg=pk,drawn=b,rows=r,
   figures=([eyes('dropout',6,'Dropout Voltage vs. Output Current',f'VOUT {v} V, 25 C',fg[0],('linear',0,.3),('linear',0,2000),uncertainty='read by eye from the figure, about 20 mV'),
    eyes('psrr',7,'Ripple Rejection vs. Frequency',f'VOUT {v} V, VIN 12 V, 0.5 V of ripple, 10 mA',fg[1],*HZ(100,1e6),uncertainty=BYEYE)] if (fg:=G75.get(v)) else []),**({} if v in G75 else {'gaps':dict(dropout_vs_current='the figures show the 3.3 and 5.0 V parts only (p. 6)')}))
  for G75 in [{3.3:('0:20 0.05:150 0.1:310 0.15:470 0.2:660 0.25:880 0.3:1100','100:77 1000:82 2000:91 5000:74 10000:62 15000:57 40000:61 100000:64 200000:68 400000:82 550000:92 700000:82 1000000:66'),
    5.0:('0:20 0.05:140 0.1:280 0.15:430 0.2:600 0.25:790 0.3:990','100:77 1000:80 2000:93 5000:75 10000:63 20000:56 50000:60 100000:62 200000:65 400000:80 600000:90 1000000:74')}]
  for c,pins,pk,b,r,ks in (('SA-7','VIN VOUT GND',('SOT-23',16,[['1',-1.0,-.95,.9,.8],['2',-1.0,.95,.9,.8],['3',1.0,0,.9,.8]],'2.0 0.8 1.35 0.9 2.9'),'2.80/3.00 1.20/1.40 0.890/1.00','theta_ja_K_W|3|/164/|1|SOT23\ntheta_jc_K_W|4|/85/|1|SOT23',(('18',1.8),('30',3.0),('33',3.3),('50',5.0))),
   ('W5-7','VIN GND EN NC VOUT',S25D,'2.90/3.10 1.50/1.70 1.00/1.40','theta_ja_K_W|3|/153/|1|SOT25\ntheta_jc_K_W|4|/54/|1|SOT25\nen_high_V|4|1//|1|enabled\nen_low_V|4|//0.4|1|disabled',(('18',1.8),('30',3.0),('33',3.3),('50',5.0)))) for n,v in ks])

fam(file='C151007',pad='exposed pad',maker='Diodes Incorporated',family='AP7361C',rev='DS37274',
 summary='1 A CMOS low-dropout regulator with enable and output discharge, {out}, 2.2-6 V input, 60 uA quiescent current',
 rows='''vin_V|4|2.2//6.0|1|recommended operating conditions
vin_abs_max_V|4|//6.5|1|input voltage
iout_max_A|5|1.0//|1|VIN = VOUT + 1 V
quiescent_uA|5|/60/80|1|no load
shutdown_uA|5|/0.05/1|1|disabled
current_limit_A|5|1.1/1.5/|1|VIN = VOUT + 1 V
current_short_A|5|/400/|0.001|output below 15 %
psrr@1000|5|/75/|1|100 mA
psrr@10000|5|/55/|1|100 mA
tsd_C|5|/150/|1|
tj_max_C|4|-40//150|1|operating junction temperature, in the absolute maximum table
cout_min_uF|2|2.2//|1|ceramic
en_high_V|5|1.0//|1|enabled
en_low_V|5|//0.3|1|disabled''',
 parts=[dict(mpn=f'AP7361C-{n}{c}',v=v,pins=pins,pkg=pk,printed='AP7361C-XX'+c,rows=th+(f'''
vout_V|5|{'0.99x,1.01x' if v>=1.5 else '±0.015V'}|1|100 mA, 25 C
line_regulation_mV_V|5|/0.01/0.1|10*V|VIN from VOUT + 1 V to 5.5 V, 100 mA, 25 C|%/V
load_regulation_mV_A|5|//{1.5 if v<=1.2 else 1.0}|10*V/.999|1 mA to 1 A|%
dropout@0.3|5|{a}|1|output 2 % low
dropout@1|5|{b}|1|output 2 % low''' if v else '''
reference_V|5|0.792/0.8/0.808|1|ADJ, 10 mA, 25 C
vout_V|4|0.8//5.0|1|recommended operating conditions'''),
   figures=[dict(kind='esr_max',page=12,points=[(0,10.),(1.,10.)],cond='-40 to 85 C; the stable region starts at 0 ohm',title='ESR vs. output current')]
    +([eyes('psrr',10,'PSRR vs Frequency',f'VOUT {v} V, 100 mA, VIN {vi} V, 0.5 V of ripple, 4.7 uF, 25 C',ps,*HZ(10,1e6),uncertainty=BYEYE)] if ps else [])
    +([eyes('dropout',8,'Dropout Voltage vs Output Current','VOUT 3.3 V, 25 C','0:0 0.2:65 0.4:130 0.6:197 0.8:264 1:330',('linear',0,1),('linear',0,500),uncertainty='read by eye from the figure, about 10 mV')] if v==3.3 else []),**e,
   **({} if v else dict(gaps=dict(line_regulation_mV_V='0.01 %/V typical and 0.1 % maximum at 100 mA (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='1 % maximum from 1 mA to 1 A above 1.2 V (p. 5): in mV/A it depends on the output that is set',dropout_mV='it depends on the output that is set: 500 mV typical at 0.3 A for 1.2 V, 90 mV for 3.3 V (p. 5)',dropout_at_A='see dropout_mV'),
     equations=dict(output_setting=dict(expr='V_OUT = V_REF*(1 + R1/R2), R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 0.8 V, R2 below 80 kohm',loc='p. 11 adjustable operation',check='R1 40 kohm, R2 40 kohm: 1.6 V (computed)')))))
  for c,pk,th,e,adj,ks in (('FGE-7',('DFN-8 (U-DFN3030-8 Type E)',20,dual(8,2.75,.65,.65,.30,pad=(1.60,2.35)),'0.65 2.35 0.30 1.60 2.75'),'theta_ja_K_W|6|/70/|1|U-DFN3030-8, 2 x 2 inch board',dict(drawn='2.95/3.05 2.95/3.05 0.57/0.63'),'OUT NC {} GND EN NC NC IN EP',('','12','15','18','25','28','33')),
   ('Y5-13',('SOT-89-5',20,None,'the middle land of the drawing is not a rectangle'),'theta_ja_K_W|6|/150/|1|SOT89-5, 1 x 1 inch board',dict(tab='GND',drawn='4.40/4.60 2.40/2.60 1.40/1.60'),'EN GND {} IN OUT',('','18','33')))
  for n in ks for v,a,b,vi,ps in [{'':(None,'','',0,''),'12':(1.2,'/500/540','/710/',2.5,'10:73.5 100:79.5 500:86 1000:81 3000:70 10000:56.5 30000:45 100000:34 200000:19 1000000:40'),'15':(1.5,'/200/250','/570/',0,''),
    '18':(1.8,'/200/250','/570/',2.8,'10:70 100:74.5 500:79.5 1000:79 3000:68 10000:55 30000:45 100000:34 200000:21 1000000:32'),'25':(2.5,'/200/250','/440/',3.5,'10:67 100:71 700:81 1000:81.5 3000:70 10000:56 30000:46 100000:34.5 230000:20 1000000:39'),
    '28':(2.8,'/90/140','/340/',0,''),'33':(3.3,'/90/140','/340/',4.3,'10:63.5 100:67 1000:72.5 2000:72 5000:61 10000:55 30000:45.5 100000:34 230000:20 1000000:40')}[n]]
  for pins in [adj.format('NC' if v else 'ADJ')]])

fam(file='C6036440',maker='Torex Semiconductor',family='XC6901',rev='ETR03043-007',polarity='N',notes=NEG,pins='GND -VIN CE NC -VOUT',pkg=('SOT-25 (SOT-23-5)',23,dual(5,2.4,.95,1.0,.7,left=3),''),drawn='2.90 1.60 1.30',
 summary='200 mA negative CMOS low-dropout regulator with positive enable and output discharge, {out}, 2.4-14.5 V input, 100 uA quiescent current',
 rows='''vin_V|6|2.4//14.5|1|with the enable at 1.5 V; the limit is 16 V less the enable voltage, 12.4 V at 3.6 V
vin_abs_max_V|4|//18|1|less the voltage at CE
iout_max_A|6|200//|0.001|input 2 V beyond the output, or 4.4 V
load_regulation_mV_A|6|/20/60|1/.099|1 to 100 mA|mV
line_regulation_mV_V|6|/0.01/0.20|10*V|20 mA, input to 14.5 V|%/V
quiescent_uA|6|/100/200|1|no load, input 14.5 V
shutdown_uA|6|/0.01/0.1|1|disabled, input 14.5 V
psrr@1000|6|/45/|1|20 mA, 0.5 V of ripple
current_limit_A|6|210/300/|0.001|input 2 V beyond the output, or 4.4 V
current_short_A|6|/80/|0.001|output at ground
tsd_C|6|/150/|1|
tj_max_C|24|//125|1|the power dissipation figure is drawn to this junction temperature
theta_ja_K_W|24|/166.67/|1|SOT-25, 40 x 40 mm board with half of it copper
cout_min_uF|11|1.0//100|1|recommended range for all conditions
en_high_V|6|1.2//3.6|1|enabled; a positive voltage
en_low_V|6|//0.4|1|disabled''',
 gaps=dict(cout_esr_mohm='the sheet states no limit; it calls the output stable with low-ESR capacitors (p. 11)',ground_current_vs_current='the sheet gives the current without load only'),
 parts=[dict(mpn=f'XC6901D{k}MR-G',v=v,rows=f"vout_V|6|{'0.985x,1.015x' if v>2 else '±0.030V'}|1|20 mA, 25 C\ndropout@0.02|{p}|{d}|1|output 2 % low",
   figures=([at('dropout',15,fg[0],fg[1],fg[2],f'VOUT {v} V, 25 C','(3) dropout voltage vs. output current'),
    eyes('psrr',fg[3],'(13) Ripple Rejection Rate',f'VOUT {v} V, 20 mA, input 1 V beyond the output, 0.5 V of ripple',fg[4],*HZ(10,1e5,fg[5]),uncertainty=BYEYE)] if fg else []),
   **({} if fg else {'gaps':dict(dropout_vs_current='the figures show the 3.3, 5.0 and 12.0 V parts only (p. 15)')}))
  for k,v,p,d,fg in (('121',1.2,7,'/500/1200',None),('251',2.5,7,'/129/174',None),('301',3.0,7,'/110/151',None),
   ('331',3.3,7,'/102/142',(0,(199.966,1998.79),(199.97,1000.4),20,'10:52 100:52 300:49 1000:43 3000:34 10000:28.5 30000:27 100000:31',70)),
   ('501',5.0,7,'/78/114',(1,(199.822,1998.64),(199.82,683.5),20,'10:63.5 100:61 300:52 1000:43 3000:34 10000:28 40000:25 100000:27',70)),
   ('C01',12.0,8,'/50/87',(2,(199.7985,2000.22),(199.8,392.75),21,'10:55 100:54 300:50 1000:41 3000:31 10000:27 100000:28',60)))])

fam(file='tps7a24',maker=TI,family='TPS7A24',pins='IN GND EN NC OUT',pkg='DBV5',
 summary='200 mA CMOS low-dropout regulator with enable, {out}, 2.4-18 V input, 2 uA quiescent current',
 rows='''vin_V|5|2.4//18|1|recommended operating conditions
vin_abs_max_V|4|//20|1|VIN
iout_max_A|5|0//200|0.001|recommended operating conditions
dropout@0.1|6|/110/160|1|TJ -40 to 125 C, output 3 % low
dropout@0.2|6|/160/250|1|TJ -40 to 125 C, output 3 % low
current_limit_A|6|250/410/620|0.001|output at 90 %
ground@0|6|/2/4.5|1|TJ -40 to 125 C
ground@0.001|6|/15/|1|TJ 25 C
shutdown_uA|6|/325/650|0.001|disabled, VIN 2.4 V|nA
psrr@10|6|/75/|1|1 mA
psrr@100|6|/70/|1|1 mA
psrr@1000|6|/62/|1|1 mA
noise_uV|6|/300/|1|rms, 10 Hz to 100 kHz, VOUT 1.24 V
tsd_C|6|/165/|1|
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/167.8/|1|DBV
theta_jc_K_W|5|/86.7/|1|DBV, case top
cout_min_uF|5|1/2.2/100|1|recommended operating conditions; assumed to derate by half
en_high_V|6|0.9//|1|enabled
en_low_V|6|//0.4|1|disabled''',
 figures=[at('ground',8,4,(.2,239.9936),(.19943,103.05),'VOUT 1.24 V, 25 C','Fig. 6-12 ground current vs. output current',scale=(1,1)),
  eyes('dropout',7,'Figure 6-6 dropout voltage vs. output current','VIN 2.4 V, 25 C','0:0 0.01:28 0.02:38 0.05:62 0.1:90 0.15:115 0.2:138',('linear',0,.2),('linear',0,240),uncertainty='read by eye from the figure, about 4 mV')],
 gaps=dict(cout_esr_mohm='the sheet states no limit; it asks for low-ESR capacitors (p. 14)'),
 parts=[dict(mpn='TPS7A2401DBVR',pins='IN GND EN FB OUT',rows='''reference_V|6|1.22/1.24/1.26|1|FB, TJ -40 to 125 C
vout_V|5|1.24//|1|the upper end is the input less the dropout''',
  gaps=dict(line_regulation_mV_V='0.25 % max from VOUT + 0.5 V to 18 V (p. 6): in mV/V it depends on the output that is set',load_regulation_mV_A='0.5 % max from 1 to 200 mA (p. 6): in mV/A it depends on the output that is set'),
  equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 1.24 V, R1 + R2 at most V_OUT/(100*I_FB)',loc='p. 14 eq. 2 and 3',check='R1/R2 1.66 (p. 18): 1.24*(1 + 1.66) = 3.30 V')))]
 +[dict(mpn=f'TPS7A24{n}DBVR',v=v,rows='''vout_V|6|±1.25%|1|TJ -40 to 125 C
line_regulation_mV_V|6|//0.25|10*V/(17.5-V)|1 mA, VIN from VOUT + 0.5 V to 18 V|%
load_regulation_mV_A|6|//0.5|10*V/.199|1 to 200 mA|%''') for n,v in (('18',1.8),('25',2.5),('30',3.0),('33',3.3),('50',5.0))])

_t7 = lambda file,drop=(),**k:fam(**{**{a:b for a,b in next(f for f in F if f.get('file')==file).items() if a not in drop},**k})
_t7('lp5907',parts=[dict(mpn=f'LP5907MFX-{v}/NOPB',v=float(v),rows='vin_abs_max_V|4|-0.3//6|1|input voltage\ntj_abs_max_C|4|//150|1|absolute maximum') for v in ('2.8','3.0')])
_t7('lp5907',rows='\n'.join(l for l in next(f for f in F if f.get('file')=='lp5907')['rows'].replace('vout_V|5|±2%','vout_V|5|±3%').split('\n') if not l.startswith('dropout@'))+'\nvin_abs_max_V|4|-0.3//6|1|input voltage\ntj_abs_max_C|4|//150|1|absolute maximum',
 figures=[f for f in next(f for f in F if f.get('file')=='lp5907')['figures'] if f['kind']!='dropout'],
 gaps=dict(dropout_mV='the minimum input of 2.2 V, not the dropout, sets the lowest input of a 1.2 V output'),
 parts=[dict(mpn='LP5907MFX-1.2/NOPB',v=1.2)])
_t7('tlv702',summary='300 mA CMOS low-dropout regulator with enable and output discharge, {out}, 2-5.5 V input, 35 uA quiescent current',parts=[dict(mpn='TLV70233PDBVR',v=3.3)])
_t7('tlv733p',rows=_r.format(s=170,w='3.3 V'),parts=[dict(mpn='TLV73328PDBVR',v=2.8,rows='dropout@0.3|6|//290|1|output 2 % low, TJ -40 to 125 C, output voltage band of the table')])
_t7('tlv733p',rows=_r.format(s=150,w='1.0 V'),parts=[dict(mpn='TLV73311PDBVR',v=1.1,rows='dropout@0.3|6|//460|1|output 2 % low, TJ -40 to 85 C; the table has no row to 125 C for 1.1 V')])
_t7('tps7a20',drop=('model_notes',),pins='OUT GND EN IN',tab='GND',drawn='1.0 1.0 0.4',
 pkg=('X2SON-4 (DQN0004A)',60,None,'the land pattern (p. 61) has four lands with a cut corner around a square pad turned by 45 degrees; rectangles do not describe it'),
 rows=next(f for f in F if f.get('file')=='tps7a20')['rows'].replace('/19/|1/.299|1 to 300 mA, DBV','/13/|1/.299|1 to 300 mA, DQN').replace('/187.1/|1|DBV','/166.1/|1|DQN').replace('/85.5/|1|DBV, case top','/103.6/|1|DQN, case top; 98.8 at the pad').replace('|for outputs of 1.5 V and more the table has this row for the DQN package only',''),
 parts=[dict(mpn=f'TPS7A20{n}PDQNR',v=v,rows=f"vout_V|6|{o}|1|1 to 300 mA, TJ -40 to 125 C, DQN\ndropout@0.3|6|//{d}|1|DQN, output 5 % low, TJ -40 to 125 C")
  for n,v,o,d in (('185',1.85,'±1.5%',200),('33',3.3,'±1.5%',140))])
_t7('ncp115',pins=XDFN4PINS,pkg=XDFN4_ON(18),drawn='0.90/1.10 0.90/1.10 0.33/0.43',
 rows=next(f for f in F if f.get('file')=='ncp115')['rows'].replace('/28/45|1/.299|TSOP-5','/12/30|1/.299|XDFN4').replace('/162/|1|TSOP-5','/208/|1|XDFN4'),
 parts=[dict(mpn=f'NCP115AMX{n}TCG',v=v,rows=f'vout_V|3|{o}|1|TJ -40 to 85 C'+d,gaps=g) for n,v,o,d,g in (
  ('120',1.2,'±40mV','',dict(dropout_mV='the table gives no row for this output',dropout_vs_current='the figures on p. 5 are for 1.8 V and more')),
  ('250',2.5,'±2%','',dict(dropout_mV='the table gives rows for 1.8, 2.8 and 3.3 V only')),
  ('330',3.3,'±2%','\ndropout@0.3|3|/215/260|1|XDFN4, output 100 mV low',{}))])
del _t7

LANDS.update({
 'DGN8G':('DGN0008G','HVSSOP-8 with pad (DGN0008G)',[3,3,1.1],dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 0.65 4.4 2 3'),
 'DRB8J':('DRB0008J','VSON-8 (DRB0008J)',[3,3,1],dual(8,2.8,.65,.6,.31,pad=(1.65,2.4)),'0.6 0.31 0.65 2.8 1.65 2.4')})

fam(file='tps7b69-q1',maker=TI,family='TPS7B69-Q1',
 summary='150 mA automotive low-dropout regulator, {out}, 45 V rated input, 15 uA quiescent current',
 rows='''vin_abs_max_V|4|//45|1|IN
vout_V|5|±3%|1|1 to 150 mA, TJ -40 to 150 C
iout_max_A|5|0//150|0.001|output in regulation
line_regulation_mV_V|5|//10|1/34|10 mA, VIN 6 to 40 V|mV
load_regulation_mV_A|5|//20|1/.149|1 to 150 mA|mV
quiescent_uA|5|/15/25|1|{q}
current_short_A|5|150//500|0.001|output shorted to ground; the table calls it the output current limit
psrr@100|5|/60/|1|10 mA, 2.2 uF
tsd_C|5|/175/|1|
tj_max_C|4|-40//150|1|recommended operating conditions
cout_min_uF|4|2.2//100|1|recommended operating conditions
cout_esr_mohm|4|0.001//2|1000|recommended operating conditions|ohm''',
 gaps=dict(current_limit_A='given with the output shorted to ground: current_short_A'),
 figures=[at('ground',7,0,(160.0313,160),(149.98,116),'25 C','Figure 7 quiescent current vs. output current'),
  at('psrr',7,4,(5e7,89.9907),(4e7,32.034),'10 mA, VIN 14 V, 2.2 uF, 25 C; the figure does not name the output voltage','Figure 11 power supply rejection ratio')],
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='The table on p. 5 gives 60 dB at 100 Hz and 10 mA, Figure 11 on p. 7 shows about 77 dB there.',used='psrr_dB holds the table; the curve holds the figure')],parts=[])
_f = F[-1]
_f['rows'],_r = '',_f['rows']
_f['parts'] = [dict(mpn=f'TPS7B69{n}Q{k}RQ1',v=v,pkg={'DBV':'DBV5','DCY':'DCY'}[k],pins={'DBV':'IN NC GND GND OUT','DCY':'IN GND OUT'}[k],**({} if k=='DBV' else dict(tab='GND')),
  rows=_r.format(q='VIN 5.5 to 40 V, 0.2 mA' if n=='50' else 'VIN 4 to 40 V, 0.2 mA')+f'\nvin_V|5|{5.5 if n=="50" else 4}//40|1|1 mA\n'+d
   +{'DBV':'\ntheta_ja_K_W|4|/210.4/|1|DBV\ntheta_jc_K_W|4|/126.1/|1|DBV, case top','DCY':'\ntheta_ja_K_W|4|/64.2/|1|DCY\ntheta_jc_K_W|4|/46.8/|1|DCY, case top'}[k],
  figures=[at('dropout',7,2,(150.0033,1099.88),(149.59,676),'25 C; the figure does not name the output voltage, it fits the 5 V rows of the table','Figure 9 dropout voltage vs. output current')] if n=='50' else [])
 for n,v,d in (('25',2.5,'dropout@0.05|5|//1.575|1000|the minimum input of 4 V less the output|V\ndropout@0.1|5|//1.575|1000|the minimum input of 4 V less the output|V'),
  ('33',3.3,'dropout@0.05|5|//799|1|TJ -40 to 150 C\ndropout@0.1|5|//800|1|TJ -40 to 150 C'),('50',5.0,'dropout@0.05|5|/220/400|1|TJ -40 to 150 C\ndropout@0.1|5|/450/800|1|TJ -40 to 150 C')) for k in ('DBV','DCY')]

_g8 = dict(DGN='IN EN NC GND GND GND NC OUT GND',DRV='IN EN GND GND DNC OUT')
_h8 = dict(DGN='theta_ja_K_W|{p}|/63.9/|1|DGN\ntheta_jc_K_W|{p}|/50.2/|1|DGN, case top; 12.1 at the pad\n',DRV='theta_ja_K_W|{p}|/72.8/|1|DRV\ntheta_jc_K_W|{p}|/85.8/|1|DRV, case top; 13.8 at the pad\n')
_v8 = dict(dropout_mV='not valid for the 2.5 V output (footnote 1): the minimum input of 3 V limits it')
fam(file='tps7b81-q1',maker=TI,family='TPS7B81-Q1',
 summary='150 mA automotive low-dropout regulator with enable, {out}, 3-40 V input, 2.7 uA quiescent current at light load',
 rows='''vin_V|4|3//40|1|recommended operating conditions
vin_abs_max_V|4|//45|1|IN, for 200 ms
vout_V|5|±1.5%|1|1 to 150 mA, TJ -40 to 150 C
iout_max_A|6|0//150|0.001|output in regulation
line_regulation_mV_V|5|//10|1/34|10 mA, VIN 6 to 40 V|mV
ground@0|5|/1.9/3.5|1|VIN 6 to 40 V, TJ -40 to 150 C
shutdown_uA|5|/0.3/1|1|EN at 0 V
current_limit_A|6|180/510/690|0.001|output at 90 %
psrr@100|6|/60/|1|10 mA, 2.2 uF
tsd_C|6|/175/|1|
tj_max_C|4|-40//150|1|recommended operating conditions
cout_min_uF|4|1//200|1|effective value, recommended operating conditions
cout_esr_mohm|4|0.001//5|1000|at 10 kHz, recommended operating conditions|ohm
en_high_V|5|2//|1|logic high
en_low_V|5|//0.7|1|logic low''',
 parts=[dict(mpn=f'TPS7B81{n}Q{k}RQ1',v=v,pkg={'DGN':'DGN8G','DRV':'DRV'}[k],pins=_g8[k],
  rows=_h8[k].format(p=5)+{'DGN':'load_regulation_mV_A|5|//20|1/.149|1 to 150 mA, DGN|mV\nground@0.0002|5|/2.7/6.5|1|DGN, VIN 6 to 40 V','DRV':'load_regulation_mV_A|5|//10|1/.149|1 to 150 mA, DRV|mV\nground@0.0002|5|/2.7/4.5|1|DRV, VIN 6 to 40 V'}[k]
   +{'50DGN':'\ndropout@0.1|6|/180/350|1|DGN\ndropout@0.15|6|/270/540|1|DGN','50DRV':'\ndropout@0.1|6|/200/390|1|DRV\ndropout@0.15|6|/325/585|1|DRV',
     '33DGN':'\ndropout@0.1|6|/255/450|1|\ndropout@0.15|6|//650|1|DGN','33DRV':'\ndropout@0.1|6|/255/450|1|\ndropout@0.15|6|/345/675|1|DRV'}.get(n+k,''),
  figures=({'50':[eyes('psrr',10,'Figure 5-21','VOUT 5 V, 100 mA, no input capacitor, 10 uF','70:71 200:61 1000:60 4000:42 10000:36.5 20000:54 26000:46 55000:63 90000:57 400000:58 600000:66 1000000:57 3000000:43 10000000:31',*HZ(70,1e7,80),uncertainty=BYEYE)],
     '33':[eyes('psrr',10,'Figure 5-22','VOUT 3.3 V, 100 mA, no input capacitor, 10 uF','100:72 1000:61 4000:42 11000:36 20000:51 28000:43 47000:57 90000:52.5 800000:56 1200000:64 3000000:52 10000000:39',*HZ(100,1e7,80),uncertainty=BYEYE)]}.get(n,[])
    +{'50DRV':[at('dropout',7,4,(160,500),(149.99,292.98),'VOUT 5 V, DRV, 25 C','Figure 5-4 dropout voltage vs. output current')],'33DRV':[at('dropout',7,5,(160,600),(149.98,342.17),'VOUT 3.3 V, DRV, 25 C','Figure 5-5 dropout voltage vs. output current')]}.get(n+k,[])),
  gaps=_v8 if n=='25' else {}) for n,v,k in (('25',2.5,'DGN'),('33',3.3,'DGN'),('50',5.0,'DGN'),('33',3.3,'DRV'),('50',5.0,'DRV'))])

fam(file='tps7b82-q1',maker=TI,family='TPS7B82-Q1',
 summary='300 mA automotive low-dropout regulator with enable, {out}, 3-40 V input, 2.7 uA quiescent current at light load',
 rows='''vin_V|4|3//40|1|recommended operating conditions
vin_abs_max_V|4|//45|1|IN, for 200 ms
iout_max_A|6|0//300|0.001|output in regulation
line_regulation_mV_V|5|//10|1/34|10 mA, VIN 6 to 40 V|mV
shutdown_uA|5|/0.3/1|1|EN at 0 V
current_limit_A|6|310/510/690|0.001|output at 90 %
psrr@100|6|/60/|1|10 mA, 2.2 uF
tsd_C|6|/175/|1|
tj_max_C|4|-40//150|1|recommended operating conditions, grade 1
cout_min_uF|4|1//200|1|effective value, recommended operating conditions
cout_esr_mohm|4|0.001//5|1000|at 10 kHz, recommended operating conditions|ohm
en_high_V|5|2//|1|logic high
en_low_V|5|//0.7|1|logic low''',
 gaps=dict(psrr_vs_frequency='Fig. 5-12 (p. 9) and 5-13 (p. 10) are bitmaps with a noisy trace, about 85 dB at 100 Hz where the table has 60 dB; not digitized'),
 parts=[dict(mpn=f'TPS7B82{n}Q{k}RQ1',v=v,pkg={'DGN':'DGN8G','DRV':'DRV'}[k],pins=_g8[k],
  rows=_h8[k].format(p=5)+f'vout_V|5|±{o}%|1|1 to 300 mA, TJ -40 to 150 C, {k}\n'+{'DGN':'load_regulation_mV_A|5|//20|1/.299|1 to 300 mA, DGN|mV\nground@0|5|/1.9/5|1|DGN, VIN 6 to 40 V\nground@0.0002|5|/2.7/6.5|1|DGN, VIN 6 to 40 V','DRV':'load_regulation_mV_A|5|//10|1/.299|1 to 300 mA, DRV|mV\nground@0|5|/1.9/3.5|1|DRV, VIN 6 to 40 V\nground@0.0002|5|/2.7/4.5|1|DRV, VIN 6 to 40 V'}[k]
   +{'50DGN':'\ndropout@0.1|6|/200/350|1|DGN\ndropout@0.2|6|/400/700|1|DGN\ndropout@0.3|6|//1000|1|DGN','50DRV':'\ndropout@0.1|6|/210/390|1|DRV\ndropout@0.2|6|/420/780|1|DRV\ndropout@0.3|6|/630/1170|1|DRV',
     '33DGN':'\ndropout@0.1|6|//450|1|\ndropout@0.2|6|//850|1|DGN\ndropout@0.3|6|//1250|1|DGN','33DRV':'\ndropout@0.1|6|//450|1|\ndropout@0.2|6|/475/900|1|DRV\ndropout@0.3|6|/730/1350|1|DRV'}.get(n+k,''),
  figures=[at('dropout',8,5,(300.0264,799.92),(299.16,506.78),'VOUT 5 V, 25 C; the figure does not name the package','Figure 5-5 dropout voltage vs. output current'),dict(at('ground',8,1,(300.025,749.965),(299.16,721.27),'VOUT 5 V, 25 C; the curves at -40 and 125 C lie within 2 % of it at 300 mA','Figure 5-1 quiescent current vs. output current'),overlap=True)] if n=='50' else [],
  gaps=_v8 if n=='25' else {}) for n,v,k,o in (('25',2.5,'DGN',2),('33',3.3,'DGN',2),('50',5.0,'DGN',1.5),('33',3.3,'DRV',1.5),('50',5.0,'DRV',1.5))])

fam(file='tps7b84-q1',maker=TI,family='TPS7B84-Q1',
 summary='150 mA automotive low-dropout regulator with enable, {out}, 3-40 V input, 18 uA quiescent current',
 rows='''vin_V|4|3//40|1|recommended operating conditions
vin_abs_max_V|4|//42|1|IN
iout_max_A|4|0//150|0.001|recommended operating conditions
ground@0|5|/18/26|1|typ 25 C, max -40 to 150 C
ground@0.0005|5|//35|1|TJ -40 to 150 C
shutdown_uA|5|//4|1|EN at 0 V, TJ -40 to 150 C
current_limit_A|6|180/220/260|0.001|output at 90 %
uvlo_rising_V|5|2.6/2.7/2.82|1|
tj_max_C|4|-40//150|1|recommended operating conditions
cout_min_uF|4|2.2//220|1|recommended operating conditions; 1 uF effective is the minimum for stability
cout_esr_mohm|4|0.001//2|1000|recommended operating conditions|ohm
en_high_V|6|2//|1|logic high
en_low_V|5|//0.7|1|logic low''',
 gaps=dict(psrr_dB='the table has no ripple rejection; Fig. 5-9 and 5-10 (p. 8) show it for a 5 V output'),
 parts=[dict(mpn=f'TPS7B84{n}{"Q" if k=="DCY" else "QW"}{k}RQ1',v=v,pkg={'DCY':'DCY','DRB':'DRB8J'}[k],pins={'DCY':'IN EN OUT','DRB':f'OUT {"NC" if v else "FB"} NC NC GND NC EN IN GND'}[k],**(dict(tab='GND') if k=='DCY' else {}),
  rows={'DCY':'theta_ja_K_W|4|/85.5/|1|DCY\ntheta_jc_K_W|4|/46.6/|1|DCY, case top; 11 at the tab (p. 5)\n','DRB':'theta_ja_K_W|4|/50.8/|1|DRB\ntheta_jc_K_W|4|/55.6/|1|DRB, case top; 7.5 at the pad (p. 5)\n'}[k]
   +{'DCY':'dropout@0.105|5|/130/180|1|DCY, fixed output\ndropout@0.15|5|/160/230|1|DCY, fixed output','DRB':'dropout@0.105|5|/125/175|1|DRB, fixed output\ndropout@0.15|5|/155/225|1|DRB, fixed output' if v else 'dropout@0.105|5|/140/195|1|DRB, adjustable, VIN 3 V\ndropout@0.15|5|/175/245|1|DRB, adjustable, VIN 3 V'}[k]
   +(f'\nvout_V|5|±{1 if k=="DCY" else 0.75}%|1|0.1 to 150 mA, TJ -40 to 150 C, {k}\nline_regulation_mV_V|5|//0.2|10*V/(39.5-V)|0.1 mA, VIN from VOUT + 0.5 V to 40 V|%\nload_regulation_mV_A|5|//0.2|10*V/.1499|0.1 to 150 mA|%' if v else '\nvout_V|4|1.2//18|1|recommended operating conditions\nreference_V|5|0.645/0.65/0.655|1|FB'),
  figures=[eyes('psrr',8,'Figure 5-10','VOUT 5 V, 150 mA, VIN 13.5 V, 10 uF','100:71 1000:55 6000:42 10000:43 30000:51 100000:66 160000:73 700000:66 2200000:67 3000000:60 10000000:47',*HZ(100,1e7,100),uncertainty=BYEYE)] if v==5 else []
    if v else [at('dropout',8,2,(150.0066,275),(149.57,179.14),'VIN 3 V, 25 C','Figure 5-8 dropout voltage vs. output current')],
  **({} if v else dict(gaps=dict(line_regulation_mV_V='0.2 % max from VOUT + 0.5 V to 40 V (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.3 % max below 3.3 V, 0.2 % from there (p. 5): in mV/A it depends on the output that is set'),
   equations=dict(output_setting=dict(expr='V_OUT = V_FB*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground, V_FB 0.65 V, R1 + R2 at most V_OUT/(100*I_FB)',loc='p. 17 eq. 1 and 2',check='R1/R2 4.0769: 0.65*(1 + 4.0769) = 3.30 V (computed)')))))
 for n,v,k in (('33',3.3,'DCY'),('50',5.0,'DCY'),('01',None,'DRB'),('33',3.3,'DRB'),('50',5.0,'DRB'),('80',8.0,'DRB'))])


# ABLIC (formerly Seiko Instruments): dropout is printed in volts; no thermal resistance and no junction range, only a power dissipation at 25 C and an ambient range of -40 to 85 C
_ab = lambda no,page,name='SOT-23-5':(f'{name} ({no})',page,None,'the drawing gives the body and the leads; the sheet shows no land pattern for this package')
_ag = lambda p,q:dict(current_limit_A=f'the sheet gives the current into a short only (p. {q})' ,theta_ja_K_W=f'not given; the sheet has a power dissipation at 25 C instead (p. {p})',tj_max_C=f'not given; the ambient range is -40 to 85 C (p. {p})')
_ax = dict(scale=(.001,1000))
fam(file='S1313',at='ablic',maker='ABLIC',family='S-1313',rev='Rev.2.3_00',pins='VIN VSS ON/OFF NC VOUT',pkg=_ab('MP005-A',34),drawn='2.9 1.6 1.1',
 summary='200 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.5-5.5 V input, 0.9 uA quiescent current',
 rows='''ambient_max_C|8|//85|1|operating ambient temperature, from -40 C
vin_V|10|1.5//5.5|1|TA 25 C
vin_abs_max_V|8|//6.0|1|VIN to VSS
iout_max_A|10|200//|0.001|output 5 % low, VIN at least VOUT + 1 V
vout_V|10|±1%|1|30 mA, VIN = VOUT + 1 V, TA 25 C
line_regulation_mV_V|10|/0.05/0.2|10*V|30 mA, VIN from VOUT + 0.5 V to 5.5 V|%/V
load_regulation_mV_A|10|/20/40|10|up to 100 mA|mV
quiescent_uA|10|/0.9/1.35|1|no load, TA 25 C
shutdown_uA|10|/0.01/0.1|1|ON/OFF pin off
current_short_A|10|/50/|0.001|output at 0 V
tsd_C|10|/150/|1|
cout_min_uF|13|0.1//|1|ceramic, over the whole temperature range
cout_esr_mohm|29|0//100|1000|0.1 uF, 0.01 to 240 mA, 25 C, example of Figure 24|ohm
en_high_V|10|1.0//|1|determined by the output level
en_low_V|10|//0.25|1|determined by the output level''',
 gaps=_ag(8,10)|dict(psrr_dB='the table has no row; the figures on p. 28 show it',ground_current_vs_current='the sheet gives the current at no load only'),
 parts=[dict(mpn=f'S-1313A{n}-M5T1U3',v=v,rows=f'dropout@0.1|10|{d}|1000|output 2 % low, TA 25 C|V',figures=fg) for n,v,d,fg in (
  ('18',1.8,'/0.27/0.58',[]),
  ('25',2.5,'/0.18/0.38',[eyes('dropout',22,'3.2 dropout voltage vs. output current','VOUT 2.5 V, 25 C','0:0 0.05:84 0.1:168 0.15:252 0.2:335',('linear',0,.2),('linear',0,500),uncertainty='read by eye from the figure, about 5 mV'),
    eyes('psrr',28,'5.2','VOUT 2.5 V, VIN 3.5 V, 30 mA, 0.1 uF, 25 C','10:59 30:58 100:51 300:43 1000:35 3000:30 10000:24 30000:14 100000:6 200000:6 1000000:22',*HZ(10,1e6),uncertainty=BYEYE)]),
  ('33',3.3,'/0.16/0.32',[]))])
fam(file='S1206',at='ablic',maker='ABLIC',family='S-1206',rev='Rev.3.2_02',pins='VIN VSS VOUT',drawn='2.9 1.6 1.1',
 pkg=('SOT-23-3 (MP003-C)',25,None,'the drawing gives the body and the leads; the sheet shows no land pattern for this package'),
 notes=['The maker numbers the single lead 1 and the pair 2 and 3 (p. 5, p. 25); the usual SOT-23 numbering has the single lead as 3.'],
 summary='250 mA CMOS low-dropout regulator, {out}, 1.7-6.5 V input, 1 uA quiescent current',
 rows='''ambient_max_C|6|//85|1|operating ambient temperature, from -40 C
vin_V|7|1.7//6.5|1|TA 25 C
vin_abs_max_V|6|//7|1|VIN to VSS
iout_max_A|7|250//|0.001|output 5 % low, VIN at least VOUT + 1 V
vout_V|7|0.99x,1.01x|1|30 mA, VIN = VOUT + 1 V, TA 25 C
line_regulation_mV_V|7|/0.05/0.2|10*V|30 mA, VIN from VOUT + 0.5 V to 6.5 V|%/V
load_regulation_mV_A|7|/20/40|10|up to 100 mA|mV
quiescent_uA|7|/1.0/1.5|1|no load, TA 25 C
current_short_A|7|/100/|0.001|output at 0 V
cout_min_uF|9|0.1//|1|over the whole temperature range
cout_esr_mohm|21|0//100|1000|0.1 uF, 0.001 to 250 mA, 25 C, example in the reference data|ohm
dropout@0.1|7|/0.15/0.23|1000|output 2 % low, TA 25 C|V''',
 gaps=_ag(6,7)|dict(psrr_dB='the table has no row; the figures on p. 21 show it',ground_current_vs_current='the sheet gives the current at no load only'),
 parts=[dict(mpn=f'S-1206B{n}-M3T1U',printed=f'S-1206B{n}-M3T1x',v=v,figures=fg) for n,v,fg in (
  ('30',3.0,[at('dropout',15,1,(299.8851,.4994),(250.07,.36366),'VOUT 3 V, 25 C','3 dropout voltage vs. output current',**_ax),
    eyes('psrr',21,'4','VOUT 3 V, VIN 4 V, 30 mA, 0.1 uF, 25 C','10:66 50:66 100:64 200:58 400:49 1000:37 3000:26 10000:15 60000:4 100000:0.5 200000:4 1000000:20',*HZ(10,1e6),uncertainty=BYEYE)]),
  ('33',3.3,[]),
  ('50',5.0,[at('dropout',15,2,(299.9359,.3496),(250.05,.27126),'VOUT 5 V, 25 C','3 dropout voltage vs. output current',**_ax),
    eyes('psrr',21,'4','VOUT 5 V, VIN 6 V, 30 mA, 0.1 uF, 25 C','10:71 40:70 100:66 300:53 1000:37 3000:27 10000:16 60000:5 100000:1 200000:3 1000000:16',*HZ(10,1e6),uncertainty=BYEYE)]))])
fam(file='S812C',silent=True,at='ablic',maker='ABLIC',family='S-812C',rev='Rev.7.0_01',
 summary='75 mA CMOS regulator, {out}, up to 16 V input, 1 uA quiescent current, stable without an output capacitor',
 rows='''ambient_max_C|13|//85|1|operating ambient temperature, from -40 C
vin_V|14|//16|1|TA 25 C
vin_abs_max_V|13|//18|1|VIN to VSS
vout_V|14|0.98x,1.02x|1|10 mA, VIN = VOUT + 2 V, TA 25 C''',
 gaps=dict(cout_min_uF='none is needed: the part is stable without an output capacitor (p. 22)',psrr_dB='the sheet gives no ripple rejection',psrr_vs_frequency='the sheet gives no ripple rejection',
  ground_current_vs_current='the sheet gives the current at no load only')|{k:v for k,v in _ag(13,14).items() if k!='current_limit_A'},
 parts=[dict(mpn=m+'U',printed=m+'x',v=v,pins=pins,tab='VIN' if 'AUA' in m else None,pkg=pk,drawn=dr,rows=f'iout_max_A|14|{io}//|0.001|output 5 % low, VIN from VOUT + 2 V to 16 V\nquiescent_uA|14|{iq}|1|no load, VIN = VOUT + 2 V\nline_regulation_mV_V|14|/5/20|1/{15-v}|1 mA, VIN from VOUT + 1 V to 16 V|mV\nload_regulation_mV_A|14|{lr}|1/{ld}|0.001 to {ld*1000:g} mA|mV\ndropout@0.01|14|{d}|1000|output 2 % low, TA 25 C|V'
   +('\nshutdown_uA|14|/0.1/0.5|1|ON/OFF pin at 0 V\nen_high_V|14|2.0//|1|determined by the output level\nen_low_V|14|//0.4|1|determined by the output level\ncurrent_short_A|14|/40/|0.001|output at 0 V\ncout_esr_mohm|22|//10|1000|with a tantalum or aluminum electrolytic capacitor|ohm' if 'B' in m[8:] else '\ncout_esr_mohm|22|//10|1000|with a tantalum or aluminum electrolytic capacitor|ohm'),
   gaps=dict(current_limit_A=f'the sheet gives the current into a short only (p. 14)') if 'B' in m[8:] else dict(current_limit_A='this version has no short-circuit protection (p. 8)'),
   figures=[eyes('dropout',27,'4','VOUT 5 V, 25 C','0:0 0.01:130 0.02:262 0.03:398 0.04:527 0.05:655',('linear',0,.05),('linear',0,1000),uncertainty='read by eye from the figure, about 10 mV')] if v==5 else [])
  for m,v,pins,pk,dr,io,iq,lr,ld,d in (
   ('S-812C33AUA-C2NT2',3.3,'VSS VIN VOUT',('SOT-89-3 (UP003-A)',43,None,'the drawing gives the body and the leads; the sheet shows no land pattern for this package'),'4.5 2.5 1.5',50,'/1.0/1.8','/10/45',.03,'/0.23/0.41'),
   ('S-812C50AUA-C3ET2',5.0,'VSS VIN VOUT',('SOT-89-3 (UP003-A)',43,None,'the drawing gives the body and the leads; the sheet shows no land pattern for this package'),'4.5 2.5 1.5',75,'/1.2/2.1','/17/80',.05,'/0.12/0.25'),
   ('S-812C33BMC-C4NT2',3.3,'VSS VIN VOUT NC ON/OFF',_ab('MP005-A',40),'2.9 1.6 1.1',50,'/1.0/1.8','/10/45',.03,'/0.23/0.41'),
   ('S-812C50BMC-C5ET2',5.0,'VSS VIN VOUT NC ON/OFF',_ab('MP005-A',40),'2.9 1.6 1.1',75,'/1.2/2.1','/17/80',.05,'/0.12/0.25'))])
fam(file='S1167',at='ablic',maker='ABLIC',family='S-1167',rev='Rev.3.2_02',pins='VIN VSS ON/OFF NC VOUT',pkg=_ab('MP005-A',24),drawn='2.9 1.6 1.1',
 summary='150 mA CMOS low-dropout regulator with enable, {out}, 2-6.5 V input, 9 uA quiescent current',
 rows='''ambient_max_C|7|//85|1|operating ambient temperature, from -40 C
vin_V|8|2.0//6.5|1|TA 25 C
vin_abs_max_V|7|//7|1|VIN to VSS
iout_max_A|8|150//|0.001|output 5 % low, VIN at least VOUT + 1 V
vout_V|8|0.99x,1.01x|1|30 mA, VIN = VOUT + 1 V, TA 25 C
line_regulation_mV_V|8|/0.05/0.2|10*V|30 mA, VIN from VOUT + 0.5 V to 6.5 V|%/V
load_regulation_mV_A|8|/20/40|10|0.01 to 100 mA|mV
quiescent_uA|8|/9/16|1|no load, TA 25 C
shutdown_uA|8|/0.1/0.9|1|ON/OFF pin off
current_short_A|8|/300/|0.001|output at 0 V
cout_min_uF|10|1.0//|1|over the whole temperature range
cout_esr_mohm|10|//1.0|1000|condition of application|ohm
en_high_V|8|1.5//|1|on
en_low_V|8|//0.3|1|off''',
 gaps=_ag(7,8)|dict(ground_current_vs_current='the sheet gives the current at no load only'),
 parts=[dict(mpn=f'S-1167B{n}-M5T1U',printed=f'S-1167B{n}-M5T1x',v=v,rows=r,figures=fg) for n,v,r,fg in (
  ('30',3.0,'dropout@0.1|8|/0.15/0.23|1000|output 2 % low, TA 25 C|V\npsrr@1000|8|/70/|1|30 mA, VIN = VOUT + 1 V',
   [eyes('psrr',19,'7','VOUT 3 V, VIN 4 V, 30 mA, 1 uF, 25 C','10:83 30:87 100:87 200:80 1000:69 3000:55 10000:43 30000:32 100000:19 300000:30 1000000:42',*HZ(10,1e6),uncertainty=BYEYE)]),
  ('33',3.3,'dropout@0.1|8|/0.14/0.21|1000|output 2 % low, TA 25 C|V\npsrr@1000|8|/65/|1|30 mA, VIN = VOUT + 1 V',[]),
  ('50',5.0,'dropout@0.1|8|/0.14/0.21|1000|output 2 % low, TA 25 C|V\npsrr@1000|8|/65/|1|30 mA, VIN = VOUT + 1 V',
   [at('dropout',17,2,(199.9798,.2505),(149.83,.18002),'VOUT 5 V, 25 C','3 dropout voltage vs. output current',**_ax),
    eyes('psrr',19,'7','VOUT 5 V, VIN 6 V, 30 mA, 1 uF, 25 C','10:82 60:82 100:81 200:78 1000:64 3000:51 10000:38 30000:29 100000:20 300000:32 1000000:43',*HZ(10,1e6),uncertainty=BYEYE)]))])
fam(file='S1170',silent=True,at='ablic',maker='ABLIC',family='S-1170',rev='Rev.4.1_02',pins='ON/OFF VSS NC VIN VOUT',tab='VSS',drawn='4.5 2.5 1.5',
 pkg=('SOT-89-5 (UP005-A)',24,None,'the drawing gives the body and the leads; the sheet shows no land pattern for this package'),
 summary='800 mA CMOS low-dropout regulator with enable, {out}, 2-6.5 V input, 80 uA quiescent current',
 rows='''ambient_max_C|7|//85|1|operating ambient temperature, from -40 C
vin_V|8|2.0//6.5|1|TA 25 C
vin_abs_max_V|7|//7|1|VIN to VSS
iout_max_A|8|800//|0.001|output 5 % low, VIN at least VOUT + 1 V
vout_V|8|0.99x,1.01x|1|100 mA, VIN = VOUT + 1 V, TA 25 C
line_regulation_mV_V|8|/0.05/0.3|10*V|100 mA, VIN from VOUT + 0.5 V to 6.5 V|%/V
load_regulation_mV_A|8|/30/100|1/.299|1 to 300 mA|mV
quiescent_uA|8|/80/160|1|no load, TA 25 C
shutdown_uA|8|/0.1/1.0|1|ON/OFF pin off
current_short_A|8|/350/|0.001|output at 0 V
tsd_C|8|/150/|1|
dropout@0.3|8|/0.12/0.18|1000|output 2 % low, TA 25 C|V
cout_min_uF|11|4.7//|1|condition of application
cout_esr_mohm|11|//0.5|1000|condition of application|ohm
en_high_V|8|1.5//|1|on
en_low_V|8|//0.3|1|off''',
 gaps=_ag(7,8)|dict(ground_current_vs_current='the sheet gives the current at no load only'),
 parts=[dict(mpn=f'S-1170B{n}UC-{c}TFU',printed=f'S-1170B{n}UC-{c}TFx',v=v,rows=f'psrr@1000|8|{r}|1|100 mA, VIN = VOUT + 1 V',figures=fg,doubts=db) for n,c,v,r,fg,db in (
  ('30','OTP',3.0,'/70/',[at('dropout',19,1,(899.8561,.5998),(800.57,.47025),'VOUT 3 V; middle of three curves, which the figure labels 85 C and the top one 25 C: the labels look swapped, 25 C fits','(3) dropout voltage vs. output current',**_ax),
    eyes('psrr',21,'(7)','VOUT 3 V, VIN 4 V, 100 mA, 4.7 uF, 25 C','10:67 100:78 200:78 1000:71 10000:54 100000:37 200000:31 450000:50 1000000:36',*HZ(10,1e6),uncertainty=BYEYE)],
    [dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 300 mA the table on p. 8 gives 0.12 V typical and 0.18 V maximum, the middle curve on p. 19 shows 0.176 V.',used='dropout_mV holds the table; the curve holds the figure')]),
  ('33','OTS',3.3,'/65/',[],[]),
  ('50','OUJ',5.0,'/65/',[at('dropout',19,2,(900.0483,.5995),(799.82,.40344),'VOUT 5 V; middle of three curves, which the figure labels 85 C and the top one 25 C: the labels look swapped, 25 C fits','(3) dropout voltage vs. output current',**_ax),
    eyes('psrr',21,'(7)','VOUT 5 V, VIN 6 V, 100 mA, 4.7 uF, 25 C','10:63 100:76 200:76 1000:67 10000:49 100000:31 150000:31 450000:50 1000000:36',*HZ(10,1e6),uncertainty=BYEYE)],
    [dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 300 mA the table on p. 8 gives 0.12 V typical and 0.18 V maximum, the middle curve on p. 19 shows 0.146 V.',used='dropout_mV holds the table; the curve holds the figure')]))])
fam(file='S1333',at='ablic',maker='ABLIC',family='S-1333',rev='Rev.2.5_00',pins='VIN VSS ON/OFF NC VOUT',pkg=_ab('MP005-A',30),drawn='2.9 1.6 1.1',
 summary='300 mA CMOS low-dropout regulator with enable and output discharge, {out}, 1.5-5.5 V input, 25 uA quiescent current',
 rows='''ambient_max_C|7|//85|1|operating ambient temperature, from -40 C
vin_V|9|1.5//5.5|1|TA 25 C
vin_abs_max_V|7|//6.0|1|VIN to VSS
iout_max_A|9|300//|0.001|output 5 % low, VIN at least VOUT + 1 V
vout_V|9|0.99x,1.01x|1|30 mA, VIN = VOUT + 1 V, TA 25 C
line_regulation_mV_V|9|/0.02/0.1|10*V|30 mA, VIN from VOUT + 0.5 V to 5.5 V|%/V
load_regulation_mV_A|9|/60/120|1/.2999|0.1 to 300 mA|mV
quiescent_uA|9|/25/38|1|no load, TA 25 C
shutdown_uA|9|/0.1/1.0|1|ON/OFF pin off
current_short_A|9|/50/|0.001|output at 0 V
tsd_C|10|/150/|1|
cout_min_uF|12|1.0//|1|ceramic, over the whole temperature range
cout_esr_mohm|26|0//100|1000|1 uF, 25 C, example in the reference data|ohm
en_high_V|9|1.0//|1|determined by the output level
en_low_V|9|//0.25|1|determined by the output level''',
 gaps=_ag(7,9)|dict(ground_current_vs_current='the sheet gives the current at no load only'),
 parts=[dict(mpn=f'S-1333A{n}-M5T1U3',v=v,rows=f'dropout@0.1|9|{d}|1000|output 2 % low, TA 25 C|V\npsrr@1000|9|{r}|1|30 mA, VIN = VOUT + 1 V',figures=fg) for n,v,d,r,fg in (
  ('18',1.8,'/0.22/0.43','/70/',[]),
  ('25',2.5,'/0.16/0.31','/70/',[at('dropout',21,1,(299.9916,.6),(299.99,.44509),'VOUT 2.5 V, 25 C','3.2 dropout voltage vs. output current',**_ax),
    eyes('psrr',23,'7.2','VOUT 2.5 V, VIN 3.5 V, 30 mA, 1 uF, 25 C','10:83 100:83 300:81 1000:70 3000:63 10000:55 30000:45 100000:36 200000:37 1000000:48',*HZ(10,1e6),uncertainty=BYEYE)]),
  ('33',3.3,'/0.13/0.27','/65/',[]))])


# ROHM sheets from the maker's own site; the package drawings are pictures without a land pattern
_rl = 'the drawing gives the body and the leads; the sheet shows no land pattern'
_rx = dict(line_regulation_mV_V='1 % from VOUT + 0.9 V to 14 V (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='1.5 % from no load to full load (p. 5): in mV/A it depends on the output that is set')
fam(file='baxxbc0-e',at='rohm',maker='ROHM Semiconductor',family='BAxxBC0',rev='26.Jun.2012 Rev.001',
 summary='1 A PNP low-dropout regulator, {out}, up to 16 V input, for 22 uF or more at the output',
 rows='''vin_abs_max_V|4|//18|1|must not exceed the power dissipation
iout_max_A|4|1//|1|output current capacity
load_regulation_mV_A|4|/35/75|1|0 to 1 A|mV
tj_abs_max_C|4|//150|1|absolute maximum
cout_min_uF|9|22//1000|1|tantalum or aluminum electrolytic with a low ESR''',
 figures=[dict(kind='esr_min',page=9,points=[(0,.075),(1,.075)],cond='22 uF ceramic with a resistor in series',title='Fig. 22 ESR vs. IO'),dict(kind='esr_max',page=9,points=[(0,1.),(1,1.)],cond='22 uF ceramic with a resistor in series',title='Fig. 22 ESR vs. IO')],
 parts=[dict(mpn=f'BA{n}BC0{k}-E2',v=v,pins=pins,tab='GND',pkg=(pk,12,None,_rl),drawn='6.5 5.5 2.3',
  rows=f'theta_ja_K_W|8|/{th}/|1|{pk}, 70 x 70 x 1.6 mm board with 7 x 7 mm of copper\n'+(f'''vin_V|4|//16.0|1|the minimum is VOUT + 1.0 V
vout_V|4|0.98x,1.02x|1|200 mA, 25 C
dropout@0.2|4|/0.3/0.5|1000|VCC = 0.95*VOUT|V
line_regulation_mV_V|4|/15/35|1/{15-v}|200 mA, VCC from VOUT + 1 V to 16 V|mV''' if v else '''vin_V|4|3.0//16.0|1|for outputs of 1.5 to 2.5 V; at least VOUT + 1.0 V from 3 V
vout_V|4|1.5//12|1|recommended operating ratings
reference_V|4|1.225/1.250/1.275|1|C pin, 50 mA
dropout@0.5|4|/0.3/0.5|1000|VCC 2.5 V, output set to 2.5 V|V
quiescent_uA|4|/0.5/0.9|1000|no load|mA
current_short_A|4|/0.40/|1|VCC 16 V
psrr@120|4|44/55/|1|100 mA, -20 dBV of ripple''')+('\nshutdown_uA|4|/0/10|1|CTL at 0 V' if 'W' in k else '')+('\nen_high_V|4|2.0//|1|no load\nen_low_V|4|//0.8|1|no load' if not v else '\nen_high_V|9|2.0//|1|CTL terminal\nen_low_V|9|//0.8|1|CTL terminal' if 'W' in k else ''),
  figures=[eyes('dropout',6,'Fig. 8','BA50BC0WFP, 25 C','0:20 0.1:105 0.2:150 0.3:190 0.4:225 0.5:257 0.6:290 0.8:355 1:425 1.2:515 1.3:590',('linear',0,1.3),('linear',0,700),uncertainty='read by eye from the figure, about 10 mV')] if v==5 else [],
  doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 200 mA the table on p. 4 gives 0.3 V typical, Fig. 8 on p. 6 shows 0.15 V.',used='dropout_mV holds the table; the curve holds the figure')] if v==5 else [],
  gaps=dict(current_limit_A='only the figure of p. 5 shows it, about 1.6 A for a 5 V output')|(dict(quiescent_uA='the table gives the bias current of the variable type only (p. 4)',psrr_dB='the table gives it for the variable type only (p. 4)') if v else
   dict(line_regulation_mV_V='15 mV typical and 30 mV maximum from VOUT + 1 V to 16 V (p. 4): in mV/V it depends on the output that is set',psrr_vs_frequency='the only figure is a flat line up to 1 kHz')),
  **({} if v else dict(equations=dict(output_setting=dict(expr='V_OUT = V_C*(R1 + R2)/R1, R1 from C to GND (30 to 150 kohm), R2 from OUT to C, V_C 1.25 V',loc='p. 8 I/O equivalence circuit',check='R1 30 kohm, R2 30 kohm: 2.5 V (computed)')))))
  for n,k,v,pins,pk,th in (('33','FP',3.3,'VCC NC OUT','TO-252-3',104.2),('50','FP',5.0,'VCC NC OUT','TO-252-3',104.2),('33','WFP',3.3,'CTL VCC NC OUT NC','TO-252-5',96.2),('50','WFP',5.0,'CTL VCC NC OUT NC','TO-252-5',96.2),('00','WFP',None,'CTL VCC NC OUT C','TO-252-5',96.2))])
fam(file='bd4xxm2-c-e',at='rohm',maker='ROHM Semiconductor',family='BD4xxM2-C / BD4xxU2-C',rev='22.May.2025 Rev.006',
 summary='200 mA automotive low-dropout regulator, {out}, up to 42 V input, 40 uA quiescent current',
 rows='''vin_abs_max_V|7|//45.0|1|must not exceed the power dissipation
iout_max_A|7|200//|0.001|operating conditions
quiescent_uA|9|/40/90|1|no load, TJ up to 125 C
psrr@120|9|55/65/|1|100 mA, 1 Vrms of ripple
line_regulation_mV_V|9|/10/30|1/8|VCC 8 to 16 V|mV
load_regulation_mV_A|9|/10/30|1/.09|10 to 100 mA|mV
current_limit_A|6|/550/|0.001|over-current protection
tsd_C|9|/175/|1|
tj_max_C|7|//150|1|
cout_min_uF|24|10//|1|typical value to use; 6 uF or more must remain over bias and temperature''',
 figures=[dict(kind='esr_max',page=24,points=[(0,5.),(.2,5.)],cond='VCC 13.5 V, 10 uF or more, -40 to 150 C',title='Figure 41 ESR vs. IOUT')],
 parts=[dict(mpn=f'BD4{n}{k}-CE2',v=v,pins=pins,tab=None if 'EFJ' in k else 'GND',pkg=(pk,pg,None,_rl),drawn=dr,
  rows=f'''vin_V|7|{4.3 if v<5 else 5.8}//42.0|1|up to 200 mA; from {3.9 if v<5 else 5.5} V up to 100 mA
vout_V|9|{'3.23/3.30/3.37' if v<5 else '4.90/5.00/5.10'}|1|0 to 50 mA, VCC 6 to 42 V, -40 to 150 C
dropout@0.1|9|{'/0.20/0.45' if v<5 else '/0.16/0.35'}|1000|VCC = 0.95*VOUT, -40 to 150 C|V
'''+('theta_ja_K_W|8|/43.1/|1|HTSOP-J8, 4-layer board; the sheet prints it as a minimum\ntheta_jc_K_W|8|/10/|1|HTSOP-J8, case bottom; the sheet prints it as a minimum' if 'EFJ' in k else 'theta_ja_K_W|8|/83.3/|1|SOT223-4, 4-layer board; the sheet prints it as a minimum\ntheta_jc_K_W|8|/17/|1|SOT223-4, case bottom; the sheet prints it as a minimum')
   +('\nshutdown_uA|9|/2.0/5.0|1|CTL at 0 V, TJ up to 125 C\nen_high_V|9|2.8//|1|CTL\nen_low_V|9|//0.8|1|CTL' if 'W' in k else ''),
  figures=[eyes('dropout',11,'Figure 11','VCC 3.135 V, 25 C','0:0 0.2:404',('linear',0,.2),('linear',0,800),uncertainty='read by eye from the figure, about 8 mV'),at('ground',12,0,(199.6409,89.9806),(199.94,41.891),'VOUT 3.3 V, VCC 13.5 V, 25 C','Figure 13. circuit current vs. output current'),
     eyes('psrr',11,'Figure 12','VOUT 3.3 V, 100 mA, 1 Vrms, 25 C','100:74 1000:55 5000:39 9000:36 20000:38 40000:45 70000:58 100000:44',*HZ(100,1e5),uncertainty=BYEYE)] if v<5 else
    [eyes('dropout',16,'Figure 29','VCC 4.75 V, 25 C','0:0 0.2:315',('linear',0,.2),('linear',0,800),uncertainty='read by eye from the figure, about 8 mV'),at('ground',17,0,(200.1445,89.9372),(199.83,41.903),'VOUT 5 V, VCC 13.5 V, 25 C','Figure 31. circuit current vs. output current'),
     eyes('psrr',16,'Figure 30','VOUT 5 V, 100 mA, 1 Vrms, 25 C','100:70 200:66 1000:53 5000:38.5 9000:37 22000:38.5 35000:45 45000:56 60000:45 100000:31',*HZ(100,1e5),uncertainty=BYEYE)],
  doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says=f"At 120 Hz the table on p. 9 gives 65 dB typical, Figure {'12 on p. 11 shows about 73' if v<5 else '30 on p. 16 about 69'} dB.",used='psrr_dB holds the table; the curve holds the figure')])
  for n,v in (('33',3.3),('50',5.0)) for k,pins,pk,pg,dr in (('U2WEFJ','VOUT NC NC NC GND NC CTL VCC GND','SO-8 with exposed pad (HTSOP-J8)',31,'4.9 3.9 1.0'),('M2WFP3','VCC CTL VOUT','SOT-223-4 (SOT223-4F)',32,'6.53 3.43 1.8'),('M2FP3','VCC GND VOUT','SOT-223-4 (SOT223-4F)',32,'6.53 3.43 1.8'))],
 notes=['The U2 and M2 codes are the same part from two production lines; the maker recommends U2 for new products (p. 2).'])
for _s,_n,_i,_d,_f,_c,_rev,_p,_u in (
  ('GA3','300 mA',.3,'dropout@0.1|5|/0.15/0.30|1000|VCC 5 V|V\ndropout@0.2|5|/0.30/0.60|1000|VCC 5 V|V\ndropout@0.3|5|/0.45/0.90|1000|VCC 5 V|V',
   ('0:0 0.3:405','0:610 0.3:783','100:78 300:74 1000:65 3000:54 4000:42 5000:35 6000:38 10000:53 100000:77','22','20'),'0.63','17.May.2013.Rev.004',dict(co=14,eq=15,pk=19,fig='Figure'),('0.3 A','0.45','0.41')),
  ('GA5','500 mA',.5,'dropout@0.2|5|/0.24/0.36|1000|VCC 5 V|V\ndropout@0.3|5|/0.36/0.54|1000|VCC 5 V|V\ndropout@0.4|5|/0.48/0.72|1000|VCC 5 V|V\ndropout@0.5|5|/0.60/0.90|1000|VCC 5 V|V',
   ('0:0 0.5:405','0:580 0.5:735','100:78 500:68 1000:61 3000:53 6000:47 10000:39 13000:32 16000:29.5 20000:33 27000:41 100000:55','22','20'),None,'7.Feb.2013 Rev.002',dict(co=13,eq=14,pk=18,fig='Fig.'),('0.5 A','0.60','0.41')),
  ('GC0','1 A',1.,'dropout@0.25|5|/0.15/0.23|1000|VCC 5 V|V\ndropout@0.5|5|/0.30/0.46|1000|VCC 5 V|V\ndropout@0.75|5|/0.45/0.69|1000|VCC 5 V|V\ndropout@1|5|/0.60/0.92|1000|VCC 5 V|V',
   ('0:0 1:545','0:560 1:765','100:77 300:72 1000:62 3000:54 6000:47 10000:40 13000:29.5 20000:38 40000:48 100000:58','22','20'),None,'22.Jan.2024 Rev.003',dict(co=13,eq=14,pk=18,fig='Fig.'),('1 A','0.60','0.55'))):
    fam(file=f'bdxx{_s.lower()}wefj-e',at='rohm',maker='ROHM Semiconductor',family=f'BDxx{_s}WEFJ',rev=_rev,pkg=('SO-8 with exposed pad (HTSOP-J8)',_p['pk'],None,_rl),drawn='4.9 3.9 1.0',
     summary=f'{_n} low-dropout regulator with enable and soft start, {{out}}, 4.5-14 V input, for 1 uF ceramic capacitors',
     rows=f'''vin_V|5|4.5//14.0|1|recommended, 25 C
vin_abs_max_V|5|//15.0|1|must not exceed the power dissipation
iout_max_A|5|{_i}//|1|recommended, 25 C
quiescent_uA|5|/600/900|1|VCC 6 V, 25 C
shutdown_uA|5|/0/5|1|EN at 0 V
{_d}
en_high_V|5|2.4//|1|
en_low_V|5|//0.8|1|
tj_abs_max_C|5|//150|1|absolute maximum
theta_ja_K_W|12|/59.2/|1|HTSOP-J8, 2-layer 70 x 70 x 1.6 mm board, all copper; 33.3 with 4 layers
cout_min_uF|{_p['co']}|1//|1|ceramic, close to the pins''',
     notes=['The GC0J codes are the same part from a second production line, which the maker recommends for new products (p. 2).'] if _s=='GC0' else [],
     figures=[eyes('dropout',10,f"{_p['fig']} 22",'VCC 4.5 V, 25 C',_f[0],('linear',0,_i),('linear',0,600),uncertainty='read by eye from the figure, about 8 mV'),
      eyes('ground',10,f"{_p['fig']} 20",'output set to 5 V, VCC 6 V, 25 C',_f[1],('linear',0,_i),('linear',400,900),uncertainty='read by eye from the figure, about 5 uA'),
      dict(kind='esr_max',page=10,points=[(0,5.),(_i,5.)],cond='flat part of the border; higher at no load',title=f"{_p['fig']} 19 ESR vs. IO")],
     gaps=dict(current_limit_A='only the figure of the over-current protection shows it (p. 9)'),
     doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says=f"At {_u[0]} the table on p. 5 gives {_u[1]} V typical with VCC 5 V, {_p['fig']} 22 on p. 10 shows {_u[2]} V with VCC 4.5 V.",used='dropout_mV holds the table; the curve holds the figure')],
     parts=[dict(mpn=f'BD{n}{_s}WEFJ-E2',**({} if _s!='GA5' else dict(printed=f'BDxx{_s}WEFJ')),v=v,pins=f"VO {'VO_S' if v else 'FB'} GND NC EN NC NC VCC GND",
       rows=f'''vout_V|5|0.99x,1.01x|1|no load, 25 C
line_regulation_mV_V|5|//1|10*V/{13.1-v:g}|VCC from VOUT + 0.9 V to 14 V|%
load_regulation_mV_A|5|//1.5|10*V/{_i}|no load to full load|%''' if v else '''reference_V|5|0.792/0.800/0.808|1|FB, no load, 25 C
vout_V|5|1.5//13.0|1|recommended setting range''',
       figures=[eyes('psrr',10,f"{_p['fig']} 21",'output set to 5 V, VCC 6 V, no load',_f[2],*HZ(100,1e5),uncertainty=BYEYE)] if v!=3.3 else [],
       gaps=dict(psrr_dB='the table has no row; the figure on p. 10 shows it for a 5 V output without load')|({} if v else _rx),
       **({} if v else dict(equations=dict(output_setting=dict(expr='V_OUT = V_FB*(R1 + R2)/R2, R1 from VO to FB, R2 from FB to ground, V_FB 0.8 V, R1 + R2 of 1 to 90 kohm',loc=f"p. {_p['eq']} output voltage setting",check='R1 43 kohm, R2 8.2 kohm: 5.0 V (computed)')))))
      for n,v in (('00',None),('33',3.3),('50',5.0))])
fam(file='buxxta2wnvx-e',at='rohm',maker='ROHM Semiconductor',family='BUxxTA2WNVX',rev='2011.01 - Rev.C',pins='VOUT GND STBY VIN',drawn='1.2 1.6 0.6',
 pkg=('XSON-4 1.2x1.6 (SSON004X1216)',27,None,_rl),
 summary='200 mA CMOS low-dropout regulator with enable and output discharge, {out}, 2.5-5.5 V input, 40 uA quiescent current, for 1 uF ceramic capacitors',
 rows='''vin_V|2|2.5//5.5|1|
vin_abs_max_V|2|//6.5|1|
iout_max_A|2|200//|0.001|
quiescent_uA|3|/40/95|1|no load, 25 C
shutdown_uA|3|//1|1|STBY at 0 V
load_regulation_mV_A|3|/10/80|1/.09999|0.01 to 100 mA|mV
current_limit_A|3|250/400/700|0.001|output 20 % low
current_short_A|3|20/70/150|0.001|output at 0 V
en_high_V|3|1.5//|1|
en_low_V|3|//0.3|1|
tj_abs_max_C|2|//125|1|absolute maximum
cout_min_uF|2|0.5/1.0/|1|ceramic; the value that must remain over temperature and bias''',
 figures=[dict(kind='esr_max',page=5,points=[(0,60.),(.005,10.),(.025,17.),(.1,32.),(.2,95.)],cond='example of the sheet; the hatched stable region goes down to the bottom of the figure, 0.01 ohm',title='Fig. 4 stability area')],
 gaps=dict(theta_ja_K_W='not given; the sheet has 220 mW at 25 C and a derating instead (p. 2)'),
 notes=['The drawing on p. 27 shows an exposed pad of 0.75 x 0.8 mm; the pin table on p. 4 does not say what it connects to.'],
 parts=[dict(mpn=f'BU{n}TA2WNVX-TR',printed=f'BU{n}TA2WNVX',v=v,figures=fg,rows=f"psrr@1000|3|55/{70 if v<2 else 65}/|1|10 mA, -20 dBV of ripple\nvout_V|3|{'±25mV' if v<2.5 else '0.99x,1.01x'}|1|10 uA, 25 C\nline_regulation_mV_V|3|/2/20|1/{4.5-v:g}|10 uA, VIN from VOUT + 1 V to 5.5 V|mV"+(f'\ndropout@0.2|3|{d}|1|VIN = 0.98*VOUT' if d else ''),
   gaps={} if d else dict(dropout_mV='the table starts at a 2.5 V output; this part is limited by the minimum input of 2.5 V',dropout_at_A='see dropout_mV'))
  for n,v,d,fg in (
   ('18',1.8,'',[at('ground',9,5,(.1998,120.0992),(.1998,111.55),'VIN 3.5 V; the curves at -40, 25 and 85 C lie within 2 uA','Fig. 39 IOUT - IGND',scale=(1,1),overlap=True),at('psrr',10,0,(998.6627,80.0855),(998.67,46.469),'VOUT 1.8 V, 10 mA, 25 C','Fig. 46 ripple rejection vs. frequency',scale=(1000,1))]),
   ('25',2.5,'/400/800',[at('dropout',12,3,(.2,.4999),(.2,.39313),'VOUT 2.5 V, 25 C','Fig. 66 dropout voltage',scale=(1,1000)),at('ground',12,5,(.1998,120.0856),(.19979,113.13),'the curves at -40, 25 and 85 C lie within 2 uA','Fig. 68 IOUT - IGND',scale=(1,1),overlap=True),at('psrr',13,0,(1000,79.9831),(1000,42.44),'VOUT 2.5 V, 10 mA, 25 C','Fig. 75 ripple rejection vs. frequency',scale=(1000,1))]),
   ('33',3.3,'/300/600',[at('dropout',21,3,(.2,.3496),(.19999,.30788),'VOUT 3.3 V, 25 C','Fig. 153 dropout voltage',scale=(1,1000)),at('ground',21,5,(.1998,120.0856),(.19979,108.86),'VIN 4.3 V; the curves at -40, 25 and 85 C end together','Fig. 155 IOUT - IGND',scale=(1,1),overlap=True),at('psrr',22,0,(1000.9561,80.0758),(1001,43.023),'VOUT 3.3 V, VIN 4.3 V, 10 mA, 25 C','Fig. 162 ripple rejection vs. frequency',scale=(1000,1))]))])

fam(file='ncp781',pad='GND',at='onsemi',maker='onsemi',family='NCP781',rev='April, 2024 - Rev. 1',pins='IN EN NC GND OUT SEN EP',body='3.30 3.30 0.80/0.90',
 pkg=('DFN-6 3.3x3.3 (case 506DF)',14,None,'two leads face four; the footprint drawing does not say clearly where the pad sits, so the lands were not taken over'),
 summary='100 mA linear regulator for up to 150 V input, with enable, {out}, 27 uA quiescent current',
 rows='''vin_abs_max_V|3|//150|1|also the highest operating input
iout_max_A|1|100//|0.001|title of the sheet; the safe operating area allows less at a high input voltage
theta_ja_K_W|3|/125/|1|DFN6, 645 mm2 of 1 oz copper
tj_abs_max_C|3|//150|1|absolute maximum
cout_min_uF|12|0.1//|1|ceramic or tantalum; more improves the load step''',
 gaps=dict(cout_esr_mohm='the sheet gives no number; it allows small chip capacitors and tantalum (p. 12)'),
 parts=[dict(mpn=f'NCP781BMN{n}TAG',v=v,rows=f"""vin_V|{p}|6//150|1|at least the output plus the dropout
vout_V|{p}|-3%,+3%|1|-40 to 125 C, VIN from VOUT + 10 V to 150 V
line_regulation_mV_V|{p}|{lr}|1/{dv}|50 uA, VIN from {150-dv} to 150 V|mV
load_regulation_mV_A|{p}|{ld}|1/.09995|50 uA to 100 mA|mV
dropout@0.1|{p}|{do}|1000|output 3 % low|V
ground@0|{p}|/27/57|1|
ground@0.1|{p}|/250/400|1|
shutdown_uA|{p}|/1/10|1|EN at 0 V, VIN 150 V
current_limit_A|{p}|110//|0.001|output {'3' if v==15 else '10'} % low
current_short_A|{p}|/220/|0.001|output at 0 V, VIN 25 V
en_high_V|{p}|1.5//|1|voltage increasing
en_low_V|{p}|//0.4|1|voltage decreasing
psrr@1000|{p}|/{a}/|1|10 mA, VIN 25 V
psrr@10000|{p}|/{b}/|1|10 mA, VIN 25 V
psrr@100000|{p}|/{c}/|1|10 mA, VIN 25 V
noise_uV|{p}|/{nz}/|1|1 mA, 100 Hz to 100 kHz, VIN 150 V
tsd_C|{p}|/160/|1|""",
  figures=[at('dropout',*fg,f'VOUT {v:g} V, 25 C',f'Figure {8+i}. dropout voltage vs. output current',scale=(.001,1000)),
   eyes('psrr',10,f'Figure {19+i}',f'VOUT {v:g} V, VIN 25 V, 10 mA, 1 uF, 25 C',ps,*HZ(10,1e6),uncertainty=BYEYE)],
  **({'notes':['The load regulation row for 3.3 V names no load range; the 5 and 15 V tables of the same sheet give 50 uA to 100 mA.']} if v==3.3 else {}))
  for i,(n,v,p,lr,dv,ld,do,a,b,c,nz,fg,ps) in enumerate((
   ('033',3.3,5,'/8.3/16.5',135,'/13.2/26.5','/4.0/6.5',75,62,48,260,(8,4,(99.9981,7.0001),(99.998,3.9398)),'10:74 30:77 80:78.7 300:78 1000:75.5 3000:70 10000:62.5 30000:53 50000:49 70000:48.7 200000:51.5 300000:54 1000000:66'),
   ('050',5.0,6,'/12.5/25',135,'/20/40','/4/7.0',65,56,45,300,(8,5,(100.0143,7.0001),(99.986,3.9589)),'10:73.7 60:75.2 100:74.7 300:72 1000:66.5 3000:62.5 10000:57 20000:51 40000:47 80000:46.3 200000:48 400000:53 1000000:62.5'),
   ('150',15.0,7,'/37.5/75',125,'/60/120','/4.7/9.5',53,50,43,530,(9,0,(100.0082,8.9998),(100.01,4.7897)),'10:58.8 50:62 100:60.7 200:56.3 500:52.6 1000:51.6 5000:51 10000:50 40000:45.5 80000:44.2 100000:43.8 300000:41.8 500000:43.5 1000000:51.5')))])
fam(file='mc33375',at='onsemi',maker='onsemi',family='MC33375',rev='July, 2025 - Rev. 19',
 summary='300 mA bipolar low-dropout regulator with on/off control, {out}, 125 uA quiescent current',
 rows='''vin_abs_max_V|2|//13|1|
vin_V|3|//12|1|the tables specify the part from VOUT + 1 V up to this; the sheet states no operating range
iout_max_A|2|300//|0.001|output current of the ratings
line_regulation_mV_V|3|/2.0/10|1/(11-V)|250 mA, VIN from VOUT + 1 V to 12 V, 25 C|mV
load_regulation_mV_A|3|/5.0/25|4|0 to 250 mA, 25 C|mV
dropout@0.01|3|/25/100|1|-40 to 125 C
dropout@0.1|3|/115/200|1|-40 to 125 C
dropout@0.25|3|/220/400|1|-40 to 125 C
dropout@0.3|3|/260/500|1|-40 to 125 C
psrr@120|3|65/75/|1|VIN swings 4 V from VOUT + 1.5 V
noise_uV|3|/160/|1|50 mA, 10 Hz to 100 kHz, 1 uF; 46 with 200 uF
quiescent_uA|3|/125/200|1|no load, VIN = VOUT + 1 V
shutdown_uA|3|/0.3/4.0|1|off
current_short_A|3|/450/|0.001|output shorted
en_high_V|3|2.4//|1|on
tsd_C|3|/150/|1|
tj_abs_max_C|2|//150|1|absolute maximum''',
 figures=[eyes('psrr',7,'Figure 13','10 mA; the figure does not name the output voltage','100:67.5 400:69 1000:68 2000:64.5 5000:56 10000:50 30000:37 100000:20',*HZ(100,1e5),uncertainty=BYEYE),
  at('dropout',5,5,(1004.957,300.0289),(314.16,241.47),'the figure names neither the output voltage nor the temperature','Figure 7. dropout voltage vs. output current',scale=(.001,1)),
  dict(kind='esr_max',page=9,points=[(.005,100.),(.01,72.),(.025,30.),(.05,13.),(.075,9.3),(.1,8.8),(.3,8.4)],cond='VOUT 3.0 V, 1 uF; stable below the curve',title='Figure 24. ESR')],
 gaps=dict(current_limit_A='the sheet gives the current into a short only (p. 3)',ground_current_vs_current='the table gives the quiescent current at no load only; the figures show it against input voltage'),
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='At 120 Hz the table on p. 3 gives 75 dB typical and 65 dB minimum, Figure 13 on p. 7 shows about 68 dB.',used='psrr_dB holds the table; the curve holds the figure')],
 parts=[dict(mpn=m,v=v,rows=f"vout_V|3|{vo}|1|0 to 250 mA, 25 C; 2 % over temperature up to 100 mA\ncout_min_uF|9|{'0.22' if v==5 else '0.33'}//|1|0.68 or more when it sits over 2 cm away\nen_low_V|3|//{'0.3' if v<2 else '0.5'}|1|off\n"
   +('theta_ja_K_W|2|/245/|1|SOT-223\ntheta_jc_K_W|2|/15/|1|SOT-223' if 'ST' in m else 'theta_ja_K_W|2|/160/|1|SOIC-8\ntheta_jc_K_W|2|/25/|1|SOIC-8'),**({} if v>2 else dict(notes=['The 1.8 V part needs 2.5 V at the input, which limits it more than the dropout (note 3, p. 3).'])),
   **(dict(pins='VIN ON/OFF VOUT',tab='GND',pkg=('SOT-223 (case 318E)',13,SOT223_LANDS_ON,''),drawn='6.50 3.50 1.63') if 'ST' in m else dict(pins='IN GND GND ON/OFF NC GND GND OUT',pkg=('SOIC-8 (case 751)',15,dual(8,5.5,1.27,1.52,.6),'7.0 4.0 1.52 0.6 1.270'),body='4.80/5.00 3.80/4.00 1.35/1.75')))
  for m,v,vo in (('MC33375ST-1.8T3G',1.8,'1.782/1.80/1.818'),('MC33375ST-3.3T3G',3.3,'3.267/3.30/3.333'),('MC33375D-2.5G',2.5,'2.475/2.50/2.525'),('NCV33375D-5.0R2G',5.0,'4.950/5.00/5.05'))])
fam(file='ncp133',at='onsemi',maker='onsemi',family='NCP133',rev='June, 2024 - Rev. 8',body='1.20 1.20 0.37',pkg=('XDFN-6 1.2x1.2 (case 711AT)',10,dual(6,1.03,.4,.37,.24,pad=(.4,1.08)),'1.08 0.37 1.40 0.40 0.24'),
 summary='500 mA very low-dropout regulator with separate bias supply and enable, {out}, input from the output plus the dropout to 5.5 V',
 rows='''vin_V|4|//5.5|1|the minimum is VOUT plus the dropout
vbias_V|4|2.4//5.5|1|BIAS; at least VOUT + 1.40 V
vin_abs_max_V|3|-0.3//6|1|IN, BIAS, EN and ADJ
iout_max_A|4|500//|0.001|load of the accuracy row
line_regulation_mV_V|4|/0.01/|10*(V or .8)|IN from VOUT + 0.3 V to 5.0 V|%/V
load_regulation_mV_A|4|/1.5/|1/.499|1 to 500 mA|mV
dropout@0.15|4|/37/75|1|IN to OUT, output 3 % low
dropout@0.5|4|/140/250|1|IN to OUT, output 3 % low
bias_dropout_V|4|/1.1/1.5|1|500 mA, IN and BIAS together
quiescent_uA|4|/80/110|1|into BIAS, 2.7 V
shutdown_uA|4|/0.5/1|1|into BIAS and the same into IN, EN at 0.4 V or less
current_limit_A|4|550/800/1000|0.001|output 10 % low
psrr@1000|4|/70/|1|IN to OUT, 150 mA, VIN at least VOUT + 0.5 V; 80 from BIAS
en_high_V|4|0.9//|1|
en_low_V|4|//0.4|1|
tsd_C|4|/160/|1|temperature increasing
tj_abs_max_C|3|//150|1|the sheet recommends at most 125 C in use (p. 8)
theta_ja_K_W|3|/110/|1|2S2P board, 1 in2 of 1 oz copper
cout_min_uF|7|2.2//10|1|effective capacitance, ceramic''',
 figures=[at('dropout',5,0,(500.0069,199.9706),(500.01,118.8),'25 C, VOUT 1.0 V, VBIAS 2.7 V','Figure 4. VIN dropout voltage vs. IOUT',scale=(.001,1)),
  at('ground',5,5,(500.0017,139.9663),(500,85.025),'into BIAS; the curves between -40 and 125 C lie within 10 uA','Figure 9. BIAS pin current vs. IOUT',scale=(.001,1))],
 gaps=dict(cout_esr_mohm='the sheet asks for a ceramic capacitor and gives no number (p. 7)',psrr_vs_frequency='the sheet gives the rejection at 1 kHz only'),
 parts=[dict(mpn=f'NCP133AMX{n}TCG',v=v,pins=f"OUT {'NC' if v else 'ADJ'} EN BIAS GND IN GND",rows='vout_V|4|-1.5%,+1.5%|1|1 to 500 mA, -40 to 85 C' if v else 'vout_V|7|0.8//3.6|1|range that the divider can set\nreference_V|4|/0.800/|1|ADJ, 25 C; the output is within 1.5 % over load and temperature',
   **({} if v else dict(equations=dict(output_setting=dict(expr='V_OUT = 0.8*(1 + R1/R2), R1 from OUT to ADJ, R2 from ADJ to ground, R1 + R2 at most 100 kohm',loc='p. 7 Figure 13 and p. 8 table 1',check='R1 43.2 kohm, R2 49.9 kohm: 1.49 V (computed)')))))
  for n,v in (('090',.9),('120',1.2),('ADJ',None))])
fam(file='ncp565',at='onsemi',maker='onsemi',family='NCP565',rev='June, 2024 - Rev. 20',
 summary='1.5 A bipolar low-dropout regulator with fast transient response, {out}, 2.5-9 V input, 1.5 mA ground current',
 rows='''vin_V|3|2.5//9|1|at least VOUT plus the dropout
vin_abs_max_V|3|//18|1|
iout_max_A|4|1.5//|1|load of the tables
load_regulation_mV_A|4|/0.03/|10*V/1.49|10 mA to 1.5 A|%
dropout@1.5|4|/0.9/1.3|1000|measured at an output of 2.5 V|V
ground@1.5|4|/1.5/3.0|1000|full load|mA
current_limit_A|4|1.6/3.3/|1|
psrr@120|4|/85/|1|1.5 A
psrr@1000|4|/75/|1|1.5 A
noise_uV|4|/38/|1|1.5 A, 100 Hz to 100 kHz, at an output of 1.2 V
tsd_C|4|/160/|1|
tj_max_C|3|-40//150|1|operating range
cout_min_uF|7|1.0//|1|10 uF is best for stability, 150 uF for the load step
cout_esr_mohm|7|50//2.5k|1|range over which the output capacitor may be chosen; the sheet prints 50 mohm to 2.5 ohm''',
 figures=[eyes('ground',5,'Figure 10','25 C','0:1610 0.15:1585 0.3:1567 0.6:1541 0.9:1521 1.2:1503 1.5:1488',('linear',0,1.5),('linear',1350,1800),uncertainty='read by eye from the figure, about 5 uA'),
  eyes('psrr',6,'Figure 11','VOUT 0.9 V in the table of the sheet, 1.5 A','10:88 100:86.5 150:83 500:81 1000:72 10000:52 100000:37 200000:35.5 700000:22 1000000:22',*HZ(10,1e6),uncertainty=BYEYE),
  at('esr_max',6,1,(1500.0141,1003.4827),(1494.6,5.1195),'VOUT 3.3 V, 10 uF; stable below the curve','Figure 12. output capacitor ESR stability vs. output current',scale=(.001,1))],
 gaps=dict(line_regulation_mV_V='0.03 % typical at 10 mA (p. 4), without the input range',dropout_vs_current='the figure shows it against temperature at two loads only',quiescent_uA='the table gives the ground current at full load only; Figure 10 shows about 1.6 mA at no load'),
 parts=[dict(mpn=m,v=v,rows=f'vout_V|4|{vo}|1|10 mA to 1.5 A, VIN up to 9.0 V, -10 to 105 C; 3 % from -40 to 125 C\n'+('theta_ja_K_W|3|/107/|1|SOT-223, 50 mm2 of 1 oz copper' if 'ST' in m else 'theta_jc_K_W|3|/3/|1|D2PAK\ntheta_ja_K_W|3|/83/|1|D2PAK of 5 leads, 100 mm2 of 1 oz copper'),
   **(dict(pins='GND OUT IN',tab='OUT',pkg=('SOT-223 (case 318E)',14,SOT223_LANDS_ON,''),drawn='6.50 3.50 1.63') if 'ST' in m else dict(pins='IN GND OUT',tab='GND',pkg=D2PAK3(12),body='9.804/10.236 9.042/9.347 4.318/4.572')))
  for m,v,vo in (('NCP565ST12T3G',1.2,'1.176/1.2/1.224'),('NCP565D2T33R4G',3.3,'3.234/3.3/3.366'),('NCV565D2T12R4G',1.2,'1.176/1.2/1.224'))])
fam(file='ncp5662',at='onsemi',maker='onsemi',family='NCV5662',rev='June, 2024 - Rev. 17',pins='EN IN GND OUT ADJ',tab='GND',drawn='10.02 9.19 4.44',
 pkg=('TO-263-5 (D2PAK-5, case 936A-02)',14,[*[[str(i+1),-6.485,(i-2)*1.702,3.05,1.016] for i in range(5)],['TAB',3.82,0,8.38,10.49]],''),
 summary='2 A automotive bipolar low-dropout regulator with enable and fast transient response, {out} from 0.9 V, 2-9 V input',
 rows='''vin_V|4|2//9|1|at least VOUT plus the dropout
vin_abs_max_V|4|//18|1|
iout_max_A|5|2.0//|1|peak output current limit, minimum
vout_V|1|0.9//|1|the sheet gives no upper limit of the setting range
reference_V|5|/0.9/|1|ADJ; within 1 % at 25 C and 2 % from -40 to 150 C, 10 mA to 2 A
dropout@2|5|/1.0/1.3|1000||V
ground@2|5|/1.3/3.0|1000|full load|mA
shutdown_uA|5|/10/300|1|disabled
current_limit_A|5|2.0/3.0/|1|minimum of the peak current, typical internal limit
psrr@120|5|/70/|1|
psrr@1000|5|/65/|1|
noise_uV|5|/26/|1|
en_high_V|5|1.3//|1|voltage increasing
en_low_V|5|//0.3|1|voltage decreasing
tsd_C|1|/160/|1|thermal shutdown protection
tj_abs_max_C|4|//150|1|absolute maximum
theta_ja_K_W|4|/45/|1|D2PAK, 1 in2 of 1 oz copper
theta_jc_K_W|4|/5.0/|1|D2PAK
cout_min_uF|11|10//|1|the sheet asks for more than this
cout_esr_mohm|11|50//300|1|10 mA to 2 A''',
 figures=[at('dropout',7,1,(2.,1.3001),(2,.96723),'VOUT 1.5 V','Figure 6. 1.5 V dropout voltage vs. output current',scale=(1,1000)),
  eyes('psrr',8,'Figure 15','VIN 4.0 V, VOUT 0.9 V, 1.0 A, 1 uF, 25 C','100:74 1000:74.5 5000:73.5 10000:70 30000:57 100000:40 200000:37 1000000:14',*HZ(100,1e6),uncertainty=BYEYE)],
 gaps=dict(line_regulation_mV_V='0.03 % typical from VOUT + 1.5 V to 7 V (p. 5): in mV/V it depends on the output that is set',load_regulation_mV_A='0.03 % typical from 10 mA to 2 A (p. 5): in mV/A it depends on the output that is set',quiescent_uA='the table gives the ground current at 2 A only and calls it independent of load'),
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='At 1 kHz the table on p. 5 gives 65 dB typical, Figure 15 on p. 8 shows about 74 dB at 1 A.',used='psrr_dB holds the table; the curve holds the figure')],
 parts=[dict(mpn='NCV5662DSADJR4G',v=None,equations=dict(output_setting=dict(expr='R1 = R2*(V_OUT/V_REF - 1), R1 from OUT to ADJ, R2 from ADJ to ground, V_REF 0.9 V',loc='p. 11 adjustable output operation',check='R1 = 2*R2: 2.7 V (computed)')))])

fam(file='ncp3335a',at='onsemi',maker='onsemi',family='NCP3335A',rev='January, 2026 - Rev. 6',
 summary='500 mA bipolar low-dropout regulator with noise-reduction pin, shutdown and reverse-bias protection, {out}, 2.6-12 V input',
 rows='',
 figures=[eyes('psrr',17,'Figure 23','VOUT 2.5 V, 500 mA, 10 uF, 25 C','10:77.5 150:77.5 300:67 1000:55 3000:45 8000:38 20000:37 40000:35 70000:28 100000:19',*HZ(10,1e5),uncertainty=BYEYE)],
 gaps=dict(psrr_dB='the tables have no row; Figure 23 (p. 17) shows it for a 2.5 V output',dropout_vs_current='the table gives maxima only; the figures show it against temperature'),
 parts=[dict(mpn=m,v=v,pins=pins.format('SENSE' if v else 'ADJ'),pkg=pk,drawn=b,rows=f'''vin_V|1|2.6//12|1|supply range; VOUT plus the dropout
vin_abs_max_V|4|-0.3//16|1|
iout_max_A|{p}|500//|0.001|minimum of the peak output current
line_regulation_mV_V|{p}|/0.04/|1|0.1 mA, VIN up to 12 V
load_regulation_mV_A|{p}|/0.04/|1000|0.1 to 500 mA|mV/mA
dropout@0.0001|{p}|//10|1|output 3 % low
dropout@0.05|{p}|//110|1|output 3 % low
dropout@0.3|{p}|//230|1|output 3 % low
dropout@0.5|{p}|//340|1|output 3 % low; 260 typical on p. 1
ground@0.0001|{p}|//190|1|
ground@0.05|{p}|/0.8/2.5|1000||mA
ground@0.3|{p}|/4.6/7.5|1000||mA
ground@0.5|{p}|/9.0/14|1000|above 0 C|mA
shutdown_uA|{p}|/0.07/1.0|1|SD at 0 V
current_limit_A|{p}|500/700/{800 if v else 860}|0.001|peak output current, Figure 16
current_short_A|{p}|//900|0.001|output at 0 V{'' if v else ', set to 3.3 V or less'}
noise_uV|{p}|/{'46' if v else '26'}/|1|10 nF at NR, 500 mA, 10 Hz to 100 kHz; {69 if v else 38} without it
en_high_V|{p}|2.0//|1|SD, on
en_low_V|{p}|//0.4|1|SD, off
tsd_C|{p}|/160/|1|
tj_abs_max_C|4|-40//150|1|absolute maximum
theta_ja_K_W|4|/{ja}/|1|{'Micro8, 174 with 1 in2' if ja==264 else 'DFN10, minimum pad; 66 with 1 in2'} of 2 oz copper
cout_min_uF|18|1.0//|1|any type of capacitor
cout_esr_mohm|18|//5.0|1000|no minimum|ohm
'''+('vout_V|6|3.270/3.3/3.330|1|0.1 to 500 mA, VIN 3.7 to 7.3 V, 25 C; 1.5 % from -40 to 125 C' if v else 'vout_V|18|1.25//10|1|range that the divider can set\nreference_V|13|1.239/1.25/1.261|1|ADJ, 0.1 to 500 mA, 25 C; 1.5 % from -40 to 125 C'),
   **({} if v else dict(equations=dict(output_setting=dict(expr='V_OUT = 1.25*(1 + R1/R2) + I_ADJ*R2, R1 from OUT to ADJ, R2 from ADJ to ground, 10 to 100 uA through the divider',loc='p. 18 eq. 1',check='R1 36 kohm, R2 27 kohm: 2.92 V (computed; the sheet prints 2.91 V)')))))
  for m,v,p,pins,pk,b,ja in (
   ('NCP3335ADM330R2G',3.3,6,'OUT OUT {} GND NR SD IN IN',('VSSOP-8 (Micro8, case 846A-02)',22,dual(8,4.45,.65,.8,.48),''),'3.0 3.0 1.1',264),
   ('NCP3335ADMADJR2G',None,13,'OUT OUT {} GND NR SD IN IN',('VSSOP-8 (Micro8, case 846A-02)',22,dual(8,4.45,.65,.8,.48),''),'3.0 3.0 1.1',264),
   ('NCP3335AMN330R2G',3.3,6,'OUT OUT {} GND NC NC NR SD IN IN GND',('DFN-10 3x3 (case 485C)',21,dual(10,2.75,.5,.55,.3,pad=(1.9,2.64)),''),'3.0 3.0 0.9',215))])

_64SOT = ('SOT-223 (case 318E)',1,None,'the sheet has no package drawing or land pattern for SOT-223')
fam(file='ncv4264',at='onsemi',maker='onsemi',family='NCV4264',rev='November, 2018 - Rev. 4',
 summary='100 mA automotive low-dropout regulator, {out}, up to 45 V input',
 rows='''vin_V|2|4.5//45|1|operating range; the output accuracy holds up to 28 V
vin_abs_max_V|2|-42//45|1|DC
iout_max_A|3|//100|0.001|range of the output accuracy
load_regulation_mV_A|3|/5.0/40|1000/95|5 to 100 mA|mV
quiescent_uA|3|/100/400|1|1 mA load
ground@0.001|3|/100/400|1|1 mA
ground@0.1|3|/4/15|1000|100 mA|mA
current_limit_A|3|150//500|0.001|output 0.3 to 0.5 V low
current_short_A|3|40//500|0.001|output at 0 V
psrr@100|3|/67/|1|0.5 V ripple
tsd_C|3|150//200|1|by design, not tested
tj_max_C|2|-40//150|1|operating range''',
 gaps=dict(en_high_V='the part has no enable pin',noise_uV='the sheet gives no output noise',psrr_vs_frequency='the sheet gives one value at 100 Hz and no curve'),
 parts=[dict(mpn=m,v=v,pkg=pk,pins=pins,rows=f'theta_ja_K_W|3|//{ja}|1|100 mm2 of 1 oz copper\n'+
   ('''vout_V|3|4.900/5.000/5.100|1|5 to 100 mA, VIN 6 to 28 V, TJ -40 to 150 C
line_regulation_mV_V|3|/5.0/30|1/22|VIN 6 to 28 V, 5 mA|mV
dropout@0.1|3|/275/500|1|output 100 mV low
cout_min_uF|3|10//|1|1 to 100 mA
cout_esr_mohm|3|//9.0|1000|output capacitor, 1 to 100 mA|ohm''' if v==5 else '''vout_V|3|3.234/3.300/3.366|1|5 to 100 mA, VIN 4.5 to 28 V, TJ -40 to 150 C
line_regulation_mV_V|3|/5.0/30|1/23.5|VIN 4.5 to 28 V, 5 mA|mV
dropout@0.1|3|//1.266|1000|the 4.5 V minimum input less the lowest output|V
cout_min_uF|3|22//|1|1 to 100 mA
cout_esr_mohm|3|//16|1000|output capacitor, 1 to 100 mA|ohm'''),
  figures=[at('dropout',4,1,(199.4825,.45),(149.69,.30527),'25 C','Figure 5. dropout voltage vs. output load',scale=(.001,1000)),
   at('ground',5,1,(200.0005,14.0078),(149.93,10.485),'VIN 13.5 V, 25 C','Figure 7. current consumption vs. output current',scale=(.001,1000))] if v==5 else
   [at('ground',7,3,(149.9636,10.0068),(149.61,7.6614),'25 C','Figure 16. quiescent current vs. output current',scale=(.001,1000))],**x)
  for m,v,pk,pins,ja,x in (
   ('NCV4264ST50T3G',5.0,_64SOT,'VIN GND VOUT',99,dict(tab='GND')),
   ('NCV4264ST33T3G',3.3,_64SOT,'VIN GND VOUT',99,dict(tab='GND')),
   ('NCV4264D50R2G',5.0,('SOIC-8 (case 751)',11,dual(8,5.5,1.27,1.52,.6),'7.0 4.0 1.52 0.6 1.270'),'VOUT NC NC GND NC NC NC VIN',162,dict(body='4.80/5.00 3.80/4.00 1.35/1.75')))])

fam(file='ncp705',at='onsemi',maker='onsemi',family='NCP705',rev='July, 2024 - Rev. 9',drawn='2.00 2.00 0.75',
 pkg=('WDFN-6 2x2 (case 511BR)',20,dual(6,1.85,.65,.45,.4,pad=(1.12,1.72)),''),
 summary='500 mA low-noise low-dropout regulator with enable and output discharge, {out}, 13 uA quiescent current',
 rows='''vin_V|4|2.5//5.5|1|at least the output plus the dropout
vin_abs_max_V|3|-0.3//6|1|IN
iout_max_A|4|//500|0.001|range of the output accuracy
line_regulation_mV_V|4|/750/|0.001|VIN from VOUT + 0.5 V to 5.5 V, 10 mA; 550 uV/V up to 4.5 V|uV/V
load_regulation_mV_A|4|/12/|1|0 to 500 mA|uV/mA
dropout@0.5|4|/230/350|1|2.8 V output, 100 mV low
current_limit_A|4|510/750/950|0.001|output at 90 %
quiescent_uA|4|/13/25|1|no load
ground@0|4|/13/25|1|no load
ground@0.5|4|/260/|1|500 mA
shutdown_uA|4|/0.12/|1|EN at 0.4 V or less, 25 C; 2 uA at most from -40 to 85 C with VIN 2.0 to 4.5 V and EN at 0 V
en_high_V|4|0.9//|1|voltage increasing
en_low_V|4|//0.4|1|voltage decreasing
psrr@100|4|/73/|1|2.8 V output, VIN 3.8 V, 500 mA
psrr@1000|4|/71/|1|2.8 V output, VIN 3.8 V, 500 mA
psrr@10000|4|/56/|1|2.8 V output, VIN 3.8 V, 500 mA
noise_uV|4|/12/|1|rms, 100 Hz to 100 kHz, 2.5 V output, 500 mA
turn_on_us|4|/150/|1|1 uF, from EN to 98 % of the output
tsd_C|4|/160/|1|temperature rising
tj_max_C|4|-40//125|1|range of the limits; absolute maximum 150
theta_ja_K_W|3|/116.5/|1|645 mm2 of 1 oz copper
cout_min_uF|1|1//|1|ceramic
cout_esr_mohm|17|//900|1|output capacitor''',
 figures=[at('esr_max',12,2,(499.9923,99.9555),(499.99,.86145),'1 uF; stable below the curve','Figure 41. output capacitor ESR vs. output current',scale=(.001,1))],
 parts=[
  dict(mpn='NCP705MT33TCG',v=3.3,pins='OUT NC GND EN NC IN GND',rows='vout_V|4|-2%,+2%|1|0 to 500 mA, VIN from VOUT + 0.5 V to 5.5 V, TJ -40 to 125 C',
   figures=[at('dropout',8,0,(498.435,320.6589),(498.43,168.73),'VOUT 3.3 V, 25 C','Figure 15. dropout voltage vs. output current',scale=(.001,1)),
    at('ground',7,2,(499.9425,300.4901),(496.49,260.72),'VOUT 3.3 V, VIN 3.8 V','Figure 11. ground current vs. output current',scale=(.001,1)),
    eyes('psrr',11,'Figure 37','VOUT 3.3 V, VIN 4.3 V, 500 mA, 1 uF','10:55 40:71 130:93 200:84 1000:72 2000:66 10000:52 100000:36.5 300000:27 800000:18 2000000:35 10000000:19',*HZ(10,1e7),uncertainty=BYEYE)],
   doubts=[dict(kind='figure',keys=['dropout_vs_current','dropout_mV'],says='The table on p. 4 gives 230 mV typical at 500 mA for a 2.8 V output, Figure 15 on p. 8 shows about 169 mV for 3.3 V at 25 C.',used='both, each with its condition')]),
  dict(mpn='NCP705MT18TCG',v=1.8,pins='OUT NC GND EN NC IN GND',rows='vout_V|4|-2%,+2%|1|0 to 500 mA, VIN 2.5 to 5.5 V, TJ -40 to 125 C',
   figures=[at('psrr',11,2,(9987.9869,79.9843),(9988,19.671),'VOUT 1.8 V, VIN 2.8 V, 500 mA, 1 uF','Figure 35. power supply rejection ratio',scale=(1000,1))],
   gaps=dict(dropout_vs_current='the curves are for 2.5 and 3.3 V outputs; at 1.8 V the 2.5 V minimum input already exceeds the dropout')),
  dict(mpn='NCP705MTADJTCG',v=None,pins='OUT ADJ GND EN NC IN GND',rows='vout_V|4|0.8//5.5|1|range that the divider can set; the upper end less the dropout\nreference_V|4|/0.8/|1|2 % either way at 10 mA',
   equations=dict(output_setting=dict(expr='V_OUT = 0.8*(1 + R1/R2), R1 from OUT to ADJ, R2 from ADJ to ground',loc='p. 17',check='R1 256 kohm, R2 82 kohm: 3.30 V, as in Table 5')))])


fam(file='ncp600',at='onsemi',maker='onsemi',family='NCP600',rev='February, 2026 - Rev. 12',drawn='2.850/3.150 1.350/1.650 0.900/1.100',
 pkg=('SOT-23-5 (TSOP-5, case 483)',15,dual(5,2.4,.95,1.0,.7,left=3),''),
 summary='150 mA low-noise low-dropout regulator with enable, {out}, 1.75-6 V input',
 rows='''vin_V|3|1.75//6|1|at least the output plus the dropout
vin_abs_max_V|2|-0.3//6.5|1|
iout_max_A|3|//150|0.001|operating range
psrr@120|3|/62/|1|1 to 150 mA, VIN 1 V above the output
psrr@1000|3|/55/|1|1 to 150 mA, VIN 1 V above the output
psrr@10000|3|/38/|1|1 to 150 mA, VIN 1 V above the output
noise_uV|3|/50/|1|10 Hz to 100 kHz
shutdown_uA|4|/0.01/1.0|1|ENABLE at 0 V, VIN 6 V, -40 to 85 C
en_high_V|4|0.9//|1|voltage increasing
en_low_V|4|//0.4|1|voltage decreasing
turn_on_us|4|/15/25|1|ENABLE from 0 V to VIN
tsd_C|4|/175/|1|
tj_abs_max_C|2|//150|1|absolute maximum; the limits hold for an ambient of -40 to 125 C
theta_ja_K_W|2|/215/|1|TSOP-5, 645 mm2 of 1 oz copper
cout_min_uF|11|1.0//|1|ceramic or tantalum; no minimum series resistance''',
 figures=[at('esr_max',10,0,(149.996,10.0357),(149.62,1.8453),'VOUT 1.25 V, 1 to 10 uF; stable below the curve; the 5.0 V curve lies higher','Figure 30. output stability with output capacitor ESR',scale=(.001,1))],
 parts=[
  dict(mpn='NCP600SN330T1G',v=3.3,pins='VIN GND ENABLE NC VOUT',
   rows='vout_V|3|3.234//3.366|1|1 to 150 mA, VIN 3.8 to 6.0 V, -40 to 125 C\nload_regulation_mV_A|3|/2.0/30|1000/149|1 to 150 mA|mV\ndropout@0.15|4|/75/125|1|output 2 % low\ncurrent_short_A|4|300/550/800|0.001|output at 0 V\nquiescent_uA|4|/145/180|1|1 to 150 mA\nground@0.15|4|/145/180|1|1 to 150 mA',
   gaps=dict(line_regulation_mV_V='1.0 mV typical, 10 mV at most (p. 3); the input range of the row, 1.75 to 6.0 V, starts below this output',dropout_vs_current='the figures show it against temperature'),
   figures=[eyes('psrr',9,'Figure 29','VOUT 3.3 V, VIN 4.3 V, 1 to 150 mA, 1 uF','100:60 300:57.5 1000:52 2000:48 5000:40 10000:33.5 20000:27.5 40000:28 100000:21',*HZ(100,1e5),uncertainty=BYEYE)]),
  dict(mpn='NCP600SNADJT1G',v=None,pins='VIN GND ENABLE ADJ VOUT',
   rows='vout_V|3|1.25//5.0|1|setting range\nreference_V|3|1.231/1.250/1.269|1|ADJ tied to the output, 1 to 150 mA, VIN 1.75 to 6.0 V, -40 to 125 C\nline_regulation_mV_V|3|/1.0/10|1/4.25|1.25 V output, VIN 1.75 to 6.0 V, 1 mA|mV\nload_regulation_mV_A|3|/2.0/15|1000/149|1.25 V output, 1 to 150 mA|mV\ndropout@0.15|3|/175/250|1|1.25 V output; 75 typical, 125 at most from 2.8 to 5.0 V\ncurrent_short_A|3|300/550/800|0.001|output at 0 V\nquiescent_uA|4|/100/135|1|1 to 150 mA, 1.25 V output\nground@0.15|4|/100/135|1|1 to 150 mA, 1.25 V output',
   gaps=dict(dropout_vs_current='the figures show it against temperature'),
   figures=[at('ground',8,3,(150.0145,106.0006),(149.73,100.96),'VOUT 1.25 V, VIN 1.75 V','Figure 22. ground current vs. output current',scale=(.001,1)),
    eyes('psrr',9,'Figure 29','VOUT 1.25 V, VIN 2.25 V, 1 to 150 mA, 1 uF','100:69 300:66 1000:59.5 2000:54 5000:46.5 10000:40 20000:32 30000:28.5 40000:28.5 100000:22',*HZ(100,1e5),uncertainty=BYEYE)],
   equations=dict(output_setting=dict(expr='V_OUT = 1.250*(1 + R1/R2) + I_ADJ*R1, R1 from OUT to ADJ, R2 from ADJ to ground',loc='p. 12 eq. 1',check='R1 = R2, no ADJ current: 2.5 V (computed)')))])

fam(file='ncp4640',at='onsemi',maker='onsemi',family='NCP4640',rev='February, 2011 - Rev. 1',pins='VOUT GND CE GND VIN',tab='GND',body='4.40/4.60 2.40/2.60 1.40/1.60',
 pkg=('SOT-89-5 (case 528AB)',16,None,'the middle land of the drawing is not a rectangle'),
 summary='50 mA low-dropout regulator with enable for up to 36 V input, {out}, 9 uA quiescent current',
 rows='''vin_V|4|4//36|1|
vin_abs_max_V|3|-0.3//50|1|60 V for 200 ms
iout_max_A|4|50//|0.001|VIN 3 V above the output
vout_V|4|0.98x,1.02x|1|1 mA, VIN 3 V above the output, 25 C; 100 ppm/K typical
line_regulation_mV_V|4|/0.05/0.20|10*V|VIN from 1.5 V above the output to 36 V, 1 mA|%/V
quiescent_uA|4|/9/20|1|no load, VIN 3 V above the output
shutdown_uA|4|/0.1/1|1|CE at 0 V, VIN 36 V
current_short_A|4|/50/|0.001|output at 0 V
en_high_V|4|1.5//|1|CE
en_low_V|4|//0.3|1|CE
tsd_C|4|/150/|1|released at 125 C
tj_abs_max_C|3|-40//150|1|absolute maximum
theta_ja_K_W|3|/111/|1|SOT-89-5
psrr@1000|4|/30/|1|2.0 V output, VIN 5.0 V, 30 mA
noise_uV|4|/80/|1|rms, 2.0 V output, 30 mA, 10 Hz to 100 kHz''',
 gaps=dict(cout_min_uF='the sheet says that it is stable without an output capacitor and recommends 100 nF to 10 uF (p. 15)',cout_esr_mohm='the sheet gives no limits (p. 15)',ground_current_vs_current='the figures show the supply current against temperature and input voltage'),
 parts=[
  dict(mpn='NCP4640H033T1G',v=3.3,rows='load_regulation_mV_A|4|/10/25|1000/39|1 to 40 mA|mV',
   
   gaps=dict(dropout_vs_current='the figures are for the 8 and 12 V versions',dropout_mV='below 3.7 V the sheet gives a formula, 4 V minimum input less the output, 0.7 V here (p. 4, note 3)'),
   figures=[eyes('psrr',7,'Figure 20','VOUT 3.3 V, VIN 6.3 V, 30 mA','10:67 30:57 100:46.5 300:37 1000:27 3000:18 10000:9.5 20000:6.5 40000:6.5 100000:10 300000:19',*HZ(10,3e5),uncertainty=BYEYE)],
   doubts=[dict(kind='figure',keys=['psrr_vs_frequency'],says='Figures 20 and 21 (p. 7 and 8) carry the same title, 3.3 V version with 6.3 V input, and different curves; Figure 21 probably belongs to a higher voltage.',used='Figure 20')]),
  dict(mpn='NCP4640H120T1G',v=12.0,rows='load_regulation_mV_A|4|/20/35|1000/39|1 to 40 mA; the row is headed 5.0 V to less than 12.0 V|mV\ndropout@0.02|4|/0.20/0.35|1000|the row is headed 5.0 V to less than 12.0 V|V',
   doubts=[dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 20 mA the table on p. 4 gives 200 mV typical, Figure 8 on p. 5 shows about 76 mV at 25 C.',used='dropout_mV holds the table; the curve holds the figure')],
   gaps=dict(psrr_vs_frequency='no figure is titled for the 12 V version'),
   figures=[eyes('dropout',5,'Figure 8','VOUT 12 V, 25 C','0.002:13 0.008:24.3 0.01:31 0.017:65.5 0.02:75.5 0.029:117 0.035:151 0.04:174 0.05:218',('linear',0,.05),('linear',0,1500),uncertainty='points of the vector curve; a ripple of about 5 mV near 5 mA is left out')])])

fam(file='ncp59150',at='onsemi',maker='onsemi',family='NCP59150',rev='June, 2024 - Rev. 3',tab='GND',drawn='9.804/10.236 9.042/9.347 4.318/4.572',
 pkg=('TO-263-5 (D2PAK-5, case 936A-02)',12,[*[[str(i+1),-6.485,(i-2)*1.702,3.05,1.016] for i in range(5)],['TAB',3.82,0,8.38,10.49]],''),
 summary='1.5 A low-dropout regulator with enable and reverse-current protection, {out}, 2.24-13.5 V input',
 rows='''vin_V|3|2.24//13.5|1|at least the output plus the dropout
vin_abs_max_V|3|0//18|1|
iout_max_A|4|//1.5|1|range of the output accuracy
dropout@0.75|4|/175/350|1|output 2 % low
dropout@1.5|4|/300/500|1|output 2 % low
ground@1.5|4|/40/80|1000|the maximum from -40 to 125 C, 60 at 25 C|mA
shutdown_uA|4|/1.0/5.0|1|EN at 0.5 V or less
current_short_A|4|/2.0/3.0|1|output at 0 V
en_high_V|4|1.8//|1|
en_low_V|4|//0.8|1|
tj_max_C|3|-40//125|1|
theta_ja_K_W|4|/52/|1|D2PAK-5, 100 mm2 of 2 oz copper
theta_jc_K_W|4|/2.1/|1|D2PAK-5
cout_min_uF|8|47//|1|ceramic; at least 5 mA of load''',
 figures=[at('dropout',5,0,(1.5,499.7145),(1.5,313.51),'VOUT 2.5 V, 25 C','Figure 4. dropout voltage vs. output current',scale=(1,1)),
  at('ground',5,4,(1.5,29.9922),(1.5,25.178),'VOUT 1.24 V','Figure 8. ground current vs. output current',scale=(1,1000)),
  at('psrr',7,2,(1002.4205,80.),(995.87,23.255),'VOUT 2.5 V, VIN 3.5 V, 1.5 A, 47 uF','Figure 18. PSRR vs. frequency',scale=(1000,1))],
 gaps=dict(cout_esr_mohm='the part is made for ceramic capacitors; the sheet gives no limits (p. 8)',psrr_dB='the tables have no row; Figure 18 (p. 7) shows it',noise_uV='the sheet gives no output noise',quiescent_uA='the table gives the ground current at 1.5 A only; Figure 8 (p. 5) shows about 1 mA near no load'),
 doubts=[dict(kind='figure',keys=['ground_current_vs_current'],says='At 1.5 A the table on p. 4 gives 40 mA typical, Figure 8 on p. 5 shows about 25 mA for a 1.24 V output.',used='both curves are kept')],
 parts=[
  dict(mpn='NCP59151DS33R4G',v=3.3,pins='EN VIN GND VOUT FLG',rows='vout_V|4|-2.5%,+2.5%|1|10 mA to 1.5 A, VIN 4.3 to 13.5 V, -40 to 125 C\nline_regulation_mV_V|4|/0.02/0.5|33/9.2|VIN 4.3 to 13.5 V, 10 mA|%\nload_regulation_mV_A|4|/0.2/1.0|33/1.49|10 mA to 1.5 A|%'),
  dict(mpn='NCP59152DSADJR4G',v=None,pins='EN VIN GND VOUT ADJ',rows='vout_V|4|1.240//|1|from the reference; the sheet gives no upper end\nreference_V|4|1.209/1.240/1.271|1|D2PAK, -40 to 125 C; 1.221 to 1.259 at 25 C',
   gaps=dict(line_regulation_mV_V='0.02 % typical, 0.5 % at most of the output from 1 V above it to 13.5 V (p. 4)',load_regulation_mV_A='0.2 % typical, 1.0 % at most of the output from 10 mA to 1.5 A (p. 4)'),
   equations=dict(output_setting=dict(expr='V_OUT = 1.24*(1 + R1/R2) + I_ADJ*R1, R1 from VOUT to ADJ, R2 from ADJ to ground',loc='p. 8 and 9',check='R1 = R2, no ADJ current: 2.48 V (computed)')))])


_SOT1212 = lambda page:('SOT-23-5 (case 1212)',page,dual(5,2.45,.95,.85,.56,left=3),'')
fam(file='ncp4624',at='onsemi',maker='onsemi',family='NCP4624',rev='August, 2017 - Rev. 3',pins='VIN GND CE NC VOUT',pkg=_SOT1212(16),drawn='2.90 1.65 1.45',
 summary='150 mA low-dropout regulator with enable, output discharge and reverse-current protection, {out}, 2 uA quiescent current',
 rows='''vin_abs_max_V|2|-0.3//12|1|
iout_max_A|3|150//|0.001|
vout_V|3|0.982x,1.018x|1|-40 to 85 C; 1 % at 25 C
line_regulation_mV_V|3|/0.02/0.20|10*V|VIN from 0.5 V above the output to the maximum, 1 mA|%/V
load_regulation_mV_A|3|/3/35|1000/149.9|0.1 to 150 mA, VIN 2 V above the output; size of the change, the sheet prints -35, -3 and 35|mV
quiescent_uA|3|/2.0/3.7|1|no load
shutdown_uA|3|/0.2/0.6|1|CE at 0 V, highest input voltage
current_short_A|3|/45/|0.001|output at 0 V
en_high_V|3|1.7//|1|CE
en_low_V|3|//0.8|1|CE
noise_uV|3|/105/|1|rms, 1.2 V output, 30 mA, 100 Hz to 100 kHz
tj_abs_max_C|2|-40//150|1|absolute maximum
theta_ja_K_W|3|/238/|1|SOT-23-5
cout_min_uF|13|100//|0.001|ceramic, enough for stable operation|nF''',
 gaps=dict(ground_current_vs_current='the figures show the quiescent current against input voltage only',cout_esr_mohm='Figures 42 to 44 (p. 14) show the whole range up to 100 ohm as stable, above a border of about 15 mohm; the text on p. 13 warns of a tantalum capacitor with a high series resistance'),
 parts=[dict(mpn='NCP4624DSN33T1G',v=3.3,rows='vin_V|4|2.5//9.8|1|the highest is the output plus 6.5 V (p. 3)\ndropout@0.15|3|/0.61/1.05|1000||V\npsrr@1000|3|/18/|1|3.3 V output, VIN 2.5 V above it, 50 mA',
   figures=[at('dropout',6,1,(149.703,.8011),(149.7,.55284),'VOUT 3.3 V, 25 C','Figure 16. dropout voltage vs. output current',scale=(.001,1000)),
    eyes('psrr',7,'Figure 22','VOUT 3.3 V, 50 mA','10:45 100:29 300:22.5 1000:16 2000:14 5000:13 10000:11.5 20000:8.5 40000:5.3 100000:11 300000:19 1000000:26',*HZ(10,1e6),uncertainty=BYEYE)]),
  dict(mpn='NCP4624DSN50T1G',v=5.0,rows='vin_V|3|2.5//11|1|at least the output plus the dropout\ndropout@0.15|3|/0.39/0.76|1000||V',
   gaps=dict(psrr_dB='the table gives 18 dB for a 3.3 V and 15 dB for a 5.5 V output at 1 kHz (p. 3), nothing for 5.0 V',psrr_vs_frequency='the figures are for 1.2, 3.3 and 5.5 V outputs',dropout_vs_current='the figures are for 1.2, 3.3 and 5.5 V outputs'))])

fam(file='ncp4688',at='onsemi',maker='onsemi',family='NCP4688',rev='October, 2019 - Rev. 1',pins='VIN GND CE NC VOUT',pkg=_SOT1212(13),drawn='2.90 1.65 1.45',
 summary='150 mA low-noise low-dropout regulator with enable and output discharge, {out}, 2-5.25 V input',
 rows='''vin_V|3|2.0//5.25|1|at least the output plus the dropout
vin_abs_max_V|2|//6|1|the sheet prints 0-6V
iout_max_A|3|150//|0.001|
line_regulation_mV_V|3|/0.02/0.10|10*V|VIN up to 5.0 V|%/V
load_regulation_mV_A|3|/0/14|1000/149|1 to 150 mA; size of the change, the sheet prints -14, 0 and 14|mV
quiescent_uA|3|/75/100|1|no load
shutdown_uA|3|/0.1/1.0|1|CE at 0 V, highest input voltage
current_short_A|3|/40/|0.001|output at 0 V
en_high_V|3|1.0//|1|CE
en_low_V|3|//0.4|1|CE
psrr@1000|3|/80/|1|30 mA, VIN 1.0 V above the output
psrr@10000|3|/75/|1|30 mA, VIN 1.0 V above the output
psrr@100000|3|/65/|1|30 mA, VIN 1.0 V above the output
noise_uV|3|/10/|1|rms, 30 mA, 10 Hz to 100 kHz
tj_abs_max_C|2|-40//150|1|absolute maximum
theta_ja_K_W|3|/238/|1|SOT-23-5
cout_min_uF|11|1.0//|1|ceramic, enough for stable operation''',
 gaps=dict(ground_current_vs_current='the figures show the quiescent current against input voltage and temperature'),
 parts=[
  dict(mpn='NCP4688DSN12T1G',v=1.2,rows='vout_V|3|-30mV,+30mV|1|-40 to 85 C; 20 mV at 25 C\ndropout@0.15|3|/0.39/0.80|1000||V',
   figures=[at('dropout',6,3,(150.1163,.4999),(149.79,.39352),'VOUT 1.2 V, 25 C','Figure 18. dropout voltage vs. output current',scale=(.001,1000)),
    eyes('psrr',7,'Figure 21','VOUT 1.2 V, VIN 2.2 V, 50 mA','100:87 1000:88 4000:89 10000:81 30000:74 60000:68 100000:62 200000:51 350000:45 600000:48 1000000:50',*HZ(100,1e6),uncertainty=BYEYE),
    eyes('esr_max',11,'Figure 42','VOUT 1.2 V, 1 uF; stable below the border, above about 15 mohm','0.004:10 0.02:5 0.1:5 0.13:10 0.15:10',('linear',0,.15),('log',.01,100),uncertainty='read by eye from the figure, about 15 %')]),
  dict(mpn='NCP4688DSN25T1G',v=2.5,rows='vout_V|3|0.985x,1.015x|1|-40 to 85 C; 1 % at 25 C\ndropout@0.15|3|/0.22/0.31|1000||V',
   figures=[at('dropout',6,4,(150.0112,.3),(149.72,.2132),'VOUT 2.5 V, 25 C','Figure 19. dropout voltage vs. output current',scale=(.001,1000)),
    eyes('psrr',7,'Figure 22','VOUT 2.5 V, VIN 3.5 V, 50 mA','100:81 500:81 1000:84 3000:84 10000:77.5 20000:73 50000:68 100000:62 200000:52 350000:47 600000:51 1000000:54',*HZ(100,1e6),uncertainty=BYEYE),
    eyes('esr_max',11,'Figure 43','VOUT 2.5 V, 1 uF; stable below the border, above about 15 mohm','0.004:10 0.02:5 0.035:5 0.06:3 0.07:3 0.095:5 0.13:10 0.15:10',('linear',0,.15),('log',.01,100),uncertainty='read by eye from the figure, about 15 %')]),
  dict(mpn='NCP4688DSN33T1G',v=3.3,rows='vout_V|3|0.985x,1.015x|1|-40 to 85 C; 1 % at 25 C\ndropout@0.15|3|/0.20/0.28|1000||V',
   gaps=dict(dropout_vs_current='the figures are for 1.2, 2.5 and 4.0 V outputs',psrr_vs_frequency='the figures are for 1.2, 2.5 and 4.0 V outputs',cout_esr_mohm='the figures are for 1.2, 2.5 and 4.0 V outputs'))])


fam(file='ncp59748',at='onsemi',maker='onsemi',family='NCP59748',rev='January, 2022 - Rev. 4',pins='IN IN PG BIAS EN GND SS FB OUT OUT GND',drawn='3.00 3.00 0.90',
 pkg=('DFN-10 3x3 (case 485C)',10,dual(10,2.75,.5,.55,.3,pad=(1.9,2.64)),''),
 summary='1.5 A low-dropout regulator with separate bias supply, programmable soft start, enable and power good, {out} 0.8-3.6 V, 0.8-5.5 V input',notes=BIAS_NOTES[:1],
 rows='''vin_V|1|0.8//5.5|1|IN; at least the output plus the dropout
vbias_V|4|2.7//5.5|1|BIAS
vin_abs_max_V|3|-0.3//6|1|IN and BIAS
vout_V|1|0.8//3.6|1|setting range
reference_V|4|0.796/0.8/0.804|1|FB, 25 C; output within 2 % at 50 mA to 1.5 A, BIAS 2.97 to 5.5 V
iout_max_A|4|//1.5|1|range of the output accuracy
line_regulation_mV_V|4|/0.03/|8|at an output of 0.8 V, VIN from 0.3 V above it to 5.5 V|%/V
load_regulation_mV_A|4|/0.09/|8|at an output of 0.8 V, 50 mA to 1.5 A|%/A
dropout@1.5|4|/60/165|1|IN to OUT, BIAS 3.25 V or more above OUT, output 3 % low
bias_dropout_V|4|/1.31/1.6|1|1.5 A, IN and BIAS together
quiescent_uA|4|/1/2|1000|into BIAS|mA
shutdown_uA|4|/1/50|1|EN at 0.4 V or less
current_limit_A|4|2.0//5.5|1|output at 80 %
psrr@1000|4|/60/|1|IN to OUT, 1.5 A, VIN 1.8 V, VOUT 1.5 V
psrr@300000|4|/30/|1|IN to OUT, 1.5 A, VIN 1.8 V, VOUT 1.5 V
soft_start_current_uA|4|/0.44/|1|out of SS, SS at 0.4 V
en_high_V|4|1.1//|1|
en_low_V|4|//0.4|1|
tsd_C|4|/165/|1|released at 140 C
tj_max_C|3|-40//125|1|
theta_ja_K_W|3|/41.5/|1|DFN10, simulated on a 2s2p board
theta_jc_K_W|3|/6.6/|1|DFN10, case bottom
cout_min_uF|8|2.2//|1|any type of capacitor''',
 figures=[at('dropout',5,4,(1.5003,60.0406),(1.5025,36.542),'25 C','Figure 7. VIN dropout voltage vs. IOUT',scale=(1,1)),
  eyes('psrr',7,'Figure 18','IN to OUT, VIN 1.8 V, BIAS 5 V, VOUT 1.2 V, 1.5 A, 10 uF, 25 C','10:72 100:76 1000:80 10000:79.5 30000:68 100000:52 300000:39 600000:39 1000000:33 10000000:7',*HZ(10,1e7),uncertainty=BYEYE)],
 gaps=dict(noise_uV='25 uV rms per volt of output, 100 Hz to 100 kHz, 1.5 A (p. 4): it depends on the output that is set',cout_esr_mohm='the sheet asks for no limit: stable with any type and value from 2.2 uF (p. 8)',ground_current_vs_current='the figure shows the BIAS current, 1.2 to 1.3 mA over the whole load range'),
 doubts=[dict(kind='figure',keys=['psrr_dB','psrr_vs_frequency'],says='At 1 kHz and 1.5 A the table on p. 4 gives 60 dB for a 1.5 V output, Figure 18 on p. 7 shows about 80 dB for a 1.2 V output.',used='psrr_dB holds the table; the curve holds the figure'),
  dict(kind='figure',keys=['dropout_mV','dropout_vs_current'],says='At 1.5 A the table on p. 4 gives 60 mV typical, Figure 7 on p. 5 shows about 37 mV at 25 C.',used='dropout_mV holds the table; the curve holds the figure')],
 parts=[dict(mpn='NCP59748MN1ADJTBG',v=None,equations=dict(output_setting=dict(expr='V_OUT = 0.8*(1 + R1/R2), R1 from OUT to FB, R2 from FB to ground',loc='p. 9 table 7',check='R1 3.57 kohm, R2 1.15 kohm: 3.28 V (computed); the table has them for 3.3 V')))])

fam(file='ncp706',at='onsemi',maker='onsemi',family='NCP706',rev='May, 2016 - Rev. 8',pins='OUT OUT NC SNS GND EN IN IN GND',drawn='1.60 1.20 0.375',
 pkg=('XDFN-8 1.6x1.2 (case 711AS)',16,dual(8,1.05,.4,.35,.26,pad=(.44,1.44)),''),
 summary='1 A low-dropout regulator of 1 % accuracy with enable and output sense, {out}, 2.4-5.5 V input',
 rows='''vin_V|7|2.4//5.5|1|at least the output plus the dropout
vin_abs_max_V|3|-0.3//6|1|IN
vout_V|7|2.97/3.0/3.03|1|0 to 1 A, VIN 3.3 to 4.5 V, TJ -40 to 125 C
iout_max_A|7|//1|1|range of the output accuracy
line_regulation_mV_V|7|/2/|1/1.2|VIN 3.3 to 4.5 V, 10 mA|mV
load_regulation_mV_A|7|/2/|1|0 to 1 A, VIN 3.3 V|mV
dropout@1|7|/155/230|1|output 90 mV low
current_limit_A|7|1.1//|1|output at 90 %
quiescent_uA|7|/170/230|1|no load
ground@0|7|/170/230|1|no load
ground@1|7|/200/|1|1 A
shutdown_uA|7|/0.1/1|1|EN at 0 V, VIN 2.0 to 5.5 V
en_high_V|7|0.9//|1|voltage increasing
en_low_V|7|//0.4|1|voltage decreasing
turn_on_us|7|/150/|1|4.7 uF, from EN to 98 % of the output
psrr@100|7|/65/|1|0.5 A, VIN 3.5 V, 4.7 uF
psrr@1000|7|/58/|1|0.5 A, VIN 3.5 V, 4.7 uF
psrr@10000|7|/52/|1|0.5 A, VIN 3.5 V, 4.7 uF
noise_uV|7|/300/|1|rms, 100 Hz to 100 kHz, 0.5 A, VIN 4.0 V
tsd_C|7|/160/|1|temperature rising
tj_max_C|7|-40//125|1|range of the limits; absolute maximum 150
theta_ja_K_W|3|/160/|1|XDFN8
cout_min_uF|15|1//|1|the 3.0 V version; ceramic''',
 figures=[at('dropout',10,5,(1,200.0376),(1,150.53),'VOUT 3.0 V, 25 C','Figure 20. dropout voltage vs. output current',scale=(1,1)),
  at('ground',9,5,(.9999,260.0277),(.99993,208.59),'VOUT 3.0 V, VIN 4.0 V, 25 C','Figure 14. ground current vs. output current',scale=(1,1)),
  at('psrr',12,0,(999.7561,80.007),(999.76,18.7),'VOUT 3.0 V, VIN 3.5 V, 500 mA, 1 uF, 25 C','Figure 27. PSRR vs. frequency and output current',scale=(1000,1))],
 gaps=dict(cout_esr_mohm='the sheet gives no number; it warns of tantalum capacitors with a large series resistance (p. 15)'),
 parts=[dict(mpn='NCP706MX300TAG',v=3.0)])

fam(file='ncp571',at='onsemi',maker='onsemi',family='NCP571',rev='November, 2025 - Rev. 6',pins='VOUT NC GND EN NC VIN NC',drawn='2.00 2.20 0.90',
 pkg=('DFN-6 2x2.2 (case 506BA)',12,dual(6,1.92,.65,.58,.35,pad=(.96,1.36)),''),
 summary='150 mA low-quiescent-current regulator with enable, {out}, up to 12 V input, 4 uA quiescent current',
 rows='''vin_V|1|//12|1|maximum operating voltage; the sheet gives no lower end and tests at 3.0 V
vin_abs_max_V|2|0//12|1|
vout_V|3|1.152/1.2/1.248|1|10 mA, -40 C to the highest ambient; 1.164 to 1.236 at 25 C
iout_max_A|3|150//|0.001|VIN 3.0 V, output 3 % low
line_regulation_mV_V|3|/10/30|1/9.8|VIN 2.2 to 12 V, 10 mA|mV
load_regulation_mV_A|3|/40/65|1/.14|10 to 150 mA, VIN 3.2 V|mV
dropout@0.01|3|/350/450|1|output 3 % low
quiescent_uA|3|/4.0/8.0|1|1 to 150 mA, VIN 3 V
ground@0.15|3|/4.0/8.0|1|1 to 150 mA, VIN 3 V
shutdown_uA|3|/0.1/1.0|1|Enable at 0 V
current_short_A|3|160/260/600|0.001|output at 0 V, VIN 3.0 V
en_high_V|3|1.3//|1|voltage increasing
en_low_V|3|//0.3|1|voltage decreasing
tj_max_C|2|//150|1|
theta_ja_K_W|2|/190/|1|DFN6, 100 mm2 of 1 oz copper
cout_min_uF|7|0.1//|1|ceramic or tantalum
cout_esr_mohm|7|//3.0|1000|from a few milliohm|ohm''',
 gaps=dict(psrr_vs_frequency='the sheet gives no ripple rejection',psrr_dB='the sheet gives no ripple rejection',noise_uV='the sheet gives no output noise',dropout_vs_current='one point at 10 mA in the table; Figure 10 (p. 5) shows about 1.2 V of headroom at 150 mA'),
 parts=[dict(mpn=m,v=1.2,rows='') for m in ('NCP571MN12TBG','NCV571MN12TBG')])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    every = {p['mpn']:(f,p) for f in F for p in f['parts']}
    bad = 0
    for mpn in every if a.mpn==['all'] else a.mpn:
        path = partlib.ROOT/'regulator'/partlib.filename(mpn)
        try:
            rec = record(*every[mpn],a.cache)
            problems = partlib.check(partlib.annotate(rec),path)
        except (ValueError,StopIteration,KeyError) as e:
            problems = [f'{type(e).__name__} {e}']
        if problems:
            print(mpn,*problems,sep='\n  '); bad = 1
            continue
        path.parent.mkdir(exist_ok=True)
        partlib.write(path,rec)
    return bad


if __name__=='__main__':
    sys.exit(main())
