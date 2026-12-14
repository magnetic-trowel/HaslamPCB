#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Test a layer-specific heat request on a scratch copy. The incumbent never changes."""

import argparse
from copy import deepcopy
from pathlib import Path
import json

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.board.model import poly_to_rings
from haslam.circuit.brief import build
from haslam.route import critical_write, drc
from haslam.route.critical_recheck import fills_of
from haslam.stage import thermal, wire
from haslam.stage.copper import net_clearance
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from stage_synth import source_circuit, measured_quotes


def trial(m, request, dst, full, plan, cells, facts, row, *, approach=None, loops=True):
    from shapely.ops import unary_union

    src = Path(m["source"]["stage_board"])
    if dst.resolve() == src.resolve():
        raise ValueError("require a separate scratch copy")
    base = load(str(src))
    a = base.footprint(m["anchor"]["ref"])
    req = thermal.placed(
        request,
        lambda g: transform.place_geom(g, a.x, a.y, a.rot, a.side),
        (lambda l: transform.flip_layer(l, len(base.stackup.copper))) if a.side == "B" else None,
    )
    net, layer = req["net"], req["layer"]
    priority = max([z.priority or 0 for z in base.zones] + [0])
    zones = [
        (
            net,
            layer,
            poly_to_rings(p),
            "stage-thermal",
            priority + j + 1,
            base.rules.track_min or thermal.escape._spec(base, net)[0],
            {"clearance": net_clearance(base, net)},
        )
        for j, p in enumerate(req["geometry"])
    ]
    row.update(layer=layer, requested_mm2=req["added_mm2"], predicted_K=req["predicted_rise_K"])
    dst.parent.mkdir(exist_ok=True, parents=True)
    critical_write.stage(src, dst.parent, dst.stem)
    with critical_write.seeded_uuids(critical_write.uuid_seed(src.read_bytes().hex(), zones)):
        critical_write.append_items(dst, dst, zones=zones)
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"refill failed {verdict}")
    checks = InterfaceChecks()
    exits = deepcopy(m["escapes"])
    board, fills = wire.movable_ports(dst, cells, full, checks, exits, approach=approach)
    checks.contract(full, cells).check(board)
    q = measured_quotes(dst, m["cells"], facts, report, fills=fills) if loops else None
    old = thermal.Scene(base, fills_of(str(src)), plan, m["escapes"])
    new = thermal.Scene(board, fills, plan, exits)

    def metal(s):
        return unary_union(s.grid.sites[layer, net])

    before, after = old.solve(), new.solve()
    row.update(
        state=after["state"],
        before_K=before["peak_rise_K"],
        added_mm2=metal(new).difference(metal(old)).area,
        removed_mm2=metal(old).difference(metal(new)).area,
        relocated=sum(a["port"] != b["port"] for a, b in zip(m["escapes"], exits)),
    )
    if after["state"] != "estimated":
        return

    def rails(s):
        return {r["net"] for r in s.rows if r["state"] == "nominal"}

    def metric(q, k):
        return sum(x[k] for x in q.values())

    row.update(
        after_K=after["peak_rise_K"],
        before_C=before["junction_C"],
        after_C=after["junction_C"],
        before_W=before["copper_W"],
        after_W=after["copper_W"],
        equal_rails=rails(new) == rails(old),
        overload=any(r.get("over_limit") for r in new.rows),
        missing=sum(r["state"] != "nominal" for r in new.rows),
        loop_delta_W=None if q is None else metric(q, "quote_W") - metric(m["quotes"], "quote_W"),
        L_delta_nH=None if q is None else metric(q, "L_nH") - metric(m["quotes"], "L_nH"),
        R_delta_mohm=None if q is None else metric(q, "R_mohm") - metric(m["quotes"], "R_mohm"),
    )
    row["state"] = "refilled"
    # Repeat at finer pitch to expose a misleading gain from coarse grid alignment.
    for label, b, f, e in [("old", base, fills_of(str(src)), m["escapes"]), ("new", board, fills, exits)]:
        s = thermal.Scene(b, f, plan, e, pitch=old.grid.pitch / 2, budget=60000)
        r = s.solve()
        row[label + "_fine_K"] = r.get("peak_rise_K")
        row[label + "_pitch_mm"] = s.grid.pitch
    row["cooler"] = (
        row["old_fine_K"] is not None
        and row["new_fine_K"] is not None
        and row["old_fine_K"] > row["new_fine_K"]
        and row["before_K"] > row["after_K"]
        and (row["before_C"] or 0.0) >= (row["after_C"] or 0.0)
    )


def run(i, doc, dest, ranks, loops):
    src = Path(doc["board"])
    full = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    full.path = str(src)
    facts = operating_facts(src)
    plan = thermal.package_plan(full, facts)
    by = {s["id"]: s for s in build(full, facts=False)["structures"]}
    for m in doc["modules"]:
        g = next(j for j, r in enumerate(doc["groups"]) if r["cells"] == m["cells"])
        for rank, req in enumerate(m["thermal"]["requests"][:ranks]):
            dst = dest / str(i) / f"g{g}" / f"option-{rank}.kicad_pcb"
            row = dict(case=i, group=g, rank=rank, state="rejected")
            try:
                trial(m, req, dst, full, plan, [by[k] for k in m["cells"]], facts, row, loops=loops)
            except Exception as e:
                row.update(state="rejected", error=f"{type(e).__name__}: {e}")
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("heated", type=Path)
    ap.add_argument("dest", type=Path)
    ap.add_argument("--cases", type=int, nargs="+")
    ap.add_argument("--ranks", type=int, default=1)
    ap.add_argument("--thermal-only", action="store_true", help="skip switching-loop quotes, never promote a trial")
    a = ap.parse_args()
    for i, p in enumerate(sorted(a.heated.glob("*/stage.json")), 1):
        if not a.cases or i in a.cases:
            run(i, json.loads(p.read_text()), a.dest, a.ranks, not a.thermal_only)
