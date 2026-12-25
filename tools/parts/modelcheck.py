# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Curves run from a maker's model against the data sheet's table: a contradiction becomes an ambiguity of the record.

    python modelcheck.py [--write] [RECORD.json ...]      default: every record of the five classes of discrete semiconductors

A model may be of another part, or wrong in one quantity, and still look like a curve of this part. `contradictions` reads each such
curve at the condition of every table row it can be compared with and reports a difference beyond LIMIT: from a typical value either
way, from a lone maximum above it, from a lone minimum below it. `state` writes the outcome into the curve (`table_check`: agrees or
contradicts, and the params compared; absent when no row of the table can be compared) and each contradiction into `ambiguities`. The
generators call it when they store a model's curves. haslam.parts.switches reads a model's curve only where it agrees and the sheet has
neither the row nor the figure.

LIMIT is wider than the 5 % from a lone value at which library.differs marks a model's *parameter*. That entry only puts two numbers
side by side, and the record keeps using the sheet's. A curve that contradicts is taken out of use as a whole, and what is left then is a
bound from another row of the table, often much further off, or nothing. A quarter is also where spicefet notes a typical value that its
run of the model misses; both use this constant.
"""
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts.switches import condition

LIMIT = .25
CLASSES = ('mosfet','bjt','diode','zener','protection')
USED = 'the data sheet: its table, and its own figure where the record holds one. This curve of the model is kept for comparison only; no evaluator reads a curve that contradicts the table.'
SAYS = "run from the maker's model, contradicts the data sheet"
_TAG = re.compile(r'_(?:model|spice|pspice)(?=_|$)')


def heat(text):
    """The temperature a row or curve is given at, 25 C when it names none."""
    m = re.search(r'(?<![\w.])(-?\d+) ?°?C\b',text)
    return float(m[1]) if m else 25.


def rows(record,name,curve):
    """(param, x or y at which the curve is read, value read) of the table rows a model's curve can be compared with."""
    P,x,y = record['params'],*np.array(curve['points'],float).T
    hot = re.search(r'_(m?)(\d+)C$',name)
    hot = float(hot[2])*(-1 if hot[1] else 1) if hot else 25.
    base = _TAG.sub('',name)
    def read(at,xs=x,ys=y,log=False):
        if at is None or not min(xs)<=at<=max(xs):
            return None
        o = np.argsort(xs,kind='stable')
        return float(np.interp(math.log(at),np.log(xs[o]),ys[o])) if log and min(xs)>0 else float(np.interp(at,xs[o],ys[o]))
    def test(pattern,quantity,**how):
        for k,p in P.items():
            if re.fullmatch(pattern,k) and p.get('method','table') not in ('model','fit','computed') and heat(re.sub(r'(?:di/dt|IF|IS|ID|VR|VDS|VGS)[^,;]*','',p['cond']))==hot:
                at = condition(p,quantity)
                got = read(at,**how)
                if got is not None:
                    yield k,f'{quantity.replace("_?","")} {at:g}',got
    if m := re.match(r'(ciss|coss|crss)_vs_vds',base):
        yield from test(m[1]+'_pF','VDS')
    elif base.startswith('cj_vs_vr'):
        yield from test(r'cj(_\w+)?_pF','VR')
    elif base.startswith('vf_vs_if'):
        yield from test(r'vf(_[\dV]+m?A)?(_\d+C)?_V','IF',log=True)
    elif base.startswith('body_diode_vf'):
        yield from test(r'body_diode_vf(_\d+C)?_V','IS',log=True)
        yield from test(r'body_diode_vf(_\d+C)?_V','ISD',log=True)
    elif base.startswith('gate_charge'):
        for k,at,got in test(r'qg(_\w+V\w?)?_nC','VGS',xs=y,ys=x):
            if all(condition(P[k],q)==condition(curve,q) for q in ('VDS','ID')):
                yield k,at,got
    elif base.startswith('rds_on_vs_vgs'):
        for k,at,got in test(r'rds_on(_\d+V\d*)?(_\d+C)?_mohm','VGS'):
            if condition(P[k],'ID')==condition(curve,'ID'):
                yield k,at,got


def contradictions(record):
    """The ambiguity entries a record needs, one per model curve."""
    out = []
    for name,c in record.get('curves',{}).items():
        if not _TAG.search(name):
            continue
        keys,says = [],[]
        for k,at,got in rows(record,name,c):
            p = record['params'][k]
            bound = 'typ' if 'typ' in p else 'max' if 'max' in p and got>p['max'] else 'min' if 'min' in p and got<p['min'] else None
            if bound and p[bound] and abs(got/p[bound]-1)>LIMIT:
                keys.append(k)
                unit = k.rsplit('_',1)[-1]
                says.append(f"at {at} {'A' if at[0]=='I' else 'V'} the curve reads {got:.4g} {unit} against {k} {bound} {p[bound]:g} {unit} of the sheet ({got/p[bound]-1:+.0%}; {p['loc']})")
        if keys:
            out.append(dict(kind='model',keys=[name,*keys],says=f'{name}, {SAYS}: '+'; '.join(says)+'.',used=USED))
    return out


def state(record):
    """Write the outcome into the model's curves and the contradictions into the ambiguities; what an earlier run wrote is replaced. Returns the record."""
    kept = [a for a in record.get('ambiguities',[]) if SAYS not in a['says']]
    wrong = contradictions(record)
    for name,c in record.get('curves',{}).items():
        c.pop('table_check',None)
        compared = [k for k,_,_ in rows(record,name,c)] if _TAG.search(name) else []
        if compared:
            c['table_check'] = dict(result='contradicts' if any(a['keys'][0]==name for a in wrong) else 'agrees',rows=compared)
    found = kept+wrong
    record.pop('ambiguities',None)
    if found:
        record['ambiguities'] = found
    return partlib.annotate(record)


def main(argv):
    write = '--write' in argv
    paths = [Path(a) for a in argv if a!='--write'] or [p for c in CLASSES for p in sorted((partlib.ROOT/c).glob('*.json'))]
    curves = compared = 0
    for path in paths:
        record = partlib.load(path)
        models = {n:c for n,c in record.get('curves',{}).items() if _TAG.search(n)}
        curves += len(models)
        compared += sum(any(True for _ in rows(record,n,c)) for n,c in models.items())
        for a in contradictions(record):
            print(record['mpn'],a['says'])
        if write:
            before = json.dumps(record)
            if json.dumps(state(record))!=before:
                partlib.write(path,record)
    print(f'{len(paths)} records, {curves} model curves, {compared} compared with a table row')


if __name__=='__main__':
    main(sys.argv[1:])
