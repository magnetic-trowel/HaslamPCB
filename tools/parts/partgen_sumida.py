# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Sumida CDRH power inductors, from the type data sheet.

    python partgen_sumida.py CACHE_DIR [TYPE ...] [--out records/inductor]      (types: CDRH8D43, CDRH104R; none: both)

CACHE_DIR holds CDRH8D43.pdf and CDRH104R.pdf (Sumida data sheets as a distributor copy serves them). The part names print a slashed zero
(Ø) for 0 and end in a packaging box that is not part of the electrical data (B box, C carrier tape): the record's mpn is the name without it.
Rows are read from the page text; body, height and land pattern are declared per type from the drawing pages (looked at in the rendered page).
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
from ratings import define

URL = {'CDRH8D43':'https://rcscomponents.kiev.ua/datasheets/CDRH8D43.pdf','CDRH104R':'https://www.rcscomponents.kiev.ua/datasheets/CDRH104R.pdf'}
NUM = r'[\d.]+m?'

CFG = {
 'CDRH8D43':dict(dcr_unit=1.0,body=(8.0,8.0),pages='2 pages',
    dimloc='p. 1 Dimensions: 8.0 ±0.3 × 8.0 ±0.3 mm, height 4.5 mm max (CDRH8D43) or 4.7 mm max (CDRH8D43/HP) (body_mm: length and width nominal, height maximum); Land Pattern: two 2.0 × 2.8 mm pads, 10.1 mm overall, 6.1 mm between the pads (centres 8.1 mm apart)',
    lands=(4.05,2.0,2.8),
    series={'CDRH8D43NP':dict(h=4.5,tech='magnetically shielded drum-core',isat_cols=1,drop=35,irms_dT=40),
            'CDRH8D43HPNP':dict(h=4.7,tech='magnetically shielded drum-core high-power',isat_cols=2,drop=35,irms_dT=40)}),
 'CDRH104R':dict(dcr_unit=1000.0,body=(10.2,10.0),pages='3 pages',
    dimloc='p. 1 Dimensions (CDRH104R): 10.2 ±0.3 mm along the terminal axis × 10.0 ±0.3 mm (the text says 10.5 × 10.3 mm max), height 4.0 mm max in the text, 3.8 ±0.2 mm in the drawing (body_mm: length and width nominal, height maximum); p. 2 Land Pattern (CDRH104R): two pads 3.2 mm across × 1.6 mm along the terminal axis, 7.3 mm between their inner edges (centres 8.9 mm apart; drawn one above the other, this record puts the terminal axis on x)',
    lands=(4.45,1.6,3.2),
    series={'CDRH104RNP':dict(h=4.0,tech='magnetically shielded drum-core',isat_cols=1,drop=35,irms_dT=30)}),
}


def to_mohm(tok,unit):
    return float(tok[:-1]) if tok.endswith('m') else float(tok)*unit


def rows(pdf,typ):
    text = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').replace('Ø','0')
    out = {}
    cfg = CFG[typ]
    for line in text.splitlines():
        m = re.match(rf"^\s*({typ}(?:HP)?NP)-(\w+?)N□\s+(\w+)\s+([\d.]+)\s*μ?H?\s*±\s*(\d+)[％%]\s+(.*)$",line)
        if not m:
            continue
        dm = re.match(rf"\s*({NUM})\s*\(\s*({NUM})\s*\)\s+(.*)$",m[6])
        if not dm:
            raise ValueError(f'unreadable row: {line.strip()}')
        nums = [float(x) for x in dm[3].split()]
        series = m[1]
        k = cfg['series'][series]['isat_cols']
        if len(nums) != k+1:
            raise ValueError(f'{series} {m[2]}: {len(nums)} current columns, expected {k+1}')
        out[f"{series}-{m[2]}N"] = dict(series=series,code=m[2],stamp=m[3],L=float(m[4]),tol=int(m[5]),dcrmax=to_mohm(dm[1],cfg['dcr_unit']),dcrtyp=to_mohm(dm[2],cfg['dcr_unit']),isat=nums[:k],irms=nums[k])
    return out


def code_L(code):
    return float(code.replace('R','.')) if 'R' in code else float(code[:2])*10**int(code[2])


