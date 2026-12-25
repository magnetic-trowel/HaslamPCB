# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Sunlord SWRB1204S / 1205S / 1207S wire-wound power inductors,
from the catalogue pages (Revised 2022/05/15, as a distributor copy serves them).

    python partgen_sunlord_swrb.py SWRB-S.pdf [PART ...] [--out records/inductor]

The sheet prints one "Max. Rated Current Ir" per part and no definition of it (no saturation drop, no temperature rise), and no saturation or
heating current under its own name: isat_A and irms_A are gaps, the number is kept as rated_current_A (maximum).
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

URL = 'https://www.platan.ru/docs/library/SWRB-S.pdf'
ROW = re.compile(r'^\s*(SWRB(12\d\d)S)-(\w+?)([MN])T\s+([\d.]+)±(\d+)%\s+(\d+)k,\s*([\d.]+)V\s+([\d.]+)\s+([\d.]+)\s*$')
HEIGHT = {'1204':5.0,'1205':6.0,'1207':8.0}      # C max, p. 1 table
TOL = {'M':20,'N':30}


def code_L(code):
    return float(code.replace('R','.')) if 'R' in code else float(code[:2])*10**int(code[2])


def read(pdf):
    text = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    pages = text.split('\f')
    out = {}
    for i,p in enumerate(pages,1):
        for line in p.splitlines():
            m = ROW.match(line)
            if m:
                mpn = f'{m[1]}-{m[3]}{m[4]}T'
                if code_L(m[3])!=float(m[5]) or TOL[m[4]]!=int(m[6]):
                    raise ValueError(f'{mpn}: name and row disagree: {line.strip()}')
                out[mpn] = dict(size=m[2],L=float(m[5]),tol=int(m[6]),f=int(m[7]),v=float(m[8]),dcr=float(m[9]),ir=float(m[10]),page=i,series=m[1])
    return out


def record(mpn,r,source):
    loc = f"p. {r['page']} {r['series']} TYPE specification table, row {mpn}"
    q = lambda v,col,**k: dict(v,src='ds',loc=f'{loc}, {col}',**k)
    h = HEIGHT[r['size']]
    P = dict(
        inductance_uH=q(dict(typ=r['L']),'Inductance',cond=f"{r['f']} kHz, {r['v']:g} V, 0 A DC; tolerance ±{r['tol']} %"),
        inductance_tolerance_pct=q(dict(min=-r['tol'],max=r['tol']),'Inductance',cond=f"{r['f']} kHz, {r['v']:g} V"),
        inductance_test_frequency_kHz=q(dict(typ=r['f']),'L Test Condition',cond=f"{r['v']:g} V"),
        inductance_test_level_V=q(dict(typ=r['v']),'L Test Condition',cond=f"test signal at {r['f']} kHz (rms not stated)"),
        dcr_mohm=q(dict(max=round(r['dcr']*1000,4)),'Max. DC Resistance',cond='maximum; the sheet prints no typical value; temperature not stated'),
        rated_current_A=q(dict(max=r['ir']),'Max. Rated Current Ir',cond='maximum rated current; the sheet does not define it (no inductance drop, no temperature rise stated)'),
        temperature_max_C=dict(min=-40,max=105,cond='operating temperature including self-heating',src='ds',loc='p. 1 heading "Operating Temperature: -40 ℃ ~ +105 ℃ (Including Self-heating)"'))
    pk = dict(name=f"{r['size']} (12.5 x 12.5 mm, {r['series']})",body_mm=[12.5,12.5,h],
              pins={'1':"winding terminal (pin numbering is this record's convention)",'2':'winding terminal'},
              lands_mm=[[1,-4.95,0,2.9,5.4],[2,4.95,0,2.9,5.4]],src='ds',
              loc=f"p. 1 Shape and Dimensions: A max 12.5, B max 12.5, C max {h:g} mm; Recommended Land Pattern: I 2.9 (pad width) typ, J 7.0 (gap between the pads) typ, H 5.4 (pad length) typ")
    gaps = [dict(key='isat_A',reason='The sheet prints one "Max. Rated Current Ir" and does not say whether saturation or heating sets it; no saturation current is published.'),
            dict(key='irms_A',reason='The sheet prints one "Max. Rated Current Ir" and does not say whether saturation or heating sets it; no temperature-rise current is published.'),
            dict(key='srf_MHz',reason='Not published in the catalogue pages.'),
            dict(key='inductance_vs_current',reason='The catalogue pages have no graphs.'),
            dict(key='loss_model',reason='The catalogue pages give no core-loss or AC-resistance data and no model.')]
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Sunlord',**{'class':'inductor'},status='research record',
        summary=f"{r['L']:g} µH ±{r['tol']} % wire-wound SMD power inductor with plastic base ({r['series']}), 12.5 × 12.5 × {h:g} mm max, DCR max {r['dcr']*1000:g} mΩ, max rated current {r['ir']:g} A (definition not stated); table values only.",
        family=f"Sunlord {r['series']}, wire-wound SMD power inductor with plastic base (catalogue: 'close magnetic circuit')",variants=[f"{mpn}: the final T is the packing code (tape carrier package)"],sources=[source],package=pk,params=P,curves={},models=[],gaps=gaps,
        notes=['Isat and Irms are not published: the single "Max. Rated Current" is stored as rated_current_A and must not be read as a saturation or a heating current.',
               "Pin numbers are this record's convention; the sheet's drawing shows no start-of-winding mark."])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('pdf')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    a = ap.parse_args(argv)
    pdf = Path(a.pdf)
    table = read(pdf)
    source = dict(id='ds',kind='datasheet',url=URL,revision='Sunlord "Wire Wound SMD Power Inductors - SWRB-S Series", CATALOG 2022 p. 227-229, Revised 2022/05/15 (distributor copy)',
                  retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    failed = 0
    for mpn in (a.parts or list(table)):
        path = Path(a.out)/partlib.filename(mpn)
        if mpn not in table or (path.exists() and not a.again):
            if a.parts:
                print(mpn,'FAILED:','record exists' if path.exists() else 'not in the sheet'); failed += 1
            continue
        rec = json.loads(json.dumps(record(mpn,table[mpn],source)))
        bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
        if bad:
            print(mpn,'FAILED:','; '.join(bad)); failed += 1; continue
        partlib.write(path,rec)
        print(mpn,rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
