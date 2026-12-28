# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One meaning per key: moves the values of older records to the key that says what the data sheet says.

    python keyrules.py [--check] [--compare] [MPN ...]          (all records, also the board records, without names)

The rules, by number:
1. theta_jc_K_W: junction to the soldered pad, tab or mounting base. theta_jc_top_K_W: to the top of the case. "Junction to case" of a package
   without pad or tab stays in theta_jc_K_W and `cond` says "face not stated". theta_jc_bot_K_W is theta_jc_K_W.
2. tj_max_C: what the sheet calls operating or recommended, also inside the table of maximum ratings. tj_abs_max_C: a maximum without that word; then
   tj_max_C is a gap. ambient_max_C: a range of the ambient.
3. current_limit_A: the limit in regulation. current_short_A: into a short.
4. An absolute maximum stands in `max`, an isolation test voltage in `min`.
5. package.body_mm: longer side, shorter side, greatest height.
6. The text of an exposed pad starts with its net.
7. iout_max_A: the rated output current (board.py reads no other key). vout_V min, sw_abs_max_V min: the lower ends.
8. pd_W of a transistor: at the ambient. pd_case_W: at the case.

A value moves on two kinds of evidence only: the words the record holds in `cond` and `loc` (functions rule_*), or a row of keyrules.tsv, written
from the sheet. Columns of the table: `sheet`, the first 12 digits of the sheet's SHA-256; `part`, one MPN, or empty for all records of the sheet; `key`, a parameter, pins.<n> or body_mm.2; `was`, value | cond as
the record holds them (a record that says something else is left alone); `action`; `to`; `cond`, the new condition, empty to keep it; `page` (- for a list without pages)
and `words` of the sheet. Actions: move (to another key), stay (the key is right, or the sheet does not say more; cond
says which), value (the sheet prints another value for this key), add (a value
the record lacks), split (the value is the case top's; `to` is the pad's), pin and height (package), note (`to` is a note about a pin), open (not decided; `cond` says why).

