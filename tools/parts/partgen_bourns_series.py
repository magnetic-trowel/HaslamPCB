# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Bourns power-inductor series, from the table of the series data sheet.

    python partgen_bourns_series.py CACHE_DIR [SERIES ...] [--out records/inductor]      (no series: all)

CACHE_DIR holds the data sheets as bourns.com serves them (docs/product-datasheets/<series>.pdf). Nothing is downloaded and nothing from
the cache is committed. Every number of a row is read from the page-1 text of the sheet: a row whose text line does not split into the
declared columns (drawing dimensions fall inside some tables) must be given in OVERRIDE, read from the rendered page, and is then not
checked against the text. Body, height and land pattern are declared per series from the drawing pages (the sheets give no tolerance
for the land pattern, so only its dimensions are stored). L against current and temperature rise come from the sheet's figures (bourns_figures.py) for
the series that print them; SRR1260 has a core-loss figure instead, from which its loss model is fitted, and SRN1060 has no figure of the part at all.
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
import bourns_figures

BASE = 'https://www.bourns.com/docs/product-datasheets/'
LOSS_GAP = ('The sheet prints no core-loss, AC-resistance or impedance data; the bourns.com product pages refused the fetcher (HTTP 403, 2026-12-18), so no vendor model was retrieved.')
COMMON_GAPS = [
    ('ac_resistance_vs_frequency','Not published in the sheet; no vendor model was retrieved (bourns.com product pages refused the fetcher, HTTP 403, 2026-12-18).'),
    ('inductance_vs_current_other_temperatures','The sheet prints one L against current curve per value, without a temperature.'),
    ('inductance_vs_frequency','Not published in the sheet.'),
    ('dcr_temperature_coefficient','Not published in the sheet.'),
    ('irms_20K_rise_A','Only the 40 °C-rise Irms is tabulated; the sheet has no temperature-rise figure.'),
    ('inductance_vs_current','The sheet has no L against current figure. Known: nominal at 0 A and the drop point of the table (inductance_drop_vs_current); do not extrapolate past it.')]

S = {}
S['srp7028a'] = dict(series='SRP7028A',case='7028',tech='shielded carbonyl-powder molded lead-frame',cols='L tol q srf dcr dcrmax irms isat',dcr_unit='mohm',
    ftest=100,vtest=1.0,drop=20,isat_mark='column not marked typ or max',irms_mark='column not marked typ or max',tmax=150,tmin=-55,smin=-55,smax=150,vmax=50,
    body=(7.3,6.6),height=lambda c:(2.8,.2),lands=(2.725,2.95,3.5),rev='REV. 11/26 (PDF created 2026-11-12), 5 pages',
    dimloc='p. 2 Product Dimensions (Lead Frame Terminal): 7.3 ±0.3 × 6.6 ±0.3 mm, height 2.8 ±0.2 mm, terminals 3.0 ±0.3 mm wide × 1.8 ±0.3 mm on the bottom; Recommended Layout: pads 3.5 mm wide, 8.4 mm overall, 2.5 mm gap, so 2.95 mm long each (centres 5.45 mm apart); body_mm holds the maximum height, length and width nominal',
    qcond='100 kHz / 1 V',qmark='min',notes=['Rated voltage 50 V (General Specifications).'],OVERRIDE={})
S['srn5040ta'] = dict(series='SRN5040TA',case='5040',tech='semi-shielded ferrite drum',cols='L tol q srf dcr irms isat',dcr_unit='ohm',dcr_tol=20,
    ftest=100,vtest=1.0,drop=30,isat_mark='typical',irms_mark='typical',tmax=125,tmin=-55,smin=-55,smax=125,vmax=None,
    body=(4.95,4.95),height=lambda c:(3.9 if c in ('R60M','1R0M','1R5M','2R2M','3R3M','4R7M','6R8M','100M') else 3.8,.2),lands=(1.8,1.5,4.2),rev='REV. 06/24, 5 pages',
    dimloc='p. 1 Product Dimensions: 4.95 ±0.2 × 4.95 ±0.2 mm, height 3.9 ±0.2 mm for R60M to 100M and 3.8 ±0.2 mm for 150M to 101K (body_mm: length and width nominal, height maximum); Recommended Layout: two 1.5 × 4.2 mm pads, 2.1 mm gap (centres 3.6 mm apart)',
    qcond='100 kHz / 1 V',qmark='min',notes=[],OVERRIDE={})
