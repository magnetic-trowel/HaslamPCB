# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fabrication profiles: one JSON file per fab process, every limit with its source.

haslamsynth writes a profile's `board` entries into the project's board setup (.kicad_pro rules), its `dru` entries
as custom rules at the top of the .kicad_dru (so design rules further down still win), and records the profile's
name in the project (text variable FAB_PROFILE) so preflight can check a board against it. Without a profile, KiCad's
defaults stand in for the fab's limits and a clean DRC says nothing about manufacturability (obd-solar FRICTION.md
#37).
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
DEFAULT = "jlc-2layer-1oz"


def load(name):
    p = HERE / f"{name}.json"
    if not p.exists():
        raise ValueError(f"unknown fab profile {name!r}; profiles: {', '.join(names())}")
    return json.loads(p.read_text())


def names():
    return sorted(p.stem for p in HERE.glob("*.json"))


def board_rules(profile):
    """{.kicad_pro rule key: mm}."""
    return {k: v[0] for k, v in profile.get("board", {}).items()}


def assembly(profile):
    """{"reflow_ramp_k_s": K/s, "reflow_pasty_k": K} from the profile's optional "assembly" section ([value, source]
    entries, like "board"); {} when the profile declares no reflow process."""
    return {k: v[0] for k, v in (profile or {}).get("assembly", {}).items()
            if k in ("reflow_ramp_k_s", "reflow_pasty_k")}


def process_variables(profile, board_spec=None):
    """Project text variables for the declared reflow process (the board spec wins over the profile):
    HASLAM_REFLOW_RAMP (K/s), HASLAM_REFLOW_PASTY_K (K)."""
    d = assembly(profile)
    for k in ("reflow_ramp_k_s", "reflow_pasty_k"):
        v = getattr(board_spec, k, None) if board_spec is not None else None
        if v:
            d[k] = v
    names = {"reflow_ramp_k_s": "HASLAM_REFLOW_RAMP", "reflow_pasty_k": "HASLAM_REFLOW_PASTY_K"}
    return {names[k]: f"{float(v):g}" for k, v in d.items() if v}


def dru_rules(profile):
    """Custom-rule text for the limits the board setup cannot express (plated pads differ from vias)."""
    d = {k: v[0] for k, v in profile.get("dru", {}).items()}
    src = profile.get("source", "")
    out = [f"# fab profile {profile['name']}: {src}"]
    if "pth_annular_width" in d:
        out.append(f'(rule "FAB:pth_annular_width"\n  (condition "A.Type == \'Pad\' && A.isPlated()")\n'
                   f'  (constraint annular_width (min {d["pth_annular_width"]}mm)))')
    if "pad_hole_to_hole" in d:
        out.append(f'(rule "FAB:pad_hole_to_hole"\n  (condition "A.Type == \'Pad\' && B.Type == \'Pad\'")\n'
                   f'  (constraint hole_to_hole (min {d["pad_hole_to_hole"]}mm)))')
    if "pth_hole_clearance" in d:
        out.append(f'(rule "FAB:pth_hole_clearance"\n  (condition "A.Type == \'Pad\' && A.isPlated()")\n'
                   f'  (constraint hole_clearance (min {d["pth_hole_clearance"]}mm)))')
    return "\n".join(out) + "\n"
