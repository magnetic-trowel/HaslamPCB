# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for Abracon radio-frequency chip inductors: multilayer AIMC and wire-wound AISC, with the automotive AIMC-Q and AISC-Q.

    python partgen_abracon_rf.py CACHE_DIR [SERIES ...] [--out records/inductor]

CACHE_DIR holds SERIES.pdf with its address in SERIES.pdf.url. Dimensions, lands, the order of the columns and the meaning of the rated current are written down in
SHEETS as read from the sheets; the revision, the dimension row and the sentence on the current are checked against the text. Values outside the E24 series are left out.
The records carry the tolerance code J (5 %) where the table offers it, else S (0.3 nH), else K (10 %). Table rows that do not read are printed.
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
from ratings import define

LAYERS,WOUND = 'multilayer ceramic chip inductor','wire-wound ceramic chip inductor'
AEC = ' (AEC-Q200)'
WARM = 'chip surface temperature rises by 20 °C'
# Columns after the tolerance: q minimum or typical Q, f test frequency (or L/Q), a..: typical Q at a frequency in MHz, s SRF in MHz, S in GHz, r ohm, i mA, m marking.
# kind, case, body (length, width, height), its row, lands (pad length, gap, pad width) or None, columns, Q column is, rise, sentence, its words here, lowest temperature, revision
SHEETS = {
 'AIMC-0201':(LAYERS,'0201 (0603 metric)',(.6,.3,.35),'0.60±0.05 0.30±0.05 0.30±0.05',None,'500 800 1800 f s r i',None,20.,'∆T ≤ 20˚C','temperature rises by at most 20 °C',-55.,'REVISION: F 08-16-23'),
 'AIMC-0402':(LAYERS,'0402 (1005 metric)',(1.,.5,.65),'1.00±0.15 0.50±0.15 0.50±0.15',None,'f q s r i','min',20.,'∆L/L (initial) ≥ -5% or ∆T ≤ 20˚C',
              'inductance falls by at most 5 % or temperature rises by at most 20 °C',-55.,'Revised: 02.26.16'),
 'AIMC-0402HQ':(LAYERS+' with high Q','0402 (1005 metric)',(1.,.6,.65),'1.0±0.15 0.6±0.15 0.5±0.15 0.25±0.1 0.45~0.55 0.40~0.50 0.55~0.65',(.45,.5,.6),'q f 100 250 900 1800 s r i m','min',20.,
                'ΔT ≤ 20˚C','temperature rises by at most 20 °C',-55.,'Revised: 11.27.12'),
 'AIMC-0603':(LAYERS,'0603 (1608 metric)',(1.6,.8,.95),'1.60±0.20 0.80±0.15 0.80±0.15',None,'q f s r i','typ',20.,'∆L/L (initial) ≥ -5% or ∆T ≤ 20˚C',
              'inductance falls by at most 5 % or temperature rises by at most 20 °C',-55.,'REVISED: 08-09-19'),
 'AIMC-0805':(LAYERS,'0805 (2012 metric)',(2.,1.25,1.05),'2.00 ± 0.20 1.25 ± 0.20 0.85 ± 0.20',None,'f q s r i','min',40.,'∆T ≤ 40˚C','temperature rises by at most 40 °C',-55.,'REVISED: 01-10-20'),
 'AIMC-Q0402':(LAYERS+AEC,'0402 (1005 metric)',(1.,.5,.6),'1.00 ± 0.1 0.50 ± 0.1 0.50 ± 0.1',None,'q f S r i','min',25.,'∆T ≤ 25˚C','temperature rises by at most 25 °C',-55.,'REVISION: A 06-04-26'),
 'AIMC-Q0603':(LAYERS+AEC,'0603 (1608 metric)',(1.6,.8,.95),'1.60 ± 0.15 0.80 ± 0.15 0.80 ± 0.15',None,'q f S r i','min',25.,'∆T ≤ 25˚C','temperature rises by at most 25 °C',-55.,'REVISION: IR 11-13-23'),
 'AISC-0402':(WOUND,'0402 (1005 metric)',(1.2,.7,.65),'1.10±0.1 0.60±0.1 0.55±0.1 0.50±0.1 0.20±0.1 0.65 0.35 0.50',(.35,.5,.65),'q f s r i','min',20.,'20ºC TYP. )','temperature rises by typically 20 °C',None,'REVISED: 10-02-26'),
 'AISC-0603':(WOUND,'0603 (1608 metric)',(1.8,1.12,1.02),'1.8 1.12 1.02 0.38 0.80 0.30 1.02 0.64 0.64',(.64,.64,1.02),'q f r i s','min',20.,'chip surface temperature rose just 20ºC',WARM,-40.,'Revised: 09.16.13'),
 'AISC-1206':(WOUND,'1206 (3216 metric)',(3.56,2.16,1.52),'3.56 2.16 1.52 0.51 1.6±0.2 0.5±0.2 1.93 1.02 1.78',(1.02,1.78,1.93),'q f r i s','min',20.,'chip surface temperature rose just 20',WARM,-40.,'Revised: 10.11.13'),
 'AISC-Q0402':(WOUND+AEC,'0402 (1005 metric)',(1.27,.76,.61),'1.27 max 0.76 max 0.61 max 0.15 0.51 0.23 0.56 0.66 0.5 0.46',(.5,.46,.66),'q 900 1700 f S r i','min',15.,'increases ΔT15℃(Ta=25℃)',
               'temperature of the coil rises by 15 °C from 25 °C',-40.,'11/21/2023'),
 'AISC-Q0603':(WOUND+AEC,'0603 (1608 metric)',(1.8,1.12,1.02),'1.80 max 1.12 max 1.02 max 0.38 max 0.76 0.33 0.86 1.02 0.64 0.64',(.64,.64,1.02),'q 900 1700 f S r i','min',15.,'increases ΔT15℃(Ta=25℃)',
               'temperature of the coil rises by 15 °C from 25 °C',-40.,'11/21/2023'),
}
TOL = {'J':(5.,'±5 %'),'S':(None,'±0.3 nH'),'K':(10.,'±10 %')}
CODE = r'(?:\d+N\d?|R\d+|\dR\d)'
ROW = re.compile(rf'^\s*(?:(A[IS][MS]?C-\w+)-)?({CODE})\s+(\d+(?:\.\d+)?)\s+((?:[A-Z],?\s*)*)((?:>?\s*[\d./]+|-)(?:\s+(?:>\s*)?[\d./]+|\s+-)+)(?:\s+(\d\w\w))?(?:\s+\S.*)?$')
SKIP = {'AISC-Q0402-R12':'self-resonance above 1.80 GHz against 1.16 GHz of the next smaller value, taken as a misprint',
        'AIMC-Q0402-0N3':'offered with the tolerances of 0.1 and 0.2 nH only'}
