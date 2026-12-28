# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for onsemi's transistors with built-in bias resistors.

    python partgen_digital.py CACHE_DIR MPN|all [...] [--out records/bjt] [--rows]

CACHE_DIR/onsemi holds one sheet for each resistor pair (`dtc114e.pdf`). The tables are read by their printed rules
(ruled.py), the thermal values from the text of the part's own package. Curves are the first set of
typical figures of the sheet, which its page title gives to all packages but SOT-1123. Every value is a magnitude;
`polarity` N or P carries the sign. The built-in resistors are r1_kohm (in series with the base) and r2_kohm (base to
emitter); hFE and the input voltages are those of the whole part, resistors included.
"""
import argparse
import datetime
import hashlib
import re
import sys
from pathlib import Path

import figcurves
import figread
import figvec
import partgen_fet
import ruled
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from onsemi_cases import CASES
from partgen_onsemi import inside,plain

sig = partgen_fet.sig
PINS = {'1':'B (input, through R1)','2':'E','3':'C'}
CASE = {'LT1G':('318','SOT-23'),'MUN5':('419','SC-70/SOT-323'),'MUN2':('318D','SC-59'),'ET1G':('463','SC-75'),'M3T5G':('631AA','SOT-723')}
# sheet: SOT-23 part, and the other packages recorded
PAIRS = {'dtc113e':'MMUN2230LT1G','dtc114e':'MMUN2211LT1G MUN5211T1G DTC114EET1G DTC114EM3T5G MUN2211T1G','dtc114t':'MMUN2215LT1G','dtc114y':'MMUN2214LT1G MUN5214T1G DTC114YET1G','dtc115e':'MMUN2236LT1G',
         'dtc123e':'MMUN2231LT1G','dtc123j':'MMUN2235LT1G MUN5235T1G DTC123JET1G','dtc124e':'MMUN2212LT1G MUN5212T1G','dtc124x':'MMUN2234LT1G','dtc143e':'MMUN2232LT1G MUN5232T1G','dtc143t':'MMUN2216LT1G',
         'dtc143z':'MMUN2233LT1G MUN5233T1G DTC143ZET1G','dtc144e':'MMUN2213LT1G MUN5213T1G DTC144EET1G','dtc144t':'MMUN2240LT1G','dtc144w':'MMUN2237LT1G',
         'dta113e':'MMUN2130LT1G','dta114e':'MMUN2111LT1G MUN5111T1G DTA114EET1G','dta114t':'MMUN2115LT1G','dta114y':'MMUN2114LT1G MUN5114T1G','dta115e':'MMUN2136LT1G',
         'dta123e':'MMUN2131LT1G','dta123j':'MMUN2135LT1G MUN5135T1G','dta124e':'MMUN2112LT1G','dta124x':'MMUN2134LT1G','dta143e':'MMUN2132LT1G','dta143t':'MMUN2116LT1G',
         'dta143z':'MMUN2133LT1G MUN5133T1G DTA143ZET1G','dta144e':'MMUN2113LT1G MUN5113T1G','dta144t':'MMUN2140LT1G','dta144w':'MMUN2137LT1G'}
PARTS = {mpn:sheet for sheet,names in PAIRS.items() for mpn in names.split()}
FIGURES = dict(hfe='Current Gain',cob='Output Capacitance',vin='Input Voltage (?:vs|versus)')


def case_of(mpn):
    return CASE[next(k for k in CASE if (mpn.endswith(k) if k[0] in 'LEM' and not k.startswith('MUN') else mpn.startswith(k)))]


def tables(pdf):
    """({row name: row}, rows without a symbol) of the ratings and the electrical characteristics."""
    found,lost = {},[]
    for page in range(1,6):
        for r in ruled.rows(pdf,page):
            sym = re.sub(r'[\s()]','',r.get('symbol',''))
            if not {'min','typ','max'}&set(r) or re.match(r'PD|.{0,2}(?:RθJ|YJ|ΨJ)|RθJ|TJ',sym) or 'Thermal Resistance' in r.get('parameter',''):
                continue
            if sym in found and found[sym]!=r:
                raise ValueError(f'{sym} twice')
            if sym:
                found[sym] = r
            else:
                lost.append(r)
    return found,lost


def record(mpn,cache):
    sheet = PARTS[mpn]
    pdf = cache/'onsemi'/f'{sheet}.pdf'
    first,polarity = partgen_fet.text(pdf,1),'N' if sheet.startswith('dtc') else 'P'
    if not re.search('NPN Transistors' if polarity=='N' else 'PNP Transistors',first):
        raise ValueError('polarity')
    listed = ' '.join(partgen_fet.text(pdf,k) for k in range(1,partgen_fet.page_count(pdf)+1))
    if not re.search(rf'\b{mpn}\b',listed):
        raise ValueError('not in the ordering table')
    case,where = case_of(mpn)
    pair = re.search(r'R1 ?= ?([\d.]+) ?k\S*, ?R2 ?= ?(\S+)',first)
    r1,r2 = float(pair[1]),pair[2] if re.fullmatch(r'[\d.]+',pair[2]) else None
    r2 = None if sheet.endswith('t') else float(r2)
    found,lost = tables(pdf)
    P = {}
    def put(key,sym,cond=None,unit=1.,names=('min','typ','max')):
        r = found.pop(sym)
        text = re.search(r'\((?=V|I)([^)]*)\)',r.get('parameter',''))
        v = {n:sig(abs(float(r[n].replace('±','')))*unit,6) for n in names if re.fullmatch(r'±?-?[\d.]+',r.get(n,''))}
        if not v:
            raise ValueError(f'{sym}: {r}')
        P[key] = dict(v,cond=cond or re.sub(r'(?<![\w.])-\s*(?=[\d.])','',plain(text[1])).replace('kohm','k ohm'),src='ds',loc=f"p. {r['page']} "+('maximum ratings' if r['page']==1 else 'electrical characteristics'))
        return r
    put('vceo_max_V','VCEO','collector to emitter'),put('vcbo_max_V','VCBO','collector to base'),put('ic_max_A','IC','continuous',1e-3)
    put('vi_fwd_max_V','VINfwd','input, forward: across R1 and the base'),put('vi_rev_max_V','VINrev','input, reverse: across R1 and R2 or the emitter junction')
    put('hfe_ratio','hFE'),put('vce_sat_V','VCEsat')
    for key,sym in (('vi_off_V','Vioff'),('vi_on_V','Vion')):
        limit = 'max' if sym=='Vioff' else 'min'
        r = dict(found[sym])
        put(key,sym,names=(limit,))
        found[sym] = r
        put(key[:-2]+'_typ_V',sym,names=('typ',))
    P['vi_off_V']['cond'] += '; the part is off at or below this'
    P['vi_on_V']['cond'] += '; the part is on at or above this'
    put('vol_V','VOL'),put('voh_V','VOH')
    put('icbo_nA','ICBO'),put('iceo_nA','ICEO'),put('iebo_mA','IEBO')
    put('r1_kohm','R1','built in, from the input pin to the base')
    if P['r1_kohm']['typ']!=r1:
        raise ValueError('R1 of the table is not R1 of the title')
    ratio = found.pop('R1/R2',None)
    if r2:
        found['R1/R2'] = ratio
        put('r1_r2_ratio','R1/R2','R1 divided by R2')
        P['r2_kohm'] = dict(typ=r2,cond='built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio',src='ds',loc='p. 1 title')
        if abs(r1/r2/P['r1_r2_ratio']['typ']-1)>.06:
            raise ValueError(f'R1/R2 {r1/r2:.3g} against {P["r1_r2_ratio"]["typ"]}')
    lost += [r for k,r in found.items() if k not in ('VBRCBO','VBRCEO')]
    at = lambda key,name:float(re.search(name+r' ([\d.]+) mA',P[key]['cond'])[1])*1e-3
    text = lambda v,cond,key,how='text':dict(typ=sig(v,6),cond=cond,src='ds',loc=P[key]['loc'],method=how)
    P['hfe_at_A'] = text(at('hfe_ratio','IC'),'collector current of hfe_ratio','hfe_ratio')
    P['vce_sat_at_A'] = text(at('vce_sat_V','IC'),'collector current of vce_sat_V','vce_sat_V')
    P['vce_sat_beta_ratio'] = text(at('vce_sat_V','IC')/at('vce_sat_V','IB'),'IC/IB of vce_sat_V','vce_sat_V','computed')
    # The thermal table prints each value for two boards, the first the minimum pad (SOT-1123 aside). Its rows are read
    # from the text of the package's block, and must agree with each other: PD = 125 K / RthJA, derating = 1 / RthJA.
    block,loc = [],None
    for page in (2,3,4,5):
        words = partgen_fet.text(pdf,page).replace('−','-').replace('\uf0b4','x')
        for m in re.finditer(r'(?s)(?:THERMAL CHARACTERISTICS|Thermal Characteristics|\n) *\(((?:SC|SOT)-[^)]*)\) *\([^\n]*\n(.*?)(?=(?i:thermal characteristics)|\n *\((?:SC|SOT)-|Table \d|\n\s*\d\. FR|www\.|$)',words):
            if m[1]==where:
                block,loc = block+[m[2]],loc or f'p. {page} thermal characteristics, {where}'
    printed = re.sub(r'\(Notes? \d\)|TA ?= ?25|above 25|-55 ?to|\+150','',' '.join(block))
    numbers = [float(v) for v in re.findall(r'(?<![\w.])\d+(?:\.\d+)?(?![\w.])',printed)]
    if len(numbers) not in (6,8):
        raise ValueError(f'thermal block {numbers}')
    if not re.search(r'-55 ?to \+150',' '.join(block)):
        raise ValueError('junction temperature')
    for n,(tag,board) in enumerate((('','FR-4 board, minimum pad'),('_1in_pad','FR-4 board, 1.0 x 1.0 inch pad'))):
        pd,slope,ja = numbers[n],numbers[2+n],numbers[4+n]
        if not .85<125e3/ja/pd<1.15 or not .85<1e3/ja/slope<1.15:
            raise ValueError(f'power and thermal resistance do not agree: {numbers}')
        P[f'pd{tag}_W'] = dict(max=sig(pd*1e-3,6),cond=board+', TA 25 C',src='ds',loc=loc)
        P[f'theta_ja{tag}_K_W'] = dict(max=ja,cond=board,src='ds',loc=loc)
        if len(numbers)==8:
            P[f'theta_jl{tag}_K_W'] = dict(max=numbers[6+n],cond=board,src='ds',loc=loc)
    P['tj_max_C'] = dict(min=-55.,max=150.,cond='junction and storage',src='ds',loc=loc)
    C,gaps,said = {},[],[]
    figs = {}
    for page in range(4,8):
        for g in figvec.figures(str(pdf),page,crossing=True,tol=.012):
            title = re.sub(r'\s+',' ',g['title'])
            role = next((k for k,x in FIGURES.items() if k not in figs and re.search(x,title,re.I)),None)
            if role:
                figs[role] = (page,g,re.search(r'Figure \d+',title)[0] if 'Figure' in title else title[:40])
    def store(key,role,x,y,points,cond):
        page,g,title = figs[role]
        pts,e = figread.fewer(points,g)
        k = 1e-3 if x=='ic_A' else 1
        C[key] = dict(x=x,y=y,points=[[sig(max(a,0)*k),sig(b)] for a,b in pts],cond=cond,method='digitized',src='ds',loc=f'p. {page} {title}',
                      uncertainty='line vertices read from the PDF vectors, axes from the grid; '+figread.said(e))
    def curves(role):
        if role not in figs or 'limits' not in figs[role][1]:
            return [],[],''
        page,g,_ = figs[role]
        s = inside(pdf,page,g)
        t = sorted({int(v) for v in re.findall(r'(?<![\d.])(-?\d{2,3}) ?(?:[°o5_]\s?)?C\b',s)},reverse=True)
        return [c for c in figcurves.curves(g) if len(c)>3],t,s
    cs,t,s = curves('hfe')
    if len(cs)==len(t)==3 and 'VCE = 10 V' in s.replace('-',''):
        at5 = lambda c:figcurves.value(c,5.)
        cs.sort(key=at5,reverse=True)            # at 5 mA the gain rises with temperature
        for c,deg in zip(cs,t):
            store('hfe_vs_ic'+('' if deg==25 else f'_{deg}C'.replace('-','m')),'hfe','ic_A','hfe_ratio',c,f'VCE 10 V, {deg} C, typical')
        got = at5(cs[1])
        said.append(f"hFE at IC 5 mA, VCE 10 V: the typical curve reads {got:.3g}, the table says {P['hfe_ratio']['typ']:g} typical"+(' (hfe_ratio, hfe_vs_ic): the figure and the table disagree.' if abs(got/P['hfe_ratio']['typ']-1)>.1 else '.'))
        if not .5<got/P['hfe_ratio']['typ']<2:
            raise ValueError(said[-1])
    else:
        gaps.append(dict(key='hfe_vs_ic',reason='The gain figure could not be read as three curves.'))
    cs,t,s = curves('cob')
    if len(cs)==1 and t==[25]:
        store('cob_vs_vcb','cob','vcb_V','c_pF',cs[0],'10 kHz, IE 0, 25 C, typical')
        gaps.append(dict(key='cob_pF',reason='Not in the table; typical curve in cob_vs_vcb.'))
    else:
        gaps += [dict(key='cob_vs_vcb',reason='The capacitance figure could not be read.'),dict(key='cob_pF',reason='Not in the table; the figure could not be read.')]
    cs,t,s = curves('vin')
    vo = re.search(r'VO = -?([\d.]+) V',s)
    if len(cs)==len(t)==3 and vo:
        cs.sort(key=lambda c:figcurves.value(c,max(2.,c[0][0])))     # at small currents the base voltage falls with temperature
        store('vi_on_vs_ic','vin','ic_A','vi_V',cs[1],f'VO {vo[1]} V, 25 C, typical')
    for k,why in (('vebo_max_V','The base is not a pin; the reverse limit of the input is vi_rev_max_V.'),('vbe_on_V','The base is behind R1; the input voltages are vi_off_V and vi_on_V.'),('vbe_on_vs_ic','The base is behind R1; the input voltage against current is '+('vi_on_vs_ic.' if 'vi_on_vs_ic' in C else 'drawn, but was not read.')),
                  ('vce_sat_vs_ic','The curves of the three temperatures lie on each other in the figure and were not told apart.'),('ft_MHz','The sheet gives no transition frequency.'),('cib_pF','The sheet gives no input capacitance.'),
                  ('storage_time_ns','The sheet gives no switching times.'),('fall_time_ns','The sheet gives no switching times.'),('spice_model','The sheet names no model; none was looked up.'),('stock','No distributor listing looked up.')):
        gaps.append(dict(key=k,reason=why))
    pk = CASES[case]
    page = next(k for k in range(5,partgen_fet.page_count(pdf)+1) if re.search(rf'CASE {case}\b',partgen_fet.text(pdf,k)))
    issue = re.search(r'\bISSUE\s+([A-Z]+)\b',partgen_fet.text(pdf,page))[1]
    if issue not in pk['issue'].split():
        raise ValueError(f'case {case} issue {issue}')
    package = dict(name=pk['name'],body_mm=pk['body_mm'],lands_mm=pk['lands_mm'],pins=PINS,src='ds',loc=f"p. {page} case outline {case} issue {issue}: {pk['loc']}. Pin functions from p. 1",note='Top view, y down, origin at the pattern centre.')
    date,rev = re.search(r'([A-Z][a-z]+,? \d{4})\s*[−–-]\s*Rev\.? ?(\w+)',first).groups()
    kind = f'{r1:g} k ohm series and '+(f'{r2:g} k ohm base-emitter' if r2 else 'no base-emitter')+' resistor'
    P = {k:P[k] for k in [k for k in partlib.EXPECTED['bjt'] if k in P]+[k for k in P if k not in partlib.EXPECTED['bjt']]} if hasattr(partlib,'EXPECTED') else P
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='onsemi',**{'class':'bjt'},polarity=polarity,status='research record',
               summary=f"{mpn}: 50 V 100 mA {polarity}{'PN' if polarity=='N' else 'NP'} transistor with built-in {kind} in {where}; hFE {P['hfe_ratio']['min']:g} min (IC 5 mA), VCE(sat) {P['vce_sat_V']['max']:g} V max, input on at {P['vi_on_V']['min']:g} V.",
               family=f'onsemi digital transistors (BRT), {sheet.upper()}: R1 {r1:g} k ohm, '+(f'R2 {r2:g} k ohm' if r2 else 'no R2'),variants=[],
               sources=[dict(id='ds',kind='datasheet',url=f'https://www.onsemi.com/pdf/datasheet/{sheet}-d.pdf',revision=f'{sheet.upper()}/D, {date}, Rev. {rev}',retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())],
               package=package,params=P,curves=C,models=[],gaps=gaps,ambiguities=[],
               notes=['hFE, the saturation voltage and the input voltages are those of the whole part, its resistors included.']+said)
    return rec,lost


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'bjt')
    a = a.parse_args(argv)
    bad = 0
    for mpn in PARTS if 'all' in a.part else a.part:
        try:
            rec,lost = record(mpn,a.cache)
            path = a.out/partlib.filename(mpn)
            problems = partlib.check(partlib.annotate(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError) as e:
            bad += 1
            print(f'{mpn}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(path,rec)
        print('table rows not taken:',*(lost or ['none']),sep='\n     ')
        print(rec['summary'],'|',rec['notes'][-1],'| curves',list(rec['curves']))
    return 1 if bad else 0


if __name__=='__main__':
    sys.exit(main())
