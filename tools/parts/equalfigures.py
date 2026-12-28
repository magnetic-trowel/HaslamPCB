# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One figure of a data sheet in the records of several parts of a series: one piece of evidence, not several.

    python equalfigures.py [--check] MPN ... | all          (regulators, load switches and chargers)

A sheet draws a curve for a series, and each record of the series holds it. This writes into each of the equal curves `same_as`: the MPN
of the record that stands for them, a part not named here before a named one, then the first by name. That record has no field, so
`curve.get('same_as', record['mpn'])` names the evidence of every curve. Equal means the same points under the same name, read at the same
place of the same file. Run it after the generators, which drop the field; only the named records are written.
"""
import argparse
import json
import sys
from collections import defaultdict

import _haslam  # noqa: F401
from haslam.parts import library as partlib

CLASSES = 'regulator','load_switch','charger'


def place(record,name):
    """What two records must share to hold one figure or table: file, place, axes and points."""
    c = record['curves'][name]
    file = next(s.get('sha256') for s in record['sources'] if s['id']==c['src'])
    return file and (file,name,c['loc'],c['x'],c['y'],json.dumps([[float(x) for x in p] for p in c['points']]))


def mark(records,named):
    """Write `same_as` into the curves of the named records of {MPN: record}."""
    alike = defaultdict(list)
    for m,r in records.items():
        for name in r.get('curves',{}):
            if key := place(r,name):
                alike[key].append(m)
    for key,ms in alike.items():
        head = min(ms,key=lambda m:(m in named,m))
        for m in ms:
            if m in named:
                c = records[m]['curves'][key[1]]
                c.pop('same_as',None)
                if m!=head:
                    c['same_as'] = head


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--check',action='store_true',help='write nothing, name the records that would change')
    a = ap.parse_args(argv)
    paths = {}
    for kind in CLASSES:
        for path in sorted((partlib.ROOT/kind).glob('*.json')):
            paths[partlib.load(path)['mpn']] = path
    records = {m:partlib.load(p) for m,p in paths.items()}
    if a.parts!=['all'] and (lost := set(a.parts)-set(records)):
        raise SystemExit(f'no record of {sorted(lost)}')
    mark(records,set(records) if a.parts==['all'] else set(a.parts))
    changed = [m for m,r in records.items() if r!=partlib.load(paths[m])]
    for m in changed:
        print(m)
        if not a.check:
            partlib.write(paths[m],records[m])
    return 1 if a.check and changed else 0


if __name__=='__main__':
    sys.exit(main())