SPLIT = {'AIMC-0402-2N7':'C, S'}  # its tolerance is printed on a line of its own


def nominal(code):
    if 'N' in code:
        return float(code.replace('N','.'))
    if code[0]=='R':
        return sig(float('0.'+code[1:])*1e3)
    return sig(float(code.replace('R','.'))*1e3)


def rows(series,pages):
    """{part without tolerance: dict} and the lines that do not read."""
    cols,out,odd = SHEETS[series][5].replace(' m','').split(),{},[]
    for i,page in enumerate(pages,1):
        for line in page.splitlines():
            if not re.match(rf'\s*(?:{series}-)?{CODE}\s+\d',line):
                continue
            m = ROW.match(line)
            v = re.sub(r'>\s+','>',m[5]).split() if m else []
            if not m or len(v)<len(cols):
                odd.append(line.strip())
                continue
            name = f'{series}-{m[2]}'
            r = dict(L=float(m[3]),tol=re.findall('[A-Z]',m[4] or SPLIT.get(name,'')),page=i,curve=[],code=m[2])
            for c,x in zip(cols,v):
                if c.isdigit():
                    if x!='-':
                        r['curve'].append([float(c),float(x)])
                elif c=='f':
                    r['fL'],r['fQ'] = [float(t) for t in (x.split('/')*2)[:2]]
                else:
                    r[c] = float(x.lstrip('>'))
            if abs(nominal(m[2])/r['L']-1)>1e-3 or name in out or not r['tol']:
                raise ValueError(f'{name}: {line.strip()}')
            out[name] = r
    return out,odd


