# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional through-hole copper may disappear. Plated drills cannot."""
from haslam.review.dc import Snapshot
from test_review_dc import track


def stack(tmp_path, copper="", mode="yes", extra="", keep="yes"):
    f=tmp_path/"board.kicad_pcb"
    f.write_text(f'''(kicad_pcb (version 20260101)
        (layers (0 "F.Cu" signal) (4 "In1.Cu" signal) (6 "In2.Cu" signal) (2 "B.Cu" signal))
        (gr_text "edge" (at 0 0)(layer "F.SilkS"))
        (footprint "H" (at 0 0)(layer "F.Cu")(property "Reference" "J")
          (pad "1" thru_hole circle (at 0 0)(size 2 2)(drill .8)
             (layers "*.Cu" "*.Mask")(net "V")
             (remove_unused_layers {mode})(keep_end_layers {keep}) {extra}))
        {copper})''')
    return Snapshot(f)


def test_annulus_and_drill_have_distinct_keepouts(tmp_path):
    def near(y):
        return track(-2,2,w=.1,y=y,net="G",layer="In1.Cu")
    s=stack(tmp_path,near(.75))
    assert not s.connectivity["possible_shorts"]
    assert set(s.pads["V"][0][2])=={"F.Cu","B.Cu"}
    assert len(s.connectivity["omitted_pad_rings"])==2
    assert len(s._plated["In1.Cu"])==1
    active=stack(tmp_path,near(.75),mode="no")
    assert active.connectivity["possible_shorts"]
    assert "omitted_pad_rings" not in active.connectivity
    hit=stack(tmp_path,near(0.))
    assert hit.connectivity["possible_shorts"][0]["bare_barrel"]
    assert hit.issues["V"] and hit.issues["G"]


def test_saved_zone_override_and_live_same_net_contact(tmp_path):
    forced=stack(tmp_path,extra='(zone_layer_connections "In1.Cu")')
    assert set(forced.pads["V"][0][2])=={"F.Cu","B.Cu","In1.Cu"}
    live=stack(tmp_path,track(0,4,layer="In2.Cu"))
    assert set(live.pads["V"][0][2])=={"F.Cu","B.Cu","In2.Cu"}
    front=stack(tmp_path,track(0,4,layer="F.Cu"),keep="no")
    assert front.pads["V"][0][2]==["F.Cu"]
    unresolved=stack(tmp_path,keep="no")
    assert any("no confirmed copper" in x for x in unresolved.issues["V"])


def test_connected_layer_and_end_still_block_another_net(tmp_path):
    for layer in ("B.Cu","In1.Cu"):
        scene=stack(tmp_path,track(-2,2,w=.1,y=.8,net="G",layer=layer),
                    extra='(zone_layer_connections "In1.Cu")')
        short,=scene.connectivity["possible_shorts"]
        assert short["layer"]==layer and not short.get("bare_barrel")
