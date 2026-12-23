# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board records: the part facts the board physics (haslam.excite) looks up by the text on a board.

A board record is a haslam.part/1 record with status "board record", in board/<name>.json. It names a part family by a
regular expression (`match`, tested against a part's value, footprint and part-number fields) and holds what one data
sheet states for that family. It may leave out any fact: the evaluator falls back on physics or a flagged prior, so
nothing has to be declared as a gap. Everything else is the format of the full records.

facts(record) turns a record into the evaluator's own numbers (SI units):

    f_sw_Hz      clock_kHz                                            the value, or [least, largest] when several are given
    r_on_ohm     switch_mohm (a converter with one switch), else
                 switch_high_side_mohm, else rds_on_mohm              the same
    v_sw_max_V   sw_abs_max_V                                         the same
    c_sw_F       coss_pF                                              the same
    I_out_max_A  iout_max_A                                           one number: typ, else max, else min
    I_d_max_A    id_A                                                 the same
    I_f_max_A    if_avg_A                                             the same
    I_supply_A   supply_A, supply_max_A                               [typ/3, typ, max]; max is 3 typ where the sheet gives
                                                                      none or one over 10 typ (a driver's load current)
"""
from functools import lru_cache
from pathlib import Path

from . import library

ROOT = Path(__file__).resolve().parent/'board'
SWITCHING = ('controller','charger','mosfet','driver','load_switch')
SPANS = (('f_sw_Hz','clock_kHz',1e3,SWITCHING),('r_on_ohm','switch_mohm',1e-3,SWITCHING),('r_on_ohm','switch_high_side_mohm',1e-3,SWITCHING),('r_on_ohm','rds_on_mohm',1e-3,SWITCHING),
         ('v_sw_max_V','sw_abs_max_V',1,SWITCHING),('c_sw_F','coss_pF',1e-12,SWITCHING))
RATINGS = (('I_out_max_A','iout_max_A',('controller','charger')),('I_d_max_A','id_A',('mosfet',)),('I_f_max_A','if_avg_A',('diode',)))
CONSUMERS = ('mcu','module')


def _si(x,scale):
    """x in SI units, without the last-digit noise of the unit factor."""
    return x if scale==1 else float(f'{x*scale:.12g}')


def facts(record):
    """{name: number, [lo, hi] or [lo, typ, hi]} for the evaluator; {} when the record holds nothing it reads."""
    params,kind,out = record.get('params',{}),record.get('class'),{}
    for name,key,scale,kinds in SPANS:
        if kind in kinds and key in params and name not in out:
            v = [_si(params[key][n],scale) for n in ('min','typ','max') if n in params[key]]
            out[name] = v[0] if len(v)==1 else [min(v),max(v)]
    for name,key,kinds in RATINGS:
        x = next((params[key][n] for n in ('typ','max','min') if params.get(key,{}).get(n,0)>0),None) if kind in kinds else None
        if x is not None:
            out[name] = x
    typ = params.get('supply_A',{}).get('typ')
    if kind in CONSUMERS and typ:
        top = params.get('supply_max_A',{}).get('max')
        out['I_supply_A'] = [typ/3,typ,top if top and typ<=top<=10*typ else 3*typ]
    return out


def source(record):
    """One line naming the document and, for every fact, its place."""
    s = record['sources'][0]
    used = [k for k in record.get('params',{}) if k in {key for _,key,*_ in SPANS+RATINGS}|{'supply_A','supply_max_A'}]
    return f"{record['manufacturer']} {record['mpn']} {s['kind']} {s['url']} ("+'; '.join(f"{k} {record['params'][k]['loc']}" for k in used)+')'


def records(root=ROOT):
    """{path: board record}: those without a `library` entry (written by hand) first, then by file name. The first of two
    equally good matches wins (haslam.excite.beliefs.best_match)."""
    recs = {p:library.load(p) for p in sorted(Path(root).glob('*.json'),key=lambda p:p.name)}
    return dict(sorted(recs.items(),key=lambda x:'library' in x[1]))


@lru_cache(maxsize=4)
def table(root=ROOT):
    """The evaluator's part table: ({match, data, source}, ...). Read once per process: do not change it."""
    return tuple(dict(match=r['match'],data=d,source=source(r)) for r in records(root).values() if (d := facts(r)))
