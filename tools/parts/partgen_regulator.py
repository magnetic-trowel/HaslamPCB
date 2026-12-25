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
`-1%,+2%` and `0.98x,1.02x`. `dropout@A`, `ground@A` and `psrr@Hz` rows build the curves; the dropout at the highest current
becomes `dropout_mV`, the ground current at the lowest `quiescent_uA`, the first ripple rejection `psrr_dB`.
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
MAKER = {'onsemi':'https://www.onsemi.com/pdf/datasheet/{}-d.pdf','st':'https://www.st.com/resource/en/datasheet/{}.pdf'}     # `at`: a folder of the maker's own copies
F = []


def fam(**k):
    F.append(k)


def cell(pdf,line,vout):
    """One row to (key, param)."""
    key,page,values,factor,cond,*rest = line.split('|')
    kilo = [x.endswith('k') for x in values.split('/')]         # 33//2.2k: 33 mohm to 2.2 ohm, each as printed
    values = '/'.join(x.rstrip('k') for x in values.split('/'))
    unit,note = (rest+['',''])[:2]
    k = eval(factor,{'__builtins__':{}},{'V':vout})
    m = re.fullmatch(r'±([\d.]+)(%|mV|V)|([\d.]+)%,([\d.]+)%|([\d.]+)x,([\d.]+)x|-([\d.]+)%,\+([\d.]+)%',values)
    if m:
        printed = [x for x in m.groups() if x and x not in ('%','mV','V')]
        declared(pdf,f"{key}|{page}|{'/'.join(printed)}|1|x")              # they must be on the page
        n = [float(x) for x in printed]
        if m[1]:
            d = vout*n[0]/100 if m[2]=='%' else n[0]/(1e3 if m[2]=='mV' else 1)
            low,high = vout-d,vout+d
        elif m[7]:
            low,high = vout*(1-n[0]/100),vout*(1+n[1]/100)
        else:
            low,high = (vout*x/(100 if m[3] else 1) for x in n)
        p = dict(min=sig(low,5),typ=vout,max=sig(high,5),cond=cond,src='ds',loc=f'p. {page} {E}',method='computed',note=f'limits printed as {values} of the nominal voltage')
        return key,p
    p = declared(pdf,f"{key}|{page}|{'/'.join((values+'//').split('/')[:3])}|1|{cond}")[key]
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


def table(pdf,rows,vout):
    """Params and the curves the @ rows give."""
    params,at = {},{}
    for line in filter(None,(x.strip() for x in rows.splitlines())):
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


