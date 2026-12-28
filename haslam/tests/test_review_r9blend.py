# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent alternatives, terminal flares, and cost of a standalone review."""
from copy import deepcopy

import pytest
import shapely as sh

from haslam.review import branch_width, cli_threads, commutate as C
from test_review_dc import pad
from test_review_r9branch import scene, stage_trial


def test_flare_with_width_is_bounded_by_original_envelope(tmp_path):
    s,r,p = scene(tmp_path,pad("X",1.1,.85,net="K"))
    width = next(branch_width.propose(s,r,p))
    view,growth = C._reserve_branch(s,width)
    branch = dict(kind="branch-width",branch=width["branch"],nets=["V"],
                  exposed_planes=[],edit=width["request"])
    hull = sh.union_all([g for n,g,_ in s._shapes["F.Cu"] if n=="V"]).convex_hull
    assert C._flare(view,dict(branch,kind="branch-vias"),{("V","F.Cu"):hull}) is None
    _,trial,area = C._flare(view,branch,{("V","F.Cu"):hull})
    assert growth>0 and area>0 and trial["kind"]=="branch-flare"
    assert "geometry" not in branch["edit"]
    trial["request"] = trial.pop("edit")
    stage_trial(s,r,trial,tmp_path/"allowed")
    for change in ("overreach","new via","unapproved"):
        bad = deepcopy(trial)
        geometry = bad["request"]["geometry"]
        if change=="overreach":
            geometry["pours"][0]["ring"] = [[1.,-.5],[1.,-1.5],[5.,-1.5],[5.,-.5]]
        elif change=="new via":
            geometry["vias"] = [{"net":"V"}]
        else:
            bad["kind"] = "branch-paired"
        with pytest.raises(ValueError):
            stage_trial(s,r,bad,tmp_path/change)


def test_reclaim_editor_space_without_expanding_permissions(tmp_path):
    s,r,p = scene(tmp_path)
    parent = dict(kind="pulse-held",nets=[],edit={})
    proposal = {"geometry":{"tracks":[
        dict(net=n,layer="F.Cu",start=[0.,y],end=[10.,y],width=1.5)
        for n,y in [("Z",3.),("V",0.)]],
        "vias":[dict(net="Z",at=[1.,3.])]}}
    assert not C._combine(s,parent,proposal,[])
    view,trial = C._combine(s,parent,proposal,["Z"])
    assert trial["corridors_from_edit"]["nets"]==["Z"]
    assert "vias" not in trial["edit"]["geometry"]
    assert not parent["edit"] and view is not s
    assert "Z" not in s.fills or not s.fills["Z"]
    assert all(g["net"]=="Z" for g in trial["edit"]["geometry"]["pours"])
    assert view.solve("Z",r["results"]["Z"]["injection_A"],pitch=.5)["loss_W"] < r["results"]["Z"]["loss_W"]
    trial["request"] = trial.pop("edit")
    stage_trial(s,r,trial,tmp_path/"combined")


def test_cli_threads_preserves_explicit_choices(monkeypatch):
    from os import environ
    monkeypatch.setenv("OPENBLAS_NUM_THREADS","6")
    monkeypatch.delenv("OMP_NUM_THREADS",raising=False)
    for key in ("BLIS_NUM_THREADS","VECLIB_MAXIMUM_THREADS","MKL_NUM_THREADS"):
        monkeypatch.delenv(key,raising=False)
    cli_threads()
    assert environ["OPENBLAS_NUM_THREADS"]=="6" and environ["BLIS_NUM_THREADS"]=="1"
    monkeypatch.setenv("OMP_NUM_THREADS","2")
    monkeypatch.delenv("MKL_NUM_THREADS")
    cli_threads()
    assert environ["MKL_NUM_THREADS"]=="2"
