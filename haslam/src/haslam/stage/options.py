# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Design options of the power-stage synthesis that a design's intent sets (the LLM writes them; haslam obeys).

via_in_pad grants broad permission. A thermal pad can have a narrower assembly-specific approval.
  See stage.assembly for the scoped gate and required evidence.
  Only an explicit "allow" in design intent authorizes the process. A warning, legacy project
  variable or shell setting is not fabrication authorization.
"""
import json
from pathlib import Path

VIA_IN_PAD = ("allow", "forbid")


def _intent_knob(board_path, intent, *keys):
    d = intent
    if d is None and board_path:
        p = Path(str(board_path))
        f = p.with_name(p.name.split(".kicad_pcb")[0] + ".haslam_intent.json")
        if f.exists():
            try:
                d = json.loads(f.read_text())
            except (OSError, ValueError):
                d = None
    d = d.get("knobs") if isinstance(d, dict) else None
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def via_in_pad(board_path=None, intent=None):
    if _intent_knob(board_path, intent, "stage", "exposed_pads") is not None:
        return "forbid"  # blanket permission never follows from a pad exception
    v = _intent_knob(board_path, intent, "stage", "via_in_pad")
    return "allow" if v == "allow" else "forbid"



def operating_facts(board_path):
    """Preserve bare corpus facts before the neutral intent defaults attach a schema."""
    from haslam.intent.facts import check_facts, facts_of, for_board, sidecar, SECTIONS, OTHER_SECTIONS
    path = sidecar(board_path)
    if not path.exists():
        return None
    raw = json.loads(path.read_text())
    sections = set(SECTIONS + OTHER_SECTIONS)
    if "schema" not in raw and raw.keys() <= sections:
        facts = facts_of(raw)
        check_facts(facts)
        return facts
    doc, _ = for_board(board_path)
    return facts_of(doc)