It runs after the generators, as equalcurves.py does: they still write the old keys, and a generator that writes the new ones itself makes the
step a no-op for its records. Running it again changes nothing. A board record that stands for several packages says so for the case resistance too (variants). --check writes nothing and returns 1 when a record would change or breaks a rule that
neither its words nor the table settles. --compare also names every answer of the evaluators and of the board physics that differs.
"""
import argparse
import copy
import csv
import json
import re
import sys
from collections import Counter,defaultdict
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import board
from haslam.parts import library as partlib
from haslam.parts.__main__ import compare

TABLE = Path(__file__).with_suffix('.tsv')
OPERATING = re.compile(r'operat|recommend',re.I)
# the bare words "absolute maximum" are no evidence: 13 of the 41 sheets recorded so print an operating temperature in that table
ABSOLUTE = re.compile(r'^absolute maximum junction temperature|^(maximum )?junction temperature \(absolute maximum|absolute maximum.*\bthe only junction limit',re.I)
RANGE = re.compile(r'range (of|over which) the (electrical|guaranteed|limits|tables)|range of the limits',re.I)
SHORTED = re.compile(r'into a short|\boutput (is )?(shorted|at ground)|^shorted',re.I)
FACE = re.compile(r'\btop\b|\bpads?\b|\btab\b|bot(tom)?\b|mounting|solder|drain|\bface|not stated|paddle|\bleads?\b|\bpin\b|\bslug\b',re.I)
PAD_WORD = re.compile(r'\b(exposed|EP|E?PAD|DAP)\b|power ?pad|thermal pad',re.I)
PAD_BARE = re.compile(r'(EP|E?PAD|DAP|(exposed |thermal |power ?)+pad|pin \d+|[ ()])+',re.I)
WITH_PAD = re.compile(r'TO-?(220|247|252|263|264)|TO-?3P(?!F)|PLUS247|TOLL|HSOF|SOT-?227|heat slug|cooled on top|PAK|SOT-?(223|89)\b|DFN|QFN|SON|LLP|MLF|MLP|exposed|\bE-?P(AD)?\b|-EP\b|Power|SMP\b|SO-?P? ?Advance|\dE[P]?\b|\bESO|HTSSOP|HSOP|HSOIC',re.I)
GAP_ABS = 'the data sheet gives only the absolute maximum, tj_abs_max_C'


def table(path=TABLE):
    with open(path,encoding='utf-8',newline='') as f:
        rows = list(csv.DictReader((line for line in f if not line.startswith('#')),delimiter='\t',quoting=csv.QUOTE_NONE))
    out = defaultdict(list)          # sheet: rows
    for r in rows:
        out[r['sheet']].append(r)
    return out


def head(p):
    return next(p[k] for k in ('typ','max','min') if k in p)


def was(p):
    """How the table names a value: the number | its condition."""
    return f"{head(p):g} | {p['cond']}"


def digest(source):
    return (source.get('sha256') or '-')[:12]


def sheet(record,entry):
    return next((digest(s) for s in record['sources'] if s['id']==entry.get('src')),'')


def padded(record):
    """Whether the package has a pad or tab that is soldered and carries the heat."""
    package = record.get('package') or {}
    name = package.get('name','')
    if re.search(r'\bno exposed',name):
        return False
    if record.get('status')=='board record':          # it has no package entry: cond names the package
        name = record['params'].get('theta_jc_K_W',{}).get('cond','')
    return bool(WITH_PAD.search(name) or PAD_WORD.search(name)) or any(PAD_WORD.search(t) for t in package.get('pins',{}).values())


def rename(record,old,new):
    """Moves a parameter to another key, in its place, with every text that names it. Refuses to write over a value."""
    assert new not in record['params'],f"{record['mpn']}: {new} is taken"
    word = re.compile(rf'\b{old}\b')
    def walk(x):
        if isinstance(x,dict):
            return {k:walk(v) for k,v in x.items()}
        return [walk(v) for v in x] if isinstance(x,list) else word.sub(new,x) if isinstance(x,str) else x
    params = {new if k==old else k:v for k,v in record['params'].items()}
    rest = {k:walk(v) for k,v in record.items() if k!='params'}
    record.update(rest,params={k:{**v,**{s:walk(v[s]) for s in ('note','cond') if s in v}} for k,v in params.items()})
    if 'gaps' in record:
        record['gaps'] = [g for g in record['gaps'] if g['key']!=new]


def put(record,key,value,after):
    """Adds a parameter behind another one and drops its gap."""
    assert key not in record['params'],f"{record['mpn']}: {key} is taken"
    params = {}
    for k,v in record['params'].items():
        params[k] = v
        if k==after:
            params[key] = value
    if after not in params:
        params[key] = value
    record['params'] = params
    if 'gaps' in record:
        record['gaps'] = [g for g in record['gaps'] if g['key']!=key]


def gap(record,key,reason):
    """A gap for a key that is empty now: where the class requires it, and always for the operating limit of the junction."""
    if key not in record['params'] and all(g['key']!=key for g in record.get('gaps',[])) and record.get('status')!='board record' and \
            (key=='tj_max_C' or key in partlib.REQUIRED.get(record['class'],[])):
        record.setdefault('gaps',[]).append(dict(key=key,reason=reason))


def move_tj(record,cond=None):
    P = record['params']
    held = P.get('tj_abs_max_C')
    if held and held.get('max')!=P['tj_max_C'].get('max'):
        return False
    if held:
        del P['tj_max_C']
    else:
        rename(record,'tj_max_C','tj_abs_max_C')
        if cond:
            record['params']['tj_abs_max_C']['cond'] = cond
    gap(record,'tj_max_C',GAP_ABS)
    return True


# ---- what the sheets say

def from_table(record,rows):
    out = []
    def note(rule,old,new,row):
        out.append((rule,old,new,f"p. {row['page']}: {row['words']}" if row['page'].isdigit() else row['words']))
    ours = [r for h in dict.fromkeys(digest(s) for s in record['sources']) for r in rows.get(h,[]) if r['part'] in ('',record['mpn'])]
    P = record['params']
    for r in ours:
        key,act = r['key'],r['action']
        if act=='note':
            if (record.get('package') or {}).get('pins',{}).get(key.split('.')[1])==r['was'] and r['to'] not in record.get('notes',[]):
                record.setdefault('notes',[]).append(r['to'])
                note('6',key,'a note',r)
            continue
        if act in ('pin','height'):
            package = record.get('package') or {}
            at = key.split('.')[1]
            if act=='pin' and package.get('pins',{}).get(at)==r['was']:
                package['pins'][at] = r['to']
                note('6',key,r['to'],r)
            if act=='height' and 'body_mm' in package and package['body_mm'][2]==float(r['was']):
                package['body_mm'][2] = float(r['to'])
                note('5',key,r['to'],r)
            continue
        rule = '1' if 'theta' in key else '2' if 'tj' in key else '3'
        if act=='add':
            src = next(s['id'] for s in record['sources'] if digest(s)==r['sheet'])
            if key not in P and any(sheet(record,p)==r['sheet'] for k,p in P.items() if k.startswith('tj_')):
                k,v = r['to'].split('=')
                put(record,key,{k:float(v),'cond':r['cond'],'src':src,'loc':f"p. {r['page']} maximum ratings"},'tj_max_C')
                P = record['params']
                note(rule,'(absent)',key,r)
            continue
        p = P.get(key)
        if p is None or was(p)!=r['was'] or sheet(record,p)!=r['sheet'] or act=='open':
            continue
        if act=='stay':
            p['cond'] = r['cond']
            note(rule,key,key+' (cond)',r)
        elif act=='value':
            k,v = r['to'].split('=')
            p.update({k:float(v),'cond':r['cond'],'loc':f"p. {r['page']}"})
            note(rule,key,f'{key} {k} {v}',r)
        elif act=='split':
            k,v = r['to'].split('=')
            low = {k:float(v),'cond':r['cond'],'src':p['src'],'loc':p['loc']}
            rename(record,key,'theta_jc_top_K_W')
            put(record,key,low,'theta_jc_top_K_W')
            note(rule,key,'theta_jc_top_K_W; theta_jc_K_W from the sheet',r)
        elif r['to']=='tj_abs_max_C':
            if move_tj(record,r['cond']):
                note(rule,key,r['to'],r)
        elif r['to'] not in P:
            rename(record,key,r['to'])
            record['params'][r['to']]['cond'] = r['cond'] or record['params'][r['to']]['cond']
            gap(record,key,f"the sheet gives only {r['to']}")
            note(rule,key,r['to'],r)
        P = record['params']
    return out


# ---- what the record's own words say

def faces(cond,value):
    """(face of the value, {face: number} of the others) that the words of a thermal resistance name: "RthetaJC(top), DSG; RthetaJC(bot) 8.6"."""
    said = [(m[2],m[1]) for m in re.finditer(r'(\d[\d.]*)(?: [CK]/W)? (?:at the |to the )?(?:thermal )?(top|bottom|tab|pad)\b',cond)]
    said += [(m[1],m[2]) for m in re.finditer(r'\b(top|bot(?:tom)?|tab|pad)\)?(?: is| =|:)? (\d[\d.]*)(?! ?(?:mm|x|in2|\d)\b)',cond)]
    said = {f.replace('bottom','bot').replace('bot','bottom'):float(v.rstrip('.')) for f,v in said}
    own = next((f for f,v in said.items() if v==value),None)
    others = {f:v for f,v in said.items() if v!=value}
    if own is None:
        m = re.search(r'(?:case|JC)[ _-]*\(?(top|bot(?:tom)?)\b|\b(top) cent(?:re|er) of the body',cond,re.I)
        own = m and (m[1] or m[2]).replace('bottom','bot').replace('bot','bottom')
        own = None if own in others else own
    return own,others


def clause(cond):
    """The words before the first other face, without its number."""
    return re.sub(r' [\d.]+( C/W)?( recorded)?$','',re.sub(r' \(R\w*JC.*','',cond.split(';')[0]))


def rule_1(record):
    P,out = record['params'],[]
    if 'theta_jc_bot_K_W' in P and 'theta_jc_K_W' not in P:
        rename(record,'theta_jc_bot_K_W','theta_jc_K_W')
        p = record['params']['theta_jc_K_W']
        if not FACE.search(p['cond']):
            p['cond'] = (p['cond']+', case bottom').lstrip(', ')          # the old key said so
        out.append(('1','theta_jc_bot_K_W','theta_jc_K_W','same meaning'))
    p = record['params'].get('theta_jc_K_W')
    if p is None or 'theta_jc_top_K_W' in record['params']:
        return out
    cond = p['cond']
    own,other = faces(cond,head(p))
    if own=='top':
        rename(record,'theta_jc_K_W','theta_jc_top_K_W')
        out.append(('1','theta_jc_K_W','theta_jc_top_K_W',f'cond "{cond}"'))
        low = next(((f,v) for f,v in other.items() if f!='top'),None)
        if low:
            words = dict(bottom='case bottom',tab='at the tab',pad='at the pad')[low[0]]
            text = re.sub(r'\(top\)','(bottom)',clause(cond))
            text = re.sub(r'case top|\btop\b',words,text)
            put(record,'theta_jc_K_W',dict(typ=low[1],cond=text,src=p['src'],loc=p['loc']),'theta_jc_top_K_W')
            for a in record.get('ambiguities',[]):          # what was said of the one value holds for both
                if 'theta_jc_top_K_W' in a['keys'] and a['kind'] in ('variant','condition','document'):
                    a['keys'].append('theta_jc_K_W')
                    a['says'] += f" theta_jc_K_W: this record holds {low[1]:g} ({text})."
            out.append(('1','(in cond)','theta_jc_K_W',f'cond "{cond}"'))
        held = [k for k in record['params'] if k.startswith(partlib.RELATED['theta_jc_K_W'])]
        gap(record,'theta_jc_K_W','only the case top is given, theta_jc_top_K_W'+(f"; {', '.join(held)}" if held else ''))
    elif 'top' in other:
        text = clause(cond)
        text = re.sub(r'\(bot(tom)?\)','(top)',re.sub(r'\bcase bottom','case top',text))
        put(record,'theta_jc_top_K_W',dict(typ=other['top'],cond=text if 'top' in text else 'case top',src=p['src'],loc=p['loc']),'theta_jc_K_W')
        out.append(('1','(in cond)','theta_jc_top_K_W',f'cond "{cond}"'))
    return out


def rule_2(record):
    P,out = record['params'],[]
    p = P.get('tj_max_C')
    if p is None:
        return out
    cond = p['cond']
    if re.search(r'^operating ambient|range of the ambient',cond):
        if 'ambient_max_C' in P:
            return out
        rename(record,'tj_max_C','ambient_max_C')
        gap(record,'tj_max_C',GAP_ABS if 'tj_abs_max_C' in P else 'the data sheet gives an ambient range only, ambient_max_C')
        return [('2','tj_max_C','ambient_max_C',f'cond "{cond}"')]
    if ABSOLUTE.search(cond):
        if move_tj(record):
            out.append(('2','tj_max_C','tj_abs_max_C',f'cond "{cond}"'))
        return out
    m = re.search(r'[(;,] ?(?:absolute maximum (?:junction )?(\d+) C|(\d+) C is the (?:absolute maximum|maximum rating))',cond)
    if m and 'tj_abs_max_C' not in P:
        put(record,'tj_abs_max_C',dict(max=float(m[1] or m[2]),cond='absolute maximum junction temperature',src=p['src'],loc=p['loc']),'tj_max_C')
        out.append(('2','(in cond)','tj_abs_max_C',f'cond "{cond}"'))
    return out


def rule_3(record):
    p = record['params'].get('current_limit_A')
    if p is None or not SHORTED.search(p['cond']) or 'current_short_A' in record['params']:
        return []
    rename(record,'current_limit_A','current_short_A')
    gap(record,'current_limit_A','the sheet gives only the current into a short, current_short_A')
    return [('3','current_limit_A','current_short_A',f"cond \"{p['cond']}\"")]


def rule_4(record):
    out = []
    p = record['params'].get('isolation_kV')
    if p and 'typ' in p and 'min' not in p and re.search(r'\brms\b|\btest\b',p['cond'],re.I):
        record['params']['isolation_kV'] = {'min':p['typ'],**{k:v for k,v in p.items() if k!='typ'}}
        out.append(('4','isolation_kV typ','isolation_kV min',f"cond \"{p['cond']}\""))
    for k,p in record['params'].items():
        if re.search(r'(^|_)abs_max_',k) and p.get('typ',0)>0 and p['typ']==p.get('max',p['typ']):
            record['params'][k] = {**{n:p[n] for n in ('min',) if n in p},'max':p['typ'],**{n:v for n,v in p.items() if n not in partlib.NUMBERS}}
            out.append(('4',k+' typ',k+' max','an absolute maximum by its name'))
    p = record['params'].get('ppk_W')
    if p and 'typ' in p and 'max' not in p and re.search(r'\bmaximum\b',p['cond']):
        record['params']['ppk_W'] = {'max':p['typ'],**{k:v for k,v in p.items() if k!='typ'}}
        out.append(('4','ppk_W typ','ppk_W max',f"cond \"{p['cond']}\""))
    return out


def rule_5(record):
    body = (record.get('package') or {}).get('body_mm')
    if not body or body[0]>=body[1]:
        return []
    record['package']['body_mm'] = [body[1],body[0],body[2]]
    return [('5','body_mm','body_mm',f'{body[0]:g} x {body[1]:g}: longer side first')]


def pad_net(text,pins):
    """The net a pad's text names, one of the other pins' names; None when it names none or several, or says that the pad is isolated."""
    if re.search(r'isolated|no (internal|electrical) connect|floating|\bnot (ground|stated|say)|does not say',text,re.I):
        return None
    nets = {t for t in pins if re.search(rf'(?<![\w/]){re.escape(t)}(?![\w/])',text)}
    return nets.pop() if len(nets)==1 else None


def rule_6(record):
    pins,out = (record.get('package') or {}).get('pins',{}),[]
    for at,text in pins.items():
        if not PAD_WORD.search(text) or not re.match(r'(exposed|thermal|power ?pad|DAP|EP\b)',text,re.I):
            continue
        net = pad_net(text,[t for k,t in pins.items() if k!=at])
        if net:
            pins[at] = f'{net} (exposed pad)'
            out.append(('6',f'pins.{at}',pins[at],f'text "{text}"'))
    return out


def rule_7(record):
    out = []
    if record['class']!='controller':
        return out
    P = record['params']
    p = P.get('output_current_A')
    if p and 'iout_max_A' not in P and re.search(r'^(output current, )?continuous|^rated|^recommended|^single output$|^V(IN|I) >=',p['cond']):
        rename(record,'output_current_A','iout_max_A')
        out.append(('7','output_current_A','iout_max_A',f"cond \"{p['cond']}\""))
    for old,new in ('vout_min_V','vout_V'),('sw_abs_min_V','sw_abs_max_V'):
        p = record['params'].get(old)
        if p and new not in record['params']:
            rename(record,old,new)
            record['params'][new] = {'min':head(p),**{k:v for k,v in record['params'][new].items() if k not in partlib.NUMBERS}}
            out.append(('7',old,new+' min','the lower end'))
    return out


def rule_8(record):
    P = record['params']
    if record['class']!='bjt' or 'pd_ambient_W' not in P or 'pd_case_W' in P or not re.search(r'\bT ?C\b|case',P.get('pd_W',{}).get('cond',''),re.I):
        return []
    rename(record,'pd_W','pd_case_W')
    rename(record,'pd_ambient_W','pd_W')
    return [('8','pd_W','pd_case_W',f"cond \"{P['pd_W']['cond']}\""),('8','pd_ambient_W','pd_W',f"cond \"{P['pd_ambient_W']['cond']}\"")]


RULES = (rule_1,rule_2,rule_3,rule_4,rule_5,rule_6,rule_7,rule_8)


def broken(record):
    """[(rule, key, why)] of what the rules forbid and neither the record's words nor the table settled."""
    P,out = record['params'],[]
    p = P.get('tj_max_C')
    if p and not OPERATING.search(p['cond']+' '+p['loc']) and not RANGE.search(p['cond']):
        out.append(('2','tj_max_C',f"neither cond nor loc says operating or absolute maximum: \"{p['cond']}\", {p['loc']}"))
    elif p and re.search(r'^(both chips, )?absolute maximum',p['cond'],re.I):
        out.append(('2','tj_max_C',f"an absolute maximum by its own words: \"{p['cond']}\""))
    p = P.get('theta_jc_K_W')
    if p and not padded(record) and not FACE.search(p['cond']):
        out.append(('1','theta_jc_K_W',f"a package without pad, and cond does not name the face: \"{p['cond']}\""))
    p = P.get('current_limit_A')
    if p and SHORTED.search(p['cond']):
        out.append(('3','current_limit_A','measured into a short, beside another current_short_A'))
    p = P.get('isolation_kV')
    if p and 'typ' in p:
        out.append(('4','isolation_kV',f"a test voltage in typ: \"{p['cond']}\""))
    out += [('4',k,'an absolute maximum in typ') for k,p in P.items() if re.search(r'(^|_)abs_max_',k) and 'typ' in p]
    notes = ' '.join(record.get('notes',[])+[g['reason'] for g in record.get('gaps',[])])
    for at,text in (record.get('package') or {}).get('pins',{}).items():
        if PAD_BARE.fullmatch(text) and PAD_WORD.search(text) and not re.search(r'\bpad\b',notes,re.I):
            out.append(('6',f'pins.{at}',f'"{text}" names no net and no note says why'))
    for k in ('theta_jc_bot_K_W','vout_min_V','sw_abs_min_V','pd_ambient_W')+('output_current_A',)*(record['class']=='controller'):
        if k in P and 'not the rated output current' not in P[k]['cond']:
            out.append(('1' if 'theta' in k else '8' if 'pd' in k else '7',k,f"{P[k]['cond'] or 'no condition'}"))
    return out


