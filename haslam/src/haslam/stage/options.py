# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Design options of the power-stage synthesis that a design's intent sets (the LLM writes them; haslam obeys).

via_in_pad: a via inside an SMD pad needs a filled and capped via at the fab (cost; solder wicking otherwise).
  "warn" (default): allowed, and every via-in-pad the stage ends up with is reported as a warning;
  "allow": allowed, not reported; "forbid": no stage via is placed in a pad, and a pad may not sit on a via.
Resolution order: the intent's knobs.stage.via_in_pad (the board's <stem>.haslam_intent.json, or an intent dict
given), the project's HASLAM_STAGE_VIA_IN_PAD text variable, the environment HASLAM_STAGE_VIA_IN_PAD, the default.
"""
import json
import os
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
    d = (d or {}).get("knobs") or {}
    for k in keys:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def via_in_pad(board_path=None, intent=None):
    v = _intent_knob(board_path, intent, "stage", "via_in_pad")
    if v not in VIA_IN_PAD:
        try:
            from haslam.route.constraints import setting_env
            v = setting_env("stage_via_in_pad", board_path)
        except Exception:  # noqa: BLE001 (a missing project file is the default)
            v = os.environ.get("HASLAM_STAGE_VIA_IN_PAD")
    return v if v in VIA_IN_PAD else "warn"
