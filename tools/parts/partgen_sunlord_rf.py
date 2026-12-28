# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for Sunlord radio-frequency chip inductors: multilayer SDCL-D and SDCL0603Q, wire-wound SDWL-C and SDWL-CP.

    python partgen_sunlord_rf.py CACHE_DIR [SERIES ...] [--out records/inductor]

CACHE_DIR holds the files named in SHEETS with their addresses in NAME.pdf.url. Dimensions, lands and what the columns mean are written down in SHEETS as read
from the drawings; the revision and the dimension rows are checked against the text. Values outside the E24 series are left out. The records carry the tolerance code J (5 %)
where the table offers it, else S (0.3 nH). Table rows that do not read are printed.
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

WOUND,LAYERS = 'wire-wound ceramic chip inductor','multilayer ceramic chip inductor'
CP,C,D,Q = ('sunlord_sdwl_cp','sunlord_sdwl_c','sunlord_sdcl_d','sunlord_sdcl0603q')
# file, case, body (length, width, height), its row on the sheet, lands (pad length, gap, pad width) or None, kind, which Q
SHEETS = {
 'SDWL1608C':(C,'0603 (1608 metric)',(1.8,1.12,1.02),'1.80 1.12 1.02 0.38 0.80 0.30 1.02 0.64 0.64',(.64,.64,1.02),WOUND,'min'),
 'SDWL2012C':(C,'0805 (2012 metric)',(2.25,1.73,1.5),'2.25 1.73 1.50 0.51 1.27 0.50 1.78 1.02 0.76',(1.02,.76,1.78),WOUND,'min'),
 'SDWL2520C':(C,'1008 (2520 metric)',(2.92,2.79,2.29),'2.92 2.79 2.29 0.51 2.10 0.50 2.54 1.02 1.27',(1.02,1.27,2.54),WOUND,'min'),
 'SDWL3216C':(C,'1206 (3216 metric)',(3.56,2.16,1.52),'3.56 2.16 1.52 0.51 1.60 0.50 1.93 1.02 1.78',(1.02,1.78,1.93),WOUND,'min'),
 'SDWL3225C':(C,'1210 (3225 metric)',(3.65,2.95,2.7),'3.65 2.95 2.70 0.51 2.10 0.50 3.02 1.02 1.78',(1.02,1.78,3.02),WOUND,'min'),
 'SDWL4532C':(C,'1812 (4532 metric)',(4.95,3.81,3.43),'4.95 3.81 3.43 1.78 2.90 0.58 3.05 1.14 3.00',(1.14,3.,3.05),WOUND,'min'),
 'SDWL1608CP':(CP,'0603 (1608 metric)',(1.9,1.3,1.1),'1.70±0.2 1.1±0.2 0.9±0.2 0.38 0.76±0.1 0.3±0.1 1.02 0.64 0.64',(.64,.64,1.02),WOUND+' with high Q','typ'),
 'SDWL2012CP':(CP,'0805 (2012 metric)',(2.4,1.8,1.5),'2.4 Max. 1.8 Max. 1.5 Max. 0.51 1.55±0.1 0.3±0.1 1.98 1.02 1.12',(1.02,1.12,1.98),WOUND+' with high Q','typ'),
 'SDCL1005':(D,'0402 (1005 metric)',(1.,.5,.65),'1.0±0.15 0.5±0.15 0.5±0.15 0.25±0.1',None,LAYERS,'min'),
 'SDCL1608':(D,'0603 (1608 metric)',(1.6,.8,.95),'1.6±0.15',None,LAYERS,'min'),
 'SDCL0603Q':(Q,'0201 (0603 metric)',(.6,.3,.35),'0.6±0.05 0.3±0.05 0.3±0.05 0.12±0.05',(.3,.25,.3),LAYERS+' with high Q','min'),
}
FILES = {C:('SDWL-C Series','Revised 2021/05/15',-40.,'p. 1 Operating Temp.'),CP:('SDWL-CP Series','Revised 2021/05/15',-40.,'p. 1 Operating Temp.'),
         D:('SDCL-D Series','Revised 2021/09/08',-55.,'p. 1 Operating Temp.'),Q:('SDCL0603Q-02B01 series, specification SDCL03130000','Rev.',-55.,'p. 2 chapter 3')}
N = r'\d+(?:\.\d+)?'
WL = re.compile(rf'^\s*(SDWL\d{{4}}CP?)(\w+?)□STF\s+({N})\s+([A-Z](?:,[A-Z])*)\s+(\d+)\s+({N})(?:/({N}))?\s+(>?)({N})\s+({N})\s+(\d+)\s*$')
SD = re.compile(rf'^\s*(SDCL(?:1005|1608))(C\w+?)□TDF\*?\s+({N})\s+(\d+)\s+(\d+)\s+(\d+|-)\s+(\d+|-)\s+(\d+|-)\s+(\d+)\s+({N})\s+(\d+)\s*$')
SQ = re.compile(rf'^\s*(SDCL0603Q)(\w+?)□T02B01\s+({N})\s+(\d+)\s+(\d+)\s+(>?\d+|-)\s+(>?\d+|-)\s+(>?\d+|-)\s+(>?\d+|-)\s+(>?\d+|-)\s+(\d+)\s+({N})\s+(\d+)(?:\s+\S+)?\s*$')
SKIP = {'SDWL2520CR13':'DC resistance 0.045 ohm between neighbours of 0.6 ohm, taken as a misprint'}


