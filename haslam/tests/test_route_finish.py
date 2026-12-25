# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.journal (entries, dependencies, identity diff, noise, the gate) and haslam.route.finish."""
import json
from pathlib import Path

import pytest

from haslam.route import critical_write as W
from haslam.route import journal as J

HEAD = '(kicad_pcb\n\t(version 20250114)\n\t(generator "pcbnew")\n'


def _board(*items):
    return HEAD + "".join(items) + ")\n"


def _seg(uid, net, a, b, w=0.2, layer="F.Cu"):
    return W.track_sexpr(net, layer, w, a, b, uid=uid, locked=False)


def _via(uid, net, x, y):
    return W.via_sexpr(net, x, y, 0.6, 0.3, uid=uid, locked=False)


def _chain():
    """Input: A (N1) and B (N2). tails: A -> A1. taut: A1 -> A2 (builds on tails). power: a via of
    N2 where A was (builds on tails: it uses the room A left) and C widened from B (on its own)."""
    t0 = _board(_seg("A", "N1", (0, 0), (5, 0)), _seg("B", "N2", (0, 5), (5, 5)))
    t1 = _board(_seg("A1", "N1", (0, 0), (5, 0.5)), _seg("B", "N2", (0, 5), (5, 5)))
    t2 = _board(_seg("A2", "N1", (0, 0.2), (5, 0.5)), _seg("B", "N2", (0, 5), (5, 5)))
    t3 = _board(_seg("A2", "N1", (0, 0.2), (5, 0.5)), _seg("B", "N2", (0, 5), (5, 5), w=0.6),
                _via("V", "N2", 2.5, -0.3))
    jr = J.Journal(t0)
    jr.add(J.diff_entries("tails", t0, t1, {"A": "a", "A1": "a"}))
    jr.add(J.diff_entries("taut", t1, t2))
    jr.add(J.diff_entries("power", t2, t3, {"B": "B", "V": "V"}))
    return jr, (t0, t1, t2, t3)


def test_journal_entries_and_dependency_revert():
    jr, (t0, t1, t2, t3) = _chain()
    ids = {e.id for e in jr.entries}
    assert ids == {"tails:a", "taut:net:N1", "power:B", "power:V"}
    by = jr.by_id
    assert by["taut:net:N1"].deps == {"tails:a"}            # it rewrote the tail's track
    assert "tails:a" in by["power:V"].deps                  # the via sits where the old tail was
    assert by["power:B"].deps == set()                      # widened in place, on its own
    # reverting the tail takes the taut change and the via with it, not the widening
    assert jr.dependants({"tails:a"}) == {"tails:a", "taut:net:N1", "power:V"}
    assert jr.closed(ids - {"tails:a"}) == {"power:B"}
    # every kept set rebuilds a board: none = the input, all = the last pass's items
    assert set(J.items(jr.text(set()))) == {"A", "B"}
    assert set(J.items(jr.text())) == set(J.items(t3))
    assert J.items(jr.text())["B"][1] == J.items(t3)["B"][1]
    only_b = J.items(jr.text({"power:B"}))
    assert set(only_b) == {"A", "B"} and "(width 0.6)" in only_b["B"][1]
    # an output item stands for the input items it replaced
    anc = jr.ancestry()
    assert anc["A2"] == {"A"} and anc["V"] == {"power:V"}


def _rep(*viol, unconnected=0):
    return dict(violations=[dict(type=t, severity="error",
                                 items=[dict(uuid=u, description=u, pos=dict(x=x, y=y)) for u, x, y in its])
                            for t, its in viol],
                unconnected_items=[dict(items=[])] * unconnected)


def test_identity_diff_matches_rewritten_items_not_counts():
    base = _rep(("clearance", [("P", 1.0, 1.0), ("A", 1.1, 1.0)]))
    anc = {"A2": {"A"}, "V": {"power:V"}}
    # the same violation on the track that replaced A, moved a little: not new
    assert J.diff(base, _rep(("clearance", [("P", 1.0, 1.0), ("A2", 1.2, 1.1)])), anc) == []
    # same count, another violation: new (counts would have called this no worse)
    new = J.diff(base, _rep(("clearance", [("Q", 9.0, 9.0), ("V", 9.0, 9.1)])), anc)
    assert len(new) == 1 and new[0][0] == "clearance"
    assert J.judge([base], _rep(("clearance", [("Q", 9.0, 9.0), ("V", 9.0, 9.1)])), anc) == {"clearance": 1}
    # the same items further along the rewritten track: still the same violation (it moved with it)
    assert J.diff(base, _rep(("clearance", [("P", 4.0, 4.0), ("A2", 4.0, 4.0)])), anc) == []
    # but only once: a second one on the same items is new
    two = _rep(("clearance", [("P", 1.0, 1.0), ("A2", 1.2, 1.1)]), ("clearance", [("P", 4.0, 4.0), ("A2", 4.0, 4.0)]))
    assert len(J.diff(base, two, anc)) == 1 and J.diff(base, two, anc)[0][1][0][1] == (4.0, 4.0)
    # a via too close to two pads, reported against the other one: the same violation
    via = _rep(("clearance", [("VIA", 5.0, 5.0), ("PAD1", 5.4, 5.0)]))
    assert J.diff(via, _rep(("clearance", [("VIA", 5.0, 5.0), ("PAD2", 4.6, 5.0)]))) == []
    assert len(J.diff(via, _rep(("clearance", [("VIA", 9.0, 9.0), ("PAD2", 9.0, 9.0)])))) == 1
    # unconnected by count
    assert J.judge([base], _rep(("clearance", [("P", 1, 1), ("A", 1.1, 1)]), unconnected=1)) == {"unconnected": 1}


