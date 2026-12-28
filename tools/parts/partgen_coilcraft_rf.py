# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class inductor) for Coilcraft radio-frequency chip inductors and square air core coils from the series sheets.

    python partgen_coilcraft_rf.py CACHE_DIR [SERIES ...] [--out records/inductor]

CACHE_DIR holds SERIES.pdf with its address in SERIES.pdf.url. SHEETS says what the columns of each table are, in their order, and gives the
dimensions and the meaning of the current ratings as read from the sheet; the generator checks the printed dimension row, the notes, the temperatures and
the revision against the text and refuses a sheet that differs. A row that does not fit its columns is printed. The records are named for the 5 % tolerance (10 % where
that is the only one), the standard termination and the 7 inch reel. The two series that go in steps of 0.1 nH are taken at the E24 values and at those in ALSO.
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
import figvec
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import sig
from ratings import define

E24 = (1.,1.1,1.2,1.3,1.5,1.6,1.8,2.,2.2,2.4,2.7,3.,3.3,3.6,3.9,4.3,4.7,5.1,5.6,6.2,6.8,7.5,8.2,9.1)
ALSO = {'0402DC-1N7'}
RISE = 'Current that causes a {} ?°C (temperature )?rise (from|at) 25 ?°C'
# columns: L nH, Lu uH, Lf 'nH @ f MHz', Luf 'uH @ f MHz', tol, f test MHz, Q (Qf 'min @ f MHz', Q250 typical, Qmin at the test frequency), L900 and so on typical,
# srfG/srfM, dcr ohm, dcrm mohm, I mA, IA A, I85, I125, Z100 and so on ohm, * ignored
# dims: the printed row in mm; body: its places for length, width, height; pad: (pad length, gap, pad width) or, with 'pitch', (pad length, pitch, pad width)
SHEETS = {
 '0201CT':dict(rev='1699-2 Revised 02/01/23',case='0201 (0603 metric)',cols='L tol Q900 Q1700 Q2400 srfG dcrm I I85 I125',srf='typ',test=250,dims='0,58 0,46 0,35 0,10 0,38 0,23 0,18 0,46',pad=(6,5,7),rise=15,dpage=1),
 '0201DS':dict(rev='699-2 Revised 04/03/25',case='0201 (0603 metric)',cols='L tol L900 Q900 L1700 Q1700 srfG dcr I',srf='typ',test=250,dims='0,58 0,46 0,45 0,10 0,38 0,23 0,33 0,46',pad=(6,5,7),rise=15,dpage=1,e24=True),
 '0201HL':dict(rev='1367-1 Revised 12/01/21',case='0201 (0603 metric)',cols='L L900 Q900 L1700 Q1700 L2400 Q2400 srfG dcr I',srf='typ',test=250,dims='0,58 0,46 0,46 0,10 0,38 0,23 0,18 0,46',pad=(6,5,7),rise=15,dpage=1),
 '0402AF':dict(rev='422-1 Revised 08/06/21',case='0402 (1005 metric)',cols='L tol Z900 Z1700 srfM dcr I',srf='typ',test=7.9,dims='1,12 0,66 0,66 0,51 0,23 0,43 0,46 0,66',pad=(5,6,7),rise=15,dpage=2,hot=85,part=100),
 '0402CS':dict(rev='198-2 Revised 08/06/21',case='0402 (1005 metric)',cols='L tol L900 Q900 L1700 Q1700 srfG dcr I',srf='min',test=250,dims='1,19 0,64 0,66 0,25 0,51 0,23 0,56 0,66 0,36 0,46',pad=(8,9,7),rise=15,dpage=1),
 '0402DC':dict(rev='1153-2 Revised 11/09/23',case='0402 (1005 metric)',cols='L tol Q900 Q1700 Q2400 srfG dcrm I I85 I125',srf='typ',test=250,dims='1,11 0,66 0,65 0,47 0,15 0,36 0,61 0,66',pad=(5,6,7),rise=40,dpage=1,e24=True),
 '0402HP':dict(rev='526-2 Revised 12/20/23',case='0402 (1005 metric)',cols='L tol f L900 Q900 L1700 Q1700 srfG dcr I',srf='typ',dims='1,09 0,51 – 0,71 0,61',dims2='0,25 0,51 0,20 0,61 0,66 0,36 0,51',body=(1.09,.71,.61),pad=(5,6,4),rise=15,dpage=1),
 '0402HPH':dict(rev='526-2 Revised 12/20/23',file='0402HP',case='0402 (1005 metric)',cols='L tol f L900 Q900 L1700 Q1700 srfG dcr I',srf='typ',dims='1,12 0,66 ±0,051 0,66',dims2='0,25 0,51 0,20 0,61 0,66 0,36 0,51',body=(1.12,.711,.66),pad=(5,6,4),rise=15,dpage=1),
 '0603CS':dict(rev='195-2 Revised 06/26/24',case='0603 (1608 metric)',cols='Lf tol Qmin L900 Q900 L1700 Q1700 srfG dcr I *',srf='min',dims='1,80 1,12 1,02 0,38 0,76 0,33 0,86 1,02 0,64 0,64',pad=(8,9,7),rise=15,dpage=1),
 '0603DC':dict(rev='1605-2 Revised 05/03/22',case='0603 (1608 metric)',cols='Lf tol Q900 Q1700 Q2400 srfG dcr I I85 I125',srf='typ',dims='1,70 0,99 0,89 0,71 0,33 0,85 0,40 1,29',pad=(6,7,5),pitch=True,rise=40,dpage=1),
 '0603HC':dict(rev='218-1 Revised 08/08/22',case='0603 (1608 metric)',cols='L tol Qmin L900 Q900 L1700 Q1700 srfM dcr IA *',srf='min',test=250,dims='1,80 1,12 1,02 0,38 0,76 0,33 0,86 1,02 0,64 0,64',pad=(8,9,7),rise=20,dpage=2,part=145),
 '0603HP':dict(rev='537-2 Revised 08/08/22',case='0603 (1608 metric)',cols='L tol f Q250 L900 Q900 L1700 Q1700 srfG dcr I *',srf='typ',dims='1,75 0,86 – 1,09 0,94 0,38 0,74 0,33 0,96 1,02 0,69 0,71',body=(1.75,1.09,.94),pad=(9,10,8),rise=15,dpage=1),
 '0603LS':dict(rev='1482-2 Revised 07/23/21',case='0603 (1608 metric)',cols='Lf Z100 Z900 srfM dcr IA * width',srf='min',dims='1,12 0,38 0,76 0,33 0,86 1,02 0,64 0,64',body=(1.8,None,1.12),pad=(6,7,5),rise=15,dpage=1,hot=85,part=100),
 '0805CS':dict(rev='100-2 Revised 08/05/22',case='0805 (2012 metric)',cols='Lf tol Qf srfM dcr I *',srf='typ',dims='2,29 1,73 1,52 0,51 1,27 0,43 1,17 1,78 1,02 0,76',pad=(8,9,7),rise=15,dpage=2,wide=(5600.,2.03)),
 '0805HP':dict(rev='1362-1 Revised 04/11/22',case='0805 (2012 metric)',cols='Lf tol Qft srfM dcrm IA',srf='typ',dims='2,21 1,73 1,55 1,55 0,30 1,02 1,12 1,98',pad=(5,6,7),rise=15,dpage=2),
 '0805LS':dict(rev='288-1 Revised 08/08/22',case='0805 (2012 metric)',cols='Luf tol Qf srfM dcr IA *',srf='min',dims='2,29 1,91 1,60 0,51 1,27 0,51 1,02 1,78 1,02 0,76',pad=(8,9,7),rise=15,dpage=2,hot=85,part=100),
 '1008CS':dict(rev='101-2 Revised 08/05/22',case='1008 (2520 metric)',cols='Lf tol Qf srfM dcr I *',srf='min',dims='2,92 2,79 2,03 0,51 2,03 0,51 1,52 2,54 1,02 1,27',pad=(8,9,7),rise=15,dpage=1),
 '1008LS':dict(rev='103-1 Revised 08/08/22',case='1008 (2520 metric)',cols='Luf tol Qf srfM dcr I *',srf='min',dims='2,92 2,79 2,03 0,51 2,03 0,51 1,52 2,54 1,02 1,27',pad=(8,9,7),rise=15,dpage=2,hot=85,part=100),
 '1206CS':dict(rev='104-1 Revised 08/08/22',case='1206 (3216 metric)',cols='Lf tol Qf srfM dcr I',srf='min',dims='3,56 2,16 1,52 0,51 1,42 0,51 2,03 1,93 1,02 1,78',pad=(8,9,7),rise=15,dpage=2),
}
for _s in ('0806SQ','0807SQ','0908SQ'):
    SHEETS[_s] = dict(rev='617-1 Revised 12/21/22',file='sq_spring',case=f'{_s[:4]} square air core coil',cols='L tol Q400 srfG dcrm IA',srf='typ',test=400,coil=True,rise=20,dpage=2,part=145)
