# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One bounded retry on the assembled host after temporary routing guards leave.

Use the selected placement and its own KiCad fills. Only open nets can
change. Freeze locks, solved copper, all physical parts and all module
zones. Soft spread pours may refill around a join, core pours may not
lose copper. A failed retry leaves the original board alone.
"""
import argparse
import hashlib
from collections import Counter
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.budget import now
from haslam.drc_items import open_nets, unescape
from . import constraints, critical_write, drc, lastmile


def open_counts(report):
    items = report["unconnected_items"]
    if len(items)>=drc.DRC_UNCONNECTED_CAP or report.get("unconnected_count", len(items)) != len(items):
        raise ValueError("incomplete list of opens")
    result = Counter()
    for pair in items:
        names = open_nets({"unconnected_items": [pair]})
        if len(names) != 1:
            raise ValueError("ambiguous open net")
        result[names[0]] += 1
    return result


def improves(before, after):
    def errors(report):
        return Counter(json.dumps(v, sort_keys=True) for v in report["violations"] if v["severity"] == "error")
    return open_counts(after) < open_counts(before) and not errors(after) - errors(before)


def core_zones(fills):
    return [z for z in fills if (z.get("name") or "").startswith("haslam-pst:")
            and not z["name"].endswith(":spread")]


def lost_core(before, after):
    from shapely.ops import unary_union
    later = {z["uuid"]: z for z in core_zones(after)}
    lost = {}
    for zone in core_zones(before):
        next_zone = later.get(zone["uuid"])
        if not next_zone or next_zone["net"] != zone["net"]:
            raise ValueError("missing core zone")
        original = lastmile._fill_polys([zone]).get(zone["net"], {})
        current = lastmile._fill_polys([next_zone]).get(zone["net"], {})
        for layer, pieces in original.items():
            # KiCad stores vertices on a 1 nm grid.
            delta = unary_union(pieces).difference(unary_union(current.get(layer, [])).buffer(.000002))
            if not delta.is_empty:
                lost[zone["uuid"] + "/" + layer] = delta.area
    return lost


def preserved(before, after, nets):
    """Compare all non-routing text and every protected item's original bytes."""
    def signature(path):
        board = load(path)
        mutable = {t.uuid for t in board.tracks + board.vias if not t.locked and unescape(t.net) in nets}
        text = path.read_text(encoding="utf8")
        pos, chunks = 0, []
        for row in critical_write.routing(path):
            if row["uuid"] in mutable:
                chunks.append(text[pos:row["start"]])
                pos = row["end"]
        chunks.append(text[pos:])
        return tuple(line for line in "".join(chunks).splitlines() if line.strip())
    return signature(before) == signature(after)


def priority(board, nets):
    """Route small branches with existing escapes before broad, many-terminal nets."""
    count = Counter(unescape(p.net) for f in board.footprints for p in f.pads if p.net)
    launched = {unescape(t.net) for t in board.tracks if t.net}
    return sorted(nets, key=lambda n: (count[n], n not in launched, n))


def constrained_branches(board, escape):
    """Stage signal exits that depend on a free layer change.

    A bias resistor on a control line should not disqualify the launch.
    Prefer simpler branches first. Leave supply distribution to the host.
    """
    signals = {p["net"] for cell in escape.values() if not cell.get("unknown")
               for p in cell.get("ports", ()) if p["status"] == "via"}
    launched = {v.net for v in board.vias if v.locked}
    planes = {z.net for z in board.zones}
    pads = [p for f in board.footprints for p in f.pads]
    power = {p.net for p in pads if getattr(p, "pintype", "") in ("power_in", "power_out")}
    counts = Counter(p.net for p in pads)
    candidates = (signals & launched) - planes - power
    return [unescape(n) for n in sorted(candidates, key=lambda n: (counts[n], n))
            if n and counts[n] >= 2]


