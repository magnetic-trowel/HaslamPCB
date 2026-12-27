# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect a saved board, optionally solving explicitly loaded nets."""
import argparse
import json
import math
from pathlib import Path

from .summary import digest, present
from . import __version__


def inspect(path, loads, *, pitch=.125, field=False, two_pad=False, refine=False, tracks=False, widths=(), film=None,
            fixed=()):
    from haslam.materials import VIA_PLATING_MM
    from .dc import Snapshot
    board = path if isinstance(path, Snapshot) else Snapshot(path)
    rows, resistance = {}, {}
    if two_pad:
        for net, pads in sorted(board.pads.items()):
            if not net or net in loads or len(pads) != 2:
                continue
            a, b = sorted(p[0] for p in pads)
            if a == b:
                resistance[net] = {"error": "ambiguous terminal"}
                continue
            r = board.solve(net, {a: 1., b: -1.}, pitch=pitch)
            resistance[net] = (r if "error" in r else
                               dict(terminals=[a, b], resistance_ohm=r["drop_V"], fills=r["fills"]))
    for net, injection in loads.items():
        try:
            row = rows[net] = board.solve(net, injection, pitch=pitch, field=field, film=film,
                                          tracks=tracks or bool(widths))
            if refine and "error" not in row:
                fine = board.solve(net, injection, pitch=pitch/2, film=film)
                if "error" in fine:
                    row["refinement"] = fine
                else:
                    row["refinement"] = dict(pitch_mm=pitch/2, nodes=fine["nodes"],
                                             drop_V=fine["drop_V"], loss_W=fine["loss_W"],
                                             delta_V=fine["drop_V"]-row["drop_V"],
                                             delta_W=fine["loss_W"]-row["loss_W"])
                    if film is not None:
                        row["refinement"].update(rise_K=fine["rise_K"], delta_K=fine["rise_K"]-row["rise_K"])
            if widths and "error" not in row:
                if net in fixed:
                    row["width_probe"] = dict(trials=[dict(width_mm=w, unavailable="preserve_nets") for w in widths])
                    continue
                from .probe import widths as probe_widths
                row["width_probe"] = probe_widths(board, net, injection, row, widths, film=film)
        except ValueError as exc:
            rows[net] = {"error": str(exc)}
    return dict(schema="haslam.review.dc/1", board_sha256=board.saved.board_sha256,
                fill_inputs_sha256=digest(board.saved.inputs),
                solver_version=__version__, loads_sha256=digest(loads),
                coverage="saved board only, no zone refill, schematic check or DRC",
                assumptions=dict(copper_C=20, via_plating_mm=VIA_PLATING_MM,
                                 effective_film_W_m2K=film,
                                 thermal=("per-net steady copper and via spreading, fixed resistivity, "
                                          "no background, component or mutual heating" if film else "off"),
                                 pads="ideal equipotential lands and plated pad barrels",
                                 stackup=board.board.stackup.source,
                                 copper_mm=board.thickness, copper_source=board.board.stackup.cu_source),
                connectivity=board.connectivity, warnings=board.warnings,
                zone_layers=[dict(id=r.zone, layer=r.layer, net=r.net, status=r.status)
                             for r in board.saved.layers],
                via_columns=["x_mm", "y_mm", "from_layer", "downward_A", "loss_W"],
                two_pad=resistance, results=rows)


