# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power-stage synthesis (research, opt-in): docs/topics/architecture/power-stage-synthesis.md (PST1-PST9)."""


def stage_anchor(cell):
    """A discrete boost with an off-board gate driver pivots about its low-side switch."""
    switches = cell.get("switches") or {}
    return cell.get("controller") or switches.get("high") or switches.get("low")
