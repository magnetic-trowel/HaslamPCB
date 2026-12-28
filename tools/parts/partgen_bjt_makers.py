# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for bipolar transistors of many makers, from their data sheets.

    python partgen_bjt_makers.py CACHE_DIR MPN|FILE|all [...] [--show]

CACHE_DIR holds the sheets under the maker's folder or lcsc/, each with its address in a `.url` file. Sheets are declared in
bjt_sheets.py; the record is built by partgen_bjt.record. A type number that several makers print on their parts carries the
maker in brackets, `MMBT3904 (Panjit)`, so that each has its own record.

A table is written as short lines, `letter page items`, currents in mA, voltages in V, values as min/typ/max with the
places of the columns that are empty left empty (`//.2` is a maximum); a number alone is refused, except a rating, which is a maximum by its letter:

    L 1 ceo 40 cbo 60 ebo 6 ic 200 icm 800      ratings (also ces, ib)
    T 1 pd //.225 ja //556 tj -55 150 | FR-5    power at TA 25 C, junction to ambient; the text after the bar is their condition.
                                                pc or pw: power at TC 25 C (pd_case_W); pa: the same as pd. jc, js
    H 2 V1 .1:40// 10*:100//300 500@2:40//      hFE: IC:value at VCE 1 V, @ another VCE, * (else the first) is hfe_ratio
    S 2 10,1://.2 50,5://.3                     VCE(sat): IC,IB:value; the first (or *) is vce_sat_V
    B 2 10,1:.65//.85                           VBE(sat), likewise
    O 2 V5 2:.58/.66/.7                         VBE(on): IC:value
    F 2 10,20,100:300//                         fT: IC,VCE,MHz:value
    C 2 ob 5://4 ib .5://8                      capacitances: reverse voltage:value, 1 MHz (another: ob 5,0.1://4)
    I 2 cbo 60://50 ebo 5://100 ces 40://100    leakage in nA at 25 C: voltage:value
    W 2 max 35 35 200 50 | turn-on | turn-off   delay, rise, storage, fall in ns (- for one not given) and the two conditions
    key|page|min/typ/max|factor|condition       any other row, as in partgen_fet.declared; the factor inv is for a ratio printed the other way round

`p` after a current marks a row the sheet tests with pulses. Every number of a row, its test conditions included, must be printed within NEAR lines of
the page named, in V or mV, A, mA or uA; signs are dropped. --show prints the lines each row was found on and marks WIDE what
is spread over more than two: read those against the page, the check cannot tell a wrong row. The limit a value is given as is
compared with the heading of its column (check_columns.py); a contradiction fails the record unless COLUMNS of bjt_sheets.py explains it.
"""
import argparse
import functools
import json
import re
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
import check_columns
import partgen_bjt
from partgen_fet import text as plain

NEAR = 5
NUMBER = re.compile(r'(?<![\w.])[-+±]?(\d+(?:\.\d+)?|\.\d+)|(?<=[A-Za-z=])[-+±]?(\d+(?:\.\d+)?|\.\d+)')


def text(pdf,page):
    """The page's text. Some sheets (Micro Commercial's) carry a font whose characters come out 29 places too low; the word "Collector" shows it."""
    out = plain(pdf,page)
    if '&ROOHFWRU' in out:
        out = ''.join(chr(ord(c)+29) if ord(c)<0x63 and c not in ' \n\t' else c for c in out)
    return out


def squeeze(page):
    """The page's text with the single spaces taken out of letter-spaced lines (`V C E = 1 . 0 V`)."""
    out = []
    for l in page.split('\n'):
        w = l.split()
        if len(w)>5 and sum(len(x)<=2 for x in w)>.6*len(w):
            l = re.sub(r'(?<=\S) (?=\S)','',l)
        out.append(re.sub(r'(?<=\d) (?=\.\d)|(?<=\d\.) (?=\d)','',l))
    return '\n'.join(out)


def printed(line):
    return [float(a or b) for a,b in NUMBER.findall(line.replace(',',' ').replace('−','-').replace('–','-'))]


