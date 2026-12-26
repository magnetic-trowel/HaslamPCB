# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Coilcraft power inductors: table row, L against current
and frequency from the vector figures, impedance and small-signal loss from the published SPICE table (Coilcraft Document 267).

    python partgen_coilcraft.py CACHE_DIR SERIES|PART ... [--out records/inductor]      write the records that do not exist yet
    python partgen_coilcraft.py CACHE_DIR SERIES|PART ... --check                       compare with the existing records, write nothing
    python partgen_coilcraft.py CACHE_DIR SERIES --panels                               list the figure panels as read

CACHE_DIR holds the PDFs of www.coilcraft.com/pdfs/<name>.pdf and spice_<name>.pdf with fetch's .url file beside each. Nothing is
downloaded and nothing from the cache is committed.

What is declared in SERIES (partgen_coilcraft_series.py) was read from the rendered pages: the meaning of the table columns, body and land
dimensions (each must be printed on the drawing page), and the axes of panels whose labels are outlines. Everything else is read here:
  - the table row, one number per declared column, or the part is refused;
  - L(I): the panel is found by the value printed in it; axes come from figpanels.fit (labels snapped to grid lines); a curve is refused when
    its 0 A value is not the table value within its tolerance, or when it lies more than FAR from the table's 10/20/30 % points;
  - L(f) and ESR(f): several curves in one panel, told apart by their order, only when curves and printed values match one to one;
  - loss_model: a power law fitted to the loss that the SPICE elements give for a triangular ripple. The elements are fitted by Coilcraft to
    small-signal impedance without DC bias: this is NOT a large-signal core-loss measurement, and every record says so.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import figcurves
import figpanels
import figvec
from figcurves import thin
from figpanels import dense,fill,refuse_far,sparse
from haslam.parts import library as partlib
from ratings import define
from partgen_coilcraft_series import SERIES

FAR = 0.12           # largest difference between curve and table drop at a table current that is taken without an entry in `accept`
NEAR = 0.20          # or largest difference in current, as a fraction, when the drops differ by more
SAY = 0.03           # from here on the record says it as an ambiguity
FREQ = [.1,.15,.2,.3,.4,.5,.6,.7,.8,1,1.2,1.5,2,2.5,3,4,5,6,7,8,9,10,12,15,20,25,30,40,50,70,100,150,200,300,500,700,1000,1500]
DUTY = [.1,.2,.25,.3,.4,.5,.6,.7,.75,.8,.9]
LONE = 3.            # a row of the SPICE table whose loss per µH is this many times above or below that of every neighbour in value is said to be odd
ELEMENTS = ('R1','R2','C','k1','k2','k3','k4','k5')
NUMBER = re.compile(r'\d+(?:[.,]\d+)?(?:E[-+]?\d+)?',re.I)


def sig(x,n=4):
    return float(f'{x:.{n}g}')


def fmt(x):
    return f'{x:g}'


