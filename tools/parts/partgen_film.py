# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for film capacitors from the ratings tables of series data sheets.

    python partgen_film.py CACHE_DIR SERIES [PART ...] [--spread N] [--out records/capacitor] [--list]

SERIES is a key of SHEETS: KEMET C4AQ-M, C4AU, R76, R76H; Cornell Dubilier 940C, 942C, 943C, 944U, 945U, 947C, BLC, UNL; TDK B3277, B3267,
B3267L, B3262; Vishay MKP1848C; WIMA MKP10, MKP4, MKS4, FKP1, SNFP, SNMP, SMDPET, SMDPPS;
Panasonic ECHU. CACHE_DIR holds the sheet under the name in SHEETS, fetched
beforehand. Options as in partgen_tantalum.py: every row is read, a row that does not fit is printed, `--spread` picks parts far apart.
A film capacitor has no polarity: the pins are the two ends. An ESR stands under the frequency the sheet gives (esr_10kHz_mohm); where the
sheet has none it is esr_mohm. An ESR marked "computed" is tan delta / (2 pi f C) with the tan delta of the sheet at that frequency.
Each fact that is not in the ratings table names the sentence it rests on (`say`); the program stops when the sheet no longer holds it.
Needs pdftotext.
"""
import argparse
import re
import subprocess
import sys
from math import exp,log,pi
from statistics import median
from pathlib import Path

import _haslam  # noqa: F401
import figvec
from haslam.parts import library as partlib
from partgen_murata import sig
from partgen_tantalum import flat, page_of, pages, source, spread

PP,PET,PPS = 'film polypropylene','film polyester','film PPS'
TOL = {'J':5,'K':10,'M':20}
NOT_SAID = 'the sheet does not say whether typical or a limit'
TWO = {'1':'one end, not polarised','2':'other end, not polarised'}
FOUR = {'1':'lead at one end, not polarised','2':'second lead at the same end as 1','3':'lead at the other end','4':'second lead at the same end as 3'}


class Facts:
    """The facts of one record while they are collected."""
    def __init__(self,pdf,row):
        self.pdf,self.row = pdf,row
        self.P,self.C,self.gaps,self.notes,self.doubts = {},{},[],[],[]

    def put(self,k,cond,loc=None,method=None,**v):
        self.P[k] = dict(**{a:float(sig(b)) for a,b in v.items()},cond=cond,src='sheet',loc=loc or self.row,**({'method':method} if method else {}))

    def say(self,k,cond,pattern,label,method=None,**v):
        self.put(k,cond,f'p. {page_of(self.pdf,pattern)} "{label}"',method,**v)

    def gap(self,k,reason):
        self.gaps.append(dict(key=k,reason=reason))

    def doubt(self,keys,says,used,kind='document'):
        self.doubts.append(dict(kind=kind,keys=keys,says=says,used=used))

    def note(self,text,pattern=None):
        self.notes.append(text.replace('{p}',f'p. {page_of(self.pdf,pattern)}') if pattern else text)

    def basics(self,r,cond='1 kHz'):
        self.put('capacitance_uF',(cond+'; ' if cond else '')+'limits computed as nominal x (1 +- tolerance)',method='computed',min=r['cap']*(1-r['tol']/100),typ=r['cap'],max=r['cap']*(1+r['tol']/100))

    def temperatures(self,pattern,label,lo,hi,rated,what='operating temperature'):
        self.say('temperature_min_C',what,pattern,label,min=lo)
        self.say('temperature_max_C',what+(f', at a reduced voltage above {rated} °C' if hi>rated else ''),pattern,label,max=hi)

    def box(self,r,loc,pins=2):
        L,T,H = r['L'],r['T'],r['H']
        return dict(name=f"radial box {r.get('Tn',T):g} x {r.get('Hn',H):g} x {r.get('Ln',L):g} mm, {r['pitch']:g} mm pitch"+(f', {pins} leads' if pins!=2 else ''),body_mm=[L,T,H],pins=dict(FOUR if pins==4 else TWO),src='sheet',loc=loc+'; pin numbers are those of this record')


def lines(pdf):
    for n,p in enumerate(pages(pdf),1):
        for l in p.splitlines():
            yield n,flat(l.replace('\t',' ')).strip()


def nums(text):
    return [None if t in ('-','–','/') else float(t.replace(',','')) for t in text.split()]


# ---- KEMET --------------------------------------------------------------------------------------------------------------------------------
N = r'[\d.,]+'


def c4a_rows(key,pdf):
    found,lost = [],[]
    for n,l in lines(pdf):
        m = re.search(r'\bC4A[QU][A-Z0-9]{10,}$',l)
        if not m:
            continue
        v = l[:m.start()].split()
        if len(v)!=14 or len(m[0])!=15:
            lost.append(l)
            continue
        cap,V,T,H,L,S,S1,dv,ipk,esl,esr,irms,rth,_ = nums(' '.join(v))
        pn = m[0]
        found.append(dict(pn=pn,page=n,cap=cap,V=V,T=T,H=H,L=L,pitch=S,row_pitch=S1,dv=dv,ipk=ipk,esl=esl,esr=esr,irms=irms,rth=rth,code=pn[5]+pn[13],tol=TOL[pn[14]]))
    return found,lost


def c4a(key,r,f):
    pdf,V = f.pdf,r['V']
    f.basics(r,'25 °C')
    f.say('capacitance_tolerance_pct','tolerance code '+r['pn'][-1]+', 25 °C',r'Capacitance Tolerance ±5% \(J\) or ±10% \(K\)','Electrical Characteristics',min=-r['tol'],max=r['tol'])
    head = next(m for m in re.finditer(r'VOP70 at 70°C = ([\d,]+) VDC; VNDC at 85°C = ([\d,]+) VDC; VOP105 at 105°C = ([\d,]+) VDC',flat(pages(pdf)[r['page']-1])) if float(m[2].replace(',',''))==V)
    v70,_,v105 = [float(x.replace(',','')) for x in head.groups()]
    at = f"p. {r['page']} heading of the group"
    f.put('rated_V','DC, hot spot up to 85 °C',max=V)
    f.put('operating_70C_V','DC, hot spot up to 70 °C',at,max=v70)
    f.put('category_V','DC, hot spot at 105 °C',at,max=v105)
    f.say('surge_V','1.5 x rated voltage at 25 °C, at most 10 times in a lifetime',r'Surge Voltage 1\.5 \* VNDC for maximum 10 times in a lifetime at 25°C','Electrical Characteristics','computed',max=1.5*V)
    f.temperatures('Temperature Range −55°C to \\+105°C','General Technical Data',-55,105,85)
    f.put('dv_dt_V_us','',max=r['dv'])
    f.put('peak_current_A','repetitive peak',max=r['ipk'])
    f.put('esl_nH',NOT_SAID,typ=r['esl'])
    f.put('esr_10kHz_mohm','10 kHz, 70 °C; '+NOT_SAID,typ=r['esr'])
    page_of(pdf,r'Irms value that leads to a ΔT of ≈ 30°C in the hot spot')
    f.put('ripple_current_10kHz_70C_A','10 kHz, 70 °C ambient, rms, about 30 K rise of the hot spot',max=r['irms'])
    f.put('thermal_resistance_K_W','hot spot to ambient',typ=r['rth'])
    f.gap('esr_100kHz_mohm','the sheet gives the ESR at 10 kHz only, see esr_10kHz_mohm')
    f.gap('dissipation_factor_fraction','the sheet gives only the loss of the film itself, tan delta 0 <= 0.0002 at 10 kHz')
    page_of(pdf,r'Dissipation Factor PP Typical (≤ 0.0002 at 10 kHz with T = 25°C ±5°C )?\(tgδ0\)( ≤ 0.0002 at 10 kHz)?')
    f.say('endurance_s','500 h + 500 h, 1.3 x rated voltage at 85 °C',r'Endurance Test - IEC 61071 500 hours \+ 500 hours at 1.3 x VNDC at 85°C','General Technical Data',min=3.6e6)
    f.note('Life expectancy ({p}): 120000 h at the rated voltage with the hot spot at 70 °C, 60000 h at 85 °C, 40000 h at the 105 °C voltage with the hot spot at 105 °C.',r'120,000 hours at VNDC at hot spot temperature THS = \+70°C 60,000 hours at VNDC')
    f.note('The peak-to-peak ripple voltage must stay below 0.2 x rated voltage ({p}).',r'ripple voltage shall not exceed 0.2 x VNDC')
    page = page_of(pdf,'Dimensions – Millimeters')
    rows = []
    for n,l in lines(pdf):
        q = re.fullmatch(rf"{r['code'][0]} {r['code'][1]} ([\d.]+) ±0.4 (\S+) \S+ ([\d.]+) (\S+) ([\d.]+) (\S+) ([\d.]+) (\S+) 6 \S+ ([\d.]+) ±0.05",l)
        if n==page and q:
            rows.append(q)
    q, = rows
    if [float(q[1]),float(q[3]),float(q[5]),float(q[7])]!=[r['pitch'],r['T'],r['H'],r['L']]:
        raise ValueError(f"size {r['code']}: dimensions {q[0]} differ from the row")
    if r['row_pitch'] and float(q[2])!=r['row_pitch']:
        raise ValueError('S1')
    up = lambda t:float(re.match(r'[±+]([\d.]+)',t)[1])
    r |= dict(Hn=r['H'],Tn=r['T'],Ln=r['L'],H=sig(r['H']+up(q[6])),T=sig(r['T']+up(q[4])),L=sig(r['L']+up(q[8])))
    f.put('lead_pitch_mm','S',f"p. {page} \"Dimensions\", size {r['code']}",min=r['pitch']-.4,typ=r['pitch'],max=r['pitch']+.4)
    if r['row_pitch']:
        f.put('lead_row_pitch_mm','S1, between the two leads of one end',f"p. {page} \"Dimensions\", size {r['code']}",min=r['row_pitch']-.4,typ=r['row_pitch'],max=r['row_pitch']+.4)
    f.put('lead_diameter_mm','F',f"p. {page} \"Dimensions\", size {r['code']}",min=float(q[9])-.05,typ=float(q[9]),max=float(q[9])+.05)
    pins = {'U':2,'W':4}[r['pn'][6]]
    if (pins==4)!=bool(r['row_pitch']):
        raise ValueError(f'{pins} leads, but S1 is {r["row_pitch"]}')
    return f.box(r,f"p. {page} \"Dimensions\", size {r['code']}, largest dimensions",pins)


def r76_all(key,pdf):
    """R76 rows have a fourteenth column, the thermal resistance."""
    found,lost = [],[]
    for n,l in lines(pdf):
        m = re.search(r'\b(76([IMPQTU])[A-Z]\d(\d{3})\(1\)(\w\w)\(2\)) (R\1)$',l)
        if not m:
            if re.search(r'R76[A-Z]{2}\d{4}\(1\)',l):
                lost.append(l)
            continue
        v = l[:m.start()].split()
        volts = dict(I=250,M=400,P=630,Q=1000,T=1600,U=2000)[m[2]]
        code = re.search(r'76[A-Z]{2}(\d)(\d{3})',m[1])
        pf = int(code[2])*10.**(int(code[1]))
        if len(v)!=14 or float(v[0].replace(',',''))!=volts or abs(pf/1e6-float(v[2]))>.011*float(v[2]):
            lost.append(l)
            continue
        V,ac,cap,T,H,L,S,dv,k0,ipk,esl,esr,irms,rth = nums(' '.join(v))
        found.append(dict(pn=m[5].replace('(1)','SE').replace('(2)','K'),page=n,name=m[5],V=V,ac=ac,cap=cap,T=T,H=H,L=L,pitch=S,dv=dv,k0=k0,ipk=ipk,esl=esl,esr=esr,irms=irms,rth=rth,tol=10))
    usual = median(x['irms']**2*x['esr']/1e3*x['rth'] for x in found if x['irms'])
    return [dict(x,usual=usual) for x in found],lost


def r76(key,r,f):
    pdf,V,C,hot = f.pdf,r['V'],r['cap'],key=='R76H'
    if not r['irms']:
        raise ValueError('the row prints a current of 0.0 A')
    amb,hi,tr,cut = (100,125,105,.75) if hot else (85,110,85,.6875)
    f.basics(r,'1 kHz, 20 °C')
    f.say('capacitance_tolerance_pct','tolerance code K',r'K = ±10%','Part Number System',min=-10,max=10)
    f.put('rated_V',f'DC, up to {tr} °C',max=V)
    f.put('rated_ac_V',f'AC, rms, up to {tr} °C',max=r['ac'])
    if hot:
        f.say('category_V','1.25 % per °C from 105 to 125 °C, taken at 125 °C',r'\+105°C to 125°C: 1.25% per °C for VR \(DC and AC\)','Voltage Derating','computed',max=cut*V)
    else:
        f.say('category_V','1.25 % per °C from 85 to 110 °C, taken at 110 °C',r'\+85°C to \+?110°C: 1.25% per °C for VR \(DC and AC\)','Voltage Derating','computed',max=cut*V)
    f.temperatures(rf'Operating Temperature −55°C to \+{hi}°C','Performance Characteristics',-55,hi,tr)
    f.say('rated_temperature_C','highest temperature at the rated voltage',rf'Rated Temperature TR \+{tr}°C for VR','Performance Characteristics',max=tr)
    f.put('dv_dt_V_us','at the rated voltage; below it dV/dt may rise by rated / working voltage',max=r['dv'])
    f.put('peak_current_A','repetitive peak',max=r['ipk'])
    f.put('esl_nH','leads 2 x 4 mm; about',typ=r['esl'])
    rise,ohm = r['irms']**2*r['esr']/1e3*r['rth'],r['irms']/(2*pi*1e5*C*1e-6)
    if rise<.5*r['usual'] and ohm<.5*r['ac']:        # a small part may be limited by its voltage instead of its heat
        f.gap('esr_100kHz_mohm',f"the row prints {r['esr']:g} mohm, which contradicts its own current and thermal resistance, see the ambiguities")
        f.doubt([f'ripple_current_100kHz_{amb}C_A','thermal_resistance_K_W'],f"{f.row} prints an ESR of {r['esr']:g} mohm, {r['irms']:g} A at 100 kHz and {r['rth']:g} K/W: a rise of {rise:.2g} K. The rows of this sheet mean {r['usual']:.0f} K (median), for which this current and thermal resistance need {r['usual']/r['irms']**2/r['rth']*1e3:.2g} mohm.",
                'the printed current and thermal resistance; no ESR.')
    else:
        f.put('esr_100kHz_mohm','100 kHz',max=r['esr'])
    f.put(f'ripple_current_100kHz_{amb}C_A',f'100 kHz, {amb} °C, rms',max=r['irms'])
    f.put('thermal_resistance_K_W','',typ=r['rth'])
    df = ((1e-3*.3,.4e-3,1e-3) if C<=.1 else (.3e-3,.6e-3,None) if C<=1 else (.4e-3,None,None))
    say = r'1 kHz ≤ 0.03% ≤ 0.03% ≤ 0.04% 10 kHz ≤ 0.04% ≤ 0.06% . 100 kHz ≤ 0.10%'
    for k,at,v in zip(('dissipation_factor_fraction','dissipation_factor_10kHz_fraction','dissipation_factor_100kHz_fraction'),('1 kHz','10 kHz','100 kHz'),df):
        if v:
            f.say(k,at+', 25 °C',say,'Dissipation Factor',max=v)
    ir = 1e5 if C<=.33 else 3e4/C
    f.say('insulation_resistance_Mohm','100 V DC, 60 s, 25 °C'+('' if C<=.33 else '; 30000 Mohm x uF / C'),r'≥ 100,000 MΩ ≥ 30,000 MΩ • µF','Insulation Resistance',None if C<=.33 else 'computed',min=ir)
    f.say('endurance_s',f'2000 h, 1.25 x rated voltage at {tr} °C',rf'Endurance Test .{{0,60}}?Temperature: \+{tr}°C ±2°C .{{0,80}}?Voltage applied: 1.25 x V ?R \(DC\) .{{0,80}}?2,000 h','Environmental Test Data',min=7.2e6)
    f.note('The sheet gives the largest voltage and current over frequency as curves for some values ({p} and after); they are not read into this record.',r'Maximum Voltage \(Vrms\) Versus Frequency')
    f.note('Part number: SE = bulk, 4 mm leads (Ordering Options Table), K = +-10 %.')
    dims = [(n,q) for n,l in lines(pdf) if (q := re.fullmatch(rf"{r['pitch']:.1f} ±0.4 {r['T']:.1f} \+([\d.]+)/−[\d.]+ {r['H']:.1f} \+([\d.]+)/−[\d.]+ {r['L']:.1f} \+([\d.]+)/−[\d.]+ ([\d.]+) ±0.05",l))]
    if len(dims)!=1:
        raise ValueError(f"{len(dims)} rows of dimensions for {r['T']:g} x {r['H']:g} x {r['L']:g}")
    page,q = dims[0]
    at = f'p. {page} "Dimensions"'
    f.put('lead_pitch_mm','S',at,min=r['pitch']-.4,typ=r['pitch'],max=r['pitch']+.4)
    f.put('lead_diameter_mm','F',at,min=float(q[4])-.05,typ=float(q[4]),max=float(q[4])+.05)
    r |= dict(Tn=r['T'],Hn=r['H'],Ln=r['L'],T=sig(r['T']+float(q[1])),H=sig(r['H']+float(q[2])),L=sig(r['L']+float(q[3])))
    return f.box(r,at+', largest dimensions')


# ---- Cornell Dubilier ---------------------------------------------------------------------------------------------------------------------
CDE = {'940C':'cap pn T L d esr esl dv ipk irms','942C':'cap pn T L d esr esl dv ipk irms','943C':'cap pn T W L d esr esl dv ipk irms','944U':'pn cap V H esr esl irms cc ca',
       '945U':'pn cap V H esr dv irms','947C':'pn cap V T H S area irms esr esl cc ca mass fig','BLC':'pn cap esr i25 i55 i75 dv ipk cc ca esl area mass case','UNL':'pn cap V T H esr dv ipk i25 i50 i75'}


def cde_rows(key,pdf):
    found,lost,volts,seen = [],[],None,set()
    names = CDE[key].split()
    for n,l in lines(pdf):
        h = re.fullmatch(r'(\d+) Vdc(?: \((\d+) Vac ?\))?',l)
        volts = (float(h[1]),h[2] and float(h[2])) if h else volts
        v = l.split()
        at = names.index('pn')
        if len(v)<=at or not re.match(rf'{key}\d+[KJPSW]\d',v[at]) and not re.match(rf'{key}\d+W\d',v[at]):
            continue
        if len(v)!=len(names):
            lost.append(l)
            continue
        try:
            r = {k:t if k in ('pn','case') else float(t) for k,t in zip(names,v)}
        except ValueError:
            lost.append(l)
            continue
        if 'V' not in r:
            r['V'],r['ac'] = volts
        code = re.match(rf'{key}(\d\d)(\d)[KJ]',r['pn']) if key!='UNL' else None
        if code and abs(int(code[1])*10.**int(code[2])-r['cap'])>.01*r['cap'] and key in ('945U','947C'):
            lost.append(l+'   (part number and capacitance differ)')
            continue
        if key=='944U':
            r['pn'] = r['pn'].replace('*','M')
        if r['pn'] in seen:
            lost.append(l+'   (second row of this part number)')
            continue
        seen.add(r['pn'])
        found.append(dict(r,page=n,tol=5 if key=='BLC' else 10))
    return found,lost


# 947C p. 7: three parts, each with ESR (25 °C is the fourth line from the top at the right end) and rated ripple current over frequency;
# the ends of the ESR axes as printed
CURVES_947C = {(380.,1000.):(1.,2.),(480.,900.):(.9,1.9),(620.,800.):(.8,1.7)}


def cde_947c_curves(pdf,r):
    """({temperature: [(Hz, mohm)]}, {temperature: [(Hz, A)]}) of a part drawn on p. 7, read from the vector drawing."""
    page = page_of(pdf,'Typical Performance Curves')
    n = [(float(a),float(b)) for a,b in re.findall(r'(\d+) µF (\d+) V ESR vs Frequency and Temperature',flat(pages(pdf)[page-1]))].index((r['cap'],r['V']))
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    paths = [l for _,_,_,ls in figvec._paths(svg) for l in ls]
    out = []
    for left,(lo,hi),f0,temps in ((True,CURVES_947C[r['cap'],r['V']],100.,(85,65,45,25,0,-20,-40)),(False,(0.,120.),10.,(25,45,55,65,85))):
        grid = [l for l in paths if len(l)==2 and abs(l[0][1]-l[1][1])<.2 and 180<abs(l[0][0]-l[1][0])<300 and (min(l)[0]<200)==left]
        ys = sorted({round(l[0][1],1) for l in grid})
        groups,last = [[ys[0]]],ys[0]
        for y in ys[1:]:
            if y-last>1.5*(ys[1]-ys[0]):
                groups.append([])
            groups[-1].append(y)
            last = y
        if len(groups)!=3:
            raise ValueError(f'{len(groups)} plots in a column of p. {page}')
        top,bottom = groups[n][0],groups[n][-1]
        x0,x1 = [q for l in grid if round(l[0][1],1)==top for q in (min(l)[0],max(l)[0])][:2]
        lines = [l for l in paths if len(l)>100 and (max(l)[0]<310)==left and top-2<max(l)[1]<bottom+2]
        if len(lines)!=len(temps):
            raise ValueError(f'{len(lines)} curves')
        to = lambda l:[(f0*(1e5/f0)**((x-x0)/(x1-x0)),lo+(hi-lo)*(bottom-y)/(bottom-top)) for x,y in l if x0-.5<=x<=x1+.5 and top-1<=y<=bottom+1]
        out.append({t:to(l) for t,l in zip(temps,sorted(lines,key=lambda l:max(l)[1]))})
    return out


def cde(key,r,f):
    pdf,V = f.pdf,r['V']
    spec = 'Specifications'
    if r['pn']=='942C16P22K-F':
        raise ValueError('the row prints an ESL of 68 nH where its neighbours have about 29 nH, probably a misprint')
    f.basics(r,'')
    tol = {'BLC':'±5% standard','UNL':r'±10% \(K\) standard','945U':'±10% standard','944U':'±10% standard','947C':'±10% standard'}.get(key,r'±10 % \(K\) Standard')
    f.say('capacitance_tolerance_pct','standard tolerance','Capacitance Tolerance '+tol,spec,min=-r['tol'],max=r['tol'])
    lo,hi,say = {'944U':(-40,85,r'Operating Temperature Range -40 ºC to 85 ºC'),'945U':(-55,85,r'Operating Temperature Range with Ripple -55 ºC to 85 ºC'),
                 '947C':(-40,85,r'Operating Temperature Range -40 ºC to 85 ºC \(ambient\)'),'BLC':(-45,85,r'Operating Temperature Range -45 °C to 85 °C \(ambient\)')}.get(key,(-55,105,r'Operating Temperature Range –55 ºC to 105 ºC'))
    f.put('rated_V','DC'+(', up to 85 °C' if hi==105 else ''),max=V)
    if hi==105:
        f.say('category_V','50 % of the rated voltage at 105 °C, linear from 85 °C',r'\*Full rated voltage at 85 ºC - derated? linearly to 50% rated at 105 ºC',spec,'computed',max=.5*V)
        f.say('rated_temperature_C','highest temperature at the rated voltage',r'\*Full rated voltage at 85 ºC',spec,max=85)
    f.temperatures(say,spec,lo,hi,85)
    if r.get('ac'):
        f.put('rated_ac_V','60 Hz, rms',f"p. {r['page']} heading of the group; frequency: p. {page_of(pdf,r'Vac, 60 Hz')} Specifications",max=r['ac'])
    if key in ('944U','945U','947C','BLC'):
        f.say('rated_ac_V','rms','Maximum rms Voltage 230 Vac',spec,max=230)
    f.gap('dissipation_factor_fraction','the sheet gives no dissipation factor')
    if 'dv' in r:
        f.put('dv_dt_V_us','',max=r['dv'])
    else:
        f.gap('dv_dt_V_us','the sheet gives no dV/dt for this series')
    if 'ipk' in r:
        f.put('peak_current_A','',max=r['ipk'])
    if 'esl' in r:
        f.put('esl_nH','typical',typ=r['esl'])
    else:
        f.gap('esl_nH','the sheet gives no inductance for this series')
    if key in ('945U','UNL'):
        f.put('esr_100kHz_mohm','100 kHz'+(', typical' if key=='UNL' else '; '+NOT_SAID),typ=r['esr'])
    elif key in ('944U','947C','BLC'):
        if key=='947C':
            page_of(pdf,'10 ?kHz ESR from the ratings table')
        f.put('esr_10kHz_mohm','10 kHz, typical',typ=r['esr'])
        if key=='947C' and (r['cap'],r['V']) in CURVES_947C:
            esr,amps = cde_947c_curves(pdf,r)
            at = f"p. {page_of(pdf,'Typical Performance Curves')} \"{r['cap']:g} µF {r['V']:g} V"
            read = lambda c,x:exp(next(log(b)+(log(d)-log(b))*(log(x)-log(a))/(log(c_)-log(a)) for (a,b),(c_,d) in zip(c,c[1:]) if a<=x<=c_*1.001))
            f.put('esr_100kHz_mohm','100 kHz, 25 °C, typical',at+' ESR vs Frequency and Temperature"','digitized',typ=sig(esr[25][-1][1],3))
            for t in (25,85):
                f.C['esr_vs_frequency'+('' if t==25 else f'_{t}C')] = dict(x='frequency_Hz',y='esr_mohm',points=[[sig(a),sig(b,4)] for a,b in esr[t][::6]+esr[t][-1:]],cond=f'{t} °C, typical',src='sheet',loc=at+f' ESR vs Frequency and Temperature", line {t} °C',method='digitized',uncertainty='+-0.005 mohm (width of the line)')
            for t,c in amps.items():
                f.put(f'ripple_current_10kHz_{t}C_A',f'10 kHz, {t} °C, rms, still air, 5000 h life; flat to 100 kHz',at+' Rated Ripple Current"','digitized',max=sig(read(c,1e4),3))
        else:
            f.gap('esr_100kHz_mohm','the sheet gives the ESR at 10 kHz only, see esr_10kHz_mohm')
            if key!='BLC':
                f.note({'947C':'The sheet draws ESR and rated ripple current over frequency for 380 uF 1000 V, 480 uF 900 V and 620 uF 800 V only ({p}).','944U':'The sheet draws ESR and rated ripple current over frequency for 160 uF 800 V only ({p}).'}[key],'Typical Performance Curves')
    else:
        f.put('esr_mohm','typical; the sheet gives no frequency for it',typ=r['esr'])
        f.gap('esr_100kHz_mohm','the sheet gives no frequency for its typical ESR, see esr_mohm')
    if key in ('940C','942C','943C'):
        f.put('ripple_current_100kHz_70C_A','100 kHz, 70 °C, rms',max=r['irms'])
    elif key=='945U':
        f.put('ripple_current_10kHz_50C_A','10 kHz, 50 °C, rms',max=r['irms'])
    elif key=='UNL':
        for t in (25,50,75):
            f.put(f'ripple_current_100kHz_{t}C_A',f'100 kHz, {t} °C, rms',max=r[f'i{t}'])
    elif key=='947C':
        f.put('ripple_current_rise_40K_A','1 to 20 kHz, rms, for a rise of 40 K; the ambient temperature is not given',f"{f.row}; frequency: p. {page_of(pdf,'Rated Current is for temperature rise of .40 ºC at 1–20 kHz')} note 1",max=r['irms'])
        if not f.C:
            f.gap('ripple_current_A','the ratings table rates the current for a rise of 40 K, not at an ambient temperature, see ripple_current_rise_40K_A')
    else:
        for t,v in ((55,r['irms']),) if key=='944U' else ((25,r['i25']),(55,r['i55']),(75,r['i75'])):
            f.put(f'ripple_current_{t}C_A',f'{t} °C ambient, rms; the table gives no frequency',max=v)
        f.gap('ripple_current_A','the ratings table gives no frequency for the current, see '+('ripple_current_55C_A' if key=='944U' else 'ripple_current_25C_A, _55C_A and _75C_A'))
    if key in ('945U','UNL'):
        f.note('The sheet draws '+('ripple current, impedance and ESR' if key=='945U' else 'ripple current and ESR')+' over frequency for '+('945U131K901DCI' if key=='945U' else 'UNL6W30K-F')+' only ({p}).','Ripple Current Ratings vs Temperature and Frequency')
    if 'cc' in r:
        f.put('thermal_resistance_core_case_K_W','core to case',typ=r['cc'])
        f.put('thermal_resistance_case_ambient_K_W','case to ambient, still air',typ=r['ca'])
    test = {'944U':(5000,'rated voltage',r'Life Test 5000 h @ 85 ºC, rated voltage'),'947C':(5000,'rated voltage',r'Life Test 5000 h @ 85 ºC, rated voltage'),'BLC':(5000,'rated voltage',r'Life Test 5000 h @ 85 °C, rated voltage'),
            '945U':(2000,'1.25 x rated voltage',r'Life Test 2000 h @ 85 ºC, 125% rated voltage')}.get(key,(2000,'1.25 x rated voltage',r'Life Test 2,000 h(ours)? @ 85 ºC, 125% rated (DC )?voltage'))
    f.say('endurance_s',f'{test[0]} h, {test[1]} at 85 °C',test[2],spec,min=3600*test[0])
    if hi==105:
        f.note('Life expectancy ({p}): 60000 h at the rated DC voltage and 70 °C.',r'Life Expectancy 60,000 h @ (rated Vdc, 70 ºC|70 ºC, rated voltage)')
    if key in ('944U','BLC'):
        f.note('Below 10 kHz the sheet ({p}) gives ESR = table value - 31.83/(10 C) + 31.83/(f C), in mohm with f in kHz and C in uF.',r'ESR - 31.83/\(10C\) \+ 31.83/\(fC\)')
        f.note('The rise of the core must stay below 40 °C and the core below 95 °C ({p}).',r'maximum allowed temperature rise is 40 °C and the maximum allowed core temperature is 95 °C')
    if key in ('940C','942C','943C'):
        f.put('lead_diameter_mm','d',typ=r['d'])
        d2 = r.get('W',r['T'])
        f.note('Axial leads, at least 41 mm long ({p}).',r'\b41 (mm )?L 41')
        return dict(name=(f"axial oval {r['T']:g} x {d2:g} x {r['L']:g} mm" if 'W' in r else f"axial {r['T']:g} x {r['L']:g} mm"),body_mm=[r['L'],d2,r['T']],pins=dict(TWO),src='sheet',
                    loc=f"{f.row}, drawing p. 1: largest dimensions; pin numbers are those of this record")
    if key=='BLC':
        q = next(re.fullmatch(rf"{r['case']} (\d+) (\d+) ([\d.]+) ([\d.]+) ([\d.]+) 1.2",l) for _,l in lines(pdf) if re.fullmatch(rf"{r['case']} (\d+) (\d+) ([\d.]+) ([\d.]+) ([\d.]+) 1.2",l))
        W,H,L,p,p1 = map(float,q.groups())
        at = f"p. {page_of(pdf,'Case Code W H L p p1 d')} case table, code {r['case']}"
        f.put('lead_pitch_mm','p',at,min=p-.4,typ=p,max=p+.4)
        f.put('lead_row_pitch_mm','p1, between the two leads of one end',at,min=p1-.4,typ=p1,max=p1+.4)
        f.put('lead_diameter_mm','d',at,typ=1.2)
        return f.box(dict(L=L+1,T=W+1,H=H+1,Ln=L,Tn=W,Hn=H,pitch=p),at+', tolerance +-1 mm on the drawing p. 1, largest dimensions',4)
    if key=='UNL':
        f.say('lead_pitch_mm','between the two pairs of pins',r'12\.7','Dimensions',min=11.9,typ=12.7,max=13.5)
        f.note('Each terminal has two pins 5.1 mm apart; long pins of 7.6 mm (drawing p. 1).')
        return dict(name=f"radial can {r['T']:g} x {r['H']:g} mm, 12.7 mm pitch, 4 pins",body_mm=[r['T']+.8,r['T']+.8,r['H']+.5],pins=dict(FOUR),src='sheet',loc=f'{f.row}; tolerances and pins on the drawing p. 1: largest dimensions; pin numbers are those of this record')
    D,S,dd,dh = {'944U':(84.5,45.,.5,.5),'945U':(76.8,31.75,0,1.57)}.get(key) or (r['T'],r['S'],{85:1,90:1,116:2}[r['T']],2)
    f.put('terminal_spacing_mm','between the screw terminals','drawing p. 1' if key!='947C' else None,typ=S)
    kind = {'944U':'M8 studs','945U':'1/4-28 inserts'}.get(key) or {1:'M8 studs',2:'M5 inserts',3:'M6 inserts'}[int(r['fig'])]
    f.note({'944U':'Suffix M: M8 studs, 20 mm long, torque at most 8.5 Nm (p. 1).','945U':'Suffix without S: no mounting stud (p. 1).','947C':'Suffix S: with M12 mounting stud (p. 2).'}[key])
    return dict(name=f"screw terminal can {D:g} x {r['H']:g} mm, {kind} {S:g} mm apart",body_mm=[D+dd,D+dd,r['H']+dh],pins={'1':'one screw terminal, not polarised','2':'other screw terminal, not polarised'},src='sheet',
                loc=f"{f.row}, drawing p. 1: "+('largest diameter (tolerance +-1 or 2 mm, the larger taken for 116 mm)' if key=='947C' else 'largest diameter' if key=='944U' else 'the drawing gives this diameter as a minimum and no largest one,')+' and height without terminals; pin numbers are those of this record')


# ---- figures of |Z| over frequency --------------------------------------------------------------------------------------------------------
# {series: (words the page holds, what a drawn curve or mark is for)}
FIGURE = {**dict.fromkeys(('MKP10','MKP4','MKS4','FKP1','SNFP','SNMP','SMDPET','SMDPPS'),r'Impedance change with frequency'),**dict.fromkeys(('B3267L','B3262'),'Impedance Z versus frequency f')}
# Resonances read off those figures, MHz: {(series, pitch in mm or size code, uF): (frequency, how it is drawn)}. The frequency is the lowest point of
# the curve in the vector drawing; "mark" is a tick on the line that joins the lowest points of the two curves of the figure. Kept only
# where the curve agrees with its label: below the resonance it must mean the capacitance, above it the inductance 1/((2 pi f)^2 C), both
# within 15 %; for a mark both curves of its figure must.
RESONANCE = {('MKP4',7.5,.01):(20.0,'curve'),('MKP4',27.5,4.7):(.575,'curve'),('MKP10',22.5,1.):(1.36,'curve'),('MKP10',52.5,4.7):(.379,'mark'),
             ('FKP1',52.5,4.7):(.379,'curve'),('FKP1',27.5,.022):(8.84,'mark'),
             ('B3267L',None,1.):(1.52,'curve'),('B3267L',None,.1):(4.64,'curve'),('B3267L',None,.0068):(18.7,'curve'),('B3267L',None,.001):(52.1,'curve')}
# drawn, but the curve contradicts its label
REFUSED = {('FKP1',15.,.0001),('FKP1',15.,.0015),('FKP1',37.5,.1),('SMDPET','1812',.01),('SMDPET','6054',.22),('SMDPPS','1812',.01),('SMDPPS','2824',.47),
           ('SMDPPS','2824',.1),('SMDPPS','6054',.33),('SMDPPS','5040',.01),('B3262',None,.0022),('B3262',None,.033),('B3262',None,.22)}


def figure_esl(key,f,size,cap):
    """Resonance and inductance from the sheet's figure of |Z|, or a gap that says what the figure shows."""
    page = page_of(f.pdf,FIGURE[key])
    at = next((k for k in ((key,size,cap),(key,None,cap)) if k in RESONANCE or k in REFUSED),None)
    what = f'p. {page} "{"Impedance Z versus frequency f" if key[0]=="B" else "Impedance change with frequency"}"'
    kind = 'typical values' if key[0]=='B' else 'general guide'
    if at in RESONANCE:
        MHz,how = RESONANCE[at]
        drawn = f"{'curve' if how=='curve' else 'mark'} for {cap:g} uF"+(f', pin spacing {size:g} mm' if at[1] else '; the figure names no type and no pin spacing')
        f.put('srf_MHz',f'lowest |Z| of the {drawn}; {kind}, no rated voltage given',what,'digitized',typ=MHz)
        f.P['srf_MHz']['uncertainty'] = '+-3 % (width of the drawn line)'
        f.put('esl_nH',f'1/((2 pi f)^2 C) at the resonance of srf_MHz with the nominal {cap:g} uF; {kind}',what,'computed',typ=sig(1e3/((2*pi*MHz)**2*cap),2))
        f.P['esl_nH']['uncertainty'] = '+-15 % (agreement with the rising part of the curve)'
    elif at:
        f.gap('esl_nH',f'the figure of |Z| ({what}) holds this value, but its curves disagree with the capacitance on their labels or with the inductance above the resonance by more than 15 %, so none is taken')
    else:
        f.gap('esl_nH',f'the sheet prints no number, and its figure of |Z| ({what}) shows other capacitances'+(' or sizes' if key[0]!='B' else '')+', not this one')
    return f'its figure of |Z| (p. {page}) shows the ESR at the resonance only'