# what the row of a key is called in the sheets, tested on the text without spaces
LABEL = {k:re.compile(v,re.I) for k,v in dict(vceo='V(?:\\(BR\\))?CEO|VCC|OutputVoltage|Collector.?-?.?Emitter.?Voltage',vces='VCES',vcbo='V(?:\\(BR\\))?CBO|Collector.?-?.?Base.?Voltage',vebo='V(?:\\(BR\\))?EBO|Emitter.?-?.?Base.?Voltage',ic='IC|CollectorCurrent',icm='ICM|ICP|Peak|puls',ib='IB|BaseCurrent',
    pd='P[DCT]|PTOT|Dissipation',tj='TJ|Junction',theta='R.{0,2}T?H?.?J|Therm|θJ',hfe='HFE|GI|Gain',vce_sat='CE\\(?SAT|VO\\(ON|Saturation',vbe_sat='BE\\(?SAT|Saturation',vbe_on='VBE|Base.?-?.?Emitter',ft='F.?T|Transition|Bandwidth',
    cob='CO[BE]|CCB|C.?C|Capacitance',cib='CI[BE]|CE|Capacitance',icbo='ICBO|Cut.?-?off|Leakage',iebo='IEBO|Cut.?-?off|Leakage',ices='ICES|Cut.?-?off',iceo='ICEO|IO\\(OFF|Cut.?-?off',icex='ICEX|ICEV|Cut.?-?off',
    delay='TD|delay',rise='TR|rise',storage='TS|storage',fall='TF|fall').items()}


def place(page,values,conditions,key=''):
    """(lines spanned, text) of the shortest stretch of the page that prints all the values and conditions and has the row's name
    on it or within 5 lines, the nearest first; None if there is none within NEAR lines."""
    lines = [l for l in page.split('\n') if l.strip()]
    nums = [printed(l)+printed(re.sub(r'(?<=\S) (?=\S)','',l))+printed(re.sub(r'(?<=\d),(?=\d{3}(?!\d))','',l)) for l in lines]       # also as one number: `1 80` and `1,200`
    label = LABEL.get(max((k for k in LABEL if key.startswith(k+'_')),key=len,default=''))
    named = [i for i,l in enumerate(lines) if label.search(re.sub(r'\s','',l))] if label else None
    close = lambda a,b:abs(a-b)<=1e-6*max(abs(a),abs(b))
    def has(n,v,scales):
        return any(close(x,abs(v)*s) for x in n for s in scales)
    hits = []
    for n in range(1,NEAR+1):
        for i in range(len(lines)-n+1):
            some = [x for q in nums[i:i+n] for x in q]
            if all(has(some,v,(1,1e3,1e-3)) for v in [*values,*conditions]):
                off = 0 if named is None else min((max(i-j,j-i-n+1,0) for j in named),default=99)
                if off<=5:
                    hits.append((3*n+off,n,i))
        if hits:
            break
    if hits:
        _,n,i = min(hits)
        return n,'\n'.join(lines[i:i+n])


def amount(ma):
    """A current in mA as the records write it, and its name in a key."""
    ma = float(ma)
    if ma>=1000:
        return f'{ma/1000:g} A',f'{ma/1000:g}A'.replace('.','p') if ma%1000==0 else '{}A{}'.format(*f'{ma/1000:g}'.split('.'))
    if ma>=1:
        return f'{ma:g} mA',f'{ma:g}mA' if ma==int(ma) else '{}mA{}'.format(*f'{ma:g}'.split('.'))
    return (f'{ma*1000:g} uA',f'{ma*1000:g}uA') if ma<.1 else (f'{ma:g} mA','0A{}m'.format(f'{ma:g}'.split('.')[1]))


def values(v):
    """'min/typ/max', any of them empty: a number alone does not say its column and is refused."""
    t = v.split('/')
    if len(t)!=3 or not any(t):
        raise ValueError(f'{v}: the column is not named, write min/typ/max')
    return {n:float(x) for n,x in zip(('min','typ','max'),t) if x}


def items(line):
    """[(what is before the colon, pulsed, main, value)] of a line's items."""
    out = []
    for w in line.split():
        a,v = w.split(':')
        out.append((a.replace('*','').replace('p',''),'p' in a,'*' in a,v))
    return out


