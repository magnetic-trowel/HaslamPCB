#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""t8.py BOARDS.json IDX: loss that a converter inductor's stray field drives in all copper under and around it (closed rings included), upper bound, against the stage's loss.
Winding = one loop the size of the body at half its height; its ampere-turns store the whole ripple energy in air (an unshielded part's worst case)."""
import sys, os, json, gzip, shutil, tempfile, math, traceback, resource, time
from pathlib import Path
import shapely, shapely.ops
from shapely.geometry import box
from shapely.ops import unary_union
from haslam.board.kicad_file import load
from haslam.board import transform
from haslam.route.critical_recheck import fills_of, pad_poly
from haslam.physics.boardview import body_z
from haslam.physics import converter as CV
from haslam.circuit import values as V
from haslam.em import kicad as K, solve as ES
from haslam.em.mesh import Layer
S = Path(os.environ['S']); row = json.load(open(sys.argv[1]))[int(sys.argv[2])]; b = row['board']; out = S/'out8b'/f'{b}.json'; out.parent.mkdir(exist_ok=True)
cen = dict(json.loads(l) for l in open(S/'c110.jsonl'))[b]; cells = {c['L']: c for c in cen['cells'] if c['L']}
if not cells or out.exists(): sys.exit()
lay0 = K.layers_of; WZ = {}
def layers(st, nsub=2):
    l = lay0(st, nsub); w = Layer('WIND', (l[0].z+l[0].t+WZ['h']) if WZ['side'] == 'F' else l[-1].z-WZ['h']-0.05, 0.05, 1); return [w]+l if WZ['side'] == 'F' else l+[w]
K.layers_of = layers
def wind(bd, fills, body, f, copper=True, pitch=0.2, slits=(), win=None, cut=None):
    x0, y0, x1, y1 = body.bounds; m = 4.0; win = win or (x0-m, y0-m, x1+m, y1+m)
    bm = K.BoardMesh(None, win, pitch, nsub=2, b=bd, fills=fills, nets=None if copper else {'__none__'})
    for net, l, sg in slits:
        j = bm.m.cells_in(sg); k = bm.li[l]; c_ = j & (bm.m.lab[k] == bm.m.net_id(net)); cut is not None and cut.append(int(c_.sum())); bm.m.lab[k][c_] = -1
    s = min(x1-x0, y1-y0); w = max(0.2*s, 3*pitch); cx, cy = (x0+x1)/2, (y0+y1)/2; o = body.buffer(-0.05*s, join_style=2); ann = o.difference(o.buffer(-w, join_style=2)); g = 1.5*pitch
    ann = ann.difference(box(cx-g, cy, cx+g, y1+1)); l = bm.li['WIND']; bm.m.paint(l, '__w', ann)
    yy = (o.bounds[3]+o.bounds[3]-w)/2
    for nm, x in (('w+', cx+g+pitch), ('w-', cx-g-pitch)): bm.m.terminal(nm, l, xy=(x, yy), net='__w')
    bm.m.port('w', 'w+', 'w-'); r = ES.solve(bm.m, [f], tol=1e-7); return float(r['R'][0, 0, 0]), float(r['L'][0, 0, 0])
rec = dict(board=b, arms={}); wd = Path(tempfile.mkdtemp(prefix='t8-', dir=S)); src = Path.home()/'haslam-boards/boards'/b
for arm in ('human', 'route', 'jf'):
    if not row.get(arm): continue
    r = rec['arms'][arm] = []; t0 = time.time()
    try:
        d = wd/arm; d.mkdir(); p = d/'board.kicad_pcb'; p.write_bytes(gzip.open(row[arm]+'/output.kicad_pcb.gz').read())
        for e in ('.kicad_pro', '.kicad_dru'):
            if (src/('board'+e)).exists(): shutil.copy2(src/('board'+e), p.with_suffix(e))
        bd = load(p); fills = fills_of(p)
        for f in bd.footprints:
            c = cells.get(f.ref)
            if not c: continue
            pads = unary_union([pad_poly(f, q) for q in f.pads]); body = pads.envelope; ang = f.rot
            vi, I, fs = abs(c['V'] or 5), c['I'] or 1.0, c['f_sw'] or 1e6; D = 0.5; Lh = V.inductance(str(f.value)) or V.inductance(str((f.fields or {}).get('Value')))
            # ripple at D = 1/2, its largest: dI = V D (1-D) / (f L); without a readable value 30 % of the load current
            dI = vi*0.25/(fs*Lh) if Lh else 0.3*I; Lh = Lh or vi*0.25/(fs*dI); E2 = Lh*(dI**2/12)          # L I_rms^2 of the ripple
            WZ.update(h=0.5*body_z(f.lib_id, f.value), side=f.side)
            eta = CV.ETA[1]; vo = 0.5*vi; loss = vo*I*(1-eta)/eta
            rings = []; slits = []; far = []; wb = body.buffer(4.0).bounds; lim = box(body.centroid.x-30, body.centroid.y-30, body.centroid.x+30, body.centroid.y+30)
            for net in {t.net for t in bd.tracks}|set(fills):
                for l in bd.stackup.copper:
                    gs = list((fills.get(net) or {}).get(l) or [])+[shapely.LineString([t.start, t.end]).buffer(t.width/2) for t in bd.tracks if t.net == net and t.layer == l]
                    if not gs: continue
                    for q in shapely.get_parts(unary_union(gs)):
                        for h in getattr(q, 'interiors', []):
                            hp = shapely.Polygon(h)
                            if hp.area >= 1.0 and hp.intersection(body).area >= 0.5: 
                                rings.append((net, l, round(hp.area, 1), round(hp.intersection(body).area/body.area, 2)))
                                if not lim.contains(hp.buffer(1.0)): far.append(round(hp.area, 1)); continue
                                hb = hp.buffer(1.0).bounds; wb = (min(wb[0], hb[0]), min(wb[1], hb[1]), max(wb[2], hb[2]), max(wb[3], hb[3]))
                                a_, b_ = shapely.ops.nearest_points(hp.exterior, q.exterior); slits.append((net, l, shapely.LineString([a_, b_]).buffer(0.3)))
            if not slits:
                if rings: r.append(dict(L=f.ref, rings=rings, far=far, ring_share=None))
                continue
            wb = tuple(max(a, b) if k < 2 else min(a, b) for k, (a, b) in enumerate(zip(wb, (-1e9, -1e9, 1e9, 1e9)))); pt = max(0.2, math.sqrt((wb[2]-wb[0])*(wb[3]-wb[1])/60000)); cut = []; kw = dict(pitch=pt, win=wb)
            R1, L1 = wind(bd, fills, body, fs, **kw); R0, L0 = wind(bd, fills, body, fs, copper=False, **kw); P = max(R1-R0, 0)*E2/L0
            Rs = wind(bd, fills, body, fs, slits=slits, cut=cut, **kw)[0]
            r.append(dict(ring_mW=None if Rs is None else (R1-Rs)*E2/L0*1e3, ring_share=None if Rs is None else (R1-Rs)*E2/L0/loss, L=f.ref, val=f.value, V=vi, I=I, f=fs, L_uH=Lh*1e6, dI=dI, body=[round(x, 1) for x in (body.bounds[2]-body.bounds[0], body.bounds[3]-body.bounds[1])], dR_mohm=(R1-R0)*1e3, L0_nH=L0*1e9, L1_nH=L1*1e9, P_mW=P*1e3, stage_mW=loss*1e3, share=P/loss, rings=rings, far=far, cut=cut, pitch=pt, win=[round(z, 1) for z in wb]))
    except Exception: rec.setdefault('err', {})[arm] = traceback.format_exc()[-600:]
    rec[arm+'_s'] = time.time()-t0
rec['cpu'] = sum(sum(resource.getrusage(w)[:2]) for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)); out.write_text(json.dumps(rec, indent=0, default=float)); shutil.rmtree(wd, ignore_errors=True)
