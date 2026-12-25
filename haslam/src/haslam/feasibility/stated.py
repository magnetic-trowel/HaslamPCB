# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The design rules a board's source states: which of its rules somebody set, and the values the original design
file gives.

A board without a .kicad_pro runs under KiCad's defaults (0.2 mm clearance and track, 0.5 mm via, 0.5 mm copper to
edge). `kicad-cli pcb import` writes no project, so an imported Eagle or Altium board loses the rules its file
holds, and a KiCad 6+ board committed without its project never had them. `stated_dims` says which rules the board's
own files set (the others are KiCad's defaults, nobody's decision). `read_source` reads a source's rules
(haslam.feasibility.design_rules: Eagle, Altium, KiCad projects).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .design_rules import _PRO_KEYS, DEFAULTS, DIMS, altium_rules, cfb_stream, read_source  # noqa: F401 - one import for callers

_SETUP_KEYS = dict(track_width="trace_min", via_diameter="via_min_size", via_drill="via_min_drill",
                   edge_clearance="edge_clearance")


# ----------------------------------------------------------------------------- what the board itself states
def stated_dims(board_path):
    """{dimension: the file that states it} for a board as its author left it (the corpus's files, not a prepared
    task's: preparing a board writes a project holding KiCad's defaults)."""
    p = Path(board_path)
    pro = p.with_suffix(".kicad_pro")
    if pro.exists():
        try:
            d = json.loads(pro.read_text(encoding="utf-8", errors="replace"))
        except ValueError:
            return {}
        rules = ((d.get("board") or {}).get("design_settings") or {}).get("rules") or {}
        out = {dim: pro.name for dim, k in _PRO_KEYS.items() if rules.get(k) is not None}
        if any(c.get("clearance") is not None for c in (d.get("net_settings") or {}).get("classes") or []):
            out["clearance"] = pro.name
        return out
    text = p.read_text(encoding="utf-8", errors="replace")
    out = {dim: "board setup" for dim, k in _SETUP_KEYS.items() if re.search(rf"^\s*\({k} ", text, re.M)}
    if re.search(r"^\s*\(net_class ", text, re.M):
        out["clearance"] = "board setup"
    return out