def test_noisy_type_is_judged_by_count_against_the_larger_run():
    r1 = _rep(("solder_mask_bridge", [("P1", 0, 0)]), ("solder_mask_bridge", [("P2", 5, 5)]),
              ("clearance", [("P", 1, 1)]))
    r2 = _rep(("solder_mask_bridge", [("P1", 0, 0)]), ("solder_mask_bridge", [("P3", 9, 9)]),
              ("solder_mask_bridge", [("P4", 12, 12)]), ("clearance", [("P", 1, 1)]))
    assert J.noise_types(r1, r2) == ["solder_mask_bridge"]
    out = _rep(("solder_mask_bridge", [("P7", 20, 20)]), ("solder_mask_bridge", [("P8", 30, 30)]),
               ("solder_mask_bridge", [("P9", 40, 40)]), ("clearance", [("P", 1, 1)]))
    assert J.judge([r1], out) == {"solder_mask_bridge": 3}
    assert J.judge([r1, r2], out, noise=["solder_mask_bridge"]) == {}      # 3 <= max(2, 3)
    out4 = _rep(*[("solder_mask_bridge", [(f"Q{i}", i, i)]) for i in range(4)])
    assert J.judge([r1, r2], out4, noise=["solder_mask_bridge"]) == {"solder_mask_bridge": 1}


def _fake_drc(rules):
    """A DRC stand-in: `rules` (board text -> [(type, [(uuid, x, y)])]) per call; records calls."""
    calls = []

    def run(board, out_json, timeout=900, cache=True):
        text = Path(board).read_text()
        calls.append(dict(uuids=set(J.items(text)), cache=cache))
        rep = _rep(*rules(text, len(calls)))
        Path(out_json).write_text(json.dumps(rep))
        return rep
    return run, calls


def test_gate_reverts_the_culprit_and_its_dependants_only(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def rules(text, k):
        return [("clearance", [("V", 2.5, -0.3)])] if '"V"' in text else []
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None, recover=0)
    assert g["kept"] == {"tails:a", "taut:net:N1", "power:B"}
    assert g["drc_out"]["errors"] == 0 and g["drc_runs"] == len(calls)
    # input, the full output, the noise run (no cache), the attributed board
    assert [c["cache"] for c in calls] == [True, True, False, True]
    assert set(J.items(g["text"])) == {"A2", "B"}
    # with recovery, the reverted entry is tried again once (and stays out)
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g2", drc_run=run, log=lambda *a: None)
    assert g["kept"] == {"tails:a", "taut:net:N1", "power:B"} and len(calls) == 5


