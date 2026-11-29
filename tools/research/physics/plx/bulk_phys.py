# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bulk-cap physics observables for one board's runs (control, bulk-pull arms, human), at the physics evaluator's code.
   bulk_phys.py OUT.jsonl BOARD  (PYTHONPATH = the evaluator's haslam/src; KiCad env)
Per board file: (1) loss.loop_ac (W) per commutation cell (haslam.excite.evaluate scope losses); (2)+(4) the PDN screen
on the routed decap loops (board_physics pdn=True): per rail worst |Z|/Z_t, the highest anti-resonance Q, and whether a
port (connector) feeds the rail (entry rails: hot-plug ringing, zeta = 1/(2Q)); (3) u of the regulator-output and
bypass decap modules (the 10 nH stability budget)."""
import os as _os
from pathlib import Path as _P
RESULTS = _P(_os.environ.get('HASLAM_RESULTS', _P.home() / 'haslam-baselines'))   # the results store (tools/haslamres)
CORPUS = _P(_os.environ.get('HASLAM_CORPUS', _P.home() / 'haslam-boards'))       # the local board corpus
import csv, glob, gzip, json, os, shutil, sys, tempfile, time, traceback
from pathlib import Path
out, board = sys.argv[1], sys.argv[2]
E = RESULTS / 'experiments'
METHODS = {'85993b60': 'control', '1b16ec16': 'bulk', 'd79f5761': 'i2r', 'c37613aa': 'both'}
runs = {}
for f in glob.glob(str(E / 'plx-bulk-pull-*/results.csv')):
    for r in csv.DictReader(open(f)):
        m = METHODS.get(r['method_id'][:8])
        if r['board'] == board and m and r.get('run'):
            runs[(m, r['attempt'])] = r['run']
tmp = Path(os.environ.get('HASLAMQ_SCRATCH') or tempfile.mkdtemp())
items = [(m, a, RESULTS / 'boards' / board / 'runs' / run / 'output.kicad_pcb.gz') for (m, a), run in sorted(runs.items())]
items.append(('human', '-', CORPUS / 'boards' / board / 'board.kicad_pcb'))
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route.critical_recheck import board_physics
from haslam.excite.evaluate import evaluate
done = set()
if os.path.exists(out):
    for l in open(out):
        r = json.loads(l)
        if 'error' not in r:
            done.add((r['arm'], r['attempt']))      # a retried job finishes only what is left
fh = open(out, 'a')
for m, a, src in items:
    if (m, a) in done:
        continue
    rec = dict(board=board, arm=m, attempt=a)
    t0 = time.time()
    try:
        d = tmp / f'{m}-{a}'; d.mkdir(parents=True, exist_ok=True)
        p = d / 'board.kicad_pcb'
        if str(src).endswith('.gz'):
            with gzip.open(src) as f, open(p, 'wb') as g: shutil.copyfileobj(f, g)
        else:
            shutil.copy2(src, p)
        b = load(p); br = build(b, facts=False)
        ph = board_physics(b, brief=br, fills='kicad', pdn=True)
        rec['stability_u'] = {k: v.get('u') for k, v in ph.items() if k.startswith('decap:') and isinstance(v, dict)
                              and (k.endswith(':regulator_output') or k.endswith(':bypass'))}
        pdn = ph.get('_pdn') or {}
        conn_nets = {pad.net for fp in b.footprints for pad in fp.pads if pad.net
                     and (br.get('parts', {}).get(fp.uuid) or {}).get('kind') == 'connector'}
        rails = []
        for r in pdn.get('rails') or []:
            w = r.get('worst') or {}
            qs = [pk.get('Q') for pk in r.get('peaks') or [] if pk.get('Q') is not None]
            rails.append(dict(rail=r.get('rail'), ratio=w.get('ratio'), shape=w.get('shape'), q_worst=w.get('Q'),
                              qmax=max(qs) if qs else None, finding=r.get('finding'), entry=r.get('rail') in conn_nets))
        rec['pdn'] = rails
        rec['pdn_error'] = pdn.get('error')
        ev = evaluate(str(p), scope='losses', cell_pitch=0.125, log=lambda *x: None)   # 0.125 mm as obd-solar's eval
        la = {}
        for o in ev.get('observations') or []:
            if o.get('id') != 'loss.loop_ac':
                continue
            vals = sorted(v for v in o.get('values') or [] if v is not None)
            la[(o.get('scope') or {}).get('from_struct') or o.get('label', '')[:40]] = dict(
                median=vals[len(vals) // 2] if vals else None, open=bool(o.get('open')), capped=o.get('capped_at'))
        rec['loop_ac_W'] = la
    except Exception as e:  # noqa: BLE001
        rec['error'] = f'{type(e).__name__}: {e}'[:300]
        rec['tb'] = traceback.format_exc()[-600:]
    rec['s'] = round(time.time() - t0, 1)
    fh.write(json.dumps(rec, default=str) + '\n'); fh.flush()
