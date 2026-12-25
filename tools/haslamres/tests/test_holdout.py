# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""holdout.py: the draw, the walk down it, and the sprint's guard on the held-out suites."""
import argparse
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres as K  # noqa: E402
import holdout as H  # noqa: E402


def row(i, owner, n=20, layers=2, tags=("drc-clean",), routed=True, tracks=None):
    return dict(id=i, repo=f"https://github.com/{owner}/x", footprints=n, layers=layers, nets=n, vias=3,
                tracks=tracks if tracks is not None else int.from_bytes(i.encode(), "big"), tags=list(tags), routed=routed)


ROWS = [row("a1", "ann"), row("a2", "ann"), row("b1", "bob"), row("b2", "bob"), row("c1", "cy"), row("d1", "di", n=9),
        row("s1", "sam"), row("s2", "sam"), row("copy", "eve", tracks=5), row("orig", "zoe", tracks=5),
        row("h1", "hal", layers=6, tags=()), row("h2", "ida", n=200, tags=("bga",)), row("h3", "ann", layers=8, tags=()),
        row("h4", "joe", n=500, layers=8, tags=()), row("h5", "kim", layers=8, tags=(), routed=False)]


def test_draw_leaves_out_suites_sprint_owners_small_boards_and_copies():
    out = H.draw(ROWS, {"s1", "orig", "b2"}, {"s1"}, {"a1"})
    main = [c for c in out if c["stratum"] == "main"]
    assert {c["board"] for c in main} == {"a1", "a2", "b1", "c1"}
    assert [c["board"] for c in main if c["owner"].endswith("/ann")] == ["a2", "a1"]   # the unexposed board first
    # hard: not an owner of the main stratum (ann), not the canary's size, not unrouted
    assert {c["board"]: c["classes"] for c in out if c["stratum"] == "hard"} == {"h1": "layers6", "h2": "bga;large"}


def test_draw_is_repeatable_and_depends_on_the_seed_not_the_manifest_order():
    many = [row(f"b{i}", f"o{i % 40}") for i in range(80)]
    a = H.draw(many, set(), set(), set(), seed=1)
    assert a == H.draw(many[::-1], set(), set(), set(), seed=1)
    assert a != H.draw(many, set(), set(), set(), seed=2)


OK = dict(prepared=True, qualified=True, movable=4, connections=9, infeasible=[])


def test_walk_takes_an_owners_next_board_only_when_the_first_fails():
    cands = H.draw(ROWS, {"s1", "orig", "b2"}, {"s1"}, {"a1"})
    chosen, todo = H.walk(cands, {})
    assert chosen == {"main": [], "hard": []} and set(todo) == {"a2", "b1", "c1", "h1", "h2"}
    checks = {b: OK for b in todo} | {"a2": dict(OK, infeasible=["route:input_short"]), "h1": dict(OK, qualified=False)}
    chosen, todo = H.walk(cands, checks)
    assert todo == ["a1"] and set(chosen["hard"]) == {"h1", "h2"}   # the hard stratum needs no clean human layout
    chosen, todo = H.walk(cands, checks | {"a1": dict(OK, qualified=False)})
    assert todo == [] and set(chosen["main"]) == {"b1", "c1"}


def test_the_primary_test_uses_each_looks_boundary():
    a = {i: i < 50 for i in range(100)}
    b = {i: i < 50 or i in range(50, 57) for i in range(100)}     # 7 gained, 0 lost: exact p 0.0156
    one, two = H.primary(a, b, 1), H.primary(a, b, 2)
    assert (two["gained"], two["lost"], two["diff"]) == (7, 0, 0.07)
    assert not one["crossed"] and two["crossed"]
    assert H.primary(b, a, 2)["diff"] == -0.07
    assert H.half(list("abcde"), 1) == list("abc") and H.half(list("abcde"), 2) == list("de")


def _args(name="use-1", suite="holdout", fresh=True, skip=False):
    return argparse.Namespace(name=name, suite=suite, fresh_seeds=fresh, skip_over_cap=skip)


def test_sprint_refuses_the_held_out_boards_without_ledger_line_or_fresh_seeds(tmp_path, monkeypatch):
    ledger = tmp_path / "holdout-ledger.md"
    ledger.write_text("| 1 | use-1 | what |\nuse-2 is only mentioned\n")
    monkeypatch.setattr(K, "HOLDOUT_LEDGER", ledger)
    monkeypatch.setattr(K, "suite_file", lambda n: Path(n).with_suffix(".txt"))
    assert K.holdout_refusal(_args()) is None
    assert "no line" in K.holdout_refusal(_args(name="use-2"))
    assert "--fresh-seeds" in K.holdout_refusal(_args(fresh=False))
    assert "--skip-over-cap" in K.holdout_refusal(_args(skip=True))
    assert K.holdout_refusal(_args(suite="sprint-quality", name="x", fresh=False)) is None
    assert K.holdout_refusal(_args(suite=None, name="x", fresh=False)) is None


def test_fresh_seeds_come_from_the_name_and_reach_the_command():
    s = K.fresh_seed("use-1")
    assert s == K.fresh_seed("use-1") != K.fresh_seed("use-2") and 1000 <= s < 10 ** 8
    assert f"--seed $(( {s} + {{attempt}} )) --time" in K.control_template("staged", "c" * 40, "f0f0f0f", s)
    assert "--seed {attempt} --time" in K.control_template("staged", "c" * 40, "f0f0f0f")


def test_the_frozen_lists_match_their_table():
    d = K.SUITES_DIR
    if not (d / "holdout.txt").exists():
        pytest.skip("not frozen yet")
    cands = H.read_csv(d / "holdout-candidates.csv")
    others, owner = H.suite_ids(d), {c["board"]: c["owner"] for c in cands}
    lists = {n: H.S.read_ids(d / f"{n}.txt") for n in H.OWN}
    every = [b for ids in lists.values() for b in ids]
    assert not others & set(every)
    assert len({owner[b] for b in every}) == len(every)      # one board per owner over both strata
    assert set(every) == {c["board"] for c in cands if c["verdict"] == "drawn"}
