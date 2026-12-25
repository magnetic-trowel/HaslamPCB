# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The return-path critic against planted plane faults and their benign twins (plane_mutants) on a synthetic board."""
from types import SimpleNamespace as NS

from plane_mutants import Bench, summary
from shapely.geometry import box

from haslam.board.model import Stackup, Track, Via

CU = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
PLANE = box(0, 0, 60, 60)
SIG = {"role": "signal", "edge": {"t_r_ns": 0.3, "assumed": False, "source": "test"}}
SLOWER = {"role": "signal", "edge": dict(SIG["edge"], t_r_ns=1.2)}
BRIEF = {"nets": {"GND": {"role": "ground"}, "VCC": {"role": "rail"}, "S1": SLOWER, "S2": SIG, "S3": SIG}}


def bench(in2="GND"):
    def tr(net, layer, a, b, uid):
        return Track(uuid=uid, net=net, layer=layer, width=0.2, start=a, end=b)

    def via(net, x, y, uid):
        return Via(uuid=uid, net=net, x=x, y=y, size=0.6, drill=0.3, layers=CU)
    tracks = [tr("S1", "F.Cu", (5, 12), (30, 12), "a"), tr("S1", "B.Cu", (30, 12), (55, 12), "b"),
              tr("S2", "F.Cu", (5, 30), (55, 30), "c"), tr("S3", "B.Cu", (5, 48), (55, 48), "d")]
    vias = [via("S1", 30, 12, "v"), via("GND", 30.8, 12.6, "g")]
    st = Stackup(copper=CU, cu_thickness=[0.035] * 4, gaps=[0.2, 1.0, 0.2], er=[4.3] * 3)
    b = NS(stackup=st, copper={}, tracks=tracks, vias=vias, footprints=[], zones=[], path="")
    fills = {"GND": {"In1.Cu": [PLANE]}}
    fills.setdefault(in2, {})["In2.Cu"] = [PLANE]
    return Bench(b, BRIEF, fills)


def test_planted_faults_are_found_and_twins_stay_silent():
    s = summary(bench().run())
    assert set(s["mutants"]) == {"slot", "antipad_row", "foreign", "del_return"}
    assert all(found == scored > 0 for found, scored, _ in s["mutants"].values()), s
    assert set(s["twins"]) == {"webbed_row", "split_track", "far_slot", "add_via"}
    assert all(alarms == 0 for alarms, _ in s["twins"].values()), s
