# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Infineon OptiMOS, CoolMOS and StrongIRFET MOSFETs from the maker's sheet.

    python partgen_optimos.py CACHE_DIR PART [PART ...|all] [--rows] [--out records/mosfet]

CACHE_DIR holds `infineon/<file>.pdf`. These sheets share one table (Symbol, Min., Typ., Max., Unit,
Note / Test Condition) and one page of diagrams: `table` reads every row of it, --rows prints them for
comparison with the page. Grid lines of the diagrams are drawn as images and curves as single strokes;
`figures` calibrates on the grid lines and joins the strokes, in the form partgen_fet.add_curves takes.
Per part only the package (looked at by eye) and the facts the text layer garbles are declared.
"""
import argparse
import datetime
import functools
import hashlib
import math
import re
import subprocess
import sys
from pathlib import Path

import figvec
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
import partgen_fet as fet

VALUE = r'(?:-|[-+±]?\d+(?:\.\d+)?)'
UNIT = r'(V/ns|A/µs|V|A|mΩ|Ω|nC|µC|pF|nF|ns|mJ|µJ|J|nA|µA|mA|S|W|K/W|°C/W|°C|kV|Ncm|-)(?=\s|$)'
SKIP = ('Tstg','dv/dt','diF/dt','dvDS/dt','VISO','Tsold','dvDS/dt','dVDS/dt','ESD')


@functools.lru_cache(None)
def pages(pdf):
    out = subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    out = re.sub('[−–\u2011]','-',out.replace('\x02',' ').replace('\xa0',' ').replace('\u03bc','µ').replace('\u2126','Ω'))
    return [None]+out.split('\f')[:-1]


def text(pdf,page):
    return pages(pdf)[page]


def table(pdf,where):
    """Rows (page, table title, symbol, min, typ, max, unit, condition) as printed.

    A symbol and unit shared by several rows stand at the middle of those rows, a condition may run over several
    lines; values, units and conditions are told by the column they start in."""
    known = '|'.join(re.sub(r'(\\[()]|,)',r'\\s?\1\\s?',re.escape(k)) for k in sorted([*SYMBOL,*SKIP],key=len,reverse=True))
    out = []
    for page in where:
        lines = text(pdf,page).splitlines()
        starts = [k for k,l in enumerate(lines) if re.match(r'\s*Table\s+\d+\s',l)]
        for a,b in zip(starts,starts[1:]+[len(lines)]):
            head = next((k for k in range(a,min(b,a+8)) if 'Symbol' in lines[k]),None)
            if head is None:
                continue
            title = re.sub(r'\s*\d\s*\)$','',re.sub(r'\s+',' ',lines[a]).strip())
            low = next((k for k in range(head-1,head+3) if 'Min.' in lines[k] and 'Max.' in lines[k]),None)
            if low is None:
                continue
            sym,unit,note = (lines[head].index(w) for w in ('Symbol','Unit','Note'))
            centre = [lines[low].index(w)+1.5 for w in ('Min.','Typ.','Max.')]
            first = lines[low].index('Min.')-1
            rows,symbols,more = [],[],[]
            end = next((k for k in range(low+1,b) if re.match(r'\s*\d\)(\s|$)|\s*Final Data|Datasheet|\s*\d\s+[A-Z][a-z]',lines[k])),b)
            for k in range(low+1,end):
                l = lines[k]
                if not l.strip():
                    continue
                s = re.search(rf'(?<!\S)({known})(?:\s+{VALUE})?\s*$',l[:first]) or re.match(r'\s*(-)\s*$',l[sym-1:first])
                begin = s.end(1) if s and s[1]!='-' else first-4 if not s else first
                if s:
                    symbols.append((k,re.sub(r'\s','',s[1])))
                cells = [(m.start()+len(m[0])/2-.5,m[0],m.end()) for m in re.finditer(r'\S+',l) if m.start()>=begin and m.end()<=unit+1 and not (m[0]=='-' and m.start()>=unit-1) and re.fullmatch(VALUE+r'|n\.a\.|\d[A-D]',m[0])]
                last = cells[-1][2] if cells else unit-2
                rest = l[last:] if cells else l[unit-2:]
                u = re.match(r'\s*'+UNIT,rest) if not cells or rest[:1] in (' ','') else None
                if u and len(l)-len(rest)+u.start(1)>=note-2 and not re.match(r'\s{2,}|\s-?$|$',rest[u.end(1):]):
                    u = None
                told = (rest[u.end(1):] if u else rest).strip()
                v = ['-']*3
                for x,t,_ in cells:
                    j = min(range(3),key=lambda j:abs(centre[j]-x)) if len(cells)<3 else cells.index((x,t,_))
                    v[j] = '-' if not re.fullmatch(VALUE,t) else t
                if len(cells)==3 or any(t!='-' for t in v):
                    rows.append(dict(line=k,v=v,unit=u[1] if u else '',cond=[(k,told)] if told else []))
                else:
                    more.append((k,u[1] if u else '',told))
            loose = [(k,t) for k,_,t in more if t]    # conditions printed above, below or on both sides of their row
            own = {q['line'] for q in rows if q['cond']}
            for g,(p,q) in enumerate(zip([None]+rows,rows+[None])):
                gap = [(k,t) for k,t in loose if (p is None or k>p['line']) and (q is None or k<q['line'])]
                if p is None or q is None:
                    split = 0 if p is None else len(gap)
                elif (p['line'] in own)!=(q['line'] in own):
                    split = 0 if p['line'] in own else len(gap)
                elif len(gap)==1 and p['line'] not in own:
                    before = [k for k,_ in loose if k<p['line'] and (g<2 or k>rows[g-2]['line'])]
                    split = 0 if before else 1
                else:
                    split = sum(k-p['line']<=q['line']-k for k,_ in gap)
                for n,c in enumerate(gap):
                    (p if n<split else q)['cond'].append(c)
            i = 0
            for j,(line,s) in enumerate(symbols):
                left = len(symbols)-j-1
                if i>=len(rows):
                    raise ValueError(f'p. {page} {title}: no row for {s}')
                n = len(rows)-i if not left else min(range(1,len(rows)-i-left+1),key=lambda n:(round(abs((rows[i]['line']+rows[i+n-1]['line'])/2-line),2),n))
                mine = rows[i:i+n]
                shared = next((q['unit'] for q in mine if q['unit']),'') or next((u for k,u,_ in more if u and mine[0]['line']<=k<=mine[-1]['line']),'')
                for q in mine:
                    cond = re.sub(r'\s+',' ',' '.join(t for _,t in sorted(q['cond'])))
                    out.append((page,title,s,*q['v'],q['unit'] or shared,cond or '-'))
                i += n
            if i!=len(rows):
                raise ValueError(f'p. {page} {title}: {len(rows)-i} rows left')
    return out


def figures(pdf,page):
    """The page's diagrams with calibrated axes, curves joined from their strokes where the ends meet."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    size = {m[1]:(float(m[2]),float(m[3])) for m in re.finditer(r'<image id="([^"]+)" width="(\d+)" height="(\d+)"',svg)}
    H,V = [],[]
    for m in re.finditer(r'<use xlink:href="#([^"]+)" transform="matrix\(([^)]*)\)"',svg):
        if m[1] not in size:
            continue
        a,_,_,d,e,f = (float(v) for v in re.split(r'[ ,]+',m[2]))
        w,h = a*size[m[1]][0],d*size[m[1]][1]
        x0,x1,y0,y1 = min(e,e+w),max(e,e+w),min(f,f+h),max(f,f+h)
        if x1-x0>100 and y1-y0<1.5:
            H.append((x0,x1,(y0+y1)/2))
        if y1-y0>100 and x1-x0<1.5:
            V.append((y0,y1,(x0+x1)/2))
    drawn = not V                                      # sheets of 2024 and later draw the grid as grey strokes and dash their curves
    if drawn:
        svg = re.sub(r'<path\b(?=[^>]*stroke-dasharray:\s*[\d.])[^>]*>','',svg)
    strokes = []
    for _,col,w,ls in figvec._paths(svg):
        grey = drawn and re.match(r'rgb\((?:69|82)\.',col)
        for l in ls:
            if grey:
                (a,b),(c,d) = l[0],l[-1]
                if abs(b-d)<.05 and abs(a-c)>100:
                    H.append((min(a,c),max(a,c),b))
                if abs(a-c)<.05 and abs(b-d)>100:
                    V.append((min(b,d),max(b,d),a))
                continue
            if figvec._straight(l) and abs(l[0][0]-l[-1][0])+abs(l[0][1]-l[-1][1])>200:      # the page's ruling
                continue
            strokes.append((w,l))
    words = [(x,y,re.sub('[\u2011\u2010]','-',t.replace('\x02',' ')),l,r) for x,y,t,l,r in figvec._words(str(pdf),page)]
    frames = sorted({(round(a),round(b)) for a,b,_ in H})
    out = []
    for xa,xb in frames:
        ys = sorted(h[2] for h in H if (round(h[0]),round(h[1]))==(xa,xb))
        stacks = []
        for y in ys:                             # figures above each other share the column
            vs = [v for v in V if v[0]-1<=y<=v[1]+1 and xa-1<=v[2]<=xb+1]
            key = (round(vs[0][0]),round(vs[0][1])) if vs else None
            if key and key not in stacks:
                stacks.append(key)
        for ya,yb in stacks:
            hs = sorted({round(h[2],2) for h in H if (round(h[0]),round(h[1]))==(xa,xb) and ya-1<=h[2]<=yb+1})
            vs = sorted({round(v[2],2) for v in V if (round(v[0]),round(v[1]))==(ya,yb) and xa-1<=v[2]<=xb+1})
            if len(hs)<3 or len(vs)<3:
                continue
            x0,x1,y0,y1 = vs[0],vs[-1],hs[0],hs[-1]
            def labels(inside,axis):
                got = []
                for x,y,t,l,r in words:
                    if not inside(x,y,l,r) or not re.fullmatch(r'[-–−]?\d+(?:\.\d+)?',t):
                        continue
                    t = t.replace('−','-').replace('–','-')
                    up = [q for q in words if re.fullmatch(r'[-–−]?\d',q[2]) and 0<=q[3]-r<3 and 1<y-q[1]<5]
                    if t=='10' and up:
                        got.append(((x,y)[axis],10.**int(up[0][2].replace('−','-').replace('–','-'))))
                    elif not any(w[2]=='10' and 0<=l-w[4]<3 and 1<w[1]-y<5 for w in words):
                        got.append(((x,y)[axis],float(t)))
                return got
            lx = labels(lambda x,y,l,r:x0-8<x<x1+8 and y1<y<y1+14,0)
            ly = labels(lambda x,y,l,r:y0-6<y<y1+6 and x0-28<x and r<x0+6,1)
            title = ' '.join(t for x,y,t,l,r in sorted((w for w in words if x0-45<w[3]<x1 and y0-24<w[1]<y0-3),key=lambda w:(round(w[1]/3),w[0])))
            below = ' '.join(t for x,y,t,l,r in sorted((w for w in words if x0-45<w[3]<x1+10 and y1+14<w[1]<y1+36),key=lambda w:w[3]))
            fig = dict(title=re.sub(r'\s+',' ',title).strip(),below=re.sub(r'\s+',' ',below).strip(),frame=(x0,y0,x1,y1),traces=[],legend=[])
            ax,ay = figvec._axis(lx,vs,x0,x1),figvec._axis(ly,hs,y0,y1)
            if not ax or not ay or max(ax[2],ay[2])>.006:
                fig['error'] = f'axes: x {ax and ax[1:]}, y {ay and ay[1:]}, labels {lx}, {ly}'
                out.append(fig)
                continue
            fig.update(x=ax[1],y=ay[1],residual=max(ax[2],ay[2]),limits=(ax[0](x0),ax[0](x1),ay[0](y1),ay[0](y0)))
            inside = [l for w,l in strokes if w>(.8 if drawn else .95) and all(x0-.6<=x<=x1+.6 and y0-.6<=y<=y1+.6 for x,y in l)]
            if drawn:                              # these curves run on under the frame's clip
                inside += [c for w,l in strokes if w>.8 and len(l)>8 and l not in inside and (c := figvec._clip(l,x0,y0,x1,y1)) and len(c)>8]
            for p in _join(inside):
                fig['traces'].append(dict(colour='',width=1.2,points=[(ax[0](min(max(x,x0),x1)),ay[0](min(max(y,y0),y1))) for x,y in p]))
            out.append(fig)
    return sorted(out,key=lambda f:(round(f['frame'][1]/40),f['frame'][0]))


