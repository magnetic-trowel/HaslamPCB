# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the new copper choice without crediting a projection as a saved result."""
from copy import deepcopy

import pytest

from haslam.review import assist, charge, copper_followup, copper_guarded, copper_overlay, stage
from haslam.review.summary import digest, read_json
from test_review_r17copper import scene


def test_guarded_uses_reciprocal_charge_and_stages_a_distinct_copy(tmp_path, capsys):
    snapshot, loads, _, probes, report = scene(tmp_path, capsys)
    menu = report["assist"]
    options = assist.options(report)["copper_choices"]
    assert "guarded" in options and options["guarded"]["available"], menu["skipped"]
    candidate, = [v for v in menu["variants"] if v["kind"] == "guarded-copper"]
    assert options["guarded"]["id"] == candidate["id"]
    assert candidate["nets"] == ["V"]
    edit = candidate["edit"]
    view, _ = copper_overlay.build(snapshot, edit, {"V"})
    trial = view.solve("V", loads["V"], pitch=.5)
    assert trial["loss_W"] < report["results"]["V"]["loss_W"]
    test, = probes["sources"]
    levels = charge.columns([snapshot, view], test, False)[2]
    evidence, = candidate["guard_forecast"]["receivers"]
    assert evidence == next(copper_guarded._receivers(levels, test, 1))
    root = tmp_path / "staged"
    batch = copper_followup.stage_all(snapshot, report, root)
    roles = {t["role"] for t in batch["trials"]}
    assert {"width", "quiet", "combined", "balanced", "guarded"} <= roles
    assert batch["recommended"] is None
    receipt = read_json(root / "guarded/receipt.json")
    assert receipt["charge_request"] == probes and "sense" in receipt["protected_nets"]
    saved = stage.Snapshot(root / "guarded/board.kicad_pcb")
    assert saved.solve("V", loads["V"], pitch=.5)["loss_W"] == pytest.approx(trial["loss_W"], rel=.001)
    assert saved.saved.board_sha256 != snapshot.saved.board_sha256
    modified = deepcopy(report)
    g = next(v for v in modified["assist"]["variants"] if v["kind"] == "guarded-copper")
    g["guard_forecast"]["receivers"][0]["direction"] = "fabricated"
    with pytest.raises(ValueError, match="changed trial"):
        assist.options(modified)


def test_hold_only_new_option_when_charge_cannot_be_priced(tmp_path, capsys, monkeypatch):
    def refuse(*_):
        raise ValueError("test grid unsupported")
    monkeypatch.setattr(charge, "columns", refuse)
    report = scene(tmp_path, capsys)[-1]
    assert "test grid unsupported" in report["assist"]["skipped"]["guarded-copper"]
    choices = assist.options(report)["copper_choices"]
    assert not choices["guarded"]["available"] and choices["balanced"]["available"]
    assert {"combined", "balanced", "quiet"} <= {v["role"] for v in report["assist"]["followup"]["trials"]}


def test_guarded_refuses_sign_failure_even_if_average_is_positive():
    test = dict(net="rail", victims=["sensor"])
    old = dict(values={"victim_pF/sensor": [1., 1.1]}, invalid_sign=[])
    bad = dict(values={"victim_pF/sensor": [-.1, .9]}, invalid_sign=[])
    levels = [(.25, None, [old, old]), (.125, None, [old, bad])]
    with pytest.raises(ValueError, match="Unresolved projected charge"):
        list(copper_guarded._receivers(levels, test, 1))
    levels[1][2][1] = dict(old, invalid_sign=["world_pF"])
    with pytest.raises(ValueError, match="Unresolved projected charge"):
        list(copper_guarded._receivers(levels, test, 1))
    with pytest.raises(ValueError, match="paired electrostatic"):
        list(copper_guarded._receivers([levels[0], levels[0]], test, 1))


def test_guarded_requires_clean_parent_charge(monkeypatch):
    monkeypatch.setattr(charge, "issues", lambda _: ["split_nets"])
    with pytest.raises(ValueError, match="split_nets"):
        copper_guarded.propose(None, {}, {}, {}, .5, [], [{"net":"V", "victims":["quiet"]}], None)


def test_worst_receiver_outweighs_improved_dc_and_other_receivers():
    low = dict(direction="lower", before_pF=[1., 2.], projected_pF=[.5, .65])
    high = dict(direction="higher", before_pF=[1., 2.], projected_pF=[3., 3.1])
    tied = dict(direction="overlap", before_pF=[1., 2.], projected_pF=[1.6, 2.4])
    rank = copper_guarded._score
    assert rank([tied, low], .8, "test") < rank([low, high], .2, "alternate")
    assert rank([tied, low], .5, "test") < rank([tied, low], .6, "alternate")


