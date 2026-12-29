# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent checks on the staged taper search and its exact DC witness."""
import json

import pytest

from haslam.review import assist, copper_overlay, copper_taper
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, command


def _fixture(tmp_path, *, sense=True, loaded=False, protected=False):
    def segment(text, i):
        return text[:-1]+f'(uuid "abcd{i:04d}-abcd-1234-bcde-0123456789ab"))'
    copper = segment(track(0,11,.23),1)
    copper += segment('(segment (start 6 0)(end 6 3)(width .18)(layer "F.Cu")(net "V"))',2)
    path = pcb(tmp_path, EDGE+pad("A",0)+pad("B",11)+pad("K",6)+pad("S",6,3)+copper)
    rules = dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    loads = {"V":{"A.1":2.,"B.1":-2.}}
    cfg = {"preserve_nets":["V"] if protected else []}
    if sense:
        cfg["sense"] = {"tap":dict(net="V",positive="B.1" if loaded else "S.1",negative="K.1")}
    for key,body in (("loads",loads),("checks",cfg)):
        (tmp_path/(key+".json")).write_text(json.dumps(body))
    args = [str(path),"--loads",str(tmp_path/"loads.json"),"--checks",str(tmp_path/"checks.json"),
            "--pitch",".5","--assist"]
    return path, loads, args


def _tapers(r):
    return [q for q in r["assist"]["variants"] if q.get("source")=="contact-taper"]


def test_power_side_tapers_retain_ideal_spur_and_stage_on_exact_input(tmp_path,capsys):
    path,loads,args = _fixture(tmp_path)
    s = Snapshot(path)
    report = command(capsys,args)
    old = report["results"]["V"]
    assert old["dc_one_ports"][0]["unloaded_pads"]==["S.1"]
    items = _tapers(report)
    assert items,report["assist"]["skipped"]
    choices = assist.options(report)["copper_choices"]["taper"]
    assert choices["available"] and items[0]["id"]==choices["id"]
    assert choices["slot"]==report["assist"]["variants"].index(items[0])+1
    direct = [x for x in items if "parent_edit_sha256" not in x]
    assert direct
    for q in direct:
        view,_ = copper_overlay.build(s,q["edit"],{"V"})
        forecast = q["taper_forecast"]
        assert forecast["retained_dc_branches"]==["sense_V/tap"]
        assert forecast["trial_probes"]=={"sense_V/tap":0.}
        for pitch in (.5,.25):
            row = view.solve("V",loads["V"],pitch=pitch)
            assert row["dc_one_ports"]==old["dc_one_ports"]
            assert row["pad_V"]["S.1"]==row["pad_V"]["K.1"]
            assert row["loss_W"] < s.solve("V",loads["V"],pitch=pitch)["loss_W"]
            if pitch==.5:
                assert row["j_eff_A_mm2"]==pytest.approx(forecast["j_eff_A_mm2"])
                assert row["concentration_W_A2_mm4"]==pytest.approx(forecast["concentration_W_A2_mm4"])
    output = tmp_path/"answer.json"
    output.write_text(json.dumps(report))
    receipt = command(capsys,[str(path),"--report",str(output),"--variant",direct[0]["id"],
                              "--stage",str(tmp_path/"proposal")])
    assert not receipt["refilled"] and receipt["counts"]["pours"]
    assert Snapshot(path).saved.board_sha256==s.saved.board_sha256


def test_loaded_reference_keeps_its_signed_voltage(tmp_path,capsys):
    path,loads,args = _fixture(tmp_path,loaded=True)
    report = command(capsys,args)
    rows = _tapers(report)
    assert rows
    for trial in rows:
        view,_ = copper_overlay.build(Snapshot(path),trial["edit"],{"V"})
        row = view.solve("V",loads["V"],pitch=.5)
        v = row["pad_V"]
        forecast = trial["taper_forecast"]
        assert forecast["retained_dc_branches"]==[]
        assert forecast["trial_probes"]["sense_V/tap"]==pytest.approx(v["B.1"]-v["K.1"])
        assert v["B.1"]<v["K.1"]


def test_absent_probe_costs_no_search(tmp_path,capsys,monkeypatch):
    _,_,args = _fixture(tmp_path,sense=False)
    monkeypatch.setattr(copper_taper,"propose",lambda *a,**kw:pytest.fail("unexpected search"))
    assert not _tapers(command(capsys,args))


