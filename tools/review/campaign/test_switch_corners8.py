# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic tests for joint operating-point comparisons. No field backend."""
import sys
from types import SimpleNamespace

import pytest

import switch_corners8 as s
import switch_proxies8 as proxies

parametrize = pytest.mark.parametrize


def sample():
    rows = []
    for name in (*s.POWER,*s.VOLTAGE):
        values = {"loss.swnode":[1e-6,5e-6], "loss.loop_ac":[7e-6,1e-6],
                  "pickup.peak":[-.001,.0002]}.get(name,[0.,0.])
        scope = dict(source="A", C_sw_F=3e-12, R_loop_ohm=.1, L_loop_H=4e-9, R_from="cell window")
        if name=="loss.copper":
            scope = dict(kind="dc_loss", ac_W=0.)
        rows.append(dict(id=name, unit="W" if name in s.POWER else "V", values=values, scope=scope))
    rows[4]["label"] = "copper dissipation (DC) (copper at its temperature)"
    return dict(cells=[dict(source="A", L_loop_nH=8)], observations=rows, corners={"A":[{},{}]},
                capabilities={"plan":{"corners":2}})


def test_sum_same_corner_before_worst_and_keep_inductances_distinct():
    a = s.vectors(sample())
    assert a["switch_and_ac_uW"] == pytest.approx([8.,6.])
    assert a["pickup.peak_mV"] == pytest.approx([1.,.2])
    assert a["L_observer_nH"]==[4.] and a["L_window_nH"]==[8.]
    b = dict(a, switch_and_ac_uW=[9.,9.])
    # Adding independent maxima (5 + 7) would reverse this comparison.
    effect = s.compare([a,a], [b,b])["switch_and_ac_uW"]
    assert effect["worst"]["direction"]=="lower"
    assert effect["worst"]["fine_delta"]==pytest.approx(-1.)


@parametrize("change", ["unit","length","source","invalid","ac","duplicate","fundamental","ac_label"])
def test_unusable_observations_cannot_enter_a_subtotal(change):
    ev = sample()
    rows = ev["observations"]
    if change=="unit":
        rows[0]["unit"]="V"
    if change=="length":
        rows[0]["values"].pop()
    if change=="source":
        rows[0]["scope"]["source"]="B"
    if change=="invalid":
        rows[0]["invalid"]=True
    if change=="ac":
        rows[4]["scope"]["ac_W"]=.1
    if change=="duplicate":
        rows.append(rows[0])
    if change=="fundamental":
        del rows[1]["scope"]["R_from"]
    if change=="ac_label":
        rows[4]["label"]="copper dissipation (DC and switching harmonics)"
    with pytest.raises(ValueError):
        s.vectors(ev)


def test_separate_sample_ranges_and_never_pool_mesh_counts():
    values = [{"x":[3., 5.]}, {"x":[1., 3.]}]
    ref = [{"x":[4., 3.]}, {"x":[2., 2.]}]
    item = s.compare(values, ref)
    stats = s.summarize([item])["x"]
    assert stats["all_points"]["n"]==2
    assert stats["typical"]["directions"]=={"overlap":1}
    assert stats["worst"]["directions"]=={"overlap":1}
    assert stats["worst"]["mesh_sign_reversals"]==0
    opposite = s.compare([{"x":[2.]},{"x":[1.]}],[{"x":[1.]},{"x":[2.]}])
    assert s.summarize([opposite])["x"]["worst"]["mesh_sign_reversals"]==1
    with pytest.raises(ValueError, match="unaligned"):
        s.compare(values, [ref[0]])


def test_reject_changed_drive_or_victim_between_revisions():
    status = dict(issues=[], distinct_loop_mesh=True, excitation_sha256="a",
                  actual_pitch_mm=[.42,.32], cell_pitch_mm=[.21,.16])
    cold = SimpleNamespace(field_status=lambda e:e["status"], FIELD=(.42,.32),
                           observe=lambda victim,metric:([victim],.1))
    def revision(s, victim):
        return {"excitation":{"status":s, "0.42":victim, "0.32":victim}}
    baseline = revision(status, "A")
    assert not s.identity(cold,[baseline,baseline])
    for other in (revision(dict(status, excitation_sha256="b"), "A"),
                  revision(dict(status, issues=["incomplete drive"]), "A"),
                  revision(status, "B")):
        assert s.identity(cold,[baseline,other])


