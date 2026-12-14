# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from haslam.stage import host_feeds as menu


def module(name="a"):
    return dict(name=name, cells=[name], parts={name: [0, 0]}, anchor=name,
                verification="isolated_refill", interface_complete=True, lanes=[], ports=[],
                escapes=[dict(net="rail", port=dict(current_A=2))], copper=[], vias=[], zone_objects=[])


def test_one_replacement_only():
    a, b = module(), module("b")
    pilot = dict(a, vias=[1])
    choices = list(menu.alternatives([a, b], [a, pilot, pilot, dict(b, lanes=[1])]))
    assert [c for _, c in choices] == [[], [a, b], [pilot, b], [a, choices[-1][1][1]]]
    assert choices[-1][1][1]["lanes"] == [1]
    assert list(menu.alternatives([], [a])) == [("release", [])]


@pytest.mark.parametrize("change", [dict(verification="provisional"), dict(parts={"other": []}),
                                    dict(cells=["other"]), dict(interface_complete=False),
                                    dict(escapes=[dict(net="rail", port=dict(current_A=3))])])
def test_skip_unmatched(change):
    assert len(list(menu.alternatives([module()], [dict(module(), vias=[1], **change)]))) == 2


def test_invalid_host():
    m = module()
    report = dict(placement_violations=0, final=dict(failed=0),
                  judge=dict(unconnected=0, invalid=0, counts={}),
                  stages=dict(placed=[m], final=dict(status="connected_after_refill", unauthorized_vias=0,
                              stages=[dict(stage="a", unknown_current=["return"])])))
    assert menu.check_host(report, [m]) == ["return"]
    for keys, value in [(("placement_violations",), 1), (("final","failed"), 1),
                        (("judge","invalid"), 1), (("judge","counts"), {"short": 1}),
                        (("stages","placed"), []), (("stages","placed",0,"fallback"), {"nets":["rail"]}),
                        (("stages","final","unauthorized_vias"), 1), (("stages","final","stages"), [])]:
        changed = node = deepcopy(report)
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = value
        with pytest.raises(ValueError):
            menu.check_host(changed, [m])


def test_veto():
    heat = dict(peak_rise_K=5, state="estimated", excess_K=0, outside_class_limits=False)
    path = dict(state="nominal", over_limit=False, loss_W=.01)
    row = dict(hazards=0, screens=[path], heat=[heat], loop_W=.1)
    assert menu.rank(row) == (.1, 5, .01)
    for change in [dict(heat=[]), dict(hazards=1), dict(loop_W=float("nan")),
                   dict(heat=[heat, dict(heat, excess_K=1)]), dict(failure="bad"),
                   dict(screens=[path, dict(path, over_limit=True)])]:
        assert menu.rank(dict(row, **change)) is None


@pytest.mark.parametrize("kind", ["buck", "boost"])
def test_host_paths(kind):
    from types import SimpleNamespace as NS
    cell = dict(vin="in", vout="out", gnd="g", **{"class":kind})
    pads = [NS(number=i, net=n) for i, n in enumerate(["in","g","out","g"], 1)]
    board = NS(footprints=[NS(ref="J", pads=list(pads)), NS(ref="U", pads=pads)])
    inp, out = {"U.1":-1,"U.2":1}, {"U.3":1,"U.4":-1}
    a, b = (inp, out) if kind == "boost" else (out, inp)
    ripple = {"U.2":1,"U.4":-1}
    supply, load = ("J.1","J.2"), ("J.3","J.4")
    x, y, z = menu.host_paths(board, cell, (a, b, ripple), supply, load)
    assert x | y == inp | out | {"J.1":1,"J.2":-1,"J.3":-1,"J.4":1}
    assert z == ripple and len(a) == len(b) == 2
    with pytest.raises(ValueError):
        menu.host_paths(board, cell, (a, b, ripple), load, supply)
    with pytest.raises(ValueError):
        menu.host_paths(board, cell, (a, b, {"U.1":1,"U.4":-1}), supply, load)
    board.footprints[0].pads.append(pads[0])
    with pytest.raises(ValueError):
        menu.host_paths(board, cell, (a, b, ripple), supply, load)


