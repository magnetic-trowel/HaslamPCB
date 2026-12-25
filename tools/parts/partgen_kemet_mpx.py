# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for KEMET MPX metal-composite power inductors, from the one-page
specification sheet that the maker's group site generates for each part number.

    python partgen_kemet_mpx.py CACHE_DIR [PART ...] [--out records/inductor]

CACHE_DIR holds MPX1D<size>L<code>.pdf, one file per part (https://www.yageogroup.com/component-documentation/download/specsheet/<MPN>), fetched with the
shared fetcher. The text layer has zero-width characters between letters; they are removed first. The sheet has no land pattern and prints
DC resistance twice with one value and no typ or max label: it is stored as typ with an ambiguity entry.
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

SPEC = 'https://www.yageogroup.com/component-documentation/download/specsheet/'


def text(pdf):
    t = subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True).stdout.decode('utf-8','replace')
    return t.replace('​','')


def parse(pdf):
    t = text(pdf)
    g = lambda pat: re.search(pat,t,re.S|re.M)
    mpn = g(r'^\s*(MPX1D\d{4}L\w+)\s*$')
    m = {k:g(p) for k,p in dict(
        mpn=r'^\s*(MPX1D\d{4}L\w+)\s*$',
        L=r'Inductance\s+([\d.]+) uH \(([\d.]+) MHz\)',tol=r'Inductance Tolerance\s+(\d+)%',
        irms=r'Rated Current\s+([\d.]+) A \(Irms, (\d+)C Rise',
        isat=r'Saturation Current\s+([\d.]+) A \(Isat, 20% Drop In\s+Inductance\), ([\d.]+) A \(Isat, 30%',
        temp=r'Temperature Range\s+(-?\d+)/\+(\d+)°C',dcr=r'DC Resistance\s+([\d.]+) mOhms\s+DC Resistance\s+([\d.]+) mOhms',
        srf=r'Self-Resonant Frequency\s+([\d.]+) MHz',dl=r'\n\s*L\s+([\d.]+)mm \+/-([\d.]+)mm',dw=r'\n\s*W\s+([\d.]+)mm \+/-([\d.]+)mm',dt=r'\n\s*T\s+([\d.]+)mm MAX',
        gen=r'Generated (\d+/\d+/\d+)').items()}
    miss = [k for k,v in m.items() if not v]
    if miss:
        raise ValueError(f'{pdf.name}: not found on the sheet: {miss}')
    if m['dcr'][1]!=m['dcr'][2]:
        raise ValueError(f'{pdf.name}: the two DC resistance lines differ')
    return m,t