def _join(strokes,near=.12):
    """Strokes in drawing order, joined where one starts at the end of the last; then runs whose ends meet."""
    runs = []
    for l in strokes:
        if runs and math.dist(runs[-1][-1],l[0])<near:
            runs[-1].extend(l[1:])
        else:
            runs.append(list(l))
    again = True
    while again:
        again = False
        for i,a in enumerate(runs):
            hit = [j for j,b in enumerate(runs) if j!=i and math.dist(a[-1],b[0])<near]
            if len(hit)==1:
                a.extend(runs[hit[0]][1:])
                del runs[hit[0]]
                again = True
                break
    return [r for r in runs if len(r)>1]



SYMBOL = {'ID':'id','ID,pulse':'idm_A','IAS':'ias_A','EAS':'eas_J','EAR':'ear_J','IAR':'iar_A','VGS':'vgs_max_V','Ptot':'pd','Tj,Tstg':'tj_max_C','Tj':'tj_max_C','RthJC':'theta_jc','RthJA':'theta_ja',
  'V(BR)DSS':'bvdss_V','VGS(th)':'vgs_th_V','V(GS)th':'vgs_th_V','IDSS':'idss_uA','IGSS':'igss_nA','RDS(on)':'rds','RG':'rg_ohm','gfs':'gfs_S','Ciss':'ciss_pF','Coss':'coss_pF','Crss':'crss_pF',
  'Co(er)':'co_er_pF','Co(tr)':'co_tr_pF','td(on)':'td_on_ns','tr':'tr_ns','td(off)':'td_off_ns','tf':'tf_ns','Qgs':'qgs_nC','Qg(th)':'qg_th_nC','Qgd':'qgd_nC','Qsw':'qsw_nC','Qg':'qg',
  'Vplateau':'vgs_plateau_V','Qg(sync)':'qg_sync_nC','Qoss':'qoss_nC','IS':'is_A','IS,pulse':'ism_A','VSD':'body_diode_vf_V','trr':'trr_ns','Qrr':'qrr_nC','Irrm':'irrm_A'}