def figure(pdf,spec):
    """A curve of a vector figure: the one whose last point is `end`. `points` are corners read from the figure by eye instead,
    in the units of the curve; `tail` continues a curve whose last stretch the reader does not find."""
    if 'points' in spec:
        name,_,x,y = POINTS[spec['kind']]
        return name,dict(x=x,y=y,points=[list(q) for q in spec['points']],cond=spec['cond'],src='ds',loc=f"p. {spec['page']} {spec['title']}",method='digitized',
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
    pts,tol = figcurves.thin(pts,f)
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
    params,curves = table(pdf,f['rows']+'\n'+part.get('rows',''),vout)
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
    pins = {str(i+1):x for i,x in enumerate(part.get('pins',f.get('pins')).split())}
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
    body = text(pdf,page)
    for n in numbers.split():
        if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)',body):
            raise ValueError(f'{mpn}: {n} is not on the land drawing, p. {page}')
    if any(row[0]=='TAB' for row in lands or []) or part.get('tab',f.get('tab')):
        pins['TAB'] = part.get('tab',f.get('tab')) or 'OUT'
    elif package['name']=='SOT-89':                   # one piece of metal: the tab is the middle lead
        pins['TAB'] = pins['2']
        package['note'] = 'the tab is one piece with the middle lead'
    if pk=='DRV':
        pins['7'] = 'GND'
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
 figures=[dict(kind='esr_max',page=11,points=[(0,50),(.01,50),(.02,75),(.03,75),(.04,200),(.3,200)],cond='COUT 1 uF',title='Region of stable COUT ESR vs. output current, COUT 1 uF'),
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
  dict(kind='cout_min',page=5,points=[(.001,48),(.0198,10),(.0332,.97),(.2262,.1014)],uncertainty='corners of a vector figure',cond='least output capacitance for stability, ceramic; VIN 3 V, VOUT 1.25 V, 5 mA to 1 A, 10 uF ceramic at the input, TJ 25 C',title='Fig. 13 output capacitance vs. ESR')],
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
 figures=[dict(kind='esr_max',page=8,points=[(0,100),(.037,23.4),(.05,17.3),(.062,15.6),(.075,15.6),(.1,17.3),(.25,17.3),(.3,16.4)],cond='COUT 1 uF; the axis prints 0 where 10 belongs',title='Figure 1 region of stable COUT ESR vs. load current'),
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
     figures=[dict(kind='esr_max',page=16,points=[(0,1.),(.12,1.),(.2,3.),(1,3.)],cond='COUT 22 uF, VOUT 5 V',title='Figure 27 output capacitor ESR limits'),
      dict(kind='esr_min',page=16,points=[(0,.1),(.12,.1),(.2,.024),(1,.024)],cond='COUT 22 uF, VOUT 5 V',title='Figure 27 output capacitor ESR limits')],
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
     figures=[dict(kind='esr_max',page=14,points=[(0,8.3),(.05,3.),(.5,3.)],cond='COUT 10 uF, VOUT 5 V; the stable region reaches down to the end of the axis, 0.01 ohm',title='Figure 19 ESR limits')],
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
  dict(kind='cout_min',page=6,points=[(.001,48),(.01,20.7),(.0723,2.1),(.2186,.994),(5.15,.994)],uncertainty='corners of a vector figure',cond='least output capacitance for stability; VIN 3 V, VOUT 1.25 V, 5 mA to 1 A, 10 uF ceramic at the input, TJ 25 C',title='Fig. 12 output capacitance vs. ESR')],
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
 figures=[dict(kind='esr_max_c',page=12,points=[(3.3,6.1),(22,6.3)],cond='VOUT 1.2 V, at 100 kHz; the plan for 5 V has 10 ohm from 1 to 22 uF',title='Figure 21 stability plan'),
  dict(kind='esr_min_c',page=12,points=[(1,.02),(2.2,.021),(4.7,.0143),(10,.0177),(22,.0117)],cond='VOUT 5 V, at 100 kHz, 10 mA to 1.2 A; the plan for 1.2 V lies within 10 % of it and starts at 3.3 uF',title='Figure 20 stability plan')],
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
 figures=[dict(kind='esr_max',page=8,points=[(0,100),(.05,9.5),(.1,9.5),(.15,8.1),(.3,8.)],cond='RT9193-15, 1 uF at input and output',title='Figure 1 region of stable COUT ESR vs. load current'),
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
 figures=[dict(kind='esr_max',page=19,points=[(0,99.5),(.06,99.5),(.081,51.3),(.116,31.2),(.131,27),(.15,24.6)],uncertainty='corners of a vector figure',cond='COUT 1.0 uF, no bypass capacitor',title='ESR vs. output current, COUT 1.0 uF'),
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
 figures=[dict(kind='esr_min_c',page=16,points=[(1,1.002),(1.11,.995),(1.209,.974),(1.298,.939),(1.457,.833),(1.633,.682),(1.868,.514),(2.253,.33),(2.812,.153),(3.136,.085),(3.465,.039),(3.771,.022)],uncertainty='vector figure',cond='bypass capacitor above 3300 pF; at 1 uF 0.52 ohm with 330 pF, 0.23 ohm with 100 pF, none without',title='Figure 2 stability')],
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
