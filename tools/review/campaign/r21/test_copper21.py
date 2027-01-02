# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls for R21 registration, branch equality, screens and support."""
from pathlib import Path
import sys

import pytest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import assess21
import copper21 as run
import copper_readback21 as audit
import copper_roles21 as roles
from schedule21 import subset


def fixture(**extra):
    return dict(dict(board="camera",seed="41843",arm="capacity2",job="artifact",sha256="pcb",
                     native_strict="True",ref="MP1",changed="False",anchor_pass="True"),**extra)


def witness(rows):
    return run.anchor_check(rows,"camera",41843,"capacity2","pcb","artifact",True)


def test_moved_anchor_veto_is_binding_even_with_clean_drc():
    assert witness([fixture()])["anchor_pass"]
    held = witness([fixture(anchor_pass="False"),fixture(ref="MP4",changed="True",anchor_pass="False")])
    assert not held["anchor_pass"] and held["moved_refs"]==["MP4"]
    for rows in ([], [fixture(),fixture()], [fixture(sha256="wrong")], [fixture(job="wrong")],
                 [fixture(changed="True")], [fixture(native_strict="False")]):
        with pytest.raises(ValueError):
            witness(rows)


def test_all_labels_and_exact_legacy_budget():
    assert run.ARMS==roles.ARMS and len(run.ARMS)==15
    assert roles.BOARDS==run.BOARDS and roles.SEEDS==run.SEEDS
    assert roles.ROLES==run.ROLES and roles.PARENTS==run.PARENTS
    assert run.SUPPLY["video"]=="+3V3"
    aliases={n:n for n in run.ARMS}
    assert subset(aliases,"prior")["groups"]["hybrid"]==list(roles.LEGACY["hybrid"][1:])
    assert "hybridlocal" not in subset(aliases,"prior")["roles"]
    for family in run.PARENTS:
        assert list(subset(aliases,family)["roles"].values())==list(run.ROLES)
    assert len(roles.COMPARISONS)==120 and len({frozenset(x) for x in roles.COMPARISONS})==120


def test_one_physical_vote_per_menu_alias():
    a={"retry":"retry","hybrid":"retry","capacity2":"capacity2","hybridlocal":"retrylocal",
       "retrylocal":"retrylocal","capacity2guarded":"capacity2","retrycombined":"retrylocal"}
    all_groups=subset(a,"joint")
    assert all_groups["draft"]=="retry"
    assert all_groups["groups"]=={"retry":["retrylocal"],"capacity2":[]}
    assert subset(a,"hybrid")["groups"]=={"retry":["retrylocal"]}
    assert subset(a,"prior")["groups"]=={"retry":[]}
    assert subset({},"joint") is None
    with pytest.raises(ValueError):
        subset({"retry":"hybrid"},"retry")


def test_readback_same_role_requires_same_initial_fit():
    slots={a:dict(board="socket",seed="41843",artifact=a,parent_file="fit") for a in run.ARMS}
    obs={a:(((.2,.3),),((2.,3.),)) for a in slots}
    ids={a:a for a in slots}
    obs["capacity2"]=(((.2,.3),),((.6,1.),))
    matched=list(audit.same_role(slots,ids,obs,"loop_H/transient"))
    direct,=[r for r in matched if (r["left"],r["right"])==("capacity2","hybrid")]
    assert direct["independent"]=="lower"
    slots["capacity2"]["parent_file"]="other"
    with pytest.raises(ValueError,match="starting route"):
        list(audit.same_role(slots,ids,obs,"loop_H/transient"))


def test_unconfirmed_and_unmeasured_outcomes_stay_unresolved():
    refs={("p","q","a"):dict(independent="lower"),("p","q","b"):dict(independent="mixed")}
    assert assess21.relation(refs,"p","q","a")=="lower"
    assert assess21.relation(refs,"q","p","a")=="higher"
    assert assess21.relation(refs,"q","p","b")=="mixed"
    assert assess21.relation(refs,"p","p","a")=="same"
    assert assess21.direction((1.,2.),(2.,3.))=="overlap"
    a=(((.15,.2),),((1.,2.),(1.,4.)))
    b=(((.15,.2),),((3.,4.),(2.,5.)))
    records={"p":a,"q":b}
    assert audit.compare(records,{"p":1,"q":2},["p"],["q"])=="mixed"
    assert audit.compare(records,{"p":1,"q":1},["p"],["q"])=="same"
    assert audit.compare(records,{"p":1,"q":2},[],["q"])=="no pair"
    assert audit.compare(dict(records,p=None),{"p":1,"q":2},["p"],["q"])=="missing"


def test_withheld_sign_fallback_cannot_claim_charge():
    held=dict(arm="retryguarded",scheduled="saved",guard_profile="return-widths",
              guard_accepted="0",guard_direction="withheld")
    audit.validate_forecast(held)
    for row in (dict(held,guard_direction="lower"),dict(held,guard_projected_low_pF="0.8")):
        with pytest.raises(ValueError):
            audit.validate_forecast(row)


