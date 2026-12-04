# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Placement arm P3 (push_blockers) and the blocker analysis of a routed board.

    python push_blockers.py ROUTER_ARM INPUT OUTPUT --seed S --time T --workdir W [--rounds 4]
    python push_blockers.py --blockers ROUTED.kicad_pcb [--json OUT]

Rounds: route INPUT with ROUTER_ARM (its arms.json command), score the routed board (kicad-cli DRC on the board's own
rules: open connections and errors; run_arm.width_measures: neck mm), then name the blockers of every too-narrow
stretch: a power-net track narrower than 0.95 x its class beyond 1 mm of every same-net pad, and the other-net
copper (pads by part, tracks, vias) within w/2 + c of its centreline (w, c the class width and clearance). Each
stretch's corridor (the segment buffered by w/2 + c, less 1 mm around same-net pads) becomes a reserved area
(haslam.place.power_room Reserve kind 'push', pads only); the placement for the next round is the input with every
part that has an other-net pad in any corridor reserved so far moved by the smallest legal step
(power_room.Mover: courtyards legal, outline kept, hot loops within LOOP_CAP of the input). The pass always starts
from INPUT with the reserves of all rounds so far, so displacement and hot loops are measured against the input.
Stops when no movable blocker is left or after --rounds routes; keeps the best round (fewest open connections, then
DRC errors, then neck mm) as OUTPUT and its placement report as W/placement.json (with every round's row).

This analysis stands in for the patched fork's blocker log (`Neck rewiden net ...: below class width beside: ...`):
with neck_rewiden_end the fork's end sweep does not log blockers, and the haslam-router arms have no such log; the
geometry here names the same obstacles from the routed board itself, whichever router drew it.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_arm  # noqa: E402
from haslam.route.drc import kicad_cli  # KiCad's CLI, also through HASLAM_KICAD_WRAP (a container KiCad)

REACH, TOL = 1.0, 0.05


def blockers(pcb):
    """(rows, corridors): rows per power net {net, narrow_mm, blockers {name: mm}}; corridors [Reserve dicts]."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.place import power_room as PR
    b = load(pcb, rules=True)
    ctx = PR.context(b, loops=False)
    pads = {ref: ctx.pads(ref, ctx.poses0[ref]) for ref in ctx.fps}
    same = defaultdict(list)
    for ref, pp in pads.items():
        for p, g in pp:
            if p.net:
                same[p.net].append(g)
    zones = defaultdict(list)
    for z in b.zones:
        zones[(z.net, tuple(z.layers))].append(z.outline)
    rows, corr = [], []
    for net, (w, c) in sorted(ctx.power.items()):
        g = w / 2 + c
        reach = unary_union(same[net]).buffer(REACH) if same[net] else None
        zone = unary_union([o for (n, _l), os in zones.items() if n == net for o in os]) if zones else None
        stretch = []
        for t in b.tracks:
            if t.net != net or t.width >= (1 - TOL) * w or t.layer not in ("F.Cu", "B.Cu"):
                continue
            seg = LineString([t.start, t.end])
            if reach is not None:
                seg = seg.difference(reach)
            if zone is not None and not zone.is_empty:
                seg = seg.difference(zone)
            if seg.is_empty or seg.length < 0.05:
                continue
            stretch.append((seg, t.layer))
        if not stretch:
            continue
        blk = defaultdict(float)
        for seg, layer in stretch:
            area = seg.buffer(g, cap_style="flat")
            for ref, pp in pads.items():
                for p, pg in pp:
                    if p.net != net and pg.intersects(area):
                        blk[f"pad {ref}.{p.number} {p.net}"] += seg.length
            for t in b.tracks:
                if t.net != net and t.layer == layer and LineString([t.start, t.end]).buffer(t.width / 2).intersects(area):
                    blk[f"track {t.net}"] += seg.length
            for v in b.vias:
                if v.net != net and Point(v.x, v.y).buffer(v.size / 2).intersects(area):
                    blk[f"via {v.net}"] += seg.length
        narrow = sum(s.length for s, _ in stretch)
        rows.append(dict(net=net, narrow_mm=round(narrow, 2),
                         blockers={k: round(v, 2) for k, v in sorted(blk.items(), key=lambda kv: -kv[1])[:12]}))
        area = unary_union([s.buffer(g, cap_style="flat") for s, _ in stretch])
        if reach is not None:
            area = area.difference(reach)
        if not area.is_empty:
            corr.append(dict(kind="push", net=net, owner="", pin=f"narrow {round(narrow, 1)} mm", courtyards=False,
                             wkt=area.wkt))
    return rows, corr


def score(pcb, src_dir, stem):
    """(unrouted, n_errors, neck_mm) of a routed board on the board's own rules."""
    for ext in ("kicad_pro", "kicad_dru"):
        shutil.copy(src_dir / f"{stem}.{ext}", pcb.with_suffix(f".{ext}"))
    drc = pcb.with_suffix(".drc.json")
    subprocess.run([*kicad_cli(), "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones",
                    "-o", str(drc), str(pcb)], capture_output=True, text=True)
    s = run_arm.drc_summary(json.loads(drc.read_text()))
    nets, _ = run_arm.width_measures(pcb)
    return s["unrouted"], s["n_errors"], round(sum(v["neck_mm"] for v in nets.values()), 2)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("router", nargs="?")
    ap.add_argument("input", nargs="?")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--time", type=int, default=120)
    ap.add_argument("--workdir")
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--blockers", help="only print the blocker analysis of this routed board")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    if a.blockers:
        rows, _ = blockers(a.blockers)
        txt = json.dumps(rows, indent=1)
        if a.json:
            Path(a.json).write_text(txt + "\n")
        print(txt)
        return 0
    inp, out, wd = Path(a.input).resolve(), Path(a.output).resolve(), Path(a.workdir).resolve()
    stem = inp.stem
    spec = run_arm.arms()[a.router]
    py = sys.executable
    reserves = []
    rounds = []
    placed = inp
    place_rep = None
    for k in range(a.rounds):
        rd = wd / f"round{k}"
        rd.mkdir(parents=True, exist_ok=True)
        routed = rd / "board.kicad_pcb"
        cmd = spec["command"].format(input=placed, output=routed, seed=a.seed, time=a.time, workdir=rd, py=py,
                                     repo=run_arm.REPO)
        with open(rd / "log.txt", "w") as log:
            subprocess.run(cmd, shell=True, cwd=rd, env=run_arm.env(), stdout=log, stderr=subprocess.STDOUT,
                           timeout=3 * a.time + 300)
        if not routed.exists():
            rounds.append(dict(round=k, status="no_output"))
            break
        un, ne, neck = score(routed, inp.parent, stem)
        rows, corr = blockers(routed)
        row = dict(round=k, unrouted=un, n_errors=ne, neck_mm=neck, blockers=rows,
                   placement=None if place_rep is None else {kk: place_rep.get(kk) for kk in (
                       "displacement_mm", "displaced", "loop_ratio", "overlaps_after", "outline_unchanged",
                       "extra_unresolved")})
        rounds.append(row)
        print(f"round {k}: unrouted {un} errors {ne} neck {neck}", flush=True)
        if k == a.rounds - 1:
            break
        reserves += corr
        rj = rd / "reserves.json"
        rj.write_text(json.dumps(reserves) + "\n")
        nxt = wd / f"round{k + 1}" / "placed"
        nxt.mkdir(parents=True, exist_ok=True)
        placed_new = nxt / f"{stem}.kicad_pcb"
        pr = nxt / "placement.json"
        subprocess.run([py, "-m", "haslam.place.power_room", "none", str(inp), str(placed_new), "--extra-reserve",
                        str(rj), "--report", str(pr)], env=run_arm.env(), check=True, capture_output=True)
        new_rep = json.loads(pr.read_text())
        if place_rep is not None and new_rep.get("moves") == place_rep.get("moves") or not new_rep.get("moves"):
            rounds[-1]["stop"] = "no movable blocker left (placement unchanged)"
            break
        place_rep = new_rep
        placed = placed_new
    ok = [r for r in rounds if "neck_mm" in r]
    best = min(ok, key=lambda r: (r["unrouted"], r["n_errors"], r["neck_mm"], r["round"]))
    shutil.copy(wd / f"round{best['round']}" / "board.kicad_pcb", out)
    rep = {}
    if best["round"] > 0:
        rep = json.loads((wd / f"round{best['round']}" / "placed" / "placement.json").read_text())
    else:
        rep = dict(mode="push_blockers", displacement_mm=0.0, displaced={}, outline_unchanged=True)
    rep["mode"] = "push_blockers"
    rep["kept_round"] = best["round"]
    rep["rounds"] = rounds
    (wd / "placement.json").write_text(json.dumps(rep, indent=1, default=str) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
