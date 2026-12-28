# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep eligibility, attempted edits and realized public decisions separate."""
import csv
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

import finish8
from finish8 import check_stage, policies, public_match, score, select, sha


def test_withheld_step_or_unresolved_trial_does_not_stage():
    trial = dict(id="proposal", kind="paired")
    report = dict(board_sha256="parent", assist=dict(variants=[trial]))
    card = dict(board_sha256="parent")
    assert select(report, card) is None
    assert select(report, dict(card, trial=trial, unresolved=["missing"])) is None
    assert select(report, dict(card, trial=trial)) == trial
    with pytest.raises(ValueError, match="automatic trial"):
        select(report, dict(card, trial=dict(trial, id="second")))
    with pytest.raises(ValueError, match="decision parent"):
        select(report, dict(card, trial=trial, board_sha256="elsewhere"))


def test_rejected_trial_and_checked_rollback_are_distinct():
    chosen = dict(status="checked", choice="alternative", native_clean=True, unresolved={})
    keep = dict(first=False, public=False)
    assert policies(chosen) == dict(first=True, public=True)
    assert policies(dict(chosen, status="rejected", native_clean=False)) == keep
    for status in ("ineligible_parent","withheld","stage_failed","native_failed"):
        assert policies(dict(status=status)) == keep
    for r in (dict(choice="input"), dict(unresolved={"alternative": ["unknown"]}),
              dict(status="portfolio_failed")):
        assert policies(dict(chosen, **r)) == dict(first=True, public=False)


def test_posthoc_uses_public_second_and_binds_original_trials(tmp_path):
    variants = [dict(kind=k, id=k, edit={"width": 1}) for k in ("paired", "local", "balanced")]
    head, other, fallback = variants
    r = dict(board_sha256="x", checks_sha256="y", loads_sha256="z",
             fill_inputs_sha256="w", assist={"variants":variants})
    finish8.save(tmp_path/"request.json", r)
    direct = dict(board_sha256="x", trial=head)
    finish8.save(tmp_path/"next.json", direct)
    assert finish8.second(r, direct, tmp_path) == other
    compact = dict(board_sha256="x", trial=dict(head, without_compact_additions=fallback))
    with pytest.raises(ValueError, match="different public trials"):
        finish8.second(r, compact, tmp_path)
    finish8.save(tmp_path/"next.json", compact)
    assert finish8.second(r, compact, tmp_path) == fallback
    fallback["edit"]["width"] = 2
    with pytest.raises(ValueError, match="different variant evidence"):
        finish8.second(r, compact, tmp_path)
    assert finish8.second(r, dict(compact, unresolved=["blocked"]), tmp_path) is None


def test_penalties_count_replaced_warnings_even_when_total_is_unchanged():
    base = dict(samples={"area_mm2/S":[2.], "plate_pF/S":[.2], "land_warnings":[1]},
                land_warnings=["C1"], missing=[])
    new = dict(base, samples={**base["samples"], "area_mm2/S":[3.]}, land_warnings=["R3"])
    assert finish8.penalties(base, new) == ["area_mm2/S", "land/R3"]
    new["samples"].pop("plate_pF/S")
    assert finish8.penalties(base, new) is None


def test_stage_requires_matching_rules_even_if_receipt_agrees(tmp_path):
    parent = tmp_path/"a.kicad_pcb"
    candidate = tmp_path/"board.kicad_pcb"
    parent.write_bytes(b"a")
    parent.with_suffix(".kicad_pro").write_bytes(b"rules")
    candidate.write_bytes(b"b")
    trial = dict(id="one")
    request = dict(loads_sha256="loads", fill_inputs_sha256="design")
    receipt = dict(schema="haslam.review.staged/1", refilled=False, board=candidate.name,
                   parent_sha256=sha(parent), board_sha256=sha(candidate), variant="one",
                   loads_sha256="loads", parent_fill_inputs_sha256="design",
                   files={candidate.name:sha(candidate)})
    with pytest.raises(ValueError, match="sidecars"):
        check_stage(receipt, parent, candidate, request, trial)
    rules = candidate.with_suffix(".kicad_pro")
    rules.write_bytes(b"rules")
    receipt["files"][rules.name] = sha(rules)
    check_stage(receipt, parent, candidate, request, trial)


def test_unavailable_human_is_never_counted_as_a_win():
    r = score({}, {}, lambda a,b: {"unavailable":"overlapping bodies"})
    assert r["probe_W"] == r["drop_V"] == "unavailable" and "fine_saved_pct" not in r
    sample = lambda v: {"dc":{"0.25":{"sum_probe_loss_W":v}}}
    result = dict(probe_W="lower", drop_V="overlap", per_net={"sense":{"drop_V":"higher"}})
    r = score(sample(3), sample(4), lambda a,b: result)
    assert r["fine_saved_pct"] == 25 and r["worse_rails"] == ["sense"]


def test_export_keeps_physical_units_and_withholds_unverified_rows():
    dc = dict(sum_probe_loss_W=2.5e-3, nets={"X":{"drop_V":1e-3}, "Y":{"drop_V":6e-3}})
    stats = dict(clean=True, distinct_mesh={"X":True, "Y":True}, opens=0, errors={},
                 geometry={"feasible_2d":True}, dc={"0.5":dc, "0.25":dc})
    out = finish8.measurements(stats)
    assert out["probe_fine_uW"] == 2500 and out["worst_coarse_mV"] == 6
    for r in (dict(stats, clean=False), dict(stats, distinct_mesh={"X":None})):
        out = finish8.measurements(r)
        assert not out["dc_complete"] and out["worst_fine_mV"] is None and out["probe_coarse_uW"] is None


