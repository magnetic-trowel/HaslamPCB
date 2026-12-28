# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for onsemi and former Fairchild MOSFETs from the maker's data sheet.

    python partgen_onsemi.py CACHE_DIR PART|all [...] [--out records/mosfet] [--spice] [--rows]

CACHE_DIR holds `onsemi/<file>.pdf` and, where onsemi serves one, the PSpice library `onsemi/<file>.lib`.
The tables are read by their printed rules (ruled.py): a value keeps the conditions of the cell beside
it. Declared here by hand, from the rendered pages: the package of each part (case outlines looked at
by eye), and where a figure cannot be read. Every row that no pattern takes is printed. The curves and
their comparison with the table are those of partgen_fet.py.
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import figcurves
import figvec
import partgen_fet
import ruled
import spicefet
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from onsemi_cases import CASES

NUM = r'[±+-]?\s*\d[\d,]*(?:\.\d+)?'


def number(s):
    return float(re.sub(r'[±+,\s]','',s))


def plain(s):
    """A printed condition in the words of the library: VGS 10 V, ID 20 A, TJ 125 C."""
    s = re.sub(r'\(?Notes? [\w ,&]+\)?|\((?:Figure|Fig\.?)[^)]*\)','',s)
    s = re.sub(r'(\bRG?(?:GEN)? ?=? ?[\d.]+) ?W\b',r'\1 ohm',s)                # the omega of a symbol font reads W in the plain text
    s = s.replace('µ','u').replace('Ω',' ohm').replace('°C',' C').replace('_C',' C').replace('° C',' C').replace(' v ',' <= ').replace('≤','<=').replace('_','')
    s = re.sub(r'\b(V|A|mA|uA|µA)dc\b',r'\1',s)
    s = re.sub(r'^(GS|DS|DD)\b',r'V\1',re.sub(r'([,;] ?)(GS|DS)\s*=',r'\1V\2 =',s))
    s = re.sub(r'\s*=\s*',' ',s)
    s = re.sub(r'(?<=\d)(?=(?:V|A|mA|uA|MHz|kHz|ohm|mH)\b)',' ',s)
    s = re.sub(r'(?<=\d)\s+C\b',' C',s)
    s = re.sub(r'\b(I[DSF]D?) (-?)([\d.]+) mA\b',lambda m:f'{m[1]} {m[2]}{float(m[3])/1e3:g} A' if float(m[3])>=10 else m[0],s)
    s = re.sub(r'\bA ?/ ?us\b','A/us',re.sub(r'dif ?/ ?dt','di/dt',s))
    s = re.sub(r'(\bRGEN [\d.]+)(?=,|$)',r'\1 ohm',re.sub(r'\s*;\s*',', ',s))
    s = re.sub(r'^(V[GD]S -?[\d.]+)(?=,\s*I)',r'\1 V',s)               # "VGS = 4.5, ID = 3.0 A"
    s = re.sub(r'(?i)d[iI][sSfFdD]?/dt?\b|dIF/dt|dISD/dt|dls/dt','di/dt',s)
    s = re.sub(r'\bVGS VDS\b','VGS = VDS',re.sub(r'\bA/s\b','A/s as printed',s))
    return re.sub(r'\s+',' ',re.sub(r'\s*,(?:\s*,)*\s*',', ',s)).strip(' ,()')


def magnitudes(s):
    """P-channel conditions without their minus signs."""
    return re.sub(r'(?<![\w.])-\s*(?=[\d.])','',s)


SCALE = {'V':(1,'V'),'Vdc':(1,'V'),'mV':(1e-3,'V'),'A':(1,'A'),'Adc':(1,'A'),'mA':(1e-3,'A'),'mAdc':(1e-3,'A'),'W':(1,'W'),'mW':(1e-3,'W'),'mJ':(1e-3,'J'),'nC':(1,'nC'),'µC':(1e3,'nC'),
         'pF':(1,'pF'),'ns':(1,'ns'),'nsec':(1,'ns'),'µs':(1e3,'ns'),'S':(1,'S'),'mS':(1e-3,'S'),'mhos':(1,'S'),'Mhos':(1,'S'),'°C/W':(1,'K_W'),'C/W':(1,'K_W'),'_C/W':(1,'K_W'),'C/ W':(1,'K_W'),'° C/W':(1,'K_W'),'°C':(1,'C'),'C':(1,'C'),'_C':(1,'C')}


def notes_of(pdf):
    """{note number: its text} from the first four pages; the boards of the thermal notes are pictures with a line of text each."""
    found = {}
    for page in range(1,min(4,partgen_fet.page_count(pdf))+1):
        words = partgen_fet.text(pdf,page)
        for m in re.finditer(r'(?m)^\s{0,40}(\d{1,2})[.:]\s+(\S.*(?:\n(?!\s*(?:\d{1,2}[.:]\s|\S*www|\s*$)).*){0,3})',words):
            found.setdefault(m[1],re.sub(r'\s*(?:ORDERING INFORMATION|See detailed).*','',re.sub(r'\bR(?:q|\W{0,2})(?=J[AC]\b)','Rθ',re.sub(r'\s+',' ',m[2]))))
    return found


