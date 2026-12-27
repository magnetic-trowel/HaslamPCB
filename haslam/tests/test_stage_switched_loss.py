# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import json

import pytest

from haslam.optimization import CoverageError
from haslam.stage import assurance,dispatch,host_models,selection,switched_loss


def test_signed_phases_preserve_cancellation_and_capacitor_rms():
    samples=[(.5,{"a":1., "b":-2., "c":1.}), (.5,{"a":1., "b":0., "c":-1.})]
    nets=dict.fromkeys("abc","ref")
    # Path shared by a and c. Its current doubles and then cancels.
    losses,mean,rms=switched_loss.integrate(samples,nets,lambda n,i,a:(i["a"]+i["c"])**2+1.)
    assert losses=={"ref":3.}
    assert mean["c"]==0 and rms["c"]==1
    for bad in [[samples[0]],[(1.,dict(a=1.,b=-.5))],[(1.,dict(a=1.,d=-1.))]]:
        with pytest.raises(CoverageError):
            switched_loss.integrate(bad,nets,lambda *_:1.)


def test_cycle_energy_and_ground_have_distinct_turns():
    axes={"converter.cycle_copper_W","converter.return_W","loss.copper","loop_nH"}
    groups=selection.projections(axes)
    assert groups["balanced"]==("converter.cycle_copper_W","loop_nH")
    assert "converter.return_W" in groups["return"]
    assert "loss.copper" in groups["layout"]


def test_hottest_return_orders_a_trial_without_a_current_deck():
    from haslam.stage.production import return_priority
    report={"cells":[dict(used=True,nets=dict(gnd="ref"))]}
    width=dict(nets={"ref":dict(hot_rise_c=4.),"rail":dict(hot_rise_c=2.)})
    assert return_priority(report,width)
    assert not return_priority(report,dict(width,unresolved_inputs=["L1.1"]))
    assert not return_priority(report,dict(width,plan_error="missing"))
    width["nets"]["rail"]["hot_rise_c"]=5.
    assert not return_priority(report,width)


def test_refinement_receipts_cannot_be_reused_across_pitches(tmp_path,monkeypatch):
    from haslam.board import kicad_file
    folder=tmp_path/"a"
    folder.mkdir()
    board=folder/"out.kicad_pcb"
    board.write_text("signature")
    (tmp_path/"power-model.json").write_text(json.dumps(dict(switched_copper=dict(cell="test"))))
    monkeypatch.setattr(kicad_file,"load",lambda *_:None)
    monkeypatch.setattr(host_models,"inventory",lambda *_:[])
    calls=[]
    def mock(board,fills,deck,*,pitch):
        calls.append(pitch)
        obs=dict(cell="test",operating={},pitch_mm=pitch,power_W={"g":pitch},ground="g")
        proof=dict(complete=True,operators=dict(switched_copper=dict(
            status="ran",evidence=dict(observations=[obs]))))
        return {"converter.cycle_copper_W":pitch,"converter.return_W":pitch},proof
    monkeypatch.setattr(host_models,"solve",mock)
    for pitch in (.32,.24,.32,.24):
        axes=host_models.measure(tmp_path,board,{},pitch=pitch)
    assert calls==[.32,.24]
    result=dict(coverage={"a":{str(p):dict(complete=True) for p in calls}},representative="a")
    rows=[dict(tag="a",axes=axes,output=dispatch.digest(board))]
    receipt=assurance.record(tmp_path,rows,result)
    assert set(receipt["members"]["a"]["cycle_meshes"])=={"0.32","0.24"}
    (folder/"coupled-0.32.json").write_bytes((folder/"coupled.json").read_bytes())
    with pytest.raises(ValueError,match="refinement"):
        assurance.record(tmp_path,rows,result)
