# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What each freedom of a held stage is worth on a placed board, per objective (haslam.stage.integrate: nothing is
summed): the least feed loss a legal pose reaches under each freedom, and the routing displaced there.

    m3_effects.py PLACED.kicad_pcb MENU_DIR OUT.json [--final OUT_BOARD]

PLACED: a run's first placement (work/it00/stage_held.hold0.kicad_pcb). MENU_DIR: the board's modules (every Pareto
member: m3_modules.py). --final: the run's delivered board, whose locked parts are taken as the parts placement
will not move (the joint loop locks the placer's pinned and anchored parts). Per cell, each step adding one freedom
(feed in mW at the router's track width, the feed mode "track"):

  as_placed     the variant of least stage watts where the placer put it (legal: whether that pose is legal)
  position      + any legal position, the placed rotation
  rotation      + the four quarter turns
  variant_all   + every variant of the menu (by_class: the best of each port-direction class)
  mirror        the first variant mirrored (what a flip to the other side could reach; its legality on the other
                side is not judged, and the hold cannot write it); mirror_all: over every variant
  feed_modes    at the rotation step's pose: the feed loss and copper area as the router's track, at the width the
                current needs, as the full strip
"""
import argparse
import json
import sys
import time
from pathlib import Path


def least_feed(sp, rotations=True, positions=True, mode="track", exact=True):
    """(feed W, pose, displaced mm^2) of the legal pose of least feed loss, or None. exact False: the geometric test
    alone (a mirrored stage has no module plan for conflicts() to check)."""
    for feed, _moved, pose in sorted((sp.feed(q[:3], mode), q[3], q[:3]) for q in sp.poses(rotations, positions)):
        if sp.legal(pose) and not (exact and sp.exact(pose)):
            return feed, pose, sp.room(pose, mode)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("placed")
    ap.add_argument("menu_dir")
    ap.add_argument("out")
    ap.add_argument("--final", default=None)
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    from haslam.stage import integrate as SI
    b = load(a.placed)
    mods = SI.load_modules(sorted(Path(a.menu_dir).glob("*.module.json")))
    menu = SI.menus(mods)
    held_refs = {(m.get("anchor") or {}).get("ref") for _f, m in mods} | {s.get("ref") for _f, m in mods
                                                                             for s in m.get("slots") or []}
    imm = {f.uuid for f in b.footprints if f.locked}
    if a.final:
        fixed = {f.ref for f in load(a.final).footprints if f.locked} - held_refs
        imm |= {f.uuid for f in b.footprints if f.ref in fixed}
    feeds = SI.feed_currents(b, a.placed, mods)
    out = dict(placed=a.placed, immovable=sorted(f.ref for f in b.footprints if f.uuid in imm), cells={})
    row = lambda r: None if r is None else dict(feed_mW=1e3 * r[0], pose=[round(r[1][0], 2), round(r[1][1], 2), r[1][2]],
                                                displaced_mm2=round(r[2], 3))
    for cell, vs in menu.items():
        t0 = time.time()
        c = out["cells"][cell] = dict(variants=len(vs))
        sps = [(Path(f).name, m, SI.StagePose(b, m, imm, feeds)) for f, m in vs]
        name, m0, sp0 = sps[0]
        if sp0.why:
            c["why"] = sp0.why
            continue
        c["anchors"] = {n: len(v[0]) for n, v in sp0.anchors.items()}
        c["stage_mW"] = {n: None if w is None else 1e3 * w for n, m, _sp in sps for w in [SI.variant_vector(m)["W.stage"]]}
        c["limits"] = {n: {k: round(v, 3) for k, v in SI.variant_vector(m).items() if k.startswith("u.") and v is not None} for n, m, _sp in sps}
        c["as_placed"] = dict(module=name, feed_mW=1e3 * sp0.feed(sp0.placed), legal=bool(sp0.legal(sp0.placed) and not sp0.exact(sp0.placed)),
                              displaced_mm2=round(sp0.room(sp0.placed, "track"), 3))
        c["position"] = row(least_feed(sp0, rotations=False))
        r_rot = least_feed(sp0)
        c["rotation"] = row(r_rot)
        per = []
        for n, m, sp in sps:
            r = None if sp.why else least_feed(sp)
            per.append((n, (m.get("menu") or {}).get("port_class"), r))
        ok = [x for x in per if x[2] is not None]
        if ok:
            n, pc, r = min(ok, key=lambda x: x[2][0])
            c["variant_all"] = dict(row(r), module=n, port_class=pc)
            by = {}
            for n, pc, r in ok:
                if pc not in by or r[0] < by[pc][1][0]:
                    by[pc] = (n, r)
            c["by_class"] = {pc: dict(row(r), module=n) for pc, (n, r) in sorted(by.items(), key=lambda kv: kv[1][1][0])}
        c["no_legal_pose"] = [n for n, _pc, r in per if r is None]
        spm = SI.StagePose(b, m0, imm, feeds, mirror=True)
        c["mirror"] = None if spm.why else row(least_feed(spm, exact=False))
        mm = [least_feed(SI.StagePose(b, m, imm, feeds, mirror=True), exact=False) for _n, m, sp in sps if not sp.why]
        mm = [x for x in mm if x is not None]
        c["mirror_all"] = row(min(mm, key=lambda x: x[0])) if mm else None
        if r_rot is not None:
            c["feed_modes"] = {md: dict(feed_mW=1e3 * sp0.feed(r_rot[1], md), feed_area_mm2=round(sp0.feed_area(r_rot[1], md), 2),
                                        displaced_mm2=round(sp0.room(r_rot[1], md), 3)) for md in SI.FEED_MODES}
        c["s"] = round(time.time() - t0, 1)
    Path(a.out).write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({c: {k: (round(v["feed_mW"], 2) if isinstance(v, dict) and "feed_mW" in v else None)
                          for k, v in d.items() if k in ("as_placed", "position", "rotation", "variant_all", "mirror", "mirror_all")}
                      for c, d in out["cells"].items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