CORE = {'Ceramic':('ceramic core','the core is ceramic; the sheet rates no saturation current'),'Ferrite':('ferrite core','the sheet: "Because of their open construction, these parts will not saturate"'),
        'Ceramic/Ferrite':('ceramic and ferrite core','the sheet: "Because of their open construction, these parts will not saturate"')}
NUM = r'\d+(?:\.\d+)?'


def lines(pdf,page,step=4):
    """[(y, text)] of a page, words on one height joined from left to right, numbers of the dimension row and all."""
    out = []
    for y,x,t in sorted((y,x,t) for x,y,t,_,_ in figvec._words(str(pdf),page)):
        if out and y-out[-1][0]<step:
            out[-1][1].append((x,t))
        else:
            out.append((y,[(x,t)]))
    return [re.sub(r'\s+',' ',' '.join(t for _,t in sorted(l))) for _,l in out]


def rows(series,pages):
    """{part as printed: (page, {column: value})} and the lines that name a part but do not read."""
    cols,out,odd = SHEETS[series]['cols'].split(),{},[]
    for i,page in enumerate(pages,1):
        for line in page:
            m = re.search(rf'\b({series}-\w+?X?[JK_][REL_]_|{series}-\w+_L_) (.*)$',line)
            if not m:
                if re.search(rf'\b{series}-\w+_ ',line):
                    odd.append(line)
                continue
            rest,v = m[2].replace('—','–'),{}
            rest = re.sub(r'(?<=\d), ?(?=\d)',',',rest)
            for c in cols:
                rx = (rf'({NUM}) @ ({NUM}) MHz' if c in ('Lf','Luf','Qf','Qft') else r'(10|5(?:,\d)*)' if c=='tol' else r'[A-Z][a-z]+' if c=='*' else r'B([12])' if c=='width' else rf'({NUM}|–)')
                g = re.match(rx+r'(?: |$)',rest)
                if not g:
                    v = None
                    break
                rest = rest[g.end():]
                if c!='*':
                    v[c] = tuple(map(float,g.groups())) if len(g.groups())==2 else g[1] if c in ('tol','width') else None if g[1]=='–' else float(g[1])
            if v is None or rest and not series.endswith('SQ'):
                odd.append(line)
                continue
            if m[1] in out:
                raise ValueError(f'{m[1]} stands twice')
            out[m[1]] = i,v
    return out,odd