def record(series,name,r,pdf,pages):
    kind,case,body,_,pads,_,which,rise,_,why,cold,rev = SHEETS[series]
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'Abracon {series} data sheet, {"Initial Release " if "/" in rev else ""}{rev} ({len(pages)} pages)')]
    code = next(c for c in TOL if c in r['tol'])
    mpn = f'{name}{code}-T'
    nh,loc = r['L'],f'p. {r["page"]} table, row {r["code"] if series in ("AISC-0402","AISC-Q0402","AISC-Q0603") else name}'
    pct,said = TOL[code]
    pct = pct or sig(30/nh)
    P = {'inductance_uH':dict(typ=sig(nh/1e3),cond=f'{r["fL"]:g} MHz, room temperature; nominal value, tolerance {said}',src='sheet',loc=loc),
         'inductance_tolerance_pct':dict(min=-pct,max=pct,cond=f'{said}, tolerance code {code}'+(f'; the table offers {", ".join(r["tol"])}' if len(r['tol'])>1 else ''),src='sheet',loc=loc),
         'inductance_test_frequency_kHz':dict(typ=sig(r['fL']*1e3),cond='',src='sheet',loc=loc)}
    if which:
        P['quality_factor_ratio'] = {which:r['q'],'cond':f'{r["fQ"]:g} MHz, room temperature'+(', typical' if which=='typ' else ''),'src':'sheet','loc':loc}
        q = f'Q {"at least" if which=="min" else "typically"} {r["q"]:g} at {r["fQ"]:g} MHz'
    else:
        f,x = r['curve'][0]
        P['quality_factor_ratio'] = dict(typ=x,cond=f'{f:g} MHz, room temperature, typical',src='sheet',loc=loc)
        q = f'Q typically {x:g} at {f:g} MHz'
    P['dcr_mohm'] = dict(max=sig(r['r']*1e3),cond='DC, room temperature',src='sheet',loc=loc)
    P['srf_MHz'] = dict(min=r['s'] if 's' in r else sig(r['S']*1e3),cond='self-resonant frequency',src='sheet',loc=loc)
    amps = sig(r['i']/1e3)
    P['irms_A'] = dict(max=amps,cond=f'DC; {why}, board not stated',src='sheet',loc=loc+'; meaning: test conditions below the table')
    define(P,rise=rise)
    gaps,notes = [],[]
    if cold is None:
        gaps.append(dict(key='temperature_max_C',reason='the sheet states no operating temperature'))
    else:
        P['temperature_min_C'] = dict(min=cold,cond='operating temperature',src='sheet',loc='operating temperature beside the table')
        P['temperature_max_C'] = dict(max=125.,cond='operating temperature'+(', self-heating included' if series.startswith('AIMC-Q') else ''),src='sheet',loc='operating temperature beside the table')
    curves = {}
    if len(r['curve'])>1:
        curves['quality_factor_vs_frequency'] = dict(x='frequency_MHz',y='quality_factor_ratio',points=r['curve'],cond=('Q beside the minimum in the table, not marked as typical' if series.startswith('AISC-Q') else 'typical')+', room temperature; the values of the table',src='sheet',loc=loc,method='table')
    package = dict(name=case,body_mm=list(body),pins=dict(TWO_ENDS),src='sheet')
    if pads:
        a,gap,w = pads
        x = sig((a+gap)/2,5)
        package.update(lands_mm=[[1,-x,0,a,w],[2,x,0,a,w]],loc='outline dimensions and land pattern; '+('land dimensions: middle of the printed ranges; body height: the maximum' if series=='AIMC-0402HQ' else 'body: maxima'))
    else:
        package['loc'] = 'mechanical dimensions; body height: the maximum'
        gaps.append(dict(key='lands_mm',reason='the sheet recommends no land pattern'))
    gaps += [dict(key='isat_A',reason='the core is ceramic; the sheet rates no saturation current'),dict(key='inductance_vs_current',reason='the sheet has no curve of inductance against current'),
             dict(key='loss_model',reason='no loss at large signals is published')]
    if series=='AISC-0402':
        notes.append('The title of the sheet gives 1.19 x 0.64 x 0.66 mm, its dimension table 1.10 x 0.60 x 0.55 mm, each ±0.1 mm; the table is used.')
    if series=='AISC-0603':
        notes.append('The curves of the sheet carry part names of the Sunlord SDWL1608C series beside the names of Abracon, so the two series are probably not independent.')
    family = f'Abracon {series} {kind}'
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Abracon',**{'class':'inductor'},status='research record',
                summary=f'{family}, {nh:g} nH {said}, {q}, {amps:g} A, {P["dcr_mohm"]["max"]:g} mohm maximum, {case}',family=family,
                variants=[f'{mpn}: tolerance code {code}, T for tape and reel'],
                sources=src,package=package,params=P,**(dict(curves=curves) if curves else {}),gaps=gaps,notes=notes+['Generated by partgen_abracon_rf.py.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',nargs='*',default=[])
    ap.add_argument('--part',action='append',default=[],help='also write this part into the library')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    failed = 0
    for series in a.series or SHEETS:
        pdf = Path(a.cache)/f'{series}.pdf'
        pages = [p for p in subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f') if p.strip()]
        flat = re.sub(r'\s+',' ',' '.join(pages))
        absent = [s for s in (SHEETS[series][3],SHEETS[series][8],SHEETS[series][11]) if s not in flat]
        if absent:
            raise ValueError(f'{series}: not in the sheet: {absent}')
        table,odd = rows(series,pages)
        e24 = {n:r for n,r in table.items() if any(abs(r['L']/(e*d)-1)<1e-3 for e in E24 for d in (.1,1.,10.,100.,1e3))}
        print(f'{series}: {len(table)} rows, {len(e24)} in E24; lines not read: {odd}; left out: {[n for n in e24 if n in SKIP]}')
        for name,r in e24.items():
            if name in SKIP:
                continue
            try:
                rec = record(series,name,r,pdf,pages)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError,StopIteration) as e:
                failed += 1
                print(f'{name}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.part)
    return 1 if chosen.absent(a.part) or failed else 0


if __name__=='__main__':
    sys.exit(main())