def test_feed_scenarios(monkeypatch):
    from haslam.stage import escape, host_widths
    monkeypatch.setattr(escape, "_current_width", lambda b, a, l: a * .5)
    c = dict(id="converter", vin="rail", **{"class": "buck"})

    def targets(load, cells=(c,)):
        return list(host_widths.feed_targets(None, cells, {"converter": load}, "F.Cu"))

    assert targets(1)[0]["full_output_width_mm"] == .5
    assert targets(dict(current_A=1, min_width_mm=.7))[0]["full_output_width_mm"] == .7
    for load in (-1, 0, True, float("nan"), dict(current_A=1, min_width_mm=-1)):
        with pytest.raises(ValueError):
            targets(load)
    with pytest.raises(ValueError):
        targets(1, [c, dict(c, id="second")])


def test_capture(tmp_path):
    source, doc = tmp_path / "board.kicad_pcb", tmp_path / "spec.json"
    source.write_text("source")
    doc.write_text("manifest")
    expected = menu.fingerprints(source, doc, tmp_path)
    source.with_suffix(".kicad_dru").write_text("changed")
    assert expected != menu.fingerprints(source, doc, tmp_path)


def test_contact_identity():
    from types import SimpleNamespace as NS
    pads = [NS(number="1", uuid=uid, x=i, y=0, layers=["F.Cu"], net="sw")
            for i, uid in enumerate(["p", "q"])]
    b = NS(footprints=[NS(uuid="f", ref="U", pads=pads)])
    row, = menu.repeated_contacts(b)
    assert row["package_tie"] == "unknown" and not row["evidence"]
    assert [c["pad_uuid"] for c in row["contacts"]] == ["p", "q"]
    pads[1].uuid = pads[0].uuid
    with pytest.raises(ValueError):
        menu.repeated_contacts(b)


def test_feed_drill_preserves_annulus_and_existing_demand():
    from haslam.elastic.model import NetSpec
    from haslam.stage.host_widths import size
    net = NetSpec("supply", .2, .2, .2, current=.1, via_drill=.3, via_size=.6)
    for drill in (.5, .4):
        row = dict(state="ready", net="supply", load_A=1, full_output_width_mm=.8, drill_mm=drill)
        size({"supply": net}, [row], [], lambda spec: .3)
        assert net.via_drill == .5 and net.via_size == .8 and net.current == .1


def test_propose_feed():
    drives = [dict(rail="vin", current_A=1.05, cell="power")]
    screen = [dict(net="supply", max_via_util=1.3, state="nominal")]
    old = {"power": dict(current_A=1.05, min_width_mm=.7), "other": .2}
    assert not menu.propose_feeds(drives, screen, {}, old, [.3])
    changed = menu.propose_feeds(drives, screen, {}, old, [.6, .3, .5])
    assert changed["power"] == dict(old["power"], drill_mm=.5)
    assert changed["other"] == .2 and "drill_mm" not in old["power"]


def test_tag_rejects_unrequested_pose():
    original = menu.tagged(module())
    changed = menu.tagged(dict(original, vias=[1]))
    assert original["variant"] != changed["variant"]
    with pytest.raises(ValueError, match="changed geometry"):
        menu.check_host(dict(final=dict(failed=0), placement_violations=0,
                             judge=dict(unconnected=0, invalid=0, counts={}),
                             stages=dict(placed=[changed])), [original])


def test_singles_distinct_and_optional():
    a, b = module(), module("b")
    pilot = dict(a, vias=[1])
    assert list(menu.choices([a, b], [pilot])) == list(menu.alternatives([a, b], [pilot]))
    assert [g for _, g in menu.choices([a, b], [pilot], singles=True) if len(g) == 1] == [[a], [b], [pilot]]


def test_planar_trials_only_for_failed_outputs(monkeypatch):
    from types import SimpleNamespace as NS
    import haslam.stage as stage
    monkeypatch.setattr(stage, "thermal_export", NS(overlay=lambda b, n, a, scale: [(n, a, scale)]), raising=False)
    drives = [{"rail": r, "from": "P", "cell": "c"} for r in ("vout", "vin", "vout")]
    s = dict(net="out", state="nominal", over_limit=True, injection={"P": 2.})
    row, = menu.planar_trials(None, drives, [s, s, dict(s, over_limit=False)], [1.5])
    assert row["zones"] == [("out", 2., 1.5)] and not row["verified"]
