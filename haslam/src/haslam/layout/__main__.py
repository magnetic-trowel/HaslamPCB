# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.layout: see the package's docstring."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

from . import copper, explore, lint, measure, picture
from .design import Design, DesignError, describe, kicad, open_board

SHOWN = 8               # findings of the drawing printed after a build
PROJECT = (".kicad_pro", ".kicad_dru")
COLUMNS = dict(design="design", open="open", errors="errors", back_mm="back mm", back_max="one net", sig_vias="sig vias", first="precious", harm="harm", robust="robust", loss_mW="loss mW", vias="all vias")


def _load(path, args):
    board = open_board(args.board, args.work)
    design = Design(path, board)
    print("PLACEMENT:", "" if design.notes else "ok")
    for note in design.notes:
        print("  " + note)
    wires = board.airwires()
    longest = sorted(wires.items(), key=lambda t: -t[1])[:8]
    print(f"airwires {sum(wires.values()):.0f} mm without ground; longest: " + ", ".join(f"{n} {v:.0f}" for n, v in longest))
    return board, design


def _folder(path, args):
    out = Path(args.work) / Path(path).stem
    out.mkdir(parents=True, exist_ok=True)
    return out


def check(path, args):
    board, design = _load(path, args)
    faults = copper.check_hand(board, design, lambda t: print("  " + t))
    print("HAND COPPER:", "" if faults else "ok")
    for fault in faults:
        print("  " + fault)
    out = _folder(path, args) / "place.png"
    picture.draw(board, None, out, net_names=True)
    print("picture", out)


def _copy_project(source, target):
    """KiCad's Python rewrites the project file on saving: put the original back."""
    for e in PROJECT:
        if source.with_suffix(e).exists():
            target.with_suffix(e).unlink(missing_ok=True)
            target.with_suffix(e).write_bytes(source.with_suffix(e).read_bytes())


def build(path, args, simulate=True):
    t0 = time.time()
    board, design = _load(path, args)
    folder = _folder(path, args)
    out, plan_file = folder / "board.kicad_pcb", folder / "board.plan.json"
    before = None
    if args.keep:
        old = Path(args.work) / Path(args.keep).stem / "board.plan.json"
        if not old.exists():
            raise DesignError(f"--keep {args.keep}: no {old}; build that design first")
        before = json.loads(old.read_text())
    row = dict(design=Path(path).stem)
    if not simulate:                    # a trial asks only whether the signals fit
        design.OPT["power"] = ()
    plan, faults = copper.plan(board, design, before=before, schedules=2 if simulate else 1)
    print("COPPER:", "" if faults else "ok")
    for fault in faults[:40]:
        print("  " + fault)
    plan_file.write_text(json.dumps(plan))
    _copy_project(board.path, out)
    kicad("write", board.path, plan_file, out)
    _copy_project(board.path, out)
    if simulate:
        _tidy_labels(out, board.path)
        _copy_project(board.path, out)
    row["errors"], row["open"], spots = measure.check(out)
    row["faults"] = faults + spots
    row |= measure.wiring(board, plan, {*design.FIRST, *board.crystal_nets()})
    row["vias"] = len(plan["vias"])
    if simulate:
        facts = folder / "board.facts.json"
        facts.write_text(json.dumps(dict(parts=design.FACTS)))
        row |= measure.field(out, facts, open_=row["open"])
        loads = board.path.with_name("loads.json")
        if loads.exists():
            row |= measure.copper_loss(out, json.loads(loads.read_text(encoding="utf-8")))
        row["drawing"] = _review(out, design, loads, folder / "lint.txt")
        picture.draw(board, plan, folder / "board.png")
        print("pictures " + ", ".join(map(str, [folder / "board.png", *measure.photograph(out)])))
    print(f"written {out} ({time.time() - t0:.0f} s)")
    return row


def _review(out, design, loads, file):
    """Named faults of the drawing: the worst few printed, all in a file. HASLAM_LAYOUT_LINT=0 leaves them out."""
    if os.environ.get("HASLAM_LAYOUT_LINT") == "0":
        return []
    lines = lint.report(lint.check(out, design.names.get("INTENT"), loads if loads.exists() else None, design.board.path)).split("\n")
    file.write_text("\n".join(lines) + "\n")
    print("\nDRAWING, a list to work on, not a score: " + "\n".join(lines[:SHOWN + 1]))
    if len(lines) > SHOWN + 1:
        print(f"  {len(lines) - SHOWN - 1} more in {file}")
    return lines[1:4]


