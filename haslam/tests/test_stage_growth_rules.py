# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from haslam.board.model import Track
from haslam.stage import commutation, integrate
from test_stage_integrate import _variant_board


def test_pair_rule_on_pad_without_track_only_restricts_matching_pair(monkeypatch):
    b = _variant_board(False)
    monkeypatch.setattr(integrate, "_custom_reach", lambda board: .6)
    def gap(board, net, other, layer, other_kind):
        return .6 if other == "GND" and other_kind == "pad" else .15
    monkeypatch.setattr(integrate, "pair_gap", gap)
    # Same distance to pads, only GND requires the wider separation.
    b.tracks = [Track(str(x), "SW", "F.Cu", .53, (x, 13.), (x, 14.)) for x in (18.,17.)]
    assert commutation.clear_tracks(b,.2) == 1
    assert [t.width for t in b.tracks] == [.3,.53]
    assert commutation.clear_tracks(b,.2) == 0


def test_wide_neighbor_with_distant_centerline():
    b = _variant_board(False)
    b.tracks = [Track("a","SW","F.Cu",.5,(5.,4.),(10.,4.)),
                Track("b","GND","F.Cu",2.,(5.,5.3),(10.,5.3))]
    assert commutation.clear_tracks(b,.2) == 1
    assert .299 <= b.tracks[0].width <= .3
    assert b.tracks[1].width == 2.


def test_maze_reserves_extra_room_only_for_affected_pairs(monkeypatch):
    import numpy as np
    from haslam.stage.pair_masks import PairMasks
    b = _variant_board(False)
    def gap(board, net, other, layer, kind, other_kind):
        return 1. if {net,other} == {"SW","GND"} else .15
    monkeypatch.setattr("haslam.stage.pair_masks.pair_gap",gap)
    grid = np.zeros((2,360,240),dtype=np.int32)
    holes = np.zeros(grid.shape[1:],dtype=np.int32)
    masks = PairMasks(b,b.nets,grid,holes,.1,.2,.6,.2,{})
    sw,drill = masks.view(grid,holes,"SW")
    assert sw[0,180,130] == drill[180,130] == -1
    assert sw[1,180,130] == 0
    masks.claim("GND",np.array([[50,50,0],[50,51,0]]))
    sw,drill = masks.view(grid,holes,"SW")
    assert sw[0,60,50] == drill[60,50] == -1
    assert sw[1,60,50] == sw[0,64,50] == 0
    assert not masks.view(grid,holes,"VIN")[0].any()
    masks.reset()
    sw,drill = masks.view(grid,holes,"SW")
    assert sw[0,60,50] == drill[60,50] == 0
    assert sw[0,180,130] == -1
    assert not grid.any() and not holes.any()
