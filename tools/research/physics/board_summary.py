# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A compact description of one board for whoever writes its intent (haslam.intent): what the board is
(repo, path), its parts, rails, connectors and the brief's sections, with the exact ids an intent's
`where` clauses can name. No physics runs; about a second per board.

    python board_summary.py BOARD.kicad_pcb [--row row.json] [--pintypes pintypes.json] [-o OUT.json]
"""
import argparse
import json
import os
import sys

# passives outside every structure are only counted; inductors and ferrites are always listed: they carry a rail's
# current (an inverter's output filter, a supply branch) and the operating facts name them
PASSIVE = {"resistor", "capacitor", "fuse"}


def summarize(path, row=None, pintypes=None):
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as BR
    from haslam.intent import sections as SE
    b = load(path)
    if pintypes:
        # as the evaluator applies them (haslam.board.pinfacts: only to footprints whose pads they name)
        from haslam.board import pinfacts as PF
        PF.apply(b, PF.from_pintypes(pintypes))
    from haslam.circuit.roles import cells_inverting
    br = BR.build(b, inverting=cells_inverting(True))       # the evaluator's brief (haslam.excite.evaluate)
    pads_by_ref = {}
    for fp in b.footprints:
        nets = {}
        for pad in fp.pads:
            if pad.net:
                nets[pad.net] = nets.get(pad.net, 0) + 1
        pads_by_ref[fp.ref] = nets
    parts, passives = [], {}
    for p in br["parts"].values():
        kind = p.get("kind") or ""
        if kind in PASSIVE and not p.get("structures"):
            passives[kind] = passives.get(kind, 0) + 1
            continue
        nets = pads_by_ref.get(p["ref"]) or {}
        parts.append(dict(ref=p["ref"], kind=kind, role=p.get("role"), value=p.get("value"),
                          lib_id=p.get("lib_id"), external=p.get("external") or None,
                          nets=dict(sorted(nets.items(), key=lambda kv: -kv[1]))))   # net -> pads on it
    nets = br.get("nets") or {}
    rails = {n: dict(role=v.get("role"), volts=v.get("volts")) for n, v in nets.items()
             if v.get("role") in ("power", "rail", "supply") or v.get("volts")}
    secs = SE.from_brief(br)
    # every part of a section (cut at 10 they lost the controller of an 11-part cell: U21 sorts after C1xx)
    sections = [dict(id=s.id, kind=s.kind, parts=sorted(s.parts), nets=sorted(s.nets)[:6]) for s in secs.values()]
    out = dict(schema="haslam.board-summary/1", board=os.path.abspath(path),
               source={k: (row or {}).get(k) for k in ("id", "repo", "pcb_path", "license", "tags")},
               layers=len([l for l in getattr(b, "layers", []) if str(l).endswith(".Cu")]) or None,
               footprints=len(b.footprints), parts=sorted(parts, key=lambda p: p["ref"]),
               passives_without_structure=passives, rails=rails,
               ground_nets=sorted(n for n, v in nets.items() if v.get("role") == "ground"),
               sections=sections, summary=br.get("summary"))
    out["assembly_review"], err = assembly_review(b, br)
    if err:
        out["assembly_review_error"] = err
    return out


def assembly_review(b, br):
    """(haslam.stage.assembly.questions, None), or (None, the reason) when the package review cannot be built: the
    stage geometry is not importable, or the board's pad geometry is invalid. The rest of the summary stands."""
    try:
        from haslam.stage.assembly import questions
        from shapely.errors import ShapelyError
    except ImportError as exc:
        return None, f"package review unavailable: {type(exc).__name__}: {exc}"
    try:
        return questions(b, br), None
    except (ValueError, KeyError, ShapelyError) as exc:
        return None, f"package review failed: {type(exc).__name__}: {exc}"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board"), ap.add_argument("--row"), ap.add_argument("--pintypes"), ap.add_argument("-o")
    a = ap.parse_args(argv)
    row = json.load(open(a.row)) if a.row and os.path.exists(a.row) else None
    pt = json.load(open(a.pintypes)) if a.pintypes and os.path.exists(a.pintypes) else None
    s = summarize(a.board, row, pt)
    txt = json.dumps(s, indent=1, default=str)
    if a.o:
        with open(a.o, "w") as f:
            f.write(txt + "\n")
    else:
        print(txt)


if __name__ == "__main__":
    sys.exit(main())