# ---- TDK ----------------------------------------------------------------------------------------------------------------------------------
TDK_LEADS = {'B32774D':(27.5,.8,2),'B32776E':(37.5,1.,2),'B32776G':(37.5,1.2,4),'B32778G':(52.5,1.2,4),'B32778T':(52.5,1.2,4),'B32674D':(27.5,.8,2),'B32676G':(37.5,1.2,4),'B32678G':(52.5,1.2,4),'B32678T':(52.5,1.2,4)}


def tdk_rows(key,pdf):
    found,lost,volts = [],[],None
    for n,l in lines(pdf):
        h = re.search(r'VR, ?(\d\d) °C = (\d+) V DC, Vop, ?(\d\d) °C = (\d+) V DC',l)
        if h:
            volts = {int(h[1]):float(h[2]),int(h[3]):float(h[4])}
        m = re.search(r'\b(B3[26]\d{3}[A-Z]\d{4})([+JK])000(\*?)',l)
        if not m or not l[0].isdigit():
            continue
        q = re.fullmatch(r'([\d.]+) ([\d.]+) x ([\d.]+) x ([\d.]+)( –| [\d.]+)? $',l[:m.start()])
        v = l[m.end():].split()
        if not q or len(v)!=6 or volts is None:
            lost.append(l)
            continue
        code = m[1][-3:]
        cap = int(code[:2])*10.**int(code[2])/1e6
        if abs(cap-float(q[1]))>.011*cap:
            lost.append(l+'   (part number and capacitance differ)')
            continue
        irms,esr,esl,d1,d10,_ = map(float,v)
        found.append(dict(pn=m[1]+('K' if m[2]=='+' else m[2])+'000',both=m[2]=='+',page=n,cap=float(q[1]),V=volts[70 if key=='B3277' else 85],v=volts,T=float(q[2]),H=float(q[3]),L=float(q[4]),row_pitch=None if not q[5] or '–' in q[5] else float(q[5]),
                          irms=irms,esr=esr,esl=esl,d1=d1,d10=d10,tol=10 if m[2]!='J' else 5,type=m[1][:7],dual=bool(m[3])))
    return found,lost