def test_protected_conductor_remains_untouched(tmp_path,capsys):
    _,_,args = _fixture(tmp_path,protected=True)
    assert not _tapers(command(capsys,args))


def test_crossing_a_known_kelvin_spur_is_reported(tmp_path,capsys,monkeypatch):
    _,_,args = _fixture(tmp_path)
    def crossing(*a,**kw):
        return dict(geometry=dict(pours=[dict(net="V",layer="F.Cu",board_clearance=True,
             ring=[[1.,-1.],[9.,-1.],[9.,4.],[1.,4.]])]))
    monkeypatch.setattr(copper_taper,"_draw",crossing)
    report = command(capsys,args)
    assert not _tapers(report)
    assert "tap topology" in report["assist"]["skipped"]["contact-taper/wide"]


def test_existing_proposals_and_ids_remain_first(tmp_path,capsys,monkeypatch):
    _,_,args = _fixture(tmp_path)
    with monkeypatch.context() as m:
        m.setattr(copper_taper,"propose",lambda *a,**kw:())
        old = command(capsys,args)["assist"]["variants"]
    new = command(capsys,args)
    assert old and old==new["assist"]["variants"][:len(old)]
    assert _tapers(new)


def test_declared_contact_setback_and_signed_spread(tmp_path,capsys):
    import math
    import shapely as sh
    from haslam.review import contacts
    path,loads,args = _fixture(tmp_path)
    cfg = tmp_path/"checks.json"
    first = {"K.1":dict(scale=.75)}
    shifted = {"K.1":dict(scale=.5,offset_mm=[.1,-.1])}
    studies = {"center":dict(source="assumption A",pads=first),
               "shifted":dict(source="assumption B",pads=shifted)}
    cfg.write_text(json.dumps(dict(json.loads(cfg.read_text()),contacts=studies)))
    report = command(capsys,args)
    items = _tapers(report)
    assert items,report["assist"]["skipped"]
    s = Snapshot(path)
    guards = copper_taper._boundaries(s,report)[1]
    support = next(p for k,p,_ in s.pads["V"] if k=="K.1")
    extent = math.hypot(.25+.1,.25+.1)
    assert guards["V","F.Cu"].symmetric_difference(support.buffer(extent)).area<1e-12
    assert "setback" in {q["taper_forecast"]["profile"] for q in items}
    for q in items:
        view,_ = copper_overlay.build(s,q["edit"],{"V"})
        forecast = q["taper_forecast"]
        if forecast["profile"]=="setback":
            for zone in q["edit"]["geometry"]["pours"]:
                # Serialized mask coordinates carry six decimal places in mm.
                assert sh.Polygon(zone["ring"]).disjoint(guards["V","F.Cu"].buffer(-1e-6))
        assert forecast["trial_probes"]["sense_V/tap"]==0
        data = forecast["contact_studies"]
        for name in ("center","shifted"):
            case = data[name]
            assert case["source"]==studies[name]["source"]
            for board,result in ((s,"input_sense_V"),(view,"trial_sense_V")):
                alt,_,_ = contacts.prepare(board,studies[name]["pads"])
                row = alt.solve("V",loads["V"],pitch=.5)
                v = row["pad_V"]
                assert case[result]["tap"]==pytest.approx(v["S.1"]-v["K.1"])
    # An older report contains effective areas but no pad placement.
    del report["checks"]["contacts"]["center"]["assumed_pads"]
    report["checks"]["contacts"]["unsupported"] = dict(source="invalid",error="missing pad P.3")
    states,_ = copper_taper._boundaries(s,report)
    assert states["unsupported"]["error"]=="missing pad P.3"
    assert "missing declared" in states["center"]["error"]


def test_affected_rails_include_width_and_links_left_after_pour_trim(tmp_path):
    path,_,_ = _fixture(tmp_path)
    snapshot = Snapshot(path)
    request = {"tracks":{snapshot.board.tracks[0].uuid[:8]:.4}}
    view,exposed = copper_overlay.build(snapshot,request,{"V"})
    assert copper_overlay.affected(view,request,exposed)=={"V"}
    # A mixed intervention may retain unassociated access geometry and
    # change a different return plane while the target-pour list is empty.
    request["geometry"] = {"tracks":[{"net":"signal"}],"vias":[{"net":"parallel"}]}
    assert copper_overlay.affected(view,request,["plane"])=={"signal","parallel","plane","V"}
