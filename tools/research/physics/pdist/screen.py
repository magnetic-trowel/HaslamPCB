# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which boards does the distribution term price? Per board id: the priced chains with their utilisation at the
human placement (what the term would build in a placement run). Boards with none place exactly as without it.

    python screen.py SUITE.txt [...] --out screen.jsonl
"""
import argparse
import json
import os
import time

from haslam.board.kicad_file import load
from haslam.place.stubs import make_brief, make_terms

ap = argparse.ArgumentParser()
ap.add_argument('suites', nargs='+')
ap.add_argument('--out', required=True)
ap.add_argument('--corpus', default=os.path.expanduser('~/haslam-boards/boards'))
a = ap.parse_args()
ids = []
for s in a.suites:
    ids += [x.strip() for x in open(s) if x.strip() and not x.startswith('#')]
with open(a.out, 'w') as fo:
    for bid in dict.fromkeys(ids):
        t0 = time.time()
        row = dict(id=bid)
        try:
            b = load(os.path.join(a.corpus, bid, 'board.kicad_pcb'))
            br, _ = make_brief(b)
            T, _ = make_terms(b, br, distribution=True)
            P = {f.uuid: (f.x, f.y, f.rot, f.side) for f in b.footprints}
            row['chains'] = [dict(id=r['id'], u=round(r['util'], 4), I_A=r['info']['I_A'], l_star=round(r['info']['l_star_mm'], 1),
                                  nets=r['info']['nets']) for r in T.breakdown(P) if r['kind'] == 'distribution']
            row['warn'] = [w for w in T.warnings if w.startswith('distribution')]
        except Exception as e:  # noqa: BLE001
            row['error'] = f'{type(e).__name__}: {e}'[:300]
        row['s'] = round(time.time() - t0, 2)
        fo.write(json.dumps(row) + '\n')
        fo.flush()