def tdk_dvdt(pdf):
    """{type without letter: {rated voltage: V/us}} of the page "dV/dt values"."""
    text = flat(pages(pdf)[page_of(pdf,r'dV/dt in V/µs')-1])
    out = {}
    for m in re.finditer(r'Type ((?:B\d{5} ?)+)VR \(V DC\) ([\d ]+?)dV/dt in V/µs ([\d ]+)',text):
        types,V,s = m[1].split(),m[2].split(),m[3].split()[:len(m[2].split())]
        if len(V)!=len(s):
            raise ValueError('dV/dt table')
        cut = next((i for i in range(1,len(V)) if float(V[i])<float(V[i-1])),len(V))
        for t,a,b in ((types[0],0,cut),(types[-1],cut if len(types)>1 else 0,len(V))):
            out[t] = {float(x):float(y) for x,y in zip(V[a:b],s[a:b])}
    return out


def tdk(key,r,f):
    pdf,V,new = f.pdf,r['V'],key=='B3277'
    f.basics(r,'1 kHz, 20 °C')
    f.put('capacitance_tolerance_pct','tolerance code '+r['pn'][-4],f"p. {r['page']} \"Composition of ordering code\"",min=-r['tol'],max=r['tol'])
    at = f"p. {r['page']} heading of the group"
    v70,v85 = r['v'][70],r['v'][85]
    f.put('rated_V',f'DC, continuous up to {70 if new else 85} °C',at,max=V)
    f.put('operating_85C_V' if new else 'operating_70C_V',f'DC, continuous at {85 if new else 70} °C',at,max=v85 if new else v70)
    k = 1.33 if new else 1.2
    f.say('category_V',f'DC at 105 °C, {k:g} % per °C below the 85 °C voltage',rf'For temperatures between {k:g}%/°C of Vop derating compared to Vop at 85 °C','Technical data','computed',max=v85*(1-.2*k))
    f.temperatures(r'Upper category temperature Tmax \+105 °C Lower category temperature Tmin –40 °C','Technical data',-40,105,70 if new else 85,'category temperature')
    f.put('ripple_current_10kHz_70C_A','10 kHz, 70 °C, rms, rise of at most 20 K',max=r['irms'])
    f.put('esr_10kHz_mohm','10 kHz, 70 °C, typical',typ=r['esr'])
    f.put('esl_nH','typical, at the resonance',typ=r['esl'])
    f.put('dissipation_factor_fraction','1 kHz; '+NOT_SAID,typ=r['d1']/1e3)
    f.put('dissipation_factor_10kHz_fraction','10 kHz; '+NOT_SAID,typ=r['d10']/1e3)
    curves = page_of(pdf,'ESR versus frequency f')
    f.gap('esr_100kHz_mohm',f'the table gives the ESR at 10 kHz only, see esr_10kHz_mohm; curves of ESR and impedance over frequency from p. {curves} on are not read into this record')
    dv = tdk_dvdt(pdf)[r['type'][:6]][V]
    f.say('dv_dt_V_us','',r'dV/dt in V/µs','dV/dt values',max=dv)
    f.put('peak_current_A','dV/dt x C',f'p. {page_of(pdf,"dV/dt in V/µs")} "dV/dt values"','computed',max=dv*r['cap'])
    f.note('Service life ({p}): '+('100000 h at the rated voltage and 70 °C.' if new else '200000 h at the rated voltage and 85 °C.'),r'Service life tSL 100 000 h at VR and 70 °C' if new else r'Service life tSL 200 000 h at VR, 85 °C')
    if r['both']:
        f.note('The same code with J in place of K is the +-5 % part.')
    if r['dual']:
        f.note('The sheet marks this part as subject to "Dual Use" export rules.')
    pitch,d,pins = (37.5,1.2,4) if r['type'] in ('B32776T','B32676T') and r['row_pitch'] else (37.5,1.,2) if r['type'] in ('B32776T','B32676T') else TDK_LEADS[r['type']]
    page_of(pdf,rf"{pins}-pin {pitch:g} {d:.1f} {r['type']}")
    if pitch==52.5 and r['row_pitch'] is None and 'lead spacing 52.5 mm, P1 = 20.3 mm' in flat(pages(pdf)[r['page']-1]):
        r['row_pitch'],where = 20.3,f"p. {r['page']} heading of the table"
    else:
        where = None
    if (pins==4)!=bool(r['row_pitch']):
        raise ValueError(f"{pins} leads, but P1 is {r['row_pitch']}")
    leads = f'p. {page_of(pdf,"Number of wires Lead spacing")} "Dimensional drawings"'
    f.put('lead_pitch_mm','e',leads,min=pitch-.4,typ=pitch,max=pitch+.4)
    f.put('lead_diameter_mm','d1',leads,min=d-.05,typ=d,max=d+.05)
    if r['row_pitch']:
        f.put('lead_row_pitch_mm','P1, between the two leads of one end',where,typ=r['row_pitch'])
    r['pitch'] = pitch
    return f.box(r,f"{f.row}: largest dimensions; leads {leads}",pins)