S['srn5020ta'] = dict(series='SRN5020TA',case='5020',tech='semi-shielded ferrite drum',cols='L tol q srf dcr irms isat',dcr_unit='ohm',dcr_tol=20,
    ftest=100,vtest=1.0,drop=30,isat_mark='typical',irms_mark='typical',tmax=125,tmin=-55,smin=-55,smax=125,vmax=None,
    body=(5.0,5.0),height=lambda c:(1.8,.2,.1),lands=(1.8,1.5,4.7),rev='REV. 06/24, 5 pages',
    dimloc='p. 1 Product Dimensions: 5.0 ±0.2 × 5.0 ±0.2 mm, height 1.8 ±0.2 mm (note 1: without the termination, add 0.1 mm for the maximum overall size; body_mm: length and width nominal, height maximum including the termination); Recommended Layout: two 1.5 × 4.7 mm pads, 2.1 mm gap (centres 3.6 mm apart)',
    qcond='100 kHz / 1 V',qmark='min',notes=[],OVERRIDE={'6R8M':(6.8,20,15,46,0.09,1.90,2.10)})
S['srn4018ta'] = dict(series='SRN4018TA',case='4018',tech='semi-shielded ferrite drum',cols='L tol srf dcr irms isat',dcr_unit='ohm',dcr_tol=20,
    ftest=100,vtest=1.0,drop=30,isat_mark='typical',irms_mark='typical',tmax=125,tmin=-55,smin=-55,smax=125,vmax=None,
    body=(4.0,4.0),height=lambda c:(1.8,),lands=(1.4,1.4,4.2),rev='REV. 06/25, 5 pages',
    dimloc='p. 1 Product Dimensions: 4.0 ±0.2 × 4.0 ±0.2 mm, height 1.8 mm max (body_mm: length and width nominal, height maximum); Recommended Layout: two 1.4 × 4.2 mm pads, 4.2 mm overall (centres 2.8 mm apart)',
    qcond=None,qmark=None,notes=['The sheet says the series is available but not recommended for new designs (possible alternative: SRN4018BTA).','Isat and Irms are equal in most rows, as printed.'],
    OVERRIDE={'4R7M':(4.7,20,50,.07,2,2),'6R8M':(6.8,20,40,.098,1.7,1.7),'220M':(22,20,20,.29,.9,.9),'330M':(33,20,12,.405,.75,.75)})
S['srn8040ta'] = dict(series='SRN8040TA',case='8040',tech='semi-shielded ferrite drum',cols='L tol q srf dcr irms isat',dcr_unit='mohm',dcr_tol=20,
    ftest=1000,vtest=1.0,drop=30,isat_mark='typical',irms_mark='typical',tmax=125,tmin=-55,smin=-55,smax=125,vmax=None,
    body=(8.0,8.0),height=lambda c:(4.2 if c=='R50Y' else 3.7,.3),lands=(2.85,2.8,6.6),rev='REV. 10/25, 6 pages',
    dimloc='p. 1 Product Dimensions: 8.0 ±0.3 × 8.0 ±0.3 mm, height 4.2 ±0.3 mm max for R50Y and 3.7 ±0.3 mm max for 1R0Y to 471M, printed with both a tolerance and MAX. (body_mm: length and width nominal, height with the tolerance added); Recommended Layout: two 2.8 × 6.6 mm pads, 8.5 mm overall (centres 5.7 mm apart)',
    qcond='1 MHz',qmark='min',notes=['SRN8040TA-471M prints an Isat (0.60 A) below its Irms (0.63 A).'],
    OVERRIDE={'R50Y':(.5,30,20,165,5.5,12.0,17.0),'1R0Y':(1.0,30,15,85,8.2,8.5,13.8),'3R3Y':(3.3,30,15,48,15,6.6,8.0),'3R6Y':(3.6,30,15,42,15,6.4,7.6),
              '8R2M':(8.2,20,15,27,30,4.8,5.3),'560M':(56,20,12,10.5,160,1.75,1.9),'181M':(180,20,10,6.5,490,.91,1.04),'221M':(220,20,10,5.5,610,.85,.99)})