def params(pdf,polarity,by_hand=False,ohms=False):
    """The params of one single MOSFET and the rows nothing took; by_hand: the ratings table is declared in PARTS; ohms: the unit of RDS(on) is not in the text layer and is ohm."""
    P,lost = {},[]
    notes = notes_of(pdf)
    found = [r for page in range(1,min(4,partgen_fet.page_count(pdf))+1) for r in ruled.rows(pdf,page)]
    words = ' '.join(partgen_fet.text(pdf,k) for k in range(1,min(6,partgen_fet.page_count(pdf))+1))
    letters = sorted(set(re.findall(r'(?:Note |, )\d([abc])\b',' '.join(r.get('parameter','') for r in found))))
    pads = re.search(r'(?i)minimum\s+(?:mounting\s+)?pad|mounted on a\s+minimum',words)
    def label(r):
        return ' '.join(str(r.get(k,'')) for k in ('symbol','parameter','cond','min','typ','max','value','unit'))
    def values(r,unit,names=('min','typ','max')):
        out = {}
        for n in names:
            if n in r:
                m = re.fullmatch(rf'({NUM})(?:\s*\(.*\))?',r[n].strip())
                if not m:
                    raise ValueError(f'value {r[n]!r} in {label(r)}')
                x = number(m[1])
                out[n] = partgen_fet.sig((abs(x) if polarity=='P' else x)*unit,6)
        return out
    def scale(r,want):
        u = r.get('unit','').replace(' ','')
        if want=='ohm':
            top = max(number(r[n]) for n in ('typ','max') if n in r)
            if u in ('mΩ','m'):
                return 1.
            if u=='Ω' or not u and (ohms or top<1):
                return 1e3
            if not u and top>=10:
                return 1.
        elif want=='uA' and u in ('µA','µAdc','A','Adc','nA','mA'):
            return {'nA':1e-3,'mA':1e3}.get(u,1.)    # leakage printed as A: the micro sign is not in the text layer
        elif want=='nA' and u in ('nA','nAdc','µA','A','µAdc','mA'):
            return 1. if u.startswith('n') else 1e6 if u=='mA' else 1e3
        elif u in SCALE and SCALE[u][1]==want:
            return SCALE[u][0]
        raise ValueError(f'unit {u!r} for {want} in {label(r)}')
    def loc(r,title):
        return f"p. {r['page']} {title}"
    def put(key,r,cond,v,title):
        if key in P or not v:
            return False
        P[key] = {**{k:x for k,x in v.items()},'cond':cond,'src':'ds','loc':loc(r,title)}
        return True
    said = lambda r:magnitudes(plain(r.get('cond',''))) if polarity=='P' else plain(r.get('cond',''))
    hot = lambda c:(m := re.search(r'T[JCA] (\d+) ?C',c)) and int(m[1])>30 and int(m[1]) or None
    el = 'electrical characteristics'
    rds,qg = [],[]
    # electrical table first: it settles which gate drive is the primary one
    for r in found:
        sym = re.sub(r'[\s()._-]','',r.get('symbol','')).upper()
        what = r.get('parameter','')
        if re.fullmatch(r'(?:V|Vdc) mV/.*',r.get('unit','')):            # the row of the temperature coefficient shares the unit cell
            r = {**r,'unit':'V'}
        if re.match(r'R\W?[ΘΨ]?J',sym) or 'Part Number' in what or 'Reel' in label(r):
            continue
        if 'value' in r or not any(re.match(r'[±+-]?\s*[\d.]',r.get(n,'')) for n in ('min','typ','max')) or 'unit' not in r and not re.match('R?DS',sym):
            continue
        # some sheets print the condition under the parameter's name
        inner = re.search(r'\(((?:V|I|f )[^)]*(?:\)[^)]*)?)\)?$',what)
        if 'cond' not in r and inner:
            r = {**r,'cond':inner[1]}
        lead = re.search(r'\s([VI])$',what)          # a subscripted letter that hangs over the rule
        if lead and re.match(r'(?:GS|DS|D|S)\s*=',r.get('cond','')):
            r = {**r,'cond':lead[1]+r['cond']}
        c = re.sub(r'\bISD\b','IS',said(r))
        if polarity=='N':
            c = re.sub(r'\bVDS -([\d.]+ V)',r'VDS \1 (printed with a minus sign)',c)
        if sym in ('BVDSS','VBRDSS','VGSTH'):
            c = re.sub(r'\b250 A','250 uA',c)       # the micro sign is not in some text layers; 250 A it is not
        try:
            ok = None
            if re.search('(?i)temperature coeff|temp\\. coeff|coefficient',what) or 'ΔT' in sym or sym.startswith('Δ') or 'mV/' in r.get('unit',''):
                ok = False
            elif re.fullmatch(r'V?\(?BR\)?DSS|BVDSS|VBRDSS',sym):
                ok = put('bvdss_V',r,c,values(r,scale(r,'V')),el)
            elif sym=='IDSS':
                t = hot(c)
                ok = put(f'idss_{t}C_uA' if t else 'idss_uA',r,c,values(r,scale(r,'uA')),el)
            elif sym in ('IGSS','IGSSF'):
                u = scale(r,'nA')
                ok = put('igss_nA',r,c,values(r,u),el)
            elif sym=='IGSSR':
                ok = 'igss_nA' in P and P['igss_nA'].get('max')==values(r,scale(r,'nA')).get('max')
            elif sym in ('VGSTH','VTH','VGSTHTYP'):
                ok = put('vgs_th_V',r,c,values(r,scale(r,'V')),el)
            elif sym in ('RDSON','RDSON'):
                u = scale(r,'ohm')
                m,i = re.search(r'VGS ([\d.]+)(?: ?V|,)',c),re.search(r'I[DS] ([\d.]+) ?(mA|A)',c)
                if not m or not i:
                    raise ValueError(f'condition {c!r}')
                rds.append((float(m[1]),hot(c),values(r,u),c,r))
                ok = True
            elif sym=='GFS':
                ok = put('gfs_S',r,c,values(r,scale(r,'S')),el)
            elif sym in ('CISS','COSS','CRSS','COOS'):
                ok = put({'COOS':'coss'}.get(sym,sym.lower())+'_pF',r,c,values(r,scale(r,'pF')),el)
            elif sym in ('COSSEFF','COSSER','COSSTR'):
                ok = put('coss_er_pF' if 'Energy' in what or sym.endswith('ER') else 'coss_tr_pF',r,c+('' if c else what),values(r,scale(r,'pF')),el)
            elif sym in ('RG','ESR'):
                if r.get('unit') not in ('Ω',None,'','W'):
                    raise ValueError('unit')
                ok = put('rg_ohm',r,c or 'the row names no condition',values(r,1),el)
            elif sym in ('QG','QGTOT','QGTOTAL','QT','QG5','QG10'):
                said_v = re.search(r'at (?:VGS ?=? ?)?-?([\d.]+) ?V',what)
                m = re.search(r'VGS (?:0(?: V)? to )?([\d.]+) ?V',c)
                v = float(said_v[1]) if said_v else float(m[1]) if m else None
                if v is None:
                    raise ValueError(f'gate charge without a gate voltage: {c!r}')
                c = re.sub(r'VGS 0(?: V)? to ([\d.]+ ?V)',r'VGS \1 (from 0 V)',c)
                qg.append((v,values(r,scale(r,'nC')),c if m else c+f', VGS {v:g} V',r))
                ok = True
            elif sym in ('QGTH',):
                ok = put('qg_th_nC',r,c,values(r,scale(r,'nC')),el)
            elif sym in ('QGS','Q1'):
                ok = put('qgs_nC',r,c+(f'; printed as Qgs "{what}"' if what.startswith('Total') else ''),values(r,scale(r,'nC')),el)
            elif sym in ('QGD','Q2'):
                ok = put('qgd_nC',r,c,values(r,scale(r,'nC')),el)
            elif sym=='QOSS':
                ok = put('qoss_nC',r,c,values(r,scale(r,'nC')),el)
            elif sym=='QSYNC':
                ok = put('qsync_nC',r,c,values(r,scale(r,'nC')),el)
            elif sym=='VGP':
                ok = put('vgs_plateau_table_V',r,c,values(r,scale(r,'V')),el)
            elif sym in ('TDON','TR','TDOFF','TF'):
                key = {'TDON':'td_on','TR':'tr','TDOFF':'td_off','TF':'tf'}[sym]
                v = values(r,scale(r,'ns'))
                m = re.search(r'V(?:GS|GEN) ([\d.]+) ?V',c)
                ok = put(key+'_ns',r,c,v,el) or m and put(f'{key}_{partgen_volts(m[1])}_ns',r,c,v,el)
            elif (sym=='VSD' or sym=='VDS' and re.search('(?i)diode|on-voltage|source',what)):
                t = hot(c)
                v = values(r,scale(r,'V'))
                i = re.search(r'I[SDF]D? ([\d.]+) ?(mA|A)',c)
                ok = put(f'body_diode_vf_{t}C_V' if t else 'body_diode_vf_V',r,c,v,el) or i and put(f'body_diode_vf_{i[1].replace(".","_")}{i[2]}_V',r,c,v,el)
            elif sym in ('TRR','TA','TB','QRR'):
                unit = 'nC' if sym=='QRR' else 'ns'
                key = {'TRR':'trr','TA':'ta','TB':'tb','QRR':'qrr'}[sym]
                v = values(r,scale(r,unit))
                m = re.search(r'di/dt ([\d.]+)',c)
                ok = put(f'{key}_{unit}',r,c,v,el) or m and put(f'{key}_{m[1]}A_us_{unit}',r,c,v,el)
            elif sym in ('WDSS','EAS') and r.get('unit')=='mJ':
                v = values(r,1e-3)
                ok = put('eas_J',r,'single pulse, '+c+f" (table value {number(r.get('max',r.get('typ'))):g} mJ)",v,el)
            elif sym in ('IS','ISM'):
                ok = put('is_A' if sym=='IS' else 'ism_A',r,c or what,values(r,scale(r,'A')),el)
            if not ok:
                lost.append(label(r))
        except ValueError as e:
            raise ValueError(f'{e} [{label(r)}]') from None
    # drives of the electrical table
    cold = [x for x in rds if not x[1]]
    drives = [x[0] for x in cold]
    primary = 4.5 if 4.5 in drives else next((v for v,*_ in qg if v in drives),max(drives) if min(drives)>5 else min(drives))
    volts = lambda v:partgen_volts(v)
    for v,t,val,c,r in rds:
        tag = ('' if v==primary else volts(v)+'_')+(f'{t}C_' if t else '')
        if not put(f'rds_on_{tag}mohm',r,c,val,el):
            lost.append(label(r))
    if qg:
        first = next((q for q in qg if q[0]==primary),qg[0])
        for q in [first]+[q for q in qg if q is not first]:
            if not put('qg_nC' if q is first else f'qg_{volts(q[0])}_nC',q[3],q[2],q[1],el):
                lost.append(label(q[3]))
        for k in ('qgs_nC','qgd_nC'):
            if k in P and not P[k]['cond']:
                P[k]['cond'] = 'as qg_nC'
    # ratings and thermal tables
    steady,before = {},{}
    for r in [] if by_hand else found:
        if 'value' not in r and not ('symbol' in r and re.match(r'(?i)R\W?[θψ]?J',re.sub(r'\s','',r['symbol'])) and ('typ' in r or 'max' in r)):
            continue
        sym = re.sub(r'[\s()._-]','',r.get('symbol','')).upper()
        r = {k:re.sub(r'\bNote(?=\d)','Note ',v) if isinstance(v,str) else v for k,v in r.items()}
        what,text = r.get('parameter',''),re.sub('["$]','±',r.get('value',''))      # some sheets encode the sign so; looked at
        if 'unit' not in r and before.get('symbol')==r.get('symbol') and 'unit' in before:
            r = {**r,'unit':before['unit']}
        last_value,before = before,r
        if text and not re.match(NUM,text) or 'unit' not in r and sym!='VGS':
            lost.append(label(r))
            continue
        extra = ' '.join(dict.fromkeys(n for n in re.findall(r'\d[abc]?',' '.join(re.findall(r'\(?Notes? ([\w ,&]+)\)?',label(r))))))
        board = ' '.join(notes.get(n,'') for n in extra.split())
        letter = (re.findall(r'\d([abc])\b',extra) or [''])[0]
        if len(letters)>1 and letter in letters[1:-1]:      # the middle one of three boards
            lost.append(label(r))
            continue
        case_row = re.match(r'R\W?[ΘΨ]?JC',sym)                 # a case value depends on no board, whatever its note says of boards
        small = not case_row and (letter and len(letters)>1 and letter==letters[-1] and bool(pads) or bool(re.search('(?i)min(?:imum|\\.)?(?: recommended)? pad|minimum',board)) and not re.search('1 ?in|650 ?mm',board) or bool(re.search('(?i)min(?:imum|\\.)? pad',what)))
        c = plain(' '.join([what,r.get('cond','')]))
        name = re.sub(r'(?i)^(?:maximum |continuous )*(?:drain current|power dissipation)\s*:?\s*[-|]*\s*','',c).strip(' |-:,')
        if extra:
            name += f' (note {extra.replace(" ",", ")})'
        name = name.replace(' | ',', ').strip()
        t = re.search(r'T(?:C|A|J|mb)\s*=?\s*(\d+)',c)
        place = 'tc' if re.search(r'TC|JC|TJ-?mb|mb\b',c) else 'ta'
        brief = re.search(r'(?:<=?|≤|t)\s*=?\s*(\d+) ?s\b',c)
        try:
            one = lambda want:{'max':partgen_fet.sig(abs(number(re.match(NUM,text)[0]))*scale(r,want),6)}
            ok = None
            if sym in ('VDSS','VDS'):
                ok = put('vds_max_V' if not re.search('tp|transient',c) else 'vdsm_V',r,name if re.search('tp|TJ',c) else 'TA 25 C',one('V'),'ratings')
            elif sym in ('VGS','VGSS'):
                m = re.fullmatch(rf'\+?({NUM})\s*(?:/|to)\s*({NUM})',text.replace('±','')) if '/' in text or 'to' in text else None
                v = sorted((number(m[1]),number(m[2]))) if m else [-number(text),number(text)]
                key = 'vgs_max_V' if not re.search('(?i)non-?rep|AC|transient|tp',c) else 'vgsm_V'
                if polarity=='P' and re.fullmatch(r'-\s*[\d.]+',text) and key=='vgs_max_V':
                    ok = put(key,r,f'printed {text.replace(" ","")} V: the direction that turns the part on; the sheet rates no other',dict(max=-number(text)),'ratings')
                elif number(text.split('/')[0]) and v[0]<0<v[1]:
                    ok = put(key,r,name if key=='vgsm_V' else 'TA 25 C' if not re.search('(?i)DC|contin',c) else 'continuous',dict(min=v[0],max=v[1]),'ratings')
            elif sym in ('ID','IDM','IDMAX','PD') and '/' not in r.get('unit',''):
                kind = 'pd' if sym=='PD' else 'id'
                v = one('W' if kind=='pd' else 'A')
                both = re.search('(?i)contin.*pulse',c) and last_value.get('parameter')==what
                if kind=='id' and (both or sym=='IDM' or re.search('(?i)pulse',c) and not re.search('(?i)contin',c)):
                    ok = put('idm_A',r,'pulsed' if both else name or 'pulsed',v,'ratings')
                elif re.search('(?i)package',c):
                    ok = put('id_package_A',r,name,v,'ratings')
                else:
                    deg = int(t[1]) if t else 25
                    tag = ('tc' if place=='tc' else 'ta')+str(deg)
                    if re.search('(?i)silicon',c):
                        tag = 'silicon' if deg==25 else 'silicon_'+tag
                    if brief:
                        tag += f'_{brief[1]}s'
                    if small:
                        tag += '_min_pad'
                    ok = steady.setdefault((kind,tag),(v,name,r)) is not None and steady[(kind,tag)][2] is r
            elif sym in ('EAS','WDSS') or sym=='EAR':
                m = re.search(r'I\w*(?:\(pk\))? ?=? ?([\d.]+) ?A',c)
                ok = put('ear_J' if sym=='EAR' else 'eas_J',r,('single pulse' if sym!='EAR' else 'repetitive')+(', '+note_eas(board) if board else ', '+name if name else '')+f' (table value {number(text):g} mJ)',one('J'),'ratings')
            elif sym in ('IAS','IAR'):
                ok = put(sym.lower()+'_A',r,name or what,one('A'),'ratings')
            elif sym in ('IS','ISM'):
                ok = put(sym.lower()+'_A',r,name or 'body diode',one('A'),'ratings')
            elif sym.startswith('TJ'):
                m = re.search(r'(-\s*\d+)\s*(?:to|/)?\s*\+?\s*(\d+)',text)
                if m:
                    ok = put('tj_max_C',r,'operating junction and storage temperature',dict(min=number(m[1]),max=number(m[2])),'ratings')
            elif re.match(r'R\W?[ΘΨ]?J',sym):
                to = re.sub(r'R\W?[ΘΨ]?J','',sym).replace('-','')
                to = '' if 'J' in to else to                       # one cell with the symbols of two rows
                said_to = re.search(r'(?i)to[- ](case|ambient)',what)
                swapped = said_to and to[:1] in ('A','C') and said_to[1][0].upper()!=to[0]
                if swapped:                                        # symbol and words disagree: the note with a board letter is the one on a board
                    to = 'A' if letter else 'C'
                to = to or (re.search(r'(?i)to[- ](case|ambient|lead)',what) or ['','?'])[1][0].upper()
                col = 'max' if 'value' in r and page_says_max(pdf,r['page']) or 'max' in r else 'typ'
                x = number(r.get('value',r.get('max',r.get('typ')))) if re.fullmatch(NUM,r.get('value',r.get('max',r.get('typ','')))) else None
                key = {'C':'theta_jc','A':'theta_ja','L':'theta_jl','F':'theta_jf'}.get(to[0])
                if key and x is not None:
                    tag = (f'_{brief[1]}s' if brief else '')+('_min_pad' if small else '')+('_top' if to.startswith('C') and re.search('(?i)top',c) else '')
                    where = name+('' if col=='max' else '; the table does not say typical or maximum')+('; the symbol and the words of this row contradict each other in the sheet, the board note decides' if swapped else '')+(f'; note {extra}: {board[:160]}' if board and extra else '')
                    ok = put(f'{key}{tag}_K_W',r,where,{col:x},'thermal characteristics')
            if not ok:
                lost.append(label(r))
        except (ValueError,TypeError) as e:
            raise ValueError(f'{e} [{label(r)}]') from None
    for kind,unit in (('id','A'),('pd','W')):
        mine = {tag:v for (k,tag),v in steady.items() if k==kind}
        if not mine:
            continue
        main = next((t for t in ('tc25','silicon','ta25','ta25_10s','ta25_5s') if t in mine and (kind=='id' or t!='tc25')),next(iter(mine)))
        if kind=='pd' and 'ta25' not in mine:
            main = None
        for tag,(v,name,r) in mine.items():
            key = f'{kind}_{unit}' if tag==main else f'{kind}_{tag}_{unit}'
            put(key,r,('continuous, ' if kind=='id' and 'ontinuous' not in name else '')+(name or ('TA 25 C')),v,'ratings')
    closed = lambda c:c+')'*max(0,c.count('(')-c.count(')'))
    P = {k:{**v,'cond':closed(v['cond']) or 'the row names no condition'} for k,v in P.items()}
    return P,primary,lost