def text(pdf,first=None,last=None):
    pages = (['-f',str(first)] if first else [])+(['-l',str(last or first)] if first or last else [])
    return subprocess.run(['pdftotext','-layout',*pages,str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')


# ---------------------------------------------------------------- SPICE table of Document 267

def spice_rows(pdf):
    """{part number without termination letters: (elements, the row as printed)}. Columns: lower and upper frequency limit in MHz, R1, R2 (ohm), C (pF), k1..k5."""
    body = text(pdf)
    if not re.search(r'R1\s*\([^C]*R2\s*\([^C]*C\s*\(pF\)\s*k1\W*k2\W*k3\W*k4\W*k5',body):
        raise ValueError(f'{pdf.name}: column header R1 R2 C (pF) k1..k5 not found')
    out = {}
    for line in body.splitlines():
        m = re.match(r'\s*([A-Z]{2,3}\d{4}[A-Z]?-\d{2,4})(?:[A-Z]{2}_?)?\s+(.*)',line)
        if not m:
            continue
        raw = re.sub(r'\s*(?:x|×)\s*10',r'E',m[2]).split()
        if len(raw)!=10 or not all(re.fullmatch(r'-?\d*\.?\d+(?:E[-+]?\d+)?',t,re.I) for t in raw):
            continue
        v = [float(t) for t in raw]
        out[m[1]] = dict(zip(('lo','hi',*ELEMENTS),v)),dict(zip(('lo','hi',*ELEMENTS),raw))
    return out


def impedance(e,f):
    """Terminal impedance and LVAR (H) of the Document 267 model at f in Hz: R2 + (RVAR1 + LVAR) || (R1 + C) || RVAR2."""
    f = np.asarray(f,float)
    w = 2*np.pi*f
    lvar = (e['k3']-e['k4']*np.log(e['k5']*f))*1e-6
    a,b,c = e['k1']*np.sqrt(f)+1j*w*lvar,e['R1']+1/(1j*w*e['C']*1e-12),e['k2']*np.sqrt(f)
    return e['R2']+1/(1/a+1/b+1/c),lvar


def followed(xs,y,digits=5,peak=None):
    """The points of xs and as many more as straight lines between them need to stay within 2 % of y (positive, vectorized): a fixed grid alone cuts
    the resonance peak off. peak: (frequency, value) of the maximum as the record states it, kept as such."""
    fine = np.unique(np.concatenate([np.geomspace(xs[0],xs[-1],1500),xs,[peak[0]] if peak else []]))
    more = figcurves.within(list(zip(fine,y(fine))),.02)
    out = dict(more)
    out.update((x,sig(float(y(x)),digits)) for x in xs)
    if peak:            # rounded to four digits it may lie below a point beside it
        out = {x:v for x,v in out.items() if v<=peak[1]}
        out[peak[0]] = peak[1]
    return [[float(x),out[x]] for x in sorted(out)]


def model_curves(e,srf,peak=None):
    """Points of the three curves that are read directly from the model's impedance; peak as in followed()."""
    within = [x for x in FREQ if e['lo']<=x<=e['hi']]
    low = [x for x in within if not srf or x<=.7*srf]
    if peak and peak[0]>within[-1]:         # the last step of the grid would leave the peak out
        within.append(e['hi'])
    z = lambda x:impedance(e,np.asarray(x)*1e6)[0]
    drawn = lambda xs,y,*more:followed(xs,y,*more) if len(xs)>1 else [[x,sig(float(y(x)))] for x in xs]
    return dict(inductance_vs_frequency_model=drawn(low,lambda x:z(x).imag/(2*np.pi*np.asarray(x)),4),
        ac_resistance_vs_frequency=[[sig(x*1e3,6),v] for x,v in drawn([x for x in low if x<=5],lambda x:z(x).real*1e3)],
        impedance_vs_frequency=drawn(within,lambda x:abs(z(x)),5,peak))


def ripple_loss(e,f,duty=.5,driven='voltage',share=False):
    """Loss in W above R2 of a 1 A peak-to-peak triangular ripple at f in Hz. 'voltage': the rectangular winding voltage of the ideal-inductor triangle is
    imposed (V_n = A_n 2 pi n f LVAR(f)); 'current': the ideal triangle is forced through the terminals. share: parts in RVAR2, RVAR1, R1 instead."""
    n = np.arange(1,int(e['hi']*1e6/f+1e-9)+1)
    nf = n*f
    z,_ = impedance(e,nf)
    amp = np.abs(np.sin(n*np.pi*duty))/(n**2*np.pi**2*duty*(1-duty))
    if driven=='current':
        return float((amp**2/2*(z.real-e['R2'])).sum())
    lvar = impedance(e,f)[1]
    v = amp*2*np.pi*nf*lvar
    if share:
        inner = abs(v*(z-e['R2'])/z)**2/2
        w = 2*np.pi*nf
        own = (e['k3']-e['k4']*np.log(e['k5']*nf))*1e-6
        parts = [(inner/(e['k2']*np.sqrt(nf))).sum(),(inner*(1/(e['k1']*np.sqrt(nf)+1j*w*own)).real).sum(),(inner*(1/(e['R1']+1/(1j*w*e['C']*1e-12))).real).sum()]
        return [float(p/sum(parts)) for p in parts]
    return float((v**2/2*(1/z).real-abs(v/z)**2/2*e['R2']).sum())


def odd_rows(rows):
    """{part: (factor, [neighbours])}: rows whose ripple loss per µH at 200 kHz stands apart from all neighbours in value (two on each side) of their own size, or by
    twice as much from the two nearest: probably misprinted, or fitted differently."""
    out,sizes = {},{}
    for key,(e,_) in rows.items():
        if e['lo']<=.2:
            sizes.setdefault(key.split('-')[0],[]).append((e['k3'],key,ripple_loss(e,2e5)/e['k3']))
    for v in sizes.values():
        v.sort()
        for i,(_,key,p) in enumerate(v):
            around,next_ = v[max(0,i-2):i]+v[i+1:i+3],v[max(0,i-1):i]+v[i+1:i+2]
            for near,limit in ((around,LONE),(next_,2*LONE)):
                ratio = [p/n[2] for n in near]
                if len(near)>1 and (min(ratio)>limit or max(ratio)<1/limit) and key not in out:
                    out[key] = (min(ratio) if min(ratio)>1 else 1/max(ratio),min(ratio)>1,[n[1] for n in near])
    return out


def spice_facts(e,raw,key,dcr_is,doc):
    """params, curves, loss_model and a one-line account of the model, or a reason in place of the loss model."""
    row = (f"{doc} row {key}: R1 {raw['R1']} ohm, R2 {raw['R2']} ohm, C {raw['C']} pF, k1 {raw['k1']}, k2 {raw['k2']}, k3 {raw['k3']}, k4 {raw['k4']}, k5 {raw['k5']}; "
           f"model range {raw['lo']}-{raw['hi']} MHz; evaluated with numpy")
    at = lambda **k:dict(k,src='spice',loc=row,method='model')
    P,C = {},{}
    f = np.geomspace(e['lo']*1e6,e['hi']*1e6,20001)
    z,_ = impedance(e,f)
    cross = np.nonzero((z.imag[:-1]>0)&(z.imag[1:]<=0))[0]
    srf = None
    if len(cross):
        k = cross[0]
        srf = float(f[k]+(f[k+1]-f[k])*z.imag[k]/(z.imag[k]-z.imag[k+1]))/1e6
        P['srf_model_MHz'] = at(typ=sig(srf),cond='0 A DC, small signal; first zero crossing of Im Z')
        k = int(np.argmax(abs(z)))
        if 0<k<len(f)-1:
            P['impedance_peak_ohm'] = at(typ=sig(float(abs(z[k]))),cond=f'at {sig(float(f[k])/1e6)} MHz; 0 A DC, small signal')
            P['impedance_peak_ohm']['loc'] += '; maximum |Z|'
    P['model_series_resistance_mohm'] = dict(typ=sig(e['R2']*1e3,5),cond='R2 of the lumped model (DC resistance of the model)',src='spice',loc=f'{doc} row {key}, column R2',method='table')
    for name,x in (('100kHz',1e5),('500kHz',5e5)) if e['lo']<=.1 else (('1MHz',1e6),('2MHz',2e6)):
        P[f'ac_excess_{name}_ohm'] = at(typ=sig(float(impedance(e,x)[0].real)-e['R2']),cond=f"0 A DC, small signal; Re Z({name.replace('k',' k').replace('M',' M')}) - R2")
    top = P.get('impedance_peak_ohm')
    drawn = model_curves(e,srf,top and (sig(float(f[k])/1e6),top['typ']))
    C['inductance_vs_frequency_model'] = dict(x='frequency_MHz',y='inductance_uH',points=drawn['inductance_vs_frequency_model'],
        **at(cond='0 A DC bias, small signal; Im Z/(2 pi f) of the vendor model, to 0.7 SRF'))
    C['ac_resistance_vs_frequency'] = dict(x='frequency_kHz',y='resistance_mohm',points=drawn['ac_resistance_vs_frequency'],
        **at(cond='0 A DC bias, small signal (impedance analyser level), de-embedded; Re of the terminal impedance including R2'),
        note=(f'R2 in the model is {dcr_is}. ' if dcr_is else '')+'Multiply (Re Z - R2) by |I_n|^2/2 of each inductor-current harmonic only well below SRF; near SRF use the voltage-driven sum of loss_model.')
    C['impedance_vs_frequency'] = dict(x='frequency_MHz',y='impedance_ohm',points=drawn['impedance_vs_frequency'],
        **at(cond='0 A DC bias, small signal; |Z| of the vendor model over its stated range; points so that straight lines between them stay within 2 % of the model'))
    # the ripple loss: fundamentals well below the model limit and the resonance
    lo,hi = (.2,1.2) if e['lo']<=.2 else (e['lo'],5*e['lo'])
    hi = min(hi,(srf or e['hi'])/5,e['hi']/5)
    lo = max(min(lo,hi/3),e['lo'])
    model = None
    if hi>=2*lo:
        fs = np.geomspace(lo,hi,31)
        fits = {}
        for how in ('voltage','current'):
            y = np.log([ripple_loss(e,x*1e6,driven=how) for x in fs])
            a,b = np.polyfit(np.log(fs),y,1)
            err = np.exp(a*np.log(fs)+b-y)-1
            fits[how] = float(math.exp(b)),float(a),float(max(abs(err))),float(np.sqrt((err**2).mean()))
        marks = [x for x in ((.1,.2,.5) if hi<1 else (.2,.5,1) if lo<1 else (1,2,5)) if lo*.999<=x<=hi*1.001]
        mid = marks[len(marks)//2] if marks else sig(math.sqrt(lo*hi),2)
        unit = lambda x:f'{x*1e3:g} kHz' if x<1 else f'{x:g} MHz'
        mw = lambda x,how='voltage':f'{ripple_loss(e,x*1e6,driven=how)*1e3:.4g}'
        steps = [x for x in (.1,.2,.3,.4,.5,.6,.8,1,1.2,1.5,2,2.5,3,4,5) if e['lo']<=x<=max(hi,min(2,(srf or e['hi'])/5) if e['lo']<=.2 else 0)]
        wide = 'voltage-driven harmonic sum (see loss_model), loss above R2'
        C['ripple_loss_vs_frequency'] = dict(x='frequency_kHz',y='loss_mW',points=[[round(x*1e3),sig(ripple_loss(e,x*1e6)*1e3,5)] for x in steps],
            **at(cond=f'1 A peak-to-peak triangular ripple, D = 0.5, 0 A DC, {wide}'))
        C['ripple_loss_vs_frequency_current_driven'] = dict(x='frequency_kHz',y='loss_mW',points=[[round(x*1e3),sig(ripple_loss(e,x*1e6,driven='current')*1e3,5)] for x in steps],
            **at(cond='1 A peak-to-peak triangular ripple, D = 0.5, 0 A DC; ideal triangle imposed on the terminals, sum of (A_n^2/2)(Re Z - R2) to the model limit'),
            note='It exceeds the voltage-driven value where harmonics reach the SRF peak.')
        C['ripple_loss_duty_factor'] = dict(x='duty_fraction',y='loss_ratio',points=[[d,round(ripple_loss(e,mid*1e6,d)/ripple_loss(e,mid*1e6),4)] for d in DUTY],
            **at(cond=f'voltage-driven loss at duty D divided by the D = 0.5 value, same peak-to-peak ripple, {unit(mid)}'))
        C['ripple_loss_duty_factor']['loc'] += '; ratio of harmonic sums'
        k,a,worst,rms = fits['voltage']
        kc,ac,worstc,_ = fits['current']
        share = ripple_loss(e,mid*1e6,share=True)
        model = dict(expr='P_W = k*(f_Hz/1e6)**a*dI_A**b',coefficients=dict(k=sig(k),a=round(a,4),b=2),
            valid=f'switching frequency {lo:.3g}-{hi:.3g} MHz; triangular ripple of peak-to-peak dI_A at D = 0.5 (multiply by curves.ripple_loss_duty_factor for other D); 0 A DC bias; '
                  f"small signal (the vendor model is linear, so b = 2 exactly); loss above the DC resistance R2{f' (= {dcr_is})' if dcr_is else ''}. The exponent 2 comes from the linear model, not from a measurement: "
                  'core loss of real ferrite and powder rises faster than the square of the ripple, so the loss at large ripple is probably underestimated',
            method='fit',src='spice',
            loc=row+'; rectangular winding voltage V_n = A_n*2 pi n f*LVAR(f) with A_n = dI*|sin(n pi D)|/(n^2 pi^2 D (1-D)) (the ideal-inductor triangle), '
                    'P = sum over n f <= model limit of |V_n|^2/2*Re(1/Z) - |V_n/Z|^2/2*R2; least squares on ln P at 31 log-spaced frequencies',
            note=f'A fit to a small-signal impedance model, not a large-signal core-loss measurement (see gaps). Fit max error {worst:.2%}, rms {rms:.2%}. '
                 f"At dI = 1 A pp, D = 0.5: {', '.join(f'{mw(x)} mW at {unit(x)}' for x in marks or [mid])}. At {unit(mid)} {share[0]:.1%} of it is in RVAR2 (parallel element, usually read as core loss), "
                 f'{share[1]:.2%} in RVAR1 (series element, usually read as winding AC resistance) and {share[2]:.2%} in the R1-C branch; Document 267 does not assign physical meaning to the elements. '
                 f'Imposing the ideal triangle on the terminals instead gives k = {sig(kc)}, a = {ac:.4f} (fit max error {worstc:.1%}).')
    return P,C,model,srf


# ---------------------------------------------------------------- data sheet

def lines_left_of(pdf,page,right):
    """The lines of words that start left of x = right (points): a table with the notes printed beside it."""
    rows = {}
    for x,y,t,x0,_ in figvec._words(str(pdf),page):
        if 48<x0<right:            # the icons stand left of the text
            rows.setdefault(next((k for k in rows if abs(k-y)<2.5),y),[]).append((x0,t))
    return [' '.join(t for _,t in sorted(rows[y])) for y in sorted(rows)]


def table_rows(pdf,cfg):
    """{base part number: {column: value}} from the electrical table; the count of numbers must be that of the declared columns."""
    out,cols = {},cfg['cols'].split()
    pages = cfg.get('table_pages',(1,1))
    for line in lines_left_of(pdf,pages[0],cfg.get('crop',612)):
        m = re.match(r'\s*([A-Z]{2,3}\d{4}[A-Z]?-\d{2,4})([A-Z]{2,3})_?\s+(.*)',line)
        if not m or not re.match(cfg.get('row',r'.*'),m[1]):
            continue
        toks = re.sub(r'(±\d+%)',r' \1 ',re.sub(r'± (\d+) ?%',r'±\1%',m[3])).split()
        if 'has been' in line or cols[0]=='L' and not NUMBER.fullmatch(toks[0]):        # notes that begin with a part number
            continue
        if len(toks)!=len(cols):
            if len(toks)>2 and NUMBER.fullmatch(toks[0]):
                raise ValueError(f'{m[1]}: {len(toks)} entries {toks} for columns {cols}')
            continue
        row = {}
        for c,t in zip(cols,toks):
            if c in ('skip','tol'):
                row[c] = t
                continue
            if t.startswith('>') and NUMBER.fullmatch(t[1:]):       # beyond what the maker measured: a gap, not a value
                row.setdefault('beyond',{})[c] = t
                continue
            if not NUMBER.fullmatch(t):
                raise ValueError(f'{m[1]}: {c} is {t!r}')
            row[c] = float(t.replace(',','.'))
        out[m[1]] = dict(row,letters=m[2],printed=line.strip().split()[0])
    # rows of the series that did not become a part are said, never skipped in silence
    heads = {k.split('-')[0] for k in out}
    lost = {b for b in re.findall(r'\b([A-Z]{2,3}\d{4}[A-Z]?-\d{2,4})[A-Z]{2,3}_',text(pdf,*pages)) if b not in out}
    if lost:
        print('   ROWS NOT READ:',cfg['ds'],*sorted(lost),f'(series {sorted(heads)})')
    return out


def full_text(pdf):
    return re.sub(r'\s+',' ',text(pdf).replace('º','°'))


def page_facts(pdf,cfg):
    """The facts common to the series, from page 1. Every one is optional; what is not found is not claimed."""
    t = re.sub(r'\s+',' ',text(pdf,*cfg.get('facts_pages',(1,1))).replace('−','-').replace('–','-').replace('″','"').replace('º','°'))
    F = {}
    def grab(key,rx,conv=lambda m:m):
        m = re.search(rx,t)
        if m:
            F[key] = conv(m)
    grab('core',r'Core material:? ([A-Z][a-z]+)',lambda m:m[1].lower())
    def grams(m):
        k = .001 if m[3]=='mg' else 1
        a = float(m[1])*k
        return round(a,5),round(float(m[2])*k,5) if m[2] else a
    grab('mass',r'Weight:? ([\d.]+)(?: ?(?:mg|g)? ?- ?([\d.]+))? ?(mg|g)\b',grams)
    grab('volts',r'Operating voltage:? (\d+) ?V',lambda m:float(m[1]))
    grab('ambient',r'Ambient temperature ?:? (-\d+) ?°C to \+?(\d+) ?°C (with[^.]*?current)',lambda m:(float(m[1]),float(m[2]),m[3]))
    grab('tmax',r'Maximum part temperature:? \+?(\d+) ?°C',lambda m:float(m[1]))
    grab('storage',r'Storage temperature:? Component:? (-\d+) ?°C to \+?(\d+) ?°C',lambda m:(float(m[1]),float(m[2])))
    grab('tape',r'[Tt]ape and reel packaging:? (-\d+) ?°C to \+?(\d+) ?°C',lambda m:(m[1],m[2]))
    grab('test',r'2\. Inductance (?:is )?(?:tested|measured) (?:at|using[^.]*? at) ([\d.]+) ?(MHz|kHz),? ?([\d.]+) ?(m?)V ?(rms)?[^.]*?(?:0 ?A ?dc|\.)',
         lambda m:(float(m[1])*(1000 if m[2]=='MHz' else 1),float(m[3])*(.001 if m[4] else 1)))
    grab('srf_with',r'\d\. (?:SRF|Self[- ]resonant frequency|SRF is) (?:is )?(?:measured|tested) (?:using|on) (?:an? )?([^.]*?)(?: or equivalent)?\. ?[4-7]?',lambda m:m[1])
    grab('aec',r'(AEC-?Q200[^•]{0,40}qualified|AEC ?Q200)',lambda m:True)
    grab('grade',r'AEC-Q200 [Gg]rade (\d)',lambda m:m[1])
    grab('volt_note',r'(\d)\. Voltage capability',lambda m:m[1])
    F['at25'] = bool(re.search(r'Electrical specifications at 25 ?°C',t+full_text(pdf)))
    F['micro'] = 'micro-ohmmeter' in re.sub(r'[‑\u00ad]+','-',full_text(pdf))
    F['derating'] = bool(re.search('[Dd]erating',full_text(pdf)))
    F['packs'] = {m[1]:m[2] for m in re.finditer(r'\b([CD])\W{0,5}=\W{0,5}(7|13)"',t)}
    F['tolerances'] = {a:float(b) for a,b in re.findall(r'\b([A-Z]) ?= ?±? ?(\d+) ?%',t)}
    full = text(pdf)
    m = re.search(r'± ?(\d+) ?% ?\((?:µ|μ|n|m)H\)',t)
    F['column_tolerance'] = float(m[1]) if m else None
    F['mass_by_head'] = {a:(float(b),float(c)) for a,b,c in re.findall(r'\b([A-Z]{3}\d{4}):? +([\d.]+) ?[–-] ?([\d.]+) g\b',full)}
    if 'srf_with' in F:         # the notes of some sheets stand beside the table, so only the instrument is taken
        F['srf_with'] = re.match(r'Agilent/HP \w+(?: (?:network|impedance) analyzer)?',F['srf_with'])[0]
    F['doc'] = re.search(r'Document (\d+[A-Z]?)-1',full)[1]
    F['rev'] = re.search(r'Document \d+[A-Z]?-1\s+Revised (\d\d/\d\d/\d\d)',full)
    F['rev'] = F['rev'][1] if F['rev'] else None
    F['pages'] = int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],check=True,capture_output=True).stdout.decode())[1])
    return F


