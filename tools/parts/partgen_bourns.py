# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for further values of a Bourns power-inductor series, from the table of its data sheet.

    python partgen_bourns.py CACHE_DIR [PART ...] [--out records/inductor]      (no part: all values of every series not yet in the library)

CACHE_DIR holds the series data sheets (srn6045ta.pdf, srp4020ta.pdf, as bourns.com serves them). Nothing is downloaded and nothing from the
cache is committed. Each series has one finished record in the library (SERIES[...]['sibling']); what does not depend on the inductance value
(package, lands, temperature limits, shared gaps) is taken from it. The rows are declared below, one tuple per value, in the order of the table
columns; the generator refuses a value that is not a token of that row's line of the page text. Rows whose line the text layer scrambles
(drawing dimensions inside the table) are listed in SCRAMBLED: they were read from the rendered page and only the part number is checked.
L and temperature rise against current come from the sheet's figures (bourns_figures.py); it has no loss data.
"""
import argparse
import copy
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
import bourns_figures

# srn6045ta columns: L uH, tolerance %, Q min, SRF MHz typ, DCR mohm (+-20 %), Irms A typ, Isat A typ
SRN = {
 '1R0Y':(1.0,30,15,110,10,8.00,13.50),'1R2Y':(1.2,30,15,90,10.5,7.50,12.5),'1R5Y':(1.5,30,15,75,11.7,7.00,12.0),
 '2R2Y':(2.2,30,15,55,15,6.00,9.50),'3R3Y':(3.3,30,15,45,21,5.00,7.80),'3R6Y':(3.6,30,15,42,22.5,4.90,7.40),
 '4R7M':(4.7,20,15,40,26,4.50,6.80),'6R3M':(6.3,20,15,35,33,3.80,5.90),'6R8M':(6.8,20,15,30,34,3.60,5.70),
 '8R2M':(8.2,20,15,27,46,3.40,5.10),'100M':(10,20,15,25,52,3.20,4.60),'120M':(12,20,15,22,65,3.00,4.00),
 '150M':(15,20,15,20,71,2.80,3.80),'220M':(22,20,15,17,96,2.30,3.30),'330M':(33,20,15,13,145,1.80,2.50),
 '470M':(47,20,15,12,200,1.60,2.00),'560M':(56,20,15,11,230,1.40,1.80),'680M':(68,20,15,10,305,1.10,1.60),
 '820M':(82,20,15,9,365,0.98,1.50),'101M':(100,20,15,8.5,456,0.92,1.33),'121M':(120,20,15,7,500,0.85,1.20),
 '151M':(150,20,15,6.5,626,0.75,1.10),'181M':(180,20,15,6,745,0.68,1.00),'221M':(220,20,15,5,900,0.60,0.88),
 '331K':(330,10,15,4,1400,0.55,0.60),'471K':(470,10,15,3,2050,0.40,0.50)}
# srp4020ta columns: L uH, tolerance %, Q min, SRF MHz typ, DCR typ mohm, DCR max mohm, Irms A, Isat A (20 % drop)
SRP = {
 'R10Y':(0.10,30,5,300,3.2,4,12,35),'R22Y':(0.22,30,10,270,6.6,7.3,11,24),'R33M':(0.33,20,10,130,7.8,8.6,10,18),
 'R47M':(0.47,20,10,120,11.2,14,8.0,12),'R56M':(0.56,20,10,105,13.5,16,7.3,10),'R68M':(0.68,20,10,100,16,19,7.0,10),
 '1R0M':(1.0,20,10,65,22,27,5.0,8.5),'1R2M':(1.2,20,10,64,25,30,4.8,7.8),'1R5M':(1.5,20,10,62,34.8,42,4.5,7.0),
 '2R2M':(2.2,20,10,45,51,61,4.0,6.0),'3R3M':(3.3,20,10,40,69,76,3.5,4.0),'4R7M':(4.7,20,10,27,95,105,2.6,3.5),
 '5R6M':(5.6,20,10,25,112,125,2.2,3.0),'6R8M':(6.8,20,10,24,150,172,2.1,2.8),'8R2M':(8.2,20,10,21,158,180,2.0,2.5),
 '100M':(10.0,20,10,19,215,243,1.8,2.3),'150M':(15.0,20,10,17,325,374,1.5,1.9),'220M':(22.0,20,10,12,470,500,1.2,1.4)}
KEEP = {'SRN6045TA-100M','SRN6045TA-4R7M','SRN6045TA-220M','SRP4020TA-100M','SRP4020TA-2R2M'}      # finished by hand before this generator: never rewritten
SCRAMBLED = {'SRP4020TA-R10Y','SRP4020TA-R22Y','SRP4020TA-R68M','SRP4020TA-2R2M','SRP4020TA-3R3M','SRP4020TA-150M'}
NOTES_SRN = ['Isat and Irms are typical values (column headers "Typ."), not guaranteed limits; Q is a minimum. Electrical specifications at 25 °C.',
 'Semi-shielded construction: ferrite drum core with magnetic epoxy resin coating (General Specifications, Materials: Core Ferrite; Coating Magnetic epoxy resin).',
 'Inductance is specified at 1 MHz / 1 V, not the 100 kHz common for power inductors.',
 'Packaging 1000 pcs per 13-inch reel (p. 1 Materials). Moisture sensitivity level and reflow profile: see the sheet.',
 "Pin numbers are this record's convention; the sheet's drawing shows no start-of-winding mark."]
NOTES_SRP = ['Isat and Irms columns are not marked "Typ." or "Max."; they are recorded as typ. DCR has typ and max columns. Electrical specifications at 25 °C.',
 'Construction: shielded, carbonyl powder core, enameled copper wire, Sn lead-frame terminals (Materials).',
 'Packaging 3000 pcs per 13-inch reel (p. 1 Materials). Moisture sensitivity level and reflow profile: see the sheet.',
 "Pin numbers are this record's convention; the sheet's drawing shows no start-of-winding mark."]
SERIES = {
 'SRN6045TA':dict(pdf='srn6045ta.pdf',rows=SRN,sibling='SRN6045TA-100M',tech='semi-shielded ferrite drum',drop=30,dcrtol=20,
                  isat_key='isat_30pct_A',notes=NOTES_SRN,isat_name='typical DC current at 30 % inductance drop'),
 'SRP4020TA':dict(pdf='srp4020ta.pdf',rows=SRP,sibling='SRP4020TA-100M',tech='shielded carbonyl-powder molded',drop=20,dcrtol=None,
                  isat_key='isat_20pct_A',notes=NOTES_SRP,isat_name='DC current at 20 % inductance drop (column not marked typ or max)'),
}


def fmt(x):
    return f'{x:g}'


def page_lines(pdf):
    text = subprocess.run(['pdftotext','-layout','-f','1','-l','1',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    return {l.split()[0]:l.split() for l in text.splitlines() if re.match(r'\s*SR[NPR]\d{4}TA-\w+\s',l)}


def build(series,code,sib,source,line,fig=None):
    cfg = SERIES[series]
    row = cfg['rows'][code]
    mpn = f'{series}-{code}'
    srp = series == 'SRP4020TA'
    L,tol,Q,srf = row[:4]
    dcr,dcrmax,irms,isat = (row[4],row[5],row[6],row[7]) if srp else (row[4],None,row[5],row[6])
    if mpn not in SCRAMBLED:
        toks = line.get(mpn)
        if not toks:
            raise ValueError(f'{mpn}: row not on page 1')
        for v in (L,Q,srf,dcr,dcrmax,irms,isat):
            if v is None:
                continue
            cands = {f'{v:g}',f'{v:.1f}',f'{v:.2f}'}
            if not cands & set(toks):
                raise ValueError(f'{mpn}: {v} not a token of its row {toks}')
        if not {f'±{tol}',f'±'+str(tol),'±'} & set(toks) and f'{tol}' not in ' '.join(toks):
            raise ValueError(f'{mpn}: tolerance {tol} not on its row')
    rec = copy.deepcopy(sib)
    old = sib['mpn']
    sub = lambda o: json.loads(json.dumps(o).replace(old,mpn))
    rec['mpn'] = mpn
    rec['sources'] = [s for s in sib['sources'] if s['id']=='ds']
    rec.pop('stock',None)
    rec.pop('ambiguities',None)
    rec['variants'] = [f'{mpn} (only orderable form)']
    rec['family'] = f"Bourns {series}, {cfg['tech']}, power inductor"
    pk = sub(sib['package'])
    pk['name'] = f"{series[3:7]} ({pk['body_mm'][0]:g} x {pk['body_mm'][1]:g} mm, {series})"
    pk['loc'] = sib['package']['loc']
    rec['package'] = pk
    P = {k:sub(v) for k,v in sib['params'].items() if 'figure' not in k}
    f = lambda v: round(v,4)
    P['inductance_uH']['typ'] = L
    P['inductance_tolerance_pct'].update(min=-tol,max=tol)
    for k in ('inductance_uH','inductance_tolerance_pct'):
        P[k]['cond'] = re.sub(r'±\d+ %',f'±{tol} %',P[k]['cond'])
    P['q_ratio']['min'] = Q
    P['srf_MHz']['typ'] = srf
    P['isat_A']['typ'] = isat
    P[cfg['isat_key']]['typ'] = isat
    P['irms_A']['typ'] = irms
    P['irms_40K_rise_A']['typ'] = irms
    if srp:
        P['dcr_mohm'].update(typ=dcr,max=dcrmax)
    else:
        P['dcr_mohm'].update(min=f(dcr*.8),typ=dcr,max=f(dcr*1.2))
    define(P,drop=cfg['drop'],rise=40)              # p. 1 General Specifications: Rated Current, Temperature Rise
    rec['params'] = P
    C = {'inductance_drop_vs_current':sub(sib['curves']['inductance_drop_vs_current'])}
    C['inductance_drop_vs_current']['points'] = [[0.0,0.0],[isat,cfg['drop']/100]]
    rec['curves'] = C
    why = ('The sheet prints no core-loss, AC-resistance or impedance data; the bourns.com product pages refused the fetcher (HTTP 403, 2026-12-18), so no vendor model was retrieved.')
    rec['gaps'] = [dict(key='loss_model',reason=why),
        dict(key='ac_resistance_vs_frequency',reason='Not published in the sheet; no vendor model retrieved (see loss_model gap).'),
        dict(key='inductance_vs_current_other_temperatures',reason='The sheet prints one L against current curve per value, without a temperature.'),
        dict(key='inductance_vs_frequency',reason='Not published in the sheet.'),
        dict(key='dcr_temperature_coefficient',reason='Not published in the sheet.'),
        dict(key='voltage_max_V',reason='No rated or operating voltage is stated in the sheet.'),
        dict(key='irms_20K_rise_A',reason='Only the 40 °C-rise Irms is tabulated; the sheet\'s temperature-rise figure draws all values in one panel and was not read for this record.'),
        dict(key='inductance_vs_current',reason='The sheet\'s L against current figures do not draw this value. Known: nominal at 0 A and the '
             f"{cfg['drop']} % drop point of the table (inductance_drop_vs_current); do not extrapolate past it.")]
    rec['summary'] = (f"{fmt(L)} µH ±{tol} % {cfg['tech']} power inductor ({series}), {pk['body_mm'][0]:g} × {pk['body_mm'][1]:g} × {pk['body_mm'][2]:g} mm, DCR {fmt(dcr)}"
                      + (f"/{fmt(dcrmax)} mΩ typ/max" if srp else f" mΩ ±{cfg['dcrtol']} %") + f" at 25 °C, Isat {fmt(isat)} A at {cfg['drop']} % drop, Irms {fmt(irms)} A at 40 °C rise, SRF {fmt(srf)} MHz typ; table values only.")
    rec['notes'] = cfg['notes'] + ['Table values only.']
    if fig:
        bourns_figures.attach(rec,fig,isat,cfg['drop'],irms)
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    a = ap.parse_args(argv)
    failed = 0
    for series,cfg in SERIES.items():
        want = [p for p in a.parts if p.startswith(series+'-')] if a.parts else [f'{series}-{c}' for c in cfg['rows']]
        if not want:
            continue
        pdf = Path(a.cache)/cfg['pdf']
        data = pdf.read_bytes()
        sib = partlib.load(Path(a.out)/partlib.filename(cfg['sibling']))
        ds = [s for s in sib['sources'] if s['id']=='ds'][0]
        if hashlib.sha256(data).hexdigest() != ds['sha256']:
            print(series,'FAILED: data sheet differs from the one the sibling record cites'); failed += 1; continue
        lines = page_lines(pdf)
        figs,unread = bourns_figures.read(pdf,series,{c:r[0] for c,r in cfg['rows'].items()})
        for u in unread:
            print(series,'FIGURE NOT READ:',u)
        for mpn in want:
            path = Path(a.out)/partlib.filename(mpn)
            code = mpn.split('-',1)[1]
            if (path.exists() and not a.again) or mpn in KEEP or code not in cfg['rows']:
                if a.parts:
                    print(mpn,'FAILED:','record exists' if path.exists() else 'not declared'); failed += 1
                continue
            try:
                rec = build(series,code,sib,ds,lines,figs.get(code))
            except ValueError as e:
                print(e); failed += 1; continue
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                print(mpn,'FAILED:','; '.join(bad)); failed += 1; continue
            partlib.write(path,rec)
            print(mpn,rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