def tdk_small_rows(key,pdf):
    """B3267*L and B3262*: the voltages stand once before the first row of a group."""
    found,lost,volts = [],[],None
    for n,l in lines(pdf):
        m = re.search(r'\b(B32[56]\d\d[A-Z]\d{4})([+K])\*\*\*',l)
        if not m:
            volts = None if 'Ordering codes' in l else volts
            continue
        v = l[:m.start()].replace('×',' ').split()
        if len(v)==6:
            volts = tuple(map(float,v[:2]))
            v = v[2:]
        if len(v)!=4 or volts is None:
            lost.append(l)
            continue
        ac,V = volts if key=='B3267L' else volts[::-1]
        cap,T,H,L = map(float,v)
        code = m[1][-3:]
        if abs(int(code[:2])*10.**int(code[2])/1e3-cap)>.011*cap or ac>=V:
            lost.append(l+'   (part number and row differ)')
            continue
        found.append(dict(pn=m[1]+'K000',both=m[2]=='+',page=n,cap=cap/1e3,V=V,ac=ac,T=T,H=H,L=L,tol=10,type=m[1][:6],pitch={'B32671':10.,'B32672':15.,'B32620':7.5,'B32621':10.}[m[1][:6]]))
    return found,lost


def tdk_l_dvdt(pdf,r):
    """dV/dt of a B3267*L part: the sparse table is read by the position of its columns; the AC voltages over them span several columns, so
    the columns are matched in order with the voltage pairs of the ratings tables."""
    pairs = sorted({(x['V'],x['ac']) for x in tdk_small_rows('B3267L',pdf)[0] if x['type']==r['type']})
    for p in pages(pdf):
        if 'dV/dt values' not in p or not re.search(r'Type +'+r['type']+'L',p):
            continue
        ls = p.splitlines()
        i = next(i for i,l in enumerate(ls) if l.lstrip().startswith('VR (V DC)'))
        mid = lambda l,skip=0:[((m.start()+m.end())/2,float(m[0])) for m in re.finditer(r'(?<![\d.])\d[\d.]*',l) if m.start()>=skip]
        cols = mid(ls[i],ls[i].index(')'))
        if [v for _,v in cols]!=[v for v,_ in pairs]:
            raise ValueError(f'columns {[v for _,v in cols]} of the dV/dt table differ from the ratings {pairs}')
        for l in ls[i+1:]:
            got = mid(l)
            if not got or got[0][1]!=round(r['cap']*1e3,4):
                continue
            for x,v in got[1:]:
                near = min(range(len(cols)),key=lambda c:abs(cols[c][0]-x))
                if pairs[near]==(r['V'],r['ac']):
                    if abs(cols[near][0]-x)>4:
                        raise ValueError(f'dV/dt column {x} is not under {cols[near]}')
                    return v
    raise ValueError('no dV/dt for this value')