def rows(pdf,table,show=False):
    """{key: param} of a sheet's table lines."""
    out = {}
    def put(key,page,v,cond,test=(),scale=1.):
        hit = place(squeeze(text(pdf,int(page))),list(v.values()),[abs(float(x)) for x in test],key)
        if hit is None:
            raise ValueError(f'{key}: {v} at {test} is not printed together on p. {page}')
        if key in out:
            raise ValueError(f'{key} twice')
        out[key] = dict({n:partgen_bjt.sig(x*scale,6) for n,x in v.items()},cond=cond,src='ds',loc=f'p. {page}')
        if show:
            print(f'{key:22}{str(v):46}{cond[:44]:46}{"WIDE " if hit[0]>2 else ""}<',re.sub(r'\s+',' ',hit[1])[:210])
    for line in filter(None,(l.strip() for l in table.splitlines())):
        if '|' in line and line[1]!=' ':
            key,page,v,scale,cond = line.split('|')
            put(key,page,values(v),cond,(),1. if scale=='inv' else float(scale))
            if scale=='inv':
                q = out[key]
                out[key] = {**{n:partgen_bjt.sig(1/q[m],4) for n,m in (('min','max'),('typ','typ'),('max','min')) if m in q},**{k:x for k,x in q.items() if k not in ('min','typ','max')}}
            continue
        kind,page,rest = line.split(None,2)
        rest,*said = [x.strip() for x in rest.split('|')]
        if kind=='L':
            w = rest.split()
            for name,v in zip(w[::2],w[1::2]):
                key,cond,k = dict(ceo=('vceo_max_V','collector to emitter, base open',1.),cbo=('vcbo_max_V','collector to base',1.),ces=('vces_max_V','collector to emitter, base shorted',1.),
                    ebo=('vebo_max_V','emitter to base',1.),ic=('ic_max_A','continuous',1e-3),icm=('icm_A','peak',1e-3),ib=('ib_max_A','base current',1e-3))[name]
                put(key,page,{'max':float(v)},cond+(', '+said[0] if said and name=='icm' else ''),(),k)
        elif kind=='T':
            w,board = rest.split(),said[0] if said else ''
            add = ', '+board if board else ''
            while w:
                name = w.pop(0)
                if name=='tj':
                    lo,hi = w.pop(0),w.pop(0)
                    put('tj_max_C',page,{**({} if lo=='-' else {'min':float(lo)}),'max':float(hi)},'junction' if lo=='-' else 'junction and storage')
                    continue
                key,cond = dict(pd=('pd_W','TA 25 C'+add),pc=('pd_case_W','TC 25 C'),pw=('pd_case_W','TC 25 C'),pa=('pd_W','TA 25 C'+add),ja=('theta_ja_K_W','junction to ambient'+add),
                    jc=('theta_jc_K_W','junction to case'),js=('theta_js_K_W','junction to solder point'))[name]
                put(key,page,values(w.pop(0)),cond)
        elif kind in 'HO':
            vce,seen = None,set()
            if rest[0]=='V':
                first,rest = rest.split(None,1)
                vce = first[1:]
            its = items(rest)
            for a,pulsed,main,v in its:
                ic,at = (a.split('@')+[vce])[:2]
                said_i,name = amount(ic)
                cond = f'IC {said_i}, VCE {float(at):g} V'+', pulsed'*pulsed
                base,unit = ('hfe','ratio') if kind=='H' else ('vbe_on','V')
                main = main or not any(i[2] for i in its) and a==its[0][0]
                key = f'{base}_{unit}' if main else f'{base}_{name}_{unit}'
                if not main and '@' in a and any(x[0].split('@')[0]==ic for x in its if x[0]!=a):
                    key = f'{base}_{name}_{float(at):g}V_{unit}'.replace('.','p')
                put(key,page,values(v),cond,(ic,at))
        elif kind in 'SB':
            its = items(rest)
            base = 'vce_sat' if kind=='S' else 'vbe_sat'
            for a,pulsed,main,v in its:
                ic,ib = a.split(',')
                said_i,name = amount(ic)
                main = main or not any(i[2] for i in its) and a==its[0][0]
                key = f'{base}_V' if main else f'{base}_{name}_V'
                if key in out:
                    key = f'{base}_{name}_beta{float(ic)/float(ib):.0f}_V'
                put(key,page,values(v),f'IC {said_i}, IB {float(ib):g} mA'+', pulsed'*pulsed,(ic,ib))
        elif kind=='F':
            (a,_,_,v), = items(rest)
            ic,vce,f = a.split(',')
            put('ft_MHz',page,values(v),f'IC {amount(ic)[0]}, VCE {float(vce):g} V, f {f} MHz',(ic,vce,f))
        elif kind=='C':
            w = rest.split()
            for name,item in zip(w[::2],w[1::2]):
                v,c = item.split(':')
                volts,f = (v.split(',')+['1'])[:2]
                put(f'c{name}_pF',page,values(c),f'{dict(ob="VCB",ib="VEB")[name]} {float(volts):g} V, {dict(ob="IE",ib="IC")[name]} 0, {f} MHz',(volts,))
        elif kind=='I':
            w = rest.split()
            for name,item in zip(w[::2],w[1::2]):
                volts,c = item.split(':')
                put(f'i{name}_nA',page,values(c),f'{dict(cbo="VCB",ebo="VEB",ces="VCE",ceo="VCE")[name]} {float(volts):g} V'+dict(ces=', base shorted',ceo=', base open').get(name,'')+', 25 C',(volts,))
        elif kind=='W':
            slot,*t = rest.split()
            for name,v,cond in zip(('delay','rise','storage','fall'),t,(said[0],said[0],said[-1],said[-1])):
                if v!='-':
                    put(f'{name}_time_ns',page,{slot:float(v)},cond)
        else:
            raise ValueError(line)
    return out


