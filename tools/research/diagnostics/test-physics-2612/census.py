#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""census.py LIST NPROC OUT: per board the converter cells (switch refs, inductor), and series filter elements at converter inputs."""
import sys, json, warnings; warnings.filterwarnings('ignore')
from pathlib import Path
def one(b):
    from haslam.board import kicad_file
    from haslam.circuit import brief as B
    try:
        bd = kicad_file.load(Path.home()/f'haslam-boards/boards/{b}/board.kicad_pcb'); br = B.build(bd)
        parts = br['parts']; ref = {u: q['ref'] for u, q in parts.items()}; kind = {q['ref']: (q.get('kind'), q.get('subtype'), q.get('value')) for q in parts.values()}
        nets = {f.ref: {} for f in bd.footprints}
        for f in bd.footprints:
            for p in f.pads:
                if p.net: nets[f.ref].setdefault(p.net, []).append(p.number)
        on = {}
        for r, d in nets.items():
            for n in d: on.setdefault(n, set()).add(r)
        gnd = {n for n, r in br['nets'].items() if (r or {}).get('role') == 'ground'}
        k = lambda r: (kind.get(r) or ('?',))[0]
        cells = []; vin = set(); lset = set()
        for s in br['structures']:
            if s['kind'] != 'commutation_cell': continue
            sw = s.get('switches') or {}; c = ref.get(s.get('controller')); ex = s.get('excite') or {}
            r = dict(id=s['id'], cls=s.get('class'), ctrl=c, rail=s.get('rail'), vin=s.get('vin'), vout=s.get('vout'), sw=s.get('sw'), high=ref.get(sw.get('high')), low=ref.get(sw.get('low')), rect=ref.get(sw.get('rectifier')),
                     integrated=s.get('integrated_switches'), L=ref.get(s.get('inductor')), I=ex.get('I'), V=ex.get('V'), t_sw=ex.get('t_sw_ns'), f_sw=ex.get('f_sw_Hz') or ex.get('f_sw'), exk=sorted(ex))
            cells.append(r); lset |= {r['L']}
            inn = s.get('vin') if s.get('class') == 'boost' else s.get('rail'); r['input'] = inn; vin.add(inn)
        filt = []
        for n in vin:
            for x in on.get(n, ()) if n and n not in gnd else ():
                if k(x) in ('ferrite', 'inductor', 'common_mode_choke') and x not in lset:
                    oth = [m for m in nets[x] if m != n and m not in gnd]
                    if len(nets[x]) > 2 and k(x) != 'common_mode_choke' or not oth: continue
                    for m in oth[:1]:
                        cap = lambda q: sorted((y, (kind.get(y) or (0, 0, 0))[2]) for y in on[q] if k(y) == 'capacitor' and set(nets[y])-{q} & gnd)
                        filt.append(dict(part=x, kind=kind[x], noisy=n, clean=m, caps_noisy=cap(n), caps_clean=cap(m), conn=sorted(y for y in on[m] if k(y) == 'connector'), n_clean=len(on[m])))
        ser = []
        for x in nets:
            if k(x) in ('ferrite', 'inductor', 'common_mode_choke') and x not in lset and len(nets[x]) == 2:
                m = [q for q in nets[x] if q not in gnd]
                if len(m) == 2:
                    cap = lambda q: sum(1 for y in on[q] if k(y) == 'capacitor' and set(nets[y])-{q} & gnd)
                    ser.append(dict(part=x, kind=kind[x], a=m[0], b=m[1], ca=cap(m[0]), cb=cap(m[1]), conn=[[y for y in on[q] if k(y) == 'connector'][:3] for q in m], n=[len(on[q]) for q in m], cell=[q in vin for q in m]))
        return b, dict(cells=cells, filters=filt, series=ser, layers=len(bd.stackup.copper) if bd.stackup else None)
    except Exception as e: return b, dict(err=repr(e)[:200])
if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    bs = Path(sys.argv[1]).read_text().split()
    with ProcessPoolExecutor(int(sys.argv[2])) as ex, open(sys.argv[3], 'w') as f:
        for b, r in ex.map(one, bs, chunksize=4): f.write(json.dumps([b, r])+'\n'); f.flush()
