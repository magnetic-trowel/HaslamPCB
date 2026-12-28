# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for the radio-frequency layer inductors of Taiyo Yuden (HK, HKQ, AQ) from the 2017 catalogue chapter.

    python partgen_taiyo_rf.py CACHE_DIR [SERIES ...] [--out records/inductor]

CACHE_DIR holds HK.pdf with its address in HK.pdf.url. The catalogue leaves the tolerance letter open; one part per value is written, 5 % where the row offers it, else 0.3 nH, for
the values of the E24 row. A typical Q or resonance that the table gives only as "above" is left out and told in a note. Table rows that do not read are printed.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it with --part MPN; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
import chosen
from haslam.parts import library as partlib
from partgen_coilcraft_rf import E24
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import sig

HOT,WARM = (-55.,125.),(-40.,85.)
LAND = {'0402':((.15,.25),(.1,.2),(.15,.3)),'0603':((.2,.3),(.2,.3),(.25,.4)),'1005':((.45,.55),(.4,.5),(.45,.55)),'105':((.5,.55),(.3,.4),(.6,.7)),
        '1608':((.8,1.),(.6,.8),(.6,.8)),'2125':((.8,1.2),(.8,1.2),(.9,1.6))}      # p. 33, reflow: gap A, pad length B, pad width C
CASE = {'0402':'01005 (0402 metric)','0603':'0201 (0603 metric)','1005':'0402 (1005 metric)','105':'0402 (1005 metric)','1608':'0603 (1608 metric)','2125':'0805 (2012 metric)'}
LOW,HIGH = (100.,300.,500.,800.,1000.),(500.,800.,1800.,2000.,2400.)
# series: page of the table, page of the dimensions, length and width of the body, temperatures, frequencies of the typical Q in MHz, columns after the frequency list
# Columns: s least and t typical SRF in MHz, R largest and d typical resistance in ohm, i current in mA, j current in mA up to 85 °C, h height in mm.
SERIES = {'HK0603':(3,2,.6,.3,HOT,LOW,'s t R d i h'),'HK1005':(3,2,1.,.5,HOT,LOW,'s t R d i j h'),'HK1608':(4,2,1.6,.8,WARM,LOW,'s t R d i h'),'HK2125':(4,2,2.,1.25,WARM,LOW,'s t R d i h'),
          'HKQ0402':(6,5,.4,.2,HOT,HIGH,'s R i h'),'HKQ0603W':(7,5,.6,.3,HOT,HIGH,'s R i h'),'HKQ0603C':(8,5,.6,.3,HOT,HIGH,'s R i h'),'HKQ0603S':(9,5,.6,.3,HOT,HIGH,'s R i h'),
          'HKQ0603U':(10,5,.6,.3,HOT,HIGH,'s R i h'),'AQ105':(11,5,1.,.6,HOT,(300.,800.,900.,1500.,1800.),'s t R d i j h')}
THICK = {'HK0603':(.03,.03),'HK1005':(.05,.05),'HK1608':(.15,.15),'HK2125':{.85:(.2,.2),1.:(.3,.2)},'HKQ0402':(.02,.02),'HKQ0603W':(.03,.03),'HKQ0603C':(.03,.03),
         'HKQ0603S':(.03,.03),'HKQ0603U':(.03,.03),'AQ105':(.05,.05)}      # tolerance of the height, minus and plus
SAID = ['the rated current is either the DC value at which the initial L value is decreased within 5% with the application of DC bias, or the value of current at which the temperature of the element is increased within 20℃',
        'HKQ0402(10N～), the rated current is either','temperature of the element is increased within 25℃','HK1608/2125：-40～+85℃','i_mlci_HK_e-E05R01','i_mlci_HKQ_AQ_e-E05R01','i_mlci_prec_e-E05R01']


def number(x):
    """(value, whether only a bound) of 30, 30<, >35 and > 13000; None for a dash."""
    x = x.replace('＞','>')
    return None if x in ('-','－') else (float(x.strip('<> ')),'<' in x or '>' in x)


