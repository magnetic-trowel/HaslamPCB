# SPDX-License-Identifier: GPL-3.0-or-later
import json
import pytest

from haslam.review.families import feedback, stage
from haslam.review.summary import digest


def fixture():
    names=["x","a","y","b"]
    hashes={n:str(i)*64 for i,n in enumerate(names)}
    def view():
        return dict(board_sha256=hashes,order=names,baseline="x",holds={},
                    measurements=dict(dc_uW=[2,7,3,5],board_K=[3,6,4,7]),
                    charge=dict(order=names[::-1],sources={"rail":{"axes":{"victim_pF/v":[1,2,3,4]}}}))
    coarse=view()
    fine=view()
    coarse.update(refined_subset=fine,verification=dict(boards=hashes,
                  refinement_sha256=digest(fine),conflicts=[]))
    groups=dict(draft="a",groups=dict(a=["x"],b=["y"]),roles=dict(x="grow",y="grow"))
    return coarse,groups


def test_actual_reversal_and_independent_charge_order():
    report,groups=fixture()
    out=feedback(report,groups)
    assert out["vs_draft"]["b"]["lower"]==["dc_uW","('rail', 'victim_pF/v')"]
    assert out["placement_reversals"]=={"y":{"against":"x","axes":["dc_uW"]}}
    assert set(out["retain"])==set(report["order"])


@ pytest.mark.parametrize("change",[
    dict(draft="x"),dict(groups={"a":["x"],"b":["x"]}),
    dict(roles={"a":"parent"}),dict(groups=dict(a=["x","y"],b=[]))])
def test_invalid_ancestry(change):
    report,groups=fixture()
    with pytest.raises(ValueError):
        feedback(report,{**groups,**change})


def test_magnetic_hold_does_not_clear_global_warning():
    report,groups=fixture()
    report["holds"]={"verification":["refinement held"]}
    fine=report["refined_subset"]
    fine["holds"]={"paired":{"x":["coupling polarity reversed on v"]}}
    report["measurements"]["drive_copper_nH/v"]=[2,3,4,5]
    report["verification"]["refinement_sha256"]=digest(fine)
    q=feedback(report,groups)
    assert q["diagnostic_only"] and q["withheld"]==["drive_copper_nH/v"]
    assert "dc_uW" in q["vs_parent"]["x"]["lower"]
    fine["holds"]={"fill_precision":"inspect"}
    with pytest.raises(ValueError):
        feedback(report,groups)
    report["verification"]["refinement_sha256"]=digest(fine)
    assert "check_first" not in feedback(report,groups)


def test_conflicting_mesh_withdraws_direction():
    report,groups=fixture()
    fine=report["refined_subset"]
    fine["measurements"]["dc_uW"][0]=9
    report["verification"]["refinement_sha256"]=digest(fine)
    out=feedback(report,groups)
    assert "dc_uW" not in out["vs_parent"]["x"]["lower"]
    assert not out["placement_reversals"]


def test_stage_isolated_errors_and_duplicate_rejection(tmp_path):
    for k in ["a","b"]:
        (tmp_path/k).write_text(k)
    manifest=tmp_path/"manifest.json"
    with pytest.raises(ValueError):
        stage(manifest,dict(a="a",b="a"),tmp_path/"same",[],None)
    commands=[]
    def run(args):
        commands.append(args)
        print(json.dumps({}))
    out=stage(manifest,{"../escape":"a","other":"b"},tmp_path/"offers",["--refine"],run)
    assert len(commands)==2 and all(cmd[-1]=="--refine" for cmd in commands)
    assert all(row["status"]=="held" for row in out["parents"].values())
    assert not (tmp_path/"escape").exists()


