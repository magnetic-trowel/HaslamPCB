# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the interaction of pulse-only routes, switch arrays and thermal lands."""
from copy import deepcopy
from types import SimpleNamespace as Record
from unittest.mock import patch

import pytest
import shapely as sh

from haslam.review import branch_vias, commutate as c, distribute as D, refine
from haslam.review.dc import Snapshot
from test_review_r9branch import scene, stage_trial


def test_pulsed_sheet_budget_does_not_create_a_dc_injection(tmp_path):
    s,report,policy = scene(tmp_path)
    base = report["results"]["Z"]
    currents = deepcopy(base["injection_A"])
    r = s.solve("Z",{"C.1":1.,"D.1":-1.},pitch=.5,sections=True)
    old = report["results"]["Z"] = deepcopy(r)
    for layer in old["attribution"].values():
        for item in layer["tracks"]:
            item["exclusive_loss_W"] = 0.
    old["injection_A"] = dict(currents)
    uid = next(t.uuid for t in s.board.tracks if t.net=="Z")
    def costs(q):
        return c._pulse_costs(s,{"legs":[{"net":"Z","ac_W":q}]},{"Z":r},["Z"])
    weight = costs(.003)
    assert 0<weight[uid]<=.003*(1+1e-9)
    assert costs(.009)[uid] == pytest.approx(3*weight[uid])
    assert costs(0.)[uid] == 0.
    assert uid not in refine.grow(s,report,compact=["V"])["alternative"].get("tracks",{})
    wider = refine.grow(s,report,compact=["V"],extra_watts=weight)
    assert wider["alternative"]["tracks"][uid]>.2
    assert not refine.grow(s,report,compact=["V"],fixed=["Z"],extra_watts=weight)["alternative"]
    assert old["injection_A"]==currents


def test_switch_and_via_width_opt_ins_are_independent(tmp_path):
    s,report,policy = scene(tmp_path,parallel=True)
    corner = report["checks"]["switching"]["V"]["corners"]["run"]
    corner["charge_W"] = 1.e-7
    proposals = list(branch_vias.proposed(s,report,policy))
    assert {len(x["request"]["geometry"]["vias"]) for x in proposals}=={2,4}
    joint = [x for x in proposals if x["branch"].get("basis")]
    assert joint and all(x["request"]["tracks"] for x in joint)
    x = joint[-1]
    dest = tmp_path/"joint"
    stage_trial(s,report,x,dest)
    assert len(Snapshot(dest/"board.kicad_pcb").board.vias)==len(s.board.vias)+4
    stale = deepcopy(x)
    widths = stale["request"]["tracks"]
    widths[next(iter(widths))]+=.0001
    with pytest.raises(ValueError,match="unverified switch transition"):
        stage_trial(s,report,stale,tmp_path/"stale")
    policy.pop("branch_widths_sha256")
    options = list(branch_vias.proposed(s,report,policy))
    assert options and all(not item["request"]["tracks"] for item in options)


def test_clipped_sheet_identity_cannot_release_other_metal():
    g = sh.box(0,0,6,6)
    pieces = [sh.box(0,0,2,6),sh.box(4,0,6,6)]
    fake = sh.box(0,0,6,6)
    extra = sh.box(0,0,1,6)
    src = Record(status="saved_unverified",net="P",polygons=[g])
    s = Record(saved=Record(layers=[src]),_clipped_planes=[("P",g,pieces),("P",fake,[extra])])
    assert D.movable_ids(s,{"P"})=={id(g),*map(id,pieces)}
    assert D.movable_ids(s,{"Q"})==set()
    src.status = "missing"
    assert not D.movable_ids(s,{"P"})


def test_thermal_clearance_is_one_experiment_on_the_actual_layer(tmp_path):
    s,_,_ = scene(tmp_path)
    pad = next(fp for fp in s.board.footprints if fp.ref=="A").pads[0]
    row = dict(pin="A.1",pad=pad.uuid,layer="F.Cu",gap_mm=.4,declared_width_mm=.3,
               zone="unit",count=1)
    state = dict(rows=[row],minimum_spokes=None)
    zone = Record(uuid="unit",min_thickness=.2)
    with patch.object(s.board,"zones",[zone]),patch("haslam.review.spokes.observe",return_value=state):
        regions = c._relief_regions(s)
        assert list(regions)==["F.Cu"]
        name,shape = regions["F.Cu"][0]
        assert name=="A.1" and shape.covers(sh.Point(pad.x,pad.y))
        row["count"] = 2
        assert not c._relief_regions(s)
        state["minimum_spokes"] = 2
        assert c._relief_regions(s)
        row["count"] = None
        assert not c._relief_regions(s)