def record(m,pdf):
    mpn = m['mpn'][1]
    size = mpn[5:9]
    L = float(m['L'][1])
    c = mpn[10:]
    exp = float(c.replace('R','.')) if 'R' in c else float(c[:2])*10**int(c[2])
    if c.startswith('R'):
        exp = float('0.'+c[1:])
    if abs(exp-L)>1e-9:
        raise ValueError(f'{mpn}: name says {exp} µH, sheet says {L}')
    tol = int(m['tol'][1])
    loc = 'p. 1 Specifications'
    q = lambda v,**k: dict(v,src='ds',loc=f'{loc}, {k.pop("col")}',**k)
    P = dict(
        inductance_uH=q(dict(typ=L),col='Inductance',cond=f"{float(m['L'][2])*1000:g} kHz, 0 A DC; tolerance ±{tol} %; level not stated"),
        inductance_tolerance_pct=q(dict(min=-tol,max=tol),col='Inductance Tolerance',cond=f"{float(m['L'][2])*1000:g} kHz"),
        inductance_test_frequency_kHz=q(dict(typ=float(m['L'][2])*1000),col='Inductance',cond='test level not stated'),
        dcr_mohm=q(dict(typ=float(m['dcr'][1])),col='DC Resistance',cond='printed twice with the same value and no typ or max label; temperature not stated'),
        srf_MHz=q(dict(typ=float(m['srf'][1])),col='Self-Resonant Frequency',cond='not marked typ or min'),
        isat_A=q(dict(typ=float(m['isat'][1])),col='Saturation Current',cond='Isat at 20 % drop in inductance; not marked typ or min; temperature not stated'),
        isat_20pct_A=q(dict(typ=float(m['isat'][1])),col='Saturation Current',cond='20 % inductance drop'),
        isat_30pct_A=q(dict(typ=float(m['isat'][2])),col='Saturation Current',cond='30 % inductance drop'),
        irms_A=q(dict(typ=float(m['irms'][1])),col='Rated Current',cond=f"Irms, {m['irms'][2]} °C rise by self heating; not marked typ or max; test board not stated"),
        irms_40K_rise_A=q(dict(typ=float(m['irms'][1])),col='Rated Current',cond='40 °C rise by self heating; test board not stated'),
        temperature_max_C=q(dict(min=float(m['temp'][1]),max=float(m['temp'][2])),col='Temperature Range',cond='operating range; whether self-heating is included is not stated'))
    if m['irms'][2]!='40':
        raise ValueError(f'{mpn}: rise {m["irms"][2]} K, not 40')
    define(P,drop=20,rise=40)
    L_,W_,T_ = float(m['dl'][1]),float(m['dw'][1]),float(m['dt'][1])
    pk = dict(name=f"{size} ({L_:g} x {W_:g} mm, MPX1D{size})",body_mm=[L_,W_,T_],
              pins={'1':"winding terminal (pin numbering is this record's convention)",'2':'winding terminal'},src='ds',
              loc=f"p. 1 Dimensions: L {L_:g} ±{m['dl'][2]}, W {W_:g} ±{m['dw'][2]}, T {T_:g} max mm; the sheet has no land pattern and its G dimension is not defined in the text")
    i20,i30 = float(m['isat'][1]),float(m['isat'][2])
    C = {'inductance_drop_vs_current':dict(x='current_A',y='drop_fraction',points=[[0.0,0.0],[i20,0.2],[i30,0.3]],cond='drop relative to the zero-current inductance; Isat at 20 % and 30 % as printed',
         src='ds',loc=f'{loc}, Saturation Current',method='table')}
    gaps = [dict(key='inductance_vs_current',reason='The one-page sheet has no graph. Known: nominal at 0 A and the 20 % and 30 % drop points (inductance_drop_vs_current).'),
            dict(key='loss_model',reason='The sheet gives no core-loss or AC-resistance data and no model.')]
    source = dict(id='ds',kind='datasheet',url=SPEC+mpn,revision=f"KEMET / YAGEO generated specification sheet for {mpn}, 'Generated {m['gen'][1]}' (no revision)",
                  retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='KEMET',**{'class':'inductor'},status='research record',
        summary=f"{L:g} µH ±{tol} % shielded molded metal-composite power inductor (MPX1D{size}), {L_:g} × {W_:g} × {T_:g} mm max, DCR {float(m['dcr'][1]):g} mΩ, Isat {i20:g}/{i30:g} A at 20/30 % drop, Irms {float(m['irms'][1]):g} A at 40 °C rise, SRF {float(m['srf'][1]):g} MHz; one-page sheet values.",
        family=f"KEMET MPX1D{size}, shielded molded metal-composite-core power inductor (sheet: 'SMD Molded', 'Metal Composite')",variants=[],sources=[source],package=pk,params=P,curves=C,models=[],gaps=gaps,
        ambiguities=[dict(kind='document',keys=['dcr_mohm'],says='The sheet prints "DC Resistance" twice with the same value and no typ or max label.',used='the value stored as typ')],
        notes=['Isat, Irms and SRF are printed without typ, min or max marking.','Pin numbers are this record\'s convention; the sheet has no pin drawing.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    a = ap.parse_args(argv)
    files = sorted(p for p in Path(a.cache).glob('MPX1D*.pdf'))
    failed = 0
    for pdf in files:
        if a.parts and pdf.stem not in a.parts:
            continue
        path = Path(a.out)/partlib.filename(pdf.stem)
        if path.exists() and not a.again:
            continue
        try:
            m,_ = parse(pdf)
            if m['mpn'][1]!=pdf.stem:
                raise ValueError(f'{pdf.name}: sheet is for {m["mpn"][1]}')
            rec = json.loads(json.dumps(record(m,pdf)))
        except ValueError as e:
            print(e); failed += 1; continue
        bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
        if bad:
            print(pdf.stem,'FAILED:','; '.join(bad)); failed += 1; continue
        partlib.write(path,rec)
        print(pdf.stem,rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