def nominal(code):
    """nH of 2N2, 10N, R10 or 1R0 and 100 (these two in uH)."""
    if 'N' in code:
        return float(code.replace('N','.') if code[-1]!='N' else code[:-1])
    return sig(float(code.replace('R','.'))*1e3) if 'R' in code else float(code[:2])*10**int(code[2])*1e3


def rows(series,pages):
    """{part without tolerance: dict} and the lines that do not read."""
    out,odd = {},[]
    for i,page in enumerate(pages,1):
        for line in page.splitlines():
            m = WL.match(line) or SD.match(line) or SQ.match(line)
            if not m:
                if re.match(rf'\s*{series}[A-Z0-9]*□(STF|TDF|T02)\S*\s+\d',line):
                    odd.append(line.strip())
                continue
            if m[1]!=series:
                continue
            g = m.groups()
            if m.re is WL:
                r = dict(L=float(g[2]),tol=g[3],Q=float(g[4]),fL=float(g[5]),fQ=float(g[6] or g[5]),srf=float(g[8]),dcr=float(g[9]),ma=float(g[10]),curve=[],tail='STF')
                r['L'] *= 1e3 if series=='SDWL4532C' else 1
            else:
                f = (100.,800.,1000.) if m.re is SD else (500.,800.,1800.,2000.,2400.)
                k = 5+len(f)
                r = dict(L=float(g[2]),tol='S' if float(g[2])<=6.2 else 'J',Q=float(g[3]),fL=float(g[4]),fQ=float(g[4]),srf=float(g[k]),dcr=float(g[k+1]),ma=float(g[k+2]),
                         curve=[[a,float(b)] for a,b in zip(f,g[5:k]) if b.isdigit()],above=[a for a,b in zip(f,g[5:k]) if b[0]=='>'],tail='TDF' if m.re is SD else 'T02B01')
            name = m[1]+m[2]
            n = nominal(m[2] if m.re is not SD else m[2][1:])
            if abs(n/r['L']-1)>.02:
                raise ValueError(f'{name}: {r["L"]:g} nH in the table')
            if name in out:
                raise ValueError(f'{name} stands twice')
            out[name] = dict(r,page=i)
    return out,odd