def rows(series,page):
    cols,out,odd = SERIES[series][6].split(),[],[]
    head = re.match(r'([A-Z]+)(\d+)([A-Z]?)',series)
    for line in page.splitlines():
        m = re.match(rf'\s*{head[1]}\s*{head[2]}\s*{head[3]}\s*(\d+N\d?|R\d+)(\[\]|[JS])-(?:T|△)\s+RoHS\s+(\S.*)$',line)
        if not m:
            if 'RoHS' in line and re.match(rf'\s*{head[1]}\s*{head[2]}\s*{head[3]}',line):
                odd.append(line.strip())
            continue
        g = re.match(r'([\d.]+)\s+((?:±[\d.]+(?:nH|%|％)[、､，\s]*)+)(\S.*)$',m[3])
        tail = re.sub(r'\s*(±|＋).*$','',g[3])
        cells = [number(x) for x in re.findall(r'[>＞]\s*[\d.]+|[\d.]+<?|[-－]',tail)]
        if len(cells)!=2+5+len(cols):
            odd.append(line.strip())
            continue
        nh = float(g[1])
        code = m[2] if m[2]!='[]' else 'J' if re.search(r'±5(%|％)',g[2]) else 'S'
        if code=='S' and '±0.3nH' not in g[2] or code=='J' and not re.search('±5(%|％)',g[2]):
            raise ValueError(f'{line}: tolerance')
        name = m[1]
        if abs((float('.'+name[1:])*1e3 if name[0]=='R' else float(name.replace('N','.')))/nh-1)>1e-6:
            raise ValueError(f'{line}: name and value differ')
        if not any(abs(nh/(e*d)-1)<1e-3 for e in E24 for d in (.1,1.,10.,100.)):
            continue
        r = dict(mpn=f'{series}{name}{code}-T',row=re.sub(r'\s+',' ',line.split('RoHS')[0]).strip(),nh=nh,code=code,offer=re.findall(r'±[\d.]+(?:nH|%|％)',g[2]),q=cells[0][0],f=cells[1][0],Q=list(zip(SERIES[series][5],cells[2:7],strict=True)))
        r.update(zip(cols,cells[7:],strict=True))
        out.append(r)
    return out,odd