def reserve_branches(path, folder, escape, info, plan, sev, deadline, log):
    """Try scarce exits before the host crowds the landing layer.

    Temporary locks last through initial routing only. Require actual KiCad
    connectivity improvement on requested nets and retain the held pours.
    """
    board = load(path)
    nets = constrained_branches(board, escape)
    result = dict(nets=nets, accepted=False)
    if not nets or now() >= deadline:
        return None, result
    zones = pcbnew_io.zone_fills(path)["zones"]
    candidate, result, after = _reserve_order(path, folder, board, nets, zones, info, plan,
                                              sev, deadline, log)
    if candidate is None or now() >= deadline:
        return candidate, result
    # The first joins may occupy the only legal lane out of a later via.
    # Replay from untouched copper with the still-open branches first.
    remaining = open_counts(after)
    order = sorted(nets, key=lambda n: -remaining[n])
    if order == nets or not any(remaining[n] for n in nets):
        return candidate, result
    try:
        other, evidence, checked = _reserve_order(path, folder/"retry", board, order, zones,
                                                 info, plan, sev, deadline, log)
        if other and improves(after, checked):
            return other, dict(evidence, first_order=result)
        result["retry"] = evidence
    except Exception as exc:  # retain the independently verified first route
        result["retry_error"] = f"{type(exc).__name__}: {exc}"[:300]
    return candidate, result


def _reserve_order(path, folder, board, nets, zones, info, plan, sev, deadline, log):
    candidate = drc.stage_board(path, path, folder/"trial")
    result = dict(nets=nets, accepted=False)
    trial = lastmile.close(path, info, plan, zones, candidate, nets=nets, sev=sev,
                           fixed={t.uuid for t in board.tracks + board.vias},
                           rip=False, pad_retry=False, edge_retry=True, deadline=deadline, log=log)
    result["routing"] = trial["nets"]
    if not trial["joined"] or now() >= deadline:
        return None, result, None
    if trial["pruned"] or trial["ripped"]:
        return None, dict(result, reason="existing copper removed"), None
    def check(source, label):
        copy = drc.stage_board(source, path, folder/label)
        return drc.run(copy, folder/(label+".json"), cache=False)
    before, after = check(path, "before"), check(candidate, "after")
    recovered = open_counts(before) - open_counts(after)
    result["recovered"] = dict(recovered)
    if not improves(before, after) or not set(recovered).intersection(nets):
        return None, dict(result, reason="no verified improvement"), None
    lost = lost_core(zones, pcbnew_io.zone_fills(candidate)["zones"])
    if lost:
        return None, dict(result, reason="reduced held pour", lost_core_mm2=lost), None
    return candidate, dict(result, accepted=True), after


def reserve_web(held, board):
    """A routed gap can satisfy clearance and still sever a minimum-width web."""
    by_id = {z.uuid: z.min_thickness for z in board.zones}
    return [dict(z, reserved_web=by_id.get(z["uuid"], 0.0)) for z in held]


