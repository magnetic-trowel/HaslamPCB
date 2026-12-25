# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Do the parts that belong on a board edge reach it, with nothing standing between them and it?

    edge_check.py BOARD.kicad_pcb [BOARD_JSON] [--json OUT]                      (in the haslam venv)

KiCad's DRC cannot see it: a USB receptacle 15.5 mm inside the board with a button in its mouth has 0 errors (F7 audit,
2026-12-24). What is judged comes from facts only, never from part names:

| fact | the part's edge |
|---|---|
| board.json `fixed` entry with "edge" (hand-written, or boardgeom.anchor_edges) | that edge |
| the intent's on_edge relation (d.place.edge) | that edge ("edge:nearest": the nearest) |
| a "PCB Edge" line in the footprint's own drawing (board_spec.edge_mark), for a part the design does not fix | the edge it faces |

The mating side is known when board.json says it ("face") or the footprint draws the board edge. The side the body
overhangs the pads (board_spec.face_from_gaps) is only a hint: a top-entry connector looks the same, and a terminal
block's overhang is nearly symmetric. On 2,500 human boards (parts whose courtyard is within 1 mm of one edge) the drawn
edge was that edge for 30 of 31 parts, the overhang for 546 of 790 connectors: 23 of 23 USB-C TYPE-C-31-M-12, 2 of 10 Phoenix
MKDS-1,5-2-5.08 terminals. Fails:
- reach: the courtyard is more than the on_edge tolerance (the relation's length, else EDGE_TOL_MM) from the edge. A
  board.json entry whose footprint gives no sign that it faces that edge is as far in as it says, so it is not judged;
- faces: the known mating side points elsewhere than the edge;
- blocked: the mating side (known, or hinted) is at that edge and a courtyard on the same board side stands between.
Listed under `unknown`, not judged: a hint that points away from the part's edge, and a fixed part with a hint but no
stated edge. Exit 1 when a part fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from board_spec import EDGE_TOL_MM, edge_gaps, edge_mark, face_from_gaps, facing  # noqa: E402

AREA_MIN_MM2 = 0.01         # an overlap below this is a shared courtyard line


def _marks(path):
    """{footprint uuid: (side at rot 0, coordinate)} of the footprints whose drawing shows the board edge."""
    from haslam.board import sexpr
    out = {}
    for fp in sexpr.kids(sexpr.parse(Path(path).read_text(encoding="utf-8")), "footprint"):
        lines = []
        for ln in sexpr.kids(fp, "fp_line"):
            if sexpr.value(ln, "layer") == "Dwgs.User":
                a, b = sexpr.first(ln, "start"), sexpr.first(ln, "end")
                lines.append(tuple(float(v) for v in (a[1], a[2], b[1], b[2])))
        pads = [tuple(float(v) for v in sexpr.first(p, "at")[1:3]) for p in sexpr.kids(fp, "pad")]
        m = edge_mark([str(t[2]) for t in sexpr.kids(fp, "fp_text") if len(t) > 2], lines, pads)
        if m:
            out[sexpr.value(fp, "uuid")] = m
    return out


def _box(fp):
    """The courtyard's bounding box in board coordinates (x0, y0, x1, y1), or None."""
    from haslam.board import transform
    cy = transform.courtyard(fp)
    return transform.bounds(cy) if cy else None


def _face0(fp):
    from haslam.board import transform
    from haslam.place.legalize import pad_shape
    from shapely.affinity import rotate, translate
    cy = transform.courtyard(fp, 0.0, 0.0, 0.0, "F")
    pads = [translate(rotate(pad_shape(p), -p.lrot, origin=(0, 0)), p.lx, p.ly) for p in fp.pads]
    if not cy or not pads:
        return None
    c, b = transform.bounds(cy), transform.bounds(pads)
    return face_from_gaps({"north": b[1] - c[1], "south": c[3] - b[3], "west": b[0] - c[0], "east": c[2] - b[2]})


def _strip(box, side, W, H):
    """The board between a box's `side` and the outline there."""
    x0, y0, x1, y1 = box
    return {"west": (0.0, y0, x0, y1), "east": (x1, y0, W, y1), "north": (x0, 0.0, x1, y0), "south": (x0, y1, x1, H)}[side]


def _overlap(a, b):
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _length(mag):
    m = str(mag or "").strip().lower()
    try:
        return float(m[:-2]) if m.endswith("mm") else None
    except ValueError:
        return None


def check(path, spec=None, intent=None, only=None):
    """{"parts": {ref: row}, "fail": [text], "unknown": [text]}. spec: board.json's dict; intent: the haslam intent;
    only: judge these references against each other (a board whose other parts are not placed yet)."""
    from haslam.board.kicad_file import load
    from haslam.place.edge_check import _outline
    b = load(Path(path))
    outline = _outline(b)
    if outline is None:
        return {"parts": {}, "fail": ["the board has no closed outline"], "unknown": []}
    ox, oy, ex, ey = outline.bounds
    W, H = ex - ox, ey - oy
    fixed = (spec or {}).get("fixed") or {}
    stated = {r: dict(edge=f["edge"], by="board.json", tol=EDGE_TOL_MM) for r, f in fixed.items() if f.get("edge")}
    for r in (intent or {}).get("relations") or []:
        if r.get("kind") == "on_edge" and r.get("part"):
            stated.setdefault(str(r["part"]).split(".", 1)[0], dict(
                edge=str(r.get("edge", "")).removeprefix("edge:"), by=f"relation {r.get('id')}",
                tol=_length(r.get("mag")) or EDGE_TOL_MM))
    marks = _marks(path)
    boxes = {fp.uuid: tuple(v - o for v, o in zip(bx, (ox, oy, ox, oy)))
             for fp in b.footprints if (bx := _box(fp)) and (only is None or fp.ref in only)}
    rows, fail, unknown = {}, [], []
    for fp in sorted(b.footprints, key=lambda f: f.ref):
        box = boxes.get(fp.uuid)
        if box is None:
            continue
        f, st, mark = fixed.get(fp.ref) or {}, stated.get(fp.ref), marks.get(fp.uuid)
        f0 = f.get("face_at_rot0") or (mark[0] if mark else None)
        known = f.get("face") or (facing(f0, fp.rot) if f0 and fp.side == "F" else None)
        hint = None if known or fp.side != "F" else facing(h0, fp.rot) if (h0 := _face0(fp)) else None
        faces = known or hint
        gaps = edge_gaps(box, W, H)
        if st is None and mark and known and fp.ref not in fixed:
            st = dict(edge=known, by="the board edge drawn in its footprint", tol=EDGE_TOL_MM)
        if st is None:
            if fp.ref in fixed and faces and gaps[faces] > EDGE_TOL_MM:
                unknown.append(f"{fp.ref}: its body overhangs its pads to the {faces}, {gaps[faces]:.1f} mm from that "
                               f"edge, and no edge is stated for it; if a plug or cable enters there, fix it at the edge")
            continue
        edge = min(gaps, key=gaps.get) if st["edge"] == "nearest" else st["edge"]
        if edge not in gaps:
            continue
        row = rows[fp.ref] = dict(edge=edge, by=st["by"], faces=faces, faces_from="stated or drawn" if known else
                              "body overhang" if hint else None, gap_mm=round(gaps[edge], 2), blocked_by=[])
        why = []
        if faces is None or (hint and hint != edge):
            unknown.append(f"{fp.ref}: check that its plug or wires enter from the {edge} edge: its footprint "
                           + (f"overhangs its pads more to the {hint}" if hint else "does not show the mating side"))
        if st["by"] == "board.json" and known is None and hint != edge:
            row["judged"] = "position as stated; mating side unknown"
        elif gaps[edge] > st["tol"] + 1e-6:
            why.append(f"{gaps[edge]:.1f} mm inside the {edge} edge (at most {st['tol']:g} mm; edge from {st['by']})")
        if known and known != edge:
            why.append(f"its mating side faces {known}, not the {edge} edge")
        elif faces == edge:
            strip = _strip(box, edge, W, H)
            row["blocked_by"] = sorted(o.ref for o in b.footprints if o.uuid != fp.uuid and o.uuid in boxes
                                       and o.side == fp.side and _overlap(strip, boxes[o.uuid]) > AREA_MIN_MM2)
            if row["blocked_by"]:
                why.append(f"{', '.join(row['blocked_by'])} between its mating side and the edge")
        row["ok"] = not why
        if why:
            fail.append(f"{fp.ref} ({fp.lib_id.split(':')[-1]}): " + "; ".join(why))
    return {"parts": rows, "fail": fail, "unknown": unknown}


def _load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError, TypeError):
        return None


def board_json_of(board):
    """The board.json a board was built from: beside it (haslamsynth build's out/), else in the design's folder."""
    d = Path(board).resolve().parent
    return next((p for p in (d / "board.json", d.parent / "board.json") if p.exists()), None)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("board_json", nargs="?", help="default: board.json beside the board, else one folder up")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    res = check(a.board, _load(a.board_json or board_json_of(a.board)),
                _load(Path(a.board).with_suffix(".haslam_intent.json")))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    for ref, r in res["parts"].items():
        print(f"{'ok  ' if r['ok'] else 'FAIL'} {ref}: {r['edge']} edge ({r['by']}), courtyard {r['gap_mm']:g} mm "
              f"from it, faces {r['faces'] or '? (its footprint does not show it)'}")
    for x in res["fail"]:
        print(f"fail {x}")
    for x in res["unknown"]:
        print(f"unknown {x}")
    print(f"edge_check: {len(res['parts'])} part(s) on an edge, {len(res['fail'])} fail, {len(res['unknown'])} unknown")
    return 1 if res["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
