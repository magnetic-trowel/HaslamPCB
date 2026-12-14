# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from haslam.stage import host_feeds as menu


def module(name="a"):
    return dict(name=name, cells=[name], parts={name: [0, 0]}, anchor=name,
                verification="isolated_refill", interface_complete=True, lanes=[], ports=[],
                escapes=[dict(net="rail", port=dict(current_A=2))], copper=[], vias=[], zone_objects=[])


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


def test_feed_drill_preserves_annulus_and_existing_demand():
    from haslam.elastic.model import NetSpec
    from haslam.stage.host_widths import size
    net = NetSpec("supply", .2, .2, .2, current=.1, via_drill=.3, via_size=.6)
    for drill in (.5, .4):
        row = dict(state="ready", net="supply", load_A=1, full_output_width_mm=.8, drill_mm=drill)
        size({"supply": net}, [row], [], lambda spec: .3)
        assert net.via_drill == .5 and net.via_size == .8 and net.current == .1


def test_tag_rejects_unrequested_pose():
    original = menu.tagged(module())
    changed = menu.tagged(dict(original, vias=[1]))
    assert original["variant"] != changed["variant"]
    with pytest.raises(ValueError, match="changed geometry"):
        menu.check_host(dict(final=dict(failed=0), placement_violations=0,
                             judge=dict(unconnected=0, invalid=0, counts={}),
                             stages=dict(placed=[changed])), [original])
