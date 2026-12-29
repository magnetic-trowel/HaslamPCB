# SPDX-License-Identifier: GPL-3.0-or-later
"""No service credentials or saved board data required."""
import pytest
import delivery_cost10 as bill


def test_charges_failed_model_decisions_and_peak_not_sum():
    p=dict(eligible=2,choice=None,failed=True,answer="digest",seconds=3.,
           usage=dict(input_tokens=51,cached_input_tokens=43,output_tokens=12,reasoning_output_tokens=4))
    turn=bill.ballot(p,{"A","B"})
    assert turn["sessions"]==1 and turn["total_tokens"]==63
    s=bill.cost([], [dict(cpu_s=7.,wall_s=9.,max_rss_KiB=2048)])
    x=bill.merge(s,s,turn)
    assert (x["serial_s"],x["cpu_s"],x["peak_stage_MiB"])==(21.,14.,2.)
    assert bill.total([x,s])["n"]==2
    assert bill.ballot(dict(choice=None,eligible=0),set())==bill.cost([],[])
    with pytest.raises(ValueError):
        bill.ballot(dict(p,eligible=1),{"A","B"})
    with pytest.raises(ValueError):
        bill.ballot(dict(p,failed=False),{"A","B"})
    with pytest.raises(ValueError):
        bill.ballot(dict(p,failed=False,choice="C"),{"A","B"})
    with pytest.raises(ValueError):
        bill.ballot(p,{"A","B"},machine=True)


def test_offline_measurement_not_charged_to_blind_arm(tmp_path,monkeypatch):
    monkeypatch.setattr(bill,"verify",lambda root:None)
    def choices(path):
        return {"x-4-literal":dict(eligible=1,choice="raw"),
                "x-4-deterministic":dict(eligible=0,choice=None)}
    monkeypatch.setattr(bill,"read",choices)
    stages=dict(apply=dict(wall_s=2.,cpu_s=1.,peak_rss_KiB=1024),
                measure=dict(wall_s=10.,cpu_s=8.,peak_rss_KiB=3072))
    model=dict(seconds=2.,input_tokens=8,output_tokens=3)
    trial=dict(stages=stages,trial_s=12.5,eligible=True)
    start=dict(board="x",seed=4,models=dict(first=model,retry=model),
               slots=dict(raw=trial,auto=dict(trial,eligible=False)))
    literal=dict(slots=["raw"],measured=[],sketches=dict(sessions=2,input_tokens=16,output_tokens=6),
                 charged=dict(cpu_s=1.,wall_s=2.5),eligible_opportunities=1)
    auto=dict(slots=["auto"],measured=["auto"],sketches={},
              charged=dict(cpu_s=9.,wall_s=12.5),eligible_opportunities=0)
    cohort=dict(starts=[start],opportunities=dict(literal=literal,deterministic=auto))
    p=bill.placement(tmp_path,cohort)
    assert p["literal"]["x-4"]["total"]["serial_s"]==6.5
    assert p["literal"]["x-4"]["total"]["peak_stage_MiB"]==1
    assert p["deterministic"]["x-4"]["total"]["serial_s"]==12.5
    assert p["deterministic"]["x-4"]["total"]["peak_stage_MiB"]==3
    auto["charged"]["wall_s"]=0
    with pytest.raises(ValueError,match="omitted"):
        bill.placement(tmp_path,cohort)