UNITLESS = {'IDSS':'µA','RDS(on)':'mΩ','Ptot':'W','ID':'A','Tj,Tstg':'°C','Tj':'°C'}          # units the layout loses when they stand between two rows
FACTOR = {('mJ','J'):1e-3,('µC','nC'):1e3,('nF','pF'):1e3,('Ω','mohm'):1e3,('mA','uA'):1e3,('µA','nA'):1e3,('nA','uA'):1e-3}
SAME = {'mΩ':'mohm','Ω':'ohm','µA':'uA','°C':'C','K/W':'K_W','°C/W':'K_W','-':''}
NOTES_REF = re.compile(r'(?<=[\w)])\s*\d\)(?=$|[,;\s])')


def number(s):
    return None if s=='-' else float(s.lstrip('±+'))


def condition(c):
    """A test condition in the words of the other records."""
    c = c.replace('RTHJA','RthJA').replace('Ω',' ohm').replace('µ','u').replace('°C',' C').replace('|VDS|','VDS').replace('≥',' >= ')
    c = re.sub(r'\b(VGS|VDS|VDD|VR|V|ID|IF|IS|TC|TA|Tj|TJ|RthJA|RGS|RG,ext|RG|f|L|D|tp|diF/dt|di/dt)\s*=\s*(?=[-\d.|(I])',r'\1 ',c)
    c = re.sub(r'\bTj\b','TJ',c.replace('RG,ext','RG').replace('diF/dt','di/dt'))
    c = re.sub(r'(?<=\d)\s*(V|A|mA|uA|K/W|C|MHz|kHz|A/us|ohm|mH|ns|us)\b',r' \1',c)
    c = re.sub(r'\s*,\s*',', ',c)
    c = re.sub(r'(?<=\d\.) (?=\d)','',c)                      # "1. 6" is one number
    return re.sub(r'\s+',' ',c).strip(' ,;')


def params(rows,polarity):
    """The params of a table read by `table`."""
    P,rds,qg = {},[],[]
    sign = -1 if polarity=='P' else 1
    def put(key,r,**more):
        page,title,sym,lo,typ,hi,unit,cond = r
        want = key.rsplit('_',1)[-1] if not key.endswith('K_W') else 'K_W'
        if unit=='-' and sym in ('Qg','Qoss','Ptot'):              # misprints of the unit column
            unit = {'Ptot':'W'}.get(sym,'nC')
        unit = unit or UNITLESS.get(sym,'')
        scale = 1 if SAME.get(unit,unit)==want else FACTOR.get((unit,want))
        if scale is None:
            raise ValueError(f'{sym}: unit {unit!r} for {key}')
        v = [number(x) for x in (lo,typ,hi)]
        if key not in ('tj_max_C','vgs_max_V'):
            if polarity=='P' and any(x is not None and x<0 for x in v):
                v = [None if x is None else -x for x in v][::-1] if v[0] is not None or key=='vgs_th_V' else [None if x is None else -x for x in v]
                if v[2] is not None and key=='bvdss_V':
                    v = [v[2],v[1],None]
            if any(x is not None and x<0 for x in v):
                raise ValueError(f'{sym}: negative {v}')
        if key=='vgs_max_V' and v[0] is None:
            v[0] = -v[2]
        c = more.pop('cond',None) or condition(NOTES_REF.sub('',cond)).strip('-')
        if polarity=='P':
            c = re.sub(r'(?<=[ =])-(?=\d)','',c)
        if key in P:
            if key=='vgs_max_V':                         # static and dynamic (AC) ratings: the static one is the record's
                P['vgs_max_ac_V'] = dict({k:partgen(x*scale) for k,x in zip(('min','typ','max'),v) if x is not None},cond=c or 'as printed',src='ds',loc=f'p. {page} {title}, {sym}')
                return
            raise ValueError(f'{key} twice: {r}')
        P[key] = {**{k:partgen(x*scale) for k,x in zip(('min','typ','max'),v) if x is not None},'cond':c or 'as the table prints it, no condition given','src':'ds','loc':f'p. {page} {title}, {sym}'}
    volts = lambda v:f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V')
    for r in rows:
        page,title,sym,lo,typ,hi,unit,cond = r
        c = condition(NOTES_REF.sub('',cond))
        key = SYMBOL.get(sym)
        if key is None:
            if sym in SKIP or sym=='-':
                continue
            raise ValueError(f'symbol {sym} not known')
        if lo==typ==hi=='-':
            continue
        if key=='id':
            hot = re.search(r'TC (\d+) C',c)
            low = 'VGS 4.5 V' in c.replace('-','')
            board = re.search(r'RthJA|TA ',c)
            t = re.search(r'T[AC] (\d+) C',c)[1]
            name = ('id_4V5_' if low else 'id_')+(f'ta{t}_' if board else '' if t=='25' else f'tc{t}_')+'A'
            put(name,r,cond='continuous, '+c)
        elif key=='pd':
            board = re.search(r'RthJA|TA ',c)
            put('pd_ta_W' if board and 'pd_W' in P else 'pd_W' if board else 'pd_tc25_W',r)
        elif key=='theta_jc':
            n = sum(k.startswith('theta_jc') for k in P)
            put('theta_jc_top_K_W' if n else 'theta_jc_K_W',r,cond='junction to case'+(', top' if n else ''))
        elif key=='theta_ja':
            k = [k for k in ('theta_ja_K_W','theta_ja_min_pad_K_W') if k not in P]
            rows_ja = [q for q in rows if q[2]=='RthJA']
            if len(rows_ja)==1 and 'leaded' not in cond:
                put('theta_ja_K_W',r,cond='device on a 40 x 40 x 1.5 mm FR4 board with 6 cm2 of 70 um drain copper, still air')
            else:
                P.setdefault('_ja',[]).append(r)
        elif key=='idss_uA':
            t = re.search(r'TJ (\d+) C',c)[1]
            put('idss_uA' if t=='25' else f'idss_{t}C_uA',r)
        elif key=='rds':
            t = re.search(r'TJ (\d+) C',c)
            rds.append((abs(float(re.search(r'VGS -?([\d.]+)',c)[1])),int(t[1]) if t else 25,r))
        elif key=='qg':
            qg.append((abs(float(re.search(r'VGS 0 to -?([\d.]+)|VGS -?([\d.]+)',c)[1])),r))
        elif key=='vgs_max_V' and lo==typ=='-' and hi.startswith('±'):
            put(key,(page,title,sym,'-'+hi[1:],typ,hi[1:],unit,cond))
        else:
            put(key,r,**({'cond':'operating and storage temperature'} if key=='tj_max_C' else {'cond':'internal gate resistance'+('' if cond=='-' else ', '+c)} if key=='rg_ohm' else {'cond':'continuous body diode current, '+c} if key=='is_A' else {'cond':re.sub(r'\bIF\b','IS',c)} if key=='body_diode_vf_V' else {}))
    primary = 4.5 if any(q[0]==4.5 for q in qg) and any(q[0]==4.5 and q[1]==25 for q in rds) else max(q[0] for q in qg)
    if primary not in {q[0] for q in rds}:
        raise ValueError(f'no RDS(on) row at the gate charge drive {primary}')
    for v,t,r in rds:
        put('rds_on_'+('' if v==primary else volts(v)+'_')+('' if t==25 else f'{t}C_')+'mohm',r)
    for v,r in qg:
        r = (*r[:7],re.sub(r'VGS\s*=\s*0\s+to\s+(-?[\d.]+)',r'VGS=\1',r[7]))
        put('qg_nC' if v==primary else f'qg_{volts(v)}_nC',r)
    return P


