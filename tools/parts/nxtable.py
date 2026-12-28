# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Entry lines of the Nexperia (before 2017 NXP) MOSFET sheets, for tools/parts/fets/*.txt.

    python nxtable.py PAGES FILE.pdf [...]

These tables have one plain layout: Symbol, Parameter, Conditions, Min, Typ, Max, Unit without lines between the rows. The
symbol stands on the first line of its row, a condition that ends in a semicolon goes on in the next line, and a
condition holds for the rows below it until another one begins. `draft` gives the lines and every row it did not take.
"""
import re
import sys

import fettable as F

VALUE = re.compile(r'[+±-]?\d+(\.\d+)?')
HEAD = ('symbol','parameter','conditions','min','typ','max','unit')
SYMBOL = {'VDS':'vds_max_V','VGS':'vgs_max_V','ID':'id','IDM':'idm_A','Ptot':'pd','Tj':'tj_max_C','IS':'is_A','ISM':'ism_A','EDS(AL)S':'eas_J','IDS(AL)S':'ias_A','IAS':'ias_A','VDGR':'','VDGS':'','Tstg':'','Tamb':'','Tsld(M)':'','VESD':'','dV/dt':'',
          'Rth(j-a)':'ja','Rth(j-mb)':'theta_jc_K_W','Rth(j-sp)':'theta_jl_K_W','V(BR)DSS':'bvdss_V','VGSth':'vgs_th_V','VGS(th)':'vgs_th_V','IDSS':'idss','IGSS':'igss_nA','RDSon':'rds','gfs':'gfs_S','yfs':'gfs_S','|yfs|':'gfs_S','|Yfs|':'gfs_S','RG':'rg_ohm',
          'QG(tot)':'qg','QGS':'qgs_nC','QGD':'qgd_nC','Qoss':'qoss_nC','Ciss':'ciss_pF','Coss':'coss_pF','Crss':'crss_pF','td(on)':'td_on_ns','tr':'tr_ns','td(off)':'td_off_ns','tf':'tf_ns','ton':'','toff':'','VSD':'body_diode_vf_V','trr':'trr_ns','Qr':'qrr_nC','VGSpl':'vgs_plateau_V','VGS(pl)':'vgs_plateau_V'}


def table(pdf,page):
    """Rows of a page: dict(sym, param, cond, note, min, typ, max as printed, unit, line)."""
    ws = F.words(str(pdf),page)
    ls = F.lines(ws)
    out,cols,cond,loose = [],None,None,[]
    part,pend = '',None
    for y,l in ls:
        t = [w[4] for w in l]
        low = [x.lower() for x in t]
        if 'symbol' in low and 'unit' in low and 'max' in low:
            cols = {h:l[low.index(h)] for h in HEAD if h in low}
            cond = None
            continue
        if not cols or 'conditions' not in cols:
            continue
        if all(re.fullmatch(r'\[\d\](\[\d\])*',x) for x in t) and cols['conditions'][0]<l[0][0]<cols['unit'][0]:       # a note mark a little off its line
            loose += [(y,x) for x in t]
            continue
        if any(re.fullmatch(r'\[\d\]',x) for x in t) and l[0][0]>cols['symbol'][0]+20 and not any(VALUE.fullmatch(w[4]) or w[4]=='-' for w in l if w[0]>cols['min' if 'min' in cols else 'max'][0]-22):
            loose += [(y,w[4]) for w in l if re.fullmatch(r'\[\d\]',w[4])]
            l = [w for w in l if not re.fullmatch(r'\[\d\]',w[4])]
            t = [w[4] for w in l]
        if re.match(r'\[\d\]|(Fig\.? |All information|Product data|\(1\))',' '.join(t)) and l[0][0]<cols['conditions'][0]-3 or '©' in t:
            cols = None
            continue
        edge = cols['min' if 'min' in cols else 'max']
        c0,v0,u0 = cols['conditions'][0]-3,edge[0]-22,cols['unit'][0]-8
        side = {k:[w for w in l if a<=w[0]<b] for k,a,b in (('sym',0,cols['parameter'][0]-3),('param',cols['parameter'][0]-3,c0),('cond',c0,v0),('val',v0,u0),('unit',u0,1e9))}
        note = [w for w in side['cond'] if re.fullmatch(r'\[\d\](\[\d\])*',w[4])]
        side['cond'] = [w for w in side['cond'] if w not in note]
        vals = {}
        for w in side['val']:
            if re.fullmatch(r'\[\d\](\[\d\])*',w[4]):
                note.append(w)
                continue
            h = min((k for k in ('min','typ','max') if k in cols),key=lambda k:abs((cols[k][0]+cols[k][2])/2-(w[0]+w[2])/2))
            if VALUE.fullmatch(w[4]):
                vals[h] = w[4].lstrip('+±')
            elif w[4]!='-':
                side['cond'].append(w)
        text = ' '.join(w[4] for w in side['cond'])
        if (bare := re.sub(r'\s*(see )?Fig(ure|\.)? ?\d+(( and|,) \d+)*;?','',text).strip())!=text:       # a condition ends with the figure it names
            text = bare.rstrip('; ')
            if not text and cond:
                cond['text'] = cond['text'].rstrip('; ')
        dashes = sum(w[4]=='-' for w in side['val'])
        if t[:2]==['Per','transistor'] or t[:2]==['Per','device']:
            part,pend = f'per {t[1]}',None
            continue
        start = bool(vals or dashes>1)
        if start and out and not side['sym'] and side['param'] and not text and not vals:
            start = False
        if side['sym'] and side['cond'] and not start and '=' in text:         # the symbol stands with a common condition above the rows of values
            pend,cond = dict(sym=''.join(w[4] for w in side['sym']),text=text+' ; ',param=' '.join(w[4] for w in side['param']),note=''.join(w[4] for w in note),n=0),None
            continue
        if side['sym'] and side['param'] and not text and not start and not dashes and not side['unit'] and ''.join(w[4] for w in side['sym']) in SYMBOL:         # the symbol alone, its conditions and values below
            pend,cond = dict(sym=''.join(w[4] for w in side['sym']),text='',param=' '.join(w[4] for w in side['param']),note=''.join(w[4] for w in note),n=0),None
            continue
        if side['sym'] and start:
            pend = None
        if pend and not side['sym'] and not start and text and not pend['text'] and cond is None:
            pend['text'] = text+' ; '
            continue
        if pend and start and not side['sym']:
            pend['n'] += 1
            if re.search('V ?GS ?=',text) and re.search('V ?GS ?=',pend['text']):          # a full condition of its own
                pend['text'] = ''
            cond = dict(text=pend['text']+text)
            text = ''
        if text:
            if cond is not None and (cond['text'].rstrip().endswith((';',',','=')) or not start):
                cond['text'] += ' '+text
            elif start or cond is None:
                cond = dict(text=text)
        elif start and side['sym'] and out and out[-1]['limit']:
            cond = dict(text='')
        if start:
            sym = pend['sym'] if pend else ''.join(w[4] for w in side['sym'])
            out.append(dict(page=page,y=y,part=part,sym=sym or (out[-1]['sym'] if out else ''),named=bool(sym),param=' '.join(w[4] for w in side['param']),cond=cond or dict(text=''),note=''.join(w[4] for w in note) or (pend['note'] if pend else ''),unit=''.join(w[4] for w in side['unit']),
                            limit='typ' not in cols,line=' '.join(t),**vals))
        elif side['param'] and out:
            out[-1]['param'] += ' '+' '.join(w[4] for w in side['param'])
    for y,x in loose:
        r = min(out,key=lambda r:abs(r['y']-y),default=None)
        if r and abs(r['y']-y)<7:
            r['note'] += x
    return out


def feet(pdf,pages):
    """{(page, number): text} of the notes [1], [2] ... under the tables."""
    out = {}
    for p in pages:
        last = None
        for _,l in F.lines(F.words(str(pdf),p),4.):
            t = ' '.join(w[4] for w in l)
            m = re.match(r'\[(\d)\]\s+([A-Z].*)',t)
            if m:
                last = p,m[1]
                out[last] = m[2]
            elif last and out[last].endswith((',','and','for','of','standard')) :
                out[last] += ' '+t
            else:
                last = None
    return out


def board(text):
    """The mounting of a footnote in the words of the records."""
    if re.search('standard footprint|minimum footprint',text):
        return 'standard footprint','min_pad'
    m = re.search(r'(?:mounting pad for (?:the )?drain|drain mounting pad)\s*(?:of\s*)?([\d.]+) ?cm|([\d.]+) ?cm\s?2? (?:drain )?mounting pad',text)
    if m:
        return f'{m[1] or m[2]} cm2 drain pad'+(', 4-layer' if re.search('(?i)4-layer|four layer',text) else ''),'board'
    return None,None


def conditions(text):
    c = F.condition(re.sub(r' ?(/dt ?= ?)-?',r'\1',text.replace(';',' ;')).replace('Tamb','Ta'))
    m = re.search(r'V\s*DS\s*=\s*V\s*GS|V\s*GS\s*=\s*V\s*DS',text)
    if m:
        c['same'] = True
    return c


def draft(pdf,pages):
    R = [r for p in pages for r in table(pdf,p)]
    limits = next(((p,y) for p in pages for y,l in F.lines(F.words(str(pdf),p)) if re.search(r'\bLimiting values$',' '.join(w[4] for w in l)) and l[0][0]<120),(0,0))
    R = [r for r in R if (r['page'],r['y'])>limits]        # the quick reference table repeats values
    notes = feet(pdf,pages)
    out,left,seen = [],[],{}
    def put(key,r,cond):
        if r['part']=='per device' and key.startswith(('pd_','theta_')):
            key = re.sub('^(pd|theta_j.)',r'\1_device',key)
        lo,ty,hi = (r.get(k,'') for k in ('min','typ','max'))
        u = F.UNIT.get(r['unit'].strip('.')) or F.UNIT.get(r.get('unit_up',''))
        end = re.search(r'_(K_W|[A-Za-z]+)$',key)[1]
        if u is None or u[0]!=F.DIMENSION[end]:
            left.append(f"p. {r['page']} unit {r['unit']!r}: {r['line']}")
            return
        if key in seen:
            left.append(f"p. {r['page']} second {key}: {r['line']}")
            return
        seen[key] = r
        if r['part'] and key.split('_')[0] in ('id','pd','theta','idm','is','ism'):
            cond += ', '+r['part']
        if key.startswith(('id','pd','is','idm','vds','vgs_max','eas','ias','ism')):
            lo = '' if not (key=='vgs_max_V' and lo) else lo
            hi = hi or r.get('min','')
        clean = lambda v:v if key in ('vgs_max_V','tj_max_C') else v.lstrip('-')
        lo,ty,hi = clean(lo),clean(ty),clean(hi)
        if key not in ('vgs_max_V','tj_max_C') and lo and hi and float(lo)>float(hi):
            lo,hi = hi,lo
        out.append(f"{key}|{r['page']}|{lo}/{ty}/{hi}|{F.g(round(u[1]/F.BASE[end],12))}|{cond}")
    for i,r in enumerate(R):                       # a unit is printed once for a group
        if not r['unit'] and i:
            r['unit'] = R[i-1]['unit']
    rds = [r for r in R if SYMBOL.get(r['sym'])=='rds']
    drives = [conditions(r['cond']['text']).get('VGS') for r in rds if conditions(r['cond']['text']).get('T',('j',25))[1]==25]
    gates = [r for r in R if SYMBOL.get(r['sym'])=='qg']
    qv = [conditions(r['cond']['text']).get('VGS') for r in gates]
    main = 4.5 if 4.5 in drives and (4.5 in qv or max(d or 0 for d in drives)==4.5) else max((d or 0 for d in drives),default=0)
    for r in R:
        kind,text = SYMBOL.get(r['sym']),r['cond']['text']
        c = conditions(text)
        letter,t = c.get('T',(None,None))
        where = {'a':'TA','sp':'TSP','mb':'TC','j':'TJ','c':'TC'}.get(letter,'T')
        short = re.search(r't(?:p)?\s*<\s*(\d+) ?s(?![a-z])',text)
        if kind in ('id','pd') and t is None:
            left.append(f"p. {r['page']} no temperature: {r['line']}")
            continue
        note = lambda n:notes.get((r['page'],n)) or notes.get((r['page']+1,n),'')           # a table's notes may stand on the next page
        mount,small = next((board(note(n)) for n in re.findall(r'\d',r['note']) if board(note(n))[0]),(None,None))
        silicon = r['note'] and any('package' in note(n).lower() and 'limit' in note(n).lower() for n in re.findall(r'\d',r['note']))
        temp = f'{where} {F.g(t)} C' if t is not None else None
        if not kind or not (r.get('min') or r.get('typ') or r.get('max')):
            if kind is None or kind:
                left.append(f"p. {r['page']} {r['line']}")
            continue
        extra = f', {mount}' if mount else ''
        vg = f", VGS {F.g(c['VGS'])} V" if 'VGS' in c else ''
        if kind=='vds_max_V':
            m = re.search(r'(\d+)\s*°C\s*[<≤]\s*T\s*j\s*[<≤]\s*(\d+)',text) or re.search(r'T\s*j\s*[=<>≥≤]*\s*(\d+)\s*°C\s*(?:;|<|to)?.*?(\d+)\s*°C',text)
            put(kind,r,temp and (f'TJ {m[1]} to {m[2]} C' if m and letter=='j' else temp) or (f'TJ {m[1]} to {m[2]} C' if m else '') or text.replace('°','') or 'drain-source voltage')
        elif kind=='vgs_max_V':
            if not r['limit']:
                left.append(f"p. {r['page']} {r['line']}")
            else:
                put(kind,r,re.sub(r'T ?amb ?= ?','TA ',re.sub(r'\s*°C',' C',text)) or 'gate-source voltage')
        elif kind=='id':
            if where=='TC' or where=='TSP':
                key = 'id_A' if t==25 and where=='TC' else f'id_tc{F.g(t)}_A' if where=='TC' else f'id_tsp{F.g(t)}_A'
            else:
                key = 'id_A' if t==25 else f'id_{F.g(t)}C_A'
                if key in seen and small and not short:
                    key = key.replace('_A','_'+small+'_A')
            if short:
                key = key.replace('_A',f'_{short[1]}s_A')
            put(key,r,f'continuous, {temp}{vg}'+(f', t < {short[1]} s' if short else '')+extra+(', package limited' if silicon else ''))
        elif kind=='pd':
            key = 'pd_tc25_W' if where=='TC' and t==25 else 'pd_tsp25_W' if where=='TSP' and t==25 else 'pd_W' if t==25 else f'pd_{F.g(t)}C_W'
            if short:
                key = key.replace('_W',f'_{short[1]}s_W')
            elif key in seen and small and where=='TA':
                key = key.replace('_W','_'+small+'_W')
            put(key,r,f'{temp}'+(f', t < {short[1]} s' if short else '')+extra)
        elif kind=='idm_A':
            put(kind,r,'pulsed'+(f', {temp}' if temp else '')+(', up to 10 us' if re.search('tp ?[<=] ?10 ?u',text) else ''))
        elif kind in ('is_A','ism_A'):
            put(kind,r,('continuous' if kind=='is_A' else 'pulsed')+' body diode current'+(f', {temp}' if temp else '')+extra)
        elif kind in ('eas_J','ias_A'):
            put(kind,r,'single pulse'+(f", ID {F.g(c['ID'])} A" if 'ID' in c and kind=='eas_J' else ''))
        elif kind=='tj_max_C':
            put(kind,r,'junction temperature')
        elif kind=='ja':
            key = f'theta_ja_{short[1]}s_K_W' if short else 'theta_ja_K_W'
            m = small or ('min_pad' if re.search('minimum footprint|standard footprint',text) else None)
            if key in seen and m:
                key = f'theta_ja_{m}_K_W'
            put(key,r,'junction to ambient'+(f', t < {short[1]} s' if short else '')+(extra or (', '+m2 if (m2 := re.search('(minimum|standard) footprint',text)) and (m2 := m2[0]) else ', '+text if text and not short and text!='in free air' else '')))
        elif kind in ('theta_jc_K_W','theta_jl_K_W'):
            put(kind,r,'junction to mounting base' if kind=='theta_jc_K_W' else 'junction to solder point')
        elif kind in ('bvdss_V','vgs_th_V'):
            if t in (None,25):
                put(kind,r,F.said(c,('VGS','ID')) if kind=='bvdss_V' else ('VDS = VGS, ' if c.get('same') else '')+F.said(c,('ID',)))
        elif kind=='idss':
            put('idss_uA' if t in (None,25) else f'idss_{F.g(t)}C_uA',r,F.said(c,('VDS','VGS'))+('' if t in (None,25) else f', TJ {F.g(t)} C'))
        elif kind=='igss_nA':
            if kind in seen:                       # both signs, or a lower voltage
                left.append(f"p. {r['page']} second {kind}: {r['line']}")
            else:
                put(kind,r,F.said(c,('VGS','VDS')))
        elif kind=='rds':
            hot = '' if t in (None,25) else f'{F.g(t)}C_'
            put('rds_on_'+('' if c.get('VGS')==main else F.volts(c.get('VGS',0))+'_')+hot+'mohm',r,F.said(c,('VGS','ID'))+f', TJ {F.g(t or 25.)} C')
        elif kind=='qg' and c.get('ID')==0:
            left.append(f"p. {r['page']} {r['line']}")
        elif kind=='qg':
            put('qg_nC' if c.get('VGS')==main or len(gates)==1 or main not in qv and not any(k.startswith('qg') for k in seen) else f"qg_{F.volts(c.get('VGS',0))}_nC",r,F.said(c,('VDS','ID','VGS')))
        elif kind in ('qgs_nC','qgd_nC'):
            put(kind,r,F.said(c,('VDS','ID','VGS')))
        elif kind in ('ciss_pF','coss_pF','crss_pF'):
            put(kind,r,F.said(c,('VDS','VGS','f')))
        elif kind in ('td_on_ns','tr_ns','td_off_ns','tf_ns'):
            put(kind,r,F.said(c,('VDS','VGS','ID','RL','RG')))
        elif kind=='body_diode_vf_V':
            put(kind,r,F.said(c,('IS','VGS'))+', TJ 25 C')
        elif kind in ('trr_ns','qrr_nC'):
            put(kind,r,F.said(c,('IS','didt','VGS','VR','VDS')).replace('IS ','IF '))
        elif kind=='gfs_S':
            put(kind,r,F.said(c,('VDS','ID')))
        elif kind=='rg_ohm':
            put(kind,r,F.said(c,('f',)) or 'no condition stated')
        elif kind=='qoss_nC':
            put(kind,r,F.said(c,('VDS','VGS')))
        elif kind=='vgs_plateau_V':
            put(kind,r,F.said(c,('VDS','ID')))
    return out,left


if __name__=='__main__':
    for f in sys.argv[2:]:
        a,b = (int(x) for x in sys.argv[1].split('-'))
        rows_,rest = draft(f,range(a,b+1))
        print('==',f,*rows_,*('   left '+x for x in rest),sep='\n')
