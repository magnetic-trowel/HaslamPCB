# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cross-check accelerated fields and bounded switch edits including replay."""
from copy import deepcopy
import json

import numpy as np
import pytest

from haslam.review import actions, assist, electric, switching
from haslam.review.dc import Snapshot
from haslam.review.stage import stage
from haslam.physics import copper_sheet
from test_review_dc import pad
from test_review_r8assist import command
from test_review_r8reinforce import wire
from test_review_r9switching import specimen, stimulus


def test_directional_spread_tracks_current_and_contact_rotation():
    from haslam.review.commutate import _fan
    from shapely import Point
    from shapely.affinity import rotate
    p,q = Point(0,0).buffer(.35), Point(15,0).buffer(.5)
    a = _fan(p,q,1.,1)
    b = _fan(p,q,1.,-1)
    assert a.centroid.y>0>b.centroid.y
    assert a.area == pytest.approx(b.area)
    assert a.symmetric_difference(_fan(q,p,1.,-1)).area < 1.e-9
    assert _fan(p,q,.5,1).area < a.area
    assert _fan(p,p,1.,1) is None and _fan(p,q,0.,1) is None
    turn = lambda g: rotate(g,22.5,origin=(0,0))
    assert turn(a).symmetric_difference(_fan(turn(p),turn(q),1.,1)).area < 1.e-9


def test_dc_pulse_and_current_density_reuse_a_mesh(tmp_path):
    path,loads = specimen(tmp_path)
    snap = Snapshot(path)
    net = "P"
    coarse = snap.solve(net,loads[net],pitch=.35)
    assembly = copper_sheet._mesh.cache_info()
    regions = snap.solve(net,loads[net],pitch=.35,sections=True)
    unit = snap.solve(net,{"Pa.1":1.,"Pb.1":-1.},pitch=.35,_closed=True,_projection=True)
    assert "projection" in unit
    assert coarse["loss_W"] == pytest.approx(regions["loss_W"])
    assert unit["power"]*.62**2 == pytest.approx(coarse["loss_W"])
    assert copper_sheet._mesh.cache_info().misses == assembly.misses
    # A changed mesh still recomputes the field.
    assert "error" not in snap.solve(net,loads[net],pitch=.175)
    assert copper_sheet._mesh.cache_info().misses > assembly.misses


def test_tabulation_matches_every_image_including_wide_near_panels():
    rng = np.random.default_rng(1472)
    r2 = np.r_[0., np.exp(rng.uniform(-8, 11, 4400))]
    var = np.exp(rng.uniform(-9, 4, len(r2)))
    for za,zb in [(0.,0.),(.08,.08),(.3,1.6),(0.,1.6)]:
        depth,er = 1.6,4.2
        _,images = electric._images(za,zb,depth,er)
        # Independently reflect in both surfaces until the series term
        # is negligible. Do not collect repeated image distances.
        out = np.zeros_like(var)
        for z,sign in [(zb,1),(zb,-1)]:
            weight = 1.
            while weight>1e-5:
                if sign>0 or weight<1.:
                    out += weight*electric._kernel(r2,np.full_like(r2,z-za),var)
                z = (2*depth if sign>0 else 0.)-z
                sign *= -1
                weight *= (er-1)/(er+1)
        fast = electric._field(r2,var,images)
        assert fast == pytest.approx(out,rel=2e-6)


def test_reciprocity_and_common_mode_charging():
    p = np.array([[0.,0.,0.,1.,1.], [2.,0.,0.,1.,2.],
                  [2.,0.,.35,1.,-1.], [0.,0.,.35,1.,0.]])
    c, q, _, _ = electric._maxwell(p,.35,4.)
    full = []
    for j in range(4):
        copy = p.copy()
        copy[:,4] = np.arange(4)==j
        full.append(electric._maxwell(copy,.35,4.)[1][:,0])
    m = np.array(full)
    assert m == pytest.approx(m.T)
    assert c == pytest.approx([m[0,0],m[:2,:2].sum()])
    assert 0 < -q[2,0] < -q[2,1]
    assert q[2,1]==pytest.approx(m[0,2]+m[1,2])
    assert np.linalg.eigvalsh(m).min()>0


def test_declared_sensitivity_and_branch_guards(tmp_path,capsys):
    path, loads = specimen(tmp_path)
    parts = ""
    for v,y,net in [(5,4.8,"FB"),(6,7.5,"BST")]:
        parts += pad("Z"+str(v),0,y,net=net)+pad("X"+str(v),11,y,net=net)+wire(0,11,v,y=y,net=net)
    path.write_text(path.read_text().rstrip()[:-1]+parts+")")
    checks = stimulus()
    node = checks["switching"]["nodes"]["S"]
    obs = dict(victims=["FB"],followers=["BST"],source="schematic",assumptions=["Equal slew"])
    node.update(observations=obs,explore_width=True)
    def run():
        (tmp_path/"config").write_text(json.dumps(checks))
        (tmp_path/"loads").write_text(json.dumps(loads))
        return command(capsys,[str(path),"--checks",str(tmp_path/"config"),
                               "--loads",str(tmp_path/"loads"),"--pitch",".5","--assist","--refine"])
    r = run()
    message = actions.next_step(r)
    reading = message["switching"]["S"]
    victim = reading["sensitive_inputs"]["FB"]
    assert victim["fixed_uA"]>0 and victim["tracking_uA"]>victim["fixed_uA"]
    assert reading["geometry"]["victim"]=="FB"
    assert message["coupling_coverage"]["magnetic_receiver"] is False
    budget = message["costs_uW"]["before"]
    assert budget["mean_dc"]==message["total_uW"]
    assert budget["layout"]==pytest.approx(budget["mean_dc"]+budget["pulse"]+budget["charge"],rel=2.e-5)
    assert "estimated_saving" in message["costs_uW"]
    branch = next(t for t in r["assist"]["variants"] if "branch" in t)
    assert branch["branch"]["pins"]==["Sa.1","Sb.1"]
    original = path.read_bytes()
    stage(Snapshot(path),r,branch["id"],tmp_path/"branch")
    assert path.read_bytes()==original
    result = deepcopy(r)
    tampered = next(t for t in result["assist"]["variants"] if "branch" in t)
    sizes = tampered["edit"]["tracks"]
    key = next(k for k in sizes if k.startswith("00000003"))
    sizes[key] += .01
    tampered["id"] = assist._identity(result,result["assist"]["policy"],tampered)
    with pytest.raises(ValueError,match="verified switch branch"):
        stage(Snapshot(path),result,tampered["id"],tmp_path/"bad")
    for bad in [dict(victims=["FB","BST"]),dict(victims=["S"]),dict(source=""),dict(unknown=1)]:
        node["observations"] = dict(obs,**bad)
        with pytest.raises(ValueError):
            switching.validate(checks["switching"],["S"],checks["loops"])
    node.update(observations=obs,explore_width=False)
    assert not any("branch" in t for t in run()["assist"]["variants"])
    node["explore_width"]=True
    checks["preserve_nets"]=["S","FB","BST"]
    assert not any("branch" in t for t in run()["assist"]["variants"])
