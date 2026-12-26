# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

from offer_audit import connectivity, footprint_matches, reproduction, summarize


def test_drill_alternatives_stay_individual():
    pads = {u: dict(ref="C1", number="1", kind="thru_hole", net="N") for u in ("a", "b")}
    items = [dict(kind="pad", uuid=u, cluster=i) for i, u in enumerate(pads)]
    assert connectivity(pads, items)["split_nets"] == ["N"]
    assert connectivity(pads, items[:1])["unseen"] == ["b"]
    items[1]["cluster"] = 0
    assert not connectivity(pads, items)["split_nets"]


def test_source_findings_need_the_same_footprint_and_still_fail():
    v = dict(type="clearance", severity="error", description="0.19", items=[dict(uuid="a"), dict(uuid="b")])
    src = dict(violations=[v])
    both = dict(violations=[v, v])
    pads = {u: dict(ref="U1") for u in ("a", "b")}
    assert footprint_matches(src, both, pads) == 1
    pads["b"]["ref"] = "U2"
    assert footprint_matches(src, both, pads) == 0
    row = dict(intrinsic_clean=False, source_pad_errors=1, errors={"clearance": 1})
    assert summarize([row])["intrinsic_clean"] == 0


def test_same_counts_do_not_hide_different_metal():
    u = NS(ref="U1", x=110., y=110., rot=0., side="F", pads=[])
    line = NS(layer="F.Cu", net="N", start=(110., 110.), end=(111., 110.), width=.2)
    b = NS(footprints=[u], tracks=[line], vias=[], zones=[])
    spec = dict(anchor={"ref": "U1"}, slots=[], vias=[], copper=[], nets={"n": "N"},
                tracks=[dict(net="n", layer="F.Cu", a=(0, 0), b=(1, 0), width=.2)])
    applied = dict(unmatched=[], vias_dropped=0, locked=["U1"])
    assert not reproduction(b, b, spec, applied)
    line.layer = "B.Cu"
    assert reproduction(b, b, spec, applied) == ["track geometry"]
    line.layer = "F.Cu"
    line.width = .19
    assert reproduction(b, b, spec, applied) == ["track geometry"]
