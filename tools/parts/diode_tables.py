# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Data-sheet tables of diode makers whose sheets all follow one template, turned into the rows partgen_onsemi_diode.py declares.

nexperia(pdf) reads the limiting values, thermal and characteristics tables of a Nexperia Schottky or switching diode:
{'rows': declared rows, 'vf'|'ir'|'cj': figure descriptions, 'ambient', 'revision', 'skipped': table lines no rule took}.
Every number is checked again against its page by partgen_fet.declared, and the skipped lines are printed by the caller.
"""
import re
from functools import lru_cache

import figauto
import figvec

UNITS = {'V':1,'mV':1e-3,'A':1,'mA':1e-3,'µA':1e-6,'μA':1e-6,'nA':1e-9,'pA':1e-12,'pF':1,'ns':1,'ps':1e-3,'µs':1e3,'μs':1e3,'°C':1,'K/W':1,'W':1,'mW':1e-3,'nC':1,'pC':1e-3}
NUM = r'[-−–+]?\d+(?:\.\d+)?'
VALUE = rf'(?:-|{NUM})'


@lru_cache(maxsize=64)
def text(pdf,page):
    return figvec._tool('pdftotext','-layout','-f',str(page),'-l',str(page),str(pdf),'-')


def pages(pdf):
    return int(re.search(r'Pages:\s+(\d+)',figvec._tool('pdfinfo',str(pdf)))[1])


def _table(body,columns,indent,sym=''):
    """[(symbol, parameter, condition, notes, values, unit)] of a table whose header names `columns` value columns. sym: the
    quantity the first rows belong to, for a table that runs on from the page before."""
    out,skipped = [],[]
    who = last = ''
    more = False                # the lines after a row still belong to it
    for line in body:
        line = line.replace('−','-').rstrip()
        if not line.strip():
            continue
        m = re.match(rf'^(.*?)\s*((?:\[\d\]\s*)*)\s+({VALUE})\s+({VALUE})\s+'+(rf'({VALUE})\s+' if columns==3 else '()')+r'(\S+)$',line)
        if m and m[6] not in UNITS:
            skipped.append('unit not known: '+re.sub(r'\s+',' ',line.strip()))
            m = None
        left = re.split(r'\s{2,}',(m[1] if m else line).strip())
        first = left[0]
        s = re.match(r'(VRRM|VR|VF|VFRM|V\(BR\)R|IF\(AV\)|IF|IFRM|IFSM|IR|IRM|Cd|trr|Qrr|Qr|Ptot|Tj|Tamb|Tstg|Rth\(j-a\)|Rth\(j-sp\)|Rth\(j-t\)|PRSM|VRMS|VR\(RMS\)|VESD|dV/dt)(?:\s|$)',first)
        if s and len(line)-len(line.lstrip())<indent+6:
            sym,who,last,more = s[1],'','',False
            left = [first[len(sym):].strip()]*bool(first[len(sym):].strip())+left[1:]
        cond = [w for w in left if re.search(r'[=≤]|square|sine|pulse|°C|µs|per di|^MHz|^R[LG]|free air|to IR|IR\(|measured|^\d',w)]
        words = [w for w in left if w not in cond]
        name = re.search(r'\b(PMEG\d\w+|BA[STV]\d\w+|RB\d\w+|1PS\w+)\b',' '.join(words))
        if name:
            who = name[1]
        if cond and not m and not more:
            last = (last+' '+' '.join(cond)).strip()
        if m:
            out.append([sym,' '.join(words),(last+' '+' '.join(cond)).strip() if not more else ' '.join(cond) or last,re.findall(r'\[(\d)\]',m[2]),m.groups()[2:5] if columns==3 else (m[3],'-',m[4]),m[6],who])
            last,more = out[-1][2],True
        elif more and len(re.findall(r'(?<![=≤] )\b\d+(?:\.\d+)?(?=\s|$)',line))<4:
            out[-1][2] += ' '+' '.join(cond)
            out[-1][1] += ' '+' '.join(words)
    return out,skipped


def _amps(text,name):
    m = re.search(rf'{name}\s*=\s*(-?{NUM})\s*([mµμn]?[AV])\b',text)
    return (m[1],m[2]) if m else None


def _tag(value,unit):
    """vf_0A5_V, vf_100mA_V as in the finished records."""
    return value.replace('.',{'A':'A','mA':'m','uA':'u','V':'V'}[unit]) if '.' in value else value+unit


def nexperia(pdf,part=None,rated=None,vr=None):
    """rated: the forward current (A) whose voltage becomes vf_V; None takes the largest measured at 25 C.
    part: the type name whose rows count where a sheet lists several."""
    n = pages(pdf)
    rows,skipped,head = [],[],{}
    foot = {}
    raw,kind = [],None
    for page in range(1,n+1):
        body = text(pdf,page).splitlines()
        for h in [j for j,l in enumerate(body) if re.search(r'Symbol.*Conditions.*Min',l)]:
            title = next((m for l in body[max(h-6,0):h][::-1] if (m := re.search(r'^\s*Table \d+\.?\s+(Limiting|Thermal|Characteristics)?',l))),None)
            kind = title[1] if title else kind         # a table that runs over the page repeats its heading only
            if kind is None:
                continue
            end = next((j for j in range(h+1,len(body)) if re.search(r'^\s*\[1\]\s+[A-Z][a-z]|All information|^\s*Fig|^\s*Table \d|aaa\d|mhc|mld|006aa|^\s*\d+\.\s+[A-Z]',body[j])),len(body))
            notes = {}
            for j in range(end,min(end+25,len(body))):
                if notes and re.match(r'\s*(?:Table )?\d+\.\s+[A-Z]',body[j]):
                    break
                m = re.match(r'\s*\[(\d)\]\s+([A-Z][a-z].*)',body[j])
                if m:
                    notes[m[1]] = m[2]
                elif notes and body[j].strip() and not re.search(r'All information|Fig',body[j]):
                    notes[max(notes)] += ' '+body[j].strip()
            cols = 3 if 'Typ' in body[h] else 2
            read,odd = _table(body[h+1:end],cols,body[h].find('Symbol'),'' if title or not raw else raw[-1][2])
            skipped += [f'p. {page} {o}' for o in odd if re.search(r'\d\s+\S+$',o)]
            for r in read:
                if part and r[-1] and r[-1]!=part:
                    skipped.append(f'p. {page} {r[0]} of {r[-1]}')
                    continue
                raw.append((kind,page,*r[:-1],notes))
    out = {}
    def put(key,page,values,factor,cond):
        if key in out:
            return False
        lo,typ,hi = ('' if v=='-' else v.replace('−','-').replace('–','-') for v in values)
        out[key] = f'{key}|{page}|{lo}/{typ}/{hi}|{factor:g}|{cond.strip(", ")}'
        return True
    temp = lambda c:(re.search(rf'T(?:j|amb)\s*=\s*({NUM})\s*°C',c) or [0,'25'])[1]
    def clean(c):
        c = re.sub(r'\s+',' ',c.replace('δ','duty').replace('°C','C').replace('µs','us').replace('≤','up to').replace('tp <','tp below').replace(' ,',',').replace(' = ',' ').replace(';',',')).strip(' ,')
        return re.sub(r'T ?j\(init\)','Tj before',re.sub(r'\bT ?sp\b','solder point',re.sub(r'\bT ?amb\b','ambient',c)))
    forward = [r for r in raw if r[2]=='VF' and temp(r[4]) in ('25',) and _amps(r[4],'IF')]
    amp = lambda a:float(a[0])*UNITS[a[1]]
    if not forward:
        raise ValueError(f'no forward voltage rows: {raw[:3]}')
    top = rated or max(amp(_amps(r[4],'IF')) for r in forward)
    tested = [float(_amps(r[4],'VR')[0]) for r in raw if r[2]=='IR' and temp(r[4])=='25' and _amps(r[4],'VR')]
    volts = vr or max(tested or [0])
    recovery = ''
    for kind,page,sym,par,cond,ref,values,unit,notes in raw:
        said,ok = clean(cond),True
        where = ' '.join(notes.get(x,'') for x in ref)
        k = UNITS[unit]
        t = temp(cond)
        if kind=='Limiting':
            if sym in ('VR','VRRM'):
                have = 'vrrm_V' in out
                ok = put('vrrm_V' if sym=='VRRM' or not any(r[2]=='VRRM' for r in raw) else 'vr_dc_V',page,values,k,'repetitive peak' if sym=='VRRM' else 'reverse voltage'+('' if any(r[2]=='VRRM' for r in raw) else ('; the sheet gives no separate repetitive rating'))+(', Tj 25 C' if 'Tj = 25' in cond else ', Tamb 25 C' if 'Tamb = 25' in cond else ''))
            elif sym=='IF(AV)':
                ok = 'Tsp' in cond and put('if_avg_A',page,values,k,said) or 'Tsp' not in cond and not any(r[2]=='IF(AV)' and 'Tsp' in r[4] for r in raw) and put('if_avg_A',page,values,k,'average, '+said)
            elif sym=='IF':
                ok = put('if_dc_A' if any(r[2]=='IF(AV)' for r in raw) else 'if_avg_A',page,values,k,('DC, ' if any(r[2]=='IF(AV)' for r in raw) else 'forward current; no average rating is given, ')+said)
            elif sym=='IFRM':
                ok = put('ifrm_A',page,values,k,said or 'repetitive peak; the sheet gives no pulse condition')
            elif sym=='IFSM':
                m = re.search(rf'tp\s*[=<≤]\s*({NUM})\s*(ms|µs|μs|s)\b',cond)
                ok = put('ifsm_A',page,values,k,said) or bool(m) and put(f'ifsm_{m[1].replace(".","m")}{m[2].replace("µ","u").replace("μ","u")}_A',page,values,k,said)
            elif sym=='Ptot':
                plain = 'standard footprint' in where and 'eramic' not in where or not ref
                ok = plain and put('pd_W',page,values,k,said+(', FR4 board, standard footprint' if ref else ''))
            elif sym=='Tj':
                ok = put('tj_max_C',page,values,k,'junction')
            else:
                ok = sym in ('Tamb','Tstg')
        elif kind=='Thermal':
            if sym in ('Rth(j-sp)','Rth(j-t)'):
                ok = put('theta_K_W',page,values,k,'junction to solder point' if sym=='Rth(j-sp)' else 'junction to tie-point')
            elif sym=='Rth(j-a)':
                small = 'standard footprint' in where and 'eramic' not in where
                pad = re.search(r'cathode (\d) ?cm|copper clad 10 x (1)0 mm',where)
                ok = small and put('theta_ja_min_pad_K_W',page,values,k,'junction to ambient, FR4 board, standard footprint') or bool(pad) and 'eramic' not in where and put('theta_ja_K_W',page,values,k,f'junction to ambient, FR4 board, {pad[1] or pad[2]} cm2 {"cathode pad" if pad[1] else "copper"}')
            else:
                ok = False
        else:
            i,v = _amps(cond,'IF'),_amps(cond,'VR')
            hot = '' if t=='25' else f'_{t}C' if float(t)>0 else f'_m{t[1:]}C'
            pulsed = ', pulsed' if 'pulse' in cond or 'tp' in cond else ''
            if sym=='VF' and i:
                u = i[1].replace('µ','u').replace('μ','u')
                key = 'vf_V' if t=='25' and abs(amp(i)-top)<1e-9 else 'vf'+('' if abs(amp(i)-top)<1e-9 else '_'+_tag(i[0],u))+hot+'_V'
                ok = put(key,page,values,k,f'IF {i[0]} {u}, {t} C{pulsed}')
            elif sym=='IR' and v:
                key = 'ir_uA' if t=='25' and float(v[0])==volts else 'ir'+('' if float(v[0])==volts else '_'+_tag(v[0],'V'))+hot+'_uA'
                ok = put(key,page,values,round(k*1e6,9),f'VR {v[0]} V, {t} C{pulsed}')
            elif sym=='Cd' and v:
                first = 'cj_pF' not in out
                ok = put('cj_pF' if first else f'cj_{_tag(v[0],"V")}_pF',page,values,k,f'VR {v[0]} V, 1 MHz')
            elif sym=='trr':
                recovery = said
                ok = put('trr_ns',page,values,k,re.sub(r', (?:ambient|Tj) 25 C','',said))
            elif sym in ('Qrr','Qr'):
                ok = put('qrr_nC',page,values,k,'recovered charge, '+re.sub(r', (?:ambient|Tj) 25 C','',said or recovery))
            elif sym=='IRM' and unit in ('A','mA'):
                ok = put('irm_A',page,values,k,'peak reverse recovery current, '+re.sub(r', (?:ambient|Tj) 25 C','',said or recovery))
            elif sym=='VFRM':
                ok = put('vfr_V',page,values,k,'peak forward recovery, '+re.sub(r', (?:ambient|Tj) 25 C','',said))
            elif sym=='V(BR)R':
                ok = put('v_br_V',page,values,k,said)
            else:
                ok = False
        if not ok:
            skipped.append(f'p. {page} {sym} {par.strip()[:30]} | {cond[:90]} | {where[:70]} | {" ".join(values)} {unit}')
    if 'theta_K_W' not in out:
        ja = out.get('theta_ja_min_pad_K_W') or out.get('theta_ja_K_W')
        if ja:
            out['theta_K_W'] = re.sub(r'^theta_ja\w*_K_W','theta_K_W',ja)+'; no junction-to-lead value'
    got = dict(rows='\n'.join(out.values()),skipped=skipped,amb={},labels={},fit=(top/10,top))
    m = re.search(r'General description\s+(.*?)(?:,? (?:encapsulated|in a|in an|with)\b)',' '.join(text(pdf,1).split()))
    got['kind'] = m[1].strip(' ,') if m else ''
    for name,cap in (('vf',r'Forward current as a function'),('ir',r'Reverse current as a function of rev'),('cj',r'Diode capacitance as a function')):
        spots = [p for p in range(1,n+1) if re.search(cap,text(pdf,p))]
        if len(spots)!=1:
            got[name+'_problem'] = f'caption on pages {spots}'
            continue
        page, = spots
        got['labels'][cap] = f'Fig. {re.search(rf"Fig[. ]+(\d+)[. ]+{cap}",text(pdf,page))[1]} {cap}'
        frame,below,left = figauto.locate(pdf,page,cap)
        x0,y0,x1,y1 = frame
        words = figvec._words(str(pdf),page)
        legend = []
        for w in words:
            if re.fullmatch(r'\(\d\)',w[2]) and x0-25<w[0]<x1 and y1+8<w[1]<y1+110:
                row = ' '.join(q[2] for q in sorted((q for q in words if abs(q[1]-w[1])<5 and w[4]<q[3]<w[4]+75),key=lambda q:q[3]))
                m = re.search(rf'T\s*(j|amb)?\s*(?:amb|j)?\s*=\s*([-−–]?\s?\d+)',row)
                if m:
                    legend.append((w[2],int(re.sub(r'[−–]','-',m[2]).replace(' ','')),'Tamb' if 'amb' in row else 'Tj'))
        unit = next((w[2].strip('()') for w in words if re.fullmatch(r'\(([mµμn]?A|pF)\)',w[2]) and x0-32<w[0]<x0 and y0-5<w[1]<y1),None)
        if name=='cj':
            under = ' '.join(w[2] for w in words if x0-25<w[0]<x1+25 and y1+18<w[1]<y1+60)
            got['amb']['cj'] = 'Tamb' if re.search(r'T ?amb',under) else 'Tj' if re.search(r'T ?j\b',under) else 'T'
            got['cj'] = (page,cap,None)
            continue
        temps = [t for _,t,_ in legend]
        if not legend or len(set(temps))!=len(temps):
            got[name+'_problem'] = f'legend {legend}'
            continue
        got['amb'][name] = legend[0][2]
        k = UNITS[unit]*(1 if name=='vf' else 1e6)
        got[name] = (page,cap,sorted(temps,reverse=name=='vf'),float(f'{k:g}'),None)
    m = re.search(r'\n\s*(Rev\. ?\d+[^\n]{0,30}|\d{1,2} \w+ 20\d\d)\s+(?:Product|\n)',text(pdf,1))
    got['revision'] = re.sub(r'\s+',' ',m[1]).strip() if m else None
    return got