def tdk_s_dvdt(pdf,r):
    page = pages(pdf)[page_of(pdf,'dV/dt in V/[μµ]s')-1].split('dV/dt in V/',1)[1].split('k0 values')[0]
    for l in page.splitlines():
        m = re.match(r'(\d \d{3}|\d{3}) +(\d{2,3}) {2,}(\d \d{3}|\d{3})(?: {2,}(\d \d{3}|\d{3}))?',l.strip())
        if m and float(m[1].replace(' ',''))==r['V'] and float(m[2])==r['ac']:
            return float(m[3 if r['pitch']==7.5 else 4].replace(' ',''))
    raise ValueError('no dV/dt for this voltage')


def tdk_small(key,r,f):
    pdf,V,C,snub = f.pdf,r['V'],r['cap'],key=='B3267L'
    f.basics(r,'20 °C')
    f.put('capacitance_tolerance_pct','tolerance code K',f"p. {r['page']} \"Composition of ordering code\"",min=-10,max=10)
    f.put('rated_V','DC, up to 85 °C',max=V)
    f.put('rated_ac_V','AC, rms, up to 1 kHz and 85 °C',max=r['ac'])
    top = 110 if snub else 100
    page_of(pdf,rf'85 ?< ?Top ?≤ ?{top} VC = VR .{{1,4}}\(165 ?.? ?Top\)/80')
    f.say('category_V',f'DC at {top} °C, rated voltage x (165 - T)/80',rf'85 ?< ?Top ?≤ ?{top} VC = VR','Technical data','computed',max=V*(165-top)/80)
    f.say('temperature_min_C','lower category temperature',r'Lower category temperature Tmin .{0,2}55 °C','Technical data',min=-55)
    f.say('temperature_max_C','upper category temperature, at a reduced voltage above 85 °C',rf'Upper category temperature Tmax \+{top} °C','Technical data',max=top)
    f.say('rated_temperature_C','highest temperature at the rated voltage',r'Rated temperature TR \+85 °C','Technical data',max=85)
    f.note(f'For short periods (1000 h in all) the part may run up to {125 if snub else top} °C ({{p}}).',rf"Max. operating temperature Top,max \+{125 if snub else 105} °C") if snub else None
    if snub:
        d100 = 2e-3 if C<=.027 else 3e-3 if C<=.1 else None
        say = r'1 kHz 0\.8 0\.8 0\.8 0\.8 .{0,40}10 kHz 1\.0 1\.0 1\.0'
        page_of(pdf,r'100 kHz 2\.0 3\.0')
        rows = (('dissipation_factor_fraction','1 kHz',.8e-3),('dissipation_factor_10kHz_fraction','10 kHz',1e-3),('dissipation_factor_100kHz_fraction','100 kHz',d100))
        dv = tdk_l_dvdt(pdf,r)
        d = {10.:.6,15.:.8}[r['pitch']]
    else:
        d100 = 4e-3 if C<=.1 else None
        say = r'1 kHz .{1,3} 1\.0 10 kHz .{1,3} 1\.5 100 kHz 4\.0'
        rows = (('dissipation_factor_100kHz_fraction','100 kHz',4e-3),) if d100 else (('dissipation_factor_fraction','1 kHz',1e-3),('dissipation_factor_10kHz_fraction','10 kHz',1.5e-3))
        dv = tdk_s_dvdt(pdf,r)
        d = .5 if r['pitch']==7.5 or r['T']==4 else .6
    for k,at,v in rows:
        if v:
            f.say(k,at+', 20 °C, upper limit',say,'Dissipation factor',max=v)
    seen = figure_esl(key,f,r['pitch'],r['cap'])
    if not snub and d100:
        f.gap('dissipation_factor_fraction','up to 0.1 uF the sheet gives the limit at 100 kHz only, see dissipation_factor_100kHz_fraction')
    if d100:
        f.say('esr_100kHz_mohm','100 kHz, 20 °C; tan delta limit / (2 pi f C)',say,'Dissipation factor','computed',max=d100/(2*pi*1e5*C*1e-6)*1e3)
    else:
        f.gap('esr_100kHz_mohm',f'the sheet gives no ESR and, for this capacitance, no dissipation factor at 100 kHz; {seen}')
    f.say('dv_dt_V_us','isolated pulses' if snub else '',r'dV/dt in V/[µμ]s','dV/dt values',max=dv)
    f.gap('ripple_current_A',f"the sheet gives the permissible current only as curves over frequency (p. {page_of(pdf,'Permissible current IRMS versus frequency')})" if snub else f"the sheet gives only curves of the permissible AC voltage over frequency (p. {page_of(pdf,'Permissible AC voltage VRMS versus frequency')})")
    f.note('Service life ({p}): 200000 h at the rated voltage and 85 °C.',r'Service life tSL 200 000 h at 1.0 .{1,3}VR, 85 °C')
    f.note('Suffix K000: +-10 %, untaped, 6 mm leads; other suffixes are other packings.')
    leads = 'p. 2 "Dimensional drawing"'
    f.put('lead_pitch_mm','lead spacing',leads,min=r['pitch']-.4,typ=r['pitch'],max=r['pitch']+.4)
    f.put('lead_diameter_mm','d1',leads,min=d-.05,typ=d,max=d+.05)
    return f.box(r,f'{f.row}: largest dimensions; leads {leads}')


# ---- Vishay -------------------------------------------------------------------------------------------------------------------------------
def mkp_rows(key,pdf):
    found,lost,volts,ends = [],[],None,{}
    for n,l in lines(pdf):
        h = re.search(r'UOPDC AT 70 °C = (\d+) V, UOPDC AT 105 °C = (\d+) V',l)
        volts = (float(h[1]),float(h[2])) if h else volts
        m = re.search(r'MKP1848C(\d)(\d\d)(\d\d)([JK])([KPY])([245*])$',l)
        if not m:
            continue
        q = re.fullmatch(rf'(?:\d+ )?([\d.]+) (\(\d\) )?({N}) ({N}) ({N}) (27\.5|37\.5|52\.5) (-|10\.2 / 20\.3|10\.2|20\.3) (\d+) (\d+) (\S+) (\S+) (\S+) (\S+) (\S+) (\S+)',l[:m.start()].strip())
        if not q or volts is None:
            if len(l.split())>7:
                lost.append(l)
            continue
        if q[2]:
            print(f'{key}: skipped, several cells in parallel with limits for one cell: {m[0]}')
            continue
        V = {50:500.,60:600.,80:800.,90:900.,10:1000.,12:1200.}[int(m[3])]
        cap = float(q[1])
        if abs(int(m[2])*10.**int(m[1])/1e6-cap)>.011*cap:
            lost.append(l+'   (part number and capacitance differ)')
            continue
        a = [None if x=='-' else float(x) for x in q.groups()[9:15]]
        i = 1 if a[1] is not None else 0
        P2 = None if i==0 else 10.2 if q[7].startswith('10.2') else 20.3
        pin = m[6] if m[6]!='*' else '4' if P2==10.2 else '5'
        found.append(dict(pn=m[0][:-1]+pin,page=n,name=m[0],cap=cap,V=V,v=volts,T=float(q[3]),H=float(q[4]),L=float(q[5]),pitch=float(q[6]),row_pitch=P2,dv=float(q[8]),ipk=float(q[9]),irms=a[i],esr=a[2+i],df=a[4+i],tol=TOL[m[4]]))
    return found,lost


def mkp1848c(key,r,f):
    pdf,V = f.pdf,r['V']
    f.basics(r,'')
    f.say('capacitance_tolerance_pct','tolerance code '+r['pn'][-3],r'±10 %|± 10 %','Composition of Catalog Number',min=-r['tol'],max=r['tol'])
    volt = {500:(600,350),600:(720,420),800:(960,560),900:(1100,650),1000:(1200,700),1200:(1440,850)}[V]
    if r['v']!=volt:
        raise ValueError(f"operating voltages {r['v']} over the group, {volt} on p. 1")
    f.say('rated_V','DC, up to 85 °C','UNDC at 85 °C 500 V 600 V 800 V 900 V 1000 V 1200 V','DC Voltage Ratings',max=V)
    f.say('operating_70C_V','DC at 70 °C','UOPDC at 70 °C 600 V 720 V 960 V 1100 V 1200 V 1440 V','DC Voltage Ratings',max=volt[0])
    f.say('category_V','DC at 105 °C','UOPDC at 105 °C 350 V 420 V 560 V 650 V 700 V 850 V','DC Voltage Ratings',max=volt[1])
    f.say('temperature_min_C','climatic class 55/105/56','Climatic testing class 55/105/56','Quick Reference Data',min=-55)
    f.say('temperature_max_C','case, at a reduced voltage above 85 °C',r'Maximum permissible case temperature 105 °C, observing voltage derating','Quick Reference Data',max=105)
    f.say('rated_temperature_C','highest temperature at the rated voltage','Rated temperature 85 °C','Quick Reference Data',max=85)
    f.put('dv_dt_V_us','',max=r['dv'])
    f.put('peak_current_A','',max=r['ipk'])
    page_of(pdf,r'Maximum RMS current at 10 kHz, \+85 °C, Δt = \+15 °C')
    f.put('ripple_current_10kHz_85C_A','10 kHz, 85 °C, rms, rise of 15 K',max=r['irms'])
    page_of(pdf,r'typical values at f = 10 kHz to 100 kHz for P = 27.5 mm, at f = 10 kHz to 70 kHz for P = 37.5 mm, at f = 10 kHz to 50 kHz for P = 52.5 mm')
    top = {27.5:100,37.5:70,52.5:50}[r['pitch']]
    f.put('esr_10kHz_mohm',f'typical, 10 kHz to {top} kHz',typ=r['esr'])
    if top==100:
        f.put('esr_100kHz_mohm','typical, 10 kHz to 100 kHz',typ=r['esr'])
    else:
        f.gap('esr_100kHz_mohm',f'the sheet gives the ESR from 10 to {top} kHz for this pitch, see esr_10kHz_mohm')
    f.put('dissipation_factor_fraction','10 kHz, maximum',max=r['df']*1e-4)
    f.say('esl_nH','less than 1 nH per mm of lead spacing',r'Self inductance \(LS\) < 1 nH per mm of lead spacing','Quick Reference Data','computed',max=r['pitch'])
    f.note('Useful life ({p}): more than 100000 h at the rated voltage and 70 °C.',r'Useful life time: > 100 000 h at UNDC and 70 °C')
    f.note('The peak-to-peak ripple voltage must stay below 0.2 x rated voltage ({p}).','Maximum applicable peak to peak ripple voltage 0.2 x UNDC')
    tol = .4 if r['pitch']==27.5 else .5
    f.put('lead_pitch_mm','P1',min=r['pitch']-tol,typ=r['pitch'],max=r['pitch']+tol)
    if r['row_pitch']:
        f.put('lead_row_pitch_mm','P2, between the two leads of one end',min=r['row_pitch']-.5,typ=r['row_pitch'],max=r['row_pitch']+.5)
    return f.box(r,f'{f.row}: standard dimensions, no tolerance given',4 if r['row_pitch'] else 2)


