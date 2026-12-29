# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check saved-report thermal and numerical support in the explicit portfolio."""
import json
import pytest

from haslam.review import frontier, portfolio
from test_review_r10heat import saved, HEAT, LOADS, TRACKS


def test_thermal_choice_explicit_and_replayed(tmp_path):
    a=saved(tmp_path)
    b=saved(tmp_path,"wide",TRACKS.replace("(width 0.2)","(width 0.5)"))
    path=tmp_path/"requests.json"
    axes=[["heat","board","peak_rise_K"],["heat","U1","contact_rise_K"]]
    spec=dict(boards={"a":a.name,"b":b.name},loads=LOADS,checks={"heat":HEAT},pitch_mm=1.,axes=axes)
    path.write_text(json.dumps(spec))
    result=portfolio.load(path)
    assert not result["ranking"]["unresolved"]
    g,=result["ranking"]["groups"].values()
    controls=dict(spec,baseline="a")
    del controls["axes"]
    path.write_text(json.dumps(controls))
    other=portfolio.load(path)
    for name,row in g.items():
        samples=other["records"][name]["samples"]
        assert row["ranges"]==[sorted(samples["board_rise_K"]),sorted(samples["contact_rise_K/U1"])]
    assert g["a"]["dominated_by"]==["b"]
    assert not g["b"]["dominated_by"]
    with pytest.raises(ValueError,match="peak_rise_K"):
        frontier.compare({},[["heat","bogus","peak_rise_K"]])


def test_replay_respects_ambiguous_fill_and_all_mesh_samples():
    def evaluate(key,h):
        c=key=="a"
        values=dict(loss_W=1. if c else 5.,pitch_mm=h,nodes=16,grid_check={"loss_W":3. if c else 5.})
        values["refinement"]=dict(loss_W=1. if c else 5.,pitch_mm=h/2,nodes=64,grid_check={"loss_W":4. if c else 5.})
        return dict(schema="haslam.review.dc/1",results={"P":values},solver_version="old",assumptions={},
                    board_sha256=key,design_sha256="same",preserved_sha256="p",loads_sha256="loads",zone_layers=[],
                    connectivity=dict(terminal_groups={},possible_shorts=[],split_nets=[],refill_required=False,
                                      conditional_nets=[],fill_precision=[{"net":"P"}] if c else []))
    result=portfolio.replay(["a","b"],evaluate,[["results","P","loss_W"]])
    group,=result["ranking"]["groups"].values()
    assert group["a"]["ranges"]==[[1.,4.]]
    assert group["a"]["fill_precision"]
    assert group["b"]["dominated_by"]==[]