def test_gate_ddmin_when_nothing_is_attributable(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def rules(text, k):
        # the widened B starves something far away, reported against items nobody changed
        return [("starved_thermal", [("PAD9", 80.0, 80.0)])] if "(width 0.6)" in text else []
    run, _ = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert "power:B" not in g["kept"] and {"tails:a", "taut:net:N1", "power:V"} <= g["kept"]
    assert g["drc_out"]["errors"] == 0 and any(r["tag"].startswith("dd") for r in g["rounds"])
    assert "starved_thermal" not in J.items(g["text"])["B"][1] and "(width 0.6)" not in g["text"]


def test_gate_noise_run_keeps_a_board_whose_only_difference_is_noise(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def rules(text, k):
        # the mask-bridge set moves between runs whatever the board
        return [("solder_mask_bridge", [(f"P{k}", 3.0 * k, 0.0)])]
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["noise"] == ["solder_mask_bridge"] and g["kept"] == set(jr.by_id) and len(calls) == 3


def test_gate_reuses_the_callers_input_report(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)
    run, calls = _fake_drc(lambda text, k: [])
    g = J.gate(src, src, jr, tmp_path / "g", base_report=_rep(), drc_run=run, log=lambda *a: None)
    assert g["drc_in_reused"] and len(calls) == 1 and g["kept"] == set(jr.by_id)


def test_finish_cache_hit(tmp_path, monkeypatch):
    from haslam.route import finish, stepcache
    monkeypatch.setenv("HASLAM_STEP_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("HASLAM_CHARGE_FILE", str(tmp_path / "charge.jsonl"))
    monkeypatch.setattr(stepcache, "kicad_version", lambda prefix: "10.0.7")
    monkeypatch.setattr("haslam.route.drc.kicad_cli", lambda: ("kicad-cli",))
    src = tmp_path / "in.kicad_pcb"
    src.write_text(_board(_seg("A", "N1", (0, 0), (5, 0))))
    runs = []

    def fake(inp, out, project, o, workdir, time_s, base_report, drc_s, log):
        runs.append(o["parts"])
        J.write(_board(_seg("A2", "N1", (0, 0), (5, 0))), out, project)
        return dict(kept=1, parts=dict(ran=list(o["parts"]), skipped={})), True
    monkeypatch.setattr(finish, "_run", fake)
    r1 = finish.run(src, tmp_path / "o1.kicad_pcb", time_s=100)
    r2 = finish.run(src, tmp_path / "o2.kicad_pcb", time_s=100)
    assert len(runs) == 1 and r1["step_cache"] == "stored" and r2["step_cache"] == "hit"
    assert (tmp_path / "o2.kicad_pcb").read_text() == (tmp_path / "o1.kicad_pcb").read_text()
    finish.run(src, tmp_path / "o3.kicad_pcb", opts=dict(parts=("taut",)), time_s=100)    # other options: a miss
    assert len(runs) == 2
    lines = [json.loads(x) for x in (tmp_path / "charge.jsonl").read_text().splitlines()]
    assert [x["hit"] for x in lines if x["step"] == "finish"] == [False, True, False]


def test_estimate_skips_power_copper_when_the_reserve_is_short(tmp_path):
    from haslam.route import finish
    src = tmp_path / "b.kicad_pcb"
    src.write_text(HEAD + "".join("\t(footprint\n\t\t(pad \"1\")\n\t)\n" for _ in range(2000)) + ")\n")
    est = finish.estimate(src)
    assert est["taut"] > est["tails"] and est["power"] > 0 and est["total"] > est["taut"] + est["gate"]


@pytest.mark.kicad
def test_finish_end_to_end_on_a_fixture_board(tmp_path):
    from haslam.board import pcbnew_io
    if not pcbnew_io.available():
        pytest.skip("no Python with pcbnew")
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from test_route_taut import _detour_board
    from haslam.board.kicad_file import load
    from haslam.route import finish
    from haslam.route.arcs import track_length
    src = _detour_board(tmp_path)
    rep = finish.run(src, tmp_path / "out" / "board.kicad_pcb", workdir=tmp_path / "w", log=lambda *a: None)
    assert rep["parts"]["ran"] == list(finish.PARTS) and not rep["parts"]["failed"]
    for t, n in rep["drc_out"]["by_type"].items():
        assert n <= rep["drc_in"]["by_type"].get(t, 0)
    assert rep["drc_out"]["unconnected"] <= rep["drc_in"]["unconnected"]
    assert rep["stages"]["taut"]["kept_entries"] >= 1
    after = load(tmp_path / "out" / "board.kicad_pcb")
    assert sum(track_length(t) for t in after.tracks if t.net == "SIGA") < 15.0 + 1e-6
    # one gate: the input, the output, and only what a worse output needs
    assert rep["drc_runs"] <= 2 + len(rep["gate_rounds"])
    assert all(e["stage"] in finish.PARTS for e in rep["journal"])


def test_entries_of_one_pass_in_conflict_depend_or_merge():
    """Taut moves N2 away and N1 into the room it left: N1 depends on N2 (reverting N2 reverts N1).
    Two nets that each moved into the other's room are one entry."""
    t0 = _board(_seg("A", "N1", (0, 0), (5, 0)), _seg("B", "N2", (0, 1), (5, 1)), _seg("C", "N3", (0, 9), (5, 9)))
    t1 = _board(_seg("A2", "N1", (0, 0), (5, 1)), _seg("B2", "N2", (0, 1), (5, 2)), _seg("C2", "N3", (0, 9), (5, 8)))
    jr = J.Journal(t0, margin=0.2).add(J.diff_entries("taut", t0, t1))
    assert len(jr.entries) == 3
    assert jr.by_id["taut:net:N1"].deps == {"taut:net:N2"}
    assert jr.dependants({"taut:net:N2"}) == {"taut:net:N1", "taut:net:N2"}
    assert [e.id for e in jr.entries].index("taut:net:N2") < [e.id for e in jr.entries].index("taut:net:N1")
    # a swap: each into the other's place
    s0 = _board(_seg("A", "N1", (0, 0), (5, 0)), _seg("B", "N2", (0, 3), (5, 3)))
    s1 = _board(_seg("A2", "N1", (0, 3), (5, 3.1)), _seg("B2", "N2", (0, 0), (5, 0.1)))
    jr = J.Journal(s0, margin=0.2).add(J.diff_entries("taut", s0, s1))
    assert len(jr.entries) == 1 and jr.entries[0].net == "N1|N2"


def test_a_long_chain_of_conflicts_is_not_one_entry():
    """Twelve nets each shifted into its neighbour's room, the last into the first's: a 12-cycle,
    above MERGE_CAP, stays twelve entries in a dependency order (pumpbot built a 63-net entry)."""
    n = 12
    t0 = _board(*[_seg(f"S{i}", f"N{i}", (0, 2 * i), (5, 2 * i)) for i in range(n)])
    t1 = _board(*[_seg(f"T{i}", f"N{i}", (0, 2 * ((i + 1) % n)), (5, 2 * ((i + 1) % n) + 0.05)) for i in range(n)])
    jr = J.Journal(t0, margin=0.2).add(J.diff_entries("taut", t0, t1))
    assert len(jr.entries) == n
    pos = {e.id: k for k, e in enumerate(jr.entries)}
    assert all(pos[d] < pos[e.id] for e in jr.entries for d in e.deps)
    assert len(jr.dependants({jr.entries[-1].id})) < n


def test_reordered_board_has_the_same_items():
    jr, (t0, *_rest) = _chain()
    r = J.reordered(t0)
    assert {u: b for u, (h, b) in J.items(r).items()} == {u: b for u, (h, b) in J.items(t0).items()}


def test_gate_attributes_a_new_open(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)
    calls = []

    def run(board, out_json, timeout=900, cache=True):
        text = Path(board).read_text()
        calls.append(1)
        rep = _rep()
        if "(width 0.6)" in text:      # the widened B leaves a pad open (reported on the pad, near B)
            rep["unconnected_items"] = [dict(items=[dict(uuid="PAD1", pos=dict(x=2.0, y=5.3))])]
        Path(out_json).write_text(json.dumps(rep))
        return rep
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None, recover=0)
    assert g["kept"] == {"tails:a", "taut:net:N1", "power:V"} and g["drc_out"]["unconnected"] == 0
    assert len(calls) == 3        # input, output, attributed board (an open alone needs no noise run)


def test_gate_judges_a_check_at_kicads_error_limit_by_count(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def rules(text, k):
        off = 0 if k == 1 else 1000          # every output reports another 199 of them
        return [("track_width", [(f"T{i + off}", float(i), 0.0)]) for i in range(199)]
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["capped"] == ["track_width"] and g["kept"] == set(jr.by_id) and len(calls) == 2


def test_recovery_readmits_what_attribution_reverted_around_an_unnamed_violation(tmp_path):
    """A violation that names no changed item, 2.4 mm from everything: attribution at 2.5 mm reverts all
    four entries; re-admission brings back all but the culprit (the via), batch by batch."""
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def rules(text, k):
        return [("hole_clearance", [("PAD9", 2.5, 2.4)])] if '"V"' in text else []
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["kept"] == {"tails:a", "taut:net:N1", "power:B"}
    assert g["recovery"]["reverted"] == 4 and len(calls) <= 10


def test_readmission_splits_a_batch_by_what_kicad_names(tmp_path):
    """Five independent widenings and a via. On the full output KiCad names only a pad near the via
    (attribution reverts the via and the widenings within 1 mm); on a re-admitted batch it names the via.
    The batch clear of the pad goes on without the via in one more run (no halving), then the one near it."""
    segs0 = [_seg(f"S{i}", f"N{i}", (i, 0), (i, 4)) for i in range(5)]
    segs1 = [_seg(f"S{i}", f"N{i}", (i, 0), (i, 4), w=0.4) for i in range(5)]
    t0 = _board(*segs0)
    t1 = _board(*segs1, _via("V", "NV", 2.0, 5.5))
    jr = J.Journal(t0).add(J.diff_entries("power", t0, t1, {**{f"S{i}": f"S{i}" for i in range(5)}, "V": "V"}))
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)
    seen = []

    def rules(text, k):
        if '"V"' not in text:
            return []
        seen.append(k)
        names = "PAD7" if len(seen) <= 1 else "V"        # the full output names the pad
        return [("clearance", [(names, 2.0, 4.5)])]
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["kept"] == {f"power:S{i}" for i in range(5)}
    tags = [r["tag"] for r in g["rounds"]]
    assert g["recovery"] == dict(reverted=4, far=3, near=1)
    assert sum(t.startswith("rec") for t in tags) == 3, tags     # far batch, it without the via, the near one


def test_attribution_uses_positions_of_unnamed_violations_even_when_others_name_items(tmp_path):
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def rules(text, k):
        out = []
        if '"V"' in text:
            out.append(("clearance", [("V", 2.5, -0.3)]))
        if "(width 0.6)" in text:
            out.append(("starved_thermal", [("PAD3", 2.0, 5.4)]))     # names the pad beside widened B
        return out
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None, recover=0)
    assert g["kept"] == {"tails:a", "taut:net:N1"} and not any(r["tag"].startswith("dd") for r in g["rounds"])


def test_finish_replans_later_stages_around_reverted_earlier_ones(tmp_path, monkeypatch):
    """taut moves N1 (A -> A2), which KiCad rejects; power planned a via in the room A left, so it goes
    too. The re-plan runs power again on the gated board, which now places its via elsewhere."""
    from haslam.route import finish, drc
    t0 = _board(_seg("A", "N1", (0, 0), (5, 0)), _seg("B", "N2", (0, 5), (5, 5)))

    def fake_pass(part, src, dst, o, wd, timeout, log):
        text = Path(src).read_text()
        if part == "taut":
            new = text.replace(_seg("A", "N1", (0, 0), (5, 0)), _seg("A2", "N1", (0, 1), (5, 1)))
        else:
            via = _via("V", "N2", 2.5, 0.0) if '"A2"' in text else _via("W", "N2", 2.5, 3.0)
            new = text[:text.rstrip().rfind(")")] + via + ")\n"
        J.write(new, dst, src)
        return dict(_entries=J.diff_entries(part, text, new, {"V": "V", "W": "W"}))
    monkeypatch.setattr(finish, "_pass", fake_pass)

    def fake_drc(board, out_json, timeout=900, cache=True):
        text = Path(board).read_text()
        rep = _rep(("clearance", [("A2", 2.5, 1.0), ("PADX", 2.5, 1.3)])) if '"A2"' in text else _rep()
        Path(out_json).write_text(json.dumps(rep))
        return rep
    monkeypatch.setattr(drc, "run", fake_drc)
    src = tmp_path / "in.kicad_pcb"
    src.write_text(t0)
    rep = finish.run(src, tmp_path / "out" / "board.kicad_pcb", opts=dict(parts=("taut", "power")),
                     workdir=tmp_path / "w", log=lambda *a: None)
    out = J.items((tmp_path / "out" / "board.kicad_pcb").read_text())
    assert set(out) == {"A", "B", "W"}
    assert rep["replan"]["parts"] == ["power"] and rep["stages"]["power"]["replan_kept"] == 1
    assert rep["drc_out"]["errors"] == 0


def test_noisy_check_bound_is_the_inputs_observed_maximum(tmp_path):
    """The input reads 1 or 2 mask bridges, the output always 2: more input samples, then kept."""
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)
    n = [0]

    def rules(text, k):
        changed = '"A2"' in text
        if not changed:
            n[0] += 1
        many = changed or n[0] >= 3                     # the input's third run reads 2
        return [("solder_mask_bridge", [(f"M{k}", 1.0 * k, 9.0)])] + (
            [("solder_mask_bridge", [(f"N{k}", 1.0 * k, 19.0)])] if many else [])
    run, calls = _fake_drc(rules)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["noise"] == ["solder_mask_bridge"] and g["kept"] == set(jr.by_id)


