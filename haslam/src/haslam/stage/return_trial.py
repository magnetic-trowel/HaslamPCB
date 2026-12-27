# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent per-layer return trials on a routed host. Never replace the delivery."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path

import shapely as sh

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.physics import width_check
from haslam.route import drc, host_close, journal, land_balance
from haslam.route.critical_write import new_uuid
from . import copper, integrate, legal


def domains(board):
    """Only existing, single-layer soft feeds can yield territory."""
    layers = {}
    for z in board.zones:
        name = z.name or ""
        if (name.startswith("haslam-pst:") and name.endswith(integrate.SOFT_SUFFIX)
                and ":feed:" in name and len(z.layers) == 1):
            cell = name[len("haslam-pst:"):name.index(":feed:")]
            if cell:
                layers.setdefault(next(iter(z.layers)), []).append((cell, z))
    return layers


def proposal(board, layer, owned, requested):
    """Preserve old feed territories close to held boundaries. KiCad verifies actual fills."""
    orders = {z.priority for _, z in owned}
    if len(orders) != 1 or any(z.locked for _, z in owned):
        return []
    rows = [r for r in requested if r[1] == layer]
    if not rows:
        return []
    names = {n: name for n, _, _, name, *_ in rows}
    names.update({z.net: z.name for _, z in owned})
    thickness = max(r[5] for r in rows)
    margin = max(copper._track_spec(board, n)[1] for n in names) + thickness
    mask = sh.union_all([q.outline for q in board.zones if layer in q.layers
                         and (q.name or "").startswith("haslam-pst:")
                         and not q.name.endswith(integrate.SOFT_SUFFIX)]).buffer(margin)
    out = []
    for n in sorted(names):
        old = sh.union_all([z.outline for _, z in owned if z.net == n])
        after = sh.union_all([sh.Polygon(r[0], r[1:]) for net, _, r, *_ in rows if net == n])
        # Cutting around a protected core can sever entire new islands.
        # Require routed access for a new piece. Never infer connectivity
        # merely because the parent domain contained a centreline.
        paths = []
        for t in board.tracks:
            if t.net == n and t.layer == layer:
                from haslam.route.copper import arc_points
                pts = arc_points(t.start, t.mid, t.end) if t.mid else (t.start, t.end)
                paths.append(sh.LineString(pts))
        access = sh.STRtree(paths)
        for p in sh.get_parts(old.intersection(mask).union(after.difference(mask))):
            if not p.intersects(old) and not len(access.query(p, predicate="intersects")):
                continue
            if p.geom_type == "Polygon" and not p.buffer(-thickness / 2).is_empty:
                rings = [list(p.exterior.coords)] + [list(h.coords) for h in p.interiors]
                out.append((n, layer, rings, names[n], next(iter(orders)), thickness, new_uuid()))
    return out


def compare(before, after):
    """Report all changes. Never let loss disappear through a missing solve."""
    def losses(w):
        return {n: d["loss_w"] for n, d in w["nets"].items() if d.get("loss_w") is not None}
    a, b = losses(before), losses(after)
    same = (bool(a) and a.keys() == b.keys() and all(
        math.isfinite(v) and v >= 0 for v in (*a.values(), *b.values())) and not any(
        w.get("plan_error") or w.get("unresolved_inputs") for w in (before, after))
        and before["nets"].keys() == after["nets"].keys()
        and all(all(d.get(k) == after["nets"][n].get(k) for k in
                    ("basis", "i_max", "frequency_hz", "resistance_model", "confidence"))
                for n, d in before["nets"].items()))
    return dict(comparable=same, delta_W=sum(b.values()) - sum(a.values()) if same else None,
                missing=sorted(a.keys() - b.keys()), added=sorted(b.keys() - a.keys()),
                before_fail=before["fail"], after_fail=after["fail"],
                delta_by_net_W={n: b[n] - a[n] for n in sorted(a.keys() & b.keys())})


def explore(path, folder, netlist, **kwargs):
    folder.mkdir(parents=True, exist_ok=False)
    board = load(path, rules=True)
    layers = domains(board)
    report = dict(source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), trials=[],
                  purpose="advisory DC alternatives only, original delivery unchanged")
    if not layers:
        return dict(report, reason="no soft feeds")
    cells = {cell for owned in layers.values() for cell, _ in owned}
    feeds = integrate.feed_currents(board, path, [])
    zones, _ = integrate.feed_copper(board, None, cells, feeds, dict.fromkeys(cells, "full"),
                                     share_returns=True)
    requested = integrate._apart(board, zones)
    base = drc.stage_board(path, path, folder / "base")
    d = drc.run(base, folder / "base.json", cache=False)
    report["drc"] = drc.summary(d)
    fills = pcbnew_io.zone_fills(base)["zones"]
    if not host_close.core_zones(fills):
        return dict(report, reason="missing held zones")
    before = width_check.check(str(base), str(netlist), **kwargs)
    (folder / "width.json").write_text(json.dumps(before, indent=2))
    baseline = land_balance.screen(base)
    (folder / "assembly.json").write_text(json.dumps(baseline, indent=2))
    report["assembly_complete"] = baseline["complete"]
    report["warnings"] = [x["ref"] for x in baseline["warnings"]]
    for i, (layer, owned) in enumerate(sorted(layers.items())):
        row = dict(layer=layer, retained_core_and_no_new_errors=False)
        report["trials"].append(row)
        try:
            new = proposal(board, layer, owned, requested)
            if not new:
                row["reason"] = "no compatible proposal"
                continue
            work = folder / str(i)
            dst = drc.stage_board(path, path, work)
            copper._remove_zones(dst, dst, [z.uuid for _, z in owned])
            copper._append_zones(dst, new)
            check = drc.run(dst, work / "drc.json", cache=False)
            def warnings(doc):
                return Counter(v["type"] for v in doc["violations"] if v["severity"] == "warning")
            row["additional_warnings"] = dict(warnings(check) - warnings(d))
            row["drc"] = drc.summary(check)
            row["comparison"] = legal.compare(check, d)
            row["worse"] = journal.judge([d], check)
            row["lost_core"] = host_close.lost_core(fills, pcbnew_io.zone_fills(dst)["zones"])
            if row["lost_core"] or row["worse"] or not row["comparison"]["ok"]:
                continue
            row["retained_core_and_no_new_errors"] = True
            row["sha256"] = hashlib.sha256(dst.read_bytes()).hexdigest()
            after = width_check.check(str(dst), str(netlist), **kwargs)
            (work / "width.json").write_text(json.dumps(after, indent=2))
            row["stress"] = compare(before, after)
            screen = land_balance.screen(dst)
            (work / "assembly.json").write_text(json.dumps(screen, indent=2))
            row["assembly_complete"] = screen["complete"]
            row["warnings"] = [x["ref"] for x in screen["warnings"]]
            row["new_assembly_warnings"] = sorted(set(row["warnings"]) - set(report["warnings"]))
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("board", "netlist", "folder"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    result = explore(args.board.resolve(), args.folder.resolve(), args.netlist.resolve())
    (args.folder / "trial.json").write_text(json.dumps(result, indent=2) + "\n")