def known(record,rows,key):
    """The reason the table gives for a value it leaves open, or None."""
    p = record['params'].get(key) or {}
    return next((r['cond'] for r in rows.get(sheet(record,p),[]) if r['key']==key and r['action']=='open' and r['part'] in ('',record['mpn']) and was(p)==r['was']),None)


def apply(record,rows):
    """Changes the record in place; [(rule, old key, new key, evidence)]."""
    if 'params' not in record:
        return []
    out = from_table(record,rows)
    for rule in RULES:
        out += rule(record)
    if out:
        partlib.annotate(record)
    return out


# ---- what the change does to the answers

def answers(record):
    """{question: answer} of the board physics and of the class's evaluator on a fixed set of operating points."""
    out = {f'board {k}':v for k,v in board.facts(record).items()}
    if 'board I_out_max_A' in out:
        out.pop('board I_sw_max_A',None)          # board.lookup does the same
    P,kind = record['params'],record['class']
    def ask(name,f,*a,**k):
        try:
            v = f(*a,**k)
        except (ValueError,KeyError,ZeroDivisionError,TypeError) as e:
            v = f'{type(e).__name__}: {e}'
        for q,x in (v.items() if isinstance(v,dict) else [('',v)]):
            out[f'{name} {q}'.strip()] = x
    if record.get('status')=='board record':
        return out
    if kind=='regulator' and 'iout_max_A' in P:
        from haslam.parts import regulator
        sign = -1 if record.get('polarity')=='N' else 1
        adjustable = bool({'reference_V','set_current_uA'}&set(P))
        vout = 3.3 if adjustable else abs(head(P['vout_V'])) if 'vout_V' in P else 3.3
        top = P['iout_max_A']; top = top.get('max',top.get('min',top.get('typ')))
        for dv in 1,5,14:
            for part in .1,1,1.3:
                for ta in 25,85,130:
                    ask(f'vout+{dv} V, {part:g} of iout_max, {ta} C:',regulator.operating_point,record,sign*(vout+dv),top*part,ta,sign*vout if adjustable else None)
    if kind=='load_switch':
        from haslam.parts import load_switch
        vin = head(P.get('vin_at_V') or P['vin_V']); top = max(head(P['iout_max_A']),0.)
        for part in .5,1,1.5:
            for ta in 25,85,130:
                ask(f'{part:g} of iout_max, {ta} C:',load_switch.operate,record,vin,top*part,ta)
        ask('short:',load_switch.short,record,vin)
    if kind=='charger':
        from haslam.parts import charger
        for ta in 25,85,130:
            ask(f'{ta} C:',charger.operate,record,3.7,2000.,5.,ta)
    if kind=='gate_driver':
        from haslam.parts import gate_driver
        for f in 100,1000:
            for ta in 25,100,130:
                ask(f'{f} kHz, {ta} C:',gate_driver.loss,record,50.,f,ta=ta)
    if kind=='reference':
        from haslam.parts import reference
        for ta in (25,25),(-40,85),(-40,130):
            ask(f'budget {ta}:',reference.budget,record,ta,1.)
        for ta in 85,130:
            ask(f'bias {ta} C:',reference.bias,record,(12,15),(0,1),None,ta)
    if kind=='optocoupler':
        from haslam.parts import optocoupler
        for ta in (25.,25.),(-20.,90.),(25.,130.):
            ask(f'ctr {ta}:',optocoupler.ctr,record,5.,ta)
    return out