# ---- WIMA ---------------------------------------------------------------------------------------------------------------------------------
# prefix of the part number, tan delta table (x 1e-4: 1, 10, 100 kHz for C <= 0.1 uF; 0.1 to 1 uF; above), highest temperature, derating % per K, voltages of the pulse table
WIMA = {'MKP10':('MKP1',((6,6,15),(6,6),(6,)),105,1.35,(100,250,400,630,850,1000,1600,2000,2500,3000)),
        'MKP4':('MKP4',((6,8,25),(6,8),(6,)),105,1.35,(100,250,400,630,1000,1250)),
        'MKS4':('MKS4',((80,150,300),(80,150),(100,)),125,1.25,(63,100,250,400,630,1000,1500,2000)),
        'FKP1':('FKP1',((5,6,10),(5,6),(5,)),105,1.35,(400,630,1000,1250,1600,2000,4000,6000)),
        'SNFP':('SNFP',((5,6,10),(5,6),(5,)),105,1.35,(630,1000,1250,1600,2000,3000,4000)),
        'SNMP':('SNMP',((6,6,15),(6,6),(6,)),105,1.35,(700,850,1000,1250,1700,2000,2500,3000))}
PITCH = {'02':7.5,'03':10.,'04':15.,'05':22.5,'06':27.5,'07':37.5,'09':52.5}


def wima_rows(key,pdf):
    pre = WIMA[key][0]
    found,lost,heads = [],[],[]
    snub = key in ('SNFP','SNMP')
    for n,p in enumerate(pages(pdf),1):
        for raw in p.splitlines():
            raw = raw.expandtabs(8)
            l = flat(raw).strip()
            h = re.findall(r'([\d ]*\d) VDC/ ?(\d+) VAC',l)
            if h:
                heads = [(float(a.replace(' ','')),float(b)) for a,b in h]
            for m in re.finditer(rf'{pre}([A-Z][0-9A-Z])(\d)(\d\d)(\d\d)([A-Z])(00)?[ _]*_',l):
                before = l[:m.start()].strip().split()
                need = 3 if snub else 4
                try:
                    d = [float(x.strip('*')) for x in before[-need:]]
                except ValueError:
                    d = []
                # the capacitance code: exponent, two digits; the pitch or length code follows
                cap = int(m[3])/10*10.**(int(m[2])+2)/1e6
                if len(d)!=need or not heads or not snub and PITCH.get(m[4])!=d[3]:
                    lost.append(l)
                    continue
                r = dict(pn=f'{pre}{m[1]}{m[2]}{m[3]}{m[4]}{m[5]}'+(('D4' if d[3]==52.5 else '00') if not snub else 'D2' if m[4]=='06' else 'D4')+'KSSD',vcode=m[1],page=n,cap=cap,T=d[0],H=d[1],L=d[2],pitch={'06':27.5,'07':37.5,'08':48.5}[m[4]] if snub else d[3],tol=10,heads=list(heads),at=raw.index(m[0][:12]),name=m[0].split('_')[0].strip())
                found.append(r)
    # the letter of the voltage: the headings of a table and the letters under them stand in the same order
    for r in found:
        letters = {}
        for o in found:
            if o['heads']==r['heads']:
                letters.setdefault(o['vcode'],[]).append(o['at'])
        order = sorted(letters,key=lambda c:median(letters[c]))
        r['V'],r['ac'] = r['heads'][order.index(r['vcode'])] if len(order)==len(r['heads']) else (0.,0.)
    codes = {}
    for r in found:
        codes.setdefault((r['V'],r['ac']),set()).add(r['vcode'])
    keep = []
    for r in found:
        if sum(o['pn']==r['pn'] for o in found)>1:
            lost.append(f"{r['pn']} (two rows with this part number)")
        elif r['V'] and len(codes[r['V'],r['ac']])==1:
            keep.append(r)
        else:
            lost.append(f"{r['pn']} (voltage code {r['vcode']} under {r['heads']})")
    return keep,lost


def wima_dvdt(key,pdf,r):
    volts,C = WIMA[key][4] if key in WIMA else (63,100,250,400,630,1000),r['cap']
    for n,l in lines(pdf):
        if n>1:
            break
        for m in re.finditer(r'(?<![\d.])(\d[\d.]*) ?\.\.\. ?(\d[\d.]*)((?: (?:\d[\d.]*|–)){%d})$'%len(volts),l):
            lo,hi = [float(x)*(1e-6 if float(m[1])>=100 else 1) for x in (m[1],m[2])]
            if lo-1e-12<=C<=hi+1e-12:
                v = dict(zip(volts,m[3].split()))[r['V']]
                if v=='–':
                    raise ValueError('no dV/dt for this voltage')
                return float(v)
    raise ValueError(f'{C:g} uF is between the ranges of the pulse table')


def insulation(f,V,C,rows,say):
    """Limit of a table by rated voltage: up to 0.33 uF in Mohm, above in Mohm x uF."""
    _,test,ohm,sec = [q for q in rows if q[0]<=V][-1]
    small = C<=.33+1e-9
    f.say('insulation_resistance_Mohm',f'{test} V, 1 min, 20 °C'+('' if small else f'; {sec:g} Mohm x uF / C'),say,'Insulation resistance',None if small else 'computed',min=ohm if small else sec/C)


def wima(key,r,f):
    pdf,V,C = f.pdf,r['V'],r['cap']
    pre,tan,hi,k,_ = WIMA[key]
    f.basics(r,'')
    f.say('capacitance_tolerance_pct','tolerance code K',r'10 % ?= ?K','Part number completion',min=-10,max=10)
    f.put('rated_V','DC, up to 85 °C',f"p. {r['page']} heading of the group",max=V)
    hertz = {'MKP4':'up to 400 Hz','MKS4':'50 Hz'}.get(key,'up to 1000 Hz')
    page_of(pdf,r'AC voltages?: f .{1,3}'+hertz.split('to ')[-1]+r'; 1\.4 x U ?rms \+ UDC .{1,3} ?U ?r')
    f.put('rated_ac_V',f'AC, rms, {hertz}, up to 75 °C; with DC 1.4 x Urms + UDC must stay within the rated voltage',f"p. {r['page']} heading of the group and its footnote",max=r['ac'])
    f.say('category_V',f'DC at {hi} °C, {k:g} % per K above 85 °C',rf'{k:g} % per K','Voltage derating','computed',max=V*(1-(hi-85)*k/100))
    f.temperatures(rf'–55° C to \+{hi}° C','Operating temperature range',-55,hi,85)
    if key=='MKS4':
        f.note('Up to 125 °C for at most 1000 h in all; category 55/100/56 ({p}).',r'\+125° C')
    d = tan[0] if C<=.1+1e-9 else tan[1] if C<=1+1e-9 else tan[2]
    for a,v in zip((1,10,100),d):
        e = 3 if key=='MKS4' else 4
        page_of(pdf,rf'(?<!\d){a} kHz (?:(?!kHz).){{0,60}}?(?<!\d){v/10 if e==3 else v:g} x ?10 ?.{e}')
        f.say({1:'dissipation_factor_fraction',10:'dissipation_factor_10kHz_fraction',100:'dissipation_factor_100kHz_fraction'}[a],f'{a} kHz, 20 °C, upper limit',r'Dissipation factors at',"Dissipation factors",max=v*1e-4)
    seen = figure_esl(key,f,r['code'] if key[:3]=='SMD' else r['pitch'],r['cap'])
    if len(d)==3:
        f.say('esr_100kHz_mohm','100 kHz, 20 °C; tan delta limit / (2 pi f C)',r'Dissipation factors at','Dissipation factors','computed',max=d[2]*1e-4/(2*pi*1e5*C*1e-6)*1e3)
    else:
        f.gap('esr_100kHz_mohm',f'the sheet gives no ESR and, for this capacitance, no dissipation factor at 100 kHz; {seen}')
    if key=='MKS4' and .1-1e-9<=C<=.68+1e-9:
        f.gap('dv_dt_V_us','the pulse table of the sheet lists its ranges 0.33 to 0.68 uF and 0.1 to 0.22 uF in exchanged order, so the values of these two are in doubt')
    else:
        f.say('dv_dt_V_us','ambient below 40 °C' if key!='MKS4' else '',r'pulse rise time','Maximum pulse rise time',max=wima_dvdt(key,pdf,r))
    if key=='FKP1':
        f.say('insulation_resistance_Mohm','100 V, 1 min, 20 °C'+('' if C<=.1+1e-9 else '; 30000 Mohm x uF / C'),r'C .{1,3}0\.1 .{0,2}F: .{0,3}1 x 10 ?5 MΩ .{0,120}?C .{1,3}0\.1 .{0,2}F: .{0,3}30 ?000 sec','Insulation resistance',None if C<=.1+1e-9 else 'computed',min=1e5 if C<=.1+1e-9 else 3e4/C)
    elif key=='MKS4':
        insulation(f,V,C,((63,50,1e4,3e3),(100,100,1.5e4,5e3),(250,100,3e4,1e4)),r'63 VDC 50 V . 1 x 10 ?4 MΩ . 3 000 sec .{0,60}?100 VDC 100 V . 1\.5 x 10 ?4 MΩ . 5000 sec .{0,90}?250 VDC 100 V . 3 x 10 ?4 MΩ . 10 000 sec')
    else:
        f.say('insulation_resistance_Mohm','100 V, 1 min, 20 °C'+('' if C<=.33 else '; 30000 Mohm x uF / C'),r'C .{1,3}0\.33 .{0,2}F: .{0,3}30 ?000 sec','Insulation resistance',None if C<=.33 else 'computed',min=1e5 if C<=.33 else 3e4/C)
    amps = [n for n,p in enumerate(pages(pdf),1) if 'Permissible AC current' in flat(p)]
    volt = [n for n,p in enumerate(pages(pdf),1) if 'Permissible AC voltage' in flat(p)]
    f.gap('ripple_current_A',f'the sheet gives the permissible AC current only as curves over frequency (p. {amps[0]})' if amps else f'the sheet gives only curves of the permissible AC voltage over frequency (p. {volt[0]})')
    f.note('Operational life ({p}): more than 300000 h.',r'Operational life .{0,3}300 000 hours')
    f.note(f"Suffix {r['pn'][-6:]}: {4 if 'D4' in r['pn'][-6:] else 2} pins, +-10 %, bulk, 6 mm leads.")
    if key in ('SNFP','SNMP'):
        if r['pn'][-6:-4]=='D2':
            f.say('lead_pitch_mm','PCM, pin spacing',r'27\.5 +0\.8 +38\.5 +1\.2','Versions, 2-pin',typ=27.5)
            f.say('lead_diameter_mm','d',r'27\.5 +0\.8 +38\.5 +1\.2','Versions, 2-pin',typ=.8)
            return f.box(r,f.row)
        want = [r['T'],r['H'],r['L'],r['pitch']]
        page,q = next((n,v) for n,l in lines(pdf) for t in [l.split()] if len(t)>=6 and all(re.fullmatch(r'\d+(\.\d+)?',x) for x in t[:6]) for v in [list(map(float,t[:6]))] if v[:4]==want)
        at = f'p. {page} "Versions, 4-pin"'
        f.put('lead_pitch_mm','PCM, pin spacing',at,min=q[3]-.4,typ=q[3],max=q[3]+.4)
        f.put('lead_row_pitch_mm','b, between the two pins of one end',at,min=q[4]-.4,typ=q[4],max=q[4]+.4)
        f.put('lead_diameter_mm','d',at,typ=q[5])
        return f.box(r,f'{f.row}; pins {at}',4)
    f.put('lead_pitch_mm','PCM, pin spacing',typ=r['pitch'])
    if r['pitch']==52.5:
        page,q = next((n,q) for n,l in lines(pdf) if (q := re.search(rf"(?<![\d.]){r['T']:g} 52\.5 ([\d.]+) (1\.2) 0\.8$",l)))
        at = f'p. {page} "4-pin version"'
        f.put('lead_row_pitch_mm','b, between the two pins of one end',at,typ=float(q[1]))
        f.put('lead_diameter_mm','d',at,typ=float(q[2]))
        f.note('The sheet offers the 52.5 mm pitch with four pins only ({p}).',r'1\.0 37\.5')
        return f.box(r,f'{f.row}; pins {at}',4)
    d,say = (.8,r'0\.8 15 ?- ?27\.5') if 15<=r['pitch']<=27.5 else (1.,r'1\.0 37\.5') if r['pitch']==37.5 else (.6,r'0\.6 7\.5 ?- ?10') if key=='MKP10' else (.6,r'0\.6 10') if r['pitch']==10 else (.5,r'0\.5 7\.5 .{0,2}3') if r['T']<=3 else (.6,r'0\.6 7\.5') if r['T']>=4 else (None,None)
    if d:
        f.say('lead_diameter_mm','d',say,'2-pin version',typ=d)
    return f.box(r,f.row)