def test_gate_keeps_the_input_when_its_drc_times_out(tmp_path):
    from haslam.route import drc
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)

    def run(*a, **k):
        raise drc.DrcError("DRC timed out after 10s")
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["kept"] == set() and g["text"] == jr.input and g["time_limited"] and "timed out" in g["gate_error"]


def test_gate_keeps_what_was_verified_when_a_later_drc_times_out(tmp_path):
    from haslam.route import drc
    jr, (t0, *_rest) = _chain()
    src = tmp_path / "in" / "board.kicad_pcb"
    src.parent.mkdir()
    src.write_text(t0)
    inner, calls = _fake_drc(lambda text, k: [("clearance", [("V", 2.5, -0.3)])] if '"V"' in text else [])

    def run(board, out, **k):                     # input, full, noise run, attributed board, then time is up
        if len(calls) >= 4:
            raise drc.DrcError("DRC timed out after 10s")
        return inner(board, out, **k)
    g = J.gate(src, src, jr, tmp_path / "g", drc_run=run, log=lambda *a: None)
    assert g["kept"] == {"tails:a", "taut:net:N1", "power:B"} and g["gate_error"] and g["time_limited"]
    assert set(J.items(g["text"])) == {"A2", "B"}


def test_finish_never_runs_past_its_time(tmp_path, monkeypatch):
    """Parts that use every second they are given, and a slow DRC: finish still ends within --time,
    keeping its safety margin, and hands each part no more than what is left less the gate."""
    import time as _t
    from haslam.route import finish, drc
    t0 = _board(_seg("A", "N1", (0, 0), (5, 0)), _seg("B", "N2", (0, 5), (5, 5)))
    given = []

    def greedy_pass(part, src, dst, o, wd, timeout, log):
        given.append((part, timeout))
        _t.sleep(min(timeout, 3.0))
        text = Path(src).read_text()
        J.write(text, dst, src)
        return dict(_entries=[])
    monkeypatch.setattr(finish, "_pass", greedy_pass)

    def slow_drc(board, out_json, timeout=900, cache=True):
        _t.sleep(min(timeout, 1.0))
        rep = _rep()
        Path(out_json).write_text(json.dumps(rep))
        return rep
    monkeypatch.setattr(drc, "run", slow_drc)
    monkeypatch.setattr(finish, "estimate", lambda b, d=None, parts=finish.PARTS: dict(
        {p: 1.0 for p in parts}, drc=1.0, gate=2.0, total=len(parts) + 7.0))
    src = tmp_path / "in.kicad_pcb"
    src.write_text(t0)
    start = _t.monotonic()
    rep = finish.run(src, tmp_path / "out" / "board.kicad_pcb", time_s=24, workdir=tmp_path / "w", log=lambda *a: None)
    took = _t.monotonic() - start
    assert took <= 24 and rep["margin_s"] == finish.safety_margin(src) > 0
    assert all(t <= 24 - rep["margin_s"] for _, t in given)
    assert rep["parts"]["ran"] and (tmp_path / "out" / "board.kicad_pcb").exists()


