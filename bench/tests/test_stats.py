# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired statistics (haslambench.stats) and the paired A/B report (report.compare)."""
import pytest

from haslambench import report, stats


def test_mcnemar_exact_matches_the_binomial():
    assert stats.mcnemar_exact(0, 0) == 1.0
    assert stats.mcnemar_exact(0, 6) == pytest.approx(2 / 64)      # 6 discordant, all one way
    assert stats.mcnemar_exact(1, 9) == pytest.approx(2 * 11 / 1024)
    assert stats.mcnemar_exact(5, 5) == 1.0


def test_sign_flip_exact_and_monte_carlo():
    assert stats.sign_flip([0, 0, 0]) == 1.0
    assert stats.sign_flip([1] * 6) == pytest.approx(2 / 64)
    p = stats.sign_flip([0.1] * 30, seed=1)                        # Monte Carlo branch (m > 16)
    assert p < 0.001
    assert stats.sign_flip([0.1, -0.1] * 15, seed=1) > 0.5
    assert stats.sign_flip([0.1] * 30, seed=1) == p                  # seeded: repeatable


def test_bootstrap_ci_clusters_and_holm():
    lo, hi = stats.bootstrap_ci([1.0] * 10)
    assert lo == hi == 1.0
    d = [1.0, 1.0, 1.0, 0.0, 0.0, 0.0]
    lo1, hi1 = stats.bootstrap_ci(d, seed=0)
    lo2, hi2 = stats.bootstrap_ci(d, clusters=["r1", "r1", "r1", "r2", "r2", "r2"], seed=0)
    assert hi2 - lo2 > hi1 - lo1                                     # two clusters: wider
    assert stats.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_cp_at_k_is_the_unbiased_estimator():
    assert stats.cp_at_k(5, 0, 1) == 0.0 and stats.cp_at_k(5, 5, 3) == 1.0
    assert stats.cp_at_k(5, 1, 1) == pytest.approx(0.2)
    assert stats.cp_at_k(5, 1, 5) == 1.0 and stats.cp_at_k(3, 1, 5) is None


def _row(adapter, bid, attempt, clean, status="ok", comp=None, vias=10, wl=100.0, repo=None):
    return dict(adapter=adapter, kind="route", id=bid, split="A", attempt=attempt, status=status, repo=repo,
                score=None if status != "ok" else dict(valid=True, clean=clean, completion=comp if comp is not None else
                                                       (1.0 if clean else 0.5), errors=0 if clean else 2,
                                                       errors_by_type={} if clean else {"clearance": 2},
                                                       unconnected=0 if clean else 3, start_unconnected=20,
                                                       track_length_mm=wl, vias=vias))


def test_compare_pairs_boards_charges_failures_and_sets_infra_aside():
    rows = []
    for i in range(12):                                   # B wins 10 boards A loses, ties on 2
        rows += [_row("A", f"b{i}", 0, i >= 10), _row("B", f"b{i}", 0, True, vias=12, wl=103.0)]
    rows.append(_row("A", "only-a", 0, True))             # B never ran it: left out, listed
    rows.append(_row("A", "fail-b", 0, True))
    rows.append(_row("B", "fail-b", 0, False, status="no_output"))  # B failed it: a loss of B
    rows.append(_row("A", "infra", 0, True))
    rows.append(_row("B", "infra", 0, False, status="score_error"))
    res = report.compare(rows, "A", "B")
    assert res["boards"] == 13 and res["infra"] == ["infra"] and res["only_a"] == ["only-a"]
    t = res["tests"]
    assert len(t["cp1"]["gained"]) == 10 and t["cp1"]["lost"] == ["fail-b"]
    assert t["cp1"]["p"] == pytest.approx(stats.mcnemar_exact(1, 10), abs=1e-4)
    assert t["cp1"]["verdict"] == "B better"
    g = res["guardrails"]
    assert g["both_clean"] == 2 and g["wl_ratio_b_over_a"] == pytest.approx(1.03)
    assert g["vias_per_connection_delta"] == pytest.approx(0.1)
    md = report.compare_markdown(res)
    assert "cp1_mean (primary)" in md and "McNemar" in md and "fail-b" in md and "1 only in A" in md


def test_compare_cp1_mean_and_cpk_over_attempts():
    rows = [_row("A", "b", 0, False), _row("A", "b", 1, True), _row("B", "b", 0, True), _row("B", "b", 1, True)]
    res = report.compare(rows, "A", "B")
    t = res["tests"]
    assert res["k"] == 2
    assert (t["cp1"]["mean_a"], t["cp1"]["mean_b"]) == (0.0, 1.0)
    assert (t["cpk"]["mean_a"], t["cpk"]["mean_b"]) == (1.0, 1.0)
    assert (t["cp1_mean"]["mean_a"], t["cp1_mean"]["mean_b"]) == (0.5, 1.0)


def test_secondary_verdict_uses_the_holm_corrected_p():
    """B loses 1 board and gains 8 of 40: cp1's raw McNemar p is 0.039, 0.117 after Holm over the three
    secondaries, so its verdict is 'no significant difference' (it used to be read off the raw p)."""
    rows = []
    for i in range(40):
        for ad, clean in (("A", i < 10), ("B", i < 9 or 10 <= i < 18)):
            rows.append(dict(adapter=ad, kind="route", id=f"b{i}", split="A", attempt=0, status="ok", repo=f"b{i}",
                             score=dict(valid=True, clean=clean, completion=1.0 if clean else 0.8,
                                        errors=0 if clean else 1, track_length_mm=10, vias=1, start_unconnected=5)))
    t = report.compare(rows, "A", "B")["tests"]
    assert t["cp1"]["p"] < 0.05 < t["cp1"]["p_holm"]
    assert t["cp1"]["verdict"] == "no significant difference"
    assert t["cp1_mean"]["p_holm"] == t["cp1_mean"]["p"]


def _null_trial(rng, repos, per):
    """No method effect: each repository moves all of its boards the same way, B up or down at random."""
    a, b, cl = {}, {}, {}
    for r in range(repos):
        s = rng.choice((1, -1))
        for k in range(per):
            bd = f"r{r}b{k}"
            cl[bd] = f"r{r}"
            moved = rng.random() < 0.5
            a[bd], b[bd] = (not moved or s < 0), (not moved or s > 0)
    return a, b, cl


def test_boards_of_one_repository_do_not_count_as_independent():
    import random
    rng = random.Random(1)
    n = 300
    by_repo = by_board = 0
    for t in range(n):
        a, b, cl = _null_trial(rng, 12, 8)
        r = stats.paired(a, b, clusters=cl, binary=True, seed=t)
        assert r["test"] == "sign-flip by cluster" and r["clusters"] == 12
        by_repo += r["p"] < 0.05
        by_board += stats.paired(a, b, binary=True, seed=t)["p"] < 0.05
    assert by_board / n > 0.2          # the board-level test rejects a true null far too often
    assert by_repo / n < 0.08          # the repository-level one holds its 5 %


def test_one_board_per_repository_keeps_the_board_level_tests():
    a = {f"b{i}": i < 3 for i in range(10)}
    b = {f"b{i}": i < 9 for i in range(10)}
    cl = {k: "repo-" + k for k in a}
    r = stats.paired(a, b, clusters=cl, binary=True)
    assert r["test"] == "mcnemar" and r["p"] == stats.paired(a, b, binary=True)["p"]
    assert stats.paired({k: float(v) for k, v in a.items()}, {k: float(v) for k, v in b.items()},
                        clusters=cl)["test"] == "sign-flip"
