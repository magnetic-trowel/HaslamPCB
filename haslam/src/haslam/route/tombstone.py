# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The tombstone judge: whether the copper on the two pads of a small two-terminal SMD part is asymmetric enough
to risk tombstoning in reflow (one pad wets before the other and the part stands up).

One rule for the check and the copper that avoids it: tools/research/llm-design/synth/scripts/tombstone_check.py
judges a finished board with it, and haslam.route.power_copper's neck="selective" necks a land only where its
predicted copper would fail it. Plain Python, no imports: tombstone_check runs under KiCad's Python and loads this
file by path.

An attachment record (one per pad, on the pad's copper layer):
    zone: "solid" | "thermal" | "none" | None   a zone of the pad's net covering the pad and how it connects
    zone_name: str                              that zone's name (messages only)
    tracks: int, track_w_mm: float              tracks of the pad's net ending in the pad, their total width
    spokes_w_mm: float                          a thermal relief's spokes, total width (2 spokes at least)
"""


def attachment(zone=None, zone_name="", tracks=0, track_w_mm=0.0, spokes_w_mm=0.0):
    """An attachment record (see the module docstring)."""
    return dict(zone=zone, zone_name=zone_name, tracks=tracks, track_w_mm=track_w_mm, spokes_w_mm=spokes_w_mm)


def copper_w(x):
    """The width of copper into a pad without a solid pour: its tracks, plus a thermal relief's spokes."""
    return x["track_w_mm"] + (x["spokes_w_mm"] if x["zone"] == "thermal" else 0)


def judge(a, b, pad_w_mm):
    """Why the two pads' copper is asymmetric, or None. a, b: attachment records; pad_w_mm: the pads' smaller
    dimension (mm).

    Asymmetric: exactly one pad solid in a pour (solid against a thermal relief, tracks or nothing), or, with no
    solid pour, one pad's tracks at least as wide as the pad and its copper more than 3x the other's. Both pads
    solid is symmetric; a thermal relief against a thin track is the usual remedy, not a risk."""
    sa, sb = a["zone"] == "solid", b["zone"] == "solid"
    if sa != sb:
        s, o = (a, b) if sa else (b, a)
        other = (f"a thermal relief ({o['zone_name'] or 'zone'})" if o["zone"] == "thermal" else
                 f"{o['tracks']} track(s), {o['track_w_mm']:g} mm wide" if o["tracks"] else "no copper")
        return f"solid pour ({s['zone_name'] or 'zone'}) on one pad, {other} on the other"
    if not sa:
        h, o = (a, b) if copper_w(a) >= copper_w(b) else (b, a)
        # the heavy side's tracks alone are as wide as the pad: a thermal relief is the accepted remedy, not a risk
        if h["track_w_mm"] >= pad_w_mm and copper_w(h) > 3 * copper_w(o):
            return (f"{h['track_w_mm']:g} mm of track into one pad, {copper_w(o):g} mm of copper into the other "
                    f"(pad {pad_w_mm:g} mm)")
    return None