def comma(t):
    return [float(x.replace(',','.')) for x in re.findall(r'\d+,\d+|\d+',t)]


def dimensions(series,pages):
    """(body length, width, height maxima, lands) for the chip series, after the printed rows were found."""
    s = SHEETS[series]
    text = pages[s['dpage']-1]
    for d in (s['dims'],s.get('dims2')):
        if d and not any(d in l for l in text):
            raise ValueError(f'{series}: dimension row {d!r} not found')
    row = comma(s.get('dims2') or s['dims'])
    length,gap,width = (row[i] for i in s['pad'])
    centre = gap/2 if s.get('pitch') else (gap+length)/2
    lands = [[1,-sig(centre,5),0,length,width],[2,sig(centre,5),0,length,width]]
    return s.get('body') or tuple(row[:3]),lands


def coil(series,short,pages):
    """Body and lands of a square air core coil from its row on p. 2."""
    found = [l for l in pages[1] if l.startswith(short+' ')]
    m = re.match(r'\S+ (\S+) ±(\S+) (\S+) ±(\S+) (\S+) ±(\S+) (\S+) (\S+) (\S+) \S+ \S+$',found[0])
    A,a,B,b,C,c,D,E,F = (float(x.replace(',','.')) for x in m.groups())
    return ((A,a),(B,b),(C,c)),[[1,-sig(D/2,5),0,F,E],[2,sig(D/2,5),0,F,E]]


