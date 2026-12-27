# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Return vias: a reference-net via next to each signal layer change that has none (finish part `return_vias`).

    python -m haslam.route.return_vias IN OUT [--report R.json] [--no-gate]

haslam.physics.return_path finds the layer changes of a judged net whose two reference layers are the same net with no
via or through pad of it nearby (`return_via` findings: the return current spreads between the planes to the nearest
one, L = mu0 t / pi ln(d / r)). Each finding names `return_within_mm`, the distance at which a return via brings the
step on the signal, L / (Z0 t_r), under the critic's info floor. This pass puts one via of the reference net at the
nearest legal spot within that distance (critical_space.Space: clearances, holes, edges), where the reference net's fill
already covers half the via's land on both reference layers (so the planes reach the barrel), nearest first. A finding with no legal
spot is reported (`unfixed`) and left.

Off by default: it runs only when `return_vias` is in finish's parts (bridge option finish_parts), until a sprint A/B
shows it does not cost completion or DRC. In finish it runs with gate=False and its vias go through finish's one DRC
gate as journal entries, one per signal via; standalone it gates itself (DRC by type and unconnected, all or nothing).
"""
from __future__ import annotations
from haslam import settings as _settings

import argparse
import json
import math
import shutil
import tempfile
from pathlib import Path

from shapely.geometry import Point

from haslam.budget import now as clock_now

from . import critical_write as W

DEFAULTS = dict(
    step=0.1,               # mm between candidate rings
    n_ang=24,               # candidates per ring at least
    max_vias=200,           # vias the pass adds at most
    cover=0.5,              # share of the via's land the reference fill must already cover on both layers (the
                            # refill then joins the barrel; a spot the fill does not reach is no return)
)


def candidates(x, y, r_sig, r_via, reach, step=0.1, n_ang=24):
    """Via centres around a signal via at (x, y), nearest first: rings from the two barrels touching to `reach`."""
    out = []
    d = r_sig + r_via + step
    while d <= reach + 1e-9:
        m = max(n_ang, int(2 * math.pi * d / step))
        out += [(d, x + d * math.cos(2 * math.pi * k / m), y + d * math.sin(2 * math.pi * k / m)) for k in range(m)]
        d += step
    return out


def plan(board_path, opts=None, log=print):
    """(vias [(net, x, y, size, drill, uuid, locked)], rows, findings): one via per fixable return_via finding."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.physics import return_path as RP
    from .arcs import fix_space_arcs
    from .bridge import severities
    from .critical_recheck import fills_of
    from .critical_space import Space
    o = _settings.merge("return_vias", DEFAULTS, opts)
    path = Path(board_path).resolve()
    board = load(path)
    brief = build(board)
    fills = fills_of(path)
    res = RP.analyze(board, brief=brief, fills=fills)
    todo = [f for f in res["findings"] if f["kind"] == "return_via"]
    if not todo:
        return [], [], res
    with tempfile.TemporaryDirectory(prefix="haslam-rv-") as d:
        info = pcbnew_io.export_dsn(path, Path(d) / "board.dsn")
    sp = Space(board, info, sev=severities(path), opts=dict(no_corridors=False))
    fix_space_arcs(sp, board.tracks)
    from .stage_fill import HeldFill
    held = HeldFill(sp, fills)
    sig = {v.uuid: v for v in board.vias}
    vias, rows = [], []
    for f in todo[:o["max_vias"]]:
        v, net = sig.get(f["via"]), f["ref_net"]
        D, dr = sp.via_size(net)
        rv = D / 2
        la, lb = f["ref_layers"]
        cover = [fills.get(net, {}).get(ly) or [] for ly in (la, lb)]
        row = dict(via=f["via"], net=f["net"], ref_net=net, dv=f["dv"], within_mm=f["return_within_mm"])
        for dist, x, y in candidates(v.x, v.y, v.size / 2, rv, f["return_within_mm"], o["step"], o["n_ang"]):
            disc = Point(x, y).buffer(rv)
            if not all(sum(g.intersection(disc).area for g in polys) >= o["cover"] * disc.area for polys in cover):
                continue
            if sp.via_violations(net, x, y, size=D, drill=dr, first=True):
                continue
            if held.blocks(net, x, y, D):
                continue
            uid = W.new_uuid()
            sp.add_via(net, x, y, owner=("return-via", f["via"]), size=D, drill=dr, uuid=uid)
            vias.append((net, x, y, D, dr, uid, False))
            row.update(at=[round(x, 3), round(y, 3)], dist_mm=round(dist, 2), uuid=uid)
            break
        else:
            row["unfixed"] = "no legal spot the reference fill reaches on both layers"
        rows.append(row)
    log(f"[return-vias] {len(vias)} of {len(todo)} layer changes given a return via")
    return vias, rows, res


