# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Recorded rule changes: the decision the commanding LLM takes on a feasibility finding, written into a copy of
the board's own design rules (board facts, never a haslam setting) with its provenance beside it.

A change set (JSON):

    {"changes": [
       {"rule": "clearance", "value": 0.1, "scope": "all",
        "reason": "the source's PADS rules give PAD_TO_PAD 4 mil; JLCPCB standard builds 0.09 mm",
        "finding": "pad_spacing_below_clearance", "fab": "JLCPCB", "fab_class": "standard",
        "fab_cost": "no surcharge", "decided_by": "<who decided>"},
       {"rule": "via", "value": [0.45, 0.2]},
       {"rule": "dru", "text": "(rule \"U101 field\" (condition \"A.insideCourtyard('U101')\") (constraint clearance (min 0.09mm)))"},
       {"rule": "stackup", "text": "1+8+1 HDI: microvias B.Cu-In8.Cu", "reason": "..."}],
     "note": "..."}

Rules applied to the copy (`scope` "all", the default, "netclass:NAME", or "board": the board minimum only):
- clearance: net-class clearances above the value lowered to it, the board minimum too;
- track_width: net-class track widths above the value lowered to it (the width haslam's routers use), the board
  minimum track width too;
- via: [diameter, drill]: net-class vias above it lowered to it, the board minimums (via diameter, hole, annular
  ring) too;
- netclass_via: [diameter, drill]: the net class's via set to it (raised or lowered: a class via the board's own
  rules refuse, feasibility finding netclass_via_illegal), the board minimums unchanged;
