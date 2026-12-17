# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-layout questions and narrowly scoped, evidence-backed exposed-pad permissions."""

from collections import Counter
import math
import re
from shapely.geometry import Point

from .options import _intent_knob, via_in_pad

TREATMENTS = ("open", "tented_top", "tented_bottom", "plugged", "filled_capped")
ASK = (
    "Before handoff, inspect the exact manufacturer's PDF pin table, package drawing, "
    "recommended land pattern, stencil and layout pages for every listed part. Distinguish "
    "return, switch, other signals and no-connect pads. Cite document, revision and PDF pages. "
    "Record required versus optional vias, plane connection, hole size, number, paste windows "
    "and mask treatment. Separately cite the fab and assembler's approved process. "
    "Never derive permission from a reference layout, a generic package note or a PDF alone. "
    "If evidence is missing or conflicts, report it and withhold permission for new holes."
)
UNKNOWN = {"", "unknown", "tbd", "none", "null", "n/a", "?", "..."}


def questions(board, brief):
    from .exposed import contacts, enclosed_returns

    ids, returns, switches = set(), set(), set()
    for c in brief.get("structures", []):
        if c.get("kind") == "commutation_cell":
            ids.update([c.get("controller"), *(c.get("switches") or {}).values()])
            returns.add(c.get("ret") or c.get("gnd"))
            switches.add(c.get("sw"))
    by_ref = {}
    for row in contacts(board):
        by_ref.setdefault(row["ref"], []).append(
            dict(
                pad=row["pad"],
                net=row["net"],
                function=row["function"],
                routed_drills=sum(h["kind"] == "routed" for h in row["holes"]),
                footprint_drills=sum(h["kind"] == "footprint" for h in row["holes"]),
            )
        )
    parts = []
    for f in board.footprints:
        if (
            f.uuid not in ids
            and (f.ref not in by_ref or len({p.number for p in f.pads if p.number}) < 2)
            and not re.search(r"QFN|DFN|CSP|W?SON[-_]|PowerPAD|ThermalVias|\dEP\b", f.lib_id or "", re.I)
        ):
            continue
        pads = sorted({(p.number, p.net) for p in f.pads if p.number and p.net and not p.drill})
        parts.append(
            dict(
                ref=f.ref,
                value=f.value,
                lib_id=f.lib_id,
                lands=[list(k) for k in pads],
                return_nets=sorted({n for _, n in pads} & (returns - switches)),
                evidence=by_ref.get(f.ref, []),
            )
        )
        if f.uuid in ids and by_ref.get(f.ref):
            parts[-1]["enclosed_returns"] = enclosed_returns(board, f, parts[-1]["evidence"], parts[-1]["return_nets"])
    return dict(prompt=ASK, field="assembly.exposed_pads", default_new_on_pad_vias="forbid", parts=parts)


def validate(entries, parts):
    """Validate the board-spec record and again at consumption. Ambiguous scopes grant nothing."""
    if entries is None:
        return [], []
    if not isinstance(entries, list):
        return [], ["assembly.exposed_pads must be a list"]
    errors = []
    seen = set()
    for i, e in enumerate(entries):
        try:
            if not isinstance(e, dict):
                raise ValueError("expected object")
            ref, pad, net = (e[k] for k in ("ref", "pad", "net"))
            if not all(isinstance(v, str) and v for v in (ref, pad, net)):
                raise ValueError("expected a reference, pad number string and net")
            matches = [p for p in parts if p["ref"] == ref]
            if len(matches) != 1 or (ref, pad) in seen:
                raise ValueError("unknown or ambiguous reference or duplicate pad review")
            seen.add((ref, pad))
            owner = matches[0]
            if [pad, net] not in owner["lands"] or any(e[k] != owner[k] for k in ("lib_id", "value")):
                raise ValueError("package, value or pad net mismatch")
            if e["decision"] == "forbid":
                continue
            if "return_nets" in owner and net not in owner["return_nets"]:
                raise ValueError("not an unambiguous converter return")
            if e["decision"] != "allow" or e["vendor_vias"] not in ("permitted", "required"):
                raise ValueError("no explicit permission or conflicting vendor guidance")
            for k in ("pdf", "revision", "mask_paste", "fab_source", "assembly_source"):
                if not isinstance(e[k], str) or e[k].strip().lower() in UNKNOWN:
                    raise ValueError("missing " + k)
            if (
                not isinstance(e["pages"], list)
                or not e["pages"]
                or any(type(p) != int or p <= 0 for p in e["pages"])
            ):
                raise ValueError("need positive PDF page numbers")
            if e["treatment"] not in TREATMENTS or e["role"] != "return":
                raise ValueError("only reviewed return-pad treatments are supported")
            if (
                any(type(e[k]) not in (int, float) or not math.isfinite(e[k]) for k in ("diameter_mm", "drill_mm"))
                or not 0 < e["drill_mm"] < e["diameter_mm"]
            ):
                raise ValueError("invalid drill or diameter")
            if (
                any(type(e[k]) != int for k in ("min_new", "max_new"))
                or not 0 <= e["min_new"] <= e["max_new"]
                or not e["max_new"]
            ):
                raise ValueError("invalid count limits")
            if (
                e["vendor_vias"] == "required"
                and e["min_new"] == 0
                and not any(
                    v["pad"] == pad and v["net"] == net and v["footprint_drills"] for v in owner.get("evidence", [])
                )
            ):
                raise ValueError("required vias need a positive minimum or embedded holes")
        except (ValueError, TypeError, KeyError) as exc:
            errors.append(f"assembly.exposed_pads[{i}] {exc}")
    return ([], errors) if errors else (entries, [])