def value_words(panel):
    """The inductance values printed inside a panel, in the unit of the table (µH, or nH where the table is in nH), in the order of the text."""
    s = ''.join(t for _,_,t in panel['words']).replace(',','.').replace('μ','µ')
    s = re.sub(r'[A-Z]{3}\d{4}','',re.sub(r'\s+','',s))
    return [float(v)*(1000 if u=='mH' else 1) for v,u in re.findall(r'(\d*\.?\d+)([µu]H|mH|nH)',s)]


class Figures:
    """All panels of a data sheet, calibrated, sorted into L(I), L(f) and ESR(f)."""

    def __init__(self,pdf,cfg,pages,values,test=1.):
        self.test = test                  # MHz of the table's inductance
        self.li,self.lf,self.esr,self.trouble = {},{},{},[]
        axes = cfg.get('axes',{})
        for page in range(1 if pages==1 or cfg.get('figures_on_1') else 2,pages+1):
            for n,panel in enumerate(figpanels.panels(pdf,page,page in cfg.get('ribbons',()))):
                if not panel['curves']:
                    continue
                said = axes.get(page,{}).get(n)
                if said=='skip':
                    continue
                try:
                    ax,ay = figpanels.calibrate(panel,said and said[1] and said[1:3])
                except ValueError as e:
                    self.trouble.append(f'page {page} panel {n} ({panel["above"][:40]}): {e}')
                    continue
                names = [said[0]] if said and said[0] and not isinstance(said[0],(list,tuple)) else list(said[0]) if said and said[0] else value_words(panel)
                head = re.findall(r'\b[A-Z]{3}\d{4}[A-Z]?\b',' '.join(t for _,_,t in panel['words']))
                fig = dict(head=head[0] if len(head)==1 else None,page=page,n=n,panel=panel,ax=ax,ay=ay,names=names,limits=(*ax['ends'],*sorted(ay['ends'])),x=ax['kind'],y=ay['kind'],
                           below=' '.join(t for _,t in panel['below']))
                wide = max(w for _,w,_ in panel['curves'])
                strokes = [l for _,w,l in panel['curves'] if w>=.6*wide]
                curves = [[(ax['to'](x),ay['to'](y)) for x,y in c] for c in figpanels.joined(strokes) if max(p[0] for p in c)-min(p[0] for p in c)>.12*(panel['frame'][2]-panel['frame'][0])]
                what = said[3] if said and len(said)>3 else self.kind(fig,curves,values)
                if what:
                    self.put(what,fig,curves,values)

    @staticmethod
    def kind(fig,curves,values):
        if not curves:
            return None
        x1 = fig['limits'][1]
        if 'ESR' in fig['panel']['above']:
            return 'esr'
        if fig['x']=='log' and x1>=9 and ('Freq' in fig['panel']['above'] or not re.search('Current',fig['panel']['above'])):
            return 'lf'
        return 'li'

    def put(self,what,fig,curves,values):
        names = fig['names']
        if what=='li' and len(curves)==1 and len(names)==1:
            self.li.setdefault(names[0],[]).append((fig,curves[0]))
            return
        # several curves: by their order at the left, against the printed values
        if len(curves)!=len(names) or len(set(names))!=len(names):
            self.trouble.append(f"page {fig['page']} panel {fig['n']} {what}: {len(curves)} curves for {len(names)} values {names}; starts {[sig(c[0][1],3) for c in curves]}")
            return
        level = lambda c:what=='lf' and interp(c,self.test) or c[0][1]
        if what=='esr':         # rising curves: the larger inductance reaches a given resistance at the lower frequency
            mid = min(max(p[1] for p in c) for c in curves)*.6
            level = lambda c:-next((x for x,y in c if y>=mid),math.inf)
        store = getattr(self,what)
        pairs = list(zip(sorted(names,key=lambda v:v[0] if isinstance(v,tuple) else v),sorted(curves,key=level)))
        pairs = [(*((v[0],dict(fig,head=v[1])) if isinstance(v,tuple) else (v,fig)),c) for v,c in pairs]
        far = [] if what=='esr' else [(v,c) for v,_,c in pairs if not .8<=level(c)/v<=1.25]
        if what=='lf' and len(far)==1 and len(pairs)>4 and .7<=level(far[0][1])/far[0][0]<=1.4:      # its neighbours fit, so it is the printed value's curve, drawn off its level: kept, and said
            far = []
        for v,c in far:
            self.trouble.append(f"page {fig['page']} panel {fig['n']} {what}: the curve for {v} is at {level(c):.3g}; not used")
        if len(far)>1:              # one odd curve is that curve's fault; more, and the order or the axis is not to be trusted
            return
        for v,fig,c in pairs:
            if (v,c) not in far:
                store.setdefault(v,[]).append((fig,c))

    @staticmethod
    def find(store,value):
        got = [v for v in store if abs(v/value-1)<.03]
        got.sort(key=lambda v:abs(v/value-1))
        return (got[0],store[got[0]]) if got else (None,[])