def differences(old,new):
    a,b = answers(old),answers(new)
    out = []
    for q in [*a,*(q for q in b if q not in a)]:
        x,y = a.get(q),b.get(q)
        if x==y or json.dumps(x,default=str)==json.dumps(y,default=str):
            continue
        if isinstance(x,list) and isinstance(y,list) and q.split()[-1] in ('flags','notes','assumed'):
            x,y = [t for t in x if t not in y],[t for t in y if t not in x]
        out.append((q,x,y))
    return out


def variants(rows):
    """{board record's file: ambiguity} for the case resistances of another package, which can be compared once both records use the same key. `rows` are
    those of `compare`. Only where the board record already says that the full record, or its package, has other thermal values."""
    found = defaultdict(list)
    for name,mpn,key,_,_ in rows:
        full = partlib.load(next(partlib.ROOT.glob(f'*/{mpn}.json')))
        case = re.match(r'[A-Z]+-?\d+',(full.get('package') or {}).get('name',''))
        said = [a for a in partlib.load(board.ROOT/name).get('ambiguities',[]) if a['kind']=='variant' and any(k.startswith('theta_') for k in a['keys'])]
        if key.startswith('theta_jc') and any(re.sub(r'\W','_',mpn) in re.sub(r'\W','_',a['says']) or case and f'the {case[0]} package' in a['says'] for a in said):
            found[name,key].append(mpn)
    out = {}
    for (name,key),mpns in found.items():
        full = partlib.load(next(partlib.ROOT.glob(f'*/{mpns[0]}.json')))
        text = lambda p: ' '.join(f'{n} {p[n]:g}' for n in ('min','typ','max') if n in p)
        p,q = partlib.load(board.ROOT/name)['params'][key],full['params'][key]
        out.setdefault(name,[]).append(dict(kind='variant',keys=[key],used='the value of the version or package its condition names; the full record of the ordered part is exact.',
            says=f"{key}: this record holds {text(p)} ({p['cond']}); the full record of {', '.join(mpns)} holds {text(q)} ({full['package']['name']})."))
    return out


