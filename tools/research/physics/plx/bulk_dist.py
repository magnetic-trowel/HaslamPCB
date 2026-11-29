# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bulk-cap distance to its converter on output boards (the power_pull 'bulk' term's own value, mm), per run.
   bulk_dist.py OUT.jsonl EXP_DIR [EXP_DIR ...]   (run from the plx/obd-all tree's haslam/ with PYTHONPATH=src)
For each board and run of the listed experiments' results.csv: load the run's output board, build the brief, build
place terms with power_pull=bulk, and record the sum of the bulk structures' values (mm) and their count."""
import os as _os
from pathlib import Path as _P
RESULTS = _P(_os.environ.get('HASLAM_RESULTS', _P.home() / 'haslam-baselines'))   # the results store (tools/haslamres)
CORPUS = _P(_os.environ.get('HASLAM_CORPUS', _P.home() / 'haslam-boards'))       # the local board corpus
import csv, gzip, json, os, shutil, sys, tempfile
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.place.stubs import make_terms

out = open(sys.argv[1], 'a')
tmp = Path(tempfile.mkdtemp(prefix='bd-'))
seen = set()
for e in sys.argv[2:]:
    for r in csv.DictReader(open(Path(e) / 'results.csv')):
        key = (r['board'], r['run'])
        if key in seen or not r.get('run'):
            continue
        seen.add(key)
        p = RESULTS / 'boards' / r['board'] / 'runs' / r['run'] / 'output.kicad_pcb.gz'
        if not p.exists():
            continue
        b = tmp / 'b.kicad_pcb'
        with gzip.open(p) as f, open(b, 'wb') as g:
            shutil.copyfileobj(f, g)
        try:
            bd = load(b)
            t, _ = make_terms(bd, build(bd, facts=False), barrier=0.0, power_pull='bulk')
            poses = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in bd.footprints}
            rows = [x for x in t.breakdown(poses) if x['kind'] == 'bulk']
            rec = dict(board=r['board'], run=r['run'], method=r['method_id'], attempt=r['attempt'],
                       n=len(rows), mm=round(sum(x['value'] for x in rows), 3))
        except Exception as ex:  # noqa: BLE001
            rec = dict(board=r['board'], run=r['run'], method=r['method_id'], error=f'{type(ex).__name__}: {ex}'[:200])
        out.write(json.dumps(rec) + '\n'); out.flush()