def record(series,name,r,pdf,pages):
    file,case,body,_,pads,kind,which = SHEETS[series]
    title,rev,cold,tloc = FILES[file]
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'Sunlord {title}, '+('revision 01, new release, no date' if file==Q else rev)+f' ({len(pages)} pages)')]
    code = 'J' if 'J' in r['tol'] else 'S' if 'S' in r['tol'] else None
    if not code:
        raise ValueError(f'tolerances {r["tol"]}')
    mpn = f'{name}{code}{r["tail"]}'
    loc = f'p. {r["page"]} table, row {name}□{r["tail"]}'
    nh = r['L']
    tol = 5. if code=='J' else sig(30/nh)
    said = '±5 %' if code=='J' else '±0.3 nH'
    warm = '20 °C ±15 °C' if file==Q else 'temperature not stated'
    P = {'inductance_uH':dict(typ=sig(nh/1e3),cond=f'{r["fL"]:g} MHz, {warm}; nominal value, tolerance {said}',src='sheet',loc=loc),
         'inductance_tolerance_pct':dict(min=-tol,max=tol,cond=f'{said}, tolerance code {code}'+(f'; the table offers {r["tol"]}' if ',' in r['tol'] else ''),src='sheet',loc=loc if r['tail']=='STF' else loc+' and the note below'),
         'inductance_test_frequency_kHz':dict(typ=sig(r['fL']*1e3),cond='',src='sheet',loc=loc),
         'quality_factor_ratio':{which:r['Q'],'cond':f'{r["fQ"]:g} MHz, {warm}'+(', typical' if which=='typ' else ''),'src':'sheet','loc':loc},
         'dcr_mohm':dict(max=sig(r['dcr']*1e3),cond=f'DC, {warm}',src='sheet',loc=loc)}
    unclear,gaps,notes = [],[],[]
    srf = r['srf']
    if file==CP:
        if srf<100:
            srf = sig(srf*1e3)
        else:
            unclear.append(dict(kind='document',keys=['srf_MHz'],says=f'the heading of the column gives GHz, the row {srf:g}',used='MHz, as the other table of the sheet and the size of the part demand'))
    if series=='SDWL4532C':
        unclear.append(dict(kind='document',keys=['inductance_uH'],says=f'the heading of the column gives nH, the row {sig(nh/1e3):g}, the part number {nh:g} nH',used='uH for the column, as the part number says'))
    P['srf_MHz'] = dict(min=srf,cond='self-resonant frequency',src='sheet',loc=loc)
    amps = sig(r['ma']/1e3)
    if file==Q:
        P['irms_A'] = dict(max=amps,cond='DC; chip surface temperature rises by 20 °C, board not stated',src='sheet',loc=loc+'; meaning: chapter 5.3.5')
        define(P,rise=20.)
    else:
        P['rated_current_A'] = dict(max=amps,cond='DC; the sheet does not say what the rating is based on',src='sheet',loc=loc)
        gaps.append(dict(key='irms_A',reason='the sheet gives a rated current (rated_current_A) without the temperature rise behind it'))
    P['temperature_min_C'] = dict(min=cold,cond='operating temperature',src='sheet',loc=tloc)
    P['temperature_max_C'] = dict(max=125.,cond='operating temperature',src='sheet',loc=tloc)
    curves = {}
    if len(r['curve'])>1:
        curves['quality_factor_vs_frequency'] = dict(x='frequency_MHz',y='quality_factor_ratio',points=r['curve'],cond=f'typical, {warm}; the values of the table',src='sheet',loc=loc,method='table')
        if r.get('above'):
            notes.append('Typical Q is given as a lower bound at '+', '.join(f'{f:g}' for f in r['above'])+' MHz; those are not in the curve.')
    elif r.get('above'):
        notes.append('Typical Q is given only as a lower bound, see the table; it is not repeated here.')
    package = dict(name=case,body_mm=list(body),pins=dict(TWO_ENDS),src='sheet')
    if pads:
        a,gap,w = pads
        x = sig((a+gap)/2,5)
        package.update(lands_mm=[[1,-x,0,a,w],[2,x,0,a,w]],loc='p. 2 Shape and Dimensions and Land Pattern'+('; land dimensions: middle of the ranges A 0.2 to 0.3 (gap), B and C 0.25 to 0.35 mm; body height: the maximum' if file==Q else '; body: maxima'))
    else:
        long = series=='SDCL1608' and r['fL']==50
        package['loc'] = 'p. 1 Shape and Dimensions; body height: the maximum'
        if long:
            package['body_mm'][0] = 1.65
        gaps.append(dict(key='lands_mm',reason='the sheet recommends no land pattern'))
    gaps += [dict(key='isat_A',reason='the core is ceramic; the sheet rates no saturation current'),dict(key='inductance_vs_current',reason='the sheet has no curve of inductance against current'),
             dict(key='loss_model',reason='no loss at large signals is published')]
    if file!=Q:
        notes.append('The sheet also draws L and Q against frequency for a few values of the series; the curves are not read.')
    family = f'Sunlord {series}{"-D" if file==D else ""} {kind}'
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Sunlord',**{'class':'inductor'},status='research record',
                summary=f'{family}, {nh:g} nH {said}, Q {"at least" if which=="min" else "typically"} {r["Q"]:g} at {r["fQ"]:g} MHz, {amps:g} A, {P["dcr_mohm"]["max"]:g} mohm maximum, {case}',family=family,
                variants=[f'{mpn}: tolerance code {code}, tape and reel; the sheet writes {name}□{r["tail"]} with the tolerance code in the box'],
                sources=src,package=package,params=P,**(dict(curves=curves) if curves else {}),gaps=gaps,**(dict(ambiguities=unclear) if unclear else {}),notes=notes+['Generated by partgen_sunlord_rf.py.'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',nargs='*',default=[])
    ap.add_argument('--part',action='append',default=[],help='also write this part into the library')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    failed = 0
    for series in a.series or SHEETS:
        file,_,_,dims,_,_,_ = SHEETS[series]
        pdf = Path(a.cache)/f'{file}.pdf'
        pages = [p for p in subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f') if p.strip()]
        flat = re.sub(r'\s+',' ',' '.join(pages))
        if FILES[file][1] not in flat or dims not in flat:
            raise ValueError(f'{series}: revision or dimensions differ')
        table,odd = rows(series,pages)
        e24 = {n:r for n,r in table.items() if any(abs(r['L']/(e*d)-1)<1e-3 for e in E24 for d in (.1,1.,10.,100.,1e3,1e4))}
        print(f'{series}: {len(table)} rows, {len(e24)} in E24; lines not read: {odd}; left out: {[n for n in e24 if n in SKIP]}')
        for name,r in e24.items():
            if name in SKIP:
                continue
            try:
                rec = record(series,name,r,pdf,pages)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{name}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.part)
    return 1 if chosen.absent(a.part) or failed else 0


if __name__=='__main__':
    sys.exit(main())
