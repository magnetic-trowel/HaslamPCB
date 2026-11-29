# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bulk-cap distance on the human boards (same measure as bulk_dist.py): bulk_dist_human.py OUT.jsonl BOARD..."""
import os as _os
from pathlib import Path as _P
RESULTS = _P(_os.environ.get('HASLAM_RESULTS', _P.home() / 'haslam-baselines'))   # the results store (tools/haslamres)
CORPUS = _P(_os.environ.get('HASLAM_CORPUS', _P.home() / 'haslam-boards'))       # the local board corpus
import json, sys
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.place.stubs import make_terms

out = open(sys.argv[1], 'a')
for bname in sys.argv[2:]:
    p = CORPUS / 'boards' / bname / 'board.kicad_pcb'
    try:
        bd = load(p)
        t, _ = make_terms(bd, build(bd, facts=False), barrier=0.0, power_pull='bulk')
        poses = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in bd.footprints}
        rows = [x for x in t.breakdown(poses) if x['kind'] == 'bulk']
        rec = dict(board=bname, run='human', method='human', attempt='-', n=len(rows), mm=round(sum(x['value'] for x in rows), 3),
                   per_cap=[round(x['value'], 2) for x in rows])
    except Exception as ex:  # noqa: BLE001
        rec = dict(board=bname, run='human', method='human', error=f'{type(ex).__name__}: {ex}'[:200])
    out.write(json.dumps(rec) + '\n'); out.flush()