def test_veto_only_creates_explicit_absence_rows():
    from copper_exclusions21 import absence
    candidate = dict(board="camera", seed=79357, arm="retry", status="anchor hold",
                     anchor_pass=False, moved_refs=["MP3"], sha256="held-file")
    selection, controls = absence(candidate)
    assert selection[0]==candidate
    assert len(selection)==5 and all(r["status"]=="no draft" and r["sha256"] is None
                                     for r in selection[1:])
    assert len(controls)==3 and all(r["status"]=="no parent" and r["R21_routes"] is None
                                    and r["R20_routes"] is None for r in controls)
    for change in (dict(status="saved"), dict(anchor_pass=True), dict(moved_refs=[])):
        with pytest.raises(ValueError):
            absence(dict(candidate, **change))


def test_native_replay_rejects_changed_physical_features_and_referenced_ids():
    from copper_control21 import unique_ids
    old = b"11111111-2222-3333-4444-555555555555"
    new = b"66666666-7777-8888-9999-000000000000"
    a = b'\t(uuid "' + old + b'")\n'
    b = b'\t(uuid "' + new + b'")\n'
    assert unique_ids(b"",a,b)==1 and unique_ids(b"",a,a)==0
    for parent,left,right in ((a,a,b), (b"",a+old,b+old), (b"",a+a,b+b),
                              (b"",a+b"(width 1)",b+b"(width 2)")):
        with pytest.raises(ValueError):
            unique_ids(parent,left,right)


def test_portable_lock_covers_empty_menus_and_held_receipts(tmp_path,monkeypatch):
    import copper_lock21 as seals
    monkeypatch.setattr(seals,"BOARDS",("test",))
    monkeypatch.setattr(seals,"SEEDS",(123,))
    key="test-123"
    receipts=tmp_path/"menu"/key
    bindings=tmp_path/"portfolios"/key
    (tmp_path/"full").mkdir()
    bindings.mkdir(parents=True)
    run.save(tmp_path/"full/registration.json",{})
    run.save(bindings/"binding.json",{"test":"fixture"})
    token=run.stamp(bindings/"binding.json")
    run.save(bindings.parent/"bindings.json",{key:token})
    for name in seals.STUDIES:
        work=receipts/name
        work.mkdir(parents=True)
        steps={}
        if name=="joint":
            run.save(work/"report.json",{"status":"held"})
            steps["report"]={"sha256":run.stamp(work/"report.json")}
            run.save(work/"report.ticket",steps["report"])
        run.save(work/"seal.json",dict(study=name,binding=token,steps=steps,
                 wheel=run.CONTROL if name=="prior" else run.TREATMENT))
    assert set(seals.snapshot(tmp_path)["decisions"][key])==set(seals.STUDIES)
    (receipts/"joint/report.json").write_text("{}",encoding="utf-8")
    with pytest.raises(ValueError):
        seals.snapshot(tmp_path)


def test_opportunity_across_methods_is_not_one_drawing():
    a=(((.15,.2),),((1.,2.),(5.,6.)))
    b=(((.15,.2),),((5.,6.),(1.,2.)))
    c=(((.15,.2),),((3.,4.),(3.,4.)))
    items={"a":a,"b":b,"c":c}
    ids={k:k for k in items}
    assert audit.compare(items,ids,["a","b"],["c"])=="lower"
    assert audit.common_witnesses(items,ids,["a","b"],["c"])==("varies by method",[])
    items["a"]=(((.15,.2),),((1.,2.),(1.,2.)))
    assert audit.common_witnesses(items,ids,["a","b"],["c"])==("lower",["a"])
    assert audit.common_witnesses(items,ids,["c"],["a","b"])==("higher",["a"])


def test_rail_partition_uses_referee_overlay_and_missing_barrel_rules():
    from copper_rails21 import fv_points
    support=[(pitch,phase) for pitch in (.2,.3) for phase in ((.3,.7),(.7,.3))]
    loads={name:{"a":1.,"b":-1.} for name in ("VCC","GND")}
    def net(k,value,wall=False):
        result=dict(complete=True,injection_A=loads[k],samples=[])
        for pitch,phase in support:
            for contact in (("land","wall") if wall else ("land",)):
                result["samples"].append(dict(contact=contact,pitch_mm=pitch,phase=list(phase),
                        loss_W=value*(2 if contact=="wall" else 1),kcl_relative=1.e-9,energy_relative=1.e-11))
        return result
    data=dict(complete=True,pitches_mm=[.2,.3],rails={"GND":net("GND",1.),"VCC":net("VCC",4.,True)},
              overlay_rails={"VCC":net("VCC",3.,True)})
    def env(v):
        return dict(low=v,high=v,count=4)
    axes=dict(dc_W={"overlay_wall":env(7.)},
              rail_W={"GND":{"overlay_wall":env(1.)},"VCC":{"overlay_wall":env(6.)}})
    points=fv_points(data,axes,"overlay_wall",loads)
    assert len(points)==4
    for p in points.values():
        assert p["contacts"]=={"GND":"land","VCC":"wall"}
        assert p["quantized"]=={"GND":False,"VCC":True}
        assert p["total"]==7.
    data["overlay_rails"]["VCC"]["samples"].pop()
    with pytest.raises(ValueError):
        fv_points(data,axes,"overlay_wall",loads)