def test_rebuild_one_hard_turn_on_per_period_from_retained_mutuals():
    ev = sample()
    ev["capacitive"] = dict(world={"S":1e-12}, couplings=[["S","GND",2e-12],["X","S",1e-12]])
    ev["corners"]["A"] = [dict(V_V=3.,f_sw_Hz=500.),dict(V_V=2.,f_sw_Hz=2000.)]
    row = ev["observations"][0]
    row["scope"]["to_nets"] = ["S"]
    row["values"] = [.5*3e-12*9*500,.5*3e-12*4*2000]
    counts = s.charge_check(ev)
    assert counts["exact_capacitances"]==1 and counts["exact_powers"]==2
    assert counts["above_10fF"]==counts["retained_mutuals"]==1
    row["values"][0] *= 2
    assert s.charge_check(ev)["exact_powers"]==1
    # The higher-voltage point has the lower frequency.
    assert proxies.plate_scale(ev["corners"]["A"]) == pytest.approx(.004)


def test_missing_middle_and_displayed_alternative_are_independent():
    trial = dict(id="A", without_compact_additions={"id":"B"})
    rows = {"trial-01":{"id":"A"}, "trial-02":{"id":"B"}, "trial-03":{"id":"C"},
            "trial-04":{"id":"D"}}
    card = {"trial":trial}
    roles = s.slots(card,rows)
    assert roles["alternative"]=="trial-02" and "middle" not in roles
    trial["limited_compact_additions"]={"id":"C"}
    assert s.slots(card,rows)["middle"]=="trial-03"
    rows["trial-03"]={"id":"D"}
    with pytest.raises(ValueError, match="middle"):
        s.slots(card,rows)


def test_rank_agreement_with_ties_and_missing_axes():
    assert proxies.rank_agreement([(1,2),(1,2),(3,1)])==pytest.approx(-1.)
    assert proxies.rank_agreement([(1,2),(1,3)]) is None
    up = dict(direction="higher",fine_delta=2.)
    ambiguous = dict(direction="overlap",fine_delta=1.)
    records = {"A":dict(plate_pF=up,C_sw_pF=up), "B":dict(plate_pF=up,C_sw_pF=ambiguous),
               "C":dict(plate_pF=up)}
    report = proxies.proxy_summary(records)["plate_pF_vs_C_sw_pF"]
    assert report["n"]==2 and report["same_direction_ratio"]["n"]==1
    assert report["directions"]=={"higher_higher":1,"higher_overlap":1}


def test_mutual_sparsity_changes_are_reported_without_imputing_zero():
    def ev(net, value):
        row = dict(id="loss.swnode",scope={"to_nets":["S"]})
        return dict(observations=[row],capacitive={"couplings":[["S",net,value],["GND","S",1e-12]]})
    reference = [ev("GND",2e-12)]*2
    first = ev("GND",1e-12)
    result = proxies.retained([first,first],reference)
    assert result["gnd_mutual_pF"]=={"direction":"lower","fine_delta":-1.}
    result = proxies.retained([first,ev("X",2e-12)],reference)
    assert "gnd_mutual_pF" not in result
    assert result["retained_mutual_changes"][1]=={"entered":["X"],"left":["GND"]}


def test_seed_comparisons_do_not_mix_boards_or_drop_ties():
    rows = [(key,{"fine_delta":x},{"fine_delta":y}) for key,x,y in
            [("A-1",1.,1.), ("A-2",2.,2.), ("A-3",1.,4.), ("B-2",7.,10.)]]
    assert proxies.within_board_order(rows)=={"tie":1,"same":1,"opposite":1}


def test_named_controls_follow_their_mode_when_the_middle_changes():
    trial = dict(id="A", without_compact_additions={"id":"B"}, limited_compact_additions={"id":"C"})
    rows = {"trial-01":{"id":"A"}, "trial-02":{"id":"B"},
            "trial-03":{"id":"C","kind":"switch-follow"},
            "trial-04":{"id":"D","kind":"switch-held"},
            "trial-05":{"id":"E","kind":"switch-bridge"}}
    labels = s.slots({"trial":trial},rows)
    assert labels["follow"]==labels["middle"] and labels["bridge"]=="trial-05"
    del trial["limited_compact_additions"]
    labels = s.slots({"trial":trial},rows)
    assert labels["held"]=="trial-04" and "middle" not in labels
    rows["trial-05"]["kind"]="switch-follow"
    with pytest.raises(ValueError, match="repeated"):
        s.slots({"trial":trial},rows)