def G(what,page,place,at_v,temps,at=None,ends=None,**k):
    """A figure for partgen_bjt.fig: temps name its curves from top to bottom at the abscissa `at`, `.` for 25 C, `x` for one left out."""
    base = dict(hfe='hfe_vs_ic',norm='hfe_normalized_vs_ic',vces='vce_sat_vs_ic',vbes='vbe_sat_vs_ic',vbeon='vbe_on_vs_ic',ft='ft_vs_ic',vion='vi_on_vs_ic').get(what)
    names = temps.split() if '_vs_' in temps else [None if t=='x' else base+('' if t=='.' else '_'+t.replace('-','m')+'C') for t in temps.split()] if base else temps.split() or None
    cond = at_v if isinstance(at_v,str) else f'IC/IB {at_v:g}' if what in ('vces','vbes') else f'VCE {at_v:g} V'
    return dict(partgen_bjt.fig(what,page,place,cond,at,ends,names,**{'crossing':True,**k}),floor=True)


def disagreement(p):
    """A note if the power rating and the thermal resistance of a sheet do not give the junction limit from 25 C, else []."""
    v = lambda k:p[k].get('max',p[k].get('typ'))
    rise = {(k,t):v(k)*v(t) for k,t in dict(pd_W='theta_ja_K_W',pd_case_W='theta_jc_K_W',pd_package_W='theta_ja_K_W').items() if k in p and t in p}
    limit = p.get('tj_max_C',p.get('tj_abs_max_C'))
    room = limit['max']-25 if limit else 125
    if not rise or min(abs(r/room-1) for r in rise.values())<.25:
        return []
    return [f"pd_W and theta: {k} times {t} is {r:.0f} K where the sheet's junction limit leaves {room:g} K above 25 C; both figures are as printed." for (k,t),r in list(rise.items())[:1]]


def short(curves):
    """A note for each temperature whose curve covers less current than those of the same figure: it ends below 0.6 of their end or starts above 2.5 times their start."""
    same,out = {},[]
    for n,c in curves.items():
        same.setdefault(re.sub(r'_m?\d+C$','',n),{})[n] = c['points'][0][0],c['points'][-1][0]
    for q in same.values():
        lo,hi = min(a for a,_ in q.values()),max(b for _,b in q.values())
        out += [f'{n}: read from {a:.3g} to {b:.3g} A, the other temperatures of the figure from {lo:.3g} to {hi:.3g} A; no further piece of its line could be told apart in the drawing.' for n,(a,b) in q.items() if b<.6*hi or lo>0 and a>2.5*lo]
    return out


NO_TAB = 'TO-92','TO-18','TO-39','TO-72','SOT-23'          # cases without a pad or tab the heat leaves through
AMBIENT = re.compile(r'(operating\s*)?(free.air|ambient)\s*(operating\s*)?temperature',re.I)


def operating(page,limit):
    """Whether the sheet calls the row of the junction limit an operating one (also its line before or after), not only a rating."""
    lines = [AMBIENT.sub('',l) for l in page.split('\n') if l.strip()]
    for i,l in enumerate(lines):
        if limit in printed(l) and LABEL['tj'].search(re.sub(r'\s','','\n'.join(lines[max(i-1,0):i+2]))) and re.search('operat',re.sub(r'\s','','\n'.join(lines[max(i-1,0):i+2])),re.I):
            return True
    return False


