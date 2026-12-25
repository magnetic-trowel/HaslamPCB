# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/haslamres/compare.py: paired comparison of stored runs without a reward for missing copper."""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import compare as C  # noqa: E402


def mod(u, opens=0):
    return dict(kind="decap", u=u, value=u, open_hops=opens)


def run(clean=True, unconnected=0, errors=0, modules=None, ev="p1", drc="d1", start=20, **kw):
    return dict(dict(status="ok", drc={drc: dict(clean=clean, unconnected=unconnected, errors=errors, start_unconnected=start)},
                     physics={ev: modules or {}}, sha=None, cpu=None, work=None, compile=None, yardstick=None, dir=""), **kw)


def crash():
    return dict(run(), status="adapter_error", drc={}, physics={})


def test_stripped_board_never_looks_better():
    """Every loop reads lower as an open straight strip than as routed copper, as on 28 of 29 real boards."""
    routed = {f"m{i}": mod(1.0 + i) for i in range(4)}
    bare = {k: mod(0.3 * m["u"], opens=1) for k, m in routed.items()}
    v, why = C.pair(run(modules=routed), run(clean=False, unconnected=9, modules=bare))
    assert v["physics"] is None and why["physics"] == "no module closed in both"
    assert v["open modules"] == (0.0, 4.0)
    # half stripped: the modules both boards close are the sum, equal here
    half = dict(routed, m0=bare["m0"], m1=bare["m1"])
    v, _ = C.pair(run(modules=routed), run(clean=False, unconnected=4, modules=half))
    assert v["physics"][0] == v["physics"][1] and v["open modules"] == (0.0, 2.0)
    assert v["detail"]["opened"] == ["m0", "m1"]


def test_module_that_lost_its_value_is_open():
    p = C.physics_pair({"a": mod(4.0), "b": mod(1.0)}, {"a": dict(kind="cell", u=None, note="x"), "b": mod(1.0)}, True, False)
    assert p["opened"] == ["a"] and p["a"] == p["b"] == 1.0
    # no value in either board: nothing was measured, nothing opened
    assert C.physics_pair({"a": mod(None)}, {"a": mod(None)}, True, True)["open_a"] == 0


def test_chain_without_open_hops_is_unknown_on_an_unfinished_board():
    ch = dict(kind="chain", u=0.5, value=1.0, open_hops=None)
    assert C.physics_pair({"c": ch}, {"c": ch}, True, True)["shared"] == 1
    p = C.physics_pair({"c": ch}, {"c": dict(ch, u=0.1)}, True, False)
    assert p["shared"] == 0 and p["unknown"] == ["c"] and p["a"] == p["b"] == 0.0


def test_mixed_physics_evaluators_are_not_compared():
    a, b = run(modules={"m": mod(1.0)}, ev="old"), run(modules={"m": mod(2.0)}, ev="new")
    v, why = C.pair(a, b)
    assert v["physics"] is None and why["physics"] == "mixed physics evaluators" and v["clean"] == (1.0, 1.0)
    both = run(modules={"m": mod(1.0)}, ev="old")
    both["physics"]["new"] = {"m": mod(1.5)}
    assert C.pair(both, b)[0]["physics"] == (1.5, 2.0)     # the one both have


def test_same_evaluator_needs_evidence():
    r = lambda ev, u: run(modules={"m": mod(u)}, ev=ev, sha="x")
    assert C.verified_same({("a", "b", 0): r("e1", 1.0), ("c", "b", 0): r("e2", 1.0)}, [["e1", "e2"]])[0] == [("e1", "e2")]
    assert C.verified_same({("a", "b", 0): r("e1", 1.0), ("c", "b", 0): r("e2", 1.1)}, [["e1", "e2"]])[0] == []
    assert C.verified_same({("a", "b", 0): r("e1", 1.0)}, [["e1", "e2"]])[0] == []


def test_failed_run_has_every_connection_open():
    v, why = C.pair(run(), crash())
    assert v["clean"] == (1.0, 0.0) and v["unconnected"] == (0.0, 20.0)
    assert v["errors"] is None and v["physics"] is None and why["physics"] == "one failed"


def _null_runs(rng, n=80):
    out = {}
    for i in range(n):
        heavy = i < 5                       # a few boards carry the variance of errors, as in the real suite
        for m in ("A", "B"):
            for t in (0, 1):
                e = rng.choice([0, 0, 0, 12]) if heavy else 0
                out[m, f"b{i}", t] = run(clean=e == 0, errors=e, unconnected=rng.choice([0, 0, 1]) if i < 20 else 0,
                                         modules={"m": mod(rng.gauss(2, .3))})
    return out


def test_family_false_positive_rate_and_incomplete(monkeypatch):
    flip, boot = C.stats.sign_flip, C.stats.bootstrap_ci
    monkeypatch.setattr(C.stats, "sign_flip", lambda d, n_perm=0, seed=0: flip(d, 600, seed))
    monkeypatch.setattr(C.stats, "bootstrap_ci", lambda d, c=None, seed=0: boot(d, c, 50, seed))
    rng = random.Random(1)
    hits = 0
    for _ in range(40):
        rs = _null_runs(rng)
        r = C.adjust([C.compare(rs, "A", "B", [f"b{i}" for i in range(80)], [0, 1])])[0]
        hits += any(e and e["verdict"] != "undecided" for e in r["endpoints"].values())
    assert hits <= 6                        # 5 % of 40 is 2; P(> 6) < 1 %
    del rs["B", "b3", 1]
    assert C.compare(rs, "A", "B", [f"b{i}" for i in range(80)], [0, 1])["missing"] == {"arm": 1}


def test_report_flags():
    rs = {("A", "b", 0): run(modules={"m": mod(1.0)}, ev="old"), ("B", "b", 0): run(modules={"m": mod(1.0)}, ev="new")}
    r = C.adjust([C.compare(rs, "A", "B", ["b", "c"], [0])])[0]
    text = "\n".join(C.report([("B", r)]))
    assert "MIXED EVALUATORS" in text and "undecided" in text
    assert C.compare(rs, "A", "B", ["b", "c"], [0])["missing"] == {"both": 1}


def test_cpu_uses_all_starts(tmp_path):
    import gzip
    import json
    j = dict(budget=dict(charged_s=10, ledger={"evaluate/kicad-drc": dict(cpu=0, child_cpu=6, charged=dict(drc_run=3))}),
             starts=[dict(charged_s=10), dict(charged_s=12)])
    with gzip.open(tmp_path / "l.gz", "wt") as f:
        f.write("log\n" + json.dumps(j) + "\n")
    assert C._budget(tmp_path / "l.gz") == (22, 0.0, 2.0)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