def permissions(board, path=None, intent=None, cells=None):
    """The via-in-pad policy for the vias a stage adds. True: any pad (options.via_in_pad "allow", or "warn", where
    the stage reports them); False: no pad ("forbid"); a dict {(ref, pad, net): approval} grants only those exact
    return contacts (knobs.stage.exposed_pads, everything else forbidden)."""
    args = (path or board.path, intent)
    rows = _intent_knob(*args, "stage", "exposed_pads")
    general = _intent_knob(*args, "stage", "via_in_pad")
    if rows is None:
        return via_in_pad(*args) != "forbid"
    if general is not None and general != "allow":
        return False
    if not rows:
        return False
    if cells is None:
        from haslam.circuit.brief import build

        cells = [c for c in build(board, facts=False)["structures"] if c["kind"] == "commutation_cell"]
    parts = questions(board, dict(structures=cells))["parts"]
    valid, _ = validate(rows, parts)
    safe = {c.get("ret") or c.get("gnd") for c in cells} - {c.get("sw") for c in cells}
    by_ref = {f.ref: f for f in board.footprints}
    allowed = {}
    for e in valid:
        if e["decision"] != "allow" or e["net"] not in safe:
            continue
        f = by_ref[e["ref"]]
        if not any(
            p.net == e["net"]
            and p.number == e["pad"]
            and p.kind == "smd"
            and not p.drill
            and f.side + ".Cu" in p.layers
            for p in f.pads
        ):
            continue
        allowed[e["ref"], e["pad"], e["net"]] = e
    return allowed


def accepts(rule, size, drill):
    return abs(rule["diameter_mm"] - size) < 1.0e-6 and abs(rule["drill_mm"] - drill) < 1.0e-6


def violations(policy, pads, vias, *, complete=True):
    """Pads are (ref, number, net, shapely geometry) in the same frame as the vias."""
    if policy is True:
        return []
    policy = policy or {}
    from shapely import STRtree

    counts = Counter()
    problems = []
    tree = STRtree([Point(v.x, v.y) for v in vias])
    radius = max((v.drill / 2 for v in vias), default=0.0)
    for ref, num, net, shape in pads:
        key = (ref, num, net)
        rule = policy.get(key)
        for idx in tree.query(shape.envelope.buffer(radius).envelope):
            v = vias[idx]
            at = Point(v.x, v.y)
            if shape.distance(at) > v.drill / 2:
                continue
            counts[key] += 1
            if (
                not rule
                or v.net != net
                or not accepts(rule, v.size, v.drill)
                or not shape.covers(at.buffer(v.drill / 2))
                or counts[key] > rule["max_new"]
            ):
                problems.append((ref, num, "unauthorized"))
    if complete:
        present = {p[0] for p in pads}
        for k, r in policy.items():
            if k[0] in present and counts[k] < r["min_new"]:
                problems.append((*k[:2], "insufficient"))
    return problems


def _via_key(v):
    return v.net, round(v.x, 3), round(v.y, 3), round(v.drill, 3)


def added_vias(board, baseline):
    """The vias of `board` not in `baseline` (a board or its path): a baseline via has the same net, drill and
    position (within 1e-3 mm). The stage judges only what it adds; a via the design already had is the designer's."""
    if baseline is None:
        return list(board.vias)
    if not hasattr(baseline, "vias"):
        from haslam.board.kicad_file import load
        baseline = load(str(baseline))
    old = [(v.net, v.x, v.y, v.drill) for v in baseline.vias]
    keys = {_via_key(v) for v in baseline.vias}

    def known(v):
        if _via_key(v) in keys:
            return True
        return any(n == v.net and abs(d - v.drill) < 1e-6 and math.hypot(x - v.x, y - v.y) <= 1e-3
                   for n, x, y, d in old)    # a position rounded across a .001 boundary
    return [v for v in board.vias if not known(v)]


def check_board(board, policy, baseline=None, *, complete=True):
    """violations() of the vias `board` adds over `baseline` (the source board or its path; None: every via)
    against `policy` (permissions()). A via is in a pad when its drill touches the pad's copper (distance from
    the via centre to the pad <= drill / 2): a hole whose edge reaches the land wicks solder from it."""
    from haslam.route.critical_recheck import pad_poly

    if policy is True:
        return []
    pads = [
        (f.ref, p.number, p.net, pad_poly(f, p, l))
        for f in board.footprints
        for p in f.pads
        if not p.drill
        for l in ("F.Cu", "B.Cu")
        if l in (p.layers or ())
    ]
    return violations(policy, pads, added_vias(board, baseline), complete=complete)


def main():
    """Generate a review packet without invoking layout, solving, or modifying the board."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    import argparse
    import json

    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("board")
    a = ap.parse_args()
    board = load(a.board)
    br = build(board, facts=False)
    packet = questions(board, br)
    policy = permissions(board)
    packet["general_permission"] = policy is True
    packet["active_pad_exceptions"] = list(policy.values()) if isinstance(policy, dict) else []
    packet["review_fields"] = [
        "ref",
        "value",
        "lib_id",
        "pad",
        "net",
        "decision",
        "role",
        "pdf",
        "revision",
        "pages",
        "vendor_vias",
        "treatment",
        "drill_mm",
        "diameter_mm",
        "min_new",
        "max_new",
        "mask_paste",
        "fab_source",
        "assembly_source",
    ]
    print(json.dumps(packet, indent=2))


if __name__ == "__main__":
    main()