def test_finish_rolls_back_whole_journal_on_cross_net_failure(tmp_path, monkeypatch):
    from haslam.route import drc, electrical, finish
    _, (original, edited, *_) = _chain()
    src = tmp_path / "board.kicad_pcb"
    src.write_text(original)
    (tmp_path / "netlist.json").write_text('{"nets":[]}')
    monkeypatch.setattr(drc, "run", _fake_drc(lambda *_: [])[0])

    def change(part, src, dst, *args, **kwargs):
        J.write(edited, dst, src)
        return dict(_entries=J.diff_entries(part, original, edited, {"A": "a", "A1": "a"}))

    def judge(self, path, seconds, copper_from=None):
        return dict(nets={"N1", "N2"}, fail=[] if path.read_text() == original else ["N2"])

    monkeypatch.setattr(finish, "_pass", change)
    monkeypatch.setattr(electrical.Gate, "measure", judge)
    rep = finish.run(src, src, opts={"parts": ["tails"], "margin": .2})
    assert rep["electrical"]["new_failures"] == ["N2"]
    assert rep["kept"] == 0 and rep["entries"] > 0
    assert not any(row["kept"] for row in rep["journal"])
    assert rep["drc_out"] == rep["drc_in"]
    assert src.read_text() == original


def test_finish_retains_verified_independent_subset(tmp_path, monkeypatch):
    from haslam.route import drc, electrical, finish
    chain, (original, *_) = _chain()
    src = tmp_path / "board.kicad_pcb"
    src.write_text(original)
    (tmp_path / "netlist.json").write_text('{"nets":[]}')
    monkeypatch.setattr(drc, "run", _fake_drc(lambda *_: [])[0])

    def judge(self, path, seconds, copper_from=None):
        return dict(nets={"N1", "N2"}, fail=["N1"] if '"A2"' in path.read_text() else [])

    def change(part, src, dst, *args, **kwargs):
        return dict(_entries=[e for e in chain.entries if e.stage == part])

    monkeypatch.setattr(finish, "_pass", change)
    monkeypatch.setattr(electrical.Gate, "measure", judge)
    rep = finish.run(src, src, opts={"parts": ["tails", "taut", "power"], "margin": .2})
    assert rep["electrical"]["accepted"] and rep["kept"] == 1
    assert [row["id"] for row in rep["journal"] if row["kept"]] == ["power:B"]
    assert set(J.items(src.read_text())) == {"A", "B"}


