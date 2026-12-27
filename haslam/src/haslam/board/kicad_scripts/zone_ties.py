# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""fill(board, zones): pcbnew.ZONE_FILLER(board).Fill(zones), also where that never returns.

KiCad 10.0.7 fills overlapping zones of different nets from the higher priority down, and breaks a tie of
priorities by uuid (ZONE::HigherPriority). Zones that share the uuid too (KiCad 4 and older wrote
`(tstamp 0)` on zones, which loads as the all-zero uuid) each wait for the other: neither fill is ever started and
ZONE_FILLER::Fill polls for ever (`kicad-cli pcb drc --refill-zones` too). For such a board, and no other, the
zones get uuids for the length of the fill that keep the order of the ones they have and break ties by the
order of the board's zone list; then they get their own back. Other boards are filled as they are: KiCad also
compares uuids between zones of one net, so new uuids can change a fill that works.

Runs in KiCad's Python (pcbnew_bridge.py, drc_items.UNCONNECTED_PY).
"""
import pcbnew


def _reach(board, a, b):
    """At least the distance within which KiCad makes one of two zones wait (zoneKnockoutMayInteract)."""
    r = board.GetMaxClearanceValue() + board.GetDesignSettings().m_MaxError
    r += max(a.GetMinThickness(), b.GetMinThickness()) + a.GetCornerRadius() + b.GetCornerRadius()
    return r + 10_000       # nm; KiCad's own extra clearance is 500


def waiting_pairs(board, zones):
    """Index pairs of `zones` that wait for each other in KiCad's filler."""
    zs = [(i, z) for i, z in enumerate(zones) if not z.GetIsRuleArea() and z.GetNumCorners() > 2]
    by_uuid, out = {}, []
    for i, z in zs:
        by_uuid.setdefault(z.m_Uuid.AsString(), []).append((i, z))
    for same in by_uuid.values():
        for k, (i, a) in enumerate(same):
            for j, b in same[k + 1:]:
                if a.GetNetCode() == b.GetNetCode() or a.HigherPriority(b) or b.HigherPriority(a):
                    continue
                if not any(b.IsOnLayer(la) for la in a.GetLayerSet().Seq()):
                    continue
                if a.Outline().Collide(b.Outline(), _reach(board, a, b)):
                    out.append((i, j))
    return out


def fill(board, zones):
    """Fill `zones` (a pcbnew.ZONES) of `board`; returns the filler's result."""
    filler = pcbnew.ZONE_FILLER(board)
    if not waiting_pairs(board, list(zones)):
        return filler.Fill(zones)
    # footprint zones too: the filler compares board zones with them
    every = list(board.Zones()) + [z for fp in board.GetFootprints() for z in fp.Zones()]
    own = [z.m_Uuid.AsString() for z in every]
    try:
        for rank, i in enumerate(sorted(range(len(every)), key=lambda i: (own[i], i)), 1):
            every[i].SetUuidDirect(pcbnew.KIID(f"00000000-0000-0000-0000-{rank:012x}"))
        return filler.Fill(zones)
    finally:
        for z, u in zip(every, own):
            z.SetUuidDirect(pcbnew.KIID(u))
