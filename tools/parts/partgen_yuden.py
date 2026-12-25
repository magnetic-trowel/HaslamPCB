# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Taiyo Yuden NR / NRS / NRH / NRV power inductors from the series catalogue.

    python partgen_yuden.py CATALOGUE.pdf PART [PART ...] [--out records/inductor]

The catalogue (2021 edition, as LCSC mirrors it) has only tables: inductance, minimum resonance, DC resistance
and both rated currents. The characteristic graphs are on Taiyo Yuden's site behind paths its robots.txt closes,
so L against current and the AC resistance are gaps. The land and body tables are drawings with merged cells and
are written down here (pp. 3-4).
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_murata import sig
from ratings import define

URL = 'https://datasheet.lcsc.com/datasheet/pdf/af24f6a47538a3f1f3d04cda44f31232.pdf?productCode=C222882'
# size code: body side, land length A, pitch B, land width C (mm), page of the drawing
BODY = {'20':(2.0,.65,1.35,2.0,3),'24':(2.4,.7,1.45,2.0,3),'30':(3.0,.8,2.2,2.7,3),'40':(4.0,1.2,2.8,3.7,3),
        '50':(4.9,1.5,3.6,4.0,4),'60':(6.0,1.6,4.7,5.7,4),'80':(8.0,1.8,5.6,7.5,3)}


def height(size,L):
    """Maximum height in mm; three sizes have two heights, split by inductance (footnotes 1 to 8)."""
    for code,step,low,high in (('8040',6.8,4.2,4.0),('5024',1.5,2.5,2.4),('5030',10,3.1,3.0),('5040',10,4.1,4.0)):
        if size==code:
            return low if L<=step else high
    return int(size[2:])/10


def rows(pdf):
    """{part name without spaces: row} of all part tables."""
    text = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    out = {}
    for i,page in enumerate(text.split('\f'),1):
        dcr = None
        for line in page.splitlines():
            m = re.search(r'［Ω］（±(\d+)％）',line)
            if m:
                dcr = int(m[1])
            m = re.match(r'\s*(NR[SHV]?) ?(\d{4})T ([0-9A-Z]{4}(?: ?[A-Z]{1,3})?(?: \d)?)\s+RoHS\s+(.*)$',line)
            if not m:
                if 'RoHS' in line and re.search(r'\bNR[SHV]? ?\d{4}T',line):
                    print(f'ROW NOT READ: p. {i}: {line.strip()}',file=sys.stderr)
                continue
            f = m[4].replace(',','').split()
            L,tol,srf,r,now = float(f[0]),int(re.search(r'\d+',f[1])[0]),f[2],float(f[3]),[float(x) for x in f[4:]]
            if len(now) not in (3,5) or now[-1]!=100 or dcr is None:
                raise ValueError(f'p. {i}: {line.strip()}')
            sat,heat = (now[:2],now[2:4]) if len(now)==5 else ([now[0],None],[now[1],None])
            out[(m[1]+m[2]+'T'+m[3]).replace(' ','')] = dict(series=m[1],size=m[2],L=L,tol=tol,srf=None if srf=='－' else float(srf),dcr=r,dcr_tol=dcr,sat=sat,heat=heat,page=i)
    return out


def headings(pdf):
    """{series+size: heading text after the name}: the catalogue's own word for the construction ("Shielded type"), '' where the text layer lost it."""
    text = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    return {m[1]+m[2]:(m[3] or '').strip() for m in re.finditer(r'●(NR[SHV]?) ?(\d{4}) +((?:Shielded )?)type',text)}


