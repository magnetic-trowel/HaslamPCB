# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""fill(board, zones): pcbnew.ZONE_FILLER(board).Fill(zones), also where that never returns.

KiCad 10.0.7 fills overlapping zones of different nets from the higher priority down, and breaks a tie of
priorities by uuid (ZONE::HigherPriority). Zones that share the uuid too (KiCad 4 and older wrote
`(tstamp 0)` on zones, which loads as the all-zero uuid) each wait for the other: neither fill is ever started and
ZONE_FILLER::Fill polls for ever (`kicad-cli pcb drc --refill-zones` too). For such a board, and no other, the
zones get uuids for the length of the fill in which zones that wait for each other differ (the earlier in the
board's list goes last) and every other pair compares as before, also as equal; then they get their own back. Other
boards are filled as they are: KiCad also compares uuids between zones of one net, so new uuids can change a
fill that works.

Runs in KiCad's Python (pcbnew_bridge.py, drc_items.UNCONNECTED_PY).
"""
import uuid as _uuid

import pcbnew

EXTRA_CLEARANCE_NM = 500      # KiCad's ADVANCED_CFG m_ExtraClearance (0.0005 mm), which pcbnew in Python cannot change


class _Zone:
    """What the filler asks of a zone, read once (each question to KiCad from Python costs microseconds)."""

    def __init__(self, index, z, base, fillets):
        self.index, self.z = index, z
        self.net = z.GetNetCode()
        self.layers = set(z.GetLayerSet().Seq())
        # ZONE_FILLER::zoneKnockoutMayInteract: this zone's own share of the reach when it waits
        self.radius = int(z.GetCornerRadius()) if fillets and z.GetCornerSmoothingType() in (
            pcbnew.ZONE_SETTINGS.CORNER_SMOOTHING_CHAMFER, pcbnew.ZONE_SETTINGS.CORNER_SMOOTHING_FILLET) else 0
        self.reach = base + z.GetMinThickness()
        bb = z.GetBoundingBox()
        self.box = (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom())

    def near(self, other, reach):
        a, b = self.box, other.box
        return (a[0] - reach <= b[2] and b[0] <= a[2] + reach and a[1] - reach <= b[3] and b[1] <= a[3] + reach)

    def waits(self, other):
        """zoneKnockoutMayInteract(self, other)."""
        reach = self.reach + self.radius + other.radius
        return self.near(other, reach) and self.z.Outline().Collide(other.z.Outline(), reach)


def waiting_pairs(board, zones):
    """Index pairs of `zones` that wait for each other in KiCad's filler (its zone_fill_dependency, both ways)."""
    by_uuid, out = {}, []
    for i, z in enumerate(zones):
        if not z.GetIsRuleArea() and z.GetNumCorners() > 2:
            by_uuid.setdefault(z.m_Uuid.AsString(), []).append((i, z))
    shared = [same for same in by_uuid.values() if len(same) > 1]
    if not shared:
        return out
    ds = board.GetDesignSettings()
    base = board.GetMaxClearanceValue() + ds.m_MaxError + EXTRA_CLEARANCE_NM
    for same in shared:
        zs = [_Zone(i, z, base, ds.m_ZoneKeepExternalFillets) for i, z in same]
        most = max(z.reach for z in zs) + 2 * max(z.radius for z in zs)
        zs.sort(key=lambda z: z.box[0])
        for k, a in enumerate(zs):
            for b in zs[k + 1:]:
                if b.box[0] > a.box[2] + most:
                    break                      # sorted by left edge: the rest are farther still
                if a.net == b.net or not a.near(b, most) or not a.layers & b.layers:
                    continue
                if a.z.HigherPriority(b.z) or b.z.HigherPriority(a.z):
                    continue
                if a.waits(b) and b.waits(a):
                    out.append((min(a.index, b.index), max(a.index, b.index)))
    return sorted(out)


def _fill_uuids(own, pairs):
    """New uuids for zones with uuids `own`: those of a pair in `pairs` differ, every other two compare as before
    unless only one of them had to move past a zone it is paired with."""
    before = {}
    for i, j in pairs:
        before.setdefault(j, []).append(i)
    step = [0] * len(own)
    for j in range(len(own)):
        taken = {step[i] for i in before.get(j, ())}
        while step[j] in taken:
            step[j] += 1
    rank = {k: n for n, k in enumerate(sorted(set(zip(own, step))), 1)}
    # spread over the uuid space, off every uuid in the file: KiCad caches clearances by uuid
    return [str(_uuid.UUID(int=(rank[k] << 96) + 0x5A17_9E3B_74C2_8D6F_B1E5_0A93)) for k in zip(own, step)]


def fill(board, zones):
    """Fill `zones` (a pcbnew.ZONES with all of `board`'s own zones); returns the filler's result."""
    filler, zs = pcbnew.ZONE_FILLER(board), list(board.Zones())
    pairs = waiting_pairs(board, zs)
    if not pairs:
        return filler.Fill(zones)
    # the filler compares footprint zones too, but no rule area (and rules name a rule area by its uuid)
    zs += [z for fp in board.GetFootprints() for z in fp.Zones()]
    zs = [(i, z) for i, z in enumerate(zs) if not z.GetIsRuleArea()]
    at = {i: k for k, (i, _) in enumerate(zs)}
    own = [z.m_Uuid.AsString() for _, z in zs]
    try:
        for (_, z), u in zip(zs, _fill_uuids(own, [(at[i], at[j]) for i, j in pairs])):
            z.SetUuidDirect(pcbnew.KIID(u))
        return filler.Fill(zones)
    finally:
        for (_, z), u in zip(zs, own):
            z.SetUuidDirect(pcbnew.KIID(u))
