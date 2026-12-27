# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.dc import Snapshot
from haslam.review.__main__ import main


def pad(ref, x, y=0, layer="F.Cu", net="V"):
    return f'''(footprint "Terminal" (layer "{layer}") (at {x} {y})
      (property "Reference" "{ref}") (pad "1" smd rect (at 0 0)
      (size 1 1) (layers "{layer}") (net "{net}")))'''


def track(x, x2, w=.5, y=0, layer="F.Cu", net="V"):
    return f'(segment (start {x} {y}) (end {x2} {y}) (width {w}) (layer "{layer}") (net "{net}"))'


def pcb(tmp_path, objects, name="test"):
    p = tmp_path / (name+".kicad_pcb")
    p.write_text(f'''(kicad_pcb (version 20260101)
        (layers (0 "F.Cu" signal) (2 "B.Cu" signal)) {objects})''')
    return p


def test_ohms_law_and_direction(tmp_path):
    p = pcb(tmp_path, pad("J1", 0)+pad("J2", 11)+track(0, 11))
    b = Snapshot(p)
    for i in (1., -2.):
        r = b.solve("V", {"J1.1": i, "J2.1": -i}, field=True)
        resistance = 1.72e-5 * 10 / (.5*.035)
        assert r["drop_V"] == pytest.approx(abs(i)*resistance, rel=1e-6)
        assert r["loss_W"] == pytest.approx(i*i*resistance, rel=1e-6)
        assert sum(r["sheet_loss_W"].values()) == pytest.approx(r["loss_W"])
        for jx, jy in r["field"]["F.Cu"]["J_A_mm2"]:
            assert jx == pytest.approx(i/(.5*.035), rel=1e-5)
            assert abs(jy) < 1e-6


def test_uniform_fin_and_isothermal_lands(tmp_path):
    from math import cosh, sinh, sqrt
    b = Snapshot(pcb(tmp_path, pad("A", 0)+pad("B", 11)+track(0, 11)))
    film = {"F.Cu": 500., "B.Cu": 500.}
    # Symmetric uniformly heated fin with a 1 mm² sink at either end.
    ka, g, end = .390*.5*.035, .0005*.5, .0005
    m = sqrt(g/ka)
    peak = 1.72e-5/(.5*.035*g)*(1-end/(ka*m*sinh(5*m)+end*cosh(5*m)))
    for i in (1., 2.):
        loads = {"A.1": i, "B.1": -i}
        r = b.solve("V", loads, field=True, tracks=True, film=film)
        assert r["rise_K"] == pytest.approx(peak*i*i, rel=2e-4)
        assert r["rejected_W"] == pytest.approx(b.solve("V", loads)["loss_W"])
        field = r["field"]["F.Cu"]
        assert len(field["rise_K"]) == len(field["xy_mm"])
        assert max(field["rise_K"]) == r["layer_hotspots"]["F.Cu"]["centroid_rise_K"]
    for bad in ({"F.Cu": 5}, dict(film, extra=5), {**film, "B.Cu": False}, {**film, "B.Cu": 0}):
        with pytest.raises(ValueError):
            b.solve("V", loads, film=bad)


def test_thermal_comparison(tmp_path, capsys):
    pads = pad("A", 0)+pad("B", 11)
    new = pcb(tmp_path, pads+track(0, 11))
    old = pcb(tmp_path, pads+track(0, 11, .3), "old")
    loads = tmp_path/"loads.json"
    loads.write_text('{"V":{"A.1":1,"B.1":-1}}')
    film = tmp_path/"film.json"
    film.write_text('{"F.Cu":500,"B.Cu":500}')
    assert not main([str(new), "--before", str(old), "--film", str(film), "--loads", str(loads),
                     "--refine", "--probe-width-mm", ".7"])
    report = json.loads(capsys.readouterr().out)
    assert report["change"]["results"]["V"]["refined"]["rise_K"] < 0
    assert report["results"]["V"]["width_probe"]["trials"][0]["delta_K"] < 0


