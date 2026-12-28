# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for radio-frequency chip inductors of Bourns (CE, CI, CW, CWF) and TDK (MLG1005S, MHQ1005P).

    python partgen_bourns_tdk_rf.py CACHE_DIR [SERIES ...] [--out records/inductor]

CACHE_DIR holds SERIES.pdf with its address in SERIES.pdf.url. Dimensions, lands, the order of the columns and the meaning of the ratings are written down in SHEETS as read
from the drawings; the revision and the rating sentences are checked against the text. Of the TDK parts one tolerance per value is written: 5 % where the table offers it, else
0.3 nH, and 0.1 nH for the values in PREFER, which boards name. Table rows that do not read are printed.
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
from partgen_coilcraft_rf import E24, lines
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import sig
from ratings import define

LAYERS,WOUND = 'multilayer ceramic chip inductor','wire-wound chip inductor'
# maker, kind, case, body (length, width, height), lands (pad length, gap, pad width) or None, columns after the tolerance, which Q, rise, temperatures, revision, sentences that must be there
# Columns: q Q, f test frequency of L and Q, l of L, g of Q, a number: typical Q at that frequency in MHz, s least SRF, t typical SRF in MHz, S and T in GHz,
# r largest and d typical resistance in ohm, R in mohm, i current in mA, k saturation current in mA.
SHEETS = {
 'CE201210':('Bourns',LAYERS,'0805 (2012 metric)',(2.,1.25,None),None,'q l s R i','typ',30.,(-40.,105.),'REV. 11/18',['30 °C max. at rated current']),
 'CI160808':('Bourns',LAYERS,'0603 (1608 metric)',(1.6,.8,.95),(.8,.85,.95),'q f s r i','min',20.,(-55.,105.),'REV. 10/19',['20 ˚C max. at rated current']),
 'CI100505':('Bourns',LAYERS,'0402 (1005 metric)',(1.,.5,.55),(.5,.4,1.),'q 500 1000 s t r i','typ',20.,(-55.,125.),'REV. 04/23',['20 °C max. at rated current']),
 'CW201212':('Bourns',WOUND+' with high Q','0805 (2012 metric)',(2.,1.25,1.4),(1.02,.76,1.78),'q l g s r i','min',40.,(-40.,125.),'REV. 07/26',['40 °C max. at rated current']),
 'CW252016':('Bourns',WOUND+' with high Q','1008 (2520 metric)',(2.6,2.1,1.9),(.65,1.2,2.3),'q l g s r i','min',15.,(-40.,125.),'REV. 08/26',['15 °C max. at rated current']),
 'CWF1610':('Bourns','wire-wound ferrite chip inductor','0603 (1608 metric)',(1.6,1.,1.1),(.5,.92,1.02),'q l t d i k','typ',40.,(-40.,125.),'07/21',['40 °C at rated Irms','Inductance drops 20 % at Isat']),
 'MLG1005S':('TDK',LAYERS,'0402 (1005 metric)',(1.,.5,.55),(.5,.4,.5),'q f S T r d i','min',None,(-55.,125.),'20181220',['Operating temperature range: –55 to +125°C']),
 'MHQ1005P':('TDK',LAYERS+' with high Q','0402 (1005 metric)',(1.,.6,.6),(.35,.5,.65),'l q g S T r d i','min',None,(-55.,125.),'20230303',['Operating temperature range: –55 to +125°C']),
}
PREFER = {'3N9'}
FREQ = (500.,800.,1800.,2000.,2400.)
FERRITE = {'CW201212':470.,'CW252016':1000.,'CWF1610':0.}  # core of ferrite from this value in nH


def nominal(code):
    """nH of 2N2, 10N, R10; 1R0 and 100 are uH."""
    if 'N' in code:
        return float(code.replace('N','.'))
    if 'R' in code:
        return sig(float(('0.' if code[0]=='R' else '')+(code[1:] if code[0]=='R' else code.replace('R','.')))*1e3)
    return float(code[:2])*10**int(code[2])*1e3


def cells(cols,values,r):
    for c,x in zip(cols,values,strict=True):
        if x in ('—','-'):
            continue
        v = float(x)
        if c.isdigit():
            r['Q'].append([float(c),v])
        elif c=='f':
            r['l'] = r['g'] = v
        elif c in 'STR':
            r[{'S':'s','T':'t','R':'r'}[c]] = sig(v*(1e-3 if c=='R' else 1e3))
        else:
            r[c] = v


def bourns(series,pdf):
    cols,out,odd = SHEETS[series][5].split(),{},[]
    for line in lines(pdf,1):
        m = re.search(rf'{series}-(\w+)([DJK]) (\d.*)$',line)
        if not m:
            continue
        g = re.match(r'([\d.]+) (± ?0\.3 nH|± ?\d+|10)\s(.*)$',m[3])
        v = re.findall(r'(?<![\w.])(?:\d+(?:\.\d+)?|—)(?![\w.])',re.sub(r' MHz / 0\.5 V','',g[3]))[:len(cols)] if g else []
        if not g or len(v)<len(cols):
            odd.append(line)
            continue
        r = dict(L=float(g[1])*(1e3 if series=='CWF1610' else 1),tol=m[2],said=re.sub(r'\s','',g[2]).replace('0.3nH','0.3 nH'),Q=[],page=1)
        cells(cols,v,r)
        if m[2]+m[1] in out:
            raise ValueError(f'{series}-{m[1]} stands twice')
        r['nominal'] = nominal(m[1])
        r['mpn'] = f'{series}-{m[1]}{m[2]}'
        out[m[2]+m[1]] = r
    return list(out.values()),odd


