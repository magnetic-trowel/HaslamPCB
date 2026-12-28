# SPDX-License-Identifier: GPL-3.0-or-later
"""Native verification of the offline wheel's staged copper on an R8 campaign.

Run with KiCad's Python from the campaign directory after runtime8.py. Every
start gets a row. Missing trials or different requests are never called a pass.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess

import pcbnew as k

from cad import edit, protected_fills
from fixtures8 import copy_board, read, save, sha


BOARD = "board.kicad_pcb"


def solids(board):
    """Count geometric routing objects independent of editor-generated IDs."""
    rows = Counter()
    layers = tuple(board.GetEnabledLayers().CuStack())
    for obj in board.GetTracks():
        a, b = obj.GetStart(), obj.GetEnd()
        if isinstance(obj, k.PCB_VIA):
            width = tuple((l, obj.GetWidth(l)) for l in layers if obj.IsOnLayer(l))
            drill = obj.GetDrillValue()
        else:
            width, drill = obj.GetWidth(), None
        mid = (obj.GetMid().x, obj.GetMid().y) if isinstance(obj, k.PCB_ARC) else None
        rows[type(obj).__name__, obj.GetNetname(), int(obj.GetLayer()), a.x, a.y,
             b.x, b.y, mid, width, drill, obj.IsLocked()] += 1
    return rows


def difference(a, b):
    return sum((a-b).values()) + sum((b-a).values())


def sidecars(path):
    return {s:sha(path.with_suffix(s)) for s in (".kicad_dru", ".kicad_pro") if path.with_suffix(s).exists()}


def compare(parent, staged, direct, output, *, receipt, drc_cli=None):
    """Refill a private staged copy and compare to an already refilled native edit."""
    parent, staged, direct, output = map(Path, (parent, staged, direct, output))
    if (receipt["schema"] != "haslam.review.staged/1" or receipt["refilled"] is not False or
            sha(parent) != receipt["parent_sha256"] or sha(staged) != receipt["board_sha256"]):
        raise ValueError("stage receipt or parent mismatch")
    rules = sidecars(parent)
    files = {BOARD:sha(staged), **{"board"+s:v for s,v in rules.items()}}
    if receipt["files"] != files or sidecars(staged) != rules or sidecars(direct) != rules:
        raise ValueError("different rules or staged file bytes")
    output.mkdir(parents=True)
    src, dst = output/"input"/BOARD, output/"refilled"/BOARD
    copy_board(staged, src)
    dst.parent.mkdir()
    for suffix in rules:
        shutil.copyfile(src.with_suffix(suffix), dst.with_suffix(suffix))
    edit(str(src), str(dst), {})
    # SaveBoard can add schematic registration metadata. As in apply8, first
    # prove that registration is the only difference, then restore exact bytes.
    pro = dst.with_suffix(".kicad_pro")
    if ".kicad_pro" in rules and sha(pro) != rules[".kicad_pro"]:
        a, b = read(parent.with_suffix(".kicad_pro")), read(pro)
        for data in (a,b):
            data.get("schematic",{}).pop("top_level_sheets", None)
        if a != b:
            raise ValueError("project settings changed during staged refill")
        shutil.copyfile(parent.with_suffix(".kicad_pro"), pro)
    if sidecars(dst) != rules:
        raise ValueError("different rules after staged refill")
    initial, reference, actual = (k.LoadBoard(str(p)) for p in (parent, direct, dst))
    protected = set(receipt["protected_nets"])
    nets = {z.GetNetname() for board in (reference, actual) for z in board.Zones()}
    expected, measured = (protected_fills(b,nets) for b in (reference, actual))
    row = dict(parent_sha256=sha(parent), direct_sha256=sha(direct),
               staged_sha256=sha(staged), refilled_sha256=sha(dst), counts=receipt["counts"],
               solid_diff=difference(solids(reference), solids(actual)),
               edge_diff=difference(expected, measured), filled_edges=sum(expected.values()),
               protected_diff=difference(protected_fills(initial,protected),
                                         protected_fills(actual,protected)))
    row["native_parity"] = not (row["solid_diff"] or row["edge_diff"])
    row["matches"] = row["native_parity"] and not row["protected_diff"]
    if drc_cli:
        report = output/"drc.json"
        cmd = [str(drc_cli), "pcb", "drc", "--format", "json", "-o", str(report), str(dst)]
        subprocess.run(cmd, check=True, capture_output=True, timeout=120)
        data = read(report)
        errors = Counter(r["type"] for r in data["violations"] if r["severity"] == "error")
        row.update(errors=dict(errors), opens=len(data["unconnected_items"]),
                   clear=not errors and not data["unconnected_items"])
    save(output/"comparison.json", row)
    return row


def evaluate(key, runtime, output, *, mode="projected", drc_cli=None, shipped=False, prior=None):
    """Require the archived editor decision and its exact parent, not just the same label."""
    home = runtime/key
    if not (home/"run.json").is_file():
        return dict(status="missing_runtime")
    run = read(home/"run.json")
    links = None
    if prior is not None:
        from runtime8 import reissues
        links = reissues(read(prior/key/"request.json"), read(home/"request.json"))
    option = run.get(mode)
    if not option:
        return dict(status="not_emitted")
    if not option.get("staged"):
        return dict(status="stage_failed")
    label = "guard-ordinary" if mode == "projected" else option["kind"]
    if shipped:
        row = read(Path("starts")/key/"shipped"/"dispatch.json")[mode]
        if row["id"] != (option["id"] if links is None else links[option["id"]]):
            raise ValueError("different staged variant")
        label = row["branch"]
    if not re.fullmatch(r"[a-z0-9_-]+", label):
        raise ValueError("invalid trial label")
    folder = Path("live")/key/label
    if not (folder/"decision.json").is_file():
        return dict(status="missing_decision")
    receipt = read(home/("stage-"+mode+".json"))
    request = read(home/"request.json")
    if (run["key"] != key or option["id"] != receipt["variant"] or
            request["board_sha256"] != run["board_sha256"] or run["board_sha256"] != receipt["parent_sha256"]):
        raise ValueError("mismatched runtime records")
    item, = [v for v in request["assist"]["variants"] if v["id"] == option["id"]]
    decision = dict(item["edit"])
    if decision.get("tracks"):
        short = {k[:8]:w for k,w in decision["tracks"].items()}
        if len(short) != len(decision["tracks"]):
            raise ValueError("ambiguous CAD prefix")
        decision["tracks"] = short
    if decision != read(folder/"decision.json") or not (shipped or option.get("same_editor_request")):
        return dict(status="request_diff")
    if not (folder/BOARD).is_file() or not (folder/"outcome.json").is_file():
        return dict(status="direct_unavailable")
    outcome = read(folder/"outcome.json")
    parent = Path("starts")/key/BOARD
    archived = folder/"input"/BOARD
    if (outcome["parent"] != "start" or outcome["board_sha256"] != sha(folder/BOARD)
            or sha(parent) != sha(archived) or sidecars(parent) != sidecars(archived)):
        raise ValueError("mismatched native source or output")
    row = compare(parent, home/mode/BOARD, folder/BOARD, output/key,
                  receipt=receipt, drc_cli=drc_cli)
    if links is not None:
        row["unchanged_proposals"] = len(links)
    return dict(status=("geometry_diff" if not row["native_parity"] else
                        "protected_changed" if row["protected_diff"] else "matched"), label=label, **row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mode", choices=["projected","auto"], default="projected")
    parser.add_argument("--shipped", action="store_true", help="use the exact dispatch from delivered8")
    parser.add_argument("--prior", type=Path, help="bind identical proposals across versioned IDs")
    parser.add_argument("--keys", nargs="+")
    parser.add_argument("--drc", type=Path, help="optional KiCad CLI to check reloaded boards")
    args = parser.parse_args()
    if args.prior is not None and not args.shipped:
        parser.error("--prior requires --shipped")
    starts = read(Path("starts.json"))
    args.output.mkdir(parents=True)
    rows = {}
    for key in args.keys or starts:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
            raise ValueError("invalid start name")
        try:
            if not starts[key].get("source"):
                row = dict(status="excluded", reason=starts[key].get("excluded"))
            else:
                row = evaluate(key, args.runtime, args.output, mode=args.mode, drc_cli=args.drc,
                               shipped=args.shipped, prior=args.prior)
        except Exception as exc:
            row = dict(status="error", reason=type(exc).__name__)
            if isinstance(exc, (ValueError, KeyError)):
                row["detail"] = str(exc)[:180]
        rows[key] = row
        print(key, row["status"], row.get("detail",""), flush=True)
        save(args.output/"rows.json", rows)
    totals = Counter(row["status"] for row in rows.values())
    print(json.dumps(totals, sort_keys=True))
    if totals["error"] or totals["geometry_diff"] or totals["protected_changed"] or any(
            not row.get("clear",True) for row in rows.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