def record(mpn,r,source,heading=''):
    side,a,pitch,c,lpage = BODY[r['size'][:2]]
    h = height(r['size'],r['L'])
    loc = f"p. {r['page']} table {r['series']} {r['size']}, row {mpn}"
    q = lambda d,**k:dict(d,src='cat',loc=loc,**k)
    amps = lambda v:dict(max=sig(v[0]/1e3))
    P = dict(
        inductance_uH=q(dict(typ=r['L']),cond=f"100 kHz; tolerance ±{r['tol']} %"),
        inductance_tolerance_pct=q(dict(min=-r['tol'],max=r['tol']),cond='100 kHz'),
        inductance_test_frequency_kHz=q(dict(typ=100),cond=''),
        dcr_mohm=q(dict(typ=sig(r['dcr']*1e3),max=sig(r['dcr']*1e3*(1+r['dcr_tol']/100))),cond=f"DC; nominal ±{r['dcr_tol']} %, the maximum is computed from that"),
        isat_30pct_A=q(amps(r['sat']),cond='rated current Idc1 (column Max.): 30 % inductance drop, 20 °C'),
        irms_40K_rise_A=q(amps(r['heat']),cond='rated current Idc2 (column Max.): 40 °C temperature rise, 20 °C, board not stated'))
    if r['sat'][1]:                                      # as in the other two-column makers: typical value and rating kept apart
        P['isat_A'] = q(dict(typ=sig(r['sat'][1]/1e3)),cond='typical Idc1 (column Typ.): 30 % inductance drop, 20 °C')
        P['irms_A'] = q(dict(typ=sig(r['heat'][1]/1e3)),cond='typical Idc2 (column Typ.): 40 °C temperature rise, 20 °C, board not stated')
        P['isat_rated_A'],P['irms_rated_A'] = dict(P['isat_30pct_A']),dict(P['irms_40K_rise_A'])
    else:
        P['isat_A'],P['irms_A'] = dict(P['isat_30pct_A']),dict(P['irms_40K_rise_A'])
    gaps = []
    if r['srf']:
        P['srf_MHz'] = q(dict(min=r['srf']),cond='minimum self-resonant frequency')
    else:
        gaps.append(dict(key='srf_MHz',reason='The catalogue prints a dash for this series'))
    P['temperature_max_C'] = dict(min=-25,max=125 if r['series']=='NRS' and r['size'][:2] in ('40','50','60','80') else 120,cond='operating temperature including self-heating',src='cat',loc='p. 2, heading of PARTS NUMBER')
    knee = r['sat'][1] or r['sat'][0]
    C = dict(inductance_drop_vs_current=dict(x='current_A',y='drop_fraction',points=[[0,0],[sig(knee/1e3),.3]],src='cat',loc=loc,method='table',
             cond='20 °C; '+('typical 30 % point' if r['sat'][1] else 'rated (limit) 30 % point, a typical part drops less there'),
             note='Two table points only: the shape between them is not known.'))
    gaps += [dict(key='inductance_vs_current',reason='The catalogue has no graphs, and the graph pages of the maker\'s site are closed to automated access. Known: nominal at 0 A and 30 % down at the saturation current (inductance_drop_vs_current).'),
             dict(key='loss_model',reason='No AC resistance or core loss is published in the catalogue; copper loss from dcr_mohm is a lower bound.'),
             dict(key='stock',reason='Distributor stock was not looked up')]
    define(P,drop=30,rise=40)
    x = sig(pitch/2)
    sat,heat = r['sat'][0]/1e3,r['heat'][0]/1e3
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Taiyo Yuden',**{'class':'inductor'},status='research record',
        summary=f"{r['L']:g} µH ±{r['tol']} % power inductor, {side:g} x {side:g} x {h:g} mm, DCR {sig(r['dcr']*1e3):g} mΩ ±{r['dcr_tol']} %, rated {sat:g} A at 30 % inductance drop and {heat:g} A at 40 °C rise. Table values only.",
        family=f"Taiyo Yuden {r['series']}{r['size']}"+(f", {heading.lower()} (catalogue heading '{heading} type')" if heading else ', power inductor (catalogue heading names no construction)'),variants=[f'The catalogue prints the name with spaces ({r["series"]} {r["size"]}T ...)','T: taping'],sources=[source],
        package=dict(name=f"{r['size']} ({side:g} x {side:g} mm, {r['series']}{r['size']})",body_mm=[side,side,h],pins={'1':'winding terminal (no polarity; pin numbering is this record\'s convention)','2':'winding terminal'},
            lands_mm=[[1,-x,0,a,c],[2,x,0,a,c]],src='cat',loc=f'p. {lpage} Recommended Land Patterns A {a:g}, B {pitch:g} (pitch), C {c:g} mm; body_mm: L and W nominal, H maximum, from the table on the same page'),
        params=P,curves=C,models=[],gaps=gaps,
        notes=['The catalogue warns that it holds typical specifications only and refers to the product specification sheet.',
               'Nothing is published beyond the 30 % saturation point: do not extrapolate past it.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('pdf')
    ap.add_argument('parts',nargs='*',help='none: list the names in the catalogue')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    a = ap.parse_args(argv)
    table = rows(a.pdf)
    head = headings(a.pdf)
    if a.parts==['all']:
        a.parts = [m for m in table if a.again or not (Path(a.out)/partlib.filename(m)).exists()]
    if not a.parts:
        print(' '.join(table))
        return 0
    data = Path(a.pdf)
    source = dict(id='cat',kind='datasheet',url=URL,retrieved=datetime.date.fromtimestamp(data.stat().st_mtime).isoformat(),sha256=hashlib.sha256(data.read_bytes()).hexdigest(),
                  revision='Taiyo Yuden 2021 catalogue, SMD power inductors NR series / H / S / V type, i_smd_NR_e-E08R01 (24 pages), LCSC mirror')
    failed = 0
    for mpn in a.parts:
        path = Path(a.out)/partlib.filename(mpn)
        if a.again and path.exists() and not partlib.load(path)['family'].startswith('Taiyo Yuden'):
            continue                                 # an older record in other words: left as it is
        if mpn not in table or (path.exists() and not a.again):
            print(mpn,'FAILED:','record exists' if path.exists() else 'not in the catalogue')
            failed += 1
            continue
        rec = json.loads(json.dumps(record(mpn,table[mpn],source,head.get(table[mpn]['series']+table[mpn]['size'],''))))
        bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
        if bad:
            print(mpn,'FAILED:','; '.join(bad))
            failed += 1
            continue
        partlib.write(path,rec)
        print(mpn,rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
