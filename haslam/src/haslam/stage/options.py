# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Design options of the power-stage synthesis that a design's intent sets (the LLM writes them; haslam obeys).

via_in_pad: a via inside an SMD pad needs a filled and capped via at the fab (cost; solder wicking otherwise).
  "warn" (default): allowed, and every via-in-pad the stage ends up with is reported as a warning;
  "allow": allowed, not reported; "forbid": no new stage via is placed in a pad, and a pad may not sit on a via.
Resolution order: the intent's knobs.stage.via_in_pad (the board's <stem>.haslam_intent.json, or an intent dict
given), the project's HASLAM_STAGE_VIA_IN_PAD text variable, the environment HASLAM_STAGE_VIA_IN_PAD, the default.
An intent with knobs.stage.exposed_pads (per-pad, evidence-backed approvals; haslam.stage.assembly) is "forbid"
everywhere except the pads it approves: assembly.permissions gives those pads, and every consumer (escape
channels, copper.synthesize, thermal vias, interface contracts) checks them per pad.
"""
import json
from pathlib import Path

VIA_IN_PAD = ("warn", "allow", "forbid")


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
        return "forbid"  # per-pad approvals: blanket permission never follows from a pad exception
    v = _intent_knob(board_path, intent, "stage", "via_in_pad")
    if v not in VIA_IN_PAD:
        from haslam.route.constraints import setting_env
        v = setting_env("stage_via_in_pad", board_path)    # the project's text variable, else the environment
    return v if v in VIA_IN_PAD else "warn"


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
