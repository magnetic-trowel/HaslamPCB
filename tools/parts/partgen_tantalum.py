# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for tantalum, polymer tantalum and niobium oxide chips from the ratings tables of series data sheets.

    python partgen_tantalum.py CACHE_DIR SERIES [PART ...] [--spread N] [--out records/capacitor] [--list]

SERIES is a key of SHEETS: KYOCERA AVX TPS, TPM, TRJ, TAC, TPC, TLC, TLJ, THJ (MnO2), TCJ, TCM, TCQ, F38 (polymer), NOJ, NOS, NOM (niobium
oxide), F91, F92, F93, F95, F97, F98 (MnO2, formerly Nichicon); Panasonic TPE, TPF, TPB, TPSF, TQC, TQS, TQT, TCE, TCF,
TDC, POSCAP-TPC and POSCAP-TPS (AVX has a TPC and a TPS too); Vishay 293D, TR3, T58.
CACHE_DIR holds the sheet under the name in SHEETS, fetched beforehand; the modification day of the file is its day of retrieval. PART picks
parts, --spread N adds N parts spread evenly over capacitance, voltage, case and ESR (deterministic), without both every row is written.
The rows are read column by column; a line with a part number whose number of columns does not fit is printed, never skipped in silence.
What the table does not print stands in SHEETS and CASES, read from the same sheet; `expect` lists the sentences it rests on, and the
program stops when the sheet no longer holds one of them. The page in each `loc` is the page the sentence was found on. Needs pdftotext.
"""
import argparse
import datetime
import functools
import hashlib
import re
import subprocess
import sys
from math import log
from pathlib import Path

import _haslam  # noqa: F401
import figvec
from haslam.parts import library as partlib
from partgen_murata import sig

# AVX J-lead cases: EIA metric code, usual inch code, L, W, H; H a number: +0.2 -0.1, a string: the maximum
J = {'A':('3216-18','1206',3.2,1.6,1.6),'B':('3528-21','1411',3.5,2.8,1.9),'C':('6032-28','2312',6.,3.2,2.6),'D':('7343-31','2917',7.3,4.3,2.9),
     'E':('7343-43','2917',7.3,4.3,4.1),'5':('7343-40','2917',7.3,4.3,3.8),'U':('7361-43','2924',7.3,6.1,4.1),'V':('7361-38','2924',7.3,6.1,3.55),
     'F':('6032-20','2312',6.,3.2,'2.00'),'G':('3216-15','1206',3.2,1.6,'1.50'),'H':('3528-15','1411',3.5,2.8,'1.50'),'K':('3216-10','1206',3.2,1.6,'1.00'),
     'N':('2012-10','0805',2.05,1.3,'1.00'),'P':('2012-15','0805',2.05,1.35,'1.50'),'R':('2012-12','0805',2.05,1.3,'1.20'),'S':('3216-12','1206',3.2,1.6,'1.20'),
     'T':('3528-12','1411',3.5,2.8,'1.20'),'W':('6032-15','2312',6.,3.2,'1.50'),'X':('7343-15','2917',7.3,4.3,'1.50'),'Y':('7343-20','2917',7.3,4.3,'2.00')}
# F91, F93, F97 call the D case N; F92 has flat cases only
FJ = {**{k:J[k] for k in 'ABC'},'N':J['D']}
F92 = {'P':J['R'],'A':J['S'],'B':J['T']}
# leadless cases: metric code, inch code, L, W, (H min, H nominal, H max) or the maximum as a string
MICRO = {'A':('3216-18','1206',3.2,1.6,(1.4,1.6,1.8)),'B':('3528-15','1411',3.5,2.8,'1.50'),'K':('1005-07','0402',1.,.5,(.5,.5,.7)),'L':('1608-10','0603',1.6,.85,(.85,.85,1.)),
         'R':('2012-15','0805',2.,1.35,(1.35,1.35,1.5)),'H':('2012-10','0805',2.,1.35,'1.00'),'I':('3216-05','1206',3.2,1.6,'0.50'),'T':('3528-12','1411',3.5,2.8,'1.20'),
         'U':('2012-06','0805',2.,1.35,'0.60'),'V':('3216-08','1206',3.2,1.6,'0.75'),'D':('3216-06','1206',3.2,1.6,'0.60')}
F95 = {'A':('3217-16','1207',3.2,1.7,(1.2,1.4,1.6)),'B':('3528-20','1411',3.5,2.8,(1.6,1.8,2.)),'P':('2212-12','0905',2.2,1.25,(.8,1.,1.2)),'Q':('3216-10','1306',3.2,1.6,(.6,.8,1.)),
       'S':('3216-12','1306',3.2,1.6,(.8,1.,1.2)),'T':('3527-12','1411',3.5,2.7,(.8,1.,1.2))}
F98 = {'M':('1608-09','0603',1.6,.85,(.7,.8,.9)),'S':('2012-09','0805',2.,1.25,(.7,.8,.9)),'U':('1106-06','0402',1.1,.6,(.5,.55,.6))}

AVX = 'https://datasheets.kyocera-avx.com/'
MID = 'size cap V tr vc tc lc df esr r25 r85 r125 msl'
TLIFE = '2000 h, rated voltage at 85 °C and/or category voltage at 125 °C, circuit impedance <= 0.1 ohm/V'
LEAK5 = 'DCL is measured at rated voltage after 5 minutes'
BIAS = '120 Hz, 0.5 V rms, at most 2.2 V DC, 25 °C'
DC22 = 'measured at 120Hz, 0.5V RMS with a maximum DC bias of 2.2 volts'
E8512 = r'Apply rated voltage \(Ur\) at 85ºC and / or category.{0,60}?\(Uc\) at 125ºC for 2000 hours'


def avx(cols,esr,amp,tech,kind,cases,life=E8512,life_cond=TLIFE,hot=(85,125),expect=(DC22,LEAK5),**kw):
    return dict(maker='KYOCERA AVX',cols=cols.split(),esr=esr,amp=amp,tech=tech,kind=kind,cases=cases,life=life,life_cond=life_cond,hot=hot,expect=expect,**kw)


NB = 'niobium oxide'
F_LEAK = r'After 1 minute’s application of rated voltage, leakage current at 20°C is not more than 0.01CV or 0.5μA, whichever is greater'
F_LIFE = r'After 2000 hours’ application of rated voltage in series with a 3Ω resistor at 85°C, or derated voltage in series with a 3Ω resistor at 125°C'
F_COND = '2000 h, rated voltage at 85 °C or derated voltage at 125 °C, in series with 3 ohm'


def fser(cols,esr,kind,cases,leak=F_LEAK,leak_cond='rated voltage, after 1 minute, 20 °C',life=F_LIFE,life_cond=F_COND,hours=2000,**kw):
    return dict(maker='KYOCERA AVX',cols=cols.split(),esr=esr,amp=1e-3,kind=kind,cases=cases,leak=leak,leak_cond=leak_cond,life=life,life_cond=life_cond,hours=hours,
                small='120 Hz',fseries=True,**{'tech':'tantalum','tmax':125,'expect':(),**kw})


SHEETS = {
    'TPS':avx(MID,1,1,'tantalum','low ESR tantalum (MnO2) chip',J,expect=(DC22,'DCL ismeasured at rated voltage after 5 minutes')),
    'TPM':avx(MID,1,1,'tantalum','ultra low ESR multianode tantalum (MnO2) chip',J),
    'TRJ':avx(MID,1,1e-3,'tantalum','professional tantalum (MnO2) chip',J),
    'TAC':avx('size cap V tr vc tc lc df esr r25 r85 r125 cat msl',1e3,1e-3,'tantalum','tantalum (MnO2) microchip',MICRO),
    'TPC':avx('size cap V tr vc tc lc df esr r25 r85 r125 cat msl',1,1,'tantalum','low ESR tantalum (MnO2) microchip',MICRO),
    'TLC':avx('size cap V tr vc tc lc esr r25 r85 r125 msl',1e3,1e-3,'tantalum','consumer tantalum (MnO2) microchip',MICRO,life=r'Apply rated voltage \(Ur\) at 40ºC and / or category.{0,60}?\(Uc\) at 85ºC for 2000 hours',
              life_cond='2000 h, rated voltage at 40 °C and/or category voltage at 85 °C, circuit impedance <= 0.1 ohm/V',expect=()),
    'TLJ':avx('size cap V tr vc tc surge_a lc esr r25 r85 r125 cat msl',1,1e-3,'tantalum','consumer tantalum (MnO2) chip',J,life=r'Apply rated voltage \(Ur\) at 40ºC and / or category.{0,60}?voltage \(Uc\) at 85ºC for 2000 hours',
              life_cond='2000 h, rated voltage at 40 °C and/or category voltage at 85 °C, circuit impedance <= 0.1 ohm/V',expect=('Capacitance is '+DC22,LEAK5)),
    'THJ':avx('size cap V tr vc tc lc df esr r25 r85 r125 r175 msl',1e3,1e-3,'tantalum','high temperature tantalum (MnO2) chip',J,life=r'Apply rated voltage \(Ur\) at 85ºC and / or category.{0,60}?voltage \(Uc\) at 175ºC for 2000 hours',
              life_cond='2000 h, rated voltage at 85 °C and/or category voltage at 175 °C, circuit impedance <= 0.1 ohm/V',tmax=175),
    'NOJ':avx(MID.replace('r125','r105'),1e3,1,NB,'niobium oxide chip',J,life=r'Apply rated voltage \(Ur\) at 85ºC and / or category.{0,60}?voltage \(Uc\) at 105ºC for 2000 hours',
              life_cond='2000 h, rated voltage at 85 °C and/or category voltage at 105 °C, circuit impedance <= 0.1 ohm/V',tmax=105),
    'NOS':avx(MID,1,1,NB,'low ESR niobium oxide chip',J),
    'NOM':avx(MID,1,1,NB,'ultra low ESR multianode niobium oxide chip',J),
    'TCJ':avx('size cap V tmax lc df esr r45 r85 r105 r125 cat msl',1,1e-3,'tantalum polymer','tantalum polymer chip',J,small='120 Hz, 0.5 V rms, 2.2 V DC, 25 °C',
              expect=('measured at 120Hz, 0.5RMS with DC bias of 2.2 volts',LEAK5)),
    'TCM':avx('size cap V tmax lc df esr r45 r85 r125 msl',1,1e-3,'tantalum polymer','multianode tantalum polymer chip',J,small='120 Hz, 0.5 V rms, 2.2 V DC, 25 °C',
              life=r'Apply rated voltage \(Ur\) at 105°C and category.{0,60}?voltage \(Uc\) at 125°C for 2000 hours',life_cond='2000 h, rated voltage at 105 °C and category voltage at 125 °C, circuit impedance <= 0.1 ohm/V',
              expect=('measured at 120Hz, 0.5RMS with DC bias of 2.2 volts',LEAK5)),
    'TCQ':avx('size cap V tmax lc df esr r45 r85 r105 r125 humidity msl',1,1e-3,'tantalum polymer','automotive tantalum polymer chip',J,small='120 Hz, 25 °C',
              life=r'Apply 2/3 rated voltage \(Ur\) at 125ºC for 2000 hours',life_cond='2000 h, 2/3 of the rated voltage at 125 °C, circuit impedance <= 0.1 ohm/V',expect=('at rated voltage after 5 minutes',)),
    'F91':fser('size cap V lc df esr r25 r85 r125 msl',1,'low ESR tantalum (MnO2) chip',FJ),
    'F92':fser('size cap V lc df esr r25 r60 r85 r125 change msl',1e3,'low profile tantalum (MnO2) chip',F92),
    'F93':fser('size cap V lc df esr r25 r85 r125 change msl',1e3,'tantalum (MnO2) chip',FJ),
    'F95':fser('size cap V lc df esr r25 r60 r85 r125 change msl',1e3,'conformally coated tantalum (MnO2) chip',F95,leak='After 1 minute’s application of rated voltage, leakage current at 85°C 10 times or less than 20ºC specified value',
               life='After 2000 hours’ application of rated voltage at 85°C',life_cond='2000 h, rated voltage at 85 °C'),
    'F97':fser('size cap V lc df esr r25 r85 r125 change msl',1e3,'improved reliability tantalum (MnO2) chip',FJ),
    'F98':fser('size cap V lc df esr r25 r60 r85 r125 change msl',1e3,'undertab tantalum (MnO2) chip',F98,leak='After 5 minute’s application of rated voltage, leakage current at 20ºC',leak_cond='rated voltage, after 5 minutes, 20 °C',
               life='After 1000 hours’ application of rated voltage in series with a 3Ω resistor at 85°C or',life_cond='1000 h, rated voltage at 85 °C, in series with 3 ohm',hours=1000),
    'F38':fser('size cap V lc df esr r45 r60 r85 r105 change msl',1,'undertab tantalum polymer chip',F98,leak='At 20ºC after application of rated voltage for 5 minutes',leak_cond='rated voltage, after 5 minutes, 20 °C',
               life='After 1000 hours’ application of rated voltage in series with a 3Ω resistor at 85°C or 60°C',life_cond='1000 h, rated voltage at 85 °C, in series with 3 ohm',hours=1000,tech='tantalum polymer',tmax=105,
               expect=('85°C Surge Voltage (V) 8 10 13 21 32 39 46 49','105°C Derated Voltage (V) 5 6.3 8 13 20 24 28 30'),
               derated=dict(zip((6.3,8,10,16,25,30,35,38),(5,6.3,8,13,20,24,28,30))),surges=dict(zip((6.3,8,10,16,25,30,35,38),(8,10,13,21,32,39,46,49)))),
}


@functools.lru_cache(maxsize=None)
def pages(pdf):
    out = subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return out.split('\f')


def flat(s):
    return re.sub(r'\s+',' ',s)


def page_of(pdf,pattern,literal=False):
    """The page a sentence stands on; stops when the sheet does not hold it."""
    for n,p in enumerate(pages(pdf),1):
        if re.search(re.escape(pattern) if literal else pattern,flat(p)):
            return n
    raise ValueError(f'the sheet no longer says "{pattern}"')


def number(t):
    try:
        return float(t.replace(',',''))
    except ValueError:
        return t


def source(pdf,url,revision):
    return dict(id='sheet',kind='datasheet',url=url,retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=revision)


def avx_rows(key,pdf):
    s = SHEETS[key]
    found,lost = [],[]
    for n,p in enumerate(pages(pdf),1):
        for line in p.splitlines():
            m = re.search(rf'(?<!\S)({key}[A-Z0-9*#]{{6,}}) +(.*)',line)
            if not m:
                continue
            if re.search('LZT|AXE',m[1]):
                print(f'{key}: skipped, rated to 60 °C only: {m[1]}')
                continue
            got = [number(t) for t in re.sub(r'(\d+\))(?=\s|$)',lambda q: q[1][0],m[2]).split()]
            got[0] = re.sub(r'\.0$','',str(got[0]))
            if len(got)!=len(s['cols']) or got[0] not in s['cases'] or not isinstance(got[1],float):
                lost.append(line)
                continue
            found.append(dict(zip(s['cols'],got),row=m[1],page=n))
    return found,lost


def avx_table(pdf,name):
    """{upper temperature: {rated voltage: volts}} of the lines of a voltage in "Technical Specifications"."""
    text = pages(pdf)
    lines = [flat(l) for p in text[:2] for l in p.splitlines()]
    row = lambda l: [float(x) for x in l.split(':',1)[1].split()]
    rated = next(row(l) for l in lines if re.search(r'Rated Voltage (DC )?\(VR\)',l) and ':' in l and re.search(r'\d',l.split(':',1)[1]))
    out = {}
    for l in lines:
        m = re.search(re.escape(name)+r'\)? *(?:≤|at)? *\+? ?(\d+) ?[°º]C ?:',l)
        if m:
            v = row(l)
            if len(v)!=len(rated):
                raise ValueError(f'{name} at {m[1]} °C: {len(v)} values for {len(rated)} rated voltages')
            out[int(m[1])] = dict(zip(rated,v))
    return out


def avx_facts(key,r,pdf,put,notes,gaps):
    s = SHEETS[key]
    fs = s.get('fseries')
    pn,V,cap = r['row'],r['V'],r['cap']
    row = f"p. {r['page']} ratings table, row {pn}"
    small = s.get('small',BIAS)
    where = '' if fs else f" (p. {page_of(pdf,'(?i)capacitance (and DF (are|is)|is) measured|with DC bias of 2.2|maximum DC bias|at rated voltage after 5')} footnote)"
    variants,tol = [],20
    if fs:
        if '#' in pn:
            pn = pn.replace('#','M')
            variants = [pn[:8]+'K'+pn[9:]+' (+-10 %)']
    else:
        tol = 10 if '*' in pn else 20
        pn = pn.replace('*','K').replace('#','R')
        variants = [pn[:7]+'M'+pn[8:]+' (+-20 %)'] if tol==10 else []
    at = 8 if fs else 7
    code = pn[at]
    if {'K':10,'M':20}[code]!=tol:
        raise ValueError('tolerance code '+code)
    order = f"p. {page_of(pdf,'HOW TO ORDER')} \"How to order\""
    spec = f"p. {page_of(pdf,'TECHNICAL SPECIFICATIONS')} \"Technical Specifications\""
    put('capacitance_uF',small+where+'; limits computed as nominal x (1 +- tolerance)',row,'computed',min=sig(cap*(1-tol/100)),typ=cap,max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct','ordering code '+code,order,min=-tol,max=tol)
    text = flat(' '.join(pages(pdf)))
    m = re.search(r'(?:Category )?Temperature Range:? *-55 ?[°º]?C? to \+?(\d+) ?[°º]C',text)
    hi = int(m[1]) if m else 125
    if hi!=s.get('tmax',125) or not m and key!='TCJ':
        raise ValueError(f'the sheet says {hi} °C')
    if fs:
        tr = 85
        page_of(pdf,r'Rated (Temperature|Range):? \+85°C')
    elif 'tmax' in r:    # polymer: the column is the highest temperature, the derating figure and the tests give the rated one
        tr = {0:105,1:85,2:105,3:85,4:85,5:85}[int(r['cat'])] if key=='TCJ' else 105
    else:
        tr = int(r['tr'])
    table = s['tech']!='tantalum polymer'
    category = None
    if table:
        if not fs:
            cat,sur = avx_table(pdf,'Category Voltage (VC'),avx_table(pdf,'Surge Voltage (VS')
            category = r['vc']
            if cat[int(r['tc'])][V]!=category:
                raise ValueError(f"category voltage {category} V in the row, {cat[int(r['tc'])][V]} V in the specification")
    put('rated_V',f'rated voltage up to {tr} °C',row,max=V)
    if not fs and table:
        put('category_V',f"category voltage at {hi} °C",row,max=category)
        for t,v in cat.items():
            if t!=hi:
                put(f'category_{t}C_V',f'category voltage at {t} °C',spec,max=v[V])
        for t,v in sorted(sur.items()):
            put('surge_V' if t==85 else f'surge_{t}C_V',f'surge voltage up to {t} °C',spec,max=v[V])
    if key=='F38':
        at = f"p. {page_of(pdf,s['expect'][0],True)} table of voltages"
        put('category_V','derated voltage at 105 °C',at,max=s['derated'][V])
        put('surge_V','surge voltage up to 85 °C',at,max=s['surges'][V])
    if key in ('TCJ','TCM','TCQ'):
        polymer(key,r,pdf,put,notes,V,hi)
    top = hi if table or fs else int(r['tmax'])
    put('temperature_min_C','operating temperature',spec if key!='TCJ' else f"p. {page_of(pdf,'PRODUCT CATEGORY [0-9, ]*'+str(int(r['cat']))+'[0-9, ]*[(]TEMPERATURE RANGE -55')} product categories",min=-55)
    put('temperature_max_C','operating temperature'+(f', at a reduced voltage above {tr} °C' if top>tr else ''),spec if key!='TCJ' else row,max=top)
    put('rated_temperature_C','highest temperature at the rated voltage',spec if fs else row if table else f"p. {page_of(pdf,'(?i)derating as per')} derating figure",max=tr)
    if 'df' in r:
        put('dissipation_factor_fraction',small+where,row,max=sig(r['df']/100))
    else:
        gaps.append(dict(key='dissipation_factor_fraction',reason='the sheet gives no dissipation factor for this series'))
    put('esr_100kHz_mohm','100 kHz'+('' if fs else ', 25 °C'),row,max=sig(r['esr']*s['esr']))
    for k in r:
        if re.fullmatch(r'r\d+',k) and isinstance(r[k],float):
            put(f'ripple_current_100kHz_{k[1:]}C_A',f'100 kHz, {k[1:]} °C, rms',row,max=sig(r[k]*s['amp']))
    put('leakage_current_uA',s['leak_cond'] if fs else 'rated voltage, after 5 minutes, 25 °C'+where,row,max=r['lc'])
    if fs:
        page_of(pdf,s['leak'],True)
    if 'surge_a' in r:
        put('surge_current_A','column "Surge Current" of the ratings table',row,max=r['surge_a'])
    life,cond,hours = s['life'],s['life_cond'],s.get('hours',2000)
    if key=='TCJ':
        life,cond = TCJ_LIFE[int(r['cat'])]
    put('endurance_s',cond,f"p. {page_of(pdf,life.replace('(Ur)','(Ur)'))} endurance test",min=hours*3600.)
    put('msl_count','moisture sensitivity level',row,typ=int(r['msl']))
    case = r['size']
    metric,inch,x,y,z = s['cases'][case]
    lo,typ,high = (sig(z-.1),z,sig(z+.2)) if isinstance(z,float) else (None,None,float(z)) if isinstance(z,str) else z
    at = f"p. {page_of(pdf,'(?i)case dimensions')} case dimensions, row {case}"
    put('body_thickness_mm','' if lo else 'low-profile case, maximum',at,**(dict(min=lo,typ=typ,max=high) if lo else dict(max=high)))
    named = {'32 17-16':'3217-16'}
    p1 = {named.get(q,q) for q in re.findall(r'\b\d{4}-\d\d\b|32 17-16',pages(pdf)[0])}
    if metric not in p1:
        raise ValueError(f'case {case}: {metric} is not on p. 1')
    undertab = key in ('F98','F38')
    pins = {'1':'anode (+)'+(', plus sign on the drawing' if undertab else '' if key in ('F95','TPM') else ', polarity band'),'2':'cathode (-)'}
    package = dict(name=f'{inch} ({metric} metric, AVX case {case}'+(', bottom terminals)' if undertab else ')'),body_mm=[x,y,high],pins=pins,src='sheet',
                   loc=at+'; body height: the maximum'+(', EIA code 1210 on the sheet' if inch=='1411' and key!='F95' else '')+'; no land pattern on this sheet, pin numbers are those of this record')
    if key=='F97':
        put('category_V','63 % of the rated voltage, label of the figure at 125 °C',f"p. {page_of(pdf,'Voltage vs Temperature Rating')} \"Voltage vs Temperature Rating\"",'computed',max=sig(.63*V))
        notes.append('The figure on p. 2 recommends at most 67 % of the rated voltage in general circuits and 50 % in low impedance circuits, up to 85 °C; the sheet prints no surge voltage.')
    elif fs and key!='F38':
        notes.append('The sheet gives no volts for the derated voltage at 125 °C nor for the surge voltage.')
    if key=='TPM' and case in 'DY':
        notes.append(f"The mirror construction of the D and Y cases halves the ESL (p. {page_of(pdf,'Reduces ESL to Half')}); the sheet gives no value.")
    old = re.search(r'Not recommended for designs, for new designs please refer to the KYOCERA AVX ([\w, ]+?) series',text)
    if old:
        notes.append(f'Not recommended for designs (p. 1); for new designs the sheet refers to the series {old[1]}.')
    for what,say in (('ESR',r'ESR (?:is )?allowed to move up to (1\.?25) times catalog(?:ue)? limit post mounting|allow an ESR movement to (1\.25) times catalog limit post mounting'),('leakage current',r'DCL allowed to move up to (2\.00) times (?:the|catalogue) limit post mounting')):
        moved = re.search(say,text)
        if moved:
            notes.append(f"The {what} may rise to {1.25 if what=='ESR' else 2:g} times the limit after mounting (p. {page_of(pdf,say)}).")
    rev = re.search(r'(TDS-PTNO-\d+) *\| *(Rev *\d+)',text)
    return dict(pn=pn,variants=variants,tol=tol,package=package,family=f"KYOCERA AVX {key} {s['kind']}",
                revision=f"KYOCERA AVX {key} series data sheet, {rev[1]} | {rev[2]}",url=f'{AVX}{key}.pdf',end=(category,hi))


TCJ_LIFE = {**{c:(r'Apply rated voltage \(Ur\) at 85ºC \(CATEGORY 1\).{0,60}? or 105ºC \(CATEGORY 0\) or 2/3 rated voltage',f'2000 h, category {c}: rated voltage at {t} °C or 2/3 of it at 125 °C, circuit impedance <= 0.1 ohm/V') for c,t in ((0,105),(1,85))},
            2:(r'And/or apply rated voltage \(Ur\).{0,90}?\(CATEGORY 2\)','2000 h, category 2: rated voltage at 85 °C and/or at 105 °C, circuit impedance <= 0.1 ohm/V'),
            **{c:(r'\(CATEGORY 2\) or 0.8x rated voltage \(CATEGORY 3, 4\) at 105°C',f'2000 h, category {c}: rated voltage at 85 °C and/or 0.8 x rated voltage at 105 °C, circuit impedance <= 0.1 ohm/V') for c in (3,4)},
            5:(r'Apply rated voltage \(Ur\) at 85ºC for 2000 hours through.{0,90}?a circuit impedance of ≤0.1Ω/V. DF','2000 h, category 5: rated voltage at 85 °C, circuit impedance <= 0.1 ohm/V')}


def polymer(key,r,pdf,put,notes,V,hi):
    """Voltages of the polymer series above the rated temperature: fractions in the text of the endurance and surge tests."""
    c = int(r['cat']) if key=='TCJ' else None
    if key=='TCQ' or c in (0,1):
        k,t,say,srg = 2/3,125,'2/3 of the rated voltage, the voltage of the endurance test at 125 °C',r'Apply 1.3x 2/3x rated voltage \(Ur\) at 125ºC'
    elif c==2:
        k,t,say,srg = 1.,105,'rated voltage, the voltage of the endurance test at 105 °C',r'Apply 1.3x rated voltage \(Ur\) at 105ºC for CATEGORY 2'
    elif c in (3,4):
        k,t,say,srg = .8,105,'0.8 x rated voltage, the voltage of the endurance test at 105 °C',r'or apply 1.3x 0.8x rated voltage \(Ur\) at 105ºC'
    elif c==5:
        k,t,say,srg = 1.,85,'',r'Apply 1.3x rated voltage \(Ur\) at 85ºC for 1000 cycles'
    else:
        k,t,say,srg = .67,125,'67 % of the rated voltage, label of the derating figure at 125 °C',r'Apply 1.3x category voltage \(Uc\) at 125ºC'
    if say:
        at = f"p. {page_of(pdf,'derating as percentage of Vr')} derating figure" if key=='TCM' else f"p. {page_of(pdf,TCJ_LIFE[c][0] if key=='TCJ' else SHEETS[key]['life'])} endurance test"
        put('category_V',say,at,'computed',max=sig(k*V))
    if key!='TCQ':
        notes.append(f"The derating figure (p. {page_of(pdf,'derating as percentage of Vr')}) recommends to use at most {90 if V<=10 else 80} % of the rated voltage up to the rated temperature.")
    put('surge_V' if t==85 else f'surge_{t}C_V',f"surge test, 1.3 x {'rated voltage' if k==1 else 'the reduced voltage'} at {t} °C, 1000 cycles through 1000 ohm",f"p. {page_of(pdf,srg)} surge voltage test",'computed',max=sig(1.3*k*V))


# Panasonic POSCAP: file, sheet number, words, ambient of the ripple rating, {height: (size code, tolerance)}, endurance
B2 = {1.9:('B2',.1)}
POSCAP = {
    'TPE':('AAA8000C36','low ESR',45,{**B2,1.8:('D2E',.1),2.8:('D3L',.2),3.8:('D4',.2)}),
    'TPF':('AAA8000C38','super low ESR',45,{2.8:('D3L',.2),3.8:('D4',.2)}),
    'TPB':('AAA8000C65','standard',45,{**B2,2.8:('D3L',.2),3.8:('D4',.2)}),
    'POSCAP-TPC':('AAA8000C68','low profile',45,{1.9:('D2',.1)}),
    'POSCAP-TPS':('ast-ind-126744','low profile, facedown terminals',45,{1.1:('B1S',.1)}),
    'TPSF':('AAA8000C34','super low ESR, facedown terminals',45,{1.9:('B2S',.1)}),
    'TQC':('AAA8000C62','high voltage',105,{1.9:('B2',.1),1.4:('D15',.1),2.8:('D3L',.2)}),
    'TQS':('AAA8000C80','high voltage, facedown terminals',105,{1.4:('D15S',.1),1.9:('D2S',.1)}),
    'TQT':('ast-ind-294479','high voltage, facedown terminals',105,{1.4:('D15S',.1)}),
    'TCE':('AAA8000C74','low ESR, 125 °C',45,{**B2,1.8:('D2E',.1),2.8:('D3L',.2),3.8:('D4',.2)}),
    'TCF':('AAA8000C74','super low ESR, 125 °C',45,{2.8:('D3L',.2),3.8:('D4',.2)}),
    'TDC':('AAA8000C83','high voltage, 125 °C',105,{1.9:('D2',.1),2.8:('D3L',.2)}),
}
POS_LIFE = {**{k:lambda r:(2000,105,r'\+105 °C 2000 h ?,? rated voltage applied') for k in ('TPF','POSCAP-TPC','POSCAP-TPS','TQS','TQT')},
            'TPSF':lambda r:(1000,105,r'\+105 °C 1000 h rated voltage applied'),
            'TPE':lambda r:(2000,85,r'6TPE330MAP : \+85 °C 2000 h, rated voltage applied') if r['row']=='6TPE330MAP' else (1000,85,r'Rated temp, \+85 °C Products : \+85 °C 1000 h, rated voltage applied') if r['tr']==85 else
                  (1000,105,r'\+105 °C 1000 h rated voltage applied') if r['L']<4 else (2000,105,r'\+105 °C 2000 h rated voltage applied'),
            'TPB':lambda r:(1000,85,r'Rated temp. \+85 °C 1000 h rated voltage applied') if r['tr']==85 else (1000 if r['L']<4 else 2000,105,r'\+105 °C 2000 h, \(B2 size : 1000 h\) rated voltage applied'),
            'TQC':lambda r:(1000,105,r'16TQC33MYFB : 1000 h') if r['row']=='16TQC33MYFB' else (2000,105,r'\+105 °C 2000 h (\(16TQC33MYFB : 1000 h\), )?rated voltage applied'),
            **{k:lambda r:(1000,125,r'\+125 °C 1000 h, category voltage applied') for k in ('TCE','TCF','TDC')}}
SHEETS |= {k:dict(maker='Panasonic Industry',tech='tantalum polymer',kind=f'tantalum polymer chip, {v[1]}',file=f'pana-{v[0]}.pdf',expect=('Rated voltage × 1.15','±20 % (120 Hz / +20 °C)')) for k,v in POSCAP.items()}


def poscap_rows(key,pdf):
    found,lost,series = [],[],key.split('-')[-1]
    for n,p in enumerate(pages(pdf),1):
        old = False
        for line in p.splitlines():
            line = flat(line).strip()
            old = old or 'Not recommended for new design]' in line.replace('〕',']').replace('］',']')
            name = re.search(rf'(?<!\S)[0-9E]\w*{series}\d\w*',line)
            if not name:
                continue
            m = re.search(r'(?:^| )(?P<tr>85|105) (?P<vc>[\d.]+) (?P<tc>105|125) (?:[\d]+ )?(?P<L>3\.5|7\.3) (?P<W>2\.8|4\.3) (?P<H>\d\.\d) (?:[BD]\w+ )?(?P<ripple>\d+) (?P<esr>[\d.]+)(?:/(?P<f>\d+) ?kHz)? (?P<df>0\.\d+) (?P<lc>[\d.]+) \w+ \d{4}\b',line)
            q = re.fullmatch(rf'(\d+R\d|\d+|E){series}(\d{{2,4}})M\w*',name[0])
            if not m or not q or (float(m['H']) not in POSCAP[key][3]):
                if ' 105 ' in line or ' 85 ' in line:
                    lost.append(line)
                continue
            r = {k:v and float(v) for k,v in m.groupdict().items()}
            r |= dict(row=name[0],page=n,V={'E':2.5,'6':6.3}.get(q[1]) or float(q[1].replace('R','.')),cap=float(q[2]),old=old or 'NRFND' in line)
            r['size'] = 'B2' if r['H']==1.9 and r['L']<4 and key!='TPSF' else 'D2' if key in ('TQC','TDC') and r['H']==1.9 else POSCAP[key][3][r['H']][0]
            found.append(r)
    return found,lost


@functools.lru_cache(maxsize=None)
def ruled(pdf,page):
    """Words (text, x, y of the middle) and horizontal rules (x0, x1, y) of a page."""
    run = lambda *a:subprocess.run([a[0],'-f',str(page),'-l',str(page),*a[1:],str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    text = [(m[5],(float(m[1])+float(m[3]))/2,(float(m[2])+float(m[4]))/2) for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>',run('pdftotext','-bbox'))]
    lines = []
    for _,_,_,ls in figvec._paths(run('pdftocairo','-svg'),rules=True):
        for l in ls:
            x,y = zip(*l)
            if max(y)-min(y)<1.6 and max(x)-min(x)>5:
                lines.append((min(x),max(x),(min(y)+max(y))/2))
    return text,lines


def floor_life(pdf,page,part):
    """Floor life level of a POSCAP row, for reflow up to 260 and up to 250 °C where the sheet has two columns. The cells span several rows,
    therefore the cell is the space between the nearest rules above and below the row."""
    text,lines = ruled(pdf,page)
    y, = [b for t,_,b in text if t.startswith(part) and (t==part or not t[len(part)].isalnum())]
    two = sorted({round(a) for t,a,_ in text if t=='Reflow' and a>420})
    columns = two or [round(a) for t,a,_ in text if t=='Floor' and a>420]
    if len(columns)!=(2 if two else 1):
        raise ValueError(f'floor life columns {columns}')
    out = []
    for x in columns:
        at = [c for a,b,c in lines if a-1<x<b+1]
        up,down = max(c for c in at if c<y),min(c for c in at if c>y)
        cell, = [t for t,a,b in text if abs(a-x)<8 and up<b<down]
        if cell not in ('2a','3','4','5','–'):
            raise ValueError('floor life level '+cell)
        out.append(cell)
    return out


def poscap_facts(key,r,pdf,put,notes,gaps):
    doc,words,at,sizes = POSCAP[key]
    V,cap,tr = r['V'],r['cap'],int(r['tr'])
    row = f"p. {r['page']} \"Characteristics list\", row {r['row']}"
    first = [n for n in range(1,r['page']+1) if 'Dimensions (not to scale)' in pages(pdf)[n-1]][-1]        # the sheet of each size starts anew
    spec = f'p. {first} "Specifications"'
    if not .75*V<=r['vc']<=V:
        raise ValueError(f"category voltage {r['vc']:g} V for {V:g} V")
    if not .009*cap*V<=r['lc']<=.51*cap*V:
        raise ValueError(f"leakage current {r['lc']:g} uA for {cap:g} uF, {V:g} V")
    small = '120 Hz, 20 °C'
    put('capacitance_uF',small+'; limits computed as nominal x (1 +- tolerance)',row,'computed',min=sig(.8*cap),typ=cap,max=sig(1.2*cap))
    put('capacitance_tolerance_pct',small,spec,min=-20,max=20)
    put('rated_V',f'rated voltage up to {tr} °C',row,max=V)
    if r['tc']>tr:
        put('category_V',f"category voltage at {r['tc']:g} °C",row,max=r['vc'])
    put('surge_V','1.15 x rated voltage; the temperature is not in this row of the sheet',spec,'computed',max=sig(1.15*V))
    put('temperature_min_C','category temperature',spec,min=-55)
    put('temperature_max_C','category temperature'+(f', at the category voltage above {tr} °C' if r['tc']>tr else ''),row,max=r['tc'])
    put('rated_temperature_C','highest temperature at the rated voltage',row,max=tr)
    put('dissipation_factor_fraction',small,row,max=r['df'])
    if r['f']:
        put(f"esr_{r['f']:g}kHz_mohm",f"{r['f']:g} kHz, 20 °C",row,max=r['esr'])
        gaps.append(dict(key='esr_100kHz_mohm',reason=f"the sheet rates the ESR of this part at {r['f']:g} kHz only, see esr_{r['f']:g}kHz_mohm"))
    else:
        put('esr_100kHz_mohm','100 kHz, 20 °C',row,max=r['esr'])
    put(f'ripple_current_100kHz_{at}C_A',f'100 kHz, {at} °C, rms',row,max=sig(r['ripple']/1e3))
    page_of(pdf,rf'Ripple current \(100 kHz / \+{at} °C\)')
    page_of(pdf,r'After 5 minutes')
    put('leakage_current_uA','after 5 minutes; voltage and temperature are not on the sheet',row,max=r['lc'])
    hours,t,say = POS_LIFE[key](r)
    if not re.search(say,flat(pages(pdf)[first-1])):
        raise ValueError(f'p. {first} no longer says "{say}"')
    put('endurance_s',f"{hours} h, {'category' if t==125 else 'rated'} voltage at {t} °C",spec+', Endurance',min=hours*3600.)
    size,dh = ('B2',.1) if r['size']=='B2' else ('D2',.1) if r['size']=='D2' else sizes[r['H']]
    if not re.search(rf"(?<!\S){size} .{{0,24}}?{r['H']:g}",flat(pages(pdf)[first-1]).replace('±0.2','').replace('±0.3','')):
        raise ValueError(f'size {size} is not on the sheet')
    put('body_thickness_mm','',f'p. {first} "Dimensions", size {size}',min=sig(r['H']-dh),typ=r['H'],max=sig(r['H']+dh))
    inch,metric = ('1411','3528') if r['L']<4 else ('2917','7343')
    if r['old']:
        notes.append('Not recommended for new design (sheet).')
    level = floor_life(pdf,r['page'],r['row'])
    if level[0].isdigit():
        put('msl_count','floor life level'+(f', reflow up to 260 °C; {level[1]} up to 250 °C' if len(level)==2 else ''),row+' "Floor life level"',typ=int(level[0]))
    else:
        gaps.append(dict(key='msl_count',reason=f"the floor life level of the sheet is {level[1]} for reflow up to 250 °C, which is no number, and none for 260 °C (p. {r['page']})"))
    if key=='TPSF':
        put('esl_nH','the sheet gives no frequency',f"p. {page_of(pdf,r'Super low ESL .0.7 nH max')} \"Features\"",max=.7)
    if (key,size) in (('TQS','D15S'),('TQT','D15S')):
        notes.append('The bottom terminals differ in length: 1.1 mm on the anode side, 1.4 mm on the cathode side.')
    package = dict(name=f"{inch} ({metric} metric, Panasonic size {size}"+(', bottom terminals)' if size.endswith('S') else ')'),body_mm=[r['L'],r['W'],sig(r['H']+dh)],pins={'1':'anode (+), polarity marking','2':'cathode (-)'},src='sheet',
                   loc=f'p. {first} "Dimensions", size {size}; body height: the maximum; no land pattern on this sheet, pin numbers are those of this record')
    date, = set(re.findall(r'\b\d{1,2}-[A-Z][a-z]{2}-\d\d\b',pages(pdf)[r['page']-1]))
    return dict(pn=r['row'],variants=[],tol=20,package=package,family=f"Panasonic POSCAP {key.split('-')[-1]} {SHEETS[key]['kind']}",revision=f'Panasonic POSCAP {"TCE/TCF" if key in ("TCE","TCF") else key.split("-")[-1]} series data sheet, {date}',
                url=f'https://industrial.panasonic.com/cdbs/www-data/pdf/AAA8000/{doc}.pdf')


# Vishay: words, unit of the ESR column, highest temperature, address of the copy read, {case: (L, W, H, tolerance of H)} or the maximum height as a string
MOLDED = {'A':(3.2,1.6,1.6,.2),'B':(3.5,2.8,1.9,.2),'C':(6.,3.2,2.5,.3),'D':(7.3,4.3,2.8,.3),'E':(7.3,4.3,4.,.3)}
VISHAY = {
    'TR3':('low ESR molded tantalum (MnO2) chip',1e3,125,'https://datasheet.lcsc.com/datasheet/pdf/3c5f9b7c0f8613b1c35c9e192ca7f1c7.pdf?productCode=C4749238',{**MOLDED,'W':(7.3,6.,3.5,.3)}),
    '293D':('molded tantalum (MnO2) chip, standard industrial grade',1e3,125,'https://datasheet.lcsc.com/datasheet/pdf/dfd4786115ae0394a0c41da18dec104c.pdf?productCode=C962577',MOLDED),
    'T58':('tantalum polymer chip, leadframeless molded',1,105,'https://www.ttieurope.com/content/dam/tti-europe/manufacturers/vishay/resources/T58-Datasheet.pdf',
           {'MM':(1.6,.85,'0.9'),'M0':(1.6,.85,'1.0'),'W9':(2.,1.25,'0.9'),'W0':(2.,1.25,'1.0'),'A0':(3.2,1.6,'1.0'),'AA':(3.2,1.6,'1.8'),'B0':(3.5,2.8,'1.0'),'BB':(3.5,2.8,'2.0')}),
}
INCHES = {'1608':'0603','2012':'0805','3216':'1206','3528':'1411','6032':'2312','7343':'2917','7361':'2924'}
VMAX = r'After application of rated voltage applied to capacitors for 5 min .{0,140}?leakage current at 25 °C is not more than 0.01 CV'
SHEETS |= {k:dict(maker='Vishay',tech='tantalum polymer' if k=='T58' else 'tantalum',kind=v[0],file=f'vishay-{k}.pdf',no_curve=False,
                  expect=('-55 °C to +105 °C',) if k=='T58' else ('1.0 at +25 °C; 0.9 at +85 °C; 0.4 at +125 °C','-55 °C to +125 °C','10 times the value listed','12 times the value listed')) for k,v in VISHAY.items()}


def vishay_rows(key,pdf):
    """Rows of "Standard Ratings"; a part sold in both tolerances gives two, +-10 % first."""
    found,lost,volts,done = [],[],None,set()
    for n,p in enumerate(pages(pdf),1):
        for line in map(flat,p.splitlines()):
            h = re.search(r'([\d.]+) V ?DC AT \+85 °C[;,] ([\d.]+) V ?DC AT \+1[02]5 °C',line)
            volts = (float(h[1]),float(h[2])) if h else volts
            m = re.search(rf'(?<!\S){key}(?=[A-Z0-9]*\d{{3}})[A-Z0-9()]{{9,}}',line)
            if not m or volts is None:
                continue
            q = re.fullmatch(r' ?([\d.]+) ([A-Z][A-Z0-9]?)( \(1\))? \S+ ([\d.]+) ([\d.]+) ([\d.]+) ([\d.]+) ?',line)
            if not q:
                lost.append(line)
                continue
            if key=='T58' and q[3]:
                print(f'{key}: skipped, in development: {m[0]}')
                continue
            row = m[0].replace('293D','').replace('TR3','').replace('T58','')
            code = re.search(r'(\d{3})(?:\(1\)|M|X0)(0\d\d|\dR\d)',row)
            if not code or float(code[2].replace('R','.'))!=volts[0] or abs(int(code[1][:2])*10.**int(code[1][2])/1e6-float(q[1]))>1e-6*float(q[1]):
                lost.append(line+'   (part number and row differ)')
                continue
            for tol in ('X9','X0') if '(1)' in m[0] and key=='293D' else ('K','M') if '(1)' in m[0] else ('',):
                pn = re.sub(r'\([23]\)','2TE3' if key=='293D' else 'C',m[0].replace('(1)',tol))
                if pn in done:
                    lost.append(line+'   (second row of this part number)')
                    continue
                done.add(pn)
                found.append(dict(row=m[0],pn=pn,page=n,cap=float(q[1]),V=volts[0],vc=volts[1],size=q[2],lc=float(q[4]),df=float(q[5]),esr=float(q[6]),ripple=float(q[7]),tol=10 if tol in ('X9','K') else 20,twin=bool(tol)))
    return found,lost


POWER = r'MAXIMUM PERMISSIBLE POWER DISSIPATION AT \+25 °C \(W\) IN FREE AIR'


def vishay_doubts(key,r,pdf,esr,doubts):
    """(ESR in mohm, ripple current in A) to use for a row of a MnO2 sheet: the ESR must be the one in the part number (TR3), and
    ripple^2 x ESR the power limit of the case. A row that fails either goes to `doubts` with what was used."""
    amps,page = r['ripple'],page_of(pdf,POWER)
    code = re.search(r'(\d{4}|\d+R\d+)$',r['row']) if key=='TR3' else None
    named = code and float(code[1].replace('R','.'))*(1e3 if 'R' in code[1] else 1)
    limit = float(re.search(rf"(?<!\S){r['size']} (0\.\d+)",flat(pages(pdf)[page-1]).split('(W) IN FREE AIR',1)[1])[1])
    most = lambda e:float(f'{(limit/e*1e3)**.5:.2g}')
    at = [f'ripple_current_100kHz_{t}C_A' for t in (25,85,125)]
    said = f"p. {r['page']} \"Standard Ratings\" prints {esr/1e3:g} ohm and {amps:g} A at 25 °C"
    rule = f"p. {page} allows {limit:g} W in case {r['size']}"
    if named and abs(named/esr-1)>.01:
        page_of(pdf,r'ESR in mΩ')
        if abs(amps/most(esr)-1)>.15:
            raise ValueError('ESR, ripple current and power limit disagree in more than one way')
        doubts.append(dict(kind='document',keys=['esr_100kHz_mohm',*at],says=f"{said}; the part number ends in {code[1]}, which p. 1 defines as the ESR in mohm. {rule}: {most(named):g} A at {named/1e3:g} ohm.",
                           used=f'{named/1e3:g} ohm of the part number and {most(named):g} A from the power limit; ask the maker before relying on either.'))
        return sig(named),most(named)
    if amps>1.15*most(esr):
        doubts.append(dict(kind='document',keys=['esr_100kHz_mohm',*at],says=f"{said}, together {amps**2*esr/1e3:.2g} W; {rule}, that is {most(esr):g} A at this ESR.",used=f'the printed ESR, and {most(esr):g} A from the power limit instead of the printed current.'))
        return esr,most(esr)
    if amps<most(esr)/1.15:
        doubts.append(dict(kind='document',keys=at,says=f"{said}, together {amps**2*esr/1e3:.2g} W; {rule}, that is {most(esr):g} A at this ESR.",used='the printed current, the lower of the two.'))
    return esr,amps


def vishay_facts(key,r,pdf,put,notes,gaps):
    words,unit,hi,url,cases = VISHAY[key]
    pn,V,cap,tol,poly = r['pn'],r['V'],r['cap'],r['tol'],key=='T58'
    row = f"p. {r['page']} \"Standard Ratings\", row {r['row']}"
    chars = 0 if poly else page_of(pdf,VMAX)
    perf = f"p. {page_of(pdf,'PERFORMANCE CHARACTERISTICS ITEM')} \"Performance Characteristics\"" if poly else f'p. {chars} "Typical Performance Characteristics"'
    put('capacitance_uF',('' if poly else '120 Hz, 25 °C; ')+'limits computed as nominal x (1 +- tolerance)',row,'computed',min=sig(cap*(1-tol/100)),typ=cap,max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct','tolerance code of the part number',f"p. {page_of(pdf,'ORDERING INFORMATION')} \"Ordering Information\"",min=-tol,max=tol)
    put('rated_V','rated voltage up to 85 °C',row,max=V)
    put('category_V',f'category voltage at {hi} °C',f"p. {r['page']} heading of the group",max=r['vc'])
    if poly:
        page_of(pdf,r'Surge voltage 85 °C, 1000 successive test cycles at 1.3 of')
        put('surge_V','surge test, 1.3 x rated voltage at 85 °C, 1000 cycles through 1 kohm',perf,'computed',max=sig(1.3*V))
        page_of(pdf,rf'(?<!\d){V:.1f}|{V:g} .{{0,3}}{.8*V:.1f}')
    else:
        hits = {}
        for m in re.finditer(r'(?<![\d.])([\d.]+)(?: \((\d)\))? ([\d.]+) ([\d.]+) ([\d.]+)(?= )',flat(pages(pdf)[chars-1]).split('CATEGORY VOLTAGE SURGE VOLTAGE',1)[1].split('Recommended',1)[0]):
            hits[float(m[1]),m[2]] = [float(x) for x in m.groups()[2:]]
        s85,cat,s125 = hits[V,('4' if cap>=33 else '3') if V==35 else '1' if V==50 and cap>=15 else '2' if V==75 else None]
        if cat!=r['vc']:
            raise ValueError(f"category voltage {r['vc']} V over the group, {cat} V in the characteristics")
        put('surge_V','surge voltage at 85 °C',perf,max=s85)
        put('surge_125C_V','surge voltage at 125 °C',perf,max=s125)
    front = 'p. 1 "Performance / Electrical Characteristics"'
    put('temperature_min_C','operating temperature',front,min=-55)
    put('temperature_max_C','operating temperature, at a reduced voltage above 85 °C',front,max=hi)
    put('rated_temperature_C','highest temperature at the rated voltage',front,max=85)
    put('dissipation_factor_fraction','120 Hz, 25 °C',row,max=sig(r['df']/100))
    esr,amps,doubts = sig(r['esr']*unit),r['ripple'],[]
    if not poly:
        esr,amps = vishay_doubts(key,r,pdf,esr,doubts)
    named,rated = (esr==sig(r['esr']*unit)),(amps==r['ripple'])
    put('esr_100kHz_mohm','100 kHz, 25 °C',row if named else row+'; part number code: p. 1 "Ordering Information"',max=esr)
    derate = ((45,1.),(55,.8),(85,.6),(105,.4)) if poly else ((25,1.),(85,.9),(125,.4))
    where = f"p. {page_of(pdf,'45 °C 1.0 55 °C 0.8 85 °C 0.6 105 °C 0.4')} derating factors" if poly else perf
    for at,k in derate:
        put(f'ripple_current_100kHz_{at}C_A',f'100 kHz, {at} °C, rms'+('' if rated else '; from the power limit of the case and the ESR')+('' if k==1 else f'; {k:g} x the value at {derate[0][0]} °C'),row+f'; temperature: {where}'+('' if rated else f"; power limit p. {page_of(pdf,POWER)}"),None if k==1 and rated else 'computed',max=sig(k*amps))
    put('leakage_current_uA','25 °C' if poly else 'rated voltage, after 5 minutes through 1 kohm, 25 °C',row,max=r['lc'])
    life = page_of(pdf,r'Life test at \+85 °C 1000 h application of rated voltage at 85 °C')
    put('endurance_s','1000 h, rated voltage at 85 °C'+('' if poly else ', or 2/3 of the rated voltage at 125 °C'),f'p. {life} life test',min=3.6e6)
    page_of(pdf,f"Moisture sensitivity level {3 if poly else 1}",True)
    put('msl_count','moisture sensitivity level','p. 1 "Features"',typ=3 if poly else 1)
    case,dims = r['size'],cases[r['size']]
    at = page_of(pdf,'DIMENSIONS in inches')
    metric = re.search(rf'(?<!\S){case} (\d{{4}}-\d\d)(?!\S)|(?<!\S)(\d{{4}}-\d\d) {case}(?!\S)',flat(pages(pdf)[at-1]))
    if metric:
        metric = metric[1] or metric[2]
    else:           # the row is broken over three lines: the EIA size stands on the line of the case
        metric = next(m[1] for l in pages(pdf)[at-1].splitlines() if (m := re.match(rf' *{case} +(\d{{4}}-\d\d)',l)))
    high = float(dims[2]) if poly else sig(dims[2]+dims[3])
    where = f'p. {at} "Dimensions", case {case}'
    put('body_thickness_mm','' if not poly else 'maximum',where,**(dict(max=high) if poly else dict(min=sig(dims[2]-dims[3]),typ=dims[2],max=high)))
    pad_page = [n for n,p in enumerate(pages(pdf),1) if re.search(r'\(NOM\.\)',p) and 'PAD DIMENSIONS' in p][0]
    pad = re.search(rf"(?<!\S){case}(?: / \w\w)? 0\.\d+ \[([\d.]+)\] 0\.\d+ \[([\d.]+)\] 0\.\d+ \[([\d.]+)\] 0\.\d+ \[([\d.]+)\]|(?<!\S)\w\w / {case} 0\.\d+ \[([\d.]+)\] 0\.\d+ \[([\d.]+)\] 0\.\d+ \[([\d.]+)\] 0\.\d+ \[([\d.]+)\]",flat(pages(pdf)[pad_page-1]))
    w,l,gap,over = [float(x) for x in pad.groups() if x]
    if abs(gap+2*l-over)>.011:
        raise ValueError(f'pads of case {case}: {gap} + 2 x {l} is not {over}')
    c = sig((gap+l)/2)
    package = dict(name=f"{INCHES[metric[:4]]} ({metric} metric, Vishay case {case}"+(', bottom terminals)' if poly else ')'),body_mm=[*dims[:2],high],pins={'1':'anode (+), polarity bar' if poly else 'anode (+), polarity band','2':'cathode (-)'},
                   lands_mm=[[1,-c,0,l,w],[2,c,0,l,w]],src='sheet',loc=f"{where}; body height: the maximum; pads p. {pad_page} \"Pad Dimensions\": A {w:g} (minimum), B {l:g}, C {gap:g}, D {over:g} mm; pin 1 is the anode by this record")
    curves = page_of(pdf,'IMPEDANCE AND ESR VS. FREQUENCY')
    notes.append(f'The sheet shows typical curves of impedance and ESR over frequency for a few parts only (p. {curves}); they are not read into this record.')
    if poly:
        notes += [f"The power limit behind the ripple current is headed 25 °C on p. {page_of(pdf,'MAXIMUM PERMISSIBLE POWER DISSIPATION AT .25 °C')}, the guide in the same file gives it for 45 °C (p. {page_of(pdf,'P= power dissipation in W at .45 °C|power dissipation in W at .45 °C')}).",
                  f"The sheet recommends to use at most {next(float(m[1]) for m in re.finditer(rf'(?m)^ *{V:.1f} +([0-9.]+) *$|^ *{V:g} +([0-9.]+) *$',pages(pdf)[r['page']-1]) if m[1]) if V<9 else .8*V:g} V below 85 °C (p. {r['page']})."]
    else:
        notes.append(f"Leakage current: at most 10 times the listed value at 85 °C and 12 times at 125 °C (p. {page_of(pdf,'12 times the value listed')}).")
        if key=='TR3':
            page_of(pdf,'allow delta ESR of 1.25 times the datasheet limit after mounting')
            notes.append('The ESR may rise to 1.25 times the limit after mounting (p. 1).')
        rails = [(float(a),float(b)) for a,b in re.findall(r'(?m)^[^\n\d]*?(3\.3|5|10|12|15|24|28|32) {8,}([\d.]+)(?: or series configuration)? *$',pages(pdf)[chars-1])]
        fit = [a for a,b in rails if b==V]
        if fit:
            notes.append(f'The sheet recommends this rating for a {max(fit):g} V rail (p. {chars}).')
    date = re.search(r'Revision: (\d\d-\w{3}-\d\d(?:\d\d)?)',pages(pdf)[0])[1]
    doc = re.search(r'Document Number: (\d+)',pages(pdf)[0])[1]
    other = pn.replace('X9','X0') if key=='293D' else pn[:7]+'M'+pn[8:]
    return dict(pn=pn,variants=[other+' (+-20 %)'] if r['twin'] and tol==10 else [],tol=tol,package=package,family=f'Vishay {key} {words}',revision=f'Vishay {key} data sheet, document {doc}, {date}',url=url,ambiguities=doubts)


FACTS = {k:poscap_facts if k in POSCAP else vishay_facts if k in VISHAY else avx_facts for k in SHEETS}
ROWS = {k:poscap_rows if k in POSCAP else vishay_rows if k in VISHAY else avx_rows for k in SHEETS}


def file_of(key,cache):
    return Path(cache)/SHEETS[key].get('file',f'avx-{key}.pdf')


def record(key,r,cache):
    s = SHEETS[key]
    pdf = file_of(key,cache)
    for e in s['expect']:
        page_of(pdf,e,True)
    P,gaps,notes = {},[],[]
    def put(k,cond,loc,method=None,**v):
        P[k] = dict(**{a:b if k=='msl_count' else float(b) for a,b in v.items()},cond=cond,src='sheet',loc=loc,**({'method':method} if method else {}))
    got = FACTS[key](key,r,pdf,put,notes,gaps)
    notes = [n for n in notes if n]+['Generated by partgen_tantalum.py; the sheet gives no curve of impedance or ESR over frequency for this part.' if s.get('no_curve',True) else 'Generated by partgen_tantalum.py.']
    main = max((k for k in P if k.startswith('ripple_current_')),key=lambda k:P[k]['max'],default=None)
    ripple = f"{P[main]['max']:g} A ripple at {main.split('_')[2]}, {main.split('_')[3][:-1]} °C, " if main else ''
    esr = f"{P['esr_100kHz_mohm']['max']:g} mohm ESR at 100 kHz, " if 'esr_100kHz_mohm' in P else ''
    hot = f" ({P['category_V']['max']:g} V at {P['temperature_max_C']['max']:g} °C)" if 'category_V' in P and P['category_V']['max']!=P['rated_V']['max'] else ''
    return dict(schema=partlib.SCHEMA,mpn=got['pn'],manufacturer=s['maker'],**{'class':'capacitor'},technology=s['tech'],status='research record',
                summary=f"{got['family']}, {P['capacitance_uF']['typ']:g} uF +-{got['tol']} % {P['rated_V']['max']:g} V{hot}, {got['package']['name']}, {esr}{ripple}{P['endurance_s']['min']/3600:g} h",
                family=got['family'],**({'variants':got['variants']} if got['variants'] else {}),sources=[source(pdf,got['url'],got['revision'])],package=got['package'],params=P,
                **({'gaps':gaps} if gaps else {}),**({'ambiguities':got['ambiguities']} if got.get('ambiguities') else {}),notes=notes)


def spread(rows,n,have=()):
    """n rows far from each other in log C, log V, case and log ESR: always the row farthest from those taken (and from `have`)."""
    cases = sorted({r['size'] for r in rows})
    at = lambda r:(log(r['cap']),1.3*log(r['V']),1.*cases.index(r['size'])/max(1,len(cases)-1)*2,.7*log(r['esr']) if isinstance(r.get('esr'),float) else 0.)
    dist = lambda a,b: sum((x-y)**2 for x,y in zip(a,b))
    got = [r for r in rows if r in have]
    if not got and rows:
        mid = [sum(c)/len(rows) for c in zip(*map(at,rows))]
        got = [min(rows,key=lambda r:(dist(at(r),mid),r['row']))]
        n -= 1
    for _ in range(min(n,len(rows)-len(got))):
        got.append(max((r for r in rows if r not in got),key=lambda r:(min(dist(at(r),at(g)) for g in got),r['row'])))
    return got


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',choices=SHEETS)
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--spread',type=int,default=0)
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    ap.add_argument('--list',action='store_true')
    a = ap.parse_args(argv)
    found,lost = ROWS[a.series](a.series,file_of(a.series,a.cache))
    for line in lost:
        print(f'{a.series}: NOT MATCHED {flat(line)}')
    recs,failed = {},0
    for i,r in enumerate(found):
        try:
            rec = record(a.series,r,a.cache)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
            recs[i] = rec
        except (ValueError,KeyError,IndexError,TypeError,AttributeError) as e:
            failed += 1
            print(f"{r['row']}: FAILED {type(e).__name__} {e}")
    left = set(a.parts)-{rec['mpn'] for rec in recs.values()}
    good = [found[i] for i in recs]
    want = [found[i] for i,rec in recs.items() if rec['mpn'] in a.parts]
    if a.spread:
        want = spread(good,a.spread,want)
    elif not a.parts:
        want = good
    for i,rec in recs.items():
        if found[i] in want:
            if a.list:
                print(rec['summary'],'|',rec['mpn'])
            else:
                partlib.write(Path(a.out)/partlib.filename(rec['mpn']),rec)
    print(f'{a.series}: {len(found)} rows read, {len(want)} records, {len(lost)} lines not matched, {failed} failed'+(f'; not in the table: {sorted(left)}' if left else ''))
    return 1 if left else 0


if __name__=='__main__':
    sys.exit(main())