def run(input_path, output_path, opts=None, workdir=None, timeout=900, log=print, gate=True):
    """Plan and write the return vias. gate=False (haslam.route.finish): no DRC; rep["_entries"] holds one journal
    entry per signal via. gate=True: KiCad DRC before and after, the vias kept only when no type gets worse."""
    from . import journal as J
    t0 = clock_now()
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-rv-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    if inp.with_suffix(".haslam_intent.json").exists():       # the brief reads stated edges (t_r_s) from it
        shutil.copy2(inp.with_suffix(".haslam_intent.json"), staged.with_suffix(".haslam_intent.json"))
    vias, rows, res = plan(staged, opts, log)
    rep = dict(board=str(inp), planned=len(vias), findings=res["summary"].get("by_kind", {}).get("return_via", 0),
               unfixed=sum(1 for r in rows if "unfixed" in r), rows=rows, score_in=res["summary"].get("score"))
    out = Path(output_path)
    cand = wd / "out" / "board.kicad_pcb"
    cand.parent.mkdir(parents=True, exist_ok=True)
    if vias:
        W.append_items(staged, cand, vias=vias)
    else:
        shutil.copy2(staged, cand)
    text, new = staged.read_text(encoding="utf-8"), cand.read_text(encoding="utf-8")
    if not gate:
        J.write(new, out, inp)
        keys = {v[5]: "rv:" + r["via"] for v, r in zip(vias, [r for r in rows if "uuid" in r])}
        rep.update(kept=len(vias), gate=False, total_s=round(clock_now() - t0, 2),
                   _entries=J.diff_entries("return_vias", text, new, keys))
        return rep
    from . import drc
    worse = False
    if vias:
        for ext in (".kicad_pro", ".kicad_dru"):
            if staged.with_suffix(ext).exists():
                shutil.copy2(staged.with_suffix(ext), cand.with_suffix(ext))
        s0 = drc.summary(drc.run(staged, wd / "in.drc.json", timeout=timeout))
        s1 = drc.summary(drc.run(cand, wd / "out.drc.json", timeout=timeout))
        worse = s1["unconnected"] > s0["unconnected"] or any(n > s0["by_type"].get(k, 0)
                                                             for k, n in s1["by_type"].items())
        rep.update(drc_in=s0, drc_out=s1)
    shutil.copy2(staged if worse else cand, out)
    for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        s_ = inp.with_suffix(ext)
        if s_.exists() and s_.resolve() != out.with_suffix(ext).resolve():
            shutil.copy2(s_, out.with_suffix(ext))
    rep.update(kept=0 if worse else len(vias), gate=True, total_s=round(clock_now() - t0, 2))
    log(f"[return-vias] {len(vias)} vias {'dropped (DRC worse)' if worse else 'kept'}")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.return_vias", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--report")
    ap.add_argument("--no-gate", action="store_true")
    a = ap.parse_args(argv)
    rep = run(a.input, a.output, gate=not a.no_gate)
    rep.pop("_entries", None)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("findings", "planned", "kept", "unfixed")}))


if __name__ == "__main__":
    main()