# ---- film chips ---------------------------------------------------------------------------------------------------------------------------
CHIP = {'1':'one end, not polarised','2':'other end, not polarised'}


def chip_rows(key,pdf):
    """WIMA SMD-PET and SMD-PPS: size code, height, part number for each voltage; the capacitance is decoded from the part number and
    compared with the first column of its line, or of the line it continues."""
    pre = {'SMDPET':'SMDT','SMDPPS':'SMDI'}[key]
    codes = {m[2]:float(m[1]) for n,l in lines(pdf) for m in re.finditer(r'(\d+) VDC ?= ?([A-Z]\d)',l)}
    found,lost,heads,left = [],[],[],None
    for n,l in lines(pdf):
        h = re.findall(r'(\d+) VDC/ ?(\d+) VAC',l)
        heads = {float(a):float(b) for a,b in h} if h else heads
        c = re.match(r'([\d.]+) (?:µF|μF|\S?F|„)(?= )',l)
        left = float(c[1]) if c else left
        for m in re.finditer(rf'(?:(\d{{4}}) ([\d.]+)\*? )?{pre}([A-Z]\d)(\d)(\d{{3}})([A-Z]{{2}})00_',l):
            cap = int(m[5])*10.**int(m[4])/1e6
            if not m[1] or codes.get(m[3]) not in heads or left is None or abs(cap-left)>1e-6:
                lost.append(m[0]+' in '+l)
                continue
            V = codes[m[3]]
            found.append(dict(pn=f'{pre}{m[3]}{m[4]}{m[5]}{m[6]}00KS00',name=f'{pre}{m[3]}{m[4]}{m[5]}{m[6]}00',page=n,cap=cap,V=V,ac=heads[V],code=m[1],h=float(m[2]),L=float(m[1])+float(m[2]),tol=10))
    return found,lost


def chip(key,r,f):
    pdf,V,C,pps = f.pdf,r['V'],r['cap'],key=='SMDPPS'
    f.basics(r,'')
    f.say('capacitance_tolerance_pct','tolerance code K',r'10 % ?= ?K','Part number completion',min=-10,max=10)
    head = f"p. {r['page']} heading of the group"
    tr,hi = (100,140) if pps else (85,125)
    f.put('rated_V',f'DC, up to {tr} °C',head,max=V)
    f.put('rated_ac_V',('AC, rms, up to 400 Hz and 100 °C' if pps else 'AC, rms, 50 Hz, up to 75 °C')+'; with DC 1.4 x Urms + UDC must stay within the rated voltage',head+' and its footnote',max=r['ac'])
    page_of(pdf,(r'AC voltages: f .{1,3}400 Hz' if pps else 'AC voltage: f = 50 Hz')+r'; 1\.4 x U ?rms \+ UDC .{1,3} ?U ?r')
    if pps:
        f.say('category_V','DC at 140 °C, 1 % per K from 100 °C and 2 % per K from 125 °C',r'derating factor of 1% per K must be','Voltage derating','computed',max=V*(1-.25-.30))
    else:
        f.say('category_V','DC at 125 °C, 1.25 % per K above 85 °C',r'1\.25 % per K','Voltage derating','computed',max=.5*V)
        f.note('Up to 125 °C for at most 1000 h in all ({p}).',r'125° C permitted for 1000 hours')
    f.temperatures(rf'–55° C to \+{hi}° C','Operating temperature range',-55,hi,tr)
    d = ((15,25,50),(20,25),(20,)) if pps else ((8,15,30),(8,15),(10,))
    d = d[0] if C<=.1+1e-9 else d[1] if C<=1+1e-9 else d[2]
    e = 1e-4 if pps else 1e-3
    for a,v in zip((1,10,100),d):
        page_of(pdf,rf'(?<!\d){a} kHz (?:(?!kHz).){{0,60}}?(?<!\d){v} x ?10 ?.{4 if pps else 3}')
        f.say({1:'dissipation_factor_fraction',10:'dissipation_factor_10kHz_fraction',100:'dissipation_factor_100kHz_fraction'}[a],f'{a} kHz, 20 °C, upper limit',r'Dissipation factors at','Dissipation factors',max=v*e)
    seen = figure_esl(key,f,r['code'] if key[:3]=='SMD' else r['pitch'],r['cap'])
    if len(d)==3:
        f.say('esr_100kHz_mohm','100 kHz, 20 °C; tan delta limit / (2 pi f C)',r'Dissipation factors at','Dissipation factors','computed',max=d[2]*e/(2*pi*1e5*C*1e-6)*1e3)
    else:
        f.gap('esr_100kHz_mohm',f'the sheet gives no ESR and, for this capacitance, no dissipation factor at 100 kHz; {seen}')
    f.say('dv_dt_V_us','',r'pulse rise time','Maximum pulse rise time',max=wima_dvdt(key,pdf,r))
    if pps:
        insulation(f,V,C,((63,50,1e4,3e3),(100,100,1e4,3e3),(250,100,3e4,6e3)),r'63 VDC 50 V .{0,60}?. 1 x 10 ?4 MΩ . 3000 sec .{0,30}?100 VDC 100 V .{0,60}?250 VDC 100 V . 3 x 10 ?4 MΩ . 6000 sec')
    else:
        insulation(f,V,C,((63,50,3.75e3,1250),(100,100,3.75e3,1250),(250,100,1e4,3e3)),r'63 VDC 50 V .{0,30}?3\.75 x 10 ?3 MΩ . 1250 sec .{0,30}?100 VDC 100 V .{0,90}?250 VDC 100 V . 1 x 10 ?4 MΩ . 3000 sec')
    f.gap('ripple_current_A',f"the sheet gives only curves of the permissible AC voltage over frequency (p. {page_of(pdf,'Permissible AC voltage')})")
    f.note('Operational life ({p}): more than 300000 h.',r'Operational life .{0,3}300 000 hours')
    f.note('Suffix KS00: +-10 %, bulk. The box ends in tinned plates.')
    q = [(n,list(map(float,l.split()[1:]))) for n,l in lines(pdf) if re.fullmatch(rf"{r['code']}( [\d.]+){{6}}",l)]
    page,(L,W,_,a,b,c) = q[-1]
    at = f'p. {page} "Solder pad recommendation"'
    x = sig((a+c)/2)
    f.put('body_thickness_mm','H',min=r['h']-.3,typ=r['h'],max=r['h']+.3)
    r['L'] = L
    return dict(name=f"{r['code']} ({L:g} x {W:g} x {r['h']:g} mm, WIMA size code)",body_mm=[L+.3,W+.3,r['h']+.3],pins=dict(CHIP),lands_mm=[[1,-x,0,a,b],[2,x,0,a,b]],src='sheet',
                loc=f'{f.row} and {at}: body with its largest tolerances, lands with the smallest pads and the largest gap allowed; pin numbers are those of this record')


def echu_rows(key,pdf):
    found,lost = [],[]
    for n,l in lines(pdf):
        first = re.match(r'(0\.\d+) ',l)
        for m in re.finditer(r'(ECHU1([CH])(\d\d)(\d))\S?X([59]) ([\d.]+) ([\d.]+) ([\d.]+) ([A-Z]\d)',l):
            cap = int(m[3])*10.**int(m[4])/1e6
            if not first or abs(cap-float(first[1]))>1e-9:
                lost.append(l)
                continue
            found.append(dict(pn=f'{m[1]}JX{m[5]}',name=m[1],page=n,cap=cap,V={'C':16.,'H':50.}[m[2]],L=float(m[6]),W=float(m[7]),H=float(m[8]),code=m[9],tol=5))
        if 'ECHU1' in l and not re.search(r'ECHU1[CH]\d{3}\S?X[59] [\d.]+ [\d.]+ [\d.]+ [A-Z]\d',l):
            lost.append(l)
    return found,lost


