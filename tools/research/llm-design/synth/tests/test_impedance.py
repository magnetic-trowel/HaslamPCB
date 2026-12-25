# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled-impedance pairs: a net class from the stackup on four layers, a finding and no width on two."""
import json

import pytest

from haslamsynth import Design, PinDef
from haslamsynth.emit.project import NetClasses
from haslamsynth.impedance import Pairs
from haslamsynth.lib import IC

PG = pytest.importorskip("haslam.physics.pair_geometry")
PART = dict(footprint="Package_SO:SOIC-4_4.55x2.6mm_P1.27mm", pins=[PinDef(i, f"P{i}") for i in range(1, 5)])


def design(layers=4, names=("USB_DP", "USB_DM"), board=None, **net):
    d = Design("pair", title="pair", brief="a pair between two parts")
    d.net("GND", domain="A", v=0, kind="ground")
    d.net("+5V", domain="A", v=(0, 5.5), kind="power", i_max=0.5)
    d.domain("A", ref="GND", kind="selv", description="bus")
    b = d.block("io", title="io")
    j1, j2 = b.add(IC("PHY", **PART)), b.add(IC("PORT", **PART))
    d.nets["GND"].connect(j1[4], j2[4])
    d.nets["+5V"].connect(j1[1], j2[1])
    for i, n in enumerate(names):
        d.net(n, domain="A", v=(0, 3.6), **net).connect(j1[2 + i], j2[2 + i])
    d.board("main", width_mm=40, height_mm=30, layers=layers, min_track_mm=0.127, min_clearance_mm=0.15, **(board or {}))
    return d


def classes(d, hand=None, fplibs=None):
    pairs = Pairs(d, hand, fplibs)
    nc = NetClasses(d, pairs=pairs).build()
    out = []
    pairs.findings(nc, lambda *a: out.append(a))
    pro = nc.project_json({})
    return {c["name"]: c for c in pro["net_settings"]["classes"]}, nc, out


def test_four_layer_usb_pair_gets_a_class_from_the_stackup():
    got, nc, notes = classes(design())
    c = got[nc.assign["USB_DP"]]
    assert nc.assign["USB_DP"] == nc.assign["USB_DM"] == "A_DIFF90R" and nc.assign["+5V"] != "A_DIFF90R"
    assert c["diff_pair_gap"] == c["clearance"] == 0.15 and c["track_width"] == c["diff_pair_width"]
    assert 0.23 < c["diff_pair_width"] < 0.26                 # 7628 prepreg, 0.2104 mm
    assert [n[:2] for n in notes] == [("layout.impedance", "info")] and "In1.Cu" in notes[0][2]


def test_the_stackup_of_board_json_and_the_copper_weight_change_the_width():
    base = classes(design())[0]["A_DIFF90R"]["track_width"]
    thin = [dict(type="prepreg", thickness_mm=0.0994, er=4.1, material="3313"), dict(type="core", thickness_mm=1.265, er=4.6, material="FR4"),
            dict(type="prepreg", thickness_mm=0.0994, er=4.1, material="3313")]
    assert classes(design(), {"stackup": {"dielectrics": thin}})[0]["A_DIFF90R"]["track_width"] < 0.7 * base
    assert classes(design(board=dict(copper_oz=2.0)))[0]["A_DIFF90R"]["track_width"] < base


def test_two_layers_get_a_finding_and_no_width():
    got, nc, notes = classes(design(2))
    assert not [c for c in got.values() if "diff_pair_width" in c] and not [c for c in got if "DIFF" in c]
    assert [n[:2] for n in notes] == [("layout.impedance_unmet", "warning")]
    assert "no reference plane" in notes[0][2] and "mm of track" in notes[0][2]


def test_a_stated_width_or_class_is_kept_and_judged():
    got, nc, notes = classes(design(width_mm=0.6))
    assert got[nc.assign["USB_DP"]]["track_width"] == 0.6 and "diff_pair_width" not in got[nc.assign["USB_DP"]]
    assert notes[0][:2] == ("layout.impedance", "warning")
    got, nc, notes = classes(design(netclass="FAST"))
    assert nc.assign["USB_DP"] == "FAST" and "diff_pair_width" not in got["FAST"]


def test_a_class_named_for_an_impedance_overrides_the_interface_target():
    d = design(netclass="USB_85R")
    assert Pairs(d).targets[d.nets["USB_DP"]][2][0] == 85


def test_slow_pairs_and_plain_nets_have_no_target():
    assert not Pairs(design(names=("LED_P", "LED_N"))).targets
    assert not Pairs(design(names=("USB_DP", "USB_ID"))).targets
    d = design(names=("ETH_MDI0_P", "ETH_MDI0_N"))
    assert classes(d)[1].assign["ETH_MDI0_P"] == "A_DIFF100R"
    json.dumps(classes(d)[0])


class Libs:
    """A footprint library of one part: four pads in a row, `pitch` apart."""

    def __init__(self, tmp, pitch):
        self.file = tmp / f"p{pitch}.kicad_mod"          # (the reader caches by path)
        pads = "".join(f'(pad "{i}" smd rect (at {i * pitch} 0) (size {0.6 * pitch} 1.2) (layers "F.Cu"))' for i in range(1, 5))
        self.file.write_text(f'(footprint "p" {pads})')

    def has(self, name):
        return True

    def path(self, name):
        return self.file


def zone(layer, net="GND", **k):
    return dict(net=net, layer=layer, name=net + layer, **k)


def test_no_class_when_the_width_cannot_leave_the_pads(tmp_path):
    far = dict(zones=[zone("In2.Cu")])                         # the only plane is a core away: about 0.5 mm wide
    got, nc, notes = classes(design(board=far), fplibs=Libs(tmp_path, 0.5))
    assert not [c for c in got if "DIFF" in c]
    assert notes[0][0] == "layout.impedance_unmet" and "PHY" not in notes[0][2] and "pad" in notes[0][2]
    assert "A_DIFF90R" in classes(design(board=far), fplibs=Libs(tmp_path, 1.27))[0]
    assert "A_DIFF90R" in classes(design(), fplibs=Libs(tmp_path, 0.5))[0]


def test_a_plane_on_part_of_the_layer_is_no_reference():
    for zones in ([zone("In1.Cu", rect=[0, 0, 10, 10])], [zone("In1.Cu"), zone("In1.Cu", "+5V", rect=[0, 0, 10, 10])]):
        got, nc, notes = classes(design(board=dict(zones=zones)))
        assert not [c for c in got if "DIFF" in c] and "In1.Cu" in notes[0][2], zones
    assert "A_DIFF90R" in classes(design(board=dict(zones=[zone("In1.Cu")])))[0]
    assert "A_DIFF90R" not in classes(design(), dict(zones=[zone("In1.Cu", rect=[0, 0, 10, 10])]))[0]            # board.json's
    hole = dict(rect=[0, 0, 5, 5], layers=["In1.Cu"], no=["pours"])
    assert "A_DIFF90R" not in classes(design(board=dict(zones=[zone("In1.Cu")], keepouts=[hole])))[0]


def test_the_gap_widens_where_the_class_clearance_is_too_close():
    got, nc, notes = classes(design(6, names=("ETH_MDI0_P", "ETH_MDI0_N")))
    c = got["A_DIFF100R"]
    assert c["diff_pair_gap"] > c["clearance"] == 0.15 and c["track_width"] >= 0.127
