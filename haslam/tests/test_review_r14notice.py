# SPDX-License-Identifier: GPL-3.0-or-later
"""An automatic proposal cannot masquerade as the supplied request."""
import json

from haslam.review import assist
from test_review_r8assist import ID, fixture, command


def test_edit_receipt_exposes_failed_request_even_with_an_automatic_fallback(tmp_path,capsys):
    args=fixture(tmp_path)
    plan=tmp_path/"plan.json"
    plan.write_text(json.dumps({"tracks":{ID[:8]:.46}}))
    checks=tmp_path/"checks.json"
    checks.write_text(json.dumps({"compact_nets":["V"]}))
    report=command(capsys,args+["--edit",str(plan),"--checks",str(checks),"--assist"])
    path=tmp_path/"saved.json"
    path.write_text(json.dumps(report))
    for flags in (["--next"],["--handoff"],["--variant","all"]):
        answer=command(capsys,["--report",str(path),*flags])
        notice=answer["requested_edit"]
        assert notice["status"]=="not_offered"
        assert notice["requested_operations"]==1 and notice["offered_operations"]==0
        assert "compact" in notice["example"]["reason"]
        if "trial" in answer:
            assert "Try this ID" not in answer["step"]
    separate=dict(kind="joint",id="alternative",estimated_compact_added_mm2={"V":3.})
    info=assist.request_status(dict(report["assist"],variants=[separate]))
    assert info["separate_trial"]=="alternative"
    assert info["first_trial_compact_area_change_mm2"]=={"V":3.}


def test_request_reports_exact_and_adjusted_separately(tmp_path,capsys):
    args=fixture(tmp_path)
    plan=tmp_path/"request.json"
    for uid,status in ((ID,"as_requested"),(ID[:8],"adjusted")):
        plan.write_text(json.dumps({"tracks":{uid:.46}}))
        report=command(capsys,args+["--edit",str(plan)])
        info=assist.options(report)["requested_edit"]
        assert info["status"]==status
        assert info["requested_operations"]==info["offered_operations"]==1
        assert info["id"]==report["assist"]["variants"][0]["id"]


def test_bad_charge_identifies_copy_and_level_and_retains_all(tmp_path,monkeypatch):
    from haslam.review import charge,pair
    from test_review_r12_pair import LOADS, SOURCES, example
    before,other=example(tmp_path)
    manifest=tmp_path/"menu.json"
    manifest.write_text(json.dumps(dict(boards=dict(base=str(before),trial=str(other)),
                                        baseline="base",loads=LOADS)))
    def columns(copies,test,refine):
        levels=[]
        for i in range(2):
            group=[dict(values={"source_pF":[1.0],"victim_pF/S":[.125]},invalid_sign=[],
                        panels=50,driven_panels=15) for _ in copies]
            if i:
                group[-1]["invalid_sign"]=["victim_pF/S"]
                del group[-1]["values"]["victim_pF/S"]
            levels.append((.4/(1+i),[0,0],group))
        return 1.5,4.3,levels
    monkeypatch.setattr(charge,"columns",columns)
    view=pair.alternatives(manifest,SOURCES,refine=True)
    field=view["charge"]["sources"]["V"]
    assert field["unresolved"]==[dict(id=view["charge"]["order"][-1],level=1,axes=["victim_pF/S"])]
    assert "victim_pF/S" not in field["axes"]
    assert view["status"]=="held" and view["recommended"] is None
    assert set(view["retained"])=={"base","trial"}