S['srn1060'] = dict(series='SRN1060',figures=False,case='1060',tech='semi-shielded ferrite drum',cols='L tol q qfreq srf dcrmax irms isat',dcr_unit='ohm',
    ftest=100,vtest=1.0,drop=30,isat_mark='column not marked typ or max',irms_mark='column not marked typ or max',tmax=125,tmin=-40,smin=-40,smax=125,vmax=None,
    body=(10.0,9.8),height=lambda c:(6.0,),lands=(3.55,3.0,10.2),rev='REV. 05/25, 3 pages',
    dimloc='p. 1 Product Dimensions: 9.8 ±0.3 × 10.0 ±0.3 mm, height 6.0 mm max (body_mm: length and width nominal, longer side first, height maximum); Recommended Layout: two 3.0 × 10.2 mm (ref.) pads, 4.1 mm (ref.) gap (centres 7.1 mm apart)',
    qcond='reference value, at the test frequency of the row',qmark='ref',notes=[],OVERRIDE={'471M':(470,20,13,0.796,2,0.95,0.80,0.80)})
S['srr1260'] = dict(series='SRR1260',figures=False,at='',case='1260',tech='shielded ferrite drum',cols='L tol q qfreq srf dcrmax irmsmax isat kfac',dcr_unit='mohm',
    ftest=None,vtest=0.1,drop=25,isat_mark='typical',irms_mark='maximum',tmax=125,tmin=-40,smin=-40,smax=125,vmax=None,
    body=(12.5,12.5),height=lambda c:(6.0,.5),lands=(4.85,2.9,5.4),rev='REV. 03/26, 4 pages',
    dimloc='p. 1 Product Dimensions: 12.5 ±0.3 × 12.5 ±0.3 mm, height 6.0 ±0.5 mm (body_mm: length and width nominal, height maximum); p. 2 Recommended Layout: two 2.9 × 5.4 mm (ref.) pads, 6.8 mm (ref.) gap (centres 9.7 mm apart)',
    qcond='typical, at the test frequency of the row',qmark='typ',notes=['The sheet prints a K-factor for core flux density: Bp-p (gauss) = K x L (µH) x ΔI (A, peak to peak).'],
    OVERRIDE={'680M':(68,20,22,2.52,7.43,110.0,2.10,2.10,17),'151K':(150,10,20,0.796,5.00,260.0,1.55,1.55,11),'331K':(330,10,22,0.796,3.20,580.0,1.15,1.10,8),'681K':(680,10,18,0.796,2.20,1150.0,0.80,0.75,5)})

SUFFIX_TOL = {'Y':30,'M':20,'K':10}