def _tidy_labels(board, project):
    """Labels off pads, other print and the edge; one that finds no place is made as small as the rules allow, then hidden."""
    from haslam.board.ref_labels import tidy
    rules = json.loads(Path(project).with_suffix(".kicad_pro").read_text(encoding="utf-8"))["board"]["design_settings"]["rules"] \
        if Path(project).with_suffix(".kicad_pro").exists() else {}
    r = tidy(str(board), log=lambda *_: None)
    moved = r["moved"]
    for height in (rules.get("min_text_height") or 0.8, None):
        if not r["stuck"]:
            break
        spec = board.with_suffix(".labels.json")
        spec.write_text(json.dumps(dict(stuck=r["stuck"], height=height, thickness=rules.get("min_text_thickness") or 0.1)))
        kicad("labels", board, spec, board)
        _copy_project(project, board)
        if height is None:
            print("labels hidden for want of a free place: " + ", ".join(t.split()[0] for t in r["stuck"]))
            break
        r = tidy(str(board), log=lambda *_: None)
        moved += r["moved"]
    print(f"labels: {moved} moved")


def _quiet_build(path, args, simulate=True):
    """For several designs at once: the report goes to a file, the row comes back."""
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            return build(path, args, simulate)
    except Exception as e:              # one design's failure must not lose the others' results
        log.write("\nFAILED " + traceback.format_exc())
        return dict(design=Path(path).stem, errors=f"FAILED {e}"[:80])
    finally:
        (_folder(path, args) / "log.txt").write_text(log.getvalue())


def _trial(path, args):
    return _quiet_build(path, args, simulate=False)


class _Both:
    """Prints to the screen and into the report file."""

    def __init__(self, *streams):
        self.streams = streams

    def write(self, text):
        for s in self.streams:
            s.write(text)

    def flush(self):
        for s in self.streams:
            s.flush()


def table(rows, args, told=99):
    width = max(9, *(len(r["design"]) for r in rows))
    for r in [COLUMNS, *rows]:
        print("  ".join(f"{r.get(k, '-')!s:>{width if k == 'design' else 13 if k == 'first' else 8}}" for k in COLUMNS))
    print("one net = back mm of the net with most; precious = track mm / straight-line mm, mm on the back, vias, summed over those nets")
    print("worst line of the simulation, and of the drawing, for each:")
    for r in rows[:told]:
        print(f"  {r['design']}: {r.get('worst') or '; '.join(map(str, r.get('faults', [])[:2])) or r['errors']}")
        for line in r.get("drawing", []):
            print(f"    drawing: {line.strip()[:200]}")
    print(f"for each: {args.work}/<design>/log.txt (full report), lint.txt, board.png, top.png, bottom.png, board.kicad_pcb")


def explore_all(args):
    rows = sorted(explore.explore(args, _quiet_build, _trial), key=explore.merit)
    good = explore.nondominated([r for r in rows if explore.faults_of(r) == 0] or rows)
    table(good, args)
    rest = [r for r in rows if r not in good]
    if rest:
        print("incomplete, or beaten by one of these in every column: " + ", ".join(f"{r['design']} (harm {r.get('harm', '-')}, open {r.get('open', '-')})" for r in rest))
    print(f"go on from one with a file of your own that begins `# base: {args.work}/cN.py`")


def finish(args):
    rows = sorted(explore.variants(args.design, args, _quiet_build), key=explore.merit)
    chosen = explore.pick(rows)
    rows.sort(key=lambda r: r is not chosen)
    table(rows, args, told=2)
    best, out = Path(args.work) / chosen["design"], Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(best / "board.kicad_pcb", out)
    _copy_project(open_board(args.board, args.work).path, out)
    print(f"best: {rows[0]['design']} -> {out}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m haslam.layout", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--board", default="in/board.kicad_pcb", help="the unrouted input board (never written to)")
    common.add_argument("--work", default="work", help="folder for results")
    c = sub.add_parser("info", parents=[common], help="parts, pads, nets and rules of the input")
    c = sub.add_parser("explore", parents=[common], help="several finished boards from an intent file, and a table")
    c.add_argument("intent")
    c = sub.add_parser("check", parents=[common], help="placement and hand copper only, in seconds")
    c.add_argument("design")
    c = sub.add_parser("build", parents=[common], help="place, route, check and simulate one design")
    c.add_argument("design")
    c.add_argument("--keep", metavar="DESIGN", help="go on from this built design: redo only what the changes touch")
    c = sub.add_parser("finish", parents=[common], help="rebuild and vary the supplies and ground vias, keep the best")
    c.add_argument("design")
    c.add_argument("-o", "--out", default="out/board.kicad_pcb")
    args = p.parse_args(argv)
    args.keep = getattr(args, "keep", None)
    Path(args.work).mkdir(parents=True, exist_ok=True)
    try:
        if args.command == "info":
            print(describe(open_board(args.board, args.work)))
        elif args.command == "build":
            log = io.StringIO()
            try:
                with contextlib.redirect_stdout(_Both(sys.stdout, log)):
                    build(args.design, args)
            finally:
                (_folder(args.design, args) / "log.txt").write_text(log.getvalue(), encoding="utf-8")
        else:
            dict(explore=explore_all, check=lambda a: check(a.design, a), finish=finish)[args.command](args)
    except DesignError as e:
        sys.exit(f"DESIGN ERROR {e}")


if __name__ == "__main__":
    main()