def crossing(points,level):
    for (a,b),(c,d) in zip(points,points[1:]):
        if b>=level>=d and b!=d:
            return a+(c-a)*(b-level)/(b-d)


def interp(points,x):
    for (a,b),(c,d) in zip(points,points[1:]):
        if a<=x<=c:
            return b+(d-b)*(x-a)/(c-a) if c>a else b


def monotone(points):
    out = []
    for x,y in points:
        if not out or x>out[-1][0]*(1+1e-6)+1e-12:
            out.append((x,y))
    return out


def saturation(row,curve):
    """[(drop, table A, figure A or None, drop of the figure at the table current or None)]"""
    top = curve[0][1]
    out = []
    for d in (10,20,30):
        if f'i{d}' in row:
            i = row[f'i{d}']
            at = interp(curve,i)
            out.append((d,i,crossing(curve,top*(1-d/100)),1-at/top if at else None))
    return out


def knots(row,drops):
    """(current, drop) of the table; of drops given at one current the smallest, so that the current rises."""
    out = []
    for d in drops:
        i = row[f'i{d}']
        if out and i<out[-1][0]:
            raise ValueError(f'saturation currents fall: {i} A at {d} %')
        if not out or i>out[-1][0]:
            out.append((i,d))
    return out


def same_current(row,drops):
    if len(knots(row,drops))==len(drops):
        return ''
    return ' The table rounds the currents of two drops to one value; the curve keeps the smaller drop there so that the current rises.'


# ---------------------------------------------------------------- the record

def lands(cfg):
    """Two pads on the x axis from the drawing's numbers: width along the terminal axis, height across it, centre distance."""
    if 'lands' in cfg:
        return [list(p) for p in cfg['lands']]
    if 'rects' in cfg:
        return [[n,round(d*x,4),y,w,h] for n,d in ((1,-1),(2,1)) for x,y,w,h in cfg['rects']]
    w,h,pitch = cfg['pads']
    return [[1,round(-pitch/2,4),0,w,h],[2,round(pitch/2,4),0,w,h]]


def drawn(pdf,pages,numbers):
    """The declared drawing dimensions that are not printed anywhere in the sheet, in mm as the drawing writes them (comma or point)."""
    t = text(pdf).replace(',','.')
    have = {float(v) for v in re.findall(r'(?<![\d.])\d*\.?\d+',t)}
    return [n for n in numbers if not any(abs(n-h)<1e-9 for h in have)]


def package(series,cfg,base,sibling):
    own = next((p for rx,p in cfg.get('package',{}).items() if re.match(rx,base)),None)
    if own is None:
        if sibling is None:
            raise ValueError(f'{base}: no package declared and no sibling')
        p = json.loads(json.dumps(sibling['package']))
        case = re.search(r'\d{4}',base)[0]
        p['name'] = f"{case} ({p['body_mm'][0]:g} x {p['body_mm'][1]:g} mm, {base.split('-')[0]})"
        return p
    L,W,H = own['body']
    case = re.search(r'\d{4}',base)[0]
    out = dict(name=f"{case} ({max(L,W):g} x {min(L,W):g} mm, {base.split('-')[0]})",body_mm=[*sorted((L,W),reverse=True),H],pins=own.get('pins',{'1':'winding start (short lead, marked by the top bar; connect the high dv/dt node here)','2':'winding end'}))
    if any(k in own for k in ('pads','rects','lands')):
        out['lands_mm'] = lands(own)
    out['src'],out['loc'] = 'ds',own['loc']+('; body_mm puts the longer side first' if L<W else '')
    return out


def source(path,kind,sid,revision,url):
    data = path.read_bytes()
    when = datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    return dict(id=sid,kind=kind,url=url,revision=revision,retrieved=when,sha256=hashlib.sha256(data).hexdigest())