def test_withhold_only_explicit_sign_refusals():
    spec = dict(net="rail", victims=["quiet"], reference=["ret"])
    normal = dict(values={"victim_pF/quiet": [.2, .2]}, invalid_sign=[])
    refused = dict(values={}, invalid_sign=["victim_pF/quiet", "world_pF", "reference_pF"])
    pair = [(.4, None, [normal, refused]), (.2, None, [normal, normal])]
    signs = copper_guarded._sign_holds
    assert signs([(spec, pair)], 2) == sorted(refused["invalid_sign"])
    assert not signs([(spec, pair[:1])], 2)
    assert not signs([(spec, [pair[0], pair[0]])], 2)
    assert not signs([(spec, pair)], 3)
    for malformed in (dict(values={}, invalid_sign=[]), dict(normal, invalid_sign=["unknown"]),
                      dict(normal, values={"victim_pF/quiet": [1., float("nan")]})):
        pair[1][2][1] = malformed
        assert not signs([(spec, pair)], 2)


def test_return_growth_intersects_declared_references():
    from types import SimpleNamespace
    names = ("A", "B", "G", "Q", "sense", "other", "compact")
    board = SimpleNamespace(tracks=[SimpleNamespace(uuid=n, net=n, width=.2) for n in names])
    widths = {k: .4 for k in names}
    probes = [dict(net="A", victims=["sense"], reference=["G", "Q", "B", "compact"]),
              dict(net="B", victims=["Q"], reference=["G", "A", "compact"])]
    permitted = set(names) - {"compact"}
    assert copper_guarded._return_widths(board, widths, probes, permitted) == ({"G"}, {"G": .4})
    assert not copper_guarded._return_widths(board, widths, probes + [dict(net="A")], permitted)[1]
    assert not copper_guarded._return_widths(board, widths, probes, permitted - {"G"})[1]


def test_unresolved_charge_can_only_offer_distinct_unpriced_return_widths(tmp_path, monkeypatch):
    from test_review_dc import pad, pcb, track
    import json
    edge = '(gr_rect (start -2 -2) (end 13 5) (stroke (width .05) (type default)) (fill none) (layer "Edge.Cuts"))'
    design = edge + pad("S", 5, .5, net="quiet")
    loads, widths = {}, {}
    for i, name in enumerate(("V", "return", "extra")):
        y = (-1, 2, 3.5)[i]
        design += pad("A" + name, 0, y, net=name) + pad("B" + name, 11, y, net=name)
        uid = f"0000000{i}-1234-1234-1234-123456789abc"
        design += track(0, 11, .2, y, net=name)[:-1] + f'(uuid "{uid}"))'
        loads[name] = {"A" + name + ".1": 1., "B" + name + ".1": -1.}
        widths[uid] = .35
    path = pcb(tmp_path, design)
    rules = dict(min_track_width=.13, min_clearance=.16, min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    snapshot = stage.Snapshot(path)
    checks = dict(compact_nets=[], preserve_nets=["quiet"])
    policy = dict(checks, editable_nets=list(loads), checks_sha256=digest(checks))
    results = {k: dict(snapshot.solve(k, v, pitch=.4), injection_A=v) for k, v in loads.items()}
    report = dict(guide={"policy": checks}, results=results, checks_sha256=digest(checks))
    menu = [dict(kind="joint", edit=dict(tracks=widths))]
    probes = [dict(net="V", victims=["quiet"], reference=["return"])]

    def sign_failure(copies, spec, shifted):
        held = dict(values={}, invalid_sign=["victim_pF/quiet", "world_pF", "reference_pF"])
        return None, None, [(pitch, None, [held] * len(copies)) for pitch in (.5, .25)]

    monkeypatch.setattr(charge, "columns", sign_failure)
    args = snapshot, report, loads, policy, .4, menu, probes, None
    result = copper_guarded.propose(*args)
    assert result["guard_forecast"]["status"] == "withheld"
    assert result["guard_forecast"]["receivers"] == []
    assert result["nets"] == ["return"]
    assert result["request"] == {"tracks": {list(widths)[1]: .35}}
    assert not any(k.startswith("estimated_") for k in result)
    menu.append(dict(kind="balanced-copper", edit=result["request"]))
    with pytest.raises(ValueError, match="Unresolved projected charge"):
        copper_guarded.propose(*args)
    menu.pop()
    probes[0].pop("reference")
    with pytest.raises(ValueError, match="Unresolved projected charge"):
        copper_guarded.propose(*args)