def save(path,record):
    """Writes the record; where only the height of the body differs, in place, as some files of capacitors have a layout of their own."""
    text = path.read_text(encoding='utf-8')
    if 'body_mm' in (record.get('package') or {}):
        text = re.sub(r'("body_mm": \[[^],]*,[^],]*,\s*)[^],\s]+',lambda m: f"{m[1]}{record['package']['body_mm'][2]}",text,count=1)
        if json.loads(text)==record:
            path.write_text(text,encoding='utf-8')
            return
    partlib.write(path,record)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--check',action='store_true',help='write nothing; 1 when a record would change or breaks a rule')
    ap.add_argument('--compare',action='store_true',help='name the answers of the evaluators and of the board physics that differ')
    a = ap.parse_args(argv)
    rows,count,classes,left = table(),Counter(),Counter(),0
    changed = 0
    for path in sorted([*partlib.ROOT.glob('*/*.json'),*board.ROOT.glob('*.json')]):
        record = partlib.load(path)
        if a.parts and record['mpn'] not in a.parts:
            continue
        old = copy.deepcopy(record)
        moves = apply(record,rows)
        for rule,k,new,why in moves:
            print(f"{record['class']} {record['mpn']}: rule {rule}: {k} -> {new}  [{why}]")
            count[record['class'],rule] += 1
        for rule,k in {(m[0],record['class']) for m in moves}:
            classes[k,rule] += 1
        if 'params' in record:
            for rule,k,why in broken(record):
                reason = known(record,rows,k)
                print(f"{record['class']} {record['mpn']}: rule {rule}: {k} "+(f'left open: {reason}' if reason else f'NOT DECIDED: {why}'))
                left += reason is None
        if record!=old:
            changed += 1
            for q,x,y in differences(old,record) if a.compare else []:
                print(f"{record['class']} {record['mpn']}: answer {q}: {x} -> {y}")
            if not a.check:
                save(path,record)
    for name,said in variants(compare()).items() if not a.parts else ():
        record = partlib.load(board.ROOT/name)
        print(f"{record['class']} {record['mpn']}: rule 1: another package's {', '.join(k for x in said for k in x['keys'])} -> ambiguities")
        record['ambiguities'] = record['ambiguities']+said
        changed += a.check
        if not a.check:
            partlib.write(board.ROOT/name,record)
    for (kind,rule),n in sorted(classes.items(),key=lambda t:(t[0][1],t[0][0])):
        print(f'rule {rule} {kind}: {n} records, {count[kind,rule]} changes')
    print(f'{changed} records '+('would change' if a.check else 'changed')+f', {left} findings not decided')
    return int(a.check and changed>0 or left>0)


if __name__=='__main__':
    sys.exit(main())
