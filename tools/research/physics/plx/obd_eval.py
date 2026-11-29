# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate one obd-solar output board (run from the obd-all tree's haslam/ with PYTHONPATH=src, KiCad env):
relation distances, place-terms physics at its poses under default knobs, KiCad DRC, and the routed module physics of
the physics evaluator's code (FIELD_SRC/../.. tools/haslamres/physics_board.py) -> one JSON."""
import json, math, os, subprocess, sys
from pathlib import Path
out_board, inp, res = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.place.stubs import make_terms
b = load(out_board)
br = build(b)
intent = json.loads(inp.with_suffix('').with_suffix('.haslam_intent.json').read_text()) if False else \
    json.loads(Path(str(inp).replace('.kicad_pcb', '.haslam_intent.json')).read_text())
by = {fp.ref: fp for fp in b.footprints}
def dist(a, bspec):
    ref, _, pin = bspec.partition('.')
    A, B = by.get(a), by.get(ref)
    if A is None or B is None:
        return None
    pb = [p for p in B.pads if not pin or str(p.number) == pin]
    return round(min(math.hypot(p.x - q.x, p.y - q.y) for p in A.pads for q in pb), 2)
rel = {r['id']: dist(r['a'], r['b']) for r in intent.get('relations') or [] if r.get('kind') == 'near'}
t, _ = make_terms(b, br)
poses = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in b.footprints}
rows = t.breakdown(poses)
phys = {r['id']: dict(kind=r['kind'], value=round(r['value'], 3), u=round(r['util'], 3)) for r in rows
        if r['kind'] in ('commutation', 'coupling', 'decap')}
rep = dict(board=str(out_board), relations_mm=rel, place_terms_total=round(t.total(poses), 3), place=phys)
# KiCad DRC
from haslam.route import drc as D
d = res.parent / 'drc'
try:
    st = D.stage_board(str(out_board), str(inp), d)
    s = D.summary(D.run(st, d / 'drc.json', timeout=1800))
    rep['drc'] = dict(unconnected=s['unconnected'], errors=s['errors'], by_type=s['by_type'])
except Exception as e:  # noqa: BLE001
    rep['drc'] = dict(error=f'{type(e).__name__}: {e}'[:300])
# routed module physics at the evaluator's code
fs = os.environ.get('FIELD_SRC')
if fs:
    pb = Path(fs).parents[1] / 'tools' / 'haslamres' / 'physics_board.py'
    po = res.parent / 'physics.json'
    r = subprocess.run([sys.executable, str(pb), '--input', str(inp), '--board', f'arm={out_board}', '--out', str(po)],
                       env=dict(os.environ, PYTHONPATH=fs, OMP_NUM_THREADS='1'), capture_output=True, text=True, timeout=3600)
    try:
        rep['routed'] = json.loads(po.read_text())['boards']['arm']
    except Exception as e:  # noqa: BLE001
        rep['routed'] = dict(error=(r.stderr or str(e))[-400:])
res.write_text(json.dumps(rep, indent=1) + '\n')
print(json.dumps(dict(drc=rep['drc'], place_total=rep['place_terms_total'])))
