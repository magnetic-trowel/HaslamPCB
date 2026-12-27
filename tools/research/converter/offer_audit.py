# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild cold offers as isolated coupons and check every physical pad in KiCad.

Run with PANEL OUTPUT [--run 82] [--jobs 2]. Each receipt below PANEL/*/*/probeN
is read only. No host enclosure, feeds, thermal sink or external parts
are present. A clean coupon says nothing about host fit or delivery.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import math
from pathlib import Path
from time import monotonic


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def blank(cold, dest, refs):
    """Keep footprint-local pads, keepouts, layers, drill rules and stackup."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import _blocks, _uuid_of
    from haslam.route.drc import stage_board
    original = load(cold)
    wanted = [f.uuid for f in original.footprints if f.ref in refs]
    if len(wanted) != len(refs) or len(set(wanted)) != len(wanted):
        raise ValueError("ambiguous member set")
    path = stage_board(cold, cold, dest)
    text = path.read_text(encoding="utf8")
    # Only board-level objects are stripped. A footprint can itself own
    # tracks, keepouts or mechanical cutouts which must stay with it.
    heads = ("footprint", "module", "gr_[a-z_]+", "dimension", "target", "zone",
             "segment", "arc", "via", "group", "image", "table")
    pos, parts = 0, []
    for kind, start, end in _blocks(text, heads):
        if kind in ("footprint", "module") and _uuid_of(text[start:end]) in wanted:
            continue
        parts.append(text[pos:start])
        pos = end
    parts.append(text[pos:text.rindex(")")])
    parts.append('\n (gr_rect (start 10 10) (end 210 210) (stroke (width 0.05) (type default))'
                 ' (fill no) (layer "Edge.Cuts"))\n)\n')
    path.write_text("".join(parts), encoding="utf8")
    board = load(path)
    if sorted(f.ref for f in board.footprints) != sorted(refs) or board.tracks or board.vias:
        raise ValueError("cannot isolate member footprints")
    return path


def pad_records(board):
    return {p.uuid: dict(ref=f.ref, number=p.number, kind=p.kind, net=p.net, drill=p.drill,
                         slot=p.slot, layers=sorted(p.layers), size=p.size, shape=p.shape,
                         rotation=p.lrot, local=[round(v, 6) for v in (p.lx, p.ly)])
            for f in board.footprints for p in f.pads}


def connectivity(pads, items):
    by_pad = {it["uuid"]: it.get("cluster") for it in items if it["kind"] == "pad"}
    missing, nets = [], defaultdict(lambda: defaultdict(list))
    for uid, pad in pads.items():
        if not pad["net"] or pad["kind"] == "np_thru_hole":
            continue
        cluster = by_pad.get(uid)
        if cluster is None:
            missing.append(uid)
        else:
            nets[pad["net"]][cluster].append(uid)
    return dict(unseen=missing, by_net={n: list(groups.values()) for n, groups in nets.items()},
                split_nets=sorted(n for n in nets if len(nets[n]) > 1))


def reproduction(src, board, data, applied):
    """Independent rigid projection. A KiCad save rounds poses and lands
    to integer nanometres. Allow two such quantizations per coordinate.
    """
    import shapely as sh
    from scipy.optimize import linear_sum_assignment
    tol = .0000021
    errs = []
    anchor = data["anchor"]["ref"]
    refs = [anchor] + [s["ref"] for s in data["slots"]]
    before, after = pad_records(src), pad_records(board)
    if (before.keys() != after.keys() or not all(after)
            or len(after) != sum(len(f.pads) for f in board.footprints)):
        errs.append("pad identities")
    for key in before.keys() & after.keys():
        a, b = before[key], after[key]
        if (max(abs(x-y) for x, y in zip(a.pop("local"), b.pop("local"))) > tol
                or abs(math.remainder(a.pop("rotation") - b.pop("rotation"), 360)) > 1e-5 or a != b):
            errs.append("pad properties " + key)
    if applied["unmatched"] or applied["vias_dropped"] or sorted(applied["locked"]) != sorted(refs):
        errs.append("application")
    fp = {f.ref: f for f in board.footprints}
    a = fp[anchor]
    if (a.side != "F" or abs(math.remainder(a.rot, 360)) > 1e-5
            or math.dist((a.x, a.y), (110., 110.)) > tol):
        errs.append("anchor pose")

    def xy(x, y):
        return (110. + x, 110. + y)

    def role(t):
        return t["net"] if t.get("_board_net") else data["nets"][t["net"]]

    def match(label, left, right, distance):
        if len(left) != len(right):
            errs.append(label+" count")
        elif left:
            costs = [[distance(u, v) for v in right] for u in left]
            if any(costs[i][j] > tol for i, j in zip(*linear_sum_assignment(costs))):
                errs.append(label+" geometry")

    for s in data["slots"]:
        match(s["ref"], s["pads"], [p for p in fp[s["ref"]].pads if p.net],
              lambda u, v: math.dist(xy(u["x"], u["y"]), (v.x, v.y))
              if (role(u), u["number"]) == (v.net, v.number) else 1e6)

    def segment(u, v):
        if (role(u), u["layer"]) != (v.net, v.layer):
            return 1e6
        start, end = xy(*u["a"]), xy(*u["b"])
        return max(abs(u["width"] - v.width),
                   min(max(math.dist(start, p), math.dist(end, q)) for p, q in
                       ((v.start, v.end), (v.end, v.start))))

    match("track", data["tracks"], board.tracks, segment)
    match("via", data["vias"], board.vias,
          lambda u, v: max(math.dist(xy(u["x"], u["y"]), (v.x, v.y)), abs(u["size"] - v.size),
                           abs(u["drill"] - v.drill)) if role(u) == v.net and v.type == "through" else 1e6)
    expected = [(role(z), z["name"], z["layer"],
                 sh.Polygon([xy(*p) for p in z["outline"]],
                            [[xy(*p) for p in hole] for hole in z.get("holes", [])])) for z in data["copper"]]
    match("zone", expected, board.zones,
          lambda u, v: u[3].boundary.hausdorff_distance(v.outline.boundary)
          if (u[0], u[1], [u[2]]) == (v.net, v.name, list(v.layers)) else 1e6)
    return errs


def footprint_matches(source, coupon, pads):
    """Count repeated findings between pads on *one* rigid footprint.
    A source match is still a failed rule.
    """
    def signature(v):
        ids = sorted(i.get("uuid") or "" for i in v["items"])
        if (len(ids) < 2 or not all(uid in pads for uid in ids)
                or len({pads[uid]["ref"] for uid in ids}) != 1):
            return None
        return v["type"], v["description"], tuple(ids)
    def counts(report):
        return Counter(k for v in report["violations"] if v["severity"] == "error" and (k := signature(v)))
    return sum((counts(source) & counts(coupon)).values())


def inspect(cold, file, cell, dest):
    from haslam import module
    from haslam.board.kicad_file import load
    from haslam.board import pcbnew_io
    from haslam.route import drc
    from haslam.stage.mechanics import inspect as mechanics
    from accept19n27 import via_pad_review
    data = json.loads(file.read_text())
    anchor = data["anchor"]["ref"]
    refs = [anchor] + [s["ref"] for s in data["slots"]]
    if data["source"]["cell"] != cell or len(refs) != len(set(refs)):
        raise ValueError("wrong cell or duplicate member")
    src = blank(cold, dest/"blank", refs)
    path = drc.stage_board(src, cold, dest/"check")
    applied = module.apply(src, path, file, anchor, at=(110., 110., 0.))
    board = load(path)
    pads = pad_records(board)
    expected = [len(data.get(k, [])) for k in ("tracks", "vias", "copper")]
    realized = [len(board.tracks), len(board.vias), len(board.zones)]
    report = drc.run(path, dest/"drc.json", cache=False)
    items = pcbnew_io.copper_items(path, clusters=True)
    graph = connectivity(pads, items["items"])
    errors = Counter(v["type"] for v in report["violations"] if v["severity"] == "error")
    warnings = Counter(v["type"] for v in report["violations"] if v["severity"] == "warning")
    opens = report.get("unconnected_count", len(report["unconnected_items"]))
    mech = mechanics(board, {})
    return dict(applied=applied, expected=expected, realized=realized, pads=pads,
                graph=graph, opens=opens, errors=errors, warnings=warnings,
                mechanics=mech, assembly_review=via_pad_review(board),
                coupon_sha256=digest(path), drc_sha256=digest(dest/"drc.json"), kicad=report.get("kicad_version"))


def audit(job):
    cold, file, cell, dest, identity = job
    output = dest/"result.json"
    from haslam.board.kicad_file import load
    started = monotonic()
    data = dict(identity=identity, intrinsic_clean=False)
    if digest(cold) != identity["cold"] or digest(file) != identity["offer"]:
        raise ValueError("source hash mismatch")
    if output.exists():
        data = json.loads(output.read_text())
        if (data["identity"] != identity or data.get("coupon_sha256") != digest(dest/"check/board.kicad_pcb")
                or data.get("drc_sha256") != digest(dest/"drc.json")
                or data.get("blank_sha256") != digest(dest/"blank/board.kicad_pcb")):
            raise ValueError("stale receipt " + str(dest))
        data.pop("failure", None)
    try:
        data.pop("source_pad_errors", None)
        if not output.exists():
            data.update(inspect(cold, file, cell, dest))
        data["blank_sha256"] = digest(dest/"blank/board.kicad_pcb")
        data["drc_sha256"] = digest(dest/"drc.json")
        data["mismatch"] = reproduction(load(dest/"blank/board.kicad_pcb"), load(dest/"check/board.kicad_pcb"),
                                         json.loads(file.read_text()), data["applied"])
        data["reproduced"] = not data["mismatch"]
        source = cold.parent.parent/"source.drc.json"
        if source.exists():
            data["source_pad_errors"] = footprint_matches(json.loads(source.read_text()),
                                                         json.loads((dest/"drc.json").read_text()), data["pads"])
        data["intrinsic_clean"] = bool(data["reproduced"] and not data["errors"] and not data["opens"]
                                      and not data["graph"]["split_nets"] and not data["graph"]["unseen"])
    except Exception as exc:
        data["intrinsic_clean"] = False
        data["failure"] = f"{type(exc).__name__}: {exc}"
    data.setdefault("seconds", monotonic() - started)
    dest.mkdir(exist_ok=True, parents=True)
    tmp = dest/"pending.json"
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False))
    tmp.replace(output)
    return data


def jobs(panel, output, inventory, run=82):
    for board in sorted(p for branch in ("first", "second") for p in (panel/branch).glob("*") if p.is_dir()):
        folder = board/f"probe{run}"
        label = board.name
        if label in inventory:
            raise ValueError("duplicate board label "+label)
        if not (folder/"dispatch.json").exists():
            inventory[label] = dict(missing_dispatch=True)
            continue
        dispatch = json.loads((folder/"dispatch.json").read_text())
        cold, = (folder/"cold").glob("*.kicad_pcb")
        rules = {ext: digest(cold.with_suffix(ext)) for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json")
                 if cold.with_suffix(ext).is_file()}
        inventory[label] = dict(cells=[dict(cell=c["cell"], reason=c.get("reason"), offers=len(c.get("offers", [])))
                                       for c in dispatch["cells"]], sidecars=rules)
        for cell in dispatch["cells"]:
            for offer in cell.get("offers", []):
                file = Path(dispatch["offers"])/offer["file"]
                identity = dict(board=label, topology=cell["topology"], cell=cell["cell"], name=file.name,
                                cold=dispatch["input_sha256"], offer=offer["sha256"], sidecars=rules)
                yield cold, file, cell["cell"], output/label/file.stem, identity


def summarize(rows):
    errors, warnings = Counter(), Counter()
    for row in rows:
        errors.update(row.get("errors", {}))
        warnings.update(row.get("warnings", {}))
    return dict(offers=len(rows), reproduced=sum(bool(r.get("reproduced")) for r in rows),
                intrinsic_clean=sum(r["intrinsic_clean"] for r in rows),
                with_errors=sum(bool(r.get("errors")) for r in rows),
                with_warnings=sum(bool(r.get("warnings")) for r in rows),
                missing_check=sum("failure" in r for r in rows),
                opens=sum(r.get("opens", 0) for r in rows),
                nets_split=sum(len(r.get("graph", {}).get("split_nets", [])) for r in rows),
                unseen_pads=sum(len(r.get("graph", {}).get("unseen", [])) for r in rows),
                mechanical_clear=sum(bool(r.get("mechanics", {}).get("clear")) for r in rows),
                via_pad_cases=sum(bool(r.get("assembly_review", {}).get("findings")) for r in rows),
                unknown_assembly=sum(bool(r.get("assembly_review", {}).get("unknown")) for r in rows),
                source_pad_errors=sum(r.get("source_pad_errors", 0) for r in rows),
                errors=errors, warnings=warnings)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--run", type=int, default=82, help="Cold inspection run number")
    p.add_argument("--reuse", action="store_true", help="Recompute geometry matching from saved KiCad outputs")
    p.add_argument("--sample", action="store_true", help="First offer of each board only")
    args = p.parse_args()
    inventory = {}
    tasks = list(jobs(args.panel, args.output, inventory, args.run))
    if not tasks:
        p.error("no offers for this panel and run")
    if args.sample:
        tasks = list({job[-1]["board"]: job for job in reversed(tasks)}.values())[::-1]
    if not args.reuse and any((job[3]/"result.json").exists() for job in tasks):
        p.error("choose a fresh output directory or explicitly reuse saved results with --reuse")
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for row in pool.map(audit, tasks):
            results.append(row)
            print(row["identity"]["board"], row["identity"]["name"], row["intrinsic_clean"],
                  row.get("opens"), row.get("errors"), str(row.get("failure", ""))[:170], flush=True)
    (args.output/"inventory.json").write_text(json.dumps(inventory, indent=2))
    summary = dict(scope="Cold isolated coupons only. Host fit, external routing, thermal and electrical "
                         "performance, assembly and release are unverified. Missing project files use KiCad "
                         "defaults. Matched source findings are counted as errors. Warnings are separate.",
                   run=args.run, sample=args.sample, reuse_requested=args.reuse, total=summarize(results))
    for key in ("board", "topology"):
        groups = defaultdict(list)
        for row in results:
            groups[row["identity"][key]].append(row)
        summary[key] = {label: summarize(group) for label, group in groups.items()}
    (args.output/"summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