def old_ratings(page,volts,vgs,vgsm,currents,watts,eas,theta,boards):
    """The maximum ratings of the DPAK parts whose old tables put several rows into one cell, typed from the rendered page.

    currents: continuous at TA 25 C, at TA 100 C, pulsed; watts and theta: case, then the two notes; boards: (key, words) of the two notes."""
    at = f'p. {page} ratings'
    P = dict(vds_max_V=dict(max=volts,cond='TA 25 C'),vgs_max_V=dict(min=-vgs,max=vgs,cond='continuous'),vgsm_V=dict(min=-vgsm,max=vgsm,cond='non-repetitive, tp <= 10 ms'),
             id_A=dict(max=currents[0],cond='continuous, TA 25 C'),idm_A=dict(max=currents[2],cond='single pulse, tp <= '+currents[3]),pd_W=dict(max=watts[0],cond='total power dissipation at TA 25 C, as printed; it goes with the junction-to-case resistance'),
             tj_max_C=dict(min=-55.,max=175.,cond='operating junction and storage temperature'),eas_J=dict(max=eas[0],cond=f'single pulse, {eas[1]} (table value {eas[0]*1e3:g} mJ)'),
             theta_jc_K_W=dict(typ=theta[0],cond='junction to case; the table does not say typical or maximum'))
    if currents[1]:
        P['id_ta100_A'] = dict(max=currents[1],cond='continuous, TA 100 C')
    for k,(tag,words) in enumerate(boards,1):
        P[f'theta_ja{tag}_K_W'] = dict(typ=theta[k],cond=f'junction to ambient, note {k}: {words}; the table does not say typical or maximum')
        if len(watts)>1:
            P[f'pd_ta25{tag or "_board"}_W'] = dict(max=watts[k],cond=f'TA 25 C, note {k}: {words}')
    return {k:{**v,'loc':at} for k,v in P.items()}