def test_optional_band_keeps_worst_matching_port_and_its_own_coverage():
    def layout(ports):
        rows = [dict(id="cable_cm.v", unit="V", values=v) for v in ports]
        return dict(excitation={str(h):dict(observations=rows) for h in (.42,.32)})
    def observe(ev,name):
        if name=="cable_cm.v":
            return (len(ev["observations"]),0.)
    cold = SimpleNamespace(observe=observe, FIELD=(.42,.32))
    a = layout([[-.002,.001],[.001,.004]])
    b = layout([[.003,.003],[.002,.002]])
    result = s.extra_voltages(cold,a,b)
    assert list(result)==["cable_cm.v_mV"]
    metric = result["cable_cm.v_mV"]
    assert [p["direction"] for p in metric["points"]]==["lower","higher"]
    assert metric["worst"]["fine_delta"]==pytest.approx(1.)
    missing = s.extra_voltages(cold,a,layout([[.001,.001]]))
    assert missing=={}
    assert s.summarize([missing,result])["cable_cm.v_mV"]["worst"]["n"]==1


def test_visibility_counts_whole_axis_names_only():
    report = {"axes":["drive_resistance_ohm/bypass","area_mm2/S"]}
    brief = dict(primary={"drive_area_mm2/bypass":1},alternative=None)
    summary = s.visibility(report,brief)
    assert summary["report_drive_resistance_ohm"]==1 and not summary["primary_drive_resistance_ohm"]
    assert not summary["primary_area_mm2"] and summary["primary_drive_area_mm2"]==1


def test_probe_regression_and_land_replacement_survive_lower_aggregate():
    def record(gnd, rail, warning):
        nets = {"GND":dict(loss_W=gnd,drop_V=gnd),"rail":dict(loss_W=rail,drop_V=rail)}
        cols = {k+"/"+net:[v] for net,row in nets.items() for k,v in row.items()}
        sample = dict(probe_W=[gnd+rail],max_drop_V=[max(gnd,rail)],**cols)
        return (dict(dc={"0.25":dict(sum_probe_loss_W=gnd+rail,nets=nets)}),
                dict(samples=sample,lands_checked=2,land_warnings=[warning]))
    new,first = record(.002,.003,"C2")
    old,second = record(.001,.006,"C1")
    checked = dict(probe_W="lower",drop_V="lower",per_net={"GND":{"loss_W":"higher","drop_V":"higher"}})
    cold = SimpleNamespace(DC=(.5,.25),pair=lambda *_:checked)
    row = proxies.proxy_rows(cold,dict(a=new,b=old),dict(a=first,b=second),"a","b")
    assert row["probe_uW"]["direction"]=="lower"
    assert row["higher_rail_deltas"]["GND"]==pytest.approx({"loss_uW":1000.,"drop_mV":1.})
    assert row["added_land_flags"]==["C2"] and row["removed_land_flags"]==["C1"]


@parametrize("bad_extra", [False,True])
def test_campaign_deduplicates_middle_and_keeps_defaults_when_an_extra_fails(monkeypatch,bad_extra):
    fields = (.42,.32)
    cold = SimpleNamespace(FIELD=fields)
    monkeypatch.setitem(sys.modules,"cold8",cold)
    labels = dict(input="input",primary="trial-01",alternative="trial-02",middle="trial-03",bridge="trial-03")
    def make():
        ev = sample()
        ev["stackup"] = dict(source="assumed")
        ev["capacitive"] = dict(world={"S":3e-12},couplings=[])
        ev["corners"]["A"] = [dict(V_V=v,f_sw_Hz=1.) for v in (2.,3.)]
        ev["observations"][0]["scope"]["to_nets"] = ["S"]
        ev["observations"][0]["values"] = [1.5e-12*v**2 for v in (2.,3.)]
        return {"excitation":{str(h):ev for h in fields}}
    values = {slot:make() for slot in set(labels.values())}
    data = {role:values[slot] for role,slot in labels.items()}
    row = ("Q-211",data,{},labels,{},"audit",{})
    monkeypatch.setattr(s,"verified_panel",lambda *_:[row])
    monkeypatch.setattr(s,"identity",lambda c,rows:["incomplete"] if bad_extra and len(rows)>3 else [])
    monkeypatch.setattr(s,"extra_voltages",lambda *_:{})
    monkeypatch.setattr(s,"quality",lambda *_:{})
    monkeypatch.setattr(proxies,"proxy_rows",lambda *_:{})
    result = s.campaign(None,None)
    assert result["charge_check"]["exact_powers"]==(12 if bad_extra else 16)
    assert "primary_minus_alternative" in result["summary"]
    assert ("middle_minus_primary" in result["summary"])!=bad_extra
    assert ("bridge_minus_primary" in result["summary"])!=bad_extra
    assert bool(result["missing_middle"])==bad_extra
