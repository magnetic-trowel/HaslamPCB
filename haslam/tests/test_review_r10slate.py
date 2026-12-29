# SPDX-License-Identifier: GPL-3.0-or-later
from haslam.review.layout_feedback import feedback,tap_role
from haslam.review.complements import additions, _cover
from haslam.review.trial_order import order
from haslam.review.trade import rank


def test_taps_describe_loaded_pins_without_classifying_by_name():
    sense = dict(net="n",positive="return",negative="feed")
    rail = dict(injection_A={"return":2,"feed":-2})
    assert tap_role(rail,sense)["role"]=="end_to_end"
    rail["injection_A"].update(other=1,aux=-1)
    assert tap_role(rail,sense)["role"]=="loaded_pair"
    rail["injection_A"].update(feed=0)
    rail["injection_A"]["other"] = -1
    assert tap_role(rail,sense)["role"]=="tap_to_loaded_pad"
    assert tap_role(rail,sense)["unloaded_pads"]==["feed"]
    spec = dict(sense,positive="tap",sense_V=.1,refinement={"sign_reversal":True,"sense_V":-.08})
    assert tap_role(rail,spec)["role"]=="unloaded_pair"
    assert tap_role({},sense) is None
    data = feedback(dict(connectivity={},results={"n":rail},checks={"sense":{"s":spec}}))
    assert data["sense_V"]=={"s":[.1,-.08]}
    assert data["tap_roles"]["s"]["polarity_unresolved"]


def test_coverage_without_arbitrary_weights_or_silently_shrinking_the_front():
    def record(watts,drop,offset,*,absent=None):
        return dict(samples={"probe_W":[watts],"max_drop_V":[drop],"sense_V/r":[abs(offset)]},
                    issues=[],missing=absent or [],signature="same",signed={"sense_V/r":[offset]})
    boards = dict(base=record(1,3,.1), robust=record(1.1,2,.08), low=record(1.4,1,.08),
                  reverse=record(1.5,1.5,-.02), absent=record(1.2,.5,.01,absent=["heat"]))
    r = rank(boards,"base")
    before = r["frontier"][:]
    answer = additions(r)
    choice, = answer["alternatives"]
    assert answer["against"]=="base" and answer["minimum_count_proven"]
    assert choice["choice"]=="low"
    assert choice["lower"]==["max_drop_V","sense_V/r"]
    assert choice["higher"]==["probe_W"]
    assert r["frontier"]==before and "absent" in before and "reverse" in before
    boards["low"]["grid_samples"] = {"max_drop_V":[4]}
    offers = additions(rank(boards,"base"))["alternatives"]
    assert "low" not in [o["choice"] for o in offers]
    assert [o["choice"] for o in offers if "sense_V/r" in o["lower"]]==["robust"]


def test_cover_checks_two_before_claiming_three_and_exposes_limits():
    gains = dict(a={1,2,3,4},b={1,2,5},c={3,4,6},d={1,2,5})
    assert _cover(gains,lambda k:k)==(["b","c"],True)
    actual,proof = _cover({k:{k} for k in gains},lambda k:k)
    assert set(actual)==set(gains) and not proof


def test_diversify_honors_both_provenance_and_experimental_access():
    def option(k,**details):
        return dict(id=k, kind="joint", origin="automatic") | details
    options = [option("raw",kind="projected",origin="designer"),
               option("invalid",source="contact-layers",estimated_total_uW=0),
               option("fixed",origin="derived",relation="preserves_projection"),
               option("expensive",estimated_total_uW=5),option("automatic",estimated_total_uW=2),
               option("quiet",reference_forecast={})]
    assert [r["id"] for r in order(options)]==["raw","automatic","fixed","quiet","expensive"]


def test_plateau_and_equal_area_move_on_a_monitored_net():
    from shapely import box
    from haslam.review.trade import changed_metal
    first = box(0,0,2,1)
    same = first.union(box(0,0,1,1))
    before = {"n":{"F.Cu":first},"q":{"F.Cu":first},"unknown":{}}
    after = {"n":{"F.Cu":same},"q":{"F.Cu":box(1,0,3,1)},"unknown":{}}
    changed = changed_metal(before,after)
    assert changed["n"]["unchanged"]
    assert changed["q"]["added_mm2"]==changed["q"]["removed_mm2"]==1
    assert not changed["q"]["unchanged"]
    assert "unknown" in changed["unknown"]


def test_readonly_portfolio_exposes_real_metal_and_still_withholds_protected_changes(tmp_path):
    import json
    import pytest
    from haslam.review import compact_width
    from haslam.review.portfolio import load
    from test_review_r10compact import ready
    from test_review_r9branch import stage_trial
    s,r,p,loads = ready(tmp_path)
    item = next(compact_width.propose(s,r,p,{}))
    stage_trial(s,r,item,tmp_path/"wide")
    cfg = dict(boards={"input":str(s.board.path),"trial":"wide/board.kicad_pcb"},baseline="input",
               pitch_mm=.5,loads=loads,observe_nets=["V","Z"],checks={"preserve_nets":["V"]})
    manifest = tmp_path/"m.json"
    manifest.write_text(json.dumps(cfg))
    answer = load(manifest)
    assert "trial" in answer["unresolved"]
    delta = answer["records"]["trial"]["metal_change"]
    assert delta["V"]["added_mm2"]>0 and delta["Z"]["unchanged"]
    for value in ["V",[],["V","V"],["nonexistent"]]:
        manifest.write_text(json.dumps(dict(cfg,observe_nets=value)))
        with pytest.raises(ValueError,match="observe_nets"):
            load(manifest)
