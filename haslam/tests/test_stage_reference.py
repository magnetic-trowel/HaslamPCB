# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.reference and tools/research/power/reference_lane.py: the precise lane beside the search."""
import json
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
import reference_lane as RL  # noqa: E402
import search as S  # noqa: E402

from haslam.stage import front as FR  # noqa: E402
from haslam.stage import reference as RF  # noqa: E402


def test_shifts_fill_the_cell_and_give_distinct_phases_of_a_finer_mesh_and_leave_out_the_judges_position():
    sh = RF.shifts(6, 0.25)
    assert all(0 < dx < 0.25 and 0 < dy < 0.25 for dx, dy in sh) and (0.0, 0.0) not in sh
    # six distinct phases of the 0.0625 mm window mesh in x and in y (i / n steps of the board pitch give three)
    for axis in (0, 1):
        assert len({round((s[axis] % 0.0625) / 0.0625, 3) for s in sh}) == 6
    naive = [0.25 * i / 6 for i in range(6)]
    assert len({round((x % 0.0625) / 0.0625, 3) for x in naive}) == 3
    assert RF.shifts(3, 0.25) == sh[:3]                     # a longer run extends a shorter one


def _judged(trial, w, u=0.5, area=10.0, L=1.0):
    return dict(trial=trial, fidelity="full", cost_W=w, drc_excess=0, knobs=dict(n_vias=trial),
                terms={"loss.loop": w / 4, "loss.copper": w / 2}, limit_us={"overshoot": [[u, u]]},
                cell_row=dict(state="ok", L_loop_nH=L, R_loop_mohm=2 * L), quote_W=w / 3,
                quote=dict(L_nH=L * 1.2, R_mohm=2.2 * L), resources=dict(taken_mm2={"F.Cu": area}))


def _quoted(trial, q):
    return dict(trial=trial, fidelity="quote", quote_W=q, quote=dict(L_nH=1.0, R_mohm=2.0), drc_excess=0,
                knobs=dict(n_vias=trial))


def test_the_lanes_cycle_gives_half_to_quote_rejected_and_splits_the_judged_half():
    recs = [_judged(0, 1.0, 0.9), _judged(1, 2.0, 0.4), _judged(2, 3.0, 0.95), _judged(3, 2.5, 0.99)] + \
           [_quoted(i, 1.0) for i in range(4, 12)] + [dict(trial=12, fidelity="quote", quote_W=1.0, drc_excess=3)]
    c = RF.classify(recs)
    assert set(c["pick"] + c["archive"]) == {0, 1} and c["dominated"] == [2, 3]
    assert c["quote_rejected"] == list(range(4, 12))        # an illegal staged trial is not a design
    done, got = set(), []
    for step in range(8):
        cls, t = RF.next_pick(c, done, step)
        done.add(t)
        got.append((cls, t))
    kinds = [k for k, _ in got]
    assert kinds.count("quote_rejected") == 4 and kinds[1] == kinds[3] == "quote_rejected"
    assert got[0][0] == "pick" and got[2] == ("dominated", 3)            # the incumbent first, the newest dominated
    assert got[1] == ("quote_rejected", 11) and got[4][0] == "archive"   # newest first; then the other archive member
    assert {t for k, t in got if k != "quote_rejected"} == {0, 1, 2, 3}
    # an empty class passes its turn; nothing left: None
    assert RF.next_pick(dict(c, quote_rejected=[]), set(), 1)[0] == "dominated"
    assert RF.next_pick(c, set(range(12)), 0) is None


def _design(i, truth, fast, n=6, s=0.05, rng=None, lane="judge", k="L_loop", knobs=None):
    xs = [truth * (1 + rng.gauss(0, s)) for _ in range(n)]
    p = RF.summarize_shifts([{k: x} for x in xs])
    return dict(trial=i, knobs=knobs or {}, fast={lane: {k: fast}}, precise=p, sd_fast={"quote": {k: s}})