def attempt(path, folder, seconds, *, fixed_trial=True, reserve=False, difficult=(), stitches=None):
    from .bridge import severities
    folder = Path(folder)
    base = drc.stage_board(path, path, folder/"before")
    candidate = drc.stage_board(path, path, folder/"after")
    before = drc.run(base, folder/"before.json", cache=False)
    nets = open_counts(before)
    result = dict(accepted=False, before=nets, thermal_errors=drc.summary(before)["by_type"].get("starved_thermal",0))
    if not nets:
        return dict(result, reason="no opens")
    board = load(base)
    zones = pcbnew_io.zone_fills(base)["zones"]
    held = core_zones(zones)
    if not held:
        return dict(result, reason="no held pours")
    info = pcbnew_io.export_dsn(base, folder/"base.dsn")
    sev = severities(base)
    if reserve:
        held = reserve_web(held, board)
        result["reserved_web"] = True
    plan = constraints.plan(info, base, dict(severities=sev, crit_zones=held))
    if stitches is not None:
        from . import pour_stitch
        try:
            if pour_stitch.zone_nets(before, info):
                root = folder.parent/"stitch"
                origin = drc.stage_board(base, base, root/"before")
                dst = drc.stage_board(base, base, root/"after")
                shutil.copy2(folder/"before.json", root/"before.json")
                for side in (origin, dst):
                    if (base.parent/"fp-lib-table").exists():
                        shutil.copy2(base.parent/"fp-lib-table", side.parent/"fp-lib-table")
                row = pour_stitch.host_attempt(origin, dst, before, zones, info, plan, sev, root)
                if row and row["accepted"]:
                    if not row["after"]:
                        shutil.copy2(dst, candidate)
                        shutil.copy2(root/"after.json", folder/"after.json")
                        return row
                    stitches.append((row, root))
        except Exception as exc:
            result["stitch_error"] = f"{type(exc).__name__}: {exc}"
    fixed = {t.uuid for t in board.tracks + board.vias if fixed_trial or t.locked or unescape(t.net) not in nets}
    order = priority(board, nets) if fixed_trial else sorted(nets)
    if difficult:
        order.sort(key=lambda n: n not in difficult)
    result.update(order=order, fixed_trial=fixed_trial)
    trial = lastmile.close(base, info, plan, zones, candidate, sev=sev, nets=order, fixed=fixed,
                           txn=True, deadline=now() + seconds, pad_retry=fixed_trial, rip=not fixed_trial)
    result["routing"] = trial["nets"]
    if not trial["joined"]:
        return dict(result, reason="no protected route")
    # These joins are host copper. Locking them would silently turn them
    # into stage constraints for subsequent widening and optimization.
    critical_write.edit(candidate, candidate, unlock=trial["added"])
    if not preserved(base, candidate, nets):
        return dict(result, reason="changed protected items")
    after = drc.run(candidate, folder/"after.json", cache=False)
    result["after"] = open_counts(after)
    improved = improves(before, after)
    if improved:
        result["lost_core_mm2"] = lost_core(zones, pcbnew_io.zone_fills(candidate)["zones"])
    if not improved or result["lost_core_mm2"]:
        reason = "reduced held pour" if improved else "no verified improvement"
        if not fixed_trial:
            return dict(result, reason=reason)
        result["rollback"] = []
        try:
            from .join_salvage import recover
            checked = recover(base, candidate, before, after, zones, trial["added"], folder, result["rollback"])
        except Exception as exc:
            # Optional recovery may fail closed without losing the negotiated trial.
            result["rollback_error"] = str(exc)
            return dict(result, reason=reason)
        if checked is None:
            return dict(result, reason=reason)
        # Keep the rejected full-batch evidence distinct from the board
        # that actually survived. The route search log describes both.
        (folder/"after.json").replace(folder/"rejected.json")
        (folder/"after.json").write_text(json.dumps(checked), encoding="utf8")
        after = checked
        for step in result["rollback"]:
            result["routing"].setdefault(step["removed_net"], []).append("rolled back: " + step["cause"])
        result.update(after=open_counts(after), lost_core_mm2={})
    result["thermal_errors"] = drc.summary(after)["by_type"].get("starved_thermal",0)
    result["accepted"] = True
    return result


def retry_constrained(trials, source, root, seconds):
    """After a failed batch, offer congested nets first pick of free corridors."""
    if not trials or not trials[0][0].get("before") or any(
            row["accepted"] and not row["after"] for row, _ in trials):
        return
    first = trials[0][0]
    difficult = [n for n, statuses in first.get("routing", {}).items() if "no route" in statuses]
    if not difficult and not first.get("rollback"):
        return
    try:
        for side in ("before", "after"):
            (root/side).mkdir(parents=True)
            if (source.parent/"fp-lib-table").exists():
                shutil.copy2(source.parent/"fp-lib-table", root/side/"fp-lib-table")
        row = attempt(source, root, seconds, reserve=True, difficult=difficult)
    except Exception as exc:
        row = dict(accepted=False, reason=f"{type(exc).__name__}: {exc}")
    row["prioritized"] = difficult
    trials.append((row, root))


def refine_partial(trials, root, seconds):
    """Keep a verified partial result while rerouting only its unresolved nets.

    Existing escapes on recovered nets become fixed. Reserve a web on
    stage pours and check retention against the original as well as the
    intermediate board, so even nanometre rounding cannot accumulate.
    """
    valid = [(r, wd) for r, wd in trials if r["accepted"]]
    if not valid:
        return
    parent, wd = min(valid, key=lambda t: sum(t[0]["after"].values()))
    if not parent["after"]:
        return
    src = wd/"after/board.kicad_pcb"
    try:
        for side in ("before", "after"):
            (root/side).mkdir(parents=True)
            if (src.parent/"fp-lib-table").exists():
                shutil.copy2(src.parent/"fp-lib-table", root/side/"fp-lib-table")
        row = attempt(src, root, seconds, fixed_trial=False, reserve=True)
        if row["accepted"]:
            original = wd/"before/board.kicad_pcb"
            dst = root/"after/board.kicad_pcb"
            loss = lost_core(pcbnew_io.zone_fills(original)["zones"], pcbnew_io.zone_fills(dst)["zones"])
            row["cumulative_loss_mm2"] = loss
            base = json.loads((wd/"before.json").read_text(encoding="utf8"))
            final = json.loads((root/"after.json").read_text(encoding="utf8"))
            if loss or not improves(base, final) or not preserved(original, dst, parent["before"]):
                row.update(accepted=False, reason="failed comparison with initial route")
            else:
                row["intermediate"] = row["before"]
                row["before"] = parent["before"]
    except Exception as exc:
        # This optional continuation must not discard the checked parent.
        row = dict(accepted=False, reason=f"{type(exc).__name__}: {exc}")
    row["parent"] = wd.name
    trials.append((row, root))


