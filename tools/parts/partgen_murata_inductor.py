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


def thin(pts,count):
    """At most count points, evenly spaced in log x, ends kept."""
    if len(pts)<=count:
        return pts
    xs = np.log([p[0] for p in pts])
    pick = {int(np.argmin(np.abs(xs-x))) for x in np.linspace(xs[0],xs[-1],count)}
    return [pts[i] for i in sorted(pick)]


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

    P,C,gaps,notes = {},{},[],[]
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
    hot = re.search(r'85°C(?:\*2)?\s+(105|125)°C','\n'.join(pages))
    if hot:
        v = float(re.findall(r'\d+(?:\.\d+)?',line.split(listed)[1])[-1])
        v = sig(v/1000 if v>20 else v)
        if not v<P['irms_A']['max']:
            raise ValueError(f'{v} A at {hot[1]} °C ambient is not below the 85 °C rating: {line.strip()}')
        cool = re.search(r'limited to (\d+)°C max\s*\(ambient temperature 85°C to \d+°C\)','\n'.join(pages))
        P['irms_ambient_max_C'] = dict(max=85,cond='highest ambient temperature at which irms_A holds',src='ds',loc=f'p. {page} ratings table, column heading')
        P[f'irms_{hot[1]}C_A'] = dict(max=v,cond=('self-heating at most '+cool[1]+f' °C, ambient temperature 85 to {hot[1]} °C' if cool else f'rated current at an ambient temperature of {hot[1]} °C'+('; ambient plus self-heating at most 125 °C' if 'ambient temperature plus self' in '\n'.join(pages) else '')),src='ds',loc=f'{row}, column Ambient temperature {hot[1]} °C')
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
        end = 1-pts[-1][1]/pts[0][1]
        marks = [(s,drop_at(pts,s)) for s in (.1,.2,.3)]
        text = ', '.join(f'{100*s:.0f} % at {sig(x,3):g} A' for s,x in marks if x)
        C[key] = dict(x='current_A',y='inductance_uH',points=pts,cond=f'{t:g} °C, DC bias; measurement frequency not stated by the service',src=sid,loc=f'L-Current {t:g}degC',method='vendor-data',
                      note=f'Below the 0 A value {pts[0][1]:g} µH by: '+(text+'; ' if text else '')+f'{100*end:.1f} % at the last point ({pts[-1][0]:g} A).')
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
        pts = [(sig(x/1e3),sig(y)) for x,y in got[1]]
        C['temperature_rise_vs_current'] = dict(x='current_A',y='temperature_rise_K',points=pts,cond='DC; board and ambient not stated by the service',src=got[0],loc='Temp. rise curve',method='vendor-data')
        if pts[0][0]<=irms/1e3<=pts[-1][0]:
            v = interp(pts,irms/1e3)
            P['temperature_rise_at_irms_K'] = dict(typ=sig(v,3),cond=f'at the {irms/1e3:g} A rating',src=got[0],loc='interpolated in the Temp. rise data',method='vendor-data')
    got = served('dcr_temp',chara_url(part,'dcr_temp'),'DCR against temperature',('degC','ohm'))
    if got:
        C['dcr_vs_temperature'] = dict(x='temperature_C',y='dcr_mohm',points=[(x,sig(y*1e3)) for x,y in got[1]],cond='DC',src=got[0],loc='DCR-Temp.',method='vendor-data')
    z = served('z',chara_url(part,'z'),'|Z| against frequency',('MHz','ohm'))
    if z:
        top = max(z[1],key=lambda p:p[1])
        C['impedance_vs_frequency'] = dict(x='frequency_MHz',y='impedance_ohm',points=[(sig(x,6),sig(y)) for x,y in thin(z[1],60)],cond=f'no DC bias, small signal; at most 60 log-spaced of {len(z[1])} vendor points',src=z[0],loc='|Z| curve',method='vendor-data')
        inner = z[1][0][0]<top[0]<z[1][-1][0]
        if inner:
            P['srf_MHz'] = dict(typ=sig(top[0],3),cond='|Z| maximum, no DC bias'+(f"; list column SRF(MHz) {r['SRF(MHz)']}" if r['SRF(MHz)'] else ''),src=z[0],loc='|Z| curve maximum',method='vendor-data')
            P['impedance_peak_ohm'] = dict(typ=sig(top[1]),cond=f'at {sig(top[0]):g} MHz, no DC bias',src=z[0],loc='|Z| curve maximum',method='vendor-data')
    low = re.search(r'MHz\s*(?:min|MIN)','\n'.join(pages)) and SRF_MIN.get(part)
    if low:
        if low not in nums:
            raise ValueError(f'SRF {low} not on the sheet row')
        if 'srf_MHz' in P:
            P['srf_MHz'].update(min=low)
            P['srf_MHz']['cond'] += f'; minimum {low:g} MHz from the sheet ({row})'
        else:
            P['srf_MHz'] = dict(min=low,cond='no DC bias',src='ds',loc=row)
    if 'srf_MHz' not in P and z and top==z[1][-1]:
        P['srf_MHz'] = dict(min=sig(top[0]),cond='lower bound: |Z| still rises at the last point of the served data, no DC bias',src=z[0],loc='|Z| curve, last point',method='vendor-data')
    if 'srf_MHz' not in P:
        gaps.append(dict(key='srf_MHz',reason='No |Z| maximum inside the served data and no value in the list or on the sheet'))
    got = served('l',chara_url(part,'l'),'L against frequency',('MHz','uH'))
    if got:
        pts = [p for p in got[1] if p[1]>0]
        C['inductance_vs_frequency'] = dict(x='frequency_MHz',y='inductance_uH',points=[(sig(x,6),sig(y,5)) for x,y in thin(pts,45)],cond=f'no DC bias, small signal; at most 45 log-spaced of {len(pts)} vendor points',src=got[0],loc='L-f curve',method='vendor-data')
        if pts[0][0]<=1<=pts[-1][0]:
            P['inductance_1MHz_small_signal_uH'] = dict(typ=sig(float(np.interp(0,np.log([p[0] for p in pts]),[p[1] for p in pts]))),cond='1 MHz, no DC bias',src=got[0],loc='L-f curve, log interpolation',method='vendor-data')

    # AC resistance and the ripple loss it gives
    lm = None
    got = served('acr_f',chara_url(part,'acr_f'),'AC resistance against frequency',('MHz','ohm'))
    acr = [(x*1e6,y) for x,y in got[1] if y>0] if got else []
    if acr:
        C['ac_resistance_vs_frequency'] = dict(x='frequency_kHz',y='resistance_mohm',points=[(sig(x/1e3,6),sig(y*1e3)) for x,y in thin(acr,45)],cond=f'no DC bias, small signal; series resistance (DCR, winding AC and core loss together); at most 45 log-spaced of {len(acr)} vendor points',src=got[0],loc='ACR-f',method='vendor-data')
        if acr[0][0]<=5e5<=acr[-1][0]:
            P['ac_resistance_500kHz_mohm'] = dict(typ=sig(float(loglog(acr,5e5))*1e3),cond='small signal, no DC bias',src=got[0],loc='ACR-f curve, log interpolation at 0.5 MHz',method='vendor-data')
        srf = P.get('srf_MHz',{}).get('typ') or P.get('srf_MHz',{}).get('min')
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
    if lm is None:
        gaps.append(dict(key='loss_model',reason='The served AC resistance data do not span a range below a tenth of the resonance wide enough for a power-law fit'+('; use ac_resistance_vs_frequency' if acr else '')))
    gaps.append(dict(key='core_loss_large_signal',reason='Murata publishes large-signal loss only through its interactive converter tool, which was not queried; loss_model comes from small-signal AC resistance and leaves out the rise with ripple amplitude and DC bias.'))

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
        lim = np.searchsorted(ff,3*(P.get('srf_MHz',{}).get('typ') or 300)*1e6)
        i = int(np.argmax(zz[:lim]))
        listing = '; '.join(f'{n} {a}-{b} {v:g}' for _,n,a,b,v in net)
        P['srf_model_MHz'] = dict(typ=sig(ff[i]/1e6),cond='|Z| maximum of the netlist',src='net',loc='nodal analysis of the netlist',method='model')
        l1,r5 = solve(net,1e5)[0].imag/(2*np.pi*1e5)*1e6,solve(net,5e5)[0].real*1e3
        P['ac_resistance_500kHz_model_mohm'] = dict(typ=sig(r5),cond='real part of the netlist impedance at 500 kHz',src='net',loc='nodal analysis of the netlist',method='model')
        worst = ''
        if z:
            pts = [p for p in z[1] if .1<=p[0]<=(P.get('srf_MHz',{}).get('typ') or 100)/2]
            e = [abs(v)/y-1 for v,(x,y) in zip(solve(net,[p[0]*1e6 for p in pts]),pts)]
            w = max(e,key=abs)
            worst = f' Against the measured |Z| up to half the resonance the largest difference is {100*w:+.0f} %.'
            if abs(w)>.3:
                first = next(p[0] for p,v in zip(pts,e) if abs(v)>.1)
                worst += f' It leaves the measured curve by more than 10 % from {first:g} MHz: use the impedance curve, not the netlist, from there up.'
            if abs(w)>.3:
                notes.append(f'The netlist misses the measured |Z| by {100*w:+.0f} % below half the resonance; prefer the measured curves.')
        models.append(dict(kind='spice',url=url,note=f'Murata netlist (copyright Murata; file not committed), static, small signal, 0 A DC. Elements (ohm, H, F): {listing}. Evaluated: L(100 kHz) {sig(l1):g} µH, |Z| peak {sig(float(zz[i])):g} ohm at {sig(ff[i]/1e6):g} MHz, Re Z(500 kHz) {sig(r5):g} mΩ'+(f" (measured {P['ac_resistance_500kHz_mohm']['typ']:g})" if 'ac_resistance_500kHz_mohm' in P else '')+f'.{worst}'))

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
                gaps=gaps+[dict(key='stock',reason='Distributor stock was not looked up')],notes=notes)


# minimum self-resonant frequency (MHz) on the LQ sheets, checked against the part's row
SRF_MIN = {'LQM21PN2R2NGC':40,'LQH32PN2R2NN0':70,'LQM2MPN2R2NG0':40,'LQH5BPN4R7NT0':40,'LQM31PN1R5M00':50,'LQM18DN100M70':32,
           'LQM18DH470M70':10,'LQM18PN2R2MGH':70,'LQH5BPB2R2NT0':55,'LQH32PN101MN0':8,'LQM2HPN2R2MG0':40,'LQM2HPN1R0MG0':60,
           'LQM2HPN1R0MJH':50,'LQH43NN561J03':2.7,'LQH2MCN270K02':30,'LQH44PN100MPR':25,'LQH5BPB4R7NT0':40,'LQM2HPN2R2MJ0':40,
           'LQH32NH2R2J23':75,'LQM21PN4R7MGH':20,'LQM21PN1R0NGR':50,'LQM18DN6R8M70':40,'LQM21PN1R5MEH':40,'LQM21PN4R7NGR':30,
           'LQH3NPN2R2MJR':45,'LQH44PN3R3MPR':40}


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