def test_noise_alone_raises_no_signal_and_a_planted_bias_is_flagged_and_refitted():
    rng = random.Random(1)
    truths = [math.exp(rng.uniform(-1, 1)) for _ in range(40)]
    quiet = RF.Tracker(fit=S._fit, prior={"W.stage": 0.05}, prior_dof=20)
    for i, t in enumerate(truths):
        assert quiet.add(_design(i, t, t * (1 + rng.gauss(0, 0.05)), rng=rng)) == []
    st = quiet.state("judge", "L_loop")
    assert abs(st["ratio"]["geomean"] - 1) < 0.03 and st["concordance"]["value"] > 0.9
    assert abs(st["concordance"]["value"] - st["concordance"]["expected"]) < 0.05     # what the noise model allows
    assert abs(quiet.noise()["L_loop"][0] - 0.05) < 0.01 and quiet.noise()["L_loop"][1] == 20 + 40 * 5

    rng = random.Random(1)
    tr = RF.Tracker(fit=S._fit, prior={"W.stage": 0.05}, prior_dof=20)
    sigs = []
    for i, t in enumerate(truths):
        bias = 1.3 if i >= 10 else 1.0                      # fast reads 30 % high from design 10 on
        sigs += tr.add(_design(i, t, t * bias * (1 + rng.gauss(0, 0.05)), rng=rng))
    first = sigs[0]
    assert first["at"] == 10 and "ratio" in first["why"] and (first["lane"], first["objective"]) == ("judge", "L_loop")
    assert first["ratio"]["last"] == 1 and first["refit"] is None      # where it began; one design is no fit yet
    done = next(s_ for s_ in sigs if s_["refit"])
    assert done["at"] == 12 and done["refit"]["from_design"] == 11 and done["refit"]["n"] == 3
    # a three-design fit is a rough correction: the lane may refine it once more as designs come in, no more
    assert [s_["at"] for s_ in sigs][:3] == [10, 11, 12] and len(sigs) <= 5
    st = tr.state("judge", "L_loop")
    assert abs(st["ratio"]["geomean"] - 1) < 0.05 and abs(math.exp(tr.corr[("judge", "L_loop")][0]) - 1 / 1.3) < 0.1


def test_concordance_sees_a_rank_reversal_the_mean_ratio_cannot():
    # fast is precise's mirror image in log space: the geometric mean ratio is 1, every pair is ordered the other way
    rng = random.Random(3)
    truths = [math.exp(x / 4 - 1) for x in range(9)]
    tr = RF.Tracker(fit=None, prior={"W.stage": 0.05}, prior_dof=20)
    sig = []
    for i, t in enumerate(truths):
        sig += tr.add(_design(i, t, truths[4] ** 2 / t, rng=rng), refit=False)
    by = {w for s in sig for w in s["why"]}
    assert "concordance" in by
    st = tr.state("judge", "L_loop")
    assert st["concordance"]["value"] == 0.0 and st["concordance"]["expected"] > 0.9
    assert st["concordance"]["mean_pair_confidence"] > 0.9


def test_concordance_scan_is_the_plain_concordance_on_every_suffix():
    fast, ref = [1.0, 3.0, 2.0, 5.0, 4.0], [1.0, 2.0, 3.0, 4.0, 5.0]
    scan = RF.concordance_scan(fast, ref, [0.05] * 5, 500)
    for row in scan:
        c, n = RF.concordance(fast[-row["last"]:], ref[-row["last"]:])
        assert row["value"] == c and row["pairs"] == n and 0 < row["p"] <= 1
    assert [r["last"] for r in scan] == [2, 3, 4, 5]


def test_vectors_of_a_judged_and_a_quoted_record():
    v = RF.judged_vector(_judged(0, 1.0, u=0.7, L=2.0))
    assert v["W.loss.loop"] == 0.25 and v["W.loss.copper"] == 0.5 and v["L_loop"] == 2.0 and v["R_loop"] == 4.0
    assert v["W.stage"] == 0.25 * __import__("haslam.stage.terms", fromlist=["x"]).K_DEV and v["u.overshoot"] == 0.7
    assert RF.quote_vector(_quoted(1, 0.2)) == {"W.total": 0.2, "L_loop": 1.0, "R_loop": 2.0}
    assert RF.noise_key("u.supply") == "u" and RF.noise_key("L_loop") == "W.stage" and FR.NOISE["u"] > 0


def test_the_search_applies_the_lanes_correction_on_top_of_its_own_fit_and_never_needs_it(tmp_path):
    assert S.reference_fit(tmp_path, "b.cell_x") is None and S.with_reference((0.1, 0.9), None) == (0.1, 0.9)
    (tmp_path / "b.cell_x.reference.json").write_text(json.dumps(dict(corrections={"quote:W.total": [0.2, 0.5]})))
    ref = S.reference_fit(tmp_path, "b.cell_x")
    a, b = S.with_reference((0.1, 0.9), ref)
    q = 0.03
    assert math.isclose(a + b * math.log(q), 0.2 + 0.5 * (0.1 + 0.9 * math.log(q)))
    (tmp_path / "b.cell_x.reference.json").write_text("{torn")
    assert S.reference_fit(tmp_path, "b.cell_x") is None
    # the spool keeps one round's quote-rejected legal boards, replaced every round
    bd = tmp_path / "w.kicad_pcb"
    bd.write_text("(kicad_pcb)")
    staged = [dict(fidelity="full", drc_excess=0, board=str(bd)), dict(drc_excess=0, board=str(bd)),
              dict(drc_excess=2, board=str(bd))]
    S.spool_staged(tmp_path, "b.cell_x", staged, [0, 1, 2])
    assert [p.name for p in (tmp_path / "b.cell_x.spool").iterdir()] == ["t1.kicad_pcb"] and "spool" in staged[1]
    S.spool_staged(tmp_path, "b.cell_x", [dict(drc_excess=0, board=str(bd))], [7])
    assert [p.name for p in (tmp_path / "b.cell_x.spool").iterdir()] == ["t7.kicad_pcb"]