def test_parallel_branches_and_multi_sink(tmp_path):
    # Same endpoint pads span both traces. Conductances are in a 2:1 ratio.
    p = pcb(tmp_path, pad("J1", 0)+pad("J2", 11)+track(0, 11, .4, -.25)+track(0, 11, .2, .25))
    r = Snapshot(p).solve("V", {"J1.1": 3, "J2.1": -3}, field=True, pitch=.08)
    field = r["field"]["F.Cu"]
    watts = [sum(w for (_, y), w in zip(field["xy_mm"], field["loss_W"]) if test(y))
             for test in (lambda y: y < 0, lambda y: y > 0)]
    assert watts[0]/watts[1] == pytest.approx(2)
    assert r["drop_V"] == pytest.approx(3 * 1.72e-5 * 10 / (.6*.035))
    p = pcb(tmp_path, pad("J1", 0)+pad("J2", 11)+pad("J3", 22)+track(0, 22))
    r = Snapshot(p).solve("V", {"J1.1": 3, "J2.1": -2, "J3.1": -1})
    assert r["loss_W"] == pytest.approx((9+1)*1.72e-5*10/(.5*.035))
    assert r["worst_sink"] == "J3.1"


def test_layer_and_via(tmp_path):
    parts = pad("J1", 0)+pad("J2", 10, layer="B.Cu")+track(0, 5)+track(5, 10, layer="B.Cu")
    flow = {"J1.1": 2, "J2.1": -2}
    b = Snapshot(pcb(tmp_path, parts))
    assert b.connectivity["split_nets"] == ["V"]
    assert "error" in b.solve("V", flow)
    b = Snapshot(pcb(tmp_path, parts+'(via (at 5 0)(size 1)(drill 0.4)(layers "F.Cu" "B.Cu")(net "V"))'))
    assert not b.connectivity["split_nets"]
    r = b.solve("V", flow)
    assert r["vias"][0][3] == pytest.approx(2)
    assert r["vias"][0][4]+sum(r["sheet_loss_W"].values()) == pytest.approx(r["loss_W"])


def test_no_silent_pass(tmp_path):
    obj = pad("J1", 0)+pad("J2", 10)+track(0, 10)
    b = Snapshot(pcb(tmp_path, obj+track(2, 4, net="GND")))
    assert b.connectivity["possible_shorts"]
    assert "error" in b.solve("V", {"J1.1": 1, "J2.1": -1})
    with pytest.raises(ValueError):
        b.solve("V", {"J1.1": 1})
    b = Snapshot(pcb(tmp_path, obj+'(zone (net "V")(layer "F.Cu"))'))
    assert "error" in b.solve("V", {"J1.1": 1, "J2.1": -1})