class Series:
    def __init__(self,name,cache,out):
        self.name,self.cfg = name,SERIES[name]
        cfg = self.cfg
        self.pdf = Path(cache)/(cfg['ds']+'.pdf')
        self.rows = table_rows(self.pdf,cfg)
        self.facts = page_facts(self.pdf,cfg)
        self.facts.update(cfg.get('facts',{}))
        self.values = [r['L'] for r in self.rows.values()]
        self.figs = Figures(self.pdf,cfg,self.facts['pages'],self.values,self.facts.get('test',(1000,))[0]/1000)
        url = lambda p:(Path(str(p)+'.url').read_text().split() or [''])[0]
        F = self.facts
        self.ds = source(self.pdf,'datasheet','ds',f"Document {F['doc']}-1 to {F['doc']}-{F['pages']} ({cfg['title']}), Revised {F['rev']}",url(self.pdf))
        self.spice,self.sp,self.odd = {},None,{}
        self.unit = 'nH' if cfg.get('L_scale')==.001 else 'µH'
        path = Path(cache)/(cfg.get('spice','spice_'+cfg['ds'])+'.pdf')
        if path.exists():
            self.spice = spice_rows(path)
            self.odd = odd_rows(self.spice)
            rev = re.search(r'Document 267-?\d?\s+Revised (\d\d/\d\d/\d\d)',text(path))
            self.sp = source(path,'model','spice',f"Document 267 (SPICE Model for Coilcraft {name} Power Inductors), Revised {rev[1] if rev else 'date not printed'}",url(path))
        self.out = Path(out)
        self.siblings = {p.stem:p for p in self.out.glob('*.json')}

    def mpn(self,base):
        r = self.rows[base]
        L = r['letters']
        return base+(L if len(L)==3 else L+self.cfg.get('pack','C' if 'C' in self.facts['packs'] or not self.facts['packs'] else 'D'))

    def sibling(self,base):
        head = base.split('-')[0]
        for stem in sorted(self.siblings):
            if stem.startswith(head+'-') and stem!=self.mpn(base):
                got = partlib.load(self.siblings[stem])
                if not got['family'].startswith('Coilcraft '):          # finished by hand; this generator's own records take their package from it
                    return got

    def mine(self,base,got):
        """The curves of this value that are this part's: a sheet for two sizes prints the size in a panel when both have the value; without it nothing is assigned."""
        head = base.split('-')[0]
        twins = [b for b,r in self.rows.items() if r['L']==self.rows[base]['L']]
        return [g for g in got if g[0]['head']==head or g[0]['head'] is None and len(twins)==1]

    def record(self,base):
        cfg,F,r = self.cfg,self.facts,self.rows[base]
        mpn,doc,head = self.mpn(base),F['doc'],base.split('-')[0]
        L = r['L']*cfg.get('L_scale',1)
        notes,gaps = [],[]
        notes_of = cfg.get('notes',{})
        n = dict(L=2,dcr=3,srf=4,isat=5,irms=6)
        n.update(notes_of)
        note = lambda k:f'; note {n[k]}' if n[k] else ''
        where = f"Doc {doc}-{cfg.get('table_pages',(1,1))[0]} (p. {cfg.get('table_pages',(1,1))[0]}) electrical table, row {r['printed']}"
        tol = float(r['tol'].strip('±%')) if re.fullmatch(r'±?\d+%?',str(r.get('tol'))) else F['tolerances'].get(r['letters'][0]) or F['column_tolerance']
        if tol is None:
            raise ValueError(f'{base}: tolerance not known')
        if 'test' not in F:
            raise ValueError(f'{base}: inductance test condition not read')
        khz,volts = F['test']
        test = f"{fmt(khz/1000)+' MHz' if khz>=1000 else fmt(khz)+' kHz'}, {fmt(volts)} Vrms, 0 Adc"
        P = {}
        P['inductance_uH'] = dict(typ=L,cond=f"{test}{', 25 °C' if F['at25'] else ''}; tolerance ±{tol:g} %",src='ds',loc=f"{where}{note('L')}")
        P['inductance_tolerance_pct'] = dict(min=-tol,max=tol,cond=test,src='ds',loc=where)
        P['inductance_test_frequency_kHz'] = dict(typ=khz,cond=f'{fmt(volts)} Vrms, 0 Adc',src='ds',loc=f"Doc {doc}-1 note {n['L']}")
        P['inductance_test_level_V'] = dict(typ=volts,cond=f"rms test signal, {test.split(',')[0]}, 0 Adc",src='ds',loc=f"Doc {doc}-1 note {n['L']}")
        k = cfg.get('dcr_scale',1)
        dcr = {a:sig(r[b]*k,6) for a,b in (('typ','dt'),('max','dm')) if b in r}
        P['dcr_mohm'] = dict(dcr,cond=('25 °C' if F['at25'] else 'temperature not stated')+(', micro-ohmmeter' if F['micro'] else '')+('' if 'typ' in dcr else '; the table gives the maximum only'),src='ds',loc=f"{where}{note('dcr')}")
        if 'typ' not in dcr:
            gaps.append(dict(key='dcr_typical',reason=f'Doc {doc} gives only the maximum DCR.'))
        srf = 'srf' if 'srf' in r else 'srfmin'
        P['srf_MHz'] = dict({'typ' if srf=='srf' else 'min':r[srf]},cond=('typical' if srf=='srf' else 'minimum')+(f"; {F['srf_with']} or equivalent" if F.get('srf_with') else ''),src='ds',loc=f"{where}{note('srf')}")
        drops = [d for d in (10,20,30) if f'i{d}' in r]
        if not drops:
            raise ValueError(f'{base}: no saturation current')
        last = drops[-1]
        P['isat_A'] = dict(typ=r[f'i{last}'],cond=f'DC current at 25 °C causing a {last} % drop from the zero-current inductance (same value as isat_{last}pct_A)',src='ds',loc=f"{where}, Isat {last} % drop{note('isat')}")
        for d in drops:
            P[f'isat_{d}pct_A'] = dict(typ=r[f'i{d}'],cond=f'DC, 25 °C, {d} % inductance drop',src='ds',loc=f"{where}, Isat {d} % drop{note('isat')}")
        for c,t in r.get('beyond',{}).items():
            gaps.append(dict(key=f'isat_{c[1:]}pct_A',reason=f"Doc {doc} prints {t} A: the {c[1:]} % drop lies beyond its last measured current."))
        rises = [d for d in (20,40) if f'r{d}' in r]
        if rises:
            top = rises[-1]
            P['irms_A'] = dict(typ=r[f'r{top}'],cond=f'DC current giving {top} °C rise from 25 °C ambient; reference only (same value as irms_{top}K_rise_A)',src='ds',loc=f"{where}, Irms {top} °C rise{note('irms')}")
            for d in rises:
                P[f'irms_{d}K_rise_A'] = dict(typ=r[f'r{d}'],cond=f'{d} °C rise from 25 °C ambient; reference only',src='ds',loc=f"{where}, Irms {d} °C rise{note('irms')}")
        for key,name,cond,words in (('tmax','temperature_max_C','part temperature = ambient + self-heating','Maximum part temperature'),):
            if key in F:
                P[name] = dict(max=F[key],cond=cond,src='ds',loc=f'Doc {doc}-1 (p. 1) "{words}"')
            else:
                raise ValueError(f'{base}: maximum part temperature not read')
        if 'ambient' in F:
            P['ambient_temperature_C'] = dict(min=F['ambient'][0],max=F['ambient'][1],cond=F['ambient'][2],src='ds',loc=f'Doc {doc}-1 (p. 1) "Ambient temperature"')
        if 'storage' in F:
            P['storage_temperature_C'] = dict(min=F['storage'][0],max=F['storage'][1],cond='component'+(f"; tape and reel {F['tape'][0]} to +{F['tape'][1]} °C" if 'tape' in F else ''),src='ds',loc=f'Doc {doc}-1 (p. 1) "Storage temperature"')
        if 'volts' in F:
            more = f"; may be higher for some part numbers (note {F['volt_note']})" if F.get('volt_note') else ''
            P['voltage_max_V'] = dict(max=F['volts'],cond='series operating voltage'+more,src='ds',loc=f'Doc {doc}-1 (p. 1) "Operating voltage"')
        mass = F['mass_by_head'].get(head) or F.get('mass')
        if mass:
            P['mass_g'] = dict(dict(typ=mass[0]) if mass[0]==mass[1] else dict(min=mass[0],max=mass[1]),cond=f"{head if head in F['mass_by_head'] else self.name} series range",src='ds',loc=f'Doc {doc} "Weight"')
        own = next((p for rx,p in cfg.get('package',{}).items() if re.match(rx,base)),None)
        thick = dict(own['thick'],src='ds',loc=f'Doc {doc}-2 (p. 2) side view') if own and 'thick' in own else None if own else self.sibling(base)['params'].get('body_thickness_mm')
        if thick:
            P['body_thickness_mm'] = thick
        define(P,drop=last,rise=rises[-1] if rises else None)
        C = {}
        self.current_curve(base,r,L,P,C,gaps,notes,where,note,tol)
        C['inductance_drop_vs_current'] = dict(x='current_A',y='drop_fraction',points=[[0,0]]+[[i,d/100] for i,d in knots(r,drops)],cond='25 °C, DC; drop relative to the zero-current inductance',src='ds',
            loc=f"{where}, Isat columns{note('isat')}",method='table',note='Table knots. The 0 A point is definitional.'+same_current(r,drops))
        if rises:
            C['temperature_rise_vs_current'] = dict(x='current_A',y='temperature_rise_K',points=[[0,0]]+[[r[f'r{d}'],d] for d in rises],
                cond=f"25 °C ambient, DC; reference only, the maker's test board is not described (note {n['irms']}). The 0 A point is definitional.",src='ds',loc=f"{where}, Irms columns{note('irms')}",method='table')
        self.level = None
        self.frequency_curves(base,L,P,C,gaps)
        self.doubt = None
        model = self.spice_part(base,L,r,dcr,P,C,gaps,notes)
        gaps.append(dict(key='core_loss_large_signal',reason='Coilcraft publishes loss against ripple current and DC bias only through its web calculator (www.coilcraft.com/coreloss), which answers automated requests '
                         'with HTTP 403; no large-signal loss numbers.'+(' loss_model is the small-signal SPICE-model fit.' if model else '')))
        derating = 'its temperature derating is on a web page that answers automated requests with HTTP 403' if F['derating'] else 'no temperature derating is published in it'
        gaps.append(dict(key='inductance_vs_current_other_temperatures',reason=f'Doc {doc} gives the saturation data at 25 °C only; {derating}.'))
        gaps.append(dict(key='dcr_temperature_coefficient',reason=f'Not published in Doc {doc}.'))
        pk = package(self.name,cfg,base,self.sibling(base))
        if own:
            absent = drawn(self.pdf,None,own.get('printed',[*own['body'],*own.get('pads',())]))
            if absent and not cfg.get('outline_drawing'):
                raise ValueError(f'{base}: drawing numbers {absent} are not printed in the sheet')
        if 'lands_mm' not in pk:
            gaps.append(dict(key='lands_mm',reason=own['noland']))
        shield = cfg.get('shield','shielded')
        core = F.get('core') or cfg['core']
        kind = f'{shield} {core}-core' if core!='ferrite' else f'{shield} ferrite'
        body = pk['body_mm']
        amps = '/'.join(fmt(r[f'i{d}']) for d in drops)
        pct = '/'.join(str(d) for d in drops)
        irms = f", Irms {'/'.join(fmt(r[f'r{d}']) for d in rises)} A at {'/'.join(map(str,rises))} °C rise" if rises else ''
        dtext = f"{fmt(dcr['typ'])}/{fmt(dcr['max'])} mOhm typ/max" if len(dcr)==2 else f"{fmt(*dcr.values())} mOhm {next(iter(dcr))}"
        volts = f"; {fmt(F['volts'])} V" if 'volts' in F else ''
        summary = (f"{fmt(L)} µH ±{tol:g} % {kind} power inductor ({head}), {body[0]:g} × {body[1]:g} × {body[2]:g} mm, DCR {dtext} at 25 °C, Isat {amps} A at {pct} % drop{irms}, "
                   f"SRF {fmt(r[srf])} MHz{'' if srf=='srf' else ' min'}{volts}{'; AEC-Q200' if F.get('aec') else ''}.")
        packs = [f"{base}{r['letters'][:2]}{c} ({F['packs'][c]}-inch reel)" for c in sorted(F['packs'])] or [mpn]
        if mpn not in packs[0]:
            packs.sort(key=lambda v:not v.startswith(mpn))
        gaps_have = {g['key'] for g in gaps}
        rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer='Coilcraft',status='research record',summary=summary,
                   family=f"Coilcraft {head}, {shield}, {core} core, power inductor",variants=packs,sources=[self.ds]+([self.sp] if model or 'impedance_vs_frequency' in C or self.doubt else []),
                   package=pk,params=P,curves=C)
        rec['class'] = 'inductor'
        order = ('schema','mpn','manufacturer','class','status','summary','family','variants','sources','package','params','curves')
        rec = {k:rec[k] for k in order}
        if model:
            rec['loss_model'] = model
        if 'impedance_vs_frequency' in C:
            rec['models'] = [dict(url=self.sp['url'],kind='spice',note='Coilcraft Document 267 lumped-element table; the element values of the row were evaluated with numpy. No licence terms stated beyond a disclaimer.')]
        rec['models'] = rec.get('models',[])+[dict(url='https://www.coilcraft.com/coreloss',kind='loss-tool',note='Core and winding loss calculator named by Coilcraft; answers automated requests with HTTP 403, nothing extracted.')]
        for key in partlib.REQUIRED['inductor']:
            if key not in P and key not in C and key not in gaps_have and key!='loss_model' and key not in {g['key'] for g in gaps}:
                gaps.append(dict(key=key,reason=f'Not given in Doc {doc}.'))
        rec['gaps'] = gaps
        own = cfg.get('part_notes',{}).get(base,[])
        axis = [t for t in own if ' axis is printed ' in t or "'s inductance axis" in t]
        doubts = [d for d in (self.doubt,self.level) if d]+[dict(kind='figure',keys=['inductance_vs_current'],says=t,used='the axis as corrected; everything else as printed') for t in axis]
        if doubts:
            rec['ambiguities'] = doubts
        rec['notes'] = notes+[t for t in own if t not in axis]+cfg.get('say',[])+['Isat and Irms are typical 25 °C values; Irms depends on the board. Pin numbers are this record\'s convention.']
        return rec

    def current_curve(self,base,r,L,P,C,gaps,notes,where,note,tol):
        doc = self.facts['doc']
        accept = self.cfg.get('accept',{}).get(base,())
        name,got = self.figs.find(self.figs.li,r['L'])
        got = self.mine(base,got)
        drops = [d for d in (10,20,30) if f'i{d}' in r]
        if len(got)>1:
            raise ValueError(f'{base}: {len(got)} L(I) panels for {name} µH')
        if not got:
            gaps.append(dict(key='inductance_vs_current_figure',reason=f'Doc {doc} draws no L against current curve for this value.'))
            if len(drops)==3:
                C['inductance_vs_current'] = dict(x='current_A',y='inductance_uH',points=[[0,L]]+[[i,sig(L*(1-d/100),5)] for i,d in knots(r,drops)],cond='25 °C, DC; table knots scaled to the nominal inductance',src='ds',
                    loc=f"{where}, Inductance and Isat 10/20/30 % drop columns{note('isat')}",method='computed',
                    note='Computed: nominal inductance × (1 - drop) at the table Isat currents; the shape between the knots and beyond the last one is not published.'+same_current(r,drops))
            else:
                gaps.append(dict(key='inductance_vs_current',reason=f"Doc {doc} draws no curve for this value; the table gives only the {drops[-1]} % point (inductance_drop_vs_current)."))
            return
        fig,curve = got[0]
        k,unit = self.cfg.get('L_scale',1),self.unit
        curve = [(x,y*k) for x,y in monotone(curve)]
        x0,x1,y0,y1 = fig['limits']
        start = curve[0][0]
        first = abs(start)<.01*x1 if fig['x']=='linear' else start<.35*r[f'i{drops[0]}']
        if not first:
            if 'late' not in accept:
                raise ValueError(f'{base}: the L(I) curve starts at {start:.3g} A')
        top = curve[0][1]
        curve = [(max(x,0),y) for x,y in curve]
        curve = monotone([(0.,top)]+[p for p in curve if p[0]>.002*x1 or fig['x']=='log'])
        if abs(top/L-1)>tol/100+.02 and 'level' not in accept:
            raise ValueError(f'{base}: the L(I) curve starts at {top:.4g} µH, nominal {L:g}')
        checks = saturation(r,curve)
        off = [(d,at-d/100) for d,_,_,at in checks if at is not None]
        worst = max((abs(o) for _,o in off),default=None)
        early = [a/i-1 if a else None for _,i,a,_ in checks]             # a ferrite's knee is steep: there the current is the fair measure
        near = all(e is not None and abs(e)<=NEAR for e in early)
        if worst is not None and worst>FAR and not near and 'drop' not in accept:
            raise ValueError(f'{base}: figure and table disagree, drops {[(d,round(o,3)) for d,o in off]}, currents {[e and round(e,2) for e in early]}')
        fake = dict(limits=(0 if fig['x']=='linear' else x0,x1,y0*k,y1*k),x='linear',y=fig['y'])
        pts,step = thin(curve,fake,tol=.0012,most=40)
        res = max(fig['ax']['res'],fig['ay']['res'])
        x0 = 0 if fig['x']=='linear' and abs(x0)<1e-3*x1 else x0
        y0 = 0 if fig['y']=='linear' and abs(y0)<1e-3*y1 else y0
        frame = f"{'log' if fig['x']=='log' else 'linear'} 0-{x1:.4g} A" if fig['x']=='linear' else f'log {x0:.3g}-{x1:.4g} A'
        frame += f", {'log ' if fig['y']=='log' else ''}{max(y0,0):.3g}-{y1:.4g} {unit}"
        loc = f"Doc {doc}, p. {fig['page']}, \"L vs Current\", {'panel' if len(fig['names'])==1 else 'curve'} labelled {name:g} {unit}; axes {frame}"
        per = lambda a,lo,hi:230.3*math.log10(hi/lo)*(.0015+fig[a]['res']) if fig[a]['kind']=='log' else 100*(.003+fig[a]['res'])       # 0.15 % of the axis length, in per cent of the value
        say = (f'±{max(.3,100*(res+step)):.1f} % of full scale in x and y: the drawn vector path, axes fitted to the grid lines of the labels (largest grid residual {res:.2%} of an axis); the vendor curve is a smoothed typical curve'
               if fig['x']=='linear' and fig['y']=='linear' else f"±{per('ay',y0,y1):.1f} % in L and ±{per('ax',x0,x1):.1f} % in current: logarithmic axes fitted to the grid lines of the labels (largest residual {res:.2%} of an axis); vector path; smoothed typical vendor curve")
        full = max(.3,100*(res+step))/100*y1*k
        share = per('ay',y0,y1)/100 if fig['y']=='log' else 0
        raw = dense(curve,fig['x']=='log',fig['y']=='log')
        if 'log' in (fig['x'],fig['y']):            # thin() works in the figure's own axes; the record is read by straight lines
            pts = sparse(raw,(lambda y:.4*share*y) if share else lambda y:.0012*y1*k)
        pts = [[sig(x),sig(y)] for x,y in pts]
        limit = (lambda y:share*y) if share else lambda y:full
        pts = fill(pts,raw,limit,lambda x,y:[sig(x),sig(y)])
        refuse_far(pts,raw,limit,f'{base} inductance_vs_current')
        cond = '25 °C, DC bias, typical vendor curve'
        C['inductance_vs_current'] = dict(x='current_A',y='inductance_uH',points=pts,cond=cond,src='ds',loc=loc,method='digitized',uncertainty=say)
        words = [f"{d} % at {a:.4g} A (table {i:g} A)" if a else f"{d} % not reached (table {i:g} A)" for d,i,a,_ in checks]
        text_ = f"Curve ends at {curve[-1][0]:.4g} A, {curve[-1][1]:.4g} µH. From its own 0 A value ({top:.4g} µH, {top/L-1:+.1%} from nominal) it drops {', '.join(words)}."
        if start>.002*x1:
            text_ += f' The drawn curve starts at {start:.3g} A; the 0 A point is that value.'
        C['inductance_vs_current']['note'] = text_
        P['inductance_zero_current_figure_uH'] = dict(typ=sig(top),cond='25 °C, typical curve at 0 A',src='ds',loc=loc,method='digitized',uncertainty=say)
        if worst is not None and worst>SAY:
            notes.append('inductance_vs_current, figure vs table: at the table saturation currents '+', '.join(f"{r[f'i{d}']:g} A ({d} %)" for d,_ in off)+' the curve is down '
                         +', '.join(f'{100*(d/100+o):.1f} %' for d,o in off)+f' from its 0 A value. The table (isat_{drops[-1]}pct_A) is the typical rating.')
        past = [(d,i,a) for d,i,a,at in checks if at is None and a and abs(a/i-1)>.05]      # the drawn curve is over before the table current
        if past:
            notes.append('inductance_vs_current, figure vs table: the curve ends before the table current; it reaches '+', '.join(f'{d} % drop at {a:.4g} A (table {i:g} A)' for d,i,a in past)
                         +f'. The table (isat_{drops[-1]}pct_A) is the typical rating.')
        self.last = dict(base=base,start=top/L-1,checks=checks,off=off,res=res)

    def frequency_curves(self,base,L,P,C,gaps):
        doc = self.facts['doc']
        name,got = self.figs.find(self.figs.lf,self.rows[base]['L'])
        got = self.mine(base,got)
        k = self.cfg.get('L_scale',1)
        if len(got)==1:
            fig,curve = got[0]
            curve = [(x,y*k) for x,y in monotone(curve)]
            raw = dense(curve,fig['x']=='log',fig['y']=='log')
            pts = [[sig(x),sig(y)] for x,y in sparse(raw,lambda y:.005*y)]
            pts = fill(pts,raw,lambda y:.01*y,lambda x,y:[sig(x),sig(y)])
            refuse_far(pts,raw,lambda y:.01*y,f'{base} inductance_vs_frequency')
            x0,x1,y0,y1 = fig['limits']
            loc = f"Doc {doc}, p. {fig['page']}, \"L vs Frequency\", curve labelled {name:g} {self.unit}; axes {fig['x']} {x0:.3g}-{x1:.4g} MHz, {fig['y']} {max(y0,0):.3g}-{y1:.4g} {self.unit}"
            say = f"±2 % in f and L: logarithmic axes fitted to the grid lines of the labels (largest residual {max(fig['ax']['res'],fig['ay']['res']):.2%} of an axis); straight lines between the points stay within 0.5 % of the drawn curve; curve told apart by its level among the printed values; smoothed typical vendor curve"
            C['inductance_vs_frequency'] = dict(x='frequency_MHz',y='inductance_uH',points=pts,cond='0 Adc, small signal, 25 °C; typical vendor curve',src='ds',loc=loc,method='digitized',uncertainty=say,
                note=f'The plotted curve ends at {curve[-1][0]:.4g} MHz, {curve[-1][1]:.4g} µH (table SRF {fmt(self.rows[base].get("srf",self.rows[base].get("srfmin",0)))} MHz).')
            at = interp(curve,1.)
            if at:
                low = interp(curve,self.figs.test) or curve[0][1]       # below resonance
                if not .8<=low/L<=1.25:
                    self.level = dict(kind='figure',keys=['inductance_vs_frequency','inductance_1MHz_figure_uH'],used='the curve as drawn, not scaled; inductance_uH holds the table value',
                        says=f'inductance_vs_frequency, figure vs table: the curve labelled {name:g} {self.unit} stands at {fmt(sig(low,3))} µH at {fmt(self.figs.test)} MHz, {low/L-1:+.0%} from the {fmt(L)} µH of the table; the other curves of the figure lie within 25 % of theirs.')
                P['inductance_1MHz_figure_uH'] = dict(typ=sig(at),cond='typical curve, 1 MHz, 0 Adc',src='ds',loc=loc,method='digitized',uncertainty=say)
        else:
            gaps.append(dict(key='inductance_vs_frequency',reason=f'Doc {doc} '+self.cfg.get('lf_gap','draws no L against frequency curve that can be assigned to this value.')))
        name,got = self.figs.find(self.figs.esr,self.rows[base]['L'])
        got = self.mine(base,got)
        if len(got)==1:
            fig,curve = got[0]
            curve = [(x,y) for x,y in monotone(curve) if y>0]
            raw = dense(curve,fig['x']=='log',fig['y']=='log')
            pts = fill(sparse(raw,lambda y:.0015*fig['limits'][3]),raw,lambda y:.004*fig['limits'][3])
            res = max(fig['ax']['res'],fig['ay']['res'])
            C['esr_vs_frequency_figure'] = dict(x='frequency_MHz',y='resistance_ohm',points=[[sig(x),sig(max(y,0))] for x,y in pts],cond='0 Adc, small signal, 25 °C; typical vendor curve',src='ds',
                loc=f"Doc {doc}, p. {fig['page']}, \"ESR vs Frequency\", curve labelled {name:g} {self.unit}; axes {fig['x']} {fig['limits'][0]:.3g}-{fig['limits'][1]:.4g} MHz, linear 0-{fig['limits'][3]:.4g} ohm",method='digitized',
                uncertainty=f"±{sig(.004*fig['limits'][3],2):g} ohm: linear axis, so values below about {sig(.02*fig['limits'][3],2):g} ohm are not resolved; curve told apart by the order of the printed values")

    def spice_part(self,base,L,r,dcr,P,C,gaps,notes):
        alias = self.cfg.get('spice_row',{}).get(base,base)
        why = None
        if not self.spice:
            why = 'Coilcraft\'s web address for the SPICE table of this series answers 404, and the model pages of the site refuse automated requests'
        elif alias not in self.spice:
            why = f'Document 267 for this series has no row for {base}'
        if why is None:
            e,raw = self.spice[alias]
            sheet = dcr.get('typ',dcr.get('max'))
            if not .8<=e['k3']/L<=1.25 or not .6<=e['R2']*1e3/sheet<=1.5:
                why = f"the Document 267 row (k3 {raw['k3']} µH, R2 {raw['R2']} ohm) does not fit the table (L {L:g} µH, DCR {sheet:g} mOhm)"
        odd = why is None and self.odd.get(alias)
        doubt = None
        if odd:
            said = lambda key:f"{key} k1 {self.spice[key][1]['k1']}, k2 {self.spice[key][1]['k2']}"
            doubt = (f"The Document 267 row of this part stands apart: at 200 kHz its ripple loss per µH is at least {odd[0]:.2g} times {'above' if odd[1] else 'below'} that of each neighbour in value. "
                     f"Printed: {said(alias)}; neighbours: {'; '.join(said(n) for n in odd[2])}. {'Most likely a misprint' if base in self.cfg.get('misprint',()) else 'A misprint, or a different fit'}: the document does not say.")
            full = ', '.join(f'{x} {raw[x]}' for x in ('R1','R2','C',*ELEMENTS[3:]))
            if base in self.cfg.get('misprint',()):
                why = f'the Document 267 row looks misprinted (see ambiguities): loss from it would be far {"above" if odd[1] else "below"} that of the neighbouring values, so nothing computed from it is kept'
                self.doubt = dict(kind='document',keys=[],says=f'{doubt} Whole row: {full}.',used='no loss_model, AC resistance or impedance: the row is only quoted here')
            else:
                self.doubt = dict(kind='document',keys=['ac_resistance_vs_frequency','ripple_loss_vs_frequency'],says=doubt,used='as printed; loss_model and the curves computed from the row carry the doubt')
        if why:
            if 'esr_vs_frequency_figure' not in C:
                gaps.append(dict(key='ac_resistance_vs_frequency',reason=f'No SPICE model: {why}.'))
            gaps.append(dict(key='loss_model',reason=f'{why[0].upper()+why[1:]}; the sheet has no core-loss data.'))
            return None
        same = lambda a,b:abs(a/b-1)<.011
        dcr_is = ('the table typical DCR' if 'typ' in dcr and same(e['R2']*1e3,dcr['typ']) else 'the table maximum DCR' if 'max' in dcr and same(e['R2']*1e3,dcr['max']) else '')
        p,c,model,srf = spice_facts(e,raw,alias,dcr_is,'Document 267 table')
        P.update(p)
        C.update(c)
        if model and doubt:
            model['note'] = 'DOUBTFUL ROW, see ambiguities: the loss differs from that of every neighbouring value. '+model['note']
        if not model:
            gaps.append(dict(key='loss_model',reason='The frequency range of the SPICE model is too narrow for the harmonics of a ripple current.'))
        at1 = float(impedance(e,1e6)[0].imag)/(2*np.pi) if e['lo']<=1<=e['hi'] and (not srf or srf>1.5) else None
        notes.append(f"SPICE model beside the table: SRF {f'{sig(srf)} MHz' if srf else 'outside the model range'} (table {fmt(r.get('srf',r.get('srfmin',0)))} MHz); R2 {sig(e['R2']*1e3)} mOhm "
                     f"(table {'/'.join(fmt(v) for v in dcr.values())} mOhm {'/'.join(dcr)})"+(f'; inductance at 1 MHz {sig(at1)} µH' if at1 else '')+
                     '. R2 in series with (RVAR1 + LVAR) || (R1 + C) || RVAR2, RVAR1 = k1*sqrt(f), RVAR2 = k2*sqrt(f), LVAR[µH] = k3 - k4*ln(k5*f). Coilcraft fitted the elements to small-signal impedance without DC bias; they are not individually physical.')
        return model


