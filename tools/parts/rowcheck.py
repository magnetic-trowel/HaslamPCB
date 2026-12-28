# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rows of a MOSFET entry against the tables of the sheet by place: the numbers must stand on one line, each under its own
heading (Min, Typ, Max), no further number may stand in that line under those headings, and the numbers of the condition
must be printed near the line. What does not fit is reported for review by eye; merged cells and wrapped lines give false reports.
"""
import re

import figvec

HEAD = dict(min=r'(?i)min\.?$|minimum$',typ=r'(?i)typ\.?$|typical$',max=r'(?i)max\.?$|maximum$|values?$|ratings?$|limits?$')
NUMBER = r'[-+±]?\d+(?:\.\d+)?$|[-+±]?\.\d+$'
SYMBOL = {'vgs_th':r'V ?GS ?\(? ?(th|TH)|threshold','rds_on':r'R ?DS|resistance','ciss':r'C ?iss|input cap','coss':r'C ?oss|output cap','crss':r'C ?rss|reverse trans','qgs_n':r'Q ?gs|gate.{0,6}source ch','qgd_n':r'Q ?gd|gate.{0,12}drain|miller',
          'qg_':r'Q ?g|total gate','td_on':r'on|t ?d','td_off':r'off|t ?d','trr':r't ?rr|recovery time','qrr':r'Q ?rr|recovery charge','rg_ohm':r'R ?g|gate resist','gfs':r'g ?FS|transcond','igss':r'I ?GSS|leakage','idss':r'I ?DSS|leakage|zero',
          'bvdss':r'BV|V ?\(BR\)|breakdown','body_diode':r'V ?SD|V ?F|forward|diode','theta':r'R|thermal','eas':r'E ?AS|avalanche','iar':r'avalanche|I ?A','pd_':r'P|dissipation','tj':r'T|temperature'}

RATING = r'(vds_max|vgs_max|idm?_|pd_|tj_|theta|eas|ias|ear|is_|ism)'


def clean(t):
    return t.replace('−','-').replace('–','-').replace('＋','+').replace(',','').strip('()<>≤≥=;:VAWnCpFmΩ')


def lines(words):
    """Words (x0, y0, text) in lines: [(y, [(x, text)])]."""
    out = []
    for w in sorted(words,key=lambda w:(w[1],w[0])):
        if out and abs(out[-1][0]-w[1])<3.2:
            out[-1][1].append(w)
        else:
            out.append((w[1],[w]))
    return out


def tables(words):
    """Headings of one page: [(y, {min/typ/max: x})], the top one first."""
    out = []
    for y,ws in lines(words):
        at = {}
        for w in ws:
            for k,r in HEAD.items():
                if re.match(r,w[2]):
                    at.setdefault(k,w[0])
        if ('typ' in at and 'max' in at) or ('min' in at and 'max' in at):
            out.append((y,at))
    return out


def check(pdf,rows):
    """[(key, what does not fit)] for the rows `key|page|min/typ/max|factor|condition` of an entry."""
    out,read = [],{}
    for line in rows.splitlines():
        if line.count('|')<4:
            continue
        key,page,value,_,cond = line.split('|',4)
        if page not in read:
            words = figvec._words(str(pdf),int(page))
            read[page] = (words,tables(words),lines(words))
        words,heads,rows_ = read[page]
        mine = dict(zip(('min','typ','max'),value.split('/') if '/' in value else ('','',value)))
        mine = {k:float(clean(v).lstrip('±+-') or 'nan') for k,v in mine.items() if v}
        if not heads:
            continue
        best = None
        for y,ws in rows_:
            head = next((h for h in reversed(heads) if h[0]<y),None)
            if not head:
                continue
            at = {}
            left = min(head[1].values())-22
            for w in ws:
                t = clean(w[2])
                if w[0]>left and re.match(NUMBER,t):
                    k = min(head[1],key=lambda k:abs(head[1][k]-w[0]))
                    if abs(head[1][k]-w[0])<32:
                        at.setdefault(k,abs(float(t.lstrip('±+'))))
            if not at:
                continue
            hit = sum(at.get(k)==v for k,v in mine.items())
            extra = [k for k in at if k not in mine]
            wrong = [k for k,v in mine.items() if at.get(k)!=v]
            near = ' '.join(w[2] for w in words if abs(w[1]-y)<(75 if re.match('t[drf]|q|r|c',key) else 48))      # merged cells; some sheets print the condition behind the values
            sym = next((r for k,r in SYMBOL.items() if key.startswith(k)),None)
            other = bool(sym) and not re.search('(?i)'+sym,' '.join(w[2] for w in words if abs(w[1]-y)<30))
            numbers = [round(abs(float(x))*u,6) for x in re.findall(r'\d*\.?\d+',near.replace(',','')) for u in (1,.001)]
            lost = [x for x in re.findall(r'(?:VDS|VGS|ID|RG|IF|IS|VDD|di/dt|RL) (\d+(?:\.\d+)?)',cond) if float(x) not in numbers and x!='0']
            score = (hit*3-2*len(extra)-3*len(wrong)-2*other-len(lost))
            if hit and (best is None or score>best[0]):
                best = (score,wrong,extra,other,lost,at,y)
        if best is None and re.match(RATING,key):       # a table of ratings has one column under another heading
            continue
        if best is None:
            out.append((key,f'p. {page}: no line with {value} under the headings'))
        elif best[1] or best[2] or best[3] or best[4]:
            _,wrong,extra,other,lost,at,y = best
            out.append((key,f'p. {page} {value}'+(f'; line has {at}' if wrong or extra else '')+('; another symbol' if other else '')+(f'; {", ".join(lost)} of "{cond}" not near' if lost else '')))
    return out