def one_meaning(rec,page_text):
    """The names all part classes share: tj_max_C is an operating limit and tj_abs_max_C an absolute one, a junction-to-case value of a
    case without a tab says that the sheet does not name the face, and body_mm is longer side, shorter side, height. Those of the class:
    pd_W is the rating at 25 C ambient, pd_case_W that at a case temperature and pd_solder_W that at the soldering point; r2_kohm
    follows from R1 and the ratio where the sheet prints only these."""
    face = lambda k,q:k if k!='pd_W' else 'pd_case_W' if re.match(r'TC|printed "at TC',q['cond']) else 'pd_solder_W' if re.match(r'(printed as )?TS',q['cond'],re.I) else k
    rec['params'] = p = {face(k,q):q for k,q in rec['params'].items()}
    if 'pd_W' not in p and (at := [k for k in ('pd_case_W','pd_solder_W') if k in p]):
        rec['gaps'] = [g for g in rec['gaps'] if g['key']!='pd_W']+[dict(key='pd_W',reason=f'The sheet rates the power at the {"case" if at[0]=="pd_case_W" else "soldering point"} only ({at[0]}), not at an ambient temperature.')]
    if 'r2_kohm' not in p and 'typ' in p.get('r1_r2_ratio',{}) and 'typ' in p.get('r1_kohm',{}):
        r1,q = p['r1_kohm']['typ'],p['r1_r2_ratio']['typ']
        p['r2_kohm'] = dict(typ=partgen_bjt.sig(r1/q,3),cond=f'built in, from the base to the emitter; calculated from the typical values: R1 / (R1/R2) = {r1:g} / {q:g}',src='ds',loc=p['r1_r2_ratio']['loc'],method='computed')
        rec['gaps'] = [g for g in rec['gaps'] if g['key']!='r2_kohm']
    if 'tj_max_C' in p and not operating(page_text(int(re.search(r'p\. (\d+)',p['tj_max_C']['loc'])[1])),p['tj_max_C']['max']):
        rec['params'] = p = {'tj_abs_max_C' if k=='tj_max_C' else k:v for k,v in p.items()}
        rec['gaps'].append(dict(key='tj_max_C',reason='The sheet prints the junction limit as a rating only, not as an operating limit (tj_abs_max_C).'))
    name = rec['package']['name']
    if 'theta_jc_K_W' in p and name.split(' ')[0].startswith(NO_TAB):
        p['theta_jc_K_W']['cond'] += '; face not stated'
    b = rec['package'].get('body_mm')
    if b and b[0]<b[1]:
        rec['package']['body_mm'] = [b[1],b[0],b[2]]
    return rec


@functools.lru_cache(None)
def words(pdf,page):
    return check_columns.words(pdf,page)


def columns(rec,pdf,explained):
    """What check_columns.py finds against the sheet's column headings, but for the keys the declaration explains."""
    hits,_ = check_columns.check(rec,{'ds':lambda page:words(pdf,page)})
    return [f'{k} stands under {" and ".join(sorted({c for w in where.values() for c in w}))}, not {"/".join(n for n in check_columns.LIMITS if n in q)}, p. {page}: {row[:90]}' for k,q,where,page,row in hits if k not in explained]


def main(argv=None):
    from bjt_sheets import SHEETS
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+')
    a.add_argument('--out',type=Path,default=partlib.ROOT/'bjt')
    a.add_argument('--show',action='store_true')
    a = a.parse_args(argv)
    parts = {}
    for s in SHEETS:
        read = lambda pdf,table:rows(pdf,table,a.show)
        for mpn,col in s['parts'].items():
            if mpn in parts:
                raise ValueError(mpn+' twice')
            parts[mpn] = ({**s,'read':read,**{k:col[k] for k in ('package','figs','gaps','notes') if k in col}},col)
    bad = 0
    for mpn,(s,col) in parts.items():
        if not {'all',mpn,s['file']}&set(a.part):
            continue
        try:
            rec = json.loads(json.dumps(partgen_bjt.record(mpn,a.cache,parts)))
            rec = one_meaning(rec,lambda page:text(a.cache/(s['file']+'.pdf'),page))
            rec['notes'] += disagreement(rec['params'])+short(rec['curves'])
            problems = columns(rec,a.cache/(s['file']+'.pdf'),s.get('columns',{}))+partlib.check(partlib.annotate(rec),a.out/partlib.filename(mpn))+[f'missing {k}' for k in partlib.missing(rec)]
        except (ValueError,KeyError,StopIteration) as e:
            problems = [f'{type(e).__name__} {e}']
        if problems:
            print(f'FAILED {mpn}: {problems}')
            bad += 1
            continue
        partlib.write(a.out/partlib.filename(mpn),rec)
        print(rec['summary'],'| curves',' '.join(rec['curves']))
        for n in rec.get('notes',[]):
            print('   -',n)
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