# ---------------------------------------------------------------- comparison with a record already in the library

def compare(old,new):
    """Lines that differ: numbers of common params by more than their last digit, common curves by more than 0.5 % of their range."""
    out = []
    for k,p in old['params'].items():
        q = new['params'].get(k)
        if q is None:
            out.append(f'  - {k} only in the library')
            continue
        for s in ('min','typ','max'):
            if (s in p)!=(s in q) or s in p and abs(p[s]-q[s])>1e-9+(.006 if p.get('method') in ('digitized','model') else 1e-6)*abs(p[s]):
                out.append(f'  - {k}.{s}: library {p.get(s)}, read {q.get(s)}')
    out += [f'  - {k} only read now' for k in new['params'] if k not in old['params']]
    for k,c in old['curves'].items():
        q = new['curves'].get(k)
        if q is None:
            out.append(f'  - curve {k} only in the library')
            continue
        span = max(y for _,y in c['points'])
        inside = [(x,y,interp(q['points'],x)) for x,y in c['points']]
        got = [(abs(y-z)/(span if c['method'] in ('digitized','computed','table') else abs(y)),x,y,z) for x,y,z in inside if z is not None]
        logs = 'frequency' in c['x']
        worst = max(got) if got else None
        limit = .012 if logs else .005
        if worst is None or worst[0]>limit:
            out.append(f'  - curve {k}: {worst and f"{worst[0]:.2%} at {worst[1]:g}: library {worst[2]:g}, read {worst[3]:.4g}"}')
        if c['method']!=q['method']:
            out.append(f"  - curve {k}: library {c['method']}, now {q['method']}")
    out += [f'  - curve {k} only read now' for k in new['curves'] if k not in old['curves']]
    if 'loss_model' in old and 'loss_model' in new:
        a,b = old['loss_model']['coefficients'],new['loss_model']['coefficients']
        if any(abs(a[k]-b[k])>.003*abs(a[k]) for k in a):
            out.append(f'  - loss_model: library {a}, now {b}')
    elif ('loss_model' in old)!=('loss_model' in new):
        out.append('  - loss_model '+('only in the library' if 'loss_model' in old else 'only now'))
    p,q = old['package'],new['package']
    if p['body_mm']!=q['body_mm'] or p.get('lands_mm')!=q.get('lands_mm'):
        out.append(f"  - package: library {p['body_mm']} {p.get('lands_mm')}, now {q['body_mm']} {q.get('lands_mm')}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('what',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--check',action='store_true',help='compare with the existing records, write nothing')
    ap.add_argument('--dry',action='store_true',help='build, report, write nothing')
    ap.add_argument('--again',action='store_true',help='rewrite records this generator wrote before')
    ap.add_argument('--panels',action='store_true')
    a = ap.parse_args(argv)
    failed = 0
    names = list(SERIES) if a.what==['all'] else [s for s in SERIES if any(w==s or w.startswith(s+'-') or any(w.split('-')[0]==h for h in SERIES[s].get('heads',())) for w in a.what)]
    for name in names:
        S = Series(name,a.cache,a.out)
        for t in S.figs.trouble:
            print('   figure not used:',name,t)
        if a.panels:
            for store in ('li','lf','esr'):
                for v,got in sorted(getattr(S.figs,store).items()):
                    for fig,c in got:
                        print(store,v,f"p{fig['page']} panel {fig['n']} limits {[sig(x) for x in fig['limits']]} res {max(fig['ax']['res'],fig['ay']['res']):.2%} curve {[sig(x) for x in c[0]]} .. {[sig(x) for x in c[-1]]}")
            continue
        for base in S.rows:
            mpn = S.mpn(base)
            if a.what!=['all'] and name not in a.what and not any(w in (base,mpn,base.split('-')[0]) for w in a.what):
                continue
            path = Path(a.out)/partlib.filename(mpn)
            have = path.exists()
            if a.check!=have and not (a.dry or a.again):
                continue
            if a.again and have and not partlib.load(path)['family'].startswith('Coilcraft '):
                continue
            S.last = None
            try:
                rec = partlib.annotate(S.record(base))
            except ValueError as e:
                print(mpn,'FAILED:',e)
                failed += 1
                continue
            bad = partlib.check(rec)+partlib.missing(rec)
            if bad:
                print(mpn,'FAILED:','; '.join(bad))
                failed += 1
                continue
            sat = S.last and ' '.join(f"{d}%:{i:g}A fig {f'{x:.3g}' if x else '-'} ({'-' if at is None else f'{100*at:.1f}%'})" for d,i,x,at in S.last['checks'])
            print(mpn,f"L0 {S.last['start']:+.1%} {sat}" if sat else 'no L(I) curve')
            if a.check:
                print('\n'.join(compare(partlib.load(path),rec)))
            elif not a.dry:
                partlib.write(path,rec)
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
