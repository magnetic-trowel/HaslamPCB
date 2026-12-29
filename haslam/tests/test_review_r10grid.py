# SPDX-License-Identifier: GPL-3.0-or-later
"""Do not pass an unchanged mesh or a failed algebraic check as refinement."""
import numpy as np
import pytest
import shapely as sh

from haslam import materials
from haslam.physics import copper_sheet as sheet
from haslam.review import heat, heat_mesh
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from test_review_r10heat import saved, HEAT, LOADS


def test_rectangular_plane_reserve_and_origin_preserve_exact_solution():
    # Left and right edges are equipotentials. The exact sheet solution
    # has constant J, even after shifting an internal subdivision.
    L,W,t = 80.,55.,.035
    plane = sh.box(-40.,-27.5,40.,27.5)
    pads = [("J.1",sh.box(-41.,-27.5,-40.,27.5),["F.Cu"]),
            ("J.2",sh.box(40.,-27.5,41.,27.5),["F.Cu"])]
    exact = materials.RHO_CU_OHM_MM*L/(W*t)
    def value(pitch,grid):
        v = sheet.evaluate("G",[],[],pads,{"F.Cu":[plane]},{"J.1":1.,"J.2":-1.},{"F.Cu":t},
                           1.6,{"F.Cu":0.},electrical_only=True,pitch=pitch,grid=grid,loss_map="review")
        assert v["power"]==pytest.approx(exact,rel=2e-8,abs=1e-15)
        assert v["drop"]==pytest.approx(exact,rel=2e-8,abs=1e-15)
        return v["nodes"]
    assert value(.5,None)==value(.25,None)
    assert value(.25,"reserve")>value(.5,"reserve")
    assert value(.25,"shifted")>0
    # The reserve still has a limit and must not invent a resolution gain.
    assert np.array_equal(sheet._triangles(plane,.125,False,"reserve"),
                          sheet._triangles(plane,.0625,False,"reserve"))


def test_recover_only_numerical_registration_once(tmp_path,monkeypatch):
    snapshot = Snapshot(saved(tmp_path))
    real = sheet.evaluate
    used = []
    def fail_once(*args,**kwargs):
        used.append(kwargs["grid"])
        if kwargs["grid"]=="reserve":
            raise sheet.ConditioningError("unstable")
        return real(*args,**kwargs)
    monkeypatch.setattr(sheet,"evaluate",fail_once)
    r = inspect(snapshot,{"VIN":LOADS["VIN"]},refine=True,pitch=.5)["results"]["VIN"]
    assert r["mesh_recovery"]["reason"]==r["refinement"]["mesh_recovery"]["reason"]=="unstable"
    assert used==["reserve","shifted"]*2
    assert r["loss_W"]>0
    for failure,count in ((sheet.ConditioningError,2),(sheet.OpenCircuit,1),(sheet.Unsupported,1)):
        used.clear()
        def fail(*args,**kwargs):
            used.append(kwargs["grid"])
            raise failure("blocked")
        monkeypatch.setattr(sheet,"evaluate",fail)
        blocked = snapshot.solve("VIN",LOADS["VIN"],pitch=.5)
        assert len(used)==count and blocked=={"error":"blocked"}


def test_shifted_heat_mesh_still_requires_conservation(tmp_path,monkeypatch):
    s = Snapshot(saved(tmp_path))
    original = heat_mesh.Mesh.solve
    results = inspect(s,LOADS,refine=True,pitch=.5)["results"]
    calls = []
    def once(mesh):
        calls.append(mesh.hash)
        if len(calls)==1:
            raise heat_mesh.ConditioningError("bad registration")
        return original(mesh)
    monkeypatch.setattr(heat_mesh.Mesh,"solve",once)
    r = heat.analyze(s,HEAT,results,{},.5,False)
    assert r["mesh_recovery"]["reason"]=="bad registration"
    assert r["board_W"]==pytest.approx(.15+sum(v["loss_W"] for v in results.values()),rel=1e-8)
    assert r["rejected_W"]==pytest.approx(r["board_W"],rel=1e-6)
    assert len(set(calls))==2
    calls.clear()
    def always(mesh):
        calls.append(mesh.hash)
        raise heat_mesh.ConditioningError("bad registration")
    monkeypatch.setattr(heat_mesh.Mesh,"solve",always)
    assert heat.analyze(s,HEAT,results,{},.5,False)==dict(error="bad registration")
    assert len(calls)==2
