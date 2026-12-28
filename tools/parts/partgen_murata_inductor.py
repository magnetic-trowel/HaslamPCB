# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Murata chip and power inductors from Murata's own published data.

    python partgen_murata_inductor.py CACHE_DIR PART [PART ...] [--out records/inductor] [--check]

PART is the orderable name (DFE201612E-2R2M=P2, LQM21PN2R2NGCD); the SimSurfing list names it without
the packing code. Per part it reads the SimSurfing product list (powerinductor.csv), the reference
sheet, the characteristics service (L against DC current at up to four temperatures, temperature rise,
DCR against temperature, AC resistance, |Z| and L against frequency) and the SPICE netlist where Murata
serves one. The netlist is evaluated and compared with the measured curves.

The land pattern and the meaning of the rated currents are drawings and footnotes, so they are written
down per sheet in SHEETS; the ratings themselves come from the list and must appear on the part's row of
the sheet, or the part is refused. Every download is kept in CACHE_DIR and never committed.
"""
import argparse
import csv
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import zipfile
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import figcurves
from haslam.parts import library as partlib
from partgen_murata import SERVICE,Cache,chara_url,compare,curves_of,interp,sig
from ratings import define

LIST = 'https://ds.murata.co.jp/simsurfing_data/data/powerinductor.zip'
SHEET_URL = 'https://pim.murata.com/'

# sheet: gap between lands, overall length, land width across the part (mm), page, what the ratings mean
# (percent inductance drop, of which value, temperature rise K), remark on the land drawing
SHEETS = {
    'JETE243A-0001':((.8,2.4,1.8),5,30,'initial',40,''),
    'JETE243A-0006':((.8,2.4,1.8),5,30,'initial',40,''),
    'JETE243A-0017':((1.2,2.8,2.0),5,30,'initial',40,''),
    'JETE243A-0019':((1.9,3.7,2.8),5,30,'initial',40,''),
    'JETE243A-0024':((1.2,2.8,2.0),5,30,'initial',40,''),
    'JETE243A-0025':((.8,2.4,1.8),5,30,'initial',40,''),
    'JETE243A-0029':((.8,2.4,1.4),5,30,'initial',40,''),
    'JETE243A-0036':((.7,1.8,1.0),5,30,'initial',40,''),
    'JETE243A-0037':((.7,1.8,1.0),5,30,'initial',40,''),
    'JETE243A-0040':((1.8,3.7,2.8),5,30,'initial',40,''),
    'JETE243A-0041':((.7,1.8,1.0),5,30,'initial',40,''),
    'JETE243A-9102':((1.2,2.8,2.0),4,30,'initial',40,''),
    'JETE243A-9104':((1.8,3.7,2.8),4,30,'initial',40,''),
    'JELF243A-0053':((.8,2.6,1.0),7,10,'one',40,''),
    'JELF243A-0061':((1.3,3.8,2.0),7,30,'nominal',40,''),
    'JELF243A-0086':((1.8,5.5,4.1),7,30,'nominal',40,''),
    'JELF243A-0108':((1.8,5.5,4.1),8,30,'nominal',40,''),
    'JELF243A-0114':((1.4,3.0,2.7),7,30,'initial',40,''),
    'JELF243A-0116':((1.5,4.5,2.8),8,10,'one',20,'outer corners of each land are chamfered from 2.8 to 2.1 mm over the last 0.3 mm, and a 1.5 mm wide trace leaves it'),
    'JELF243A-0190':((1.5,4.4,3.3),7,30,'nominal',40,'each land is a trapezoid, 3.3 mm at the inner edge and 2.7 mm at the outer edge; the rectangle here is its bounding box'),
    'JELF243A-9146':((1.3,3.3,2.0),7,10,'one',20,'the drawn land continues outwards as a 1.0 mm wide neck to 5.5 mm overall; only the 1.0 x 2.0 mm part is recorded'),
    'JELF243B-0013':((2.0,4.2,1.2),6,None,'one',40,'overall length 4.2 to 5.2 mm, the smallest is recorded'),
    'JELF243B-0016':((1.6,3.0,1.5),6,None,'one',40,''),
    'JELF243B-0019':((1.6,3.0,1.5),6,None,'one',40,''),
    'JELF243B-0022':((.8,2.4,1.8),6,None,'one',40,''),
    'JELF243B-0026':((1.2,3.0,1.0),6,None,'one',40,'overall length 3.0 to 4.0 mm, the smallest is recorded'),
    'JELF243B-0028':((1.2,3.0,1.0),6,None,'one',40,'overall length 3.0 to 4.0 mm, the smallest is recorded'),
    'JELF243B-0040':((1.2,3.0,1.0),7,30,'initial',40,'overall length 3.0 to 4.0 mm, the smallest is recorded; the sheet widens the copper under the resist with the current'),
    'JELF243B-0044':((1.6,3.0,1.5),6,30,'initial',40,'the sheet widens the copper under the resist with the current'),
    'JELF243B-0047':((.7,2.0,.7),6,30,'initial',40,'the sheet widens the copper under the resist with the current'),
    'JELF243B-0070':((1.2,3.0,1.0),7,30,'initial',40,'overall length 3.0 to 4.0 mm, the smallest is recorded; the sheet widens the copper under the resist with the current'),
    'JELF243B-0086':((.7,2.0,.7),7,50,'initial',40,'reflow column'),
    'JELF243B-9127':((.7,2.0,.7),7,50,'initial',40,'reflow column'),
}

# place of the printed minimum self-resonant frequency among the numbers of a part's row, counted from the end; the DFE sheets (JETE) print none
SRF_COLUMN = {'JELF243A-0053':-2,'JELF243A-0061':-3,'JELF243A-0086':-3,'JELF243A-0108':-6,'JELF243A-0114':-4,'JELF243A-0116':-2,'JELF243A-0190':-3,
              'JELF243A-9146':-3,'JELF243B-0013':-2,'JELF243B-0016':-2,'JELF243B-0019':-3,'JELF243B-0022':-3,'JELF243B-0026':-3,'JELF243B-0028':-3,
              'JELF243B-0040':-5,'JELF243B-0044':-5,'JELF243B-0047':-5,'JELF243B-0070':-5,'JELF243B-0086':-3,'JELF243B-9127':-5}
# measured data that contradict themselves: {part: (highest frequency in MHz up to which |Z| is kept, what is wrong above it)}
Z_LIMIT = {'LQM21PN1R5MEH':(50,'above 50 MHz the served |Z| contradicts the part\'s other data: a spike of 16400 ohm at 72 MHz (4838 and 8684 ohm at the points beside it, 3.7 % away) '
                               'followed by a second rise to 1091 ohm at 99 MHz, where the served AC resistance gives a quality factor of only 9 at 20 MHz and the served inductance falls to zero at 83 MHz')}


def added_resistance(acr,dcr_max):
    """Whether the AC resistance ((Hz, ohm) from the lowest frequency on) carries a resistance that is not the part's.

    Winding and core losses of a small signal add a resistance that rises at least in proportion to the frequency (hysteresis f, eddy
    currents f^2). What lies above the largest DC resistance the sheet allows and hardly rises over a factor of three is something else."""
    f0,r0 = acr[0]
    if 3*f0>acr[-1][0]:
        return False
    e0,e3 = r0-dcr_max,float(loglog(acr,3*f0))-dcr_max
    return e0>.1*dcr_max and np.log(e3/e0)/np.log(3)<.75


def rising(pts):
    """Temperature rise against current without the points that cannot be one: below zero, or above the next higher current's."""
    out = [p for p in pts if p[1]>-.01]
    out = [p for p,q in zip(out,out[1:]+[(0,1e9)]) if p[1]<=q[1]+.5]
    return [(x,max(y,0.)) for x,y in out],[p for p in pts if p[1]<=-.01 or p[1]>.01 and p not in out]