def _pads_board(tmp_path, n):
    src = tmp_path / f"b{n}.kicad_pcb"
    src.write_text(HEAD + "".join("\t(footprint\n\t\t(pad \"1\")\n\t)\n" for _ in range(n)) + ")\n")
    return src


def test_every_default_part_and_the_gate_have_a_fitted_need():
    from haslam.route import finish
    assert set(finish.PARTS) | {"gate"} <= set(finish.NEED)
    for coef, feature, exp_, q in finish.NEED.values():
        assert feature == "pads" and coef > 0 and 0 < exp_ < 2 and q >= 1


@pytest.mark.parametrize("pads", [10, 300, 1500, 6000])
def test_a_budget_of_finish_need_starts_every_part_that_takes_its_need(tmp_path, pads):
    """finish's own budget: with time_s = need, run()'s per-part test (the part's and the gate's fitted needs in what
    is left below the safety margin) passes for every part, each part taking its full need."""
    from haslam.route import finish
    src = _pads_board(tmp_path, pads)
    t = finish.need(src)
    from haslam.route import drc
    margin = finish.safety_margin(src)
    assert margin > 0 and margin == pytest.approx(drc.need_s(src), abs=0.05)    # one DRC at the fitted rates
    assert t - margin >= sum(finish.part_need(p, pads) for p in finish.PARTS + ("gate",)) - 0.1
    gate = finish.part_need("gate", pads)
    left = t - margin
    for p in finish.PARTS:
        assert left >= finish.part_need(p, pads) + gate, (p, left)
        left -= finish.part_need(p, pads)
    assert finish.can_start(src, finish.PARTS, t)
    for p in finish.PARTS:          # a caller running one part (the joint loop's power copper) gives need(src, (p,))
        one = finish.need(src, (p,))
        assert one - margin >= finish.part_need(p, pads) + gate - 0.1 and finish.can_start(src, (p,), one)
    assert finish.need(_pads_board(tmp_path, pads * 2)) > t       # grows with the board


