# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent timing and presentation checks on small saved samples."""
import pytest

import driver8_precision as audit
from fixtures8 import save


def test_nearest_rank_includes_an_actual_tail_observation():
    assert audit.stats([]) is None
    stats=audit.stats([200,*range(1,20)])
    assert stats==dict(n=20,mean=19.5,median=10.5,p90=18,p95=19,p99=200,max=200)


def test_pooled_samples_count_duplicate_sources_and_reused_keys(tmp_path):
    def record(board,seconds):
        return dict(shown=False,sense=False,reissued=0,trials=0,differences=[],display={},realized={},
                    input_sha256=f"{board}-{seconds}",dc_sha256=board,shown_sha256=None,status="blocked",
                    timing=[dict(task="request",wall_s=seconds)],source_sha256=board,
                    grids=dict(denser=1),visible_B=10)
    a,b = tmp_path/"a.json",tmp_path/"b.json"
    save(a,dict(records=dict(x=record("A",2.),y=record("B",4.))))
    save(b,dict(records=dict(x=record("A",9.))))
    total = audit.pooled({"first":a,"second":b})
    assert total["summary"]["wall_s"]["all"]["mean"]==5.
    assert total["unique_sources"]==2
    assert total["unique_bundles"]==3
    assert total["distinct"]["wall_s"]["all"]["mean"]==3.
    assert total["repeated"]==[["first/x","second/x"]]
    assert total["total_visible_B"]==30
    assert total["grids"]=={"denser":3}


def test_repeated_mesh_is_counted_even_if_requested_pitch_halves():
    fine = dict(sample_count=20,mesh_sha256="a",pitch_mm=.125,same_mesh=True,denser=False)
    item = dict(sample_count=20,mesh_sha256="a",pitch_mm=.25,refinement=fine)
    request = dict(results=dict(v=item,g=dict(error="unavailable")))
    assert audit.grids(request)=={"no_pair":1,"repeated":1}
    fine["denser"]=True
    with pytest.raises(ValueError,match="mesh evidence"):
        audit.grids(request)


def test_an_early_block_has_no_zero_cost_host():
    row=dict(sense=False,reissued=0,trials=0,differences=[],display={},realized={})
    times=[dict(task="request",wall_s=3.),dict(task="next",wall_s=1.)]
    data=audit.aggregate([dict(row,shown=False,timing=times),
                          dict(row,shown=True,timing=times+[dict(task="host",wall_s=5.)])])
    assert data["wall_s"]["all"]["mean"]==6.5
    assert data["wall_s"]["editor_free"]["mean"]==4.
    assert data["wall_s"]["host"]["n"]==1
    assert data["wall_s"]["complete"]["mean"]==9.


def test_realized_separates_the_pre_refill_estimate_and_grid_movement(tmp_path):
    def record(lo,hi):
        return dict(samples={"loss_W/V":[lo,hi],"probe_W":[lo,hi],
                             "drop_V/V":[lo,hi],"max_drop_V":[lo,hi]})
    (tmp_path/"trials").mkdir()
    save(tmp_path/"trials"/"comparison.json",
         dict(records={"input":record(.75,.8),"trial-01":record(.25,.5)},
              frontier=["trial-01"],recommended="trial-01",unresolved={},baseline="input"))
    card=dict(trial=dict(estimated_total_uW=300_000,estimated_delta_W={"V":-.45}),total_uW=750_000)
    review=audit.realized(tmp_path,card,{})
    assert review["net_forecasts"]=={"lower_to_lower":1}
    item=review["estimates"]["estimated_total_uW"]
    assert item["relative_error"]==pytest.approx(.4)
    assert item["before_fine"]==pytest.approx(.2)
    assert item["grid_change"]==pytest.approx(.5)


def test_coarse_and_fine_labels_are_independently_checked():
    fine=dict(pitch_mm=.25,drop_V=.02,loss_W=.02)
    r=dict(drop_V=.01,loss_W=.01,worst_sink="J2",injection_A={"A":1,"B":-1},
           refinement=fine,vias=[])
    wire=dict(uuid="t",length_mm=1.,exclusive_loss_W=.01,signed_A_range=[-1.,-1.])
    g=dict(tracks=[wire],shared_or_pour_W=0.)
    request=dict(results={"V":r},guide=dict(nets={"V":g}),assist=dict(variants=[{}]))
    rail=dict(net="V",sink="J2",A=1.,uW=10000.,mV=10.,path_mohm=10.,via_uW=0.,shared_uW=0.)
    card=dict(rail_count=1,largest_rail=rail,sample="coarse",total_uW=10000.,trial={},
              fine=dict(probe_uW=20000.,pitch_mm=.25,worst_mV=20.),
              largest_exclusive_stroke=dict(net="V",uuid="t",length_mm=1.,
                                            exclusive_uW=10000.,signed_A=[-1.,-1.]))
    assert not any(audit.precision(request,card).values())
    card["fine"]["probe_uW"]=card["total_uW"]
    with pytest.raises(ValueError,match="fine_uW"):
        audit.precision(request,card)