def reopen_neighbor(trials, original, root, seconds):
    """A previously open net may now be blocking the last terminal."""
    valid = [(r, wd) for r, wd in trials if r["accepted"]]
    if not valid:
        return
    parent, wd = min(valid, key=lambda t: sum(t[0]["after"].values()))
    if not parent["after"] or len(parent["before"]) < 2:
        return
    try:
        from .host_neighborhood import challenge
        row = challenge(wd/"after/board.kicad_pcb", original, parent["before"], root, seconds)
    except Exception as exc:
        row = dict(accepted=False, reason=f"{type(exc).__name__}: {exc}")
    row["parent"] = wd.name
    trials.append((row, root))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--seconds", type=float, default=60., help="search time per independent attempt")
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.board.parent, prefix="host-close-") as folder:
        wd = Path(folder)
        trials, stitches = [], []
        for fixed in (True, False):
            root = wd/("fixed" if fixed else "negotiated")
            for side in ("before", "after"):
                (root/side).mkdir(parents=True)
                table = args.board.parent/"fp-lib-table"
                if table.exists():
                    shutil.copy2(table, root/side/table.name)
            row = attempt(args.board, root, args.seconds, fixed_trial=fixed,
                          stitches=stitches if fixed else None)
            trials.append((row,root))
            if not row.get("before") or row.get("reason")=="no held pours" or (row["accepted"] and not row["after"]):
                break
        retry_constrained(trials, args.board, wd/"guarded", args.seconds)
        trials.extend(stitches)
        refine_partial(trials, wd/"continuation", args.seconds)
        reopen_neighbor(trials, args.board, wd/"neighborhood", args.seconds)
        result,chosen = min(trials,key=lambda t: sum(t[0]["after"].values()) if t[0]["accepted"] else float("inf"))
        receipt = dict(result, trials=[r for r,_ in trials], board_changed=result["accepted"],
                       source_sha256=hashlib.sha256(args.board.read_bytes()).hexdigest(),
                       remaining_thermal_errors=result["thermal_errors"])
        if result["accepted"]:
            (chosen/"after/board.kicad_pcb").replace(args.board)
        receipt["output_sha256"] = hashlib.sha256(args.board.read_bytes()).hexdigest()
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
        remaining = result["after"] if result["accepted"] else result["before"]
        if result["thermal_errors"] and not remaining:
            from . import thermal_close
            target = wd/"thermal.kicad_pcb"
            correction = thermal_close.challenge(args.board,target,wd,phase_seconds=args.seconds)
            if correction["kept"]:
                target.replace(args.board)
                receipt["board_changed"] = True
                receipt["remaining_thermal_errors"] = correction["after"]["by_type"].get("starved_thermal", 0)
                receipt["output_sha256"] = hashlib.sha256(args.board.read_bytes()).hexdigest()
            receipt["thermal_close"] = correction
            args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")
            if receipt["remaining_thermal_errors"]:
                from . import thermal_shift
                shifted = wd/"shifted.kicad_pcb"
                try:
                    change = thermal_shift.challenge(args.board,shifted,wd/"shift",args.seconds)
                except Exception as exc:
                    change = dict(kept=False,reason=f"{type(exc).__name__}: {exc}")
                if change["kept"]:
                    shifted.replace(args.board)
                    receipt["board_changed"] = True
                    receipt["remaining_thermal_errors"] = change["remaining"]
                    receipt["output_sha256"] = hashlib.sha256(args.board.read_bytes()).hexdigest()
                receipt["thermal_shift"] = change
                args.receipt.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
