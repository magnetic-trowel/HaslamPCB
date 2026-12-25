#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""t7.py BOARDS.json IDX: capacitance between the two sides of each series inductor / ferrite, human and ours, against the part's own impedance at 30 MHz."""
import sys, os, json, gzip, shutil, tempfile, math, re, traceback, resource, time
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of
from haslam.em.kicad import BoardMesh
from haslam.em.static import Electrostatic
from haslam.excite.capacitive import stack_of
from haslam.circuit import values as V
S = Path(os.environ['S']); row = json.load(open(sys.argv[1]))[int(sys.argv[2])]; b = row['board']; out = S/'out7'/f'{b}.json'; out.parent.mkdir(exist_ok=True)
cen = dict(json.loads(l) for l in open(S/'c110.jsonl'))[b]
def zpart(k):
    kind, _s, v = k; v = str(v or '')
    if kind == 'inductor' and v != 'FB':
        L = V.inductance(v); return ('L', L) if L else (None, None)
    m = re.search(r'(\d+(?:\.\d+)?)\s*(?:R|Ω|Z|@| )', v+' '); r = float(m.group(1)) if m else None
    m = re.match(r'BLM\d+[A-Z]+(\d)(\d)(\d)', v); r = float(m.group(1)+m.group(2))*10**int(m.group(3)) if m else r
    return ('R', r or 600.0)
fl = [f for f in cen.get('series', []) if (f['ca'] or f['cb'])]
fl = [dict(f, z=zpart(f['kind'])) for f in fl]; fl = [f for f in fl if f['z'][0] and not (f['z'][0] == 'L' and f['z'][1] < 0.5e-6)]
if not fl or out.exists(): sys.exit()
wd = Path(tempfile.mkdtemp(prefix='t7-', dir=S)); src = Path.home()/'haslam-boards/boards'/b; rec = dict(board=b, arms={})
for arm in ('human', 'route', 'jf'):
    if not row.get(arm): continue
    r = rec['arms'][arm] = []; t0 = time.time()
    try:
        d = wd/arm; d.mkdir(); p = d/'board.kicad_pcb'; p.write_bytes(gzip.open(row[arm]+'/output.kicad_pcb.gz').read())
        for e in ('.kicad_pro', '.kicad_dru'):
            if (src/('board'+e)).exists(): shutil.copy2(src/('board'+e), p.with_suffix(e))
        bd = load(p); fills = fills_of(p); from shapely.ops import unary_union
        x0, y0, x1, y1 = unary_union(bd.outline).bounds if isinstance(bd.outline, list) else bd.outline.bounds
        pitch = max(0.2, math.sqrt((x1-x0)*(y1-y0)/160000)); rec['pitch'] = pitch
        bm = BoardMesh(p, (x0, y0, x1, y1), pitch, nsub=1, b=bd, fills=fills); st, zs = stack_of(bm, bd.stackup); es = Electrostatic(bm.m, st, zs)
        nets = sorted({f['a'] for f in fl} & set(bm.m.nets)); cols, _ = es.capacitance(nets, tol=1e-5)
        for f in fl:
            col = cols.get(f['a']) or {}; Cm = -col.get(f['b'], 0.0); w = 2*math.pi*30e6; k, z = f['z']; Zl = w*z if k == 'L' else z
            r.append(dict(part=f['part'], val=f['kind'][2], k=k, z=z, Cm_pF=Cm*1e12, C_self_pF=col.get(f['a'], 0)*1e12, ratio30=Zl*w*Cm, conn=bool(f['conn'][0] or f['conn'][1]), cell=any(f['cell'])))
    except Exception: rec.setdefault('err', {})[arm] = traceback.format_exc()[-500:]
    rec[arm+'_s'] = time.time()-t0
rec['cpu'] = sum(sum(resource.getrusage(w)[:2]) for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
out.write_text(json.dumps(rec, indent=0, default=float)); shutil.rmtree(wd, ignore_errors=True)