def test_supplement_distinguishes_emitted_trial_from_displayed_alternate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    p = Path("panel")
    p.mkdir()
    row = dict(case="demo", board="demo", title="Demo", seed=1, split="new", origin="new",
               path="", board_sha256="", layout="stock", human_loss="", human_drop="",
               eligible_human="", parent_loss="", parent_drop="", worse_rails_vs_human="")
    d = Path("posthoc/demo/stock")
    (d/"verified").mkdir(parents=True)
    board = d/"verified"/finish8.BOARD
    board.write_bytes(b"second")
    sample = dict(sum_probe_loss_W=.002, nets={"L":{"drop_V":.004}})
    stats = dict(clean=True, opens=0, errors={}, distinct_mesh={"L":True}, geometry={"feasible_2d":True},
                 refilled_sha256=sha(board), dc={"0.5":sample, "0.25":sample})
    finish8.save(d/"verified"/"stats.json", stats)
    item = dict(samples={}, land_warnings=[])
    finish8.save(d/"decision.json", {"records":{"input":item,"trial-02":item}})
    finish8.save(d/"result.json", dict(trial="option", kind="balanced", native_clean=True))
    row.update(finish8.measurements(stats), **finish8.tradeoffs(d, "trial-02"))
    with (p/"cases.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(row))
        writer.writeheader()
        writer.writerows([row, dict(row, layout="stock-first")])
    finish8.save(finish8.PRIMARY, {})
    finish8.save(p/"manifest.json", dict(comparison=sha(finish8.PRIMARY), cases=sha(p/"cases.csv")))
    comparison = dict(probe_W="lower", drop_V="lower", worse_rails=[])
    result = dict(choice="trial-02", alternative=None, status="checked", native_clean=True,
                  comparisons={"stock":comparison, "human":comparison})
    finish8.save(Path("contrast.json"), dict(first=sha(finish8.PRIMARY), rows={"demo":{"stock":result}}))
    dest = Path("supplement")
    finish8.supplement(p, dest)
    with (dest/"cases.csv").open(newline="") as stream:
        second, chosen, absent = csv.DictReader(stream)
    assert second["path"] == chosen["path"] == absent["chosen_path"]
    assert chosen["board_sha256"] == sha(dest/chosen["path"])
    assert not absent["path"] and absent["status"] == "not_offered"


def test_terminal_injections_bound_on_both_meshes():
    pins = {"J.1":1, "U.1":-1}
    net = dict(injection_A=pins, loss_W=1., drop_V=1.)
    def result(n):
        return dict(sum_probe_loss_W=1., nets={"V":n})
    r = {"dc":{"0.5":result(net), "0.25":result(net)}}
    record = {"samples":{"probe_W":[1., 1.125]}}
    assert public_match(record, r, {"V":pins}) == {"probe_W":[0., .125]}
    r["dc"]["0.25"] = result(dict(net, injection_A={"K.1":1, "U.1":-1}))
    with pytest.raises(ValueError, match="terminal currents"):
        public_match(record, r, {"V":pins})


def test_only_authorized_public_trial_reaches_editor(tmp_path, monkeypatch):
    """A negative --next must stop the pipeline even on a clean routed parent."""
    monkeypatch.chdir(tmp_path)
    key, arm = "small-211-ordinary", "stock"
    data = Path("data/small")
    data.mkdir(parents=True)
    finish8.save(data/"checks.json", {"loops":{}})
    finish8.save(data/"roles.json", {"compact":["switch"], "preserve_nets":["sense"]})
    finish8.save(data/"loads.json", {"V":{"A":1., "B":-1.}})
    source = Path("control")/key/arm
    source.mkdir(parents=True)
    pcb = source/finish8.BOARD
    pcb.write_bytes(b"pcb")
    base = dict(clean=True, input_files=finish8.files(pcb), input_sha256=sha(pcb),
                sources={x.name:sha(x) for x in data.iterdir()})
    monkeypatch.setattr(finish8, "control", lambda *args: base)
    fixture = SimpleNamespace(Snapshot=lambda f: f, mounting_faces=lambda s,c: None)
    monkeypatch.setitem(sys.modules, "editor8", fixture)
    calls = []
    def respond(exe, folder, label, *args):
        calls.append(label)
        if label == "request":
            assert "--assist" in args and "--refine" in args and "--edit" not in args
            assert args[args.index("--pitch")+1] == ".5"
            checks = finish8.read(args[args.index("--checks")+1])
            assert checks["compact_nets"] == ["switch"] and checks["preserve_nets"] == ["sense"]
            body = dict(assist=dict(variants=[dict(id="do-not-use", kind="paired")]))
        else:
            assert label == "next"
            body = dict(step="unresolved")
        return dict(wall_s=0.), dict(body, board_sha256=sha(pcb))
    monkeypatch.setattr(finish8, "invoke", respond)
    finish8.exercise(key, arm, {}, "installed", "frozen")
    assert calls == ["request", "next"]
    result = finish8.read(Path("runs")/key/arm/"result.json")
    assert result["status"] == "withheld" and result["proposals"] == 1