def main(argv=None, *, session=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    if session is None:
        parser.add_argument("--batch", type=Path, help="ordered JSON array of argument arrays, one report per line")
        parser.add_argument("--frontier", type=Path, help="compare named full reports on explicit physical axes")
    parser.add_argument("--checks", type=Path, help="JSON with suggest, parts, preserve_nets, returns, loops or edits")
    parser.add_argument("--plan", type=Path, help="local placement search JSON, with move and drive")
    parser.add_argument("--refill-record", type=Path, help="trusted editor refill attestation for the candidate")
    parser.add_argument("board", type=Path, nargs="?")
    parser.add_argument("--report", type=Path, help="read a previous full JSON report without solving again")
    views = parser.add_mutually_exclusive_group()
    views.add_argument("--actions", action="store_true", help="compact measurements and screened editor actions")
    views.add_argument("--summary", action="store_true", help="show compact findings and evidence IDs")
    views.add_argument("--evidence", help="expand one finding ID")
    parser.add_argument("--limit", type=int, default=5, help="summary rows, 0 for all")
    parser.add_argument("--loads", type=Path, help='JSON by net, e.g. {"VIN":{"J1.1":1,"U1.3":-1}}')
    parser.add_argument("--film", type=Path, help="effective W/(m² K) by copper layer in JSON for per-net rise")
    parser.add_argument("--pitch", type=float, help="requested mesh pitch in mm (default 0.125)")
    parser.add_argument("--field", action="store_true", help="include every triangle's center, density vector and loss")
    parser.add_argument("--tracks", action="store_true", help="attribute loaded-net sheet loss to individual tracks")
    parser.add_argument("--probe-width-mm", type=float, action="append", default=[],
                        help="try widening one unlocked track per loaded net in memory (repeatable)")
    parser.add_argument("--two-pad", action="store_true", help="also measure unloaded two-terminal nets in ohms")
    parser.add_argument("--refine", action="store_true", help="repeat loaded nets at half pitch and report sensitivity")
    parser.add_argument("--before", type=Path, help="compare using the same loads and mesh settings")
    args = parser.parse_args(argv)
    if getattr(args, "frontier", None):
        if any(k != "frontier" and v != parser.get_default(k) for k, v in vars(args).items()):
            parser.error("--frontier must be used alone")
        from .frontier import load
        try:
            ranking = load(args.frontier)
        except (KeyError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(ranking, allow_nan=False))
        return int(bool(ranking["unresolved"]))
    if getattr(args, "batch", None):
        if any(k != "batch" and v != parser.get_default(k) for k, v in vars(args).items()):
            parser.error("--batch must be used alone")
        from .session import batch
        try:
            return batch(json.loads(args.batch.read_text(encoding="utf-8")))
        except ValueError as exc:
            parser.error(str(exc))
    def output(report):
        try:
            if args.actions:
                from .actions import compact
                view = compact(report, args.limit)
            else:
                view = present(report, limit=args.limit, evidence=args.evidence) if args.summary or args.evidence else report
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(view, allow_nan=False))
        return int(any("error" in row for row in report["results"].values())
                   or any("error" in row for rows in report.get("checks", {}).values() for row in rows.values()))

    if args.limit < 0:
        parser.error("--limit must be nonnegative")
    if args.report:
        if args.checks or args.refill_record or args.plan:
            parser.error("check and refill inputs require a board")
        if args.board or args.before or args.loads or args.film or args.field or args.tracks or args.two_pad or args.refine or args.pitch is not None or args.probe_width_mm:
            parser.error("--report cannot be combined with board inputs or solver options")
        if not (args.summary or args.evidence or args.actions):
            parser.error("choose --summary, --actions or --evidence for --report")
        return output(json.loads(args.report.read_text(encoding="utf-8")))
    if not args.board:
        parser.error("expected a board or --report")
    if args.pitch is None:
        args.pitch = .125
    from .dc import Snapshot
    loads = json.loads(args.loads.read_text(encoding="utf-8")) if args.loads else {}
    if not isinstance(loads, dict):
        parser.error("expected a JSON object keyed by net")
    if args.probe_width_mm and (not loads or any(not math.isfinite(w) or w <= 0 for w in args.probe_width_mm)):
        parser.error("width probes require explicit loads and positive finite widths")
    film = json.loads(args.film.read_text(encoding="utf-8")) if args.film else None
    if args.film and (not loads or not isinstance(film, dict) or not film):
        parser.error("--film requires loads and a JSON object keyed by copper layer")
    snapshot = session.snapshot if session else Snapshot
    old_board = snapshot(args.before) if args.before else None
    board = snapshot(args.board, previous=old_board.saved if old_board and not args.refill_record else None)
    if args.refill_record:
        refill = json.loads(args.refill_record.read_text(encoding="utf-8"))
        if (not isinstance(refill, dict) or refill.get("board_sha256") != board.saved.board_sha256
                or refill.get("fill_inputs_sha256") != digest(board.saved.inputs)
                or refill.get("refilled") is not True or not isinstance(refill.get("producer"), str)
                or not refill["producer"].strip()):
            parser.error("refill attestation must identify the editor, board and exact fill inputs")
    fixed = ()
    if args.checks:
        from .checks import analyze, protected
        checks = json.loads(args.checks.read_text(encoding="utf-8"))
        try:
            fixed = protected(checks)
        except ValueError as exc:
            parser.error(str(exc))
    report = inspect(board, loads, pitch=args.pitch, field=args.field, two_pad=args.two_pad, refine=args.refine,
                     tracks=args.tracks, widths=args.probe_width_mm, film=film, fixed=fixed)
    if args.refill_record:
        report["refill_evidence"] = dict(status="externally asserted, not authenticated", producer=refill["producer"])
    if args.plan:
        from .placement import plan
        try:
            report["placement"] = plan(board, json.loads(args.plan.read_text(encoding="utf-8")), fixed)
        except ValueError as exc:
            parser.error(str(exc))
    if args.checks:
        try:
            report["checks"] = analyze(board, checks, args.pitch, args.refine)
            report["checks_sha256"] = digest(checks)
        except ValueError as exc:
            parser.error(str(exc))
    if args.before:
        old = inspect(old_board, loads, pitch=args.pitch, two_pad=args.two_pad, refine=args.refine, film=film)
        metrics = ("drop_V", "loss_W", "rise_K") if film else ("drop_V", "loss_W")
        delta = report["change"] = dict(before_sha256=old["board_sha256"], results={})
        if args.checks:
            delta["previous_checks"] = analyze(old_board, checks, args.pitch, args.refine)
        a, b = set(old["connectivity"]["split_nets"]), set(report["connectivity"]["split_nets"])
        delta["split_nets"] = dict(added=sorted(b-a), removed=sorted(a-b))
        def contacts(result):
            return {(r["layer"], *r["nets"]) for r in result["connectivity"]["possible_shorts"]}
        a, b = contacts(old), contacts(report)
        delta["possible_shorts"] = dict(added=sorted(b-a), removed=sorted(a-b))
        def terminals(result):
            return {net: sorted(k for g in groups for k in g)
                    for net, groups in result["connectivity"]["terminal_groups"].items()}
        ta, tb = terminals(old), terminals(report)
        changed = delta["changed_terminals"] = sorted(n for n in ta.keys() | tb.keys() if ta.get(n) != tb.get(n))
        delta["two_pad"] = {}
        for net in old["two_pad"].keys() | report["two_pad"].keys():
            prior, current = old["two_pad"].get(net, {}), report["two_pad"].get(net, {})
            if net in changed or "error" in prior or "error" in current or not prior or not current:
                delta["two_pad"][net] = {"unresolved": True}
            else:
                delta["two_pad"][net] = dict(resistance_ohm=current["resistance_ohm"]-prior["resistance_ohm"],
                                              requires_refill=bool(current["fills"] or prior["fills"]))
        for net, row in report["results"].items():
            prev = old["results"][net]
            if net in changed or "error" in row or "error" in prev:
                change = dict(unresolved=True, before=prev.get("error"), after=row.get("error"))
            else:
                change = {k: row[k]-prev[k] for k in metrics}
                if args.refine:
                    if any("error" in v["refinement"] for v in (row, prev)):
                        change["unresolved"] = True
                    else:
                        change["refined"] = {k: row["refinement"][k]-prev["refinement"][k]
                                             for k in metrics}
                        change["sign_reversal"] = [k for k, v in change["refined"].items() if change[k]*v < 0]
                if row["fills"] or prev["fills"]:
                    change["conditional"] = "verify pours with an editor refill"
            delta["results"][net] = change
    return output(report)


if __name__ == "__main__":
    raise SystemExit(main())
