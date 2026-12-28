# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Refusals of the part evaluators: a point outside the record's ratings raises ValueError, and a command says it in one line and exits with 2."""
import contextlib
import functools
import io
import sys


def command(main):
    """main(argv) with ValueError and an unknown part turned into one line on stderr, nothing on stdout, and the exit status 2."""
    @functools.wraps(main)
    def run(argv=None):
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                status = main(argv)
            print(out.getvalue(),end='')
            return status
        except SystemExit:                                                     # --help and usage errors of argparse
            print(out.getvalue(),end='')
            raise
        except FileNotFoundError as e:
            print(f'no such record: {e.filename}',file=sys.stderr)
        except ValueError as e:
            print(e,file=sys.stderr)
        return 2
    return run


def within(record,what,value,key,unit):
    """Raise unless value lies in the min and max the record gives for key; a record without them allows it."""
    p = record['params'].get(key,{})
    if value<p.get('min',value) or value>p.get('max',value):
        if 'min' in p and 'max' in p:
            says = f"from {p['min']:g} to {p['max']:g}"
        else:
            says = f"at most {p['max']:g}" if 'max' in p else f"at least {p['min']:g}"
        raise ValueError(f"{record['mpn']}: {what} of {value:g} {unit} is refused, the record allows {says} {unit} ({key})")


def beyond(record,key,value,curve,at):
    """The ValueError for a current that neither the curve nor the table value of key covers: it says what the record does hold. curve: its name in the record, or None."""
    points = record['curves'][curve]['points'] if curve else None
    has = [f"{curve} runs from {points[0][0]:g} to {points[-1][0]:g} A" if points else 'no curve of it']
    if key in record['params'] and at in record['params']:
        has.append(f"{key} is given at {record['params'][at]['typ']:g} A ({at})")
    return ValueError(f"{record['mpn']}: the record gives no {key} at {value:g} A: {', '.join(has)}")


def tj_limit(record,named=False):
    """The highest junction temperature the record names: the operating limit, else the absolute maximum, else the thermal shutdown.

    With `named`, the pair of that temperature and what it is ('' for the operating limit)."""
    P = record['params']
    for key,part,what in ('tj_max_C','max',''),('tj_abs_max_C','max','absolute maximum'),('tsd_C','typ','thermal shutdown'),('tsd_C','min','thermal shutdown'):
        if part in P.get(key,{}):
            return (P[key][part],what) if named else P[key][part]
    return (None,'') if named else None


def ambient(record,ta):
    """Raise where the ambient alone is outside the range of the junction or above the highest temperature of the part."""
    for key in 'ambient_max_C','tj_max_C','tj_abs_max_C':
        within(record,'an ambient temperature',ta,key,'C')
    top = tj_limit(record)
    if top is not None and ta>top:
        raise ValueError(f"{record['mpn']}: an ambient temperature of {ta:g} C is refused, above the highest junction temperature of {top:g} C")


def hot(record,tj):
    """' ABOVE THE LIMIT of 125 C' or '', with '(absolute maximum)' where the record holds no operating limit."""
    top,what = tj_limit(record,named=True)
    return f' ABOVE THE LIMIT of {top:g} C'+(f' ({what})' if what else '') if tj is not None and top is not None and tj>top else ''
