# SPDX-License-Identifier: GPL-3.0-or-later
"""Guard calibration against stale meshes and sign mistakes."""
import pytest
from screen12 import bounds, envelope, report, summarize


def loop(first,second,**flags):
    original=dict(copper_partial_nH=first,shared_ohm=-2,drive_area_mm2=4)
    original["refinement"]=dict(original,copper_partial_nH=second,**flags)
    return summarize(dict(results={},checks={"loops":{"test":original}}))


def test_interpolation_can_obscure_an_apparent_direction():
    x=loop(2.,1.,kernel_intervals={"copper_partial_nH":[-.01,2.01]})
    assert x["held"]["copper_mutual_H/test"]=="sign unresolved"
    assert x["values"]["shared_ohm/test"]==bounds((2,2))
    with pytest.raises(ValueError,match="kernel"):
        loop(2.,1.,kernel_intervals={"copper_partial_nH":[1.1,2.01]})


def test_refined_support_and_closure():
    assert not loop(2.,1.,unrefined_legs=[["drive","GND"]])["values"]
    assert not loop(2.,1.,same_node_counts=True)["values"]
    assert not loop(2.,1.,denser=False)["values"]
    x=loop(2.,1.,closure_sensitive=True)
    assert not x["values"].get("copper_mutual_H/test")
    assert x["values"]["loop_area_mm2/test"]["fine"]==4


def test_negative_magnitude_reorders_endpoints():
    a,e=envelope([dict(u=-2),dict(u=-1,kernel_intervals=dict(u=[-4,-.5]))],"u",10)
    assert not e and a==dict(low=5.,high=40.,fine=10.)
    assert not loop(-2.,1.)["values"].get("copper_mutual_H/test")


def test_partial_rail_does_not_count_as_completed_loss():
    r=dict(loss_W=.03,drop_V=.01,concentration_W_A2_mm4=.9)
    x=summarize(dict(results={"out":dict(r,refinement=r),"return":{"error":"open"}}))
    assert not x["values"]
    assert x["held"]["rail/return"]=="missing measurement"


def test_partial_electromagnetic_support_preserves_a_separate_dc_check():
    rows=[]
    data={}
    for v in (1,2):
        k=str(v)
        rows.append(dict(job=k,board="c",seed=5,artifact_sha=k,arm="a",strict=True,
                         fv_complete=True,measurements={},
                         fv={"dc_W":{"land":dict(median=v,low=v,high=v)}}))
        data[k]=dict(values={"dc_W":bounds([v,v])})
    assert report(rows,data,"nominal")["complete_comparators"]==0
    compared=report(rows,data,"FV")
    assert compared["complete_comparators"]==2
    assert compared["distinct_per_pair_directions"]["dc_W"]["agreed"]==1
    data["2"]["values"]["dc_W"]=bounds([.1,.1])
    assert report(rows,data,"FV")["distinct_per_pair_directions"]["dc_W"]["reversed"]==1


def test_calibration_cache_identifies_the_full_problem():
    from screen12 import identity, pitch_value
    x=dict(file="a",pitch=.5,loads={"v":.1},checks={"loop":True},entry="e",wheel="w",project={"pro":"q"})
    assert identity(x)==identity(dict(reversed(list(x.items()))))
    for f in x:
        assert identity(x)!=identity(dict(x,**{f:"different"}))
    assert pitch_value("auto")=="auto" and pitch_value("0.50")==.5
    for s in ("0","nan","-3","infinity"):
        with pytest.raises(ValueError):
            pitch_value(s)


def test_warm_only_submitted_digests_without_referee(tmp_path):
    from prime12 import pool_of
    from screen12 import save, sha
    pcb=tmp_path/"blank.kicad_pcb"
    pcb.write_bytes(b"same")
    x=dict(pcb_sha256=sha(pcb),file=str(pcb),data="fixture",board="K")
    p=tmp_path/"frozen.json"
    save(p,dict(events=[x,x]))
    assert len(pool_of([p]))==1
    q=tmp_path/"other.json"
    save(q,dict(events=[dict(x,board="Q")]))
    with pytest.raises(ValueError,match="conflicting"):
        pool_of([p,q])
    pcb.write_bytes(b"changed")
    with pytest.raises(ValueError,match="changed route"):
        pool_of([p])