def page_text(pdf):
    return subprocess.run(['pdftotext','-layout','-f','1','-l','1',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')


def parse(cfg,text):
    """{code: numbers} for the rows whose line splits into the declared columns."""
    cols = cfg['cols'].split()
    out = {}
    for line in text.splitlines():
        m = re.match(rf"\s*{cfg['series']}-(\w+)\b\s*(.*)$",line)
        if not m:
            continue
        nums = []
        for t in m[2].replace('±',' ').split():
            try:
                nums.append(float(t))
            except ValueError:
                break
        if len(nums) == len(cols):
            out[m[1]] = tuple(nums)
    return out


def code_L(code):
    """Inductance in uH from the value code (R22 = 0.22, 1R5 = 1.5, 100 = 10, 101 = 100)."""
    c = code[:-1]
    if 'R' in c:
        return float(c.replace('R','.'))
    return float(c[:2])*10**int(c[2]) if len(c)==3 else None


def sig(x,n=4):
    return float(f'{x:.{n}g}')


def build(cfg,code,vals,source,fig=None,loss=None):
    mpn = f"{cfg['series']}-{code}"
    v = dict(zip(cfg['cols'].split(),vals))
    L,tol = v['L'],int(v['tol'])
    exp = code_L(code)
    if exp is not None and abs(exp-L)>1e-9:
        raise ValueError(f'{mpn}: value code says {exp} µH, row says {L}')
    if SUFFIX_TOL.get(code[-1]) != tol:
        raise ValueError(f'{mpn}: tolerance letter {code[-1]} against ±{tol} %')
    loc = f"p. 1 Electrical Specifications table, row {mpn}"
    q = lambda d,col,**k: dict(d,src='ds',loc=f"{loc}, {col} column",**k)
    drop = cfg['drop']
    freq = v.get('ftest') or cfg['ftest']
    if cfg['series']=='SRR1260':
        freq,vt = (100 if tol==30 else 1,0.1)      # General Specifications: 1R0Y to 8R2Y at 100 kHz / 0.1 V, 100M to 102K at 1 kHz / 0.1 V
    else:
        vt = cfg['vtest']
    at = cfg.get('at','25 °C')                        # the sheet's own heading; '' when it states no temperature
    tail,head = (f', {at}',f'{at}; ') if at else ('; temperature not stated','temperature not stated; ')
    P = {}
    P['inductance_uH'] = q(dict(typ=L),'L',cond=f"{freq:g} kHz, {vt:g} V, 0 A DC{tail}; tolerance ±{tol} %")
    P['inductance_tolerance_pct'] = q(dict(min=-tol,max=tol),'Tol.',cond=f"{freq:g} kHz, {vt:g} V")
    P['inductance_test_frequency_kHz'] = dict(typ=freq,cond=f"{vt:g} V test signal",src='ds',loc='p. 1 table header / General Specifications')
    P['inductance_test_level_V'] = dict(typ=vt,cond=f"test signal at {freq:g} kHz (rms not stated)",src='ds',loc='p. 1 table header / General Specifications')
    if 'q' in v:
        qk = dict(typ=v['q']) if cfg['qmark'] in ('typ','ref') else dict(min=v['q'])
        qf = f"{v['qfreq']:g} MHz" if 'qfreq' in v else cfg['qcond']
        P['q_ratio'] = q(qk,'Q',cond=(f"{cfg['qmark'] or ''} quality factor at {qf}").strip() if cfg['qmark']=='min' else f"{cfg['qcond']}; {qf}")
        if cfg['qmark']=='min':
            P['q_ratio']['cond'] = f"minimum quality factor at {qf}"
    dcr_col = 'DCR'
    if 'dcrmax' in v and 'dcr' not in v:
        d = v['dcrmax']*(1000 if cfg['dcr_unit']=='ohm' else 1)
        P['dcr_mohm'] = q(dict(max=round(d,4)),'DCR Max.',cond=f'{head}maximum (the sheet prints no typical value)')
    else:
        d = v['dcr']*(1000 if cfg['dcr_unit']=='ohm' else 1)
        if 'dcrmax' in v:
            P['dcr_mohm'] = q(dict(typ=round(d,4),max=round(v['dcrmax'],4)),'DCR Typ. and Max.',cond=at or 'temperature not stated')
        else:
            t = cfg['dcr_tol']
            P['dcr_mohm'] = q(dict(min=round(d*(1-t/100),4),typ=round(d,4),max=round(d*(1+t/100),4)),'DCR',
                              cond=f'{head}table value is nominal with ±{t} % tolerance (column header "DCR ±{t} %"); min and max computed from that tolerance',method='computed')
    if cfg['cols'].split().count('dcrmax') and 'dcr' in v:
        pass
    if 'srf' in v:
        P['srf_MHz'] = q(dict(typ=v['srf']),'SRF Typ.',cond='typical')
    ik = 'irmsmax' if 'irmsmax' in v else 'irms'
    I,Isat = v[ik],v['isat']
    imk = dict(max=I) if cfg['irms_mark']=='maximum' else dict(typ=I)
    P['irms_A'] = q(imk,'Irms',cond=f"DC current for 40 °C temperature rise (General Specifications \"Temperature Rise ... 40 °C at rated Irms\"); {cfg['irms_mark']}; test board not stated")
    P['irms_40K_rise_A'] = q(dict(imk),'Irms',cond=f"{cfg['irms_mark']}, 40 °C rise; test board not stated")
    P['isat_A'] = q(dict(typ=Isat),'Isat',cond=f"DC current at which inductance drops {drop} % (General Specifications); {head}{cfg['isat_mark']}")
    P[f'isat_{drop}pct_A'] = q(dict(typ=Isat),'Isat',cond=f"{drop} % inductance drop{tail}")
    if 'kfac' in v:
        P['core_flux_k_factor_G_per_uH_A'] = q(dict(typ=v['kfac']),'K-Factor',cond='Bp-p (gauss) = K x L (µH) x ΔI (A, peak to peak); used with the sheet\'s core-loss figure')
    P['temperature_max_C'] = dict(min=cfg['tmin'],max=cfg['tmax'],cond='operating temperature, temperature rise included',src='ds',loc='p. 1 General Specifications, Operating Temperature')
    P['storage_temperature_C'] = dict(min=cfg['smin'],max=cfg['smax'],cond='',src='ds',loc='p. 1 General Specifications, Storage Temperature')
    if cfg['vmax']:
        P['voltage_max_V'] = dict(max=cfg['vmax'],cond='rated voltage',src='ds',loc='p. 1 General Specifications, Rated Voltage')
    w,dp = cfg['body']
    nom,*tol_h = cfg['height'](code)                 # as printed: nominal, tolerance, addition for the termination; or the maximum alone
    h = round(nom+sum(tol_h),3)
    if tol_h:
        P['body_thickness_mm'] = dict(min=round(nom-tol_h[0],3),typ=nom,max=h,cond=f'height {nom:g} ±{tol_h[0]:g} mm'+(f'; the maximum adds the {tol_h[1]:g} mm of note 1 for the termination' if len(tol_h)>1 else '')
            +('; printed with both a tolerance and MAX., the maximum here is the larger reading' if cfg['series']=='SRN8040TA' else ''),src='ds',loc=cfg['dimloc'][:4]+' Product Dimensions')
    define(P,drop=drop,rise=40)                      # p. 1 General Specifications: Rated Current (Inductance Drop), Temperature Rise
    px,pw,ph = cfg['lands']
    pk = dict(name=f"{cfg['case']} ({w:g} x {dp:g} mm, {cfg['series']})",body_mm=[w,dp,h],
              pins={'1':"winding terminal (not polarity marked; pin numbering is this record's convention)",'2':'winding terminal'},
              lands_mm=[[1,-px,0,pw,ph],[2,px,0,pw,ph]],src='ds',loc=cfg['dimloc'])
    C = {'inductance_drop_vs_current':dict(x='current_A',y='drop_fraction',points=[[0.0,0.0],[Isat,drop/100]],
         cond=f"{head}drop relative to the zero-current inductance; {cfg['isat_mark']} Isat",src='ds',loc=f"{loc}, Isat column; General Specifications",method='table')}
    gaps = [dict(key='loss_model',reason=LOSS_GAP)]
    if cfg['series']=='SRR1260' and not loss:
        gaps[0] = dict(key='loss_model',reason='The core-loss figure (p. 2) could not be read.')
    gaps += [dict(key=k,reason='The sheet has no L against current figure.' if k=='inductance_vs_current_other_temperatures' and cfg.get('figures') is False else r) for k,r in COMMON_GAPS]
    if not cfg['vmax']:
        gaps.append(dict(key='voltage_max_V',reason='No rated or operating voltage is stated in the sheet.'))
    dcr_txt = (f"max {P['dcr_mohm']['max']:g} mΩ" if 'dcrmax' in v and 'dcr' not in v else
               (f"{P['dcr_mohm']['typ']:g}/{P['dcr_mohm']['max']:g} mΩ typ/max" if cfg.get('dcr_tol') is None else f"{P['dcr_mohm']['typ']:g} mΩ ±{cfg['dcr_tol']} %"))
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Bourns',**{'class':'inductor'},status='research record',
        summary=f"{L:g} µH ±{tol} % {cfg['tech']} power inductor ({cfg['series']}), {w:g} × {dp:g} × {h:g} mm, DCR {dcr_txt}{' at '+at if at else ''}, Isat {Isat:g} A at {drop} % drop, Irms {I:g} A at 40 °C rise; table values only.",
        family=f"Bourns {cfg['series']}, {cfg['tech']}, power inductor",variants=[f'{mpn} (only orderable form)'],sources=[source],package=pk,params=P,curves=C,models=[],gaps=gaps,
        notes=[f"Isat: {cfg['isat_mark']}, {drop} % inductance drop; Irms: {cfg['irms_mark']}, 40 °C rise. "+(f'Electrical specifications at {at}.' if at else 'The sheet states no temperature for its electrical specifications.'),
               "Pin numbers are this record's convention; the sheet's drawing shows no start-of-winding mark.",
               'Table values only.']+cfg['notes'])
    if fig:
        bourns_figures.attach(rec,fig,Isat,drop,I)
    if loss:
        core_loss(rec,v['kfac'],L,loss)
    return rec


def core_loss(rec,K,L,loss):
    """The sheet's core-loss curves on this value's own ripple current (Bp-p = K L dI) and the power-law fit as its loss model."""
    curves,f = loss
    swing = K*L                                      # gauss per ampere, peak to peak
    where = f'p. 2 "Core Loss vs. Flux Density" and p. 1 K-Factor {K:g}'
    ends = ', '.join(f'{mhz*1000:g} kHz at {sig(pts[-1][0],2):g}' for mhz,pts in curves if pts[-1][0]<900)
    how = f"flux density turned into ripple current with the sheet's Bp-p (gauss) = K x L (µH) x ΔI: {swing:.4g} gauss per A"
    for mhz,pts in curves:
        rec['curves'][f"core_loss_{f'{mhz:g}MHz' if mhz>=1 else f'{mhz*1000:g}kHz'}_vs_ripple"] = dict(x='ripple_pp_A',y='core_loss_mW',points=[[sig(b/swing),sig(p)] for b,p in pts],
            cond=f"{mhz*1000:g} kHz; core loss only; {how}; waveform, DC bias and temperature not stated",src='ds',loc=f'{where}, curve {mhz*1000:g} kHz; axes log 10-1000 gauss, log 0.01-10000 mW',method='digitized',
            uncertainty=f"±3 % in flux density and ±5 % in loss from the logarithmic axes; straight lines between the points stay within 2 % of the drawn curve in loss; K is printed to {'one digit' if K<10 else 'two or three digits'} (±{.5/K:.1%} in flux density)")
    rec['loss_model'] = dict(expr='P_W = k*(f_Hz/1e6)**a*dI_A**b',coefficients=dict(k=sig(1e-3*f['k']*swing**f['b']),a=sig(f['a']),b=sig(f['b'])),
        valid=f"core loss only; 0.1-1 MHz; peak-to-peak ripple dI_A of {sig(100/swing,3):g}-{sig(1000/swing,3):g} A (100-1000 gauss), but curves end earlier: {ends} gauss, beyond which the fit is an extrapolation; waveform, DC bias and temperature are not stated by the sheet",
        method='fit',src='ds',loc=where,
        note=f"Large-signal core loss: least squares on ln P of P_mW = {sig(f['k'])}*(f/1 MHz)**{sig(f['a'])}*(Bp-p/1 gauss)**{sig(f['b'])} to the seven curves from 100 gauss up; the fit is {f['low']:+.0%} to {f['high']:+.0%} from the curves, "
             f"rms {f['rms']:.0%}; {how}. Below 100 gauss use the curves (curves.core_loss_*_vs_ripple). Copper loss is not in it: add I_rms**2 times dcr_mohm; the sheet has no AC resistance, so winding loss at the ripple frequency is a gap.")
    rec['gaps'] = [g for g in rec['gaps'] if g['key']!='loss_model']
    rec['notes'] = [n for n in rec['notes'] if n!='Table values only.']
    rec['ambiguities'] = rec.get('ambiguities',[])+[dict(kind='figure',keys=['core_loss_200kHz_vs_ripple','core_loss_300kHz_vs_ripple'],
        says='The figure draws two dark red curves; its legend gives dark red to 300 kHz and blue to 200 kHz, and no curve is blue.',used='the upper red curve as 300 kHz and the lower one as 200 kHz: loss rises with frequency in every other pair')]
    rec['summary'] = rec['summary'].replace('; table values only.','; core loss against ripple from the sheet\'s figure and K-factor.')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    ap.add_argument('--dump',action='store_true',help='print the parsed table and stop')
    a = ap.parse_args(argv)
    failed = 0
    for key in (a.series or S):
        cfg = S[key]
        pdf = Path(a.cache)/f'{key}.pdf'
        data = pdf.read_bytes()
        text = page_text(pdf)
        rows = parse(cfg,text)
        codes = []
        for line in text.splitlines():
            m = re.match(rf"\s*{cfg['series']}-(\w+)\b",line)
            if m:
                codes.append(m[1])
        for c in cfg['OVERRIDE']:
            if c not in codes:
                print(key,c,'FAILED: override for a row not on the page'); failed += 1
        rows = {c:cfg['OVERRIDE'].get(c,rows.get(c)) for c in codes}
        bad = [c for c,r in rows.items() if r is None]
        if bad:
            print(key,'FAILED: unreadable rows without override:',' '.join(bad)); failed += 1; continue
        if a.dump:
            for c,r in rows.items():
                print(key,c,r)
            continue
        source = dict(id='ds',kind='datasheet',url=BASE+key+'.pdf',revision=f"{cfg['series']} Series data sheet, {cfg['rev']}",
                      retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(data).hexdigest())
        figs,unread = ({},[]) if cfg.get('figures') is False else bourns_figures.read(pdf,cfg['series'],{c:r[0] for c,r in rows.items()})
        for u in unread:
            print(key,'FIGURE NOT READ:',u)
        loss = bourns_figures.core_loss(pdf) if key=='srr1260' else None
        for code,vals in rows.items():
            path = Path(a.out)/partlib.filename(f"{cfg['series']}-{code}")
            if path.exists() and not a.again:
                continue
            try:
                rec = build(cfg,code,vals,source,figs.get(code),loss)
            except ValueError as e:
                print(e); failed += 1; continue
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                print(rec['mpn'],'FAILED:','; '.join(bad)); failed += 1; continue
            partlib.write(path,rec)
            print(rec['mpn'],rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