def tdk(series,pdf,pages):
    cols,all_,curve,odd = SHEETS[series][5].split(),{},{},[]
    for i,page in enumerate(pages,1):
        for line in page.splitlines():
            m = re.match(rf'\s*(.*?)\s+({series}(\w\w\w)([BCGSHJ])T000)\s*$',line)
            if not m:
                continue
            t = m[1].split()
            if '±' in m[1]:
                r = dict(L=float(t[0]),tol=m[4],said=t[1],Q=[],page=i,mpn=m[2],nominal=nominal(m[3]),code=m[3])
                cells(cols,['-' if x=='—' else x.replace('20up','20') for x in t[2:]],r)
                r['above'] = '20up' in t
                all_[m[2]] = r
            elif t and not any('min' in x for x in t):
                if len(t)%2:
                    odd.append(line.strip())
                    continue
                h = len(t)//2
                curve[m[2]] = (i,*([[f,float(x)] for f,x in zip(FREQ,half) if x!='—'] for half in (t[:h],t[h:])))
    out = []
    for code in dict.fromkeys(r['code'] for r in all_.values()):
        same = {r['tol']:r for r in all_.values() if r['code']==code}
        pick = next((same[t] for t in (('B',) if code in PREFER else ())+('J','S') if t in same),None)
        if pick and any(abs(pick['L']/(e*d)-1)<1e-3 for e in E24 for d in (1.,10.,100.)):
            pick['others'] = list(same)
            if pick['mpn'] in curve:
                pick['cpage'],pick['Lf'],pick['Q'] = curve[pick['mpn']]
            out.append(pick)
    return out,odd


