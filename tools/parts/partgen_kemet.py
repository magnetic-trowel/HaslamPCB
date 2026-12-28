# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for KEMET capacitors and Yageo ceramics from the specification sheet of each part.

    python partgen_kemet.py CACHE_DIR PART [PART ...] [--out records/capacitor]

CACHE_DIR holds the sheet https://search.kemet.com/component-documentation/download/specsheet/<PART> as <PART>.pdf and the family sheets
of FAMILY (https://content.kemet.com/datasheets/<name>.pdf) as <name>.pdf, fetched beforehand; the modification day of a file is its day
of retrieval. Page 1 gives the ratings and dimensions; the pictures on pages 2 and 3 give |Z|, ESR and the capacitance changes
(ksimplot.py). Lands and, for tantalum with MnO2, the endurance come from the family sheet. Yageo parts (CC...) have a sheet of the same
form on the same site (pictures by Y-SIM); no family sheet is read for them, their records have no lands. Needs pdftotext and pdfimages (poppler).
"""
import argparse
import datetime
import hashlib
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import _haslam  # noqa: F401
import capesl
import figcurves
import ksimind
import ksimplot
from haslam.parts import library as partlib
from partgen_murata import sig,TWO_ENDS
from partgen_samsung import BIAS,hertz,number

SHEET = 'https://search.kemet.com/component-documentation/download/specsheet/'
# series on the sheet: (technology, words for the family, family sheet or None, page of its land table, page of its endurance test)
SERIES = {
    'T491':('tantalum','tantalum (MnO2)','KEM_T2005_T491',15,3),
    'T494':('tantalum','tantalum (MnO2), industrial grade','KEM_T2008_T494',14,3),
    'T510':('tantalum','tantalum (MnO2), multiple anode, low ESR','KEM_T2014_T510',7,3),
    'T495':('tantalum','tantalum (MnO2), low ESR','KEM_T2009_T495',20,3),
    'T520':('tantalum polymer','tantalum polymer','KEM_T2076_T52X-530',37,None),
    'T521':('tantalum polymer','tantalum polymer, high voltage','KEM_T2076_T52X-530',37,None),
    'T523':('tantalum polymer','tantalum polymer, facedown terminals, large case','KEM_T2076_T52X-530',37,None),
    'T527':('tantalum polymer','tantalum polymer, facedown terminals','KEM_T2076_T52X-530',37,None),
    'T529':('tantalum polymer','tantalum polymer, facedown terminals, small case','KEM_T2076_T52X-530',37,None),
    'T525':('tantalum polymer','tantalum polymer, 125 °C','KEM_T2076_T52X-530',37,None),
    'T530':('tantalum polymer','tantalum polymer, high capacitance','KEM_T2076_T52X-530',37,None),
    'T591':('tantalum polymer','tantalum polymer, high humidity','KEM_T2073_T59X',22,4),
    'T598':('tantalum polymer','tantalum polymer, automotive, 125 °C','KEM_T2073_T59X',22,4),
    'T599':('tantalum polymer','tantalum polymer, automotive, 150 °C','KEM_T2073_T59X',22,4),
    'T499':('tantalum','tantalum (MnO2), automotive, 175 °C','KEM_T2054_T499_AUTO',8,3),
    'A700':('aluminium polymer','aluminium polymer chip',None,None,None),
    'A768':('aluminium polymer','aluminium polymer can, surface mount',None,None,None),
    'A750':('aluminium polymer','aluminium polymer, radial leads',None,None,None),
    'EDK':('aluminium electrolytic','aluminium electrolytic can, surface mount',None,None,None),
    'EXV':('aluminium electrolytic','aluminium electrolytic can, surface mount',None,None,None),
    'ESH':('aluminium electrolytic','aluminium electrolytic, radial leads',None,None,None),
    'ESK':('aluminium electrolytic','aluminium electrolytic, radial leads',None,None,None),
    'ESX':('aluminium electrolytic','aluminium electrolytic, radial leads',None,None,None),
    'SMD Comm C0G':(None,'C0G multilayer ceramic capacitor','KEM_C1003_C0G_SMD',12,None),
    'SMD Comm C0G HV':(None,'C0G multilayer ceramic capacitor, high voltage','KEM_C1009_C0G_HV_SMD',12,None),
    'SMD Comm X7R HV':(None,'X7R multilayer ceramic capacitor, high voltage','KEM_C1010_X7R_HV_SMD',9,None),
    'SMD Auto C0G':(None,'C0G multilayer ceramic capacitor, automotive grade',None,None,None),
    'SMD Auto X7R':(None,'X7R multilayer ceramic capacitor, automotive grade',None,None,None),
    'SMD Auto X7R HV':(None,'X7R multilayer ceramic capacitor, high voltage, automotive grade',None,None,None),
    'SMD Comm X7R Flex':(None,'X7R multilayer ceramic capacitor, flexible termination',None,None,None),
    'SMD Comm X8R HT150C':(None,'X8R multilayer ceramic capacitor, 150 °C',None,None,None),
    'SMD Auto X8R HT150C':(None,'X8R multilayer ceramic capacitor, 150 °C, automotive grade',None,None,None),
    'ESD SMD Auto C0G':(None,'C0G multilayer ceramic capacitor for ESD, automotive grade',None,None,None),
    'SMD Comm U2J':(None,'U2J multilayer ceramic capacitor',None,None,None),
    'SMD Comm X5R':(None,'X5R multilayer ceramic capacitor','KEM_C1006_X5R_SMD',9,None),
    'SMD Comm X7R':(None,'X7R multilayer ceramic capacitor','KEM_C1002_X7R_SMD',12,None),
}
CLASS1 = ('C0G','U2J')
# change of capacitance (%) at a voltage k times that of -20 %, the same for the bias pictures of all KEMET class 2 ceramics
ONE_SHAPE = ((.5,-5.),(1.25,-35.6),(1.5,-46.3),(2.,-59.6),(3.,-73.))
# series whose family sheet has no nominal lands for them: what it says instead
NO_LANDS = {'T523':'the land table of the family sheet covers T520, T521, T525 and T530, not T523',
            **dict.fromkeys(('T527','T529'),'the family sheet (p. 38) gives ranges of the land dimensions for these series, no nominal ones')}
INCH = {'2012':'0805','3216':'1206','3528':'1411','6032':'2312','7343':'2917','7360':'2924'}
# nH at 100 MHz that the pictures of the ordinary tantalum and polymer chips of a case mean, least and largest
SIMULATED = {'B':(1.16,1.39),'D':(1.45,1.57),'V':(1.42,2.07),'X':(1.72,2.07)}
# nH just above resonance that Yageo's pictures reaching beyond 200 MHz mean for its ceramics of a case, least and largest. Its pictures from
# 20 Hz to about 120 MHz (larger capacitances) mean 0.5 to 3.8 nH for the same cases: a chip has no such inductance, it must be that of the fixture
YAGEO_ESL = {'0201':(.12,.28),'0402':(.18,.46),'0603':(.26,.43),'0805':(.24,.46),'1206':(.36,.81),'1210':(.40,.41),'1812':(.49,.92)}
# tantalum families: page of the performance table (capacitance at 120 Hz), surge voltage (factor on the rated one at 85 C and its page, or
# the page of the table of surge voltages), whether that table gives the leakage voltage
MEASURED = {'KEM_T2005_T491':(2,(1.32,3),True),'KEM_T2009_T495':(2,(1.32,3),True),'KEM_T2008_T494':(2,(1.32,3),True),'KEM_T2014_T510':(2,(1.32,3),True),'KEM_T2054_T499_AUTO':(2,(1.32,3),True),'KEM_T2076_T52X-530':(4,36,False),'KEM_T2073_T59X':(3,21,True)}
# endurance test of a family where it is not 85 C at the rated voltage or 125 C at 2/3 of it, and the hot end of its surge test
HOT = {'KEM_T2054_T499_AUTO':(r'175°C at 1/2 rated voltage, 2,000 hours','2000 h at 175 °C and 1/2 rated voltage',150),
       'KEM_T2073_T59X':(r'(?s)1\.0 Rated Voltage.*?2/3 Rated Voltage for ≥ 125°C rating PN.*?Time: 2,000 Hours','2000 h at 105 °C and rated voltage, or at the highest temperature and 2/3 rated voltage',None)}
INVISIBLE = dict.fromkeys(map(ord,'​‌‍⁠﻿'))
FARAD = {'pF':1e-6,'nF':1e-3,'uF':1.}


def words(pdf,page,x,w,y=0,h=842):
    r = subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),*(str(v) for k,v in zip('xyWH',(x,y,w,h)) for v in ('-'+k,v)),str(pdf),'-'],check=True,capture_output=True)
    return r.stdout.decode('utf-8').translate(INVISIBLE)


def table(text):
    """{name: value} of a two-column table; a line without a name continues the value above it."""
    out,key = {},None
    for line in text.splitlines():
        m = re.match(r'(\S.*?)\s{2,}(\S.*)$',line)
        if m:
            key = m[1].strip()
            if key in out:
                raise ValueError(f'{key} twice')
            out[key] = m[2].strip()
        elif line.startswith('     ') and line.strip() and key:
            out[key] += ' '+line.strip()
        elif line.strip():
            key = None
    return out


def size(text):
    """'1.8mm +/-0.1mm' -> {min, typ, max}; MAX, MIN and REF as printed."""
    m = re.fullmatch(r'([\d.]+)mm(?: \+/-([\d.]+)mm)?( MAX| MIN| REF| NOM)?',text)
    if not m or not (m[2] or m[3]):
        raise ValueError(f'dimension {text}')
    v = float(m[1])
    if m[2]:
        return dict(min=sig(v-float(m[2])),typ=v,max=sig(v+float(m[2])))
    return {{' MAX':'max',' MIN':'min'}.get(m[3],'typ'):v}


# the ink of a picture's title (rows 0 to 27, cut to its edges), SHA-1: what the picture shows
TITLES = {'de94c200':'impedance','47d1e66d':'inductance','54497cf2':'bias','c48f6328':'temperature','6c283072':'ac'}


def title(im):
    ink = im[:28].mean(2)<128
    y,x = np.where(ink)
    return TITLES.get(hashlib.sha1(np.packbits(ink[y.min():y.max()+1,x.min():x.max()+1]).tobytes()).hexdigest()[:8]) if len(y) else None


def plots(pdf):
    """{title: picture} of the pictures used here."""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['pdfimages','-png',str(pdf),d+'/i'],check=True,capture_output=True)
        found = [np.asarray(im.convert('RGB')) for f in sorted(Path(d).glob('i-*.png')) for im in [Image.open(f)] if im.size==(640,480)]
    named = [(title(im),im) for im in found]
    out = {k:im for k,im in named if k}
    if found and not out or len(out)!=sum(k is not None for k,_ in named):
        raise ValueError(f'titles of {len(found)} pictures')
    return out


def record(part,cache):
    cache = Path(cache)
    pdf = cache/f'{part}.pdf'
    raw = pdf.read_bytes()
    stamp = lambda p:datetime.date.fromtimestamp(p.stat().st_mtime).isoformat()
    yageo = part.startswith('CC')
    maker = 'Yageo' if yageo else 'KEMET'
    head = words(pdf,1,300,320,0,110)
    if part not in head.split():
        raise ValueError('not the sheet of this part')
    right,left = words(pdf,1,300,320,100,480),words(pdf,1,0,300,280,400)
    spec = {**table(right.split('Specifications')[0]),**table(right.split('Specifications',1)[1])}
    dims = table(left.split('Dimensions',1)[1].split('Packaging Specifications')[0])
    made, = re.findall(r'Generated (\d+/\d+/\d{4})',words(pdf,1,0,600))
    src = [dict(id='spec',kind='datasheet',url=SHEET+part,retrieved=stamp(pdf),sha256=hashlib.sha256(raw).hexdigest(),revision=f'{"Yageo" if yageo else "KEMET (YAGEO)"} specification sheet of {part}, "Generated {made}"')]
    series = spec['Series']
    if yageo:                                               # series "CC", "CC X7R", "CC NPO", "CC HV"
        if series!='CC' and not series.startswith('CC '):
            raise ValueError(f'series {series}')
        tech,kind,family,land_page,life_page = None,spec['Temp. Coefficient']+' multilayer ceramic capacitor',None,None,None
    else:
        tech,kind,family,land_page,life_page = SERIES[series]
    if family:
        f = cache/f'{family}.pdf'
        fam = [subprocess.run(['pdftotext','-layout','-f',str(p),'-l',str(p),str(f),'-'],check=True,capture_output=True).stdout.decode() if p else '' for p in (land_page,life_page)]
        rev = re.search(r'('+re.escape(family[4:].replace('_SMD',''))+r' (?:\([\d-]+\)|• [\d/]+)|'+family[4:9]+r'_\S+(?: High Voltage)? (?:\([\d-]+\)|• [\d/]+))',fam[0])
        src.append(dict(id='family',kind='datasheet',url=f'https://content.kemet.com/datasheets/{family}.pdf',retrieved=stamp(f),sha256=hashlib.sha256(f.read_bytes()).hexdigest(),revision=f'KEMET family data sheet {rev[1]}'))
    P,C,gaps,notes,ambiguities,power_limit = {},{},[],[],[],None
    put = lambda key,name,cond='',method=None,**v:P.__setitem__(key,dict(**v,cond=cond,src='spec',loc=f'p. 1 Specifications "{name}"',**({'method':method} if method else {})))

    v,unit = re.fullmatch(r'([\d,.]+) (pF|nF|uF)',spec['Capacitance']).groups()
    cap = float(v.replace(',',''))*FARAD[unit]
    tol,per = re.fullmatch(r'(?:\+/-)?([\d.]+) ?(%|pF)',spec['Tolerance']).groups()
    tol = float(tol) if per=='%' else sig(100*float(tol)*1e-6/cap)
    at = spec.get('Measurement Condition')
    at = f'{at}, no DC bias' if at else 'test frequency not on the sheet'
    if tech and family:
        page,_,rule = MEASURED[family]
        said = re.sub(r'\s+',' ',subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(cache/f'{family}.pdf'),'-'],check=True,capture_output=True).stdout.decode())
        if 'µF at 120 Hz/25°C' not in said.replace('μ','µ') or rule and 'at rated voltage after 5 minutes' not in said:
            raise ValueError('measuring conditions of the family')
        at = f'120 Hz, 25 °C (family sheet p. {page})'
    put('capacitance_uF','Capacitance", "Tolerance',at+'; limits computed as nominal x (1 +- tolerance)','computed',min=sig(cap*(1-tol/100)),typ=sig(cap),max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct','Tolerance',at,min=-tol,max=tol)
    lo,hi = map(float,re.fullmatch(r'(-\d+)/\+(\d+)°C',spec['Temperature Range']).groups())
    volts = re.findall(r'([\d.]+) VDC(?: \(([^)]*)\))?',spec['Voltage DC'].replace(',',''))
    rated = float(volts[0][0])
    put('rated_V','Voltage DC','rated DC voltage'+(f' up to {volts[0][1][:-1]} °C' if volts[0][1] else ''),max=rated)
    for v,c in volts[1:]:
        if c=='Surge':
            put('surge_V','Voltage DC','surge voltage; its duration is not on the sheet',max=float(v))
        elif c==f'{hi:.0f}C':
            put('category_V','Voltage DC',f'highest DC voltage at {hi:g} °C',max=float(v))
        elif re.fullmatch(r'\d+C',c):
            put(f'category_{c}_V','Voltage DC',f'highest DC voltage at {c[:-1]} °C',max=float(v))
        else:
            raise ValueError('voltage '+spec['Voltage DC'])
    put('temperature_min_C','Temperature Range','operating temperature',min=lo)
    put('temperature_max_C','Temperature Range','operating temperature'+('; at reduced voltage above '+volts[0][1][:-1]+' °C' if 'category_V' in P else ''),max=hi)
    if tech and family and 'surge_V' not in P:
        factor = MEASURED[family][1]
        factor,page = (factor,factor[1]) if isinstance(factor,tuple) else (None,factor)
        hot = HOT[family][2] if family in HOT else 125
        lines = subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(cache/f'{family}.pdf'),'-'],check=True,capture_output=True).stdout.decode()
        if factor:
            if not re.search(r'85°C, 1\.32 x rated voltage 1,000 cycles',lines) or f'{hot}°C, 1.2 x rated voltage' not in lines:
                raise ValueError('surge test')
            P['surge_V'] = dict(max=sig(factor[0]*rated),cond=f'surge test voltage, 1.32 x rated at 85 °C, 1000 cycles; at {hot} °C the test uses 1.2 x rated',src='family',loc=f'p. {page} Qualification "Surge Voltage"',method='computed')
        else:
            row = re.search(rf'^\s*{rated:g}\s+([\d.]+)\s+(?:[-–]+|([\d.]+)\s+([\d.]+))(?:\s+(?:[-–]+|[\d.]+)){{0,2}}\s*$',lines,re.M)
            if not row:
                raise ValueError(f'no surge row for {rated:g} V')
            if hi>=125 and row[2] and abs(P.get('category_V',{}).get('max',float(row[2]))/float(row[2])-1)>.02:         # 16.75 V is printed as 16.8 V too
                ambiguities.append(dict(kind='document',keys=['category_V','surge_125C_V'],says=f"The specification sheet gives {P['category_V']['max']:g} V at {hi:g} °C (p. 1), the family sheet {float(row[2]):g} V as category voltage for {rated:g} V rated, with the surge voltage {float(row[3]):g} V (p. {page}).",
                                        used='each as printed; the surge voltage belongs to the lower category voltage.'))
            once = re.search(r"For B case PN's with capacitance ≥ 10\s*µF and voltage ≥ 25, test voltage is 1\.15\s*Vr",re.sub(r'\s+',' ',fam[1])) if family=='KEM_T2073_T59X' and part[4]=='B' and cap>=10 and rated>=25 else None
            if once:
                ambiguities.append(dict(kind='document',keys=['surge_V'],says=f"The family sheet gives {float(row[1]):g} V as surge voltage for {rated:g} V rated (p. {page}), but tests case B parts of 10 uF or more and 25 V or more at 1.15 x the rated voltage only, that is {1.15*rated:g} V (p. {life_page} footnote 6).",
                                        used=f'the value of the table, {float(row[1]):g} V; only {1.15*rated:g} V is backed by a test.'))
            if series in ('T527','T529'):
                notes.append('The surge test of the family sheet (p. 6) uses 1.16 x the rated voltage for this series above 20 V and 1.27 x at 6 V, less than the table on p. 36.')
            P['surge_V'] = dict(max=float(row[1]),cond='peak surge voltage, -55 to 105 °C, 1000 cycles through 33 ohm; not for periodic charging',src='family',loc=f'p. {page} "Surge Voltage", row {rated:g} V')
            if hi>=125 and row[3]:
                P['surge_125C_V'] = dict(max=float(row[3]),cond='peak surge voltage up to 125 °C, 1000 cycles through 33 ohm; not for periodic charging',src='family',loc=f'p. {page} "Surge Voltage", row {rated:g} V, "Category Surge Voltage"')
    if 'Rated Temperature' in spec:
        put('rated_temperature_C','Rated Temperature','highest temperature at the rated voltage' if 'category_V' in P else '',max=float(spec['Rated Temperature'][:-2]))

    if (tech or '').startswith('tantalum'):
        m, = re.findall(r'(?m)^ *MSL +(\S+) *$',words(pdf,1,300,320,0,480))
        P['msl_count'] = dict(typ=int(m),cond='moisture sensitivity level',src='spec',loc='p. 1 "MSL"')
        if family=='KEM_T2076_T52X-530' and series in ('T527','T529') and 'ESR' in spec:
            text = subprocess.run(['pdftotext','-layout','-f','35','-l','35',str(cache/f'{family}.pdf'),'-'],check=True,capture_output=True).stdout.decode()
            if 'Maximum Power Dissipation (Pmax) mWatts at 45°C' not in text:
                raise ValueError('power limits of the family')
            limit = float(re.search(rf'(?m)^ +(?:I/)?{part[4]}(?:/S)? +\d{{4}}(?:-\d\d)? .*?(\d+) *$',text)[1])*1e-3
            power_limit = (limit,'p. 35 "Maximum Power Dissipation"')

    if 'Dissipation Factor' in spec:
        v,c = re.fullmatch(r'([\d.]+)%\s*(.*)',spec['Dissipation Factor']).groups()
        put('dissipation_factor_fraction','Dissipation Factor',re.sub(r'(\d)(Hz|C)\b',r'\1 \2',c).replace(' C',' °C') if c else 'frequency and temperature not on the sheet',max=sig(float(v)/100))
    elif tech:
        gaps.append(dict(key='dissipation_factor_fraction',reason='the specification sheet has no dissipation factor'))
    if tech:
        temp = lambda c:re.search(r'(\d+)°?C',c)[1]
        for v,u,c in re.findall(r'([\d.]+) (mOhms|Ohms) \(([^)]*)\)',spec.get('ESR','')):
            if '100kHz' not in c:
                raise ValueError('ESR '+spec['ESR'])
            put('impedance_100kHz_mohm' if c.startswith('Z') else 'esr_100kHz_mohm','ESR',f'100 kHz, {temp(c)} °C; the sheet gives no min/typ/max, read as the limit',max=sig(float(v)*(1 if u=='mOhms' else 1e3)))
        if 'ESR' not in spec:
            if 'Ohm' in right:
                raise ValueError('an impedance is on the sheet')
            gaps.append(dict(key='esr_100kHz_mohm',reason='the specification sheet gives no ESR and no impedance in ohm'))
        freq = None
        rip = re.findall(r'([\d,.]+) mA(?:mps)? \(([^)]*)\)',spec['Ripple Current'])
        if len(rip)!=spec['Ripple Current'].count('('):
            raise ValueError('ripple '+spec['Ripple Current'])
        for v,c in rip:
            f = re.search(r'(\d+k?Hz)',c)
            freq = f[1] if f else freq
            if not re.search(r'\d°?C',c):
                put(f'ripple_current_{freq}_A','Ripple Current',f"{re.sub(r'(k?Hz)',r' \1',freq)}, rms; the ambient temperature is not on the sheet",max=sig(float(v.replace(',',''))/1e3))
                gaps.append(dict(key='ripple_current_A',reason='the sheet gives the rated ripple current without its ambient temperature, see ripple_current_'+freq+'_A'))
                continue
            put(f'ripple_current_{freq}_{temp(c)}C_A','Ripple Current',f"{re.sub(r'(k?Hz)',r' \1',freq)}, {temp(c)} °C{', rms' if 'rms' in spec['Ripple Current'] else ''}",max=sig(float(v.replace(',',''))/1e3))
        if power_limit and 'esr_100kHz_mohm' in P:
            most = (power_limit[0]/P['esr_100kHz_mohm']['max']*1e3)**.5
            high = [k for k in P if k.startswith('ripple_current_') and P[k]['max']>1.15*most]
            if high:
                ambiguities.append(dict(kind='document',keys=['esr_100kHz_mohm',*high],says=f"The specification sheet gives {max(P[k]['max'] for k in high):g} A at {P['esr_100kHz_mohm']['max']:g} mohm (p. 1), that is {max(P[k]['max'] for k in high)**2*P['esr_100kHz_mohm']['max']:.0f} mW; the family sheet allows {1e3*power_limit[0]:.0f} mW in case {part[4]} (p. 35), that is {most:.3g} A.",
                                        used=f'{most:.3g} A, from the power limit.'))
                for k in high:
                    P[k] = dict(max=sig(most,3),cond=P[k]['cond']+'; from the power limit of the case and the ESR',src='family',loc=power_limit[1]+f', case {part[4]}',method='computed')
        v,c = re.fullmatch(r'([\d.,]+) uA \((\d+min \d+)°C\)',spec['Leakage Current']).groups()
        put('leakage_current_uA','Leakage Current',f"after {c.split('min ')[0]} min at {c.split('min ')[1]} °C; "+(f'at rated voltage (family sheet p. {MEASURED[family][0]})' if family and MEASURED[family][2] else 'the voltage is not on the sheet'+(' nor in the family sheet' if family else '')),max=float(v.replace(',','')))
        if 'Life' in spec:
            m = re.fullmatch(r'(\d+) Hrs(?: \((\d+)C\)| \((?P<after>.*)\))?',spec['Life'])
            put('endurance_s','Life',f"{m[1]} h"+(f' at {m[2]} °C' if m[2] else ('; after it '+m['after'] if m['after'] else '')+'; the temperature is not in this row (rated temperature '+spec['Rated Temperature']+')'),min=float(m[1])*3600)
        elif life_page:
            if part.startswith('T599X336M035'):
                raise ValueError('1000 h by a footnote of the family sheet')
            said,cond,_ = HOT.get(family,(None,'2000 h at 85 °C and rated voltage, or at 125 °C and 2/3 rated voltage',None))
            if said and not re.search(said,fam[1]) or not said and (not re.search(r'85°C at rated voltage, 2,000 hours',fam[1]) or not re.search(r'125°C at 2/3 rated voltage, 2,000 hours',fam[1])):
                raise ValueError('endurance test')
            if family=='KEM_T2073_T59X' and hi<125:             # the second half of the test is for parts rated to 125 °C or more
                cond = cond.split(', or at')[0]
            P['endurance_s'] = dict(min=7.2e6,cond=cond,src='family',loc=f'p. {life_page} Qualification "Endurance"')
        else:
            gaps.append(dict(key='endurance_s',reason='the specification sheet of this part has no row "Life"'))
        for t in (25,40):
            if f'Impedance Ratio at -{t}C' in spec:
                put(f'impedance_ratio_m{t}C_ratio',f'Impedance Ratio at -{t}C','the reference temperature and the frequency are not on the sheet',max=float(spec[f'Impedance Ratio at -{t}C']))
    else:
        if 'Endurance (% Rated voltage)' in spec:
            put('endurance_test_voltage_pct','Endurance (% Rated voltage)','life test voltage against the rated voltage; its time and temperature are not on the sheet',typ=float(spec['Endurance (% Rated voltage)'][:-1]))
        if 'Dielectric Withstanding Voltage' in spec:
            put('dielectric_strength_test_pct','Dielectric Withstanding Voltage',spec['Dielectric Withstanding Voltage']+' against the rated voltage','computed',typ=sig(100*float(spec['Dielectric Withstanding Voltage'].split()[0].replace(',',''))/rated))
        v,u = spec['Insulation Resistance'].split()
        how = 'test voltage and time not on the sheet'
        for page in range(1,20) if family else ():
            said = re.sub(r'\s+',' ',subprocess.run(['pdftotext','-layout','-f',str(page),'-l',str(page),str(cache/f'{family}.pdf'),'-'],check=True,capture_output=True).stdout.decode())
            m = re.search(r'(Rated voltage|500 VDC) applied for 120 ?± ?5 seconds at 25°C',said)
            if m or 'Insulation Resistance (IR) Limits Table' in said and 'Apply rated' in said and 'voltage for' in said and '120 seconds' in said:
                how = f"{m[1].replace('Rated','rated') if m else 'rated voltage'} for {'120 +-5' if m else '120'} s, 25 °C (family sheet p. {page})"
                break
        put('insulation_resistance_Mohm','Insulation Resistance',how,min=float(v)*{'MOhms':1,'GOhms':1e3}[u])
        name, = [k for k in spec if k.startswith('Capacitance Change with')] or ['']
        m = re.match(r'([\d.]+)%, (.*)',spec.get(name,''))
        if m:
            put('capacitance_change_temp_pct',name,f'{lo:g} to {hi:g} °C, relative to 25 °C and no DC bias',min=-float(m[1]),max=float(m[1]))
        if 'Aging Rate' in spec:
            put('aging_rate_pct','Aging Rate','loss per decade of hours',max=float(re.match(r'([\d.]+)%',spec['Aging Rate'])[1]))

    d = {k:size(v) for k,v in dims.items() if re.fullmatch('[A-Z]',k) and 'REF' not in v and re.fullmatch(r'([\d.]+)mm(?: \+/-([\d.]+)mm)?( MAX| MIN| NOM)?',v)}
    can = series in ('A768','EDK','EXV')
    lead = series in ('A750','ESH','ESK','ESX')
    pins = {'1':'anode (+)','2':'cathode (-)'}
    where = 'p. 1 Dimensions'
    if can or lead:
        D,L = d['D'],d['L']
        base = [D['typ'],D['typ']] if lead else [d['A']['typ'],d['B']['typ']] if 'A' in d and 'B' in d else [d['W']['typ'],d['H']['typ']]
        body = [*base,L.get('max',L['typ'])]
        name = f"SMD can {D['typ']:g} x {L['typ']:g} mm" if can else f"radial can {D['typ']:g} x {L['typ']:g} mm, {d['S']['typ']:g} mm pitch"
        rows = [('diameter',D),('height',L)]
        package = dict(name=name,body_mm=body,pins=pins,src='spec',loc=where+(' and drawing; the longer lead is the anode' if lead else '; no land pattern on the sheet, pin numbers are those of this record'))
        if lead:
            P['lead_pitch_mm'] = dict(**d['S'],cond='',src='spec',loc=where+' "S"')
    else:
        H = d.get('H') or d['T']
        body = [d['L']['typ'],d['W']['typ'],H.get('max',H.get('typ'))]
        rows = [('length',d['L']),('width',d['W']),('thickness',H)]
        if tech:
            case = part[4]
            row = family and re.search(r'^\s*'+case+r'\s*[12¹]?\s*\n?\s*(\d{4})[–-](\d\d)((?:\s+[\d.]+){15})\s*$',fam[0],re.M)
            if series in NO_LANDS:
                row = None
            elif family and not row:
                raise ValueError(f'no land row for case {case}')
            if row:
                w,l,s = (float(q) for q in row[3].split()[5:8])
                overall = float(row[3].split()[8])          # courtyard V1: pads and gap must fit into it
                if not 2*l+s<overall:
                    raise ValueError('land row')
                metric = row[1]
                lands = [[1,-sig((s+l)/2),0,l,w],[2,sig((s+l)/2),0,l,w]]
                package = dict(name=f'{INCH[metric]} ({metric}-{row[2]} metric, KEMET case {case})',body_mm=body,pins={'1':'anode (+), stripe end','2':'cathode (-)'},lands_mm=lands,src='family',
                               loc=f'p. {land_page} Table 2 Land Dimensions, density level B, case {case}: pad W {w:g}, L {l:g}, gap S {s:g} mm; body from the specification sheet p. 1; pin 1 is the anode by this record')
            else:
                metric = f"{10*body[0]:.0f}{10*body[1]:.0f}"
                package = dict(name=f'{INCH[metric]} ({metric} metric, KEMET case {case})',body_mm=body,pins=pins,src='spec',loc=where+'; '+NO_LANDS.get(series,'no land pattern on the sheet')+', pin numbers are those of this record')
        else:
            inch,metric = spec_case(dims)
        if not tech and not family:
            package = dict(name=f'{inch} ({metric} metric)',body_mm=body,pins=dict(TWO_ENDS),src='spec',loc=where+'; no land pattern on the sheet')
        elif not tech:
            row = re.search(r'^\s*'+inch+r'\s+'+metric+r'((?:\s+[\d.]+){15})\s*$',fam[0],re.M)
            if inch=='1210' and cap>=22:
                row = re.search(r'^\s*12101\s+3225((?:\s+[\d.]+){15})\s*$',fam[0],re.M)
            c,y,x,v1,_ = (float(q) for q in row[1].split()[5:10])
            if not 2*c+y<v1:
                raise ValueError('land row')
            package = dict(name=f'{inch} ({metric} metric)',body_mm=body,pins=dict(TWO_ENDS),lands_mm=[[1,-c,0,y,x],[2,c,0,y,x]],src='family',
                           loc=f'p. {land_page} Table 3 land pattern, density level B, size {inch}: pad centre C {c:g} from the middle, pad length Y {y:g}, width X {x:g} mm; body from the specification sheet p. 1')
    top = rows[-1][1]
    package['loc'] += '; body height: '+('the maximum' if 'max' in top else 'nominal, the sheet gives no maximum')
    for n,v in rows:
        P[f'body_{n}_mm'] = dict(**v,cond='',src='spec',loc=where)

    pic = plots(pdf)
    drawn = bool(pic)
    if 'impedance' in pic:
        got,err = ksimplot.read(pic['impedance'],'impedance')
        (fz,z),(fr,r) = got['dark'],got['light']
        f1 = 100. if fz[0]<120 else float(fz[0])
        c100 = 1e6/(2*np.pi*f1*float(np.exp(np.interp(np.log(f1*1.05),np.log(fz),np.log(z))))*1.05)
        if not .6<c100/cap<1.4:
            if not tech:
                raise ValueError(f'impedance at {f1:.3g} Hz means {c100:.3g} uF')
            notes.append(f'The picture "Impedance and ESR" does not belong to this part: |Z| at 100 Hz means {c100:.3g} uF against the rated {cap:g} uF. It was not used.')
            pic = {}
    if 'impedance' in pic:
        ratio = np.interp(np.log(fr),np.log(fz),np.log(z))-np.log(r)
        wrong = ratio<-np.log1p(err)
        if wrong.sum()<=3 and ratio.min()>-2*np.log1p(err):           # a few points where the reading errors of the two lines add up: ESR above |Z| cannot be
            fr,r,ratio = fr[~wrong],r[~wrong],ratio[~wrong]
        over = np.where(ratio<-np.log1p(err))[0]
        if len(over) and not tech and fr[over[0]]>20*fz[np.argmin(z)]:      # far above the resonance the two lines cross and hide each other
            end = fr[over[0]]*.9
            notes.append(f'The curves end at {end/1e9:.2g} GHz: above it the two lines of the picture cannot be told apart.')
            fz,z,fr,r,ratio = fz[fz<end],z[fz<end],fr[fr<end],r[fr<end],ratio[fr<end]
        if ratio.min()<-np.log1p(err):
            k = int(np.argmin(ratio))
            raise ValueError(f'ESR above impedance by {100*(np.exp(-ratio[k])-1):.1f} % at {fr[k]:.3g} Hz, the reading error is {100*err:.1f} %')
        hidden = [h for h in got['hidden'] if h[0]<fr[-1] and h[1]>h[0]*(fz[1]/fz[0])**6]      # shorter runs are no wider than the steps of the thinned curve
        dip = None if tech or not got['dip'] or got['dip'][1]>=fz[-1] else got['dip']
        if dip:
            line = lambda f,x,y:float(np.exp(np.interp(np.log(f),np.log(x),np.log(y))))
            a,b = dip
            xa,xb = (np.sqrt(max(line(f,fz,z)**2-line(f,fr,r)**2,0)) for f in dip)
            f0 = a+(b-a)*xa/(xa+xb)                         # the reactance goes through zero on a straight line between the flanks
            if z.min()>line(f0,fr,r)*(1+err)**2:
                read_low = float(z.min())
                out = (fz<=a)|(fz>=b)
                inner = np.sort(np.append(fz[~out],f0))
                inner = inner[np.append(True,np.diff(inner)>1e-6*f0)]
                z = np.concatenate([z[fz<=a],[np.hypot(line(f,fr,r),(f-f0)/(b-a)*(xa+xb)) for f in inner],z[fz>=b]])
                fz = np.concatenate([fz[fz<=a],inner,fz[fz>=b]])
            else:
                dip = None
        unc = f'+-{100*err:.1f} % (1.5 pixel)'
        cond = 'simulated typical part ("These are simulations"); temperature and DC bias not stated on the sheet'
        for key,x,y,line in (('esr',fr,r,'light line'),('impedance',fz,z,'dark line')):
            keep = sorted({int(np.argmin(abs(np.log(x)-v))) for v in np.linspace(np.log(x[0]),np.log(x[-1]),110)})
            keep = figcurves.fill(x,y,[sig(v,3) for v in y],{*keep,int(np.argmin(y))},err*y)          # readers may interpolate over f or log f
            C[key+'_vs_frequency'] = dict(x='frequency_Hz',y=key+'_mohm',points=[[sig(x[i]),sig(1e3*y[i],3)] for i in keep],cond=cond,src='spec',loc='p. 2 "Impedance and ESR", '+line,method='digitized',uncertainty=unc)
        if hidden:
            spans = ', '.join(f'{sig(a/1e6,3):g} to {sig(b/1e6,3):g} MHz' for a,b,_ in hidden)
            C['esr_vs_frequency']['note'] = f'No points where the ESR line lies under the impedance line: {spans}. There the ESR is at most |Z| and less than {100*(1-1/hidden[0][2]):.0f} % below it.'
        if dip:
            C['impedance_vs_frequency']['note'] = (f'The dip at the resonance is narrower than the drawn line, both flanks show at once from {sig(a/1e6,3):g} to {sig(b/1e6,3):g} MHz (lowest reading {sig(1e3*read_low,3):g} mohm). '
                                                   'Between them |Z| is computed: sqrt(ESR^2 + X^2) with the ESR of the light line and the reactance X on a straight line from flank to flank, so the lowest |Z| is the ESR.')
        read = lambda f,x,y:float(np.exp(np.interp(np.log(f),np.log(x),np.log(y))))
        curve = lambda key,cond,**v:P.__setitem__(key,dict(**v,cond=cond,src='spec',loc='p. 2 "Impedance and ESR"',method='digitized',uncertainty=unc))

        def esr(f,key):
            under = next((c for a,b,c in hidden if a<f<b),None)
            if under is None:
                return curve(key,f'{f/1e3:g} kHz, simulated typical part',typ=sig(1e3*read(f,fr,r),3))
            most = 1e3*read(f,fz,z)
            curve(key,f'{f/1e3:g} kHz, simulated typical part; the ESR line is hidden under the impedance line, limits from |Z| there',min=sig(most/under,3),max=sig(most,3))

        if tech:
            for f,key in ((1e5,'esr_100kHz_model_mohm'),(5e5,'esr_500kHz_mohm'),(1e6,'esr_1MHz_mohm')):
                esr(f,key)
            model = P['esr_100kHz_model_mohm']
            model = model.get('typ',model.get('min'))
            if model>1.05*P['esr_100kHz_mohm']['max']:
                notes.append(f"The simulated ESR at 100 kHz, {'at least ' if 'typ' not in P['esr_100kHz_model_mohm'] else ''}{model:g} mohm, lies above the limit of the table, {P['esr_100kHz_mohm']['max']:g} mohm.")
        else:
            for k in (100,400,500,600,1000,2000):
                if k*1e3<fr[0]:
                    continue
                esr(k*1e3,f'esr_{hertz(k)}_mohm')
            low = np.where(z<=z.min()*(1+1e-9))[0]
            f0 = float(np.sqrt(fz[low[0]]*fz[low[-1]]))
            pixel = 100*(got['dark'][0][1]/got['dark'][0][0]-1)
            if dip:
                curve('srf_MHz',f'frequency at which the reactance of the impedance curve goes through zero; |Z| there is the ESR, {sig(1e3*z.min(),2):g} mohm (the dip is narrower than the drawn line); simulated typical part',typ=sig(f0/1e6,3))
            else:
                curve('srf_MHz',f'frequency of the smallest |Z|, {sig(1e3*z.min(),2):g} mohm, simulated typical part',typ=sig(f0/1e6,3))
            P['srf_MHz']['uncertainty'] = f'+-5 % ({"two flanks" if dip else "flat minimum"}, 1 pixel is {pixel:.0f} %)'
        if not tech and (np.array([f for f,_ in C['impedance_vs_frequency']['points']])>=1.2e6*P['srf_MHz']['typ']).sum()<3:
            missing = dict(esl_nH=f"the curves end at {fz[-1]/1e6:.4g} MHz, too close above the resonance at {P['srf_MHz']['typ']:g} MHz")
        else:
            missing = capesl.put(P,C,'spec',bool(tech),error=err,srf_error=0 if tech else .05,at='bias and temperature not on the sheet')
        drawn_nH = None
        if missing and (tech or '').startswith('tantalum'):
            said = 'simulated typical part; bias and temperature not on the sheet; component only'
            where = dict(src='spec',loc='p. 2 "Inductance"',method='digitized')
            try:
                f,l,near = ksimind.read(pic['inductance'])
                drawn_nH = [ksimind.at_100MHz(f,l,cap*1e-6)]+[float(np.interp(np.log(x),np.log(f),l))*1e9 for x in (3e7,3e9)]
                fitted,why = ksimind.inductance(f,l)
                if 'esl_nH' in missing and fitted:
                    P['esl_nH'] = dict(typ=sig(fitted,3),cond='series inductance above the resonance, L of L - 1/(w^2 C) fitted to the picture over 2 to 10 times the frequency where it begins; '+said,**where,uncertainty='+-7 % (spread against the inductances from |Z| and ESR of the parts that have both)')
                    del missing['esl_nH']
                if 'esl_100MHz_nH' in missing:
                    P['esl_100MHz_nH'] = dict(typ=sig(drawn_nH[0],3),cond='series inductance at 100 MHz, picture value + 1/(w^2 C); '+said,**where,uncertainty='+-7 % (spread against the inductances from |Z| and ESR of the parts that have both)')
                    del missing['esl_100MHz_nH']
            except ValueError as e:
                why = str(e)
            for k in missing:
                missing[k] = missing[k].replace('the curves do not determine it','|Z| and ESR do not determine it')+f'. The picture "Inductance" (p. 2) does not give it either: {why}'
        if yageo and fz[-1]<2e8 and 'esl_nH' in P:
            low,high = YAGEO_ESL[package['name'][:4]]
            x = P.pop('esl_nH')['typ']
            P.pop('esl_100MHz_nH',None)
            if x<1.5*high:
                raise ValueError(f'inductance {x} nH: the rule about the fixture does not hold')
            missing['esl_nH'] = f"the picture of this part (from {sig(fz[0],2):g} Hz to {sig(fz[-1]/1e6,3):g} MHz) means {x:g} nH, Yageo's pictures that reach beyond 200 MHz mean {low:g} to {high:g} nH for parts of the same case: the test fixture seems to be in it"
            ambiguities.append(dict(kind='figure',keys=['impedance_vs_frequency','srf_MHz'],says=f'Above the resonance this picture means {x:g} nH; pictures of the maker that reach beyond 200 MHz mean {low:g} to {high:g} nH for case {package["name"][:4]}.',
                                    used='the curve as drawn, no inductance; above the resonance the part alone has a lower impedance and it resonates higher than srf_MHz'))
            C['impedance_vs_frequency']['cond'] += f'; near and above the resonance it contains about {x:g} nH, more than such a part has (the test fixture seems to be in it): not the part alone there'
            P['srf_MHz']['cond'] += '; with the inductance of the test fixture, as it seems: the part alone resonates higher'
        if not tech:
            falls = capesl.falling(P,C,'spec',err)
            if falls:
                ambiguities.append(falls)
        gaps += [dict(key=k,reason=why) for k,why in missing.items()]
        usual = SIMULATED.get(part[4]) if tech else None
        low,x,high = (np.sqrt(max(0,read(f,fz,z)**2-read(f,fr,r)**2))/(2*np.pi*f)*1e9 for f in (3e7,1e8,3e9))
        seen = min(read(f,fz,z)/read(f,fr,r) for f in (3e7,1e8,3e9))>1+3*err          # else the ESR hides the reactance: nothing to judge
        blur = [err*(read(f,fz,z)**2+read(f,fr,r)**2)/max(read(f,fz,z)**2-read(f,fr,r)**2,1e-30) for f in (3e7,1e8,3e9)]     # what the reading errors of the two lines do to the inductance
        if drawn_nH and not seen:
            (x,low,high),seen,blur = drawn_nH,True,(0,0,0)
            usual = usual if max(abs(low/x-1),abs(high/x-1))<=.1 else None
        if usual and seen and not usual[0]/1.4<x<1.4*usual[1]:
            apart = max(abs(low/x-1)-blur[0],abs(high/x-1)-blur[2])-blur[1]
            if apart>.1:
                raise ValueError(f'inductance {low:.3g}, {x:.3g}, {high:.3g} nH')
            held = 'esl_100MHz_nH' in P
            ambiguities.append(dict(kind='figure',keys=['esl_100MHz_nH' if held else 'impedance_vs_frequency'],
                                    says=f"KEMET's simulation of this part means {sig(x,2):g} nH at 100 MHz; beyond the reading errors the inductance stays within 10 % of that from 30 MHz to 3 GHz, so it is the simulation's and no reading fault. Its simulations of the other chips in case {part[4]} mean {usual[0]:g} to {usual[1]:g} nH.",
                                    used=('the value of the picture' if held else 'the curves of the picture, no inductance')+'; doubtful, since the inductance follows mainly from the case. For this case expect that of the other parts.'))
    if not tech:
        what = {'bias':('capacitance_vs_dc_bias','dc_bias_V','p. 2 "Capacitance Change vs. DC Voltage Bias"'),'temperature':('capacitance_vs_temperature','temperature_C','p. 3 "Capacitance Change vs. Temperature"'),
                'ac':('capacitance_vs_ac_voltage','ac_rms_V','p. 3 "Capacitance Change vs. AC Voltage"')}
        limit = P.get('capacitance_change_temp_pct',{}).get('max')

        def shape(x,y,err):
            """What is odd about a bias curve."""
            text = ''
            if y.max()>max(.3,1.5*err):
                text += f' The maker draws a rise of up to {y.max():.1f} % at {x[np.argmax(y)]:.3g} V.'
            if x[0]>.1*rated:
                text += f' The line starts at {x[0]:.3g} V.'
            if yageo or kind[:3] in CLASS1 or y.min()>-20:
                return text
            v20 = float(np.interp(20,-y,x)) if (np.diff(y)<=1e-9).all() else float(x[np.argmax(y<=-20)])
            off = [float(np.interp(k*v20,x,y))-c for k,c in ONE_SHAPE if k*v20<=x[-1]]
            if max(map(abs,off))>1.5*err+.5:
                return text
            return text+f' The curve carries one number of this part, {sig(v20,3):g} V at -20 %: the bias pictures of all KEMET class 2 ceramics are one shape stretched along the voltage axis. It is a simulation, not a measured curve.'

        def doubts(k,key,x,y,err):
            if k!='temperature':
                return
            if x[0]>lo+3 or x[-1]<hi-3:
                notes.append(f'The picture of the capacitance against temperature runs from {x[0]:.0f} to {x[-1]:.0f} °C only, the part is rated from {lo:g} to {hi:g} °C.')
            if x[0]<25<x[-1] and abs(np.interp(25,x,y))>max(1,1.5*err):
                notes.append(f'The picture of the capacitance against temperature shows {np.interp(25,x,y):+.1f} % at 25 °C, where the change should be zero.')
            worst = int(np.argmax(np.abs(y)))
            if limit and abs(y[worst])>limit+1.5*err:
                ambiguities.append(dict(kind='figure',keys=['capacitance_change_temp_pct',key],says=f'The table limits the change to +-{limit:g} %, the picture of the typical part shows {y[worst]:.1f} % at {x[worst]:.0f} °C.',used='both as given'))

        for k,(key,xname,loc) in what.items():
            if k not in pic:
                if k!='ac':
                    gaps.append(dict(key=key,reason='this sheet has no simulation pages' if not drawn else f'the specification sheet of this part has no picture {loc[5:]}'+(f'; the class is {kind[:3]}' if kind[:3] in CLASS1 else '')))
                continue
            try:
                got,err = ksimplot.read(pic[k],'change')
            except ValueError as e:
                if 'no curve' not in str(e):
                    raise
                gaps.append(dict(key=key,reason=f'the picture {loc[5:]} of this part is empty'))
                continue
            x,y = got['dark']
            n = max(1,len(x)//50)
            uF = cap/100 if k=='bias' else 0
            C[key] = dict(x=xname,y='capacitance_uF' if uF else 'capacitance_change_pct',points=[[sig(a),sig(cap+uF*b) if uF else sig(b,3) if abs(b)>=err else round(float(b),2)+0.] for a,b in list(zip(x,y))[::n]+([(x[-1],y[-1])] if (len(x)-1)%n else [])],
                          cond='simulated typical part; frequency, AC level and temperature not stated on the sheet' if k!='ac' else 'simulated typical part; frequency not stated on the sheet; volts as on the axis "Applied AC Voltage", taken as rms',src='spec',loc=loc,method='digitized',uncertainty=f'+-{sig(1.5*err*uF,2):g} uF (1.5 pixel)' if uF else f'+-{sig(1.5*err,2):g} percentage points (1.5 pixel)')
            doubts(k,key,x,y,err)
            if uF:
                C[key]['note'] = f'{maker} draws the change from the 0 V value in percent; converted to uF with the nominal {sig(cap):g} uF at 0 V.'+shape(x,y,err)
            if k=='bias':
                if x[-1]<.97*rated:
                    notes.append(f'The picture of the capacitance under DC bias ends at {x[-1]:.3g} V, below the rated {rated:g} V.')
                if x[-1]>1.03*rated or abs(y[0])>6*err:
                    raise ValueError(f'the bias picture ends at {x[-1]:.3g} V and starts at {y[0]:.3g} %')
                for v in BIAS:
                    if v<=x[-1]:
                        P[f'capacitance_bias_{number(v)}V_uF'] = dict(typ=sig(cap*(1+float(np.interp(v,x,y))/100),3),cond=f'{v:g} V DC',src='spec',loc=f'nominal capacitance x (1 + change at {v:g} V / 100) from {loc}',method='computed')
    if tech and 'bias' in pic:
        notes.append('The sheet draws the capacitance change with DC bias as zero: no curve is recorded.')
    if not drawn:
        if not tech:
            gaps += [dict(key=k,reason='this sheet has no simulation pages') for k in ('esl_nH','esr_vs_frequency','impedance_vs_frequency')]
        notes.append('This sheet has no simulation pages: no impedance curve.')
    elif not tech and 'impedance' not in pic:
        gaps += [dict(key=k,reason='the pictures of this sheet show no impedance') for k in ('esl_nH','esr_vs_frequency','impedance_vs_frequency')]
    flat = lambda key,limit:key in C and max(abs(v/(cap/100)-100 if C[key]['y']=='capacitance_uF' else v) for _,v in C[key]['points'])<limit
    if kind[:2] in ('X5','X6','X7','X8') and flat('capacitance_vs_dc_bias',.3) and (kind[:3]=='X8R' or flat('capacitance_vs_temperature',.3)):
        if kind[:3]=='X8R':
            ambiguities.append(dict(kind='figure',keys=['capacitance_vs_dc_bias'],says='The picture shows no change with DC bias at all, as for a class 1 dielectric; X8R is a class 2 code. KEMET calls the material of this series ultra stable.' if 'Ultra-Stable' in words(pdf,1,0,600) else
                                    'The picture shows no change with DC bias at all, as for a class 1 dielectric; X8R is a class 2 code.',used='the curve of the picture'))
        else:
            why = f'the pictures of this sheet show no change at all with DC bias and temperature: they are those of a class 1 part or a placeholder, not of an {kind[:3]} part, and none of them is used'
            gaps += [dict(key=k,reason=why) for k in ('esl_nH','esr_vs_frequency','impedance_vs_frequency','capacitance_vs_dc_bias','capacitance_vs_temperature')]
            C.clear()
            for k in [k for k,p in P.items() if p.get('method')=='digitized' or k.startswith(('capacitance_bias_','esl_'))]:
                del P[k]
            ambiguities = [a for a in ambiguities if all(k in P for k in a['keys'])]
            gaps = list({g['key']:g for g in gaps}.values())
            notes = [n for n in notes if 'picture' not in n]
    top = {'5':85,'6':105,'7':125,'8':150}.get(kind[1:2]) if kind[0]=='X' else None
    if top and hi>top:
        ambiguities.append(dict(kind='document',keys=['temperature_max_C'],says=f'The sheet prints an operating temperature up to {hi:g} °C and the dielectric {kind[:3]}, whose code ends at {top} °C.',
                                used=f'the printed {hi:g} °C; the capacitance limits of the code hold up to {top} °C'))
    if not tech and C:
        notes.append(f"The pictures are {maker}'s simulations of a typical part, read by colour; compared with the numbers KEMET serves for C1206C106K3RACAUTO the reading is within 7 %, 1 to 2 % rms.")
    notes.append('Generated by partgen_kemet.py.')
    alias = re.findall(r'Aliases \(([^)]*)\)',head)
    ctext = f'{sig(cap):g} uF' if cap>=.01 else f'{sig(cap*1e3):g} nF' if cap>=1e-3 else f'{sig(cap*1e6):g} pF'
    extra = '' if not tech else ', '+', '.join([f"{P[k]['max']:g} mohm at 100 kHz" for k in ('esr_100kHz_mohm',) if k in P]+[ripple_words(P)])
    hot = f" ({P['category_V']['max']:g} V at {hi:g} °C)" if 'category_V' in P else ''
    label = series if tech else kind[:3]
    return dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Yageo' if yageo else 'KEMET (YAGEO)',**{'class':'capacitor'},**({'technology':tech} if tech else {}),status='research record',
                summary=f"{maker} {label} {kind if tech else 'MLCC'}, {ctext} +-{tol:g} % {rated:g} V{hot}, {package['name']}{extra}",
                family=f"{maker} {series if tech else part[:6] if yageo else part[:5]} {kind}",**({'variants':re.split(r',\s*',alias[0])} if alias else {}),sources=src,package=package,params=P,curves=C,
                models=[dict(kind='spice',url='https://ksim3.kemet.com/?pn='+part,note='K-SIM, the simulator behind the pictures; its numbers and models are served to a form (HTTP POST) and were not read.')] if drawn and not yageo else [],gaps=gaps,**({'ambiguities':ambiguities} if ambiguities else {}),notes=notes)


def spec_case(dims):
    return re.fullmatch(r'(\d{4}) / (\d{4})',dims['Case Code (EIA / mm)']).groups()


def ripple_words(P):
    key = min((k for k in P if k.startswith('ripple_current_')),key=lambda k:-P[k]['max'])
    f,t = re.fullmatch(r'ripple_current_(\w+?)(?:_(\d+)C)?_A',key).groups()
    return f"{P[key]['max']:g} A ripple at {f}"+(f', {t} °C' if t else '')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    a = ap.parse_args(argv)
    failed = 0
    for part in a.parts:
        try:
            rec = record(part,a.cache)
            if not rec['models']:
                del rec['models']
            if not rec['curves']:
                del rec['curves']
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError,AttributeError,OSError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        print(f"{part}: {rec['summary']}; ESL {rec['params'].get('esl_nH',{}).get('typ')} gaps {[g['key'] for g in rec['gaps']]}")
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
