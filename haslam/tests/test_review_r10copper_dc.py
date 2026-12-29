# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Structural equality on an unexcited one-port is conditional on the DC drive."""
from collections import defaultdict

import numpy as np
import pytest
from scipy import sparse
from scipy.sparse.csgraph import connected_components

from haslam.physics import copper_sheet as sheet
from haslam.review import checks
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track


def _network(n,edges):
    i,j = np.asarray(edges).T
    current = np.arange(len(i))
    b = sparse.coo_matrix((np.r_[np.ones(len(i)),-np.ones(len(i))],
                           (np.r_[current,current],np.r_[i,j])),shape=(len(i),n)).tocsr()
    return (b.T @ sparse.diags(np.linspace(.5,2.,len(i))) @ b).tocsr()


def test_one_port_partition_matches_independent_vertex_deletion():
    # Includes mixed passive meshes, nested branches, cycles, multiple loads
    # and active contacts. No individual voltage tolerance determines a cut.
    rng = np.random.default_rng(723)
    for n in range(5,21):
        for _ in range(9):
            labels = rng.permutation(n)
            edges = [(labels[i],labels[rng.integers(i)]) for i in range(1,n)]
            for i in range(rng.integers(0,n)):
                edges.append(tuple(rng.choice(n,2,replace=False)))
            g = _network(n,edges)
            k = int(rng.integers(3,n+1))
            driven = {0,1,2} if k>3 and rng.integers(2) else {0,1}
            actual = sheet._one_ports(g,k,driven)
            expected = defaultdict(set)
            for cut in range(k):
                rest = np.flatnonzero(np.arange(n)!=cut)
                count,cc = connected_components(g[rest][:,rest],directed=False)
                for i in range(count):
                    nodes = set(rest[cc==i])
                    if nodes.isdisjoint(driven):
                        for j in nodes:
                            expected[j].add(cut)
            if not expected:
                assert actual is None
                continue
            assert set(np.flatnonzero(actual>=0))==set(expected)
            amps = np.zeros(n)
            amps[list(driven)] = 1.
            amps[0] = 1.-len(driven)
            v = np.r_[0.,np.linalg.solve(g.toarray()[1:,1:],amps[1:])]
            for j,possible in expected.items():
                assert actual[j] in possible
                assert actual[actual[j]]==-1
                assert v[j]==pytest.approx(v[actual[j]],abs=1.e-11)


def test_no_transfer_to_disconnected_component_and_no_false_free_boundary():
    g = _network(6,[(0,3),(3,1),(3,2),(4,5)])
    # Junction 3 is a free mesh vertex. It cannot serve as a pad witness.
    assert sheet._one_ports(g,3,{0,1}) is None
    assert sheet._one_ports(g,4,{0,1}).tolist()==[-1,-1,3,-1,-1,-1]


def _tee(tmp_path,*,second=False,via=False,alias=False):
    def plated(name,x):
        return f"""(footprint "Terminal" (layer "F.Cu") (at {x} 0)
            (property "Reference" "{name}") (pad "1" thru_hole circle (at 0 0)
            (size 1 1)(drill .3)(layers "*.Cu" "*.Mask")(net "V")))"""
    top = pad("A",0)+pad("B",11)+track(0,11,.45)
    trunk = ('(via (at 4 0)(size .8)(drill .35)(layers "F.Cu" "B.Cu")(net "V"))'
             if via else plated("P",4))
    extra = plated("Q",7) if second else ""
    rear = pad("C",9,layer="B.Cu")+track(4,9,.35,layer="B.Cu")
    if alias:
        rear += pad("D",9,layer="B.Cu")
    return Snapshot(pcb(tmp_path,top+trunk+rear+extra))


parametrize = pytest.mark.parametrize


