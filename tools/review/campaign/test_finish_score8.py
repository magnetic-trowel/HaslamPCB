# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from finish_fields8 import same_checkpoint
from finish_score8 import coverage, effects, summarize, trial
from fixtures8 import save


def test_mismatched_input_even_with_same_dc():
    r=dict(sources={},input_files={},parent_files={},refilled_sha256="x",drc_sha256="d",
           project_sha256={},contract_sha256="c",opens=0,errors={},clean=True,dc={},distinct_mesh={})
    same_checkpoint(r,dict(r,status="done"))
    for key in r:
        wrong=deepcopy(r)
        wrong[key]="new"
        with pytest.raises(ValueError):
            same_checkpoint(r,wrong)


def sample(n):
    def sample_dc(w):
        return dict(sum_probe_loss_W=w,nets={"VIN":dict(loss_W=w,drop_V=w)})
    return dict(raw=dict(status="dc",contract_sha256="x",sources={"run":"r"},clean=True,
                         distinct_mesh={"VIN":True},refilled_sha256=str(n),
                         dc={"0.5":sample_dc(n+.1),"0.25":sample_dc(n)}),
                sample={"probe_W":[n+.1,n],"drop_V":[n+.1,n],
                        "loss_W/VIN":[n+.1,n],"drop_V/VIN":[n+.1,n]})


def test_front_and_issued_choice_kept_separate():
    values={"input":sample(9),"trial-01":sample(3),"trial-02":sample(1)}
    result=coverage(values,["trial-01"],["trial-02"])
    sampled=result["fronts"]["extended"]["sampled"]
    assert sampled["members"]==sampled["hidden"]==["trial-02"]
    assert sampled["outside_archive"]==[]
    values["input"]["sample"]={}
    assert "unavailable" in coverage(values,[],[])


def test_absent_evidence_versus_measured():
    rows=[effects("a","joint","alternate",sample(1),sample(2)),
          effects("b","joint","alternate",sample(1),None)]
    assert rows[0]["worst_pickup.peak"]=="unavailable"
    assert rows[0]["probe_W"]=="lower"
    assert "saved_pct" not in rows[1]
    result=summarize(rows)
    assert result["both"]==result["complete"]==1 and result["total"]==2
    assert result["mean_saved_pct"]==50


def test_unavailable_trial(tmp_path):
    p=tmp_path/"runs"/"case"/"stock"
    p.mkdir(parents=True)
    save(p/"result.json",dict(status="withheld"))
    index=dict(rows={"case/stock":dict(unavailable="withheld")})
    assert trial(tmp_path,"case","stock","runs",index,None) is None
    save(p/"result.json",dict(status="rejected"))
    with pytest.raises(ValueError):
        trial(tmp_path,"case","stock","runs",index,None)