def echu(key,r,f):
    pdf,V,C = f.pdf,r['V'],r['cap']
    big = V==50 and C>=.12-1e-9
    f.basics(r,'')
    f.say('capacitance_tolerance_pct','tolerance code J',r'±2 % \(G\), ±5 % \(J\)|±2 .{0,3}\(G\), ±5 .{0,3}\(J\)','Specifications',min=-5,max=5)
    f.put('rated_V',f'DC, up to {105 if big else 125} °C',max=V)
    if big:
        f.say('category_V','DC at 125 °C, 1.25 % per °C above 105 °C',r'0\.12 .F or more ?: Derating or rated voltage by 1\.25','Specifications','computed',max=.75*V)
    f.say('temperature_min_C','surface of the part, with its own heating',r'.55 ℃ to \+125 ℃','Specifications',min=-55)
    f.say('temperature_max_C','surface of the part, with its own heating'+(', at a reduced voltage above 105 °C' if big else ''),r'.55 ℃ to \+125 ℃','Specifications',max=125)
    f.say('dissipation_factor_fraction','1 kHz, 20 °C',r'tan δ .{1,2}0\.6 .{1,2}\(20 ℃, 1 kHz\)','Specifications',max=.006)
    f.say('insulation_resistance_Mohm',f'{10 if V==16 else 50} V, 60 s, 20 °C',rf'{V:g} V : IR ≧ ?3000 MΩ \(20 ℃.{{1,2}}{10 if V==16 else 50} V','Specifications',min=3000)
    f.gap('esr_100kHz_mohm','the sheet gives no ESR, and a dissipation factor at 1 kHz only')
    f.gap('dv_dt_V_us','the sheet gives no permissible dV/dt for this series')
    f.gap('ripple_current_A','the sheet refers to the delivery specification for the permissible current of this series')
    f.gap('esl_nH','the sheet gives no inductance')
    f.note(f"Taped on {8 if r['pn'][-1]=='5' else 12} mm tape (suffix {r['pn'][-1]}); G in place of J is the +-2 % part.")
    land = {'K':(.6,2.,.7),'J':(.8,2.4,1.1),'H':(1.8,3.6,1.4),'G':(1.8,3.6,2.3),'E':(3.,5.6,3.),'D':(4.,7.,3.8)}[r['code'][0]]
    page_of(pdf,' '.join(f'{x:.1f}' for x in land).replace('.',r'\.'))
    tw,th = (.15,.15) if r['code']=='K1' else (.3 if r['code'][0] in 'ED' else .2,.2)
    eia,metric = {'K':('0603','1608'),'J':('0805','2012'),'H':('1206','3216'),'G':('1210','3225'),'E':('1913','4833'),'D':('2416','6041')}[r['code'][0]]
    a,b,w = land
    pad,x = sig((b-a)/2),sig((a+b)/4)
    if r['code']=='K1':
        page_of(pdf,r'\*2: To be applied only for size code K1')
    f.put('body_thickness_mm','H',min=r['H']-th,typ=r['H'],max=r['H']+th)
    return dict(name=f"{eia} ({metric} metric, Panasonic size code {r['code']})",body_mm=[r['L']+.2,r['W']+tw,r['H']+th],pins=dict(CHIP),lands_mm=[[1,-x,0,pad,w],[2,x,0,pad,w]],src='sheet',
                loc=f"{f.row}; tolerances p. 1 \"Dimensions\", lands p. {page_of(pdf,'Recommended for land dimensions')} \"Recommended for land dimensions\"; pin numbers are those of this record")


# ---- records ------------------------------------------------------------------------------------------------------------------------------
KC,CD,TD,WI = 'https://content.kemet.com/datasheets/','https://www.cde.com/resources/catalogs/','https://www.tdk-electronics.tdk.com/inf/20/20/db/fc_2009/','https://www.wima.de/wp-content/uploads/media/e_WIMA_'


def sheet(maker,words,rows,facts,url,file,revision,brand=None,tech=PP):
    return dict(maker=maker,words=words,rows=rows,facts=facts,url=url,file=file,revision=revision,brand=brand or maker,tech=tech)


SHEETS = {
    'C4AQ-M':sheet('KEMET (YAGEO)','metallized polypropylene DC link film capacitor, miniaturized',c4a_rows,c4a,KC+'KEM_F3125_C4AQ_M.pdf','KEM_F3125_C4AQ_M.pdf',r'F3125_C4AQ_M • [\d/]+','KEMET'),
    'C4AU':sheet('KEMET (YAGEO)','metallized polypropylene DC link film capacitor, harsh environment',c4a_rows,c4a,KC+'KEM_F3126_C4AU.pdf','KEM_F3126_C4AU.pdf',r'F3126_C4AU • [\d/]+','KEMET'),
    'R76':sheet('KEMET (YAGEO)','double metallized polypropylene pulse film capacitor',r76_all,r76,KC+'KEM_F3034_R76.pdf','KEM_F3034_R76.pdf',r'F3034_R76 • [\d/]+','KEMET'),
    'R76H':sheet('KEMET (YAGEO)','double metallized polypropylene pulse film capacitor, 125 °C',r76_all,r76,KC+'KEM_F3118_R76H.pdf','KEM_F3118_R76H.pdf',r'F3118_R76H \([\d/]+\)','KEMET'),
    **{k:sheet('Cornell Dubilier',w,cde_rows,cde,CD+k+'.pdf',f'cde-{k}.pdf',None,'Cornell Dubilier') for k,w in {
        '940C':'polypropylene pulse and snubber film capacitor, axial','942C':'polypropylene foil and film snubber capacitor, axial','943C':'polypropylene foil and film snubber capacitor, axial oval',
        '944U':'polypropylene DC link film capacitor, low profile, screw terminals','945U':'polypropylene DC link film capacitor, screw terminals','947C':'polypropylene DC link film capacitor, screw terminals',
        'BLC':'polypropylene DC link film capacitor, board mount','UNL':'polypropylene DC link film capacitor, board mount can'}.items()},
    'B3277':sheet('TDK','metallized polypropylene DC link film capacitor, high density',tdk_rows,tdk,TD+'MKP_B32774_778.pdf','tdk-MKP_B32774_778.pdf',r'Date: (June 2026)','TDK EPCOS'),
    'B3267':sheet('TDK','metallized polypropylene DC link film capacitor, high power',tdk_rows,tdk,TD+'MKP_B32674_678.pdf','tdk-MKP_B32674_678.pdf',r'Date: (June 2026)','TDK EPCOS'),
    'B3267L':sheet('TDK','metallized polypropylene snubber and resonant film capacitor',tdk_small_rows,tdk_small,TD+'B32672L.pdf','tdk-B32672L.pdf',r'Date: (June 2026)','TDK EPCOS'),
    'B3262':sheet('TDK','stacked polypropylene pulse film capacitor',tdk_small_rows,tdk_small,TD+'MKP_B32620_621.pdf','tdk-MKP_B32620_621.pdf',r'Date: (June 2026)','TDK EPCOS'),
    'MKP1848C':sheet('Vishay','metallized polypropylene DC link film capacitor',mkp_rows,mkp1848c,None,'vis-mkp1848c.pdf',r'Revision: (09-Aug-2023)','Vishay Roederstein'),
    **{k:sheet('WIMA',w,wima_rows,wima,WI+n+'.pdf',f'wima-{n}.pdf',r'\b(\d\d\.\d\d)\b',tech=PET if k=='MKS4' else PP) for k,n,w in (
        ('MKP10','MKP_10','double metallized polypropylene pulse film capacitor'),('MKP4','MKP_4','metallized polypropylene film capacitor'),('MKS4','MKS_4','metallized polyester film capacitor'),
        ('FKP1','FKP_1','polypropylene foil film capacitor for high pulses'),('SNFP','Snubber_FKP','polypropylene foil snubber film capacitor'),('SNMP','Snubber_MKP','double metallized polypropylene snubber film capacitor'))},
}
SHEETS |= {
    'SMDPET':sheet('WIMA','metallized polyester (PET) film chip capacitor',chip_rows,chip,WI+'SMD_PET.pdf','wima-SMD_PET.pdf',r'\b(\d\d\.\d\d)\b',tech=PET),
    'SMDPPS':sheet('WIMA','metallized polyphenylene sulfide (PPS) film chip capacitor',chip_rows,chip,WI+'SMD_PPS.pdf','wima-SMD_PPS.pdf',r'\b(\d\d\.\d\d)\b',tech=PPS),
    'ECHU':sheet('Panasonic Industry','stacked metallized polyphenylene sulfide (PPS) film chip capacitor',echu_rows,echu,'https://datasheet.lcsc.com/datasheet/pdf/0f5e1bb49dd8e85e5695df684fc7f968.pdf?productCode=C569766','pana-ECHU.pdf',None,'Panasonic',tech=PPS)}


def record(key,r,cache):
    s = SHEETS[key]
    pdf = Path(cache)/s['file']
    r = dict(r)
    f = Facts(pdf,f"p. {r['page']} ratings table, row {r.get('name') or r['pn']}")
    package = s['facts'](key,r,f)
    package['body_mm'] = [round(x,3) for x in package['body_mm']]
    if (B := package['body_mm'])[1]>B[0]:
        package['body_mm'] = [B[1],B[0],B[2]]
        package['loc'] += f'; the body is wider ({B[1]:g} mm) than long in the direction of the lead pitch ({B[0]:g} mm)'
    P = f.P
    url = s['url'] or Path(str(pdf)+'.url').read_text().split()[0]
    date = re.search(s['revision'],flat(' '.join(pages(pdf)))) if s['revision'] else None
    said = date and (date[1] if date.re.groups else date[0])
    name = {'SNFP':'Snubber FKP','SNMP':'Snubber MKP','MKP10':'MKP 10','MKP4':'MKP 4','MKS4':'MKS 4','FKP1':'FKP 1','B3277':r['pn'][:6],'B3267':r['pn'][:6],'B3267L':r['pn'][:7],'B3262':r['pn'][:6],'SMDPET':'SMD-PET','SMDPPS':'SMD-PPS','ECHU':'ECHU(X)'}.get(key,key)
    esr = next((f"{P[k][a]:g} mohm ESR{w}, " for k,w in (('esr_100kHz_mohm',' at 100 kHz'),('esr_10kHz_mohm',' at 10 kHz'),('esr_mohm','')) if k in P for a in ('typ','max') if a in P[k]),'')
    amps = next((f"{P[k]['max']:g} A ripple at {k.split('_')[2]}, {k.split('_')[3][:-1]} °C, " for k in P if re.fullmatch(r'ripple_current_\d+kHz_\d+C_A',k)),'')
    f.note('Generated by partgen_film.py.')
    ac = f"/{P['rated_ac_V']['max']:g} V AC" if 'rated_ac_V' in P else ''
    family = f"{s['brand']} {name} {s['words']}"
    return dict(schema=partlib.SCHEMA,mpn=r['pn'],manufacturer=s['maker'],**{'class':'capacitor'},technology=s['tech'],status='research record',
                summary=f"{family}, {r['cap']:g} uF +-{r['tol']} % {P['rated_V']['max']:g} V DC{ac}, {package['name']}, {esr}{amps}{P['temperature_max_C']['max']:g} °C",
                family=family,sources=[source(pdf,url,f"{s['brand']} {name} data sheet"+(f', {said}' if said else ''))],package=package,params=P,**({'curves':f.C} if f.C else {}),**({'gaps':f.gaps} if f.gaps else {}),**({'ambiguities':f.doubts} if f.doubts else {}),notes=[n for n in f.notes if n])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',choices=SHEETS)
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--spread',type=int,default=0)
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    ap.add_argument('--list',action='store_true')
    a = ap.parse_args(argv)
    found,lost = SHEETS[a.series]['rows'](a.series,Path(a.cache)/SHEETS[a.series]['file'])
    for line in lost:
        print(f'{a.series}: NOT MATCHED {flat(line)}')
    recs,failed = {},0
    for i,r in enumerate(found):
        r |= dict(size=f"{r['L']:06.1f}" if 'L' in r else f"{r['H']:06.1f}" if 'H' in r else r['case'])
        try:
            rec = record(a.series,r,a.cache)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
            recs[i] = rec
        except (ValueError,KeyError,IndexError,TypeError,AttributeError,StopIteration) as e:
            failed += 1
            print(f"{r['pn']}: FAILED {type(e).__name__} {e}")
    left = set(a.parts)-{rec['mpn'] for rec in recs.values()}
    good = [dict(found[i],row=found[i]['pn'],at=i) for i in recs]
    want = [r for r in good if r['pn'] in a.parts]
    want = spread(good,a.spread,want) if a.spread else want if a.parts else good
    for i in sorted(r['at'] for r in want):
        if a.list:
            print(recs[i]['summary'],'|',recs[i]['mpn'])
        else:
            partlib.write(Path(a.out)/partlib.filename(recs[i]['mpn']),recs[i])
    print(f'{a.series}: {len(found)} rows read, {len(want)} records, {len(lost)} lines not matched, {failed} failed'+(f'; not in the table: {sorted(left)}' if left else ''))
    return 1 if left else 0


if __name__=='__main__':
    sys.exit(main())
