# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Freeze just the M8c hot boundary data needed for pre-layout synthesis."""
import csv
import json
from pathlib import Path
from target8c import read

PORTS = Path(__file__).with_name('ports9.json')


def leaders():
    ledger = PORTS.parents[3]/'docs/research/physics/buck-562.csv'
    with ledger.open() as f:
        return [r for r in csv.DictReader(f) if r['mixed_front']=='1']


def extract(out):
    rows = []
    for r in leaders():
        item = read(out,r,'deep')
        points = [{k:p[k] for k in ('vin','temperature_C','refs','R_ohm','L_H')}
                  for p in item['points']]
        rows.append(dict(id=r['id'],sha256=r['sha256'],status='proxy',points=points))
    PORTS.write_text(json.dumps(rows,allow_nan=False,indent=1)+'\n',encoding='ascii')


def fixtures():
    rows = json.loads(PORTS.read_text())
    if (not rows or [(r['id'],r['sha256']) for r in rows]!=
            [(r['id'],r['sha256']) for r in leaders()]):
        raise ValueError('boundary set differs from M8c frontier')
    return rows


if __name__=='__main__':
    import sys
    extract(Path(sys.argv[1]))