- microvia: [diameter, drill]: net-class and board microvia sizes;
- hole_clearance, hole_to_hole, edge_clearance (copper to the board edge): the board minimums;
- dru: a custom rule appended to the .kicad_dru (checked with haslam.board.dru_check when KiCad's grammar is known);
- facts: {"facts": {"nets": {...}, "parts": {...}}}: operating facts (haslam.intent.facts: a rail's V_V with its
  source and why) merged into the board's intent file (<stem>.haslam_intent.json), what a rail voltage estimated from
  the parts becomes once the LLM states it; the facts it replaces are recorded;
- stackup (or note): recorded only (applied: false): a stack-up the board does not state cannot be written by rule.
Each applied change records the values before and after. The copy carries haslam-overrides.json: the source
board (path, sha256 of each file), the changes and when; haslam.feasibility.check reports them as
`constraints_changed`, so every later report says which constraints differ from the original board.
The original board is never written.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import shutil
from pathlib import Path

from .core import OVERRIDES
from .design_rules import change


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def apply(board, spec, outdir, now=None):
    """Copy the board (its .kicad_pcb and the project files of the same stem) to `outdir`, apply the change set
    `spec` to the copy's .kicad_pro / .kicad_dru, and write the record (haslam-overrides.json) beside it.
    -> dict(board: the copy's .kicad_pcb, record: the record)."""
    board = Path(board)
    out = Path(outdir)
    if out.resolve() == board.parent.resolve():
        raise ValueError("the copy must not overwrite the original board")
    out.mkdir(parents=True, exist_ok=True)
    # the project files of the board: <stem>.kicad_pro, .kicad_dru, .kicad_prl, <stem>.haslam_intent.json
    srcs = sorted(p for p in board.parent.iterdir() if p.is_file() and p.name.startswith(board.stem + "."))
    for p in srcs:
        shutil.copy2(p, out / p.name)
    prev = board.parent / OVERRIDES
    record = json.loads(prev.read_text()) if prev.exists() else dict(changes=[])
    rec = apply_in_place(out / board.name, spec, record=record, now=now,
                         source=dict(path=str(board), files={p.name: _sha(p) for p in srcs}))
    return dict(board=str(out / board.name), record=rec)


def project_of(board):
    """A .kicad_pro (as a dict) holding the design rules the board states (haslam.board.kicad_file's reading: the
    board file's own setup for a board without a project, KiCad's defaults where it states none), for a board that
    has no project file: KiCad reads the rules from the project when there is one, so the change goes there."""
    from haslam.board import kicad_file as K
    r = K.load(board).rules
    rules = dict(min_clearance=r.clearance, min_track_width=r.track_min, min_via_diameter=r.via_min,
                 min_through_hole_diameter=r.via_drill_min, min_via_annular_width=r.annular_min,
                 min_microvia_diameter=r.microvia_min, min_microvia_drill=r.microvia_drill_min,
                 min_hole_clearance=r.hole_clearance, min_hole_to_hole=r.hole_to_hole,
                 min_copper_edge_clearance=r.edge_clearance)
    classes = []
    for name, c in (r.netclasses or {}).items():
        if "," in name:
            continue     # a composite KiCad derives from its members
        d = dict(name=name, clearance=c.clearance, track_width=c.track_width, via_diameter=c.via_diameter,
                 via_drill=c.via_drill, microvia_diameter=c.microvia_diameter, microvia_drill=c.microvia_drill,
                 diff_pair_width=c.diff_pair_width, diff_pair_gap=c.diff_pair_gap)
        classes.append({k: v for k, v in d.items() if v is not None})
    ns = dict(classes=classes)
    if r.netclass_patterns:
        ns["netclass_patterns"] = [dict(pattern=p, netclass=c) for p, c in r.netclass_patterns]
    return dict(board=dict(design_settings=dict(rules=rules)), net_settings=ns, meta=dict(version=3))


def _facts(board, ch):
    """Merge ch["facts"] into the intent file beside `board`; -> [[facts.<section>.<key>.<field>, before, after]]."""
    from haslam.intent.facts import INTENT_EXT, SCHEMA as INTENT_SCHEMA
    p = Path(board).with_suffix(INTENT_EXT)
    doc = json.loads(p.read_text()) if p.exists() else {"schema": INTENT_SCHEMA}
    facts = doc.setdefault("facts", {})
    log = []
    for sec, items in (ch.get("facts") or {}).items():
        if not isinstance(items, dict):
            raise ValueError(f"facts.{sec} must be an object")
        dst = facts.setdefault(sec, {})
        for key, vals in items.items():
            cur = dst.setdefault(key, {})
            for f, v in (vals.items() if isinstance(vals, dict) else [("value", vals)]):
                if cur.get(f) != v:
                    log.append([f"facts.{sec}.{key}.{f}", cur.get(f), v])
                    cur[f] = v
    p.write_text(json.dumps(doc, indent=1) + "\n")
    return log


def apply_in_place(board, spec, record=None, now=None, source=None):
    """Apply `spec` to the project files beside `board` (a copy: never the original) and write the record."""
    board = Path(board)
    pro_p = board.with_suffix(".kicad_pro")
    created = not pro_p.exists()
    pro = project_of(board) if created else json.loads(pro_p.read_text())
    dru_p = board.with_suffix(".kicad_dru")
    dru_lines = []
    done = []
    for ch in spec.get("changes") or []:
        if ch.get("rule") == "facts":
            log = _facts(board, ch)
        else:
            log = change(pro, dru_lines, ch)
        done.append(dict(ch, applied=log is not None, edits=log or []))
    pro_p.write_text(json.dumps(pro, indent=2) + "\n")
    if dru_lines:
        old = dru_p.read_text() if dru_p.exists() else "(version 1)\n"
        from haslam.board.dru_check import rule_spans, static_check

        def why_not(text):
            err = next((x for x in static_check(text) if x.severity == "error"), None)
            return str(err) if err else None
        text = old.rstrip("\n") + "\n" + "\n".join(dru_lines) + "\n"
        if why_not(text) and (why_not(old) or not rule_spans(old)):
            # the old file had no effect on KiCad's DRC (rejected, so dropped, or no rule in it, e.g. all comments
            # and no version header): a valid file with the new rules, the old text kept as comments
            done.append(dict(rule="note", applied=False, edits=[],
                             text=f"the board's .kicad_dru had no effect in KiCad ({why_not(old) or 'no rule in it'}); "
                                  f"the copy keeps its text as comments under a valid header"))
            text = "(version 1)\n" + "".join(f"# {l}\n" for l in old.splitlines()) + "\n".join(dru_lines) + "\n"
        dru_p.write_text(text)
        try:
            from haslam.board.dru_check import rejection
            why = rejection(str(dru_p), str(board))
        except Exception:   # noqa: BLE001 - the checker is optional here
            why = None
        if why:
            raise ValueError(f"the custom rules after the change are rejected by KiCad's grammar: {why}")
    rec = dict(record or dict(changes=[]))
    stamp = now or _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    for d in done:
        d.setdefault("at", stamp)
    rec["schema"] = "haslam.feasibility.overrides/1"
    rec["changes"] = list(rec.get("changes") or []) + done
    if source:
        rec.setdefault("sources", []).append(dict(source, at=stamp))
    if created:
        rec.setdefault("notes", []).append("the board had no .kicad_pro: one was written holding the rules haslam "
                                           "reads from the board (haslam.board.kicad_file), then changed")
    if spec.get("note"):
        rec.setdefault("notes", []).append(spec["note"])
    board.with_name(OVERRIDES).write_text(json.dumps(rec, indent=1) + "\n")
    return rec