def test_disjoint_pin_rows_keep_front_body_and_drill_contacts(tmp_path):
    from test_review_dc import pcb
    from haslam.review.dc import Snapshot
    from haslam.review.settle import _shape
    fp="""(footprint "Double" (layer "F.Cu") (at 6 7)
      (property "Reference" "U1")
      (fp_rect (start -1 -1) (end 9 1) (stroke (width 0.05) (type solid))
        (fill none) (layer "F.CrtYd"))
      (pad "1" thru_hole circle (at 0 0) (size 1.6 1.6) (drill 0.8) (layers "*.Cu" "*.Mask") (net "V"))
      (pad "2" thru_hole circle (at 8 0) (size 1.6 1.6) (drill 0.8) (layers "*.Cu" "*.Mask") (net "G")))"""
    board=Snapshot(pcb(tmp_path,fp)).board
    f=board.footprints[0]
    old,limits,lands=_shape(f,0,board)
    split,after,contacts=_shape(f,0,board,islands=True)
    assert limits==after and lands==contacts
    def crosses(walls,side):
        return any(a<4<c and b<0<d for s,_,(a,b,c,d) in walls if s==side)
    assert crosses(old,"B") and not crosses(split,"B") and crosses(split,"F")
    assert len([s for s,_,_ in split if s=="B"])==2


def test_isolate_rechecks_only_unaffected_whole_families(monkeypatch):
    from haslam.review.families import isolate
    import haslam.review.alternatives_brief as view
    d,groups=fixture()
    sources={"sources":[]}
    manifest={"boards":dict(d["board_sha256"]),"loads":{"v":1},
              "refill_records":dict(d["board_sha256"])}
    d.update(holds={"copper":{"b":["fill_precision"]}},
             case_sha256=digest(dict(portfolio=manifest,sources=sources)))
    def subset(spec):
        assert spec["loads"]==manifest["loads"]
        assert set(spec["boards"])==set(spec["refill_records"])=={"a","x"}
        return dict(order=["a","x"],board_sha256=spec["boards"],holds={},
                    case_sha256=digest(dict(portfolio=spec,sources=sources)))
    monkeypatch.setattr(view,"brief",lambda report: None)
    observed=isolate(d,groups,manifest,sources,subset)
    assert observed["excluded"]==["b","y"] and observed["original"]["diagnostic_only"]
    assert d["holds"] and len(d["order"])==4
    d["holds"]={"copper":{"a":["fill_precision"]}}
    assert "recheck" not in isolate(d,groups,manifest,sources,lambda x: pytest.fail())
    with pytest.raises(ValueError):
        isolate(d,groups,manifest,{},subset)


def test_coarsening_and_overlay_never_narrow_the_band(monkeypatch):
    from haslam.review.families import dc_bands
    from haslam.review import fill_precision

    class Mock:
        grid_variants={"V":{}}

        def solve(self,net,amps,pitch):
            return dict(loss_W=pitch)
    monkeypatch.setattr(fill_precision,"measure",lambda *args:dict(loss_W=2.))
    row=dc_bands(Mock(),{"V":{},"R":{}},(1.,.5))
    assert row==dict(loss_W=[1.,3.],overlay=["V"])
    monkeypatch.setattr(fill_precision,"measure",lambda *args:dict(error="disconnected"))
    with pytest.raises(ValueError):
        dc_bands(Mock(),{"V":{}},(1.,.5))


def test_isolated_loss_only_recheck_keeps_original_hold(tmp_path):
    from test_review_dc import pcb,pad,track
    from haslam.review.families import dc_recheck
    from hashlib import sha256
    paths={n:pcb(tmp_path,pad("A",0)+pad("B",8)+track(0,8,w),n)
           for n,w in (("thin",.2),("wide",.8))}
    spec={"boards":{n:p.name for n,p in paths.items()},"pitch_mm":.1,
          "loads":{"V":{"A.1":1.,"B.1":-1.}}}
    d={"board_sha256":{n:sha256(p.read_bytes()).hexdigest() for n,p in paths.items()},
       "holds":{"verification":["board_K"]}}
    r=dc_recheck(tmp_path/"portfolio.json",d,spec)
    assert r["isolated_minimum"]=="wide" and d["holds"]
    d["holds"]={"paired":{"thin":["unknown terminal"]}}
    assert "blocked" in dc_recheck(tmp_path/"portfolio.json",d,spec)
    d["holds"]={"charge":{}}
    d["board_sha256"]["thin"]="a"*64
    with pytest.raises(ValueError):
        dc_recheck(tmp_path/"portfolio.json",d,spec)