def test_the_finish_command_runs_the_parts_an_attempt_runs(tmp_path, monkeypatch):
    """`haslam.route.cli finish` without --parts, as haslam.route.portfolio and restart.py --finish call it on the board
    they keep, runs finish.PARTS like bridge.route's own finish: it had a list of its own without planes and
    return_vias, so a portfolio's kept board got neither."""
    from haslam.route import bridge, cli, finish, portfolio
    seen = []
    monkeypatch.setattr(finish, "run", lambda board, out, **kw: seen.append(tuple(kw["opts"]["parts"])) or {})
    monkeypatch.setattr("haslam.board_hazards.finish", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_start_run", lambda *a: None)       # the process's own clock stays as it is

    def start(argv, **kw):              # the portfolio's own command line, run in this process
        cli.main(argv[3:])
        raise RuntimeError("started")
    monkeypatch.setattr(portfolio.proc, "start", start)
    import time
    with pytest.raises(RuntimeError, match="started"):
        portfolio.finish_pass("haslam.route.cli", "in", dict(k=0, out="kept", rank=(0, 0)), tmp_path / "out", tmp_path,
                              time.monotonic() + 100, None, log=lambda m: None)
    assert seen == [tuple(bridge.finish_parts(dict(finish=True)))] == [finish.PARTS]
    cli.main(["finish", "in", "b", str(tmp_path / "o"), "--parts", "power,trim"])
    assert seen[1] == ("power", "trim")


def test_restart_estimates_the_parts_finish_runs():
    """tools/haslamres/restart.py (stdlib only) repeats the size estimate of the default parts for its report."""
    import importlib.util
    from haslam.route import finish
    f = Path(__file__).resolve().parents[2] / "tools" / "haslamres" / "restart.py"
    spec = importlib.util.spec_from_file_location("restart_finish_coef", f)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.FINISH_COEF == pytest.approx([sum(finish.COEF[p][i] for p in finish.PARTS) for i in (0, 1)])


def test_a_part_without_a_fitted_row_needs_its_estimate(tmp_path):
    from haslam.route import finish
    src = _pads_board(tmp_path, 400)
    assert finish.part_need("trim", 400) == pytest.approx(finish.COEF["trim"][0] + finish.COEF["trim"][1] * 400)
    assert finish.need(src, finish.PARTS + ("trim",)) > finish.need(src)
    assert not finish.can_start(src, finish.PARTS, 5.0) and not finish.can_start(src, (), 1e6)


def test_finish_gets_its_own_need_not_what_routing_left():
    """The bridge's rules: finish's budget is its need however little routing left (the run is longer), more when
    routing left more, and never past the run's wall room; routing gives up time only where the room cannot hold
    both, and none where not even finish fits."""
    from haslam.route import bridge
    assert bridge.finish_time(300.0, -297.0, float("inf")) == 300.0        # routing overran: finish still gets its need
    assert bridge.finish_time(300.0, 32.0, float("inf")) == 300.0          # planes-ab12 owl-mainboard: 32 s left
    assert bridge.finish_time(300.0, 500.0, float("inf")) == 500.0
    assert bridge.finish_time(300.0, 0.0, 120.0) == 120.0                  # the hard deadline caps it
    assert bridge.routing_cut(1471.0, 300.0, 10 * 1471.0) == 0.0           # room for both: routing keeps its time
    assert bridge.routing_cut(1000.0, 300.0, 1100.0) == pytest.approx(200.0)
    assert bridge.routing_cut(1000.0, 300.0, 200.0) == 0.0                 # not even finish fits: routing first


def test_finish_need_follows_the_attempts_parts(tmp_path):
    from haslam.route import bridge, finish
    src = _pads_board(tmp_path, 200)
    assert bridge.finish_need(src, dict(finish=True)) == finish.need(src)
    assert bridge.finish_need(src, dict(finish=True, finish_parts=["power"])) == finish.need(src, ["power"])
    assert bridge.finish_need(src, dict(finish=False)) == 0.0
    assert bridge.finish_need(src, dict(finish=False, power_copper=True)) == finish.need(src, ["power"])


def test_the_stages_after_routing_have_fitted_needs_that_grow_with_their_work():
    """The diagnosis and the repair loop's round 0 get budgets of their own (fitted rows), not fixed reservations."""
    from haslam.route import blocked, repair
    assert 0 < blocked.need_s(100, 3) < blocked.need_s(100, 30) < blocked.need_s(1500, 30)
    assert 0 < repair.round0_need(50) < repair.round0_need(500) < repair.round0_need(5000)
    # the 58 diagnoses the old 30 s reservation cut short needed 127-778 s by the fit
    assert blocked.need_s(600, 50) > 30.0


def test_the_joint_loops_power_copper_gets_finishs_own_need(tmp_path):
    """finish-budget-3: the joint loop gave power copper a separate fit (PC_NEED) that was less than finish's own
    test asked for on large boards (fastino: 310 s given, 354 s estimated, power skipped). Its budget is now finish's
    need for that part, so finish starts it."""
    from haslam.joint import stages
    from haslam.route import finish
    for pads in (40, 600, 2500):
        src = _pads_board(tmp_path, pads)
        t = stages.power_copper_need(src, ["power"])
        assert t == pytest.approx(finish.need(src, ("power",))) and finish.can_start(src, ("power",), t)
        assert stages.power_copper_need(src) == pytest.approx(finish.need(src, finish.COPPER_PARTS))


def test_a_budget_of_need_starts_the_part_however_long_the_setup_took(tmp_path, monkeypatch):
    """finish-budget-5: the joint loop gave power copper a need without finish's setup, and finish skipped it at
    "493 s left, 493 s estimated": staging had used a fraction of a second. need() now includes the setup's own fitted
    need, so a budget of need() covers setup and part. (The sleep stands for a setup at its fitted need.)"""
    import time as _t
    from haslam.route import finish, drc
    src = tmp_path / "in.kicad_pcb"
    src.write_text(_board(_seg("A", "N1", (0, 0), (5, 0))))
    ran = []

    def one_pass(part, s, dst, o, wd, timeout, log):
        ran.append(part)
        J.write(Path(s).read_text(), dst, s)
        return dict(_entries=[])
    monkeypatch.setattr(finish, "_pass", one_pass)
    stage = drc.stage_board
    first = [True]

    def slow_stage(*a, **k):
        if first[0]:
            first[0] = False
            _t.sleep(finish.part_need("setup", 1))
        return stage(*a, **k)
    monkeypatch.setattr(drc, "stage_board", slow_stage)

    def no_drc(board, out_json, timeout=900, cache=True):
        Path(out_json).write_text(json.dumps(_rep()))
        return _rep()
    monkeypatch.setattr(drc, "run", no_drc)
    rep = finish.run(src, tmp_path / "out" / "board.kicad_pcb", opts=dict(parts=("power",)),
                     time_s=finish.need(src, ("power",)), workdir=tmp_path / "w", log=lambda *a: None)
    assert ran == ["power"] and not rep["parts"]["skipped"]


def test_finish_wall_need_scales_its_need_by_the_measured_rates(tmp_path, monkeypatch):
    """Routing keeps finish's need in wall seconds: its DRC margin at the wall per charged second of the run's DRCs
    (drc.wall_rate, as drc.wall_need_s), the rest at the wall per counted second measured since routing began."""
    from haslam import budget
    from haslam.route import bridge, drc, finish
    src = _pads_board(tmp_path, 600)
    need = finish.need(src)
    margin = finish.safety_margin(src)
    monkeypatch.setattr(budget, "wall_rate", lambda mark=None, min_s=0.0: 3.4)
    monkeypatch.setattr(drc, "wall_rate", lambda: 10.0)
    f = bridge.finish_wall_need(src, need, budget.mark())
    assert f() == pytest.approx((need - margin) * 3.4 + margin * 10.0)