def test_cli_comparison(tmp_path, capsys):
    obj = pad("J1", 0)+pad("J2", 11)
    p = pcb(tmp_path, obj+track(0, 11))
    q = pcb(tmp_path, obj+track(0, 11, .25), "before")
    loads = tmp_path / "loads.json"
    loads.write_text('{"V":{"J1.1":1,"J2.1":-1}}')
    assert main([str(p), "--before", str(q), "--loads", str(loads), "--refine"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["change"]["results"]["V"]["loss_W"] == pytest.approx(-r["results"]["V"]["loss_W"])
    assert r["change"]["results"]["V"]["sign_reversal"] == []
    assert r["results"]["V"]["refinement"]["delta_W"] == pytest.approx(0, abs=1e-10)


def test_normalized_and_missing_terminal(tmp_path, capsys):
    p = pcb(tmp_path, pad("P1", 0)+pad("P2", 11)+track(0, 11))
    assert main([str(p), "--two-pad"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["two_pad"]["V"]["resistance_ohm"] == pytest.approx(1.72e-5*10/(.5*.035))
    assert not r["results"]
    q = pcb(tmp_path, pad("P1", 0)+track(0, 11), "missing")
    assert main([str(q), "--two-pad", "--before", str(p)]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["change"]["two_pad"]["V"]["unresolved"]
    assert r["change"]["changed_terminals"] == ["V"]


def test_stale_fill_after_foreign_edit(tmp_path, capsys):
    base = pad("J1", 0)+pad("J2", 11)+'''
      (zone (net "V") (layer "F.Cu")
        (polygon (pts (xy 0 -2)(xy 11 -2)(xy 11 2)(xy 0 2)))
        (filled_polygon (layer "F.Cu") (pts (xy 0 -.5)(xy 11 -.5)(xy 11 .5)(xy 0 .5))))'''
    p = pcb(tmp_path, base, "first")
    b = Snapshot(p)
    loads = {"J1.1": 1, "J2.1": -1}
    assert b.solve("V", loads)["loss_W"] > 0
    for layer in ("F.Cu", "B.Cu"):
        q = pcb(tmp_path, base+track(1, 10, .2, .65, layer=layer, net="other"))
        after = Snapshot(q, previous=b.saved)
        assert ("error" in after.solve("V", loads)) == (layer == "F.Cu")
    q = pcb(tmp_path, base+track(1, 10, .2, .65, net="other"))
    assert main([str(q), "--two-pad", "--before", str(p)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["connectivity"]["refill_required"] == ["V"]
    assert report["change"]["two_pad"]["V"] == {"unresolved": True}
    q = pcb(tmp_path, base, "new")
    q.with_suffix(".kicad_dru").write_text("(version 1)")
    assert "error" in Snapshot(q, previous=b.saved).solve("V", loads)


def test_blind_via_stops_on_inner_layer(tmp_path):
    def build(layer):
        parts = pad("A", 0)+pad("B", 10, layer=layer)+track(0, 5)+track(5, 10, layer=layer)
        p = pcb(tmp_path, parts+'(via blind (at 5 0)(size 1)(drill .4)(layers "F.Cu" "In1.Cu")(net "V"))')
        p.write_text(p.read_text().replace('(2 "B.Cu"', '(4 "In1.Cu" power)(6 "In2.Cu" power)(2 "B.Cu"'))
        return Snapshot(p)
    load = {"A.1": 1, "B.1": -1}
    assert build("B.Cu").connectivity["split_nets"] == ["V"]
    assert build("In1.Cu").solve("V", load)["vias"][0][3] == pytest.approx(1)


def test_summary_replays_evidence_without_board(tmp_path, capsys):
    p = pcb(tmp_path, pad("A", 0)+pad("B", 11)+track(0, 11)+pad("C", 1, 4, net="SIG")
            +pad("D", 3, 4, net="SIG"))
    loads = tmp_path / "case.json"
    loads.write_text('{"V":{"A.1":1,"B.1":-1}}')
    assert main([str(p), "--field", "--loads", str(loads)]) == 0
    report = tmp_path / "saved.json"
    report.write_text(capsys.readouterr().out)
    p.rename(tmp_path / "changed.kicad_pcb")
    assert main(["--report", str(report), "--summary", "--limit", "1"]) == 0
    short = json.loads(capsys.readouterr().out)
    assert short["findings"][0]["kind"] == "split"
    assert len(short["findings"]) == 1 and short["total"] == 2
    assert main(["--report", str(report), "--summary", "--limit", "0"]) == 0
    full = json.loads(capsys.readouterr().out)
    assert len(full["findings"]) == 2 and len(full["loads_sha256"]) == 64
    assert full["findings"][0] == short["findings"][0]
    row = full["findings"][1]
    assert row["kind"] == "loaded" and "field" not in row
    assert main(["--report", str(report), "--evidence", row["id"]]) == 0
    proof = json.loads(capsys.readouterr().out)
    assert proof["evidence"]["value"] == json.loads(report.read_text())["results"]["V"]
    with pytest.raises(SystemExit):
        main(["--report", str(report), "--summary", "--loads", str(loads)])


def test_summary_preserves_unavailable_load(tmp_path, capsys):
    p = pcb(tmp_path, pad("A", 0)+pad("B", 11)+track(0, 11))
    loads = tmp_path / "case.json"
    loads.write_text('{"V":{"A.1":2,"B.1":-1}}')
    assert main([str(p), "--loads", str(loads), "--summary"]) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["missing"] == 1 and "error" in summary["findings"][0]
    assert "loss_W" not in summary["findings"][0]


def test_loss_attribution_linear_sheet(tmp_path):
    from haslam.review.__main__ import inspect
    from haslam.review.summary import present
    # A constant-width strip from x=.5 to x=10.5. Its center 2 mm is
    # drawn twice. Rounded ends add one polygonal disk to the shared region.
    from shapely.geometry import Point
    p = pcb(tmp_path, pad("A", 0)+pad("B", 11)+track(0, 7)+track(5, 11))
    loads = {"V": {"A.1": 2, "B.1": -2}}
    report = inspect(p, loads, field=True, tracks=True)
    row = report["results"]["V"]
    layer = row["attribution"]["F.Cu"]
    cap = Point(0, 0).buffer(.25, quad_segs=12).area
    assert layer["shared_or_pour_W"]/row["loss_W"] == pytest.approx((1+cap)/5, abs=1e-6)
    assert [s["exclusive_loss_W"]/row["loss_W"] for s in layer["tracks"]] == pytest.approx(
        [(4.5*.5-cap/2)/5, (3.5*.5-cap/2)/5], abs=1e-6)
    assert present(report)["findings"][0]["highest_exclusive_loss_track"]["end_mm"] == (7., 0.)
    normal = inspect(p, loads, field=True)["results"]["V"]
    assert row["field"] == normal["field"]


def test_pour_does_not_double_track_loss(tmp_path):
    shape = '''(zone (net "V")(layer "F.Cu")
        (polygon (pts (xy 0 -1)(xy 11 -1)(xy 11 1)(xy 0 1)))
        (filled_polygon (pts (xy 0 -1)(xy 11 -1)(xy 11 1)(xy 0 1))))'''
    p = pcb(tmp_path, pad("J1", 0)+pad("J2", 11)+track(1, 10)+shape)
    row = Snapshot(p).solve("V", {"J1.1": 1, "J2.1": -1}, tracks=True)
    layer = row["attribution"]["F.Cu"]
    assert layer["tracks"][0]["exclusive_loss_W"] == 0
    assert layer["shared_or_pour_W"] == pytest.approx(row["loss_W"])


def test_width_probe_matches_editor_change_and_preserves_input(tmp_path, capsys):
    parts = pad("P1", 0)+pad("P2", 11)
    p = pcb(tmp_path, parts+track(0, 11, .25))
    before = p.read_bytes()
    loads = tmp_path / "loads.json"
    loads.write_text('{"V":{"P1.1":2,"P2.1":-2}}')
    assert main([str(p), "--loads", str(loads), "--probe-width-mm", ".25",
                 "--probe-width-mm", ".5", "--probe-width-mm", "1", "--refine"]) == 0
    row = json.loads(capsys.readouterr().out)["results"]["V"]
    skipped, mid, wide = row["width_probe"]["trials"]
    assert skipped["skipped"] == {"not_wider": 1}
    assert mid["loss_W"] == pytest.approx(row["loss_W"]/2)
    assert wide["drop_V"] == pytest.approx(row["drop_V"]/4)
    assert mid["loss_direction"] == "lower_on_both_meshes"
    assert "missing board outline" in mid["pending"]
    after = Snapshot(pcb(tmp_path, parts+track(0, 11, .5), "edited"))
    assert after.solve("V", row["injection_A"])["loss_W"] == mid["loss_W"]
    assert p.read_bytes() == before


def test_probe_guards_foreign_copper_locks_and_keepouts(tmp_path):
    from haslam.review.__main__ import inspect
    parts = pad("A", 0)+pad("B", 11)
    line = track(0, 11, .25)
    for objects, reason in [
        (line+track(2, 9, .25, .55, net="other"), "foreign_copper_or_clearance"),
        (line.replace("(segment", "(segment (locked yes)"), "locked"),
        (line+'''(zone (layer "F.Cu") (keepout (tracks not_allowed))
          (polygon (pts (xy 2 .3)(xy 9 .3)(xy 9 1)(xy 2 1))))''', "keepout"),
    ]:
        path = pcb(tmp_path, parts+objects)
        result = inspect(path, {"V": {"A.1": 1, "B.1": -1}}, widths=[1.])
        trial, = result["results"]["V"]["width_probe"]["trials"]
        assert trial["skipped"] == {reason: 1}
        assert trial["blocked"][0]["reason"] == reason
        assert "delta_W" not in trial


def test_width_direction_rejects_unphysical_gain_or_overlapping_ranges():
    from haslam.review.probe import _direction
    base = dict(loss_W=2., refinement=dict(loss_W=1.5))
    trial = dict(delta_W=-.1, loss_W=1.9, refined=dict(loss_W=1.4, delta_W=-.1))
    assert _direction(base, trial) == "unresolved_overlap"
    trial["refined"].update(loss_W=1.51, delta_W=.01)
    assert _direction(base, trial) == "unresolved_monotonicity"