def record(series,r,src):
    page,dims,length,width,temps,_,_ = SERIES[series]
    size = re.search(r'\d+',series)[0]
    nh,mpn = r['nh'],r['mpn']
    loc = f'p. {page} table, row {r["row"]}'
    said = '5 %' if r['code']=='J' else '0.3 nH'
    pct = 5. if r['code']=='J' else sig(30./nh)
    notes,gaps = [],[]
    P = {'inductance_uH':dict(typ=sig(nh/1e3),cond=f'{r["f"]:g} MHz, temperature not stated; nominal value, tolerance ±{said}',src='sheet',loc=loc),
         'inductance_tolerance_pct':dict(min=-pct,max=pct,cond=f'±{said}, tolerance code {r["code"]}; the row offers {", ".join(r["offer"])}'.replace('％',' %').replace('nH',' nH'),src='sheet',loc=loc),
         'inductance_test_frequency_kHz':dict(typ=sig(r['f']*1e3),cond='',src='sheet',loc=loc),
         'quality_factor_ratio':dict(min=r['q'],cond=f'{r["f"]:g} MHz, temperature not stated',src='sheet',loc=loc),
         'dcr_mohm':dict(**({'typ':sig(r['d'][0]*1e3)} if 'd' in r else {}),max=sig(r['R'][0]*1e3),cond='DC, temperature not stated',src='sheet',loc=loc)}
    srf = dict(min=r['s'][0])
    if 't' in r and not r['t'][1]:
        srf['typ'] = r['t'][0]
    elif 't' in r:
        notes.append(f'The typical self-resonant frequency is given as above {r["t"][0]:g} MHz.')
    P['srf_MHz'] = dict(**srf,cond='self-resonant frequency',src='sheet',loc=loc)
    heat = 25 if series=='HKQ0402' and nh>=10 else 20
    base = f'DC; the inductance falls by at most 5 % or the element warms by at most {heat} °C, whichever comes first is not said; board not stated'
    P['rated_current_A'] = dict(max=sig(r['i'][0]/1e3),cond=base+('; for −55 °C to 125 °C' if 'j' in r else ''),src='sheet',loc=loc+'; meaning: p. 19 Definition of rated current')
    if 'j' in r:
        P['rated_current_85C_A'] = dict(max=sig(r['j'][0]/1e3),cond='DC; as rated_current_A, for −55 °C to 85 °C',src='sheet',loc=loc)
    gaps.append(dict(key='irms_A',reason='the rated current (rated_current_A) covers warming and loss of inductance together; the current for the temperature rise alone is not given'))
    gaps.append(dict(key='isat_A',reason='the rated current (rated_current_A) covers warming and loss of inductance together; the core is ceramic'))
    tloc = f'p. {dims} Operating Temp.'
    P['temperature_min_C'] = dict(min=temps[0],cond='operating temperature',src='sheet',loc=tloc)
    P['temperature_max_C'] = dict(max=temps[1],cond='operating temperature',src='sheet',loc=tloc)
    C = {}
    given = [[f,v[0]] for f,v in r['Q'] if v and not v[1]]
    if len(given)>1:
        C['quality_factor_vs_frequency'] = dict(x='frequency_MHz',y='quality_factor_ratio',points=given,cond='typical, temperature not stated; the values of the table',src='sheet',loc=loc,method='table')
    above = [f'{v[0]:g} at {f:g} MHz' for f,v in r['Q'] if v and v[1]]
    if above:
        notes.append(f'Typical Q is given as above {", ".join(above)}.')
    gap,pad,wide = ((a+b)/2 for a,b in LAND[size])
    x = sig((gap+pad)/2,5)
    (a,b),(c,d),(e,f) = LAND[size]
    t = r['h'][0]
    lo,hi = THICK[series][t] if isinstance(THICK[series],dict) else THICK[series]
    P['body_thickness_mm'] = dict(min=sig(t-lo),typ=t,max=sig(t+hi),cond='',src='sheet',loc=f'p. {dims} Standard External Dimensions, T')
    package = dict(name=CASE[size],body_mm=[length,width,sig(t+hi)],pins=dict(TWO_ENDS),src='sheet',lands_mm=[[1,-x,0,sig(pad),sig(wide)],[2,x,0,sig(pad),sig(wide)]],
                   loc=f'p. {dims} Standard External Dimensions, nominal length and width, largest height; lands: p. 33 Recommended land dimensions for reflow-soldering, type {size}, the middle of the ranges (gap {a:g} to {b:g}, pad length {c:g} to {d:g}, pad width {e:g} to {f:g} mm)')
    gaps += [dict(key='inductance_vs_current',reason='the sheet has no curve of inductance against current'),dict(key='loss_model',reason='no loss at large signals is published')]
    family = f'Taiyo Yuden {series} multilayer ceramic chip inductor'+(' with high Q' if series[:2]=='AQ' or series[2]=='Q' else '')
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Taiyo Yuden',**{'class':'inductor'},status='research record',
                summary=f'{family}, {nh:g} nH ±{said}, Q at least {r["q"]:g} at {r["f"]:g} MHz, {r["i"][0]/1e3:g} A, {sig(r["R"][0]*1e3):g} mohm maximum, {CASE[size]}',family=family,
                variants=[f'{mpn}: tolerance code {r["code"]}, -T for taping; the sheet prints a blank between the letters {re.match("[A-Z]+",series)[0]} and the size' if series[:3]!='HKQ' else f'{mpn}: tolerance code {r["code"]}, -T for taping'],
                sources=src,package=package,params=P,**(dict(curves=C) if C else {}),gaps=gaps,notes=notes+['Generated by partgen_taiyo_rf.py.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',nargs='*',default=[])
    ap.add_argument('--part',action='append',default=[],help='also write this part into the library')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'HK.pdf'
    pages = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f')
    flat = re.sub(r'\s+',' ',' '.join(pages))
    absent = [s for s in SAID if s not in flat]
    if absent:
        raise ValueError(f'not in the sheet: {absent}')
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'Taiyo Yuden catalogue 2017, chapter multilayer chip inductors for high frequency, HK, HKQ and AQ series, E05R01 ({sum(bool(p.strip()) for p in pages)} pages)')]
    failed = 0
    for series in a.series or SERIES:
        found,odd = rows(series,pages[SERIES[series][0]-1])
        print(f'{series}: {len(found)} parts; lines not read: {odd}')
        for r in found:
            try:
                rec = record(series,r,src)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{r["mpn"]}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.part)
    return 1 if chosen.absent(a.part) or failed else 0


if __name__=='__main__':
    sys.exit(main())