partgen = lambda x:fet.sig(x,6)

S8 = {'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D','9':'D (exposed drain pad)'}
FINGERS = lambda x,pitch,w,h:[[8-k,x,round((k-1.5)*pitch,4),w,h] for k in range(4)]
LEADS = lambda x,pitch,w,h:[[k+1,x,round((k-1.5)*pitch,4),w,h] for k in range(4)]
TURNED = 'Positions about the body centre from the dimensioned drawing, turned so the source and gate pads lie at -x with pin 1 at the top, y down.'
TDSON8 = 'SON 5 x 6 mm (Infineon PG-TDSON-8, SuperSO8), exposed drain pad'
TDSON8FL = 'SON 5 x 6 mm (Infineon PG-TDSON-8 FL, SuperSO8 with the source leads fused), exposed drain pad'
TSDSON8 = 'SON 3.3 x 3.3 mm (Infineon PG-TSDSON-8, S3O8), exposed drain pad'
TSDSON8FL = 'SON 3.3 x 3.3 mm (Infineon PG-TSDSON-8 FL, S3O8 with the source leads fused), exposed drain pad'
OUT5X6 = 'E 5.70-6.10, D 4.80-5.35, A 0.90-1.20 (sides middle, height maximum)'
HOLES = 'Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.'
PACKAGES = {                    # key: package, with the words its page must hold; drawings read by eye
 'tdson8':dict(name=TDSON8,body_mm=[5.9,5.075,1.2],pins=S8,lands_mm=[*LEADS(-2.8625,1.27,.925,.5),*FINGERS(2.925,1.27,.8,.6),[9,.6975,0,3.655,4.41]],
     loc='package outline PG-TDSON-8: '+OUT5X6+'; boardpads (copper) on the next page with a drawing',note=TURNED+' Pad 9 is the drain copper without the fingers 5 to 8 it joins.'),
 'tdson8_only':dict(name=TDSON8,body_mm=[5.9,5.075,1.2],pins=S8,loc='package outline PG-TDSON-8-U08: '+OUT5X6),
 'tdson8fl':dict(name=TDSON8FL,body_mm=[5.9,5.075,1.2],pins=S8,lands_mm=[['1-3',-2.775,-.715,1.1,3.2],[4,-2.775,1.905,1.1,.5],*FINGERS(2.925,1.27,.8,.6),[9,.65,0,3.75,4.41]],
     loc='package outline PG-TDSON-8-U04: '+OUT5X6+'; TDSON-8 Fused Leads boardpads (copper) on the next page',note=TURNED+' Pad 9 is the drain copper without the fingers 5 to 8 it joins; the source leads share one land.'),
 'tdson8fl_6':dict(name=TDSON8FL,body_mm=[6.075,5.075,1.1],pins=S8,lands_mm=[['1-3',-2.7975,-.71,1.055,3.19],[4,-2.7975,1.905,1.055,.5],*FINGERS(2.925,1.27,.8,.5),[9,.6975,0,3.655,4.41]],
     loc='package outline PG-TDSON-8 FL: 6.00-6.15 x 5.00-5.15 x 0.90-1.10 mm (sides middle, height maximum); boardpads (copper) on the next page',note=TURNED+' Pad 9 is the drain copper without the fingers 5 to 8 it joins; the source leads share one land.'),
 'tsdson8':dict(name=TSDSON8,body_mm=[3.3,3.3,1.1],pins=S8,lands_mm=[*LEADS(-1.5,.65,.8,.34),*FINGERS(1.575,.65,.65,.34),[9,.395,0,1.71,2.29]],
     loc='package outline PG-TSDSON-8 with footprint: D = E 3.20-3.40, A 0.90-1.10 (sides middle, height maximum); footprint 3.80 overall, drain pad 2.29 high, lead pads 0.80 x 0.34, drain fingers 0.65 x 0.34 on 0.65 pitch',note=TURNED),
 'tsdson8fl':dict(name=TSDSON8FL,body_mm=[3.3,3.3,1.1],pins=S8,loc='package outline PG-TSDSON-8 FL: D = E 3.20-3.40, A 0.90-1.10 (sides middle, height maximum)'),
 'dpak':dict(name='TO-252 (DPAK, Infineon PG-TO252-3)',body_mm=[6.54,6.095,2.41],pins={'1':'G','2':'D (tab)','3':'S'},loc='package outline PG-TO252-3: E 6.35-6.73, D 5.97-6.22, A 2.16-2.41 (sides middle, height maximum); e 2.29'),
 'd2pak':dict(name='TO-263 (D2PAK, Infineon PG-TO263)',body_mm=[10.055,8.98,4.57],pins={'1':'G','2':'D (tab)','3':'S'},lands_mm=[[1,-2.55,5.775,1.35,4.6],[3,2.55,5.775,1.35,4.6],[2,0,-3.375,10.8,9.4]],
     loc='package outline PG-TO 263 with footprint: E 9.80-10.31, D 8.51-9.45, A 4.30-4.57; footprint F1 16.05-16.25 overall, F2 9.30-9.50, F3 4.50-4.70, F4 10.70-10.90, F5 3.65-3.85, F6 1.25-1.45 (middles; height maximum). Origin at the middle of the footprint, leads down, y down. Lead 2 is cut short and has no land'),
 'thinpak':dict(name='VSON-4 8 x 8 mm (ThinPAK 8x8, Infineon PG-VSON-4)',body_mm=[8.0,8.0,1.1],pins={'1':'G','2':'S (driver source)','3':'S','4':'S','5':'D (pad)'},lands_mm=[[1,-3.0,4.2,1.0,1.0],[2,-1.0,4.2,1.0,1.0],[3,1.0,4.2,1.0,1.0],[4,3.0,4.2,1.0,1.0],[5,0,-1.43,7.2,4.75]],
     loc='package outline PG-VSON-4 with footprint: D = E 7.90-8.10, A 0.90-1.10 (sides middle, height maximum); footprint F1 7.20, F2 4.75, F3 = F4 1.00, F5 1.43, F6 4.20, F7 3.00, F8 1.00. Origin at the lower centre mark of the footprint, 4.20 mm from the lead pads and 1.43 mm from the middle of the drain pad; y down',
     note='Pin 2 is the driver source (Kelvin) pin.'),
 'to220':dict(name='TO-220 (Infineon PG-TO220-3)',body_mm=[10.03,4.57,15.95],pins={'1':'G','2':'D','3':'S'},loc='package outline PG-TO 220-3: E 9.70-10.36, A 4.30-4.57, D 14.81-15.95 (width E middle, thickness A and height D without the leads maximum); leads in line at 2.54 mm, b 0.65-0.86 x c 0.33-0.60 mm',note=HOLES),
 'to220fp':dict(name='TO-220 FullPAK (Infineon PG-TO220 FP), moulded isolated tab',body_mm=[10.325,4.9,16.15],pins={'1':'G','2':'D','3':'S'},loc='package outline PG-TO 220 FullPAK: E 10.00-10.65, A 4.50-4.90, D 15.67-16.15 (width E middle, thickness A and height D without the leads maximum); leads in line at 2.54 mm, b 0.65-0.90 x c 0.40-0.63 mm',
     note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is moulded over and isolated.'),
 'to247':dict(name='TO-247 (Infineon PG-TO247-3)',body_mm=[15.915,5.21,21.1],pins={'1':'G','2':'D','3':'S'},loc='package outline PG-TO 247-3: E 15.70-16.13, A 4.83-5.21, D 20.80-21.10 (width E middle, thickness A and height D without the leads maximum); leads in line at 5.44 mm, b 1.07-1.33 x c 0.55-0.68 mm',note=HOLES),
}
PRINTED = {'tdson8':'& Apertures','tdson8fl':'U04','tdson8fl_6':'TDSON-8 FL','tsdson8fl':'TSDSON-8 FL','tsdson8':'TSDSON-8','thinpak':'VSON-4','dpak':'TO252','d2pak':'TO 263','to247':'TO 247','to220fp':'FullPAK'}
O = lambda mpn,package,volts,family,zipped,lib,polarity='N',**more:dict(mpn=mpn,package=package,volts=volts,family=family,zip=zipped,lib=lib,polarity=polarity,**more)
Z = {25:'optimos-powermosfet-pspice-25v-n-channel',30:'optimos-powermosfet-pspice-30v-n-channel',40:'optimos-n-channel-mosfet-40v-spice',60:'optimos-powermosfet-pspice-60v-n-channel',80:'optimos-powermosfet-pspice-80v-n-channel',
     100:'optimos-power-mosfet-spice-100-v-n-channel',150:'optimos-powermosfet-pspice-150v-n-channel','30P':'optimos-powermosfet-pspice-30v-p-channel'}
L = {30:'02_OptiMOS/OptiMOS_30V_Spice.lib',40:'OptiMOS5/OptiMOS5_40V_Spice.lib','40-6':'OptiMOS6/OptiMOS6_40V_Spice.lib','40-3':'OptiMOS3/OptiMOS3_40V_Spice.lib',60:'03_OptiMOS_OptiMOS5/OptiMOS_OptiMOS5_60V_Spice.lib',
     80:'OptiMOS5/OptiMOS5_80V_Spice.lib',100:'OptiMOS5/OptiMOS5_100V_Spice.lib','100-3':'OptiMOS3/OptiMOS3_100V_Spice.lib',150:'OptiMOS5/OptiMOS5_150V_Spice.lib','30-3':'03_OptiMOS3/OptiMOS3_30V_Spice.lib'}
def optimos(mpn,package,volts,name='OptiMOS',lib=None,**more):
    return O(mpn,package,volts,f'Infineon {name} {volts} V (trench power MOSFETs)',Z[volts],L[lib or volts],**more)
def coolmos(mpn,package,volts,name):
    return O(mpn,package,volts,f'Infineon CoolMOS {name} {volts} V (superjunction)',f'power-coolmos-{name.lower()}-mosfet-{volts}v-spice',f'IFX_{name}_{volts}V.lib')
PARTS = {p['mpn'].lower().replace(' ','-'):p for p in [
 optimos('BSC010N04LS6','tdson8fl_6',40,'OptiMOS 6','40-6'),optimos('BSC019N04LS','tdson8',40),optimos('BSC022N04LS','tdson8',40),optimos('BSC026N04LS','tdson8',40),
 optimos('BSC014N06NS','tdson8fl',60),optimos('BSC016N06NS','tdson8fl',60),optimos('BSC027N06LS5','tdson8',60,'OptiMOS 5'),optimos('BSC028N06NS','tdson8',60),optimos('BSC034N06NS','tdson8',60),
 optimos('BSC040N08NS5','tdson8',80,'OptiMOS 5'),optimos('BSC052N08NS5','tdson8',80,'OptiMOS 5'),optimos('BSC061N08NS5','tdson8',80,'OptiMOS 5'),optimos('BSC072N08NS5','tdson8',80,'OptiMOS 5'),optimos('BSC117N08NS5','tdson8',80,'OptiMOS 5'),
 optimos('BSC035N10NS5','tdson8',100,'OptiMOS 5'),optimos('BSC040N10NS5','tdson8',100,'OptiMOS 5'),optimos('BSC070N10NS5','tdson8',100,'OptiMOS 5'),optimos('BSC098N10NS5','tdson8',100,'OptiMOS 5'),
 optimos('BSC093N15NS5','tdson8_only',150,'OptiMOS 5'),optimos('BSC110N15NS5','tdson8_only',150,'OptiMOS 5'),
 optimos('BSZ0901NS','tsdson8fl',30),optimos('BSZ0902NS','tsdson8fl',30),optimos('BSZ065N03LS','tsdson8fl',30),
 optimos('BSZ018N04LS6','tsdson8fl',40,'OptiMOS 6','40-6'),optimos('BSZ028N04LS','tsdson8fl',40,fix=dict(vgs_th_V=dict(note='The condition is printed so, and is plainly that of another row; the other sheets of the series give VDS = VGS.'))),optimos('BSZ040N04LS G','tsdson8',40,'OptiMOS 3','40-3'),
 optimos('BSZ039N06NS','tsdson8fl',60),optimos('BSZ040N06LS5','tsdson8fl',60,'OptiMOS 5'),optimos('BSZ042N06NS','tsdson8fl',60),optimos('BSZ068N06NS','tsdson8fl',60),optimos('BSZ099N06LS5','tsdson8fl',60,'OptiMOS 5'),
 optimos('BSZ075N08NS5','tsdson8fl',80,'OptiMOS 5'),optimos('BSZ096N10LS5','tsdson8fl',100,'OptiMOS 5'),optimos('BSZ440N10NS3 G','tsdson8',100,'OptiMOS 3','100-3'),
 O('BSZ086P03NS3 G','tsdson8',30,'Infineon OptiMOS P3 30 V (P-channel trench power MOSFETs)',Z['30P'],None,'P',
   fix=dict(bvdss_V=dict(cond='VGS 0 V, ID 250 uA',note='The table prints ID=-250A; Diagram 15 of the same sheet says -250 uA.'),
            pd_W=dict(key='pd_tc25_W',cond='TC 25 C',note='The table prints TA=25 C for this row and for the 2.1 W row with the board footnote; 69 W is (150 - 25) K over the 1.8 K/W to the case.'),pd_ta_W=dict(key='pd_W'))),
 coolmos('IPD60R180P7','dpak',600,'P7'),coolmos('IPD60R280P7','dpak',600,'P7'),coolmos('IPD60R360P7','dpak',600,'P7'),coolmos('IPD60R600P7','dpak',600,'P7'),
 coolmos('IPL60R185P7','thinpak',600,'P7'),coolmos('IPP60R180P7','to220',600,'P7'),coolmos('IPA60R120P7','to220fp',600,'P7'),
 coolmos('IPB60R099C7','d2pak',600,'C7'),coolmos('IPL60R104C7','thinpak',600,'C7'),coolmos('IPP60R099C7','to220',600,'C7'),coolmos('IPP65R045C7','to220',650,'C7'),
 coolmos('IPL60R075CFD7','thinpak',600,'CFD7'),coolmos('IPW60R070CFD7','to247',600,'CFD7'),coolmos('IPP65R190CFD7','to220',650,'CFD7')]}


def roles(pdf,where,polarity):
    """The figures partgen_fet.add_curves uses, told by their printed captions."""
    out = {}
    for page in where:
        if not re.search('Diagram',text(pdf,page)):
            continue
        for g in figures(pdf,page):
            if 'limits' not in g or not g['traces']:
                continue
            words = g['title']+' '+g['below']
            role = ('rds_t' if re.search(r'on(-state)? resistance',words) and g['limits'][0]<-30 else 'rds_v' if re.search(r'on(-state)? resistance.*=f\(V ?GS',words) else 'cap' if re.search(r'capacitances',words) else 'gate' if re.search(r'gate charge',words) else 'diode' if re.search(r'reverse diode',words) else None)
            if role and role not in out:
                title = re.sub(r'\s+',' ',re.search(r'Diagram \d+: .*',g['title'])[0]) if 'Diagram' in g['title'] else g['title']
                out[role] = (page,g,title)
    return out


def record(name,cache):
    f = PARTS[name]
    pdf = cache/'infineon'/f'{name}.pdf'
    n = len(pages(pdf))-1
    P = params(table(pdf,range(2,min(n,8)+1)),f['polarity'])
    ja = P.pop('_ja',[])
    if ja and all(r[7]=='-' for r in ja):                # the two mountings stand in the parameter column, the small one first
        words = text(pdf,ja[0][0])
        if len(ja)!=2 or not 0<=words.find('minimal footprint')<words.find('cooling area') or float(ja[0][5])<float(ja[1][5]):
            raise ValueError(f'RthJA rows {ja}')
        ja = [(*ja[0][:7],'minimal footprint'),(*ja[1][:7],'6cm2')]
    for r in ja:
        page,title,sym,lo,typ,hi,unit,cond = r
        small = 'minimal' in cond
        if not small and 'leaded' not in cond and '6cm' not in cond.replace(' ',''):
            raise ValueError(f'RthJA condition {cond!r}')
        put = {k:float(v) for k,v in (('typ',typ),('max',hi)) if v!='-'}
        P['theta_ja_min_pad_K_W' if small else 'theta_ja_K_W'] = dict(put,cond='device on PCB, minimal footprint' if small else 'leaded (the sheet says no more)' if 'leaded' in cond else 'device on a 40 x 40 x 1.5 mm FR4 board with 6 cm2 of 70 um drain copper, still air',src='ds',loc=f'p. {page} {title}, RthJA')
    if 'theta_ja_K_W' not in P and 'theta_ja_min_pad_K_W' in P:
        raise ValueError('no RthJA')
    if '40 x 40' in P['theta_ja_K_W']['cond'] and not re.search(r'40 ?mm ?[x*] ?40 ?mm.*?6 ?cm ?(2|²).*?70 ?[µμ]m',' '.join(' '.join(t.split()) for t in pages(pdf)[2:5])):
        raise ValueError('the sheet does not print the RthJA board')
    for key,more in f.get('fix',{}).items():             # misprints of the sheet, each seen on the page
        P[more.get('key',key)] = {**P.pop(key),**{k:v for k,v in more.items() if k!='key'}}
    P = {'vds_max_V':dict(max=f['volts'],cond='TJ 25 C, drain to source',src='ds',loc=P['bvdss_V']['loc']+' (the rated voltage)'),**P}
    if P['bvdss_V'].get('min')!=f['volts']:
        raise ValueError(f"BVDSS {P['bvdss_V']}")
    if not re.search(rf"{f['mpn'].split()[0]}\b",text(pdf,1)):
        raise ValueError('type number not on p. 1')
    whole = [None,*(' '.join(t.split()) for t in pages(pdf)[1:])]
    package = dict(PACKAGES[f['package']],src='ds')
    first = next(k for k in range(6,n+1) if re.search('Package Outline',whole[k]))
    if PRINTED.get(f['package'],'')not in ' '.join(whole[first:]):
        raise ValueError(f"package {f['package']}: {PRINTED[f['package']]!r} not printed on p. {first}")
    package['loc'] = f"p. {first} {package['loc']}"
    revision = re.search(r'(?:Rev\.|Revision) ?(\d\.\d+),? *(\d{4}-\d\d-\d\d)',' '.join(whole[2:]))
    if not revision:
        revision = re.search(r'Revision (\d\.\d+) https://www\.infineon\.com \d+ (\d{4}-\d\d-\d\d)',whole[3])
    date = lambda file:datetime.date.fromtimestamp(file.stat().st_mtime).isoformat()
    sha = lambda file:hashlib.sha256(file.read_bytes()).hexdigest()
    sources = [dict(id='ds',kind='datasheet',url=f'https://www.infineon.com/assets/row/public/documents/24/49/infineon-{name}-datasheet-en.pdf',revision=f'Rev. {revision[1]}, {revision[2]}',retrieved=date(pdf),sha256=sha(pdf))]
    zipped = cache/'infineon/models'/f"{f['zip']}.zip"
    lib,subckt = library_of(zipped,f)
    if lib:
        sources.append(dict(id='model',kind='model',url=f"https://www.infineon.com/assets/row/public/documents/24/50/infineon-{f['zip']}-simulationmodels-en.zip",revision=f'{lib.relative_to(zipped.with_suffix(""))} in the zip, subcircuit {subckt}',retrieved=date(zipped),sha256=sha(zipped)))
    rec = dict(schema=partlib.SCHEMA,mpn=f['mpn'],manufacturer='Infineon Technologies',**{'class':'mosfet'},polarity=f['polarity'],status='research record',summary='',family=f['family'],
               sources=sources,package=package,params=P,curves={},models=[],gaps=[],notes=[])
    figs = roles(pdf,range(5,n+1),f['polarity'])
    if set(figs)-{'rds_v'}!={'rds_t','cap','gate','diode'}:
        raise ValueError(f'figures {sorted(figs)}')
    curves = [c for c in fet.figcurves.curves(figs['rds_t'][1]) if len(c)>5]
    page,g,title = figs['rds_t']
    low = min(fet.figcurves.value(c,25) for c in curves if c[0][0]<25<c[-1][0])
    normal = ('CoolMOS' in f['family'] or 'ormalized' in title) and .9<low<1.1
    if not normal:
        want = P['rds_on_mohm'].get('typ')/(1 if g['limits'][3]>1 else 1000)
        also = P.get('rds_on_10V_mohm',P['rds_on_mohm']).get('typ')/(1 if g['limits'][3]>1 else 1000)
        if min(abs(low/want-1),abs(low/also-1))>.1:
            raise ValueError(f'RDS(on) against temperature reads {low:.4g} at 25 C, table {want:g} or {also:g}')
    said = g['below'] if re.search('I D =',g['below']) else (re.search(r'RDS\(on\)=f\(Tj\).*?A.*?[\d.]+ V',re.sub('[\u2010\u2011]','-',whole[page])) or [''])[0]
    drive = re.search(r'V ?GS ?=-?([\d.]+) V',said)
    current = re.search(r'I ?D ?=-?([\d.]+) A',said)
    if not drive or not current:
        raise ValueError(f"no drive in {g['below']!r}")
    kept = {k:P[k] for k in ('qoss_nC','vgs_plateau_V') if k in P}
    hook = dict(figs=figs,typical=True,rds_t_mohm=not normal,temp_drive=f'VGS {drive[1]} V, ID {current[1]} A, typical',diode_t=(125,25) if 'CoolMOS' in f['family'] else (25,),polarity=f['polarity'])
    if hook['diode_t']==(25,):
        g = figs['diode'][1]                         # 25 C typical is the only solid curve, one long stroke; the others are dashes
        fx,fy = fet.figcurves.unit(g)
        run = lambda p:sum(math.hypot(fx(c)-fx(a),fy(d)-fy(b)) for (a,b),(c,d) in zip(p,p[1:]))
        lengths = sorted(((run(t['points']),k) for k,t in enumerate(g['traces'])),reverse=True)
        if lengths[0][0]<.6 or lengths[1][0]>.5*lengths[0][0]:
            raise ValueError(f'diode figure: strokes of length {lengths[:3]}')
        long = g['traces'][lengths[0][1]]['points']
        figs['diode'] = (figs['diode'][0],{**figs['diode'][1],'traces':[dict(colour='',width=1.,points=long)]},figs['diode'][2])
    if 'rds_v' in figs:                              # 25 C and the highest junction temperature
        page,g,_ = figs['rds_v']
        hot = int(P['tj_max_C']['max'])
        i = re.search(r'I D =-?([\d.]+) A',g['below'])
        if not i or not re.search(rf'\b{hot} ?.C',whole[page]):
            raise ValueError('RDS(on) against VGS: current or temperature not printed')
        hook.update(vgs_t=(25,hot),vgs_current=f'ID {i[1]} A')
    page,g,title = figs['gate']                      # one line per printed drain voltage, the higher the further right; the table's is the one stored
    volts = (120,400) if 'CoolMOS' in f['family'] else tuple(float(f'{r*f["volts"]:g}') for r in (.2,.5,.8))
    if not all(re.search(rf'\b{v:g} ?V',whole[page]) for v in volts):
        volts = tuple(f['volts']/4*k for k in (1,2,3))
    want = fet.cond_value(P['qg_nC'],'VDD')
    top = g['limits'][3]
    lines = sorted((c for c in fet.figcurves.curves(g,span=.5) if c[-1][1]>.6*top),key=lambda c:c[-1][0])
    if want not in volts or not all(re.search(rf'\b{v:g} ?V',whole[page]) for v in volts):
        raise ValueError(f'gate charge figure: {volts} not printed, or not the {want:g} V of the table')
    ends = sorted(max(t['points'])[0] for t in g['traces'] if max(t['points'])[1]>.97*top)
    if len(lines)==len(volts) and all(c[0][1]<.1*top for c in lines):
        taken,lines = want,[lines[volts.index(want)]]
    elif len(ends)==len(volts):
        taken = want
        lines = [c for c in lines if abs(c[-1][0]-ends[volts.index(want)])<1e-6]
        start = max((sorted(t['points']) for t in g['traces'] if min(t['points'])[1]<.02*top),key=lambda p:p[-1][0]-(p[-1][1]>.97*top)*1e9)
        if lines and lines[0][0][1]>.1*top:              # the line leaves another one on the plateau: up to there they are one
            lines = [[*(p for p in start if p[0]<lines[0][0][0]),*lines[0]]]
    elif len(g['traces'])>20:
        taken = volts[0]                             # the lowest is the only solid line, the others are dashes
        lines = [max((sorted(t['points']) for t in g['traces']),key=lambda p:p[-1][0]-p[0][0])]
    else:
        lines = []
    if len(lines)==1:
        figs['gate'] = (page,{**g,'traces':[dict(colour='',width=1.,points=lines[0])]},title)
        hook['gate_at'] = re.sub(r', VGS.*','',P['qg_nC']['cond']).replace(f'VDD {want:g} V',f'VDD {taken:g} V')+f"; the figure draws {' / '.join(f'{v:g}' for v in volts)} V"
    else:
        del figs['gate']
        hook['skip'] = dict(gate='The lines of the gate-charge figure could not be told apart by the digitizer.')
    fet.add_curves(rec,pdf,hook)
    if 'qoss_nC' in kept:
        got = P['qoss_from_coss_nC']
        a,b = (re.search(r'(?:VDD|VDS) ([\d.]+) V',P[k]['cond'])[1] for k in ('qoss_nC','qoss_from_coss_nC'))
        off = got['typ']/P['qoss_nC']['typ']-1
        if a!=b or abs(off)>.2:
            raise ValueError(f"Qoss {P['qoss_nC']} against {got}")
        rec['notes'].append(f"Qoss at {a} V: the table gives {P['qoss_nC']['typ']:g} nC typ, the integral of the Coss curve {got['typ']:g} nC ({off:+.0%}"+(': qoss_nC and qoss_from_coss_nC, the figure and the table disagree).' if abs(off)>.1 else ').'))
    elif 'co_tr_pF' in P:                            # superjunction: Coss below 20 V carries most of the charge, so the printed effective values decide
        v = fet.cond_value(P['qoss_nC'],'VDS')
        drawn = P.pop('qoss_nC'),P.pop('eoss_nJ')
        for key,c,scale,how in (('qoss_nC','co_tr_pF',v/1e3,'Co(tr) x VDS'),('eoss_nJ','co_er_pF',v*v/2e3,'Co(er) x VDS^2 / 2')):
            if f'0...{v:g} V' not in P[c]['cond']:
                raise ValueError(f"{c}: {P[c]['cond']}, not to {v:g} V")
            P[key] = dict(typ=fet.sig(P[c]['typ']*scale,3),cond=f'VDS {v:g} V, VGS 0 V; not tabulated',method='computed',src='ds',loc=f"{how}, from {P[c]['loc']}")
        start = rec['curves']['capacitance_vs_vds']['points'][0][0]
        for key,d in zip(('qoss_nC','eoss_nJ'),drawn):
            off = d['typ']/P[key]['typ']-1
            if start<3 and abs(off)>.1:
                raise ValueError(f'{key} {P[key]} against the curve {d}')
        rec['notes'].append(f"Qoss and Eoss at {v:g} V follow from the table's Co(tr) and Co(er); "+
            (f"the integral of the Coss curve gives {drawn[0]['typ']:g} nC and {drawn[1]['typ']:g} nJ." if start<3 else f'the digitized Coss curve starts at {start:.3g} V and cannot be integrated from 0 V.'))
    if 'vgs_plateau_V' in kept:
        got = P.get('vgs_plateau_V')
        P['vgs_plateau_V'] = kept['vgs_plateau_V']
        if got and got.get('method') and abs(got['typ']/kept['vgs_plateau_V']['typ']-1)>.12:
            raise ValueError(f"plateau {got['typ']} against {kept['vgs_plateau_V']['typ']}")
    for key,why in (('qrr_nC','The sheet gives no reverse-recovery charge.'),('rg_ohm','The sheet gives no gate resistance.'),('stock','No distributor listing looked up.')):
        if key not in P:
            rec['gaps'].append(dict(key=key,reason=why))
    if 'rds_on_vs_vgs_25C' not in rec['curves']:
        rec['gaps'].append(dict(key='rds_on_vs_vgs',reason='The sheet draws RDS(on) against drain current for several gate voltages, not against gate voltage; not digitized.' if re.search(r'(?i)RDS\(on\) ?=f\(ID\)|on.state resistance.{0,60}RDS\(on\)=f\(ID',' '.join(whole[5:])) else sys.exit(f'{name}: no RDS(on) against ID figure')))
    if 'lands_mm' not in package and 'Through-hole' not in package.get('note',''):
        rec['gaps'].append(dict(key='package.lands_mm',reason='The sheet has the package outline only, no complete land pattern.'))
    if lib:
        rec['models'] = [dict(kind='spice',url=sources[-1]['url'],note=f'Infineon library {lib.name}, subcircuits {subckt.rsplit("_",1)[0]}, _L1 and _L0. Not committed.')]
    else:
        rec['gaps'].append(dict(key='spice_model',reason="The maker's model library for this family has no subcircuit of this name."))
    if f['polarity']=='P':
        rec['notes'].append('P-channel: every VDS, VGS, ID, threshold and charge here is a magnitude (the sheet prints them negative); polarity carries the sign.')
    r,q = P['rds_on_mohm'],P['qg_nC']
    rec['summary'] = (f"{f['volts']} V {f['polarity']}-channel MOSFET in {package['name'].split(' (')[0]}; {r['typ']:g} / {r['max']:g} mohm typ/max at VGS {fet.cond_value(r,'VGS'):g} V, "
                      f"Qg {q['typ']:g} nC at {re.search(r'VGS (?:0 to )?([0-9.]+)',q['cond'])[1]} V, VGS max {P['vgs_max_V']['max']:g} V, {P['id_A']['max']:g} A continuous.")
    return rec,lib,subckt


def library_of(zipped,f):
    """(library file, L1 subcircuit) of the maker's bundle that holds the part."""
    folder = zipped.with_suffix('')
    want = f['mpn'].replace(' ','_')
    for lib in sorted(folder.rglob('*.lib'),key=lambda q:(q.name!=(f['lib'] or '').split('/')[-1],len(str(q)))):
        if re.search('LTSpice|PSpice',lib.name,re.I) and not f['lib']:
            pass
        elif re.search('LTSpice|Cadence',lib.name,re.I):
            continue
        body = lib.read_text(encoding='latin-1')
        for name in (want,want.replace('_',''),want.split('_')[0]):
            m = re.search(rf'^\.subckt\s+({name}_L1)\s+drain\s+gate\s+source(\s+source_sense)?\s+(?:PARAMS|$)',body,re.M|re.I)
            if m:
                return lib,m[1]
    return None,None


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+')
    a.add_argument('--rows',action='store_true')
    a.add_argument('--spice',action='store_true')
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a = a.parse_args(argv)
    bad = 0
    for name in PARTS if 'all' in a.part else a.part:
        pdf = a.cache/'infineon'/f'{name}.pdf'
        if a.rows:
            for r in table(pdf,range(2,min(len(pages(pdf))-1,8)+1)):
                print(r)
            continue
        try:
            rec,lib,subckt = record(name,a.cache)
            path = a.out/partlib.filename(rec['mpn'])
            problems = partlib.check(modelcheck.state(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError,FileNotFoundError) as e:
            bad += 1
            print(f'{name}: FAILED {type(e).__name__} {str(e)[:600]}')
            continue
        partlib.write(path,rec)
        left = [r for r in table(pdf,range(2,min(len(pages(pdf))-1,8)+1)) if r[2] not in SYMBOL or r[3]==r[4]==r[5]=='-']
        print('    table rows not taken:','; '.join(f"{r[2]} {'/'.join(r[3:6])} {r[6]} {r[7]}" for r in left) or 'none')
        print(rec['mpn'],rec['summary'],'| gaps',[g['key'] for g in rec['gaps']])
        for k,c in rec['curves'].items():
            print('   ',k,len(c['points']),c.get('note',''))
        if a.spice and lib:
            try:
                fet.spicefet.store(path,lib,subckt,'DGSK' if re.search(rf'(?im)^\.subckt\s+{subckt}\s.*source_sense',lib.read_text(encoding='latin-1')) else 'DGS')
            except (RuntimeError,ValueError) as e:
                bad += 1
                print(f'{name}: MODEL FAILED {str(e)[-600:]}')
    return 1 if bad else 0


if __name__=='__main__':
    sys.exit(main())