def record(series,r,pdf,pages):
    maker,kind,case,body,pads,_,which,rise,temps,rev,_ = SHEETS[series]
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'{maker} {series} series data sheet, {rev} ({len(pages)} pages)')]
    mpn,nh = r['mpn'],r['nominal']
    loc = f'p. {r["page"]} table, row {mpn}'
    pct = sig({'0.3':30.,'0.1':10.}[r['said'][1:4]]/nh) if 'nH' in r['said'] else float(r['said'].strip('±%'))
    said = r['said'].replace('nH',' nH').replace('  ',' ') if 'nH' in r['said'] else f'±{pct:g} %'
    warm = '25 °C' if series=='CWF1610' else 'temperature not stated'
    unclear,gaps,notes = [],[],[]
    if abs(r['L']/nh-1)>1e-3:
        unclear.append(dict(kind='document',keys=['inductance_uH'],says=f'the table gives {r["L"]:g} nH, the part number {nh:g} nH',used=f'the part number: {nh:g} nH'))
    P = {'inductance_uH':dict(typ=sig(nh/1e3),cond=f'{r.get("l",100.):g} MHz, {warm}; nominal value, tolerance {said}',src='sheet',loc=loc),
         'inductance_tolerance_pct':dict(min=-pct,max=pct,cond=f'{said}, tolerance code {r["tol"]}'+(f'; the table offers {", ".join(r["others"])}' if 'others' in r else ''),src='sheet',loc=loc),
         'inductance_test_frequency_kHz':dict(typ=sig(r.get('l',100.)*1e3),cond='',src='sheet',loc=loc)}
    q = ''
    if 'q' in r:
        at = r.get('g') or (100. if series in ('CE201210','CI100505') else r['l'])
        P['quality_factor_ratio'] = {which:r['q'],'cond':f'{at:g} MHz, {warm}'+(', typical' if which=='typ' else ''),'src':'sheet','loc':loc}
        q = f'Q {"at least" if which=="min" else "typically"} {r["q"]:g} at {at:g} MHz, '
        if series=='CI100505':
            r['Q'] = [[100.,r['q']]]+r['Q']
    P['dcr_mohm'] = dict(**({'typ':sig(r['d']*1e3)} if 'd' in r else {}),**({'max':sig(r['r']*1e3)} if 'r' in r else {}),cond=f'DC, {warm}'+('; typical, ±30 %' if series=='CWF1610' else ''),src='sheet',loc=loc)
    P['srf_MHz'] = dict(**({'min':r['s']} if 's' in r else {}),**({'typ':r['t']} if 't' in r and not r.get('above') else {}),cond='self-resonant frequency',src='sheet',loc=loc)
    amps = sig(r['i']/1e3)
    if rise:
        P['irms_A'] = {'typ' if series=='CWF1610' else 'max':amps,'cond':f'DC or effective value; temperature rises by {"" if series=="CWF1610" else "at most "}{rise:g} °C, board not stated','src':'sheet','loc':loc+'; meaning: General Specifications'}
    else:
        P['rated_current_A'] = dict(max=amps,cond='DC; the sheet does not say what the rating is based on',src='sheet',loc=loc)
        gaps.append(dict(key='irms_A',reason='the sheet gives a rated current (rated_current_A) without the temperature rise behind it'))
    ferrite = nh>=FERRITE.get(series,1e9)
    if 'k' in r:
        P['isat_A'] = dict(typ=sig(r['k']/1e3),cond='typical; inductance drops 20 %, 25 °C',src='sheet',loc=loc+'; meaning: General Specifications')
    else:
        gaps.append(dict(key='isat_A',reason='the core is ferrite, but the sheet rates no saturation current' if ferrite else 'the core is ceramic; the sheet rates no saturation current'))
    define(P,drop=20. if 'k' in r else None,rise=rise)
    P['temperature_min_C'] = dict(min=temps[0],cond='operating temperature',src='sheet',loc='p. 1 Operating Temperature')
    P['temperature_max_C'] = dict(max=temps[1],cond='operating temperature'+(', temperature rise included' if series=='CWF1610' else ''),src='sheet',loc='p. 1 Operating Temperature')
    C = {}
    cloc = f'p. {r["cpage"]} L, Q frequency characteristics table, row {mpn}' if 'cpage' in r else loc
    if len(r.get('Lf',[]))>1:
        C['inductance_vs_frequency'] = dict(x='frequency_MHz',y='inductance_uH',points=[[f,sig(v/1e3)] for f,v in r['Lf']],cond='typical, no DC current stated; the values of the table',src='sheet',loc=cloc,method='table')
    if len(r['Q'])>1:
        C['quality_factor_vs_frequency'] = dict(x='frequency_MHz',y='quality_factor_ratio',points=r['Q'],cond=f'typical, {warm}; the values of the table',src='sheet',loc=cloc,method='table')
    size = list(body)
    if series=='CE201210':
        size[2] = sig((.83 if nh<=82 else 1. if nh<=390 else 1.25)+.2)
    package = dict(name=case,body_mm=size,pins=dict(TWO_ENDS),src='sheet')
    where = {'CWF1610':'p. 1 Product Dimensions, p. 2 Recommended Layout','MLG1005S':'p. 12 Shape and Dimensions, Recommended Land Pattern','MHQ1005P':'p. 16 Shape and Dimensions, Recommended Land Pattern'}.get(series,'p. 1 Product Dimensions, Recommended Layout')
    if pads:
        a,gap,w = pads
        x = sig((a+gap)/2,5)
        package['lands_mm'] = [[1,-x,0,a,w],[2,x,0,a,w]]
    else:
        gaps.append(dict(key='lands_mm',reason='the recommended layout gives two pads of 1.0 mm length 1.0 mm apart, but the number for their width is not printed'))
    package['loc'] = where+'; body height: the maximum'
    gaps += [dict(key='inductance_vs_current',reason='the sheet has no curve of inductance against current'),dict(key='loss_model',reason='no loss at large signals is published')]
    if r.get('above'):
        notes.append('The typical self-resonant frequency is given as above 20 GHz.')
    if series=='CI100505':
        notes.append('The sheet is marked obsolete.')
    if series in ('CE201210','CI160808'):
        notes.append('The sheet says: currently available but not recommended for new designs.')
    if series in ('MLG1005S','CI160808'):
        notes.append('The sheet also draws curves against frequency for a few values of the series; they are not read.')
    if series in ('CW201212','CW252016'):
        kind = kind.replace('wire-wound','wire-wound '+('ferrite' if ferrite else 'ceramic'))
    family = f'{maker} {series} {kind}'
    return dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer=maker,**{'class':'inductor'},status='research record',
                summary=f'{family}, {nh:g} nH {said}, {q}{amps:g} A, {P["dcr_mohm"].get("max",P["dcr_mohm"].get("typ")):g} mohm {"maximum" if "max" in P["dcr_mohm"] else "typical"}, {case}',family=family,
                variants=[f'{mpn}: tolerance code {r["tol"]}'+(', T000 for taping' if maker=='TDK' else '')],
                sources=src,package=package,params=P,**(dict(curves=C) if C else {}),gaps=gaps,**(dict(ambiguities=unclear) if unclear else {}),notes=notes+['Generated by partgen_bourns_tdk_rf.py.'])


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
        flat = re.sub(r'\s+',' ',' '.join(pages))+re.sub(r'\s+',' ',subprocess.run(['pdftotext',str(pdf),'-'],check=True,capture_output=True).stdout.decode())
        absent = [s for s in [SHEETS[series][9]]+SHEETS[series][10] if s not in flat]
        if absent:
            raise ValueError(f'{series}: not in the sheet: {absent}')
        found,odd = tdk(series,pdf,pages) if SHEETS[series][0]=='TDK' else bourns(series,pdf)
        print(f'{series}: {len(found)} parts; lines not read: {odd}')
        for r in found:
            try:
                rec = record(series,r,pdf,pages)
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