def record(typ,name,r,source,page):
    cfg = CFG[typ]
    ser = cfg['series'][r['series']]
    if abs(code_L(r['code'])-r['L'])>1e-9:
        raise ValueError(f'{name}: name says {code_L(r["code"])} µH, row says {r["L"]}')
    loc = f"p. {page} Specification({typ}{'/HP' if 'HP' in r['series'] else ''}) table, row {name}"
    q = lambda v,col,**k: dict(v,src='ds',loc=f'{loc}, {col}',**k)
    drop = ser['drop']
    hp = ser['isat_cols']==2
    P = dict(
        inductance_uH=q(dict(typ=r['L']),'Inductance',cond=f"100 kHz, 1 V, 0 A DC; tolerance ±{r['tol']} % (printed as [Within])"),
        inductance_tolerance_pct=q(dict(min=-r['tol'],max=r['tol']),'Inductance [Within]',cond='100 kHz, 1 V'),
        inductance_test_frequency_kHz=q(dict(typ=100),'column header',cond='1 V'),
        inductance_test_level_V=q(dict(typ=1.0),'column header',cond='test signal at 100 kHz (rms not stated)'),
        dcr_mohm=q(dict(typ=r['dcrtyp'],max=r['dcrmax']),'D.C.R. Max.(Typ.)',cond='at 20 °C; maximum and typical both printed'),
        isat_A=q(dict(typ=r['isat'][0]),'Saturation Current',cond=f"DC current at which the inductance decreases to {100-drop} % of its nominal value (note 1)"+('; at 20 °C' if hp else '; temperature not stated; column not marked typ or max')),
        irms_A=q(dict(typ=r['irms']),'Temperature Rise current',cond=f"DC current for a temperature rise of {ser['irms_dT']} °C at Ta = 20 °C (note 2); column not marked typ or max; test board not stated"))
    P[f'isat_{drop}pct_A'] = q(dict(typ=r['isat'][0]),'Saturation Current',cond=f"{drop} % inductance drop"+('; at 20 °C' if hp else '; temperature not stated'))
    P[f"irms_{ser['irms_dT']}K_rise_A"] = q(dict(typ=r['irms']),'Temperature Rise current',cond=f"{ser['irms_dT']} °C rise at Ta = 20 °C; test board not stated")
    if hp:
        P['isat_100C_A'] = q(dict(typ=r['isat'][1]),'Saturation Current (at 100 °C)',cond=f"DC current at which the inductance decreases to {100-drop} % of its nominal value, at 100 °C")
    define(P,drop=drop,rise=ser['irms_dT'],of='nominal')
    w,dp = cfg['body']
    pk = dict(name=f"{typ[4:]} ({w:g} x {dp:g} mm, {typ})",body_mm=[w,dp,ser['h']],
              pins={'1':"winding terminal (pin numbering is this record's convention)",'2':'winding terminal'},src='ds',loc=cfg['dimloc'])
    if cfg['lands']:
        x,pw,ph = cfg['lands']
        pk['lands_mm'] = [[1,-x,0,pw,ph],[2,x,0,pw,ph]]
    gaps = [dict(key='srf_MHz',reason='Not published in the data sheet.'),
            dict(key='temperature_max_C',reason='The data sheet states no operating temperature range.'),
            dict(key='inductance_vs_current',reason=f"The data sheet has no L against current graph. Known: nominal at 0 A and the {drop} % drop point of the table (inductance_drop_vs_current)."),
            dict(key='loss_model',reason='The data sheet gives no core-loss, AC-resistance or impedance data and no model.')]
    C = {'inductance_drop_vs_current':dict(x='current_A',y='drop_fraction',points=[[0.0,0.0],[r['isat'][0],drop/100]],cond='drop relative to the nominal (0 A) inductance'+('; at 20 °C' if hp else ''),src='ds',loc=loc+', Saturation Current; note 1',method='table')}
    notes = [f"Saturation current: the DC current at which the inductance decreases to {100-drop}% of its nominal value (the data sheet's note 1); temperature rise current: the DC current at which the temperature rise is {ser['irms_dT']} °C at Ta = 20 °C (note 2). Neither column is marked typical or maximum.",
             "The part name prints a slashed zero (Ø) for 0 in the data sheet; the ordering suffix B (box) or C (carrier tape) is not part of the electrical data."]
    if hp:
        notes.append('The HP table prints the saturation current at 20 °C and at 100 °C; both are kept (isat_A and isat_100C_A).')
    return dict(schema=partlib.SCHEMA,mpn=name,manufacturer='Sumida',**{'class':'inductor'},status='research record',
        summary=f"{r['L']:g} µH ±{r['tol']} % {ser['tech']} power inductor ({r['series']}), {w:g} × {dp:g} × {ser['h']:g} mm (height max), DCR {r['dcrtyp']:g}/{r['dcrmax']:g} mΩ typ/max at 20 °C, Isat {r['isat'][0]:g} A at {drop} % drop, Irms {r['irms']:g} A at {ser['irms_dT']} °C rise; table values only.",
        family=f"Sumida {r['series']}, {ser['tech']}, power inductor ({typ} data sheet)",variants=[f'{name}B (box)',f'{name}C (carrier tape)'],sources=[source],package=pk,params=P,curves=C,models=[],gaps=gaps,notes=notes)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('types',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    a = ap.parse_args(argv)
    failed = 0
    for typ in (a.types or CFG):
        pdf = Path(a.cache)/f'{typ}.pdf'
        try:
            table = rows(pdf,typ)
        except ValueError as e:
            print(typ,'FAILED:',e); failed += 1; continue
        pages = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').replace('Ø','0').split('\f')
        source = dict(id='ds',kind='datasheet',url=URL[typ],revision=f'Sumida {typ} type data sheet ({CFG[typ]["pages"]}), distributor copy; no revision printed',
                      retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
        for name,r in table.items():
            path = Path(a.out)/partlib.filename(name)
            if path.exists() and not a.again:
                continue
            page = next(i for i,p in enumerate(pages,1) if f"{r['series']}-{r['code']}N" in p)
            try:
                rec = json.loads(json.dumps(record(typ,name,r,source,page)))
            except ValueError as e:
                print(e); failed += 1; continue
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                print(name,'FAILED:','; '.join(bad)); failed += 1; continue
            partlib.write(path,rec)
            print(name,rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