def elements(text):
    """[(type, name, node, node, value)] of a two-port R-L-C netlist."""
    out = []
    for line in text.splitlines():
        m = re.match(r'\s*([CLR])(\w+)\s+(\S+)\s+(\S+)\s+([-+.\d]+(?:[eE][-+]?\d+)?)(meg|[fpnumk])?\s*$',line,re.I)
        if m:
            scale = {'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'meg':1e6}[m[6].lower()] if m[6] else 1
            out.append((m[1].upper(),m[1]+m[2],m[3].lower(),m[4].lower(),float(m[5])*scale))
        elif re.match(r'\s*[A-Za-z]',line):
            raise ValueError(f'netlist line not understood: {line.strip()}')
    if not {'port1','port2'}<={n for e in out for n in e[2:4]}:
        raise LookupError('no netlist between port1 and port2')
    return out


def solve(net,f):
    """Impedance between port1 and port2 by nodal analysis."""
    nodes = sorted({n for e in net for n in e[2:4]}-{'port2'})
    at = {n:i for i,n in enumerate(nodes)}
    z = []
    for w in 2j*np.pi*np.atleast_1d(np.asarray(f,float)):
        Y = np.zeros((len(nodes),)*2,complex)
        for t,_,a,b,v in net:
            y = {'R':1/v,'C':w*v,'L':1/(w*v)}[t]
            for p,q in ((a,b),(b,a)):
                if p in at:
                    Y[at[p],at[p]] += y
                    if q in at:
                        Y[at[p],at[q]] -= y
        i = np.zeros(len(nodes),complex)
        i[at['port1']] = 1
        z.append(np.linalg.solve(Y,i)[at['port1']])
    return np.array(z)


def loglog(pts,x):
    xs,ys = np.array(pts).T
    return np.exp(np.interp(np.log(x),np.log(xs),np.log(ys)))


def ripple_loss(acr,dcr,f,D=.5):
    """W per (1 A pp)^2 of a triangular ripple of duty D, from ohms against Hz, DC resistance taken out."""
    n = np.arange(1,int(acr[-1][0]/f)+1)
    a = np.abs(np.sin(n*np.pi*D))/(n**2*np.pi**2*D*(1-D))
    keep = a>1e-9
    n,a = n[keep],a[keep]
    return float(np.sum(a**2/2*(loglog(acr,n*f)-dcr)))


def thin(pts):
    """The vendor's points without those that straight lines between the others, in frequency or its logarithm, meet to within
    figcurves.FIT_TOL of their value, as closely as a figure is read. Returns (points, how many of how many)."""
    out = figcurves.either(pts,lambda y:figcurves.FIT_TOL*abs(y))
    return out,f'{len(out)} of {len(pts)} vendor points, the rest within {figcurves.FIT_TOL:.1%} of the lines between them'
def spread(pts,count):
    """Words for `cond` on what figcurves.within kept."""
    return f'about {count} vendor points spaced evenly in log f, and those that straight lines need to stay within 2 % of all {len(pts)}'


def drop_at(pts,share):
    """Current where L has fallen by share of its zero-current value, or None if the data end before."""
    lim = pts[0][1]*(1-share)
    for (x0,y0),(x1,y1) in zip(pts,pts[1:]):
        if y1<=lim<y0:
            return x0+(x1-x0)*(y0-lim)/(y0-y1)


def record(mpn,cache):
    raw,sha,day = cache.get('powerinductor.zip',LIST)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows = list(csv.DictReader(io.TextIOWrapper(z.open('powerinductor.csv'),'utf-8-sig')))
    short = [r for r in rows if mpn==r['part_number'] or mpn.startswith(r['part_number']) and len(mpn)-len(r['part_number'])<=3]
    if not short:
        raise ValueError('not in powerinductor.csv')
    r = max(short,key=lambda r:len(r['part_number']))
    part = r['part_number']
    src = [dict(id='list',kind='web',url=LIST,retrieved=day,sha256=sha,
                revision=f'SimSurfing power-inductor product list powerinductor.csv inside powerinductor.zip, as served {day}; row {part}')]

    # reference sheet: the part's row must carry the list's ratings
    obj = r['reference_spec_en_object_key']
    name = obj.split('/')[-1].replace('(','').replace(')','')
    code = name.split('_')[0]
    (gap,overall,width),lpage,drop,of,rise,lnote = SHEETS[code]
    _,sha,day = cache.get(name+'.pdf',SHEET_URL+urllib.parse.quote(obj))
    pages = cache.text(name+'.pdf')
    m = re.search(r'Spec No\s*\.?\s*:?\s*\.?\s*([JE()TLF]+243[AB][-_]\w+-\d+)',pages[0])
    if not m:
        raise ValueError('no specification number on the sheet')
    src.append(dict(id='ds',kind='datasheet',url=SHEET_URL+urllib.parse.quote(obj),retrieved=day,sha256=sha,
                    revision=f'Murata reference specification {m[1]} ({len([p for p in pages if p.strip()])} pages)'))
    hit = next(((i,l) for i,p in enumerate(pages,1) for l in p.splitlines()
                if re.search(r'\b'+re.escape(part)+r'\w?(?:=P2)?\s',l) and len(re.findall(r'[\d.]+',l.split(part)[1]))>=3),None)
    if hit is None:
        raise ValueError(f'no ratings row for {part} on {code}')
    page,line = hit
    listed = re.search(re.escape(part)+r'\w?(?:=P2)?',line)[0]
    nums = {float(x) for x in re.findall(r'\d+(?:\.\d+)?',line.split(listed)[1])}
    f = lambda k:float(r[k]) if r[k] else None
    L,dcr,dcrm = f('inductance_uH'),f('dcr'),f('dcr_max')
    irms,isat = f('rated_current_temp'),f('rated_current_sat')
    for what,v in (('irms',irms),('isat',isat)):
        if v is not None and not {v,sig(v/1000)}&nums:
            raise ValueError(f'{what} {v} mA is not on the sheet row: {line.strip()}')
    if not {dcr,dcrm,sig(dcr*1000),sig(dcrm*1000)}&nums:
        raise ValueError(f'DCR {dcr}/{dcrm} is not on the sheet row: {line.strip()}')
    row = f'p. {page} ratings table, row {listed}'

    P,C,gaps,notes,ambiguities = {},{},[],[],[]
    P['inductance_uH'] = dict(typ=L,cond=f"{f('f_ind_test'):g} MHz, 0 A DC; tolerance {f('inductance_tol1'):+g}/{f('inductance_tol2'):+g} %",src='list',loc=f'columns inductance_uH, f_ind_test; {row}')
    P['inductance_tolerance_pct'] = dict(min=f('inductance_tol1'),max=f('inductance_tol2'),cond=f"{f('f_ind_test'):g} MHz",src='list',loc=f'columns inductance_tol1, inductance_tol2; {row}')
    P['inductance_test_frequency_kHz'] = dict(typ=f('f_ind_test')*1000,cond='',src='list',loc='column f_ind_test')
    P['dcr_mohm'] = dict(typ=sig(dcr*1e3),max=sig(dcrm*1e3),cond='DC, 25 °C',src='list',loc=f'columns dcr, dcr_max; {row}')
    if of=='one':
        what = 'the only rated current of the sheet: self-heating at most '+f'{rise} °C'+(f' and inductance change within ±{drop} %' if drop else '')
    else:
        what = f'rated current based on temperature rise: self-heating {rise} °C'
    board = ' on Murata\'s 6-layer test board' if 'our PCB(6 layers)' in '\n'.join(pages) else ' (board not stated)'
    warm = '; for ambient temperatures up to 85 °C, the sheet derates it above' if re.search(r'85°C(?:\*2)?\s+(?:105|125)°C','\n'.join(pages)) else ''
    P['irms_A'] = dict(max=sig(irms/1e3),cond=what+board+warm,src='ds',loc=f'{row}; list column rated_current_temp')
    P[f'irms_{rise}K_rise_A'] = dict(P['irms_A'])
    # sheets with two columns "Ambient temperature 85 °C / 105 (or 125) °C": the last number of the row is the hot rating
    # and "125 °C / 150 °C" with the column "ESD rank" after them
    hot = re.search(r'(85|125)°C(?:\*2)?\s+(105|125|150)°C','\n'.join(pages))
    if hot:
        v = float(re.findall(r'\d+(?:\.\d+)?',line.split(listed)[1])[-2 if re.search(r'ESD\s*\n(?:.*\n){1,4}.*\brank\b','\n'.join(pages)) else -1])
        v = sig(v/1000 if irms in nums else v)        # in the unit of the row
        if not v<P['irms_A']['max']:
            raise ValueError(f'{v} A at {hot[2]} °C ambient is not below the {hot[1]} °C rating: {line.strip()}')
        cool = re.search(r'limited to (\d+)°C max\s*\(ambient temperature 85°C to \d+°C\)','\n'.join(pages))
        P['irms_ambient_max_C'] = dict(max=int(hot[1]),cond='highest ambient temperature at which irms_A holds',src='ds',loc=f'p. {page} ratings table, column heading')
        P[f'irms_{hot[2]}C_A'] = dict(max=v,cond=('self-heating at most '+cool[1]+f' °C, ambient temperature 85 to {hot[2]} °C' if cool else f'rated current at an ambient temperature of {hot[2]} °C'+('; ambient plus self-heating at most 125 °C' if 'ambient temperature plus self' in '\n'.join(pages) else '')),src='ds',loc=f'{row}, column Ambient temperature {hot[2]} °C')
        if v<.1*P['irms_A']['max']:
            notes.append(f'Between {hot[1]} and {hot[2]} °C ambient the sheet derates the rated currents on a straight line; at {hot[2]} °C only {v:g} A is left (irms_{hot[2]}C_A), whatever isat_A and irms_A say.')
    if isat:
        P['isat_A'] = dict(max=sig(isat/1e3),cond=f"rated current based on inductance change: L within {drop} % of its {of} value",src='ds',loc=f'{row}; list column rated_current_sat')
        if of=='initial':
            P[f'isat_{drop}pct_A'] = dict(P['isat_A'])
    hot = re.search(r'[Ii]ncluding self|temperature plus self','\n'.join(pages))
    P['temperature_max_C'] = dict(min=f('temperature_low'),max=f('temperature_high'),cond='product temperature including self-heating' if hot else 'operating temperature range of the sheet',src='list',loc='columns temperature_low, temperature_high')
    if 'ambient temperature not including self-temperature' in '\n'.join(pages):
        m = re.search(r'ambient temperature not including self-temperature.{0,120}?(-\d+)°C to \+(\d+)°C','\n'.join(pages),re.S)
        if m:
            P['ambient_temperature_max_C'] = dict(min=float(m[1]),max=float(m[2]),cond='ambient, not including self-heating',src='ds',loc='section 3 Part Number and Rating')
    if re.search(r'Withstand voltage 20.{0,3}V? ?DC|Absolute maximum voltage\s+20V DC',re.sub('Ｖ','V','\n'.join(pages))):
        P['voltage_max_V'] = dict(max=20,cond='withstand voltage, DC',src='ds',loc='Withstand voltage / Absolute maximum voltage 20 V DC')
    m = re.match(r'([\d.]+) ?g',r['weight_typ'])
    if m:
        P['mass_g'] = dict(typ=float(m[1]),cond='typical unit mass',src='list',loc='column weight_typ')
    if isat and of=='nominal':
        notes.append(f'The inductance-change rating is against the nominal value (within ±{drop} % of {L:g} µH), not against the zero-current value of the part: a part at the low end of its tolerance has less room.')

    def served(id,url,what,axes):
        try:
            data,h,d = cache.get(f'svc/{part}.{id}',url)
            pts = [p for p in curves_of(data)[0][1] if not isinstance(p[1],str)]    # the service writes 'NaN' where it has no value
            meta = json.loads(data)['JsonCharaData'][0]['charadata'][0]
        except (ValueError,KeyError,IndexError):
            return None
        if (meta['x_subunit']+meta['x_unit'],meta['y_subunit']+meta['y_unit'])!=axes:
            raise ValueError(f"{id}: axes {meta['x_subunit']+meta['x_unit']}, {meta['y_subunit']+meta['y_unit']}")
        sid = 'ss_'+id.replace('-','m').replace('_','')
        src.append(dict(id=sid,kind='characterization',url=url,retrieved=d,sha256=h,revision=f'Murata SimSurfing characteristics service, {part}, {what}'))
        return sid,pts

    data,_,_ = cache.get(f'svc/{part}.choice',SERVICE+f'callback=nothing&ReqType=GetCharaParamRangeOrChoice&partnumbers={part}&paramnames=temp4lcurrent-current4ltemp&ModeType=')
    temps = next(x['result'][0]['data'] for x in json.loads(data) if x['paramname']=='temp4lcurrent')
    temps = [t for t in temps if t is not None]
    room = next((t for t in (20,25) if t in temps),None)
    cold = min(temps) if temps else None
    for t in [t for t in (room,cold,85,105,125,150) if t in temps]:
        key = 'inductance_vs_current' if t==room else 'inductance_vs_current_'+f'{t:g}C'.replace('-','m')
        got = key not in C and served(f'lc{t:g}',chara_url(part,'l_current',temperature=f'{t:g}'),f'L against DC current at {t:g} °C',('mA','uH'))
        if not got:
            continue
        sid,pts = got
        pts = [(sig(x/1e3),sig(y,5)) for x,y in pts]
        if pts[0][0]!=0:
            raise ValueError('L-current data do not start at 0 A')
        if pts[0][1]<=0:
            raise ValueError('the L-current data give no inductance at 0 A')
        zero = next((x for x,y in pts if y<=0),None)      # the service writes 0 where the sample gave no reading any more; the winding alone keeps some inductance
        if zero is not None:
            pts = [p for p in pts if p[0]<zero]
        end = 1-pts[-1][1]/pts[0][1]
        marks = [(s,drop_at(pts,s)) for s in (.1,.2,.3)]
        text = ', '.join(f'{100*s:.0f} % at {sig(x,3):g} A' for s,x in marks if x)
        C[key] = dict(x='current_A',y='inductance_uH',points=pts,cond=f'{t:g} °C, DC bias; measurement frequency not stated by the service',src=sid,loc=f'L-Current {t:g}degC',method='vendor-data',
                      note=f'Below the 0 A value {pts[0][1]:g} µH by: '+(text+'; ' if text else '')+f'{100*end:.1f} % at the last point ({pts[-1][0]:g} A).'+('' if zero is None else f' From {zero:g} A on the service gives 0 µH, which no winding has: no reading, left out.'))
        if t==room:
            P['inductance_zero_current_20C_uH' if t==20 else 'inductance_zero_current_uH'] = dict(typ=pts[0][1],cond=f'first point of the {t:g} °C curve (0 A)',src=sid,loc=f'L-Current {t:g}degC, 0 mA',method='vendor-data')
            if isat and pts[-1][0]<.999*isat/1e3:
                notes.append(f'The inductance curves end at {pts[-1][0]:g} A, below the {isat/1e3:g} A inductance rating (isat_A), {100*end:.0f} % below the zero-current value: the drop at the rated current is not on a curve. Do not extrapolate.')
            x = marks[2][1]
            if x:
                P['isat_30pct_curve_A'] = dict(typ=sig(x,3),cond=f'{t:g} °C, 30 % below the 0 A value',src=sid,loc='interpolated in the L-Current data',method='vendor-data')
            if not isat:
                if x:
                    P['isat_A'] = dict(P['isat_30pct_curve_A'],note='The sheet has no rating based on inductance change; this is the typical 30 % point of Murata\'s curve, not a limit.')
                else:
                    gaps.append(dict(key='isat_A',reason=f'The sheet has no rating based on inductance change, and at {t:g} °C the SimSurfing curve ends at {pts[-1][0]:g} A with L only {100*end:.1f} % down. Use inductance_vs_current inside its range.'))
    if 'inductance_vs_current' not in C:
        gaps.append(dict(key='inductance_vs_current',reason='SimSurfing serves no L-Current data for this part'))
        if not isat:
            gaps.append(dict(key='isat_A',reason='The sheet has no rating based on inductance change and no L-Current data are served'))

    got = served('temp_rise_pi',chara_url(part,'temp_rise_pi'),'temperature rise against DC current',('mA','degC'))
    if got:
        pts,wrong = rising([(sig(x/1e3),sig(y)) for x,y in got[1]])
        C['temperature_rise_vs_current'] = dict(x='current_A',y='temperature_rise_K',points=pts,cond='DC; board and ambient not stated by the service',src=got[0],loc='Temp. rise curve',method='vendor-data')
        if wrong:
            C['temperature_rise_vs_current']['note'] = 'Left out, a fault of the served data: '+', '.join(f'{y:g} K at {x:g} A' for x,y in wrong)+' (below zero, or above the rise at the next higher current).'
        if pts[0][0]<=irms/1e3<=pts[-1][0]:
            v = interp(pts,irms/1e3)
            P['temperature_rise_at_irms_K'] = dict(typ=sig(v,3),cond=f'at the {irms/1e3:g} A rating',src=got[0],loc='interpolated in the Temp. rise data',method='vendor-data')
    got = served('dcr_temp',chara_url(part,'dcr_temp'),'DCR against temperature',('degC','ohm'))
    if got:
        C['dcr_vs_temperature'] = dict(x='temperature_C',y='dcr_mohm',points=[(x,sig(y*1e3)) for x,y in got[1]],cond='DC',src=got[0],loc='DCR-Temp.',method='vendor-data')
    z = served('z',chara_url(part,'z'),'|Z| against frequency',('MHz','ohm'))
    heat = served('acr_f',chara_url(part,'acr_f'),'AC resistance against frequency',('MHz','ohm'))
    if heat:                                              # sources keep the order of use
        late = src.pop()
    acr = [(x*1e6,y) for x,y in heat[1] if y>0] if heat else []
    false = bool(acr) and added_resistance(acr,dcrm)
    resonance = None                                      # MHz, where the served |Z| is highest, unless that is its last point
    if z:
        whole,kept,why = z[1],z[1],[]
        if false:                                         # leave out where that resistance moves |Z| by more than 2 %
            kept = whole[next(i for i,p in enumerate(whole) if (float(loglog(acr,p[0]*1e6))**2-dcrm**2)/(2*p[1]**2)<.02):]
            if kept[0]!=whole[0]:
                why.append(f'below {sig(kept[0][0],3):g} MHz |Z| carries the false resistance of the AC resistance data (see gaps)')
        if part in Z_LIMIT:
            kept = [p for p in kept if p[0]<=Z_LIMIT[part][0]]
            why.append(Z_LIMIT[part][1])
            gaps.append(dict(key='impedance_peak_ohm',reason=Z_LIMIT[part][1][0].upper()+Z_LIMIT[part][1][1:]+'. Left out.'))
        C['impedance_vs_frequency'] = dict(x='frequency_MHz',y='impedance_ohm',points=figcurves.within(kept,.02,60),cond=f'no DC bias, small signal; {spread(kept,60)}',src=z[0],loc='|Z| curve',method='vendor-data')
        if why:
            C['impedance_vs_frequency']['note'] = 'Left out: '+'; '.join(why)+'.'
        top = max(whole,key=lambda p:p[1])
        if top!=whole[-1]:
            resonance = top[0]
        found = figcurves.first_peak(whole)
        if found is not None and whole[found]==top and part not in Z_LIMIT:
            P['srf_MHz'] = dict(typ=sig(top[0],3),cond='|Z| maximum, no DC bias'+(f"; list column SRF(MHz) {r['SRF(MHz)']}" if r['SRF(MHz)'] else ''),src=z[0],loc='|Z| curve maximum',method='vendor-data')
            P['impedance_peak_ohm'] = dict(typ=sig(top[1]),cond=f'at {sig(top[0]):g} MHz, no DC bias',src=z[0],loc='|Z| curve maximum',method='vendor-data')
        elif top!=whole[-1] and r['SRF(MHz)'] and part not in Z_LIMIT and abs(float(r['SRF(MHz)'])/top[0]-1)<.01:
            P['srf_MHz'] = dict(typ=f('SRF(MHz)'),cond=f'typical value of the list, no DC bias; the served |Z| is highest there ({sig(top[1]):g} ohm) but the data end at {sig(whole[-1][0]):g} MHz, before it has fallen by 10 %',src='list',loc='column SRF(MHz)')
            gaps.append(dict(key='impedance_peak_ohm',reason=f'The served |Z| data end at {sig(whole[-1][0]):g} MHz, before the curve has clearly fallen from its highest point, {sig(top[1]):g} ohm at {sig(top[0]):g} MHz'))
    if code in SRF_COLUMN:
        if not re.search(r'MHz\s*(?:min|MIN)','\n'.join(pages)):
            raise ValueError('no minimum self-resonant frequency on the sheet')
        low = float(re.findall(r'\d+(?:\.\d+)?',line.split(listed)[1])[SRF_COLUMN[code]])
        said = f'minimum {low:g} MHz from the sheet ({row})'
        if 'srf_MHz' not in P:
            still = z and part not in Z_LIMIT and f'; the served |Z| data end at {sig(whole[-1][0]):g} MHz without a clear maximum'+(', still rising' if top==whole[-1] else '')
            P['srf_MHz'] = dict(min=low,cond='no DC bias'+(still or ''),src='ds',loc=f'{row}, column Self-resonant frequency (MHz min.)')
        elif P['srf_MHz']['typ']>=low:
            P['srf_MHz'].update(min=low)
            P['srf_MHz']['cond'] += '; '+said
        else:                                             # the curve of one sample against the limit of the sheet
            P['srf_measured_MHz'] = P['srf_MHz']
            P['srf_MHz'] = dict(min=low,cond='no DC bias',src='ds',loc=f'{row}, column Self-resonant frequency (MHz min.)')
            ambiguities.append(dict(kind='figure',keys=['srf_MHz','srf_measured_MHz'],says=f"Self-resonant frequency: the sheet guarantees at least {low:g} MHz, the |Z| maximum of the served curve lies at {P['srf_measured_MHz']['typ']:g} MHz.",
                                    used='the minimum of the sheet as srf_MHz; the lower measured value is kept beside it and is the safe one for a design'))
    elif re.search(r'MHz\s*(?:min|MIN)','\n'.join(pages)):
        raise ValueError(f'{code}: the sheet prints a minimum self-resonant frequency, add its column to SRF_COLUMN')
    if 'srf_MHz' not in P and z:
        P['srf_MHz'] = dict(min=sig(top[0]),cond='lower bound: |Z| still rises at the last point of the served data, no DC bias',src=z[0],loc='|Z| curve, last point',method='vendor-data')
    if 'srf_MHz' not in P:
        gaps.append(dict(key='srf_MHz',reason='No |Z| maximum inside the served data and no value in the list or on the sheet'))
    got = served('l',chara_url(part,'l'),'L against frequency',('MHz','uH'))
    if got:
        # at the resonance the service has no value (dropped above) or a negative one; what is positive again far above is not the part's inductance
        end = next((k for k,(x,y) in enumerate(got[1]) if y<=0 or k and x>1.5*got[1][k-1][0]),len(got[1]))
        pts = got[1][:end]
        few,share = thin(pts)
        C['inductance_vs_frequency'] = dict(x='frequency_MHz',y='inductance_uH',points=[(sig(x,6),sig(y,5)) for x,y in few],cond=f'no DC bias, small signal; {share}'+('; ends at the resonance, above which the service gives no inductance until far beyond' if end<len(got[1]) else ''),src=got[0],loc='L-f curve',method='vendor-data')
        if pts[0][0]<=1<=pts[-1][0]:
            P['inductance_1MHz_small_signal_uH'] = dict(typ=sig(float(np.interp(0,np.log([p[0] for p in pts]),[p[1] for p in pts]))),cond='1 MHz, no DC bias',src=got[0],loc='L-f curve, log interpolation',method='vendor-data')

    # AC resistance and the ripple loss it gives
    lm = None
    if heat:
        src.append(late)
    got = heat
    if false:
        r0,r1 = (float(loglog(acr,x)) for x in (acr[0][0],3*acr[0][0]))
        fault = (f'The served AC resistance cannot be that of the part: {sig(1e3*r0):g} mΩ at {sig(acr[0][0]/1e3,3):g} kHz against a DC resistance of {dcr*1e3:g} mΩ typical and {dcrm*1e3:g} mΩ at most, and the part above it hardly '
                 f'rises with frequency ({sig(1e3*r1):g} mΩ at {sig(3*acr[0][0]/1e3,3):g} kHz), where winding and core losses rise at least in proportion to it. A resistance of the test set-up must be in it, and the service does not say how large')
        gaps += [dict(key='ac_resistance_vs_frequency',reason=fault+'. Left out.'),dict(key='ac_resistance_500kHz_mohm',reason='See ac_resistance_vs_frequency.')]
        acr = []
    if acr:
        few,share = thin(acr)
        C['ac_resistance_vs_frequency'] = dict(x='frequency_kHz',y='resistance_mohm',points=[(sig(x/1e3,6),sig(y*1e3)) for x,y in few],cond=f'no DC bias, small signal; series resistance (DCR, winding AC and core loss together); {share}',src=got[0],loc='ACR-f',method='vendor-data')
        if acr[0][0]<=5e5<=acr[-1][0]:
            P['ac_resistance_500kHz_mohm'] = dict(typ=sig(float(loglog(acr,5e5))*1e3),cond='small signal, no DC bias',src=got[0],loc='ACR-f curve, log interpolation at 0.5 MHz',method='vendor-data')
        srf = resonance or P.get('srf_MHz',{}).get('min')
        hi = min(1.2e6,srf*1e5) if srf else 1.2e6
        lo = max(hi/6,acr[0][0]*1.001)
        if hi<1.5*lo and srf:                      # data that start at 1 MHz: fit what there is, up to a tenth of the resonance
            hi = srf*1e5
        base = min(dcr,min(y for _,y in acr)) # the measured sample can lie below the listed typical DCR
        fs = np.geomspace(lo,hi,31)
        loss = np.array([ripple_loss(acr,base,x) for x in fs])
        if (loss>0).all() and hi>1.5*lo:
            a,k = np.polyfit(np.log(fs/1e6),np.log(loss),1)
            err = np.exp(a*np.log(fs/1e6)+k)/loss-1
            sample = ', '.join(f'{sig(1e3*ripple_loss(acr,base,x),3):g} mW at {x/1e3:g} kHz' for x in (2e5,5e5,1e6) if lo*.99<=x<=hi*1.01)
            duty = np.sqrt(lo*hi)
            lm = dict(expr='P_W = k*(f_Hz/1e6)**a*dI_A**b',coefficients=dict(k=sig(float(np.exp(k))),a=sig(float(a),5),b=2),
                      valid=f'switching frequency {sig(lo/1e6,3):g}-{sig(hi/1e6,3):g} MHz; symmetrical triangular ripple (D = 0.5) of peak-to-peak dI_A; no DC bias; small signal (b = 2 because the vendor data are linear)',method='fit',src=got[0],
                      loc=f'ACR-f data {sig(acr[0][0]/1e6,3):g}-{sig(acr[-1][0]/1e6,3):g} MHz; P = sum over the harmonics inside the data of (A_n^2/2)*(ACR(n f) - {sig(base):g} ohm), A_n = dI*|sin(n pi D)|/(n^2 pi^2 D (1-D)), ACR interpolated log-log; least squares on ln P at 31 log-spaced frequencies',
                      note=f'Fit to small-signal AC resistance, not to large-signal core-loss measurements: maximum error {100*np.abs(err).max():.1f} %, rms {100*np.sqrt((err**2).mean()):.1f} %. '
                           +(f'Summed values at 1 A pp, D = 0.5: {sample}. ' if sample else '')+f'At D = 0.25 the sum is {ripple_loss(acr,base,duty,.25)/ripple_loss(acr,base,duty):.2f} times the D = 0.5 value at {duty/1e3:.0f} kHz.'
                           +(f' The DCR taken out is the lowest measured AC resistance, {sig(base*1e3):g} mΩ, because it lies below the listed typical {sig(dcr*1e3):g} mΩ.' if base<dcr else ''))
    if false:
        gaps.append(dict(key='loss_model',reason='The only served loss data, the AC resistance, carry a resistance that is not the part\'s (see ac_resistance_vs_frequency); a fit to them would be wrong'))
    elif lm is None:
        gaps.append(dict(key='loss_model',reason='The served AC resistance data do not span a range below a tenth of the resonance wide enough for a power-law fit'+('; use ac_resistance_vs_frequency' if acr else '')))
    gaps.append(dict(key='core_loss_large_signal',reason='Murata publishes large-signal loss only through its interactive converter tool, which was not queried; '+('there is no loss model.' if false else 'loss_model comes from small-signal AC resistance and leaves out the rise with ripple amplitude and DC bias.')))

    # SPICE netlist
    models = []
    url = SERVICE+f'ReqType=GetNetList&partnumbers={part}'
    text,h,d = cache.get(f'svc/{part}.net',url)
    try:
        text = text.decode('utf-8','replace')
        if '.SUBCKT' not in text.upper():
            raise LookupError('no netlist served')
        text = '\n'.join(l for l in text.splitlines() if not re.match(r'\s*[.*]',l) or 'Range' in l)
        net = elements(text)
    except LookupError:
        gaps.append(dict(key='spice_model',reason='SimSurfing serves no SPICE netlist for this part; use the L, AC resistance and |Z| curves'))
    else:
        rng = re.search(r'Frequency Range = (.*)',text)
        src.append(dict(id='net',kind='model',url=url,retrieved=d,sha256=h,revision=f"Murata SPICE netlist for {part}, small signal, 0 A DC bias, {rng[1].strip() if rng else 'range not stated'}"))
        ff = np.geomspace(1e5,1e9,4001)
        zz = np.abs(solve(net,ff))
        lim = np.searchsorted(ff,3*(resonance or 300)*1e6)
        i = figcurves.first_peak(list(zip(ff[:lim],zz[:lim])))
        listing = '; '.join(f'{n} {a}-{b} {v:g}' for _,n,a,b,v in net)
        if i is not None:
            P['srf_model_MHz'] = dict(typ=sig(ff[i]/1e6),cond='|Z| maximum of the netlist',src='net',loc='nodal analysis of the netlist',method='model')
        else:
            gaps.append(dict(key='srf_model_MHz',reason=f'|Z| of the netlist has no maximum up to {sig(ff[lim-1]/1e6,3):g} MHz: it keeps rising past the resonance of the part. The netlist does not hold there; use impedance_vs_frequency'))
        l1,r5 = solve(net,1e5)[0].imag/(2*np.pi*1e5)*1e6,solve(net,5e5)[0].real*1e3
        P['ac_resistance_500kHz_model_mohm'] = dict(typ=sig(r5),cond='real part of the netlist impedance at 500 kHz',src='net',loc='nodal analysis of the netlist',method='model')
        worst = ''
        if z:
            pts = [p for p in kept if .1<=p[0]<=(resonance or 100)/2]
            e = [abs(v)/y-1 for v,(x,y) in zip(solve(net,[p[0]*1e6 for p in pts]),pts)]
            w = max(e,key=abs)
            worst = f' Against the measured |Z| up to half the resonance the largest difference is {100*w:+.0f} %.'
            if abs(w)>.3:
                first = next(p[0] for p,v in zip(pts,e) if abs(v)>.1)
                worst += f' It leaves the measured curve by more than 10 % from {first:g} MHz: use the impedance curve, not the netlist, from there up.'
            if abs(w)>.3:
                notes.append(f'The netlist misses the measured |Z| by {100*w:+.0f} % below half the resonance; prefer the measured curves.')
        models.append(dict(kind='spice',url=url,note=f'Murata netlist (copyright Murata; file not committed), static, small signal, 0 A DC. Elements (ohm, H, F): {listing}. Evaluated: L(100 kHz) {sig(l1):g} µH, {f'|Z| peak {sig(float(zz[i])):g} ohm at {sig(ff[i]/1e6):g} MHz' if i is not None else 'no |Z| peak'}, Re Z(500 kHz) {sig(r5):g} mΩ'+(f" (measured {P['ac_resistance_500kHz_mohm']['typ']:g})" if 'ac_resistance_500kHz_mohm' in P else '')+f'.{worst}'))

    pad = sig((overall-gap)/2)
    body = [f('size_length'),f('size_width'),f('size_thickness_max') or f('size_thickness')]
    package = dict(name=f"{r['series_number'].replace('_',' ')} ({r['size_code_mm']} metric / {r['size_code_inch']} inch)",body_mm=body,
                   pins={'1':'winding terminal (no polarity; pin numbering is this record\'s convention)','2':'winding terminal'},
                   lands_mm=[[1,-sig((overall+gap)/4),0,pad,width],[2,sig((overall+gap)/4),0,pad,width]],src='ds',
                   loc=f'p. {lpage} land drawing: gap {gap:g} mm, {overall:g} mm overall, {width:g} mm across'+(f' ({lnote})' if lnote else '')+'; body from the list, height is the maximum')
    if 'inductance_1MHz_small_signal_uH' in P and 'inductance_vs_current' in C:
        a,b = P['inductance_1MHz_small_signal_uH']['typ'],C['inductance_vs_current']['points'][0][1]
        if abs(a/b-1)>.08:
            notes.append(f'The service\'s curves disagree on the zero-current inductance: {b:g} µH in L against current, {a:g} µH at 1 MHz in L against frequency (nominal {L:g} µH). Scale inductance_vs_current to the value you simulate with.')
    notes.append('SimSurfing curves are typical vendor measurements, not limits.')
    sat = f"{isat/1e3:g} A at {drop} % inductance change and " if isat else ''
    summary = f"{L:g} µH ±{f('inductance_tol2'):g} % Murata {r['series_number'].replace('_',' ')} inductor, {body[0]:g} x {body[1]:g} x {body[2]:g} mm, DCR {dcr*1e3:g} mΩ typ / {dcrm*1e3:g} mΩ max, rated {sat}{irms/1e3:g} A at {rise} °C rise; SimSurfing curves"+(' and SPICE netlist.' if models else '.')
    names = [f'{listed} is the name on the sheet'] if listed!=mpn else []
    define(P,drop=drop if isat else 30,rise=rise,of='nominal' if isat and of=='nominal' else 'zero-current')
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Murata',**{'class':'inductor'},status='research record',summary=summary,
                family=r['series_number'],variants=names+[f'SimSurfing lists the part as {part}; the characters after that are the packing code'],
                sources=src,package=package,params=P,curves=C,**({'loss_model':lm} if lm else {}),models=models,
                gaps=gaps+[dict(key='stock',reason='Distributor stock was not looked up')],**({'ambiguities':ambiguities} if ambiguities else {}),notes=notes)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--check',action='store_true',help='compare with the existing record, write nothing')
    a = ap.parse_args(argv)
    cache,failed = Cache(a.cache),0
    (cache.root/'svc').mkdir(exist_ok=True)
    for mpn in a.parts:
        path = Path(a.out)/partlib.filename(mpn)
        try:
            if not a.check and path.exists():
                raise ValueError('record exists')
            rec = json.loads(json.dumps(record(mpn,cache)))    # tuples become lists, as in the file
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(map(str,bad)))
        except (ValueError,KeyError,urllib.error.URLError) as e:
            failed += 1
            print(f'{mpn}: FAILED {type(e).__name__} {e}')
            continue
        if a.check:
            old = partlib.load(path)
            for d,k,o,n in compare(rec,old)[:12]:
                print(f'  {d:8.2%} {k}: record {o:g}, regenerated {n:g}')
            print('  loss model',old['loss_model']['coefficients'],rec['loss_model']['coefficients'])
        else:
            partlib.write(path,rec)
            m = re.search(r'maximum error [\d.]+ %',rec.get('loss_model',{}).get('note',''))
            w = re.search(r'largest difference is \S+ %',str(rec['models']))
            print(f"{mpn}: {len(rec['params'])} params, {len(rec['curves'])} curves; loss fit {m and m[0]}; netlist {w and w[0]}; gaps {[g['key'] for g in rec['gaps'] if g['key'] not in ('stock','core_loss_large_signal')]}")
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