def test_delta_and_offset_are_guarded_by_resolution():
    from copper_rail_readback21 import numerics
    data={}
    def terms(s,g):
        return dict(supply=s,other=1.,**{"return":g,"total":s+g+1.})
    for i in (0.,1.):
        data[i]=dict(before=terms(10.+i,1.),after=terms(6.+i,2.))
    summary={}
    numerics(summary,data)
    assert summary["offset_pct_low"]==summary["offset_pct_high"]==25.
    assert summary["total_direction"]=="lower" and summary["return_direction"]=="higher"
    assert summary["supply_low_uW"]==-5. and summary["supply_paired_low_uW"]==-4.
    data[1.]["after"]=terms(10.,2.)
    summary={}
    numerics(summary,data)
    assert summary["supply_direction"]=="overlap" and "offset_pct_low" not in summary


def test_contact_refinement_retains_fine_samples_and_blocks_cross_scope_comparison():
    import copper_refined_readback21 as supplement
    from copper_rails21 import field_scope
    data=dict(arm="retry",measurements={"paired":{},"all":{"probe_mm":[.2,.3]}})
    assert field_scope(data)=="all" and field_scope(dict(data,arm="human"))=="paired"
    fresh=dict(saved="file",job="job",physical="material",eligible="True",
               arm="retry",source="native",scope="all",status="complete",
               primary_receipt="1"*64,refinement_key="2"*64,contact_receipt="3"*64,load_sha256="4"*64,
               peec_receipts="5"*64+" "+"6"*64,paired_mm=".2 .3",primary_mm=".25 .15",
               contact_mm=".2 .15",phases="0.3,0.7 0.7,0.3")
    for model in supplement.MODELS:
        fresh[model+"_low_uW"]="1"
        fresh[model+"_high_uW"]="2"
        fresh[model+"_samples"]="2" if model=="peec" else "4"
    target=dict(fresh,usable="True")
    a=supplement.sample(fresh,target)
    b=supplement.sample(dict(fresh,scope="paired"),target)
    assert supplement.outcome(["a","b"],{"a":a,"b":b},{"a":1,"b":2})==("missing",[])
    no_field=dict(fresh,status="missing paired PEEC",paired_mm="",peec_receipts="")
    assert supplement.sample(no_field,target) is None
    assert len(supplement.sample(no_field,target,contact_only=True)[1])==4
    missing=dict(no_field,status="incomplete refined FV",contact_mm="")
    assert supplement.sample(missing,target,contact_only=True) is None
    for change in (dict(arm="human",source="as saved"),dict(contact_mm=".22 .16"),
                   dict(primary_mm=".2 .15"),dict(phases=".4,.7 .4,.7"),dict(peec_samples="1")):
        with pytest.raises(ValueError):
            supplement.sample(dict(fresh,**change),target)


def test_targeted_subsets_do_not_borrow_other_grids_or_cleaned_human():
    from copper_targeted21 import GROUPS, bind, interval
    key = ("independent-combined1-socket", "79357")
    board, scope, pitches, roles = GROUPS[key]
    assert board == "socket" and roles == ("human", "retry", "retrycombined")
    row = dict(job="a", pcb_sha256="b", artifact="c", contact_sha256="0"*64,
               arm="human", nominee="True", human_as_saved="True", fv_complete="True",
               scope="paired", pitches_mm=".25 .225", fv_mm=".10 .08")
    trial = dict(job="a", saved="b", artifact="c", physical="p"*64, usable="True", strict="False",
                 submitted_clean="True", mechanical="True")
    loss = dict(job="a", saved="b", contact_receipt="0"*64, load_sha256="x"*64,
                phases="0.0,0.0 0.5,0.5", contact_mm=".08 .1", land_low_uW="100", land_high_uW="200")
    assert bind(row, trial, loss, scope, pitches)[0] == (.225, .25)
    for patch in (dict(arm="retry", strict="False"), dict(job="a2"), dict(scope="all"),
                  dict(pitches_mm=".25 .2125"), dict(human_as_saved="False"),
                  dict(fv_complete="False"), dict(contact_sha256="1"*64), dict(nominee="False")):
        with pytest.raises(ValueError):
            bind({**row, **patch}, trial, loss, scope, pitches)
    measure = dict(group="axes",method="land",count="4",low=".0001",median=".00015",high=".0002")
    assert interval(measure, "dc_W", "land", 4, loss) == (100, 200)
    for patch in (dict(low=".00011"),dict(count="3"),dict(high="nan"),dict(group="electric")):
        with pytest.raises(ValueError):
            interval({**measure, **patch}, "dc_W", "land", 4, loss)