def partgen_volts(v):
    v = float(v)
    return f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V')


def note_eas(text):
    return plain(re.sub(r'(?i)^E ?AS of [\d.]+ ?mJ is based on ','',text))[:170]


def page_says_max(pdf,page):
    return bool(re.search(r'(?i)thermal resistance maximum ratings|thermal characteristics.*max',partgen_fet.text(pdf,page)))


def inside(pdf,page,g):
    """The text printed inside the frame of a figure."""
    x0,y0,x1,y1 = g['frame']
    size = [str(int(v)) for v in (x0-2,y0-2,x1-x0+4,y1-y0+4)]
    out = subprocess.run(['pdftotext','-layout','-r','72','-f',str(page),'-l',str(page),*(b for a in zip(('-x','-y','-W','-H'),size) for b in a),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    out = re.sub(r'\s+',' ',out).replace('\u2212','-').replace('\u2013','-')
    return re.sub(r'\b([VI]) (GS|DS|DD|D|S)\b',r'\1\2',out).replace('- ','-')


def printed(pdf,f,polarity):
    """What the figures say of themselves: {declaration of partgen_fet: value}. A declaration of PARTS goes before it."""
    out,skip,seen = {},dict(f.get('skip',{})),set()
    volts = lambda s,name:list(dict.fromkeys(abs(float(v)) for v in re.findall(rf'{name} ?=? ?(-?[\d.]+) ?V',s)))
    amps = lambda s:list(dict.fromkeys(f'{abs(float(v))*(1e-3 if u=="mA" else 1):g}' for v,u in re.findall(r'ID ?= ?(-?[\d.]+) ?(mA|A)\b',s)))
    kelvin = lambda s:sorted({int(v) for v in re.findall(r'(?<![\d.])(-?\d{2,3}) ?(?:[°o5_]\s?)?C\b',s)},reverse=True)
    for page in range(2,min(partgen_fet.page_count(pdf),6)+1):
        for g in figvec.figures(str(pdf),page,crossing=True):
            title = re.sub(r'\s+',' ',g['title'])
            role = next((r for r,pattern in partgen_fet.CAPTION.items() if r not in seen and re.search(pattern,title,re.I) and not (r=='rds_t' and re.search('Gate.*Source|Drain Current',title,re.I))),None)
            if not role or 'limits' not in g:
                continue
            seen.add(role)
            s = inside(pdf,page,g)
            if role=='rds_t':
                v,i = volts(s,'VGS'),amps(s)
                if len(v)==1 and len(i)==1:
                    minus = re.search(r'VGS ?= ?-',s) and polarity=='N'
                    out['temp_drive'] = f'VGS {v[0]:g} V, ID {i[0]} A'+(' (the figure prints the gate voltage with a minus sign)' if minus else '')
            elif role=='rds_v':
                i,t = amps(s),kelvin(s)
                if volts(s,'VGS'):
                    skip.setdefault('rds_v','The figure under this caption is drawn against drain current at one gate voltage.')
                elif len(i)!=1 or not t:
                    skip.setdefault('rds_v','The figure does not name '+('one drain current.' if len(i)!=1 else 'its temperature.'))
                else:
                    out.update(vgs_current=f'ID {i[0]} A',vgs_t=tuple(sorted(t)))
            elif role=='diode':
                out['diode_t'] = tuple(kelvin(s)) or None
            elif role=='gate':
                m = re.search(r'V(?:DS|DD) ?= ?(-?[\d.]+ ?V.*)',s)
                v = sorted({abs(float(x)) for x in re.findall(r'(?<![\d.])(-?[\d.]+) ?V(?!GS)\b',re.sub(r'VGS ?= ?-?[\d.]+ ?V','',m[1]))}) if m else []
                i = amps(s)
                now = 'ID '+(i[0]+' A' if len(i)==1 else 'not stated in the figure')
                cs = [c for c in figcurves.curves(g,span=.5) if c[0][1]<.1*g['limits'][3] and c[-1][1]>.6*g['limits'][3]] if polarity=='N' or g['limits'][3]>0 else []
                ends = [t['points'][-1][0] for t in g['traces'] if len(t['points'])>2 and t['points'][-1][1]>.8*g['limits'][3] and t['points'][0][0]<t['points'][-1][0]]
                if not v:
                    out['gate_at'] = f'VDS not stated in the figure, {now}'
                elif len(v)==1:
                    out['gate_at'] = f'VDS {v[0]:g} V, {now}'
                elif len(v)==len(cs)==3:
                    out['gate_at'] = f'VDS {v[1]:g} V, {now}; the middle of 3 printed drain voltages'
                elif len(v)==len(cs)==2 or len(cs)==1 and cs[0][-1][0]>=max(ends)*.999:
                    out['gate_at'] = f'VDS {v[-1]:g} V, {now}; the highest of {len(v)} printed drain voltages'
                elif cs:
                    out['gate_at'] = None
    return out,skip


def orderables(pdf,name):
    text = ' '.join(partgen_fet.text(pdf,k) for k in range(1,partgen_fet.page_count(pdf)+1))
    return list(dict.fromkeys(re.findall(rf'\b{re.escape(name)}(?:T\d+W?F?G|T\d|-?T\d+G|G)\b',text)))


def record(name,cache):
    f = dict(PARTS[name])
    pdf = cache/'onsemi'/f"{f.get('file',name.lower())}.pdf"
    lib = cache/'onsemi'/f"{f.get('file',name.lower())}.lib"
    first = next(t for t in (partgen_fet.text(pdf,1),partgen_fet.text(pdf,2)) if 'Your technical document begins' not in t)      # some sheets have a cover
    polarity = f['polarity'] if 'polarity' in f else 'P' if re.search(r'P.Channel',first) else 'N'
    f['polarity'] = polarity
    P,primary,lost = params(pdf,polarity,'ratings' in f,f.get('ohms',False))
    P.update({k:{'src':'ds',**v} for k,v in {**(old_ratings(*f['ratings']) if 'ratings' in f else {}),**f.get('params',{})}.items()})
    page = next((k for k in range(2,partgen_fet.page_count(pdf)+1) if 'MAXIMUM RATINGS' not in partgen_fet.text(pdf,k) and re.search(rf"CASE {f['case']}\b",partgen_fet.text(pdf,k)) and re.search('(?i)DOCUMENT NUMBER|CASE OUTLINE|FOOTPRINT|LAND PATTERN|PACKAGE DIMENSIONS',partgen_fet.text(pdf,k))),None)
    if page is None or not re.search(rf"CASE {f['case']}\b",first) and f['case'] not in f.get('unsaid',''):
        raise ValueError(f"case outline {f['case']} is not drawn, or not named on p. 1")
    case = CASES[f.get('drawing',f['case'])]
    drawn = re.search(r'\bISSUE\s+([A-Z]+)\b',partgen_fet.text(pdf,page))
    if case.get('issue') and (not drawn or drawn[1] not in case['issue'].split()):
        raise ValueError(f"case {f['case']} is issue {drawn and drawn[1]}, the one looked at is {case['issue']}")
    package = {k:v for k,v in case.items() if k in ('name','body_mm','lands_mm','note')}
    package.update(pins=case['pins'][f.get('pins',polarity)] if isinstance(next(iter(case['pins'].values())),dict) else case['pins'],src='ds',loc=f"p. {page} case outline {f['case']}{f' issue {drawn[1]}' if drawn else ''}: {case['loc']}. Pin functions from p. 1")
    date,rev = re.search(r'([A-Z][a-z]+,? \d{4})\s*[−–-]\s*Rev\.? ?(\w+)',first).groups()
    order = next(iter(re.finditer(r'\b((?!BRD)[A-Z0-9]+(?:-[A-Z0-9]+)?/D)\b',first)),None)
    kinds = orderables(pdf,name) if name.startswith(('NT','NV')) else []
    mpn = f.get('mpn') or next((k for k in kinds if k.endswith('T1G')),kinds[0] if kinds else name)
    stamp = lambda p:dict(retrieved=datetime.date.fromtimestamp(p.stat().st_mtime).isoformat(),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    sources = [dict(id='ds',kind='datasheet',url=f'https://www.onsemi.com/pdf/datasheet/{pdf.stem}-d.pdf',revision=f"{order[1] if order else name}, {date}, Rev. {rev}",**stamp(pdf))]
    have = lib.exists() and not f.get('no_model')
    if have:
        sources.append(dict(id='model',kind='model',url=f'https://www.onsemi.com/download/models/lib/{lib.name}',revision='onsemi PSpice library, as served',**stamp(lib)))
    volts = P['vds_max_V']['max']
    series = re.search(r'(?i)(SUPERFET|POWERTRENCH|SHIELDED GATE|HYPERFET|UniFET|Trench)',first)
    family = f"onsemi {volts:g} V {polarity}-channel MOSFETs"+(f" ({series[1].upper() if series[1].upper()!='TRENCH' else 'trench'})" if series else '')
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='onsemi',**{'class':'mosfet'},polarity=polarity,status='research record',summary='',family=family,sources=sources,package=package,
               params=P,curves={},models=[],gaps=[],notes=list(f.get('notes',[])))
    if len(kinds)>1:
        rec['variants'] = [dict(mpn=k,note='named in the ordering information of this sheet') for k in kinds]
    say,skip = printed(pdf,f,polarity)
    f = {**say,**f,'skip':skip}
    if f.get('gate_at','') is None:
        raise ValueError('gate charge: which of the printed drain voltages was read? declare gate_at')
    partgen_fet.add_curves(rec,pdf,f)
    if 'coss_tr_pF' in P and 'method' in P.get('qoss_nC',{}):        # the table's effective capacitances decide, as for the Infineon superjunction parts
        for key,c,how in (('qoss_nC','coss_tr_pF','Coss(tr) x VDS'),('eoss_nJ','coss_er_pF','Coss(er) x VDS^2 / 2')):
            if c not in P:
                continue
            v = re.search(r'VDS 0(?: V)? to ([\d.]+) V',P[c]['cond'])
            v = float(v[1])
            P.pop(key)
            P[key] = dict(typ=partgen_fet.sig(P[c]['typ']*(v/1e3 if key=='qoss_nC' else v*v/2e3),3),cond=f'VDS {v:g} V, VGS 0 V; not tabulated',method='computed',src='ds',loc=f"{how}, from {P[c]['loc']}")
            line = rec['curves']['capacitance_vs_vds']['points']
            x,y = zip(*([(0.,line[0][1])]*(line[0][0]>0)+[tuple(p) for p in line]))
            if x[-1]<.99*v:
                raise ValueError(f'{key}: the Coss curve ends at {x[-1]:g} V')
            t = partgen_fet.np.linspace(0,v,4001)
            z = partgen_fet.np.interp(t,x,y)*(1 if key=='qoss_nC' else t)
            got = partgen_fet.sig(float(sum((z[1:]+z[:-1])*partgen_fet.np.diff(t))/2)/1e3,3)
            off = got/P[key]['typ']-1
            says = f"{key} at {v:g} V: the table's {c} gives {P[key]['typ']:g}, the integral of the Coss curve (capacitance_vs_vds) {got:g} ({off:+.0%})"
            if abs(off)>.1:
                rec.setdefault('ambiguities',[]).append(dict(kind='figure',keys=[key,c,'capacitance_vs_vds'],says=says+'. The figure and the table disagree.',used=f"the table's value, for {key}; the curve is kept as drawn."))
            else:
                P[key]['note'] = says+'.'
    for key,why in (('qg_nC','No gate charge in the table.'),('qgs_nC','No gate charge in the table.'),('qgd_nC','No gate charge in the table.'),('rg_ohm','The sheet gives no gate resistance.'),
                    ('body_diode_vf_V','No body-diode voltage in the table.'),('qrr_nC','The sheet gives no reverse-recovery charge.'),('theta_jc_K_W','The sheet gives no junction-to-case value.'),
                    ('package.lands_mm','The case outline draws no land pattern.' if 'lands_mm' not in case else None),('stock','No distributor listing looked up.')):
        near = [k for k in P if key=='theta_jc_K_W' and re.match('theta_j[lfs]',k)]
        why = why and why+(f' It gives {near[0]} instead.' if near else '')
        if why and key not in P and key not in {g['key'] for g in rec['gaps']}:
            rec['gaps'].append(dict(key=key,reason=why))
    if have:
        rec['models'] = [dict(kind='spice',url=sources[-1]['url'],note=f'onsemi PSpice library {lib.name}. Not committed.')]
    else:
        rec['gaps'].append(dict(key='spice_model',reason=f.get('no_model') or 'onsemi serves no PSpice library under the name of the part.'))
    if polarity=='P':
        rec['notes'].append('P-channel: every VDS, VGS, ID, threshold and charge here is a magnitude (the sheet prints them negative); polarity carries the sign.')
    r = P['rds_on_mohm']
    ohm = f"{r['typ']:g} / {r['max']:g} mohm typ/max" if 'typ' in r and 'max' in r else f"{r.get('max',r.get('typ')):g} mohm {'max' if 'max' in r else 'typ'}"
    q = P.get('qg_nC')
    current = P.get('id_A') or P.get('id_package_A')
    rec['summary'] = f"{volts:g} V {polarity}-channel MOSFET in {package['name'].split(' (')[0]}; {ohm} at VGS {primary:g} V, "+(f"Qg {q.get('typ',q.get('max')):g} nC at {partgen_fet.cond_value(q,'VGS') or qg_volts(q):g} V, " if q else '')+f"VGS max {P['vgs_max_V']['max']:g} V, {current['max']:g} A continuous."
    return rec,lib if have else None,f,lost


def qg_volts(q):
    return float(re.search(r'VGS 0(?: V)? to ([\d.]+)',q['cond'])[1])


G = lambda case,names,**more:{n:dict(case=case,**more) for n in names.split()}
PARTS = {
 **G('488AA','NTMFS4C024N NTMFS4C05N NTMFS4C06N NTMFS4C08N NTMFS4C09N NTMFS4C10N NTMFS4C13N NTMFS4C302N NTMFS5C410NL NTMFS5C442NL NTMFS5C450NL NTMFS5C460NL NTMFS5C468NL NTMFS5C612NL NTMFS5C628NL NTMFS5C645NL NTMFS5C646NL NTMFS5C673NL NTMFS5C677NL NTMFS6B05N NTMFS6B14N NTMFS6H801N NTMFS6H824N NTMFS6H836N NTMFS6H848N'),
 **G('506EZ','NTMFS5C404NL NTMFS5C604NL NTMFS6B03N'),
 **G('483AF','NTMFS10N3D2C'),
 **G('511AB','NTTFS4C08N NTTFS4C10N NTTFS4C13N NTTFS5116PL NTTFS5820NL NTTFS5C454NL NTTFS5C466NL NTTFS5C670NL NTTFS5C673NL NTTFS5C680NL NTTFS6H850N NTTFS6H860N'),
 **G('483AE','FDMS6681Z FDMS7670 FDMS86101A FDMS86101 FDMS86181 FDMS86182 FDMS86183 FDMS86200 FDMS8622 FDMS86300 FDMS86500L FDMS86520L'),
 **G('483AG','FDMS86255 FDMS86350'),
 **G('511DR','FDMC4435BZ FDMC86116LZ FDMC8327L'),
 **G('511DH','FDMC510P FDMC6679AZ FDMC7680 FDMC86102L FDMC86102LZ FDMC86139P FDMC86320 FDMC86520L'),
 **G('483AK','FDMC7660'),
 **G('483AW','FDMC8010 FDMC86160 FDMC86184 FDMC86340'),
 **G('511CZ','FDMA410NZ FDMA86108LZ FDMA8878 FDMA905P FDMA910PZ'),
 **G('506DT','FDMA908PZ'),
 **G('517DV','FDME510PZT'),
 **G('506AP','NTLJS3113P'),
 **G('517BG','NTLUS3A18PZ NTLUS4C12N'),
 **G('751EB','FDS2582 FDS2672 FDS3580 FDS3672 FDS3692 FDS4141 FDS4465 FDS5680 FDS6675BZ FDS6681Z FDS86140 FDS86141 FDS86240 FDS86242 FDS86252 FDS8638 FDS8878 FDS8884 FDS8896 SI4435DY'),
 **G('419BL','FDC2512 FDC3612 FDC5612 FDC5614P FDC5661N FDC606P FDC637AN FDC640P FDC654P FDC655BN FDC658AP FDC86244'),
 **G('318G','NTGS4111P'),
 **G('318','FDV302P FDV304P NDS0605 NDS0610 NTR0202PL NTR4003N NTR4502P NTR5103N NTR5198NL'),
 **G('527AG','NDS332P NDS352AP NDS355AN'),
 **G('369AS','FDD4141 FDD4243 FDD5614P FDD6685'),
 **G('369C','NTD20N06 NTD24N06L NTD2955 NTD3055-094 NTD3055L104'),
 **G('369AA','NTD5865NL NTD6416AN'),
 **G('318H','FDT439N FDT458P NDT2955 NDT3055L'),
 **G('340AT','FCP099N65S3 FCP125N65S3 FCP190N65S3 NTP082N65S3F'),
 **G('418AJ','FCB070N65S3 NTB110N65S3HF'),
 **G('340CX','NTHL040N65S3HF'),
 **G('463','NTA4001N NTA4151P NTA4153N'),
 **G('631AA','NTK3134N NTK3139P'),
 **G('506CB','NTNS3164NZ'),
 **G('419B','FDG327N FDG328P NTJS3151P'),
}


_edge = 'The curve of the figure is drawn as a filled shape that was not read.'
_board = lambda big,small:((('',f'FR4 board, {big}'),('_min_pad',f'FR4 board, {small}')))
MORE = dict(
 NTD20N06=dict(ratings=(2,60.,20.,30.,(20.,10.,60.,'10 us'),(60.,1.88,1.36),(.17,'VDD 25 V, VGS 10 V, L 1.0 mH, IL 18.4 A, starting TJ 25 C'),(2.5,80.,110.),(('_min_pad','FR4 board, minimum recommended pad size'),('','FR4 board, 0.5 in2 drain pad'))),
               notes=['The two board notes of the ratings table look exchanged (the smaller pad has the lower thermal resistance); given as printed.']),
 NTD24N06L=dict(ratings=(1,60.,15.,20.,(24.,10.,72.,'10 us'),(62.5,1.88,1.36),(.162,'VDD 50 V, VGS 5.0 V, L 1.0 mH, IL 18 A, starting TJ 25 C'),(2.4,80.,110.),_board('0.5 in2 pad','minimum recommended pad size'))),
 **{'NTD3055-094':dict(ratings=(2,60.,20.,30.,(12.,10.,45.,'10 us'),(48.,2.1,1.5),(.061,'VDD 25 V, VGS 10 V, L 1.0 mH, IL 11 A, starting TJ 25 C'),(3.13,71.4,100.),_board('0.5 in2 pad','minimum recommended pad size')))},
 NTD3055L104=dict(ratings=(1,60.,15.,20.,(12.,10.,45.,'10 us'),(48.,2.1,1.5),(.061,'VDD 25 V, VGS 5.0 V, L 1.0 mH, IL 11 A, starting TJ 25 C'),(3.13,71.4,100.),_board('1 in pad, Cu area 1.127 in2','minimum recommended pad size, Cu area 0.412 in2'))),
 NTD2955=dict(ratings=(1,60.,20.,25.,(12.,None,18.,'10 ms'),(55.,),(.216,'VDD 25 V, VGS 10 V, L 3.0 mH, IL 12 A, RG 25 ohm, starting TJ 25 C'),(2.73,71.4,100.),_board('1 in pad, Cu area 1.127 in2','minimum recommended pad size, Cu area 0.412 in2')),skip=dict(rds_t=_edge)),
 NTR0202PL=dict(params=dict(bvdss_V=dict(min=20.,cond='VGS 0 V, ID 10 uA',loc='p. 2 electrical characteristics'),qg_nC=dict(typ=2.18,cond='VDS 15 V, ID 200 mA, VGS 10 V',loc='p. 2 electrical characteristics'),idm_A=dict(max=1.,cond='pulsed, tp <= 10 us',loc='p. 1 ratings'))),
 NTK3134N=dict(rds_t_mohm=True,temp='1.5/0.2 1.8/0.71 2.5/0.71 4.5/1'),NTK3139P=dict(rds_t_mohm=True,temp='1.5/0.1 1.8/0.1 2.5/0.55 4.5/0.63'),
 NTNS3164NZ=dict(temp='4.5/0.2 1.8/0.05'),NTR5103N=dict(temp_drive='VGS 4.5 V, ID 0.2 A, the upper of the two printed curves'),
 FDMC86116LZ=dict(rds_t_at_25=1.08),FDS2582=dict(skip=dict(rds_t=_edge,cap=_edge.replace('curve of the figure is','curves of the figure are').replace('a filled shape that was','filled shapes that were'))),FDS8878=dict(skip=dict(rds_t=_edge)),FDS8896=dict(skip=dict(rds_t=_edge,cap=_edge.replace('curve of the figure is','curves of the figure are').replace('a filled shape that was','filled shapes that were'))),
 FDMC7660=dict(cap_scale=1000),FDMC86160=dict(gate_at='VDS 50 V, ID 9 A; the middle of 3 printed drain voltages'),
 FCP125N65S3=dict(skip=dict(cap='The Ciss curve of the figure is cut where Coss crosses it; not used.')),
 FDMC86184=dict(skip=dict(cap='Ciss and Coss run on one line below 3 V in the figure and were not told apart; not used.')),
 FDS8884=dict(skip=dict(cap='The capacitance figure could not be read as three curves.')),
 FDC5614P=dict(pieces=dict(diode=.9)),
 FDT458P=dict(pieces=dict(diode=1.2),skip=dict(gate='The curve reads 4.1 nC at 10 V where the table says 2.5 nC at VGS -10 V; not used.')),
 FDV302P=dict(vgs_scale=1000),FDV304P=dict(gate_at='VDS 10 V, ID 0.25 A (the figure prints the unit V); the middle of 3 printed drain voltages'),
 FDD5614P=dict(gate_at='VDS 20 V as labelled, ID 4.5 A; the curve with the most charge of 3; the labels (40, 30, 20 V from left to right) look exchanged'),
 NTMFS5C646NL=dict(cap_limit=.5),NTMFS5C645NL=dict(skip=dict(cap='The curves read Coss 514 pF and Crss 6 pF at 50 V, where the table says 900 pF and 17 pF at VDS 50 V; not used.')),
 FDMC86520L=dict(polarity='N'),NDS0610=dict(ohms=True),
)
for _n,_more in MORE.items():
    PARTS[_n].update(_more)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a.add_argument('--spice',action='store_true')
    a.add_argument('--rows',action='store_true',help='print the parameters read and stop')
    a = a.parse_args(argv)
    bad = 0
    for name in PARTS if 'all' in a.part else a.part:
        try:
            if a.rows:
                pdf = a.cache/'onsemi'/f"{PARTS[name].get('file',name.lower())}.pdf"
                P,_,lost = params(pdf,PARTS[name].get('polarity') or ('P' if re.search('P.Channel',partgen_fet.text(pdf,1)) else 'N'),'ratings' in PARTS[name],PARTS[name].get('ohms',False))
                for k,v in P.items():
                    print('  ',k,{x:v[x] for x in ('min','typ','max') if x in v},'|',v['cond'],'|',v['loc'])
                print(name,'rows not taken:',*lost,sep='\n     ')
                continue
            rec,lib,f,lost = record(name,a.cache)
            path = a.out/partlib.filename(rec['mpn'])
            problems = partlib.check(modelcheck.state(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError,AttributeError) as e:
            bad += 1
            print(f'{name}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(path,rec)
        print('table rows not taken:',*lost,sep='\n     ')
        for k,c in rec['curves'].items():
            print('   ',k,len(c['points']),c.get('note',''))
        print(rec['mpn'],rec['summary'],'| gaps',[g['key'] for g in rec['gaps']])
        if a.spice and lib:
            text = lib.read_text(errors='replace')
            m = re.search(rf"^\.SUBCKT\s+({f['subckt']})\s+(.*)" if 'subckt' in f else r'^\.SUBCKT\s+(\S+)\s+(.*)',text,re.M|re.I)
            spicefet.store(path,lib,m[1],f['order'] if 'order' in f else order_of(m[2],text))
    return 1 if bad else 0


def order_of(nodes,text):
    """The pin letters of a .subckt line, from names in the line, from the comment beside it, or `2 1 3` being drain, gate, source in every former Fairchild model."""
    n = nodes.split()
    if n[:3]==['2','1','3']:
        return 'DGS'
    if all(re.match('(?i)[dgs]',x) for x in n[:3]):
        return ''.join(x[0].upper() for x in n[:3])
    said = {**{a:b for a,b in re.findall(r'(?i)^\*\s*Node (\d+)\s*->\s*(\w)',text,re.M)},**{a:b for a,b in re.findall(r'(?i)\b(\d+)=(DRAIN|GATE|SOURCE|VTEMP)\b',text)}}
    if all(x in said for x in n):
        return ''.join('T' if said[x].upper()=='VTEMP' else said[x][0].upper() for x in n)
    raise ValueError(f'subcircuit nodes {nodes!r}: declare their order')


if __name__=='__main__':
    sys.exit(main())