@parametrize("pitch",[.5,.25,.125])
def test_idle_branch_voltage_and_heat_are_distinct(tmp_path,pitch):
    s = _tee(tmp_path)
    load = {"A.1":1.,"B.1":-1.}
    row = s.solve("V",load,pitch=pitch,field=True,film={"F.Cu":10.,"B.Cu":10.})
    assert row["dc_one_ports"]==[dict(unloaded_pads=["C.1"],boundary_pads=["P.1"],via_landings_mm=[])]
    sense = dict(net="V",positive="P.1",negative="C.1")
    assert checks.offset(row,sense)==0 and "ideal_pad_groups" not in row
    assert row["sheet_loss_W"]["B.Cu"]==0
    assert not np.any(row["field"]["B.Cu"]["J_A_mm2"])
    assert min(row["field"]["B.Cu"]["rise_K"])>0.
    assert row["rejected_W"]==pytest.approx(row["loss_W"])
    response = s.solve("V",load,pitch=pitch,_closed=True)
    assert response["pad_V"]["P.1"]==response["pad_V"]["C.1"]
    assert response["sheet_power"]["B.Cu"]==0.
    # Reversing the sense excitation must drive the formerly unloaded sheet.
    reverse = s.solve("V",{"P.1":1.,"C.1":-1.},pitch=pitch,_closed=True)
    assert reverse["sheet_power"]["B.Cu"]>0.
    assert reverse["pad_V"]["A.1"]==reverse["pad_V"]["B.1"]


def test_second_connection_or_any_explicit_drive_breaks_the_witness(tmp_path):
    s = _tee(tmp_path,second=True)
    row = s.solve("V",{"A.1":1.,"B.1":-1.},pitch=.25)
    assert row["pad_V"]["P.1"]!=row["pad_V"]["C.1"]
    assert row["sheet_loss_W"]["B.Cu"]>0
    s = _tee(tmp_path)
    for i in (1.e-8,-1.e-8):
        driven = s.solve("V",{"A.1":1.-i,"B.1":-1.,"C.1":i},pitch=.25)
        assert (driven["pad_V"]["C.1"]-driven["pad_V"]["P.1"])*i>0
        assert driven["sheet_loss_W"]["B.Cu"]>0


def test_through_barrel_is_finite_and_thermal_path_is_retained(tmp_path):
    s = _tee(tmp_path,via=True)
    idle = s.solve("V",{"A.1":1.,"B.1":-1.},pitch=.25)
    assert idle["vias"][0][3:]==(0.,0.)
    assert idle["dc_one_ports"][0]["via_landings_mm"]==[(4.,0.,"F.Cu")]
    active = s.solve("V",{"A.1":1.,"C.1":-1.},pitch=.25)
    assert abs(active["vias"][0][3])==pytest.approx(1.)
    assert active["vias"][0][4]>0


def test_ac_is_not_treated_as_an_unexcited_dc_branch(tmp_path,monkeypatch):
    s = _tee(tmp_path)
    sheet._solve.cache_clear()
    monkeypatch.setattr(sheet,"_one_ports",lambda *a:pytest.fail("DC witness requested for AC"))
    result = sheet.evaluate("V",s.board.tracks,[],s.pads["V"],{},{"A.1":1.,"B.1":-1.},
                            s.thickness,s.board.stackup.thickness,dict.fromkeys(s.z,0.),
                            hz=1.e6,pitch=.5,z=s.z,electrical_only=True,loss_map="closed")
    assert result["power"]>0 and "dc_one_ports" not in result


def test_ideal_alias_is_distinct_from_unloaded_boundary(tmp_path):
    s = _tee(tmp_path,alias=True)
    load = {"A.1":1.,"B.1":-1.}
    row = s.solve("V",load,pitch=.25)
    assert row["ideal_pad_groups"]==[["C.1","D.1"]]
    witness = row["dc_one_ports"][0]
    assert witness["unloaded_pads"]==["C.1","D.1"]
    assert witness["boundary_pads"]==["P.1"]
    driven = s.solve("V",{"A.1":1.,"D.1":-1.},pitch=.25)
    assert driven["pad_V"]["P.1"]!=driven["pad_V"]["C.1"]==driven["pad_V"]["D.1"]


def test_stored_zero_edges_still_witness_an_alternate_route():
    # A right triangle or opposing cotangents can yield an exact zero
    # without removing the structural edge of a P1 element.
    g = _network(4,[(0,2),(1,2),(2,3),(0,3)])
    g[0,3] = g[3,0] = 0.
    assert sheet._one_ports(g,4,{0,1}) is None


def test_witness_does_not_mask_a_failed_numeric_solve(tmp_path,monkeypatch):
    from haslam.physics import incremental
    s = _tee(tmp_path)
    sheet._solve.cache_clear()
    real = incremental.solve
    def corrupted(g,b):
        result = real(g,b).copy()
        result[2] += .1  # C is passive and would otherwise be restored to P.
        return result
    monkeypatch.setattr(incremental,"solve",corrupted)
    result = s.solve("V",{"A.1":1.,"B.1":-1.},pitch=.25)
    assert "ill-conditioned" in result["error"]