def record(series,part,row,pdf,pages,raw):
    s = SHEETS[series]
    page,v = row
    air = s.get('coil')
    tol = 10. if v.get('tol')=='10' else 5.
    short = re.match(rf'{series}-(\d+N\d?|\d*N\d+|R\d+|\d+)',part)[0]
    pack = 'C' if air or series[:4] in ('0805','1008','1206') or series=='0603LS' else 'W'
    code = 'K' if tol==10 else 'J'
    mpn = (part[:-3]+code+'L' if part.endswith('_L_') and air else part[:-1].replace('X_','X'+code))+pack
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision='Coilcraft Document '+s['rev'])]
    loc = f'p. {page} table, row {part}'
    nh = v['L'] if 'L' in v else v['Lf'][0] if 'Lf' in v else sig(v['Luf'][0]*1e3)
    test = v['Lf'][1] if 'Lf' in v else v['Luf'][1] if 'Luf' in v else v.get('f') or s['test']
    P = {'inductance_uH':dict(typ=sig(nh/1e3),cond=f'{test:g} MHz, 25 °C; nominal value, tolerance ±{tol:g} %',src='sheet',loc=loc),
         'inductance_tolerance_pct':dict(min=-tol,max=tol,cond=f'{test:g} MHz'+(f'; the sheet also offers {v["tol"].split(",",1)[1].replace(",",", ")} %' if ',' in v.get('tol','') else ''),src='sheet',loc=loc),
         'inductance_test_frequency_kHz':dict(typ=sig(test*1e3),cond='',src='sheet',loc=loc if 'L' not in v or 'f' in v else 'notes under the table, inductance'),
         'dcr_mohm':dict(max=sig(v['dcrm'] if 'dcrm' in v else v['dcr']*1e3,5),cond='DC, 25 °C',src='sheet',loc=loc)}
    srf = sig(v['srfG']*1e3 if 'srfG' in v else v['srfM'])
    P['srf_MHz'] = {s['srf']:srf,'cond':'self-resonant frequency'+(', typical' if s['srf']=='typ' else ''),'src':'sheet','loc':loc}
    amps = v['IA'] if 'IA' in v else sig(v['I']/1e3)
    P['irms_A'] = dict(typ=amps,cond=f'current giving a {s["rise"]} °C rise from 25 °C ambient, board not stated; reference only, not an absolute maximum' if s['rise']!=40 and series!='0201CT' else f'current giving a {s["rise"]} °C rise at 25 °C ambient, board not stated',src='sheet',loc=loc+'; meaning: note under the table')
    for k in ('85','125'):
        if 'I'+k in v:
            P[f'irms_{k}C_A'] = dict(max=sig(v['I'+k]/1e3),cond=f'maximum current that can be applied at {k} °C',src='sheet',loc=loc)
    define(P,rise=float(s['rise']))
    hot,most = s.get('hot',125),s.get('part',140)
    where = next(f'p. {i}' for i,l in enumerate(raw,1) if re.search(rf'Ambient temperature\s+–40 ?°C to \+{hot} ?°C with',l))
    P['temperature_min_C'] = dict(min=-40.,cond='ambient temperature with Irms current',src='sheet',loc=where+' Ambient temperature')
    P['temperature_max_C'] = dict(max=float(hot),cond=f'ambient temperature with Irms current; the part itself, with its temperature rise, at most {most} °C',src='sheet',loc=where+' Ambient temperature, Maximum part temperature')
    C,notes = {},[]
    if 'Qmin' in v:
        P['quality_factor_ratio'] = dict(min=v['Qmin'],cond=f'{test:g} MHz, 25 °C',src='sheet',loc=loc)
    elif 'Qf' in v:
        P['quality_factor_ratio'] = dict(min=v['Qf'][0],cond=f'{v["Qf"][1]:g} MHz, 25 °C',src='sheet',loc=loc)
    for letter,key,unit,k in (('Q','quality_factor','ratio',1.),('L','inductance','uH',1e-3),('Z','impedance','ohm',1.)):
        pts = [[float(c[1:]),sig(x*k,5)] for c,x in v.items() if re.fullmatch(letter+r'\d+',c) and x is not None]
        if letter=='Q' and 'Qft' in v:
            pts = [[v['Qft'][1],v['Qft'][0]]]
        if letter=='Z':                                 # two values on the sides of a resonance are no curve
            for f,z in pts:
                P[f'impedance_{f:g}MHz_ohm'] = dict(typ=z,cond=f'{f:g} MHz, 25 °C, typical',src='sheet',loc=loc)
            continue
        if len(pts)>1:
            C[f'{key}_vs_frequency'] = dict(x='frequency_MHz',y=f'{key}_{unit}',points=pts,cond='typical, 25 °C; the values of the table, no more points are printed',src='sheet',loc=loc,method='table')
        if pts and letter=='Q' and 'quality_factor_ratio' not in P:
            P['quality_factor_ratio'] = dict(typ=pts[0][1],cond=f'{pts[0][0]:g} MHz, 25 °C, typical',src='sheet',loc=loc)
        elif len(pts)==1:
            P[f'{key}_{pts[0][0]:g}MHz_{unit}'] = dict(typ=pts[0][1],cond=f'{pts[0][0]:g} MHz, 25 °C, typical',src='sheet',loc=loc)
    if air:
        size,lands = coil(series,short,pages)
        body = [sig(size[0][0]+size[0][1]),sig(size[1][0]+size[1][1]),sig(size[2][0]+size[2][1])]
        what,sat = 'square air core coil','the coil has an air core; the sheet rates no saturation current'
        place = f'p. 2 table, row {short}: length A, width B, height C with their tolerances (maxima here), land pitch D, land E x F'
        if body[1]>body[0]:
            body[:2] = body[1::-1]
            place += '; the winding is wider than long: body_mm has the width B first'
    else:
        body,lands = dimensions(series,pages)
        body = list(body)
        if 'width' in v:
            body[1] = {'1':1.118,'2':1.271}[v['width']]
        if s.get('wide') and nh>=s['wide'][0]:
            body[1] = s['wide'][1]
        core = re.search(r'Core material\s+([A-Za-z]+(?:/[A-Za-z]+)?)',' '.join(raw))[1]
        what,sat = CORE[core]
        if core!='Ceramic' and 'willnotsaturate' not in re.sub(r'\s','',' '.join(raw)):
            raise ValueError('no note on saturation')
        if series=='0201HL':
            sat = 'the sheet: "Because the core is not ferromagnetic, there is no core saturation"'
        what = f'wirewound chip inductor, {what}'
        place = f'p. {s["dpage"]} drawing, dimension table and Recommended Land Pattern; body: maxima without optional solder'
    package = dict(name=s['case'],body_mm=body,pins=dict(TWO_ENDS),lands_mm=lands,src='sheet',loc=place)
    gaps = [dict(key='isat_A',reason=sat),dict(key='inductance_vs_current',reason='the sheet has no curve of inductance against current'),
            dict(key='loss_model',reason='no loss at large signals is published')]
    term = {'R':'matte tin over nickel','E':'matte tin over nickel','L':'tin-silver over copper' if air else 'gold over nickel'}[mpn[-2]]
    notes.append('The sheet also draws curves against frequency, '+('for every value of the series' if series=='0201HL' else 'for a few values of the series only')+'; they are not read.')
    q = P.get('quality_factor_ratio')
    qual = f', Q {"at least" if "min" in q else "typically"} {q.get("min",q.get("typ")):g} at {q["cond"].split(" MHz")[0]} MHz' if q else ''
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Coilcraft',**{'class':'inductor'},status='research record',
               summary=f'Coilcraft {series} {what}, {nh:g} nH ±{tol:g} %{qual}, {amps:g} A, {P["dcr_mohm"]["max"]:g} mohm maximum, {s["case"]}',family=f'Coilcraft {series} {what}',
               variants=[f'{mpn}: {tol:g} %, {term}, 7 inch reel; the sheet writes {part} and lists the codes for other tolerances, terminations and reels'],
               sources=src,package=package,params=P,**(dict(curves=C) if C else {}),gaps=gaps,notes=notes+['Generated by partgen_coilcraft_rf.py.'])
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',nargs='*',default=[])
    ap.add_argument('--part',action='append',default=[],help='also write this part into the library')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    a = ap.parse_args(argv)
    failed = 0
    for series in a.series or SHEETS:
        s = SHEETS[series]
        pdf = Path(a.cache)/f'{s.get("file",series).lower()}.pdf'
        raw = subprocess.run(['pdftotext','-raw',str(pdf),'-'],check=True,capture_output=True).stdout.decode().replace('\n',' ').split('\f')
        text = re.sub(r'\s+',' ',' '.join(raw))
        rise = f'{s["rise"]}°Ctemperaturerisefrom25°C' if s['rise']!=40 and series!='0201CT' else None
        flat = re.sub(r'\s','',text)
        if s['rev'] not in text or (rise not in flat if rise else not re.search(rf'causes?a?{s["rise"]}°Criseat25°C',flat)):
            raise ValueError(f'{series}: revision or meaning of the rated current differs')
        if f'Maximumparttemperature+{s.get("part",140)}°C' not in flat:
            raise ValueError(f'{series}: maximum part temperature differs')
        if 'test' in s and f'{s["test"]:g}MHz' not in flat:
            raise ValueError(f'{series}: test frequency not found')
        pages = [lines(pdf,i) for i in range(1,len([p for p in raw if p.strip()])+1)]
        table,odd = rows(series,pages)
        if odd:                                         # a word beside the table can hold a line together or tear it: read those rows with a finer step
            finer,_ = rows(series,[lines(pdf,i,3) for i in range(1,len(pages)+1)])
            table.update({p:r for p,r in finer.items() if p not in table})
            odd = [l for l in odd if not any(p in l for p in table)]
        if s.get('e24'):
            table = {p:r for p,r in table.items() if any(p.startswith(q) for q in ALSO) or any(abs(r[1]['L']/(e*d)-1)<1e-3 for e in E24 for d in (.1,1.,10.,100.))}
        print(f'{series}: {len(table)} rows; lines not read: {odd}')
        for part,row in table.items():
            try:
                rec = record(series,part,row,pdf,pages,raw)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{part}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.part)
    return 1 if chosen.absent(a.part) or failed else 0


if __name__=='__main__':
    sys.exit(main())