def _fake_search(tmp_path, n_rounds=5):
    rng = random.Random(0)
    rows = []
    for r in range(n_rounds):
        for j in range(6):
            t = 6 * r + j
            L = math.exp(rng.uniform(-1, 1))
            rec = _judged(t, w=0.01 * L, u=rng.uniform(0.3, 1.2), area=rng.uniform(5, 20), L=L) if j < 2 else \
                dict(_quoted(t, 0.01 * L / 3), quote=dict(L_nH=1.2 * L, R_mohm=2.2 * L), true_L=L)
            rec.update(stage_s=10.0, judge_s=30.0 if j < 2 else 0.0, true_L=L)
            rows.append(rec)
    sd = tmp_path / "search"
    sd.mkdir()
    (sd / "b.cell_buck_U1.trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (sd / "b.cell_buck_U1.pareto.json").write_text(json.dumps(dict(cell="cell:buck:U1", facts={})))
    return sd, rows


def test_replay_runs_the_lane_on_its_own_clock_and_a_killed_lane_resumes(tmp_path, monkeypatch):
    sd, rows = _fake_search(tmp_path)
    by = {r["trial"]: r for r in rows}
    calls = []

    def fake_of(self, rec):
        return tmp_path / f"t{rec['trial']}.kicad_pcb", tmp_path / "drc.json", dict(source="test", seconds=1.0)

    def fake_precise(board, facts, cell_id, work, n, **kw):
        t = int(os.path.basename(board)[1:].split(".")[0])
        calls.append(t)
        rng = random.Random(t)
        L = by[t]["true_L"]
        out = RF.summarize_shifts([{"L_loop": L * (1 + rng.gauss(0, 0.02)), "R_loop": 2 * L, "W.total": 0.01 * L}
                                   for _ in range(n)])
        out["seconds"] = 100.0
        return out

    monkeypatch.setattr(RL.Boards, "__init__", lambda self, *a, **k: None)
    monkeypatch.setattr(RL.Boards, "of", fake_of)
    monkeypatch.setattr(RL, "project_files", lambda b: [])
    monkeypatch.setattr(RF, "precise", fake_precise)
    monkeypatch.setattr(RL.time, "time", iter(range(0, 10 ** 6, 50)).__next__)   # each design "takes" 50 s
    out = tmp_path / "ref"
    assert RL.main(["replay", str(sd), "b.cell_buck_U1", str(out), "--n", "4", "--max-designs", "6"]) == 0
    log = [json.loads(x) for x in open(out / "b.cell_buck_U1.reference.jsonl")]
    assert len(log) == 6 and [d["cls"] for d in log][1] == "quote_rejected"
    assert sum(d["cls"] == "quote_rejected" for d in log) == 3
    # the lane's first design is from the first round only: nothing later was visible when it was free
    assert log[0]["visible_trials"] == 6 and log[0]["trial"] < 6
    assert [d["visible_trials"] for d in log] == sorted(d["visible_trials"] for d in log)
    assert all(d["precise"]["n"] == 4 and d["seconds"] == 50 for d in log)
    # the judge lane's fast value is the search's own call; the quote lane's goes through the search's fit of the time
    j = next(d for d in log if d["fidelity"] == "full" and d["quote_fit"])
    assert math.isclose(j["fast"]["judge"]["L_loop"], by[j["trial"]]["true_L"])
    assert math.isclose(j["fast"]["quote"]["L_loop"], by[j["trial"]]["true_L"], rel_tol=1e-6)   # 1.2 L fitted back
    rep = json.loads((out / "b.cell_buck_U1.reference.json").read_text())
    assert rep["designs"] == 6 and "L_loop" in rep["lanes"]["judge"] and rep["signals"] == []
    # resume: the six are not judged again, the lane goes on to the rest
    n0 = len(calls)
    assert RL.main(["replay", str(sd), "b.cell_buck_U1", str(out), "--n", "4", "--max-designs", "8"]) == 0
    assert len(calls) == n0 + 2 and len(open(out / "b.cell_buck_U1.reference.jsonl").readlines()) == 8
    # the report and a planted divergence on the stored log
    assert RL.main(["report", str(out), "--md", str(tmp_path / "r.md")]) == 0
    assert "| judge | L_loop |" in (tmp_path / "r.md").read_text()
    ds = RL.load_log(out / "b.cell_buck_U1.reference.jsonl")
    r = RL.plant_one(ds, "judge", "L_loop", 3.0, lambda d: True)
    assert r["flagged_after_planted"] is not None and r["flagged_after_planted"] <= 3
    assert RL.plant_one(ds, "judge", "L_loop", 1.0, lambda d: True)["flagged_after_planted"] is None
