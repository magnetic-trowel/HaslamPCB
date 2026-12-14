# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from haslam.stage import exploration as ex
from haslam.stage.host_portfolio import neighbors, Portfolio
from test_stage_exploration import stage, fine, trap, run


def test_neighbor_obligations():
    before = {"return": {"top": [1], "back": [2]}, "other": {"top": [3]}}
    after = {"output": {"top": [1]}}

    def diff(old, new, target):
        assert target == "output" and ("top", "output") in new
        return [dict(layer=k, net=n, lost_mm2=1.0) for k, n in old]

    def review(pair, net, rows, record):
        record.update(qualified=net in pair)

    check = neighbors(lambda pair: (before, after, "output"), diff, review)
    r = {}
    assert check(["other"], r) == "unresolved displaced net return"
    assert len(r["affected"]["return"]) == 2 and not r["retained"]
    assert check(["return", "other"], r) is None and r["qualified"]
    with pytest.raises(ValueError):
        neighbors(lambda pair: ({}, after, "output"), diff, review)([], {})


def test_counterexample_changes_order_but_never_replaces_a_check():
    calls = []

    def cheap(pair, row):
        calls.append("cheap")
        row.update(retained=True, qualified=True)
        pair[0].clear()

    def costly(pair, row):
        assert pair[0]
        calls.append("costly")
        if pair[1] < 2:
            return "overload"
        row.update(retained=True, qualified=True)

    check = Portfolio({"a": 1, "b": 1.1}, dict(a=cheap, b=costly))
    for i in range(3):
        row = {}
        assert check((stage(), i), row) == ("b: overload" if i < 2 else None)
        assert row["retained"] == (i == 2)
    assert calls == ["cheap", "costly", "costly", "costly", "cheap"]


def test_required_evidence():
    with pytest.raises(ValueError):
        Portfolio(dict(a=1, b=1), dict(a=fine))

    def incomplete(pair, row):
        row.update(retained=True, qualified=1)

    check = Portfolio(dict(a=1), dict(a=incomplete))
    winner, log = run(host_check=check)
    assert winner[1] == 0
    assert log[-1]["rejection"] == "a: missing host evidence"


def test_redirect_reaches_distinct_repair_before_third_wall():
    def menu(pair):
        return [("launch", ("out",), i, None) for i in range(3)] + [
            ("grow", ("other",), 1, None)
        ]

    def evaluate(pair, move, i, row):
        if move[0] == "launch":
            row["blocked"] = ["out", "out"]
            raise ValueError("walled")
        return trap((pair[0], 1), move, i, row)

    def attempt(policy):
        return ex.search(
            (stage(), 0),
            evaluate,
            [],
            3,
            lambda: False,
            fine,
            config=ex.Config(policy=policy),
            context="fixed",
            options_for=menu,
        )

    assert attempt("beam")[0][1] == 0
    winner, log = attempt("conflict")
    assert log[0]["recurring_walls"] is None
    assert log[1]["recurring_walls"] == ["out"]
    assert winner[1] == 2


def test_alternate_parent_not_starved():
    def menu(pair):
        return [("grow", (n,), 1, None) for n in ("a", "b", "c")]

    def evaluate(pair, move, i, row):
        if pair[1] == "a":
            raise ValueError("dead end")
        m, p = trap((pair[0], int(pair[1] == "b")), move, i, row)
        if move[1][0] == "b" and not pair[1]:
            m["thermal"]["peak_rise_K"] += 1
        return m, move[1][0] if not pair[1] else "won"

    def attempt(policy):
        return ex.search(
            (stage(), 0),
            evaluate,
            [],
            4,
            lambda: False,
            fine,
            config=ex.Config(policy=policy),
            context="fixed",
            options_for=menu,
        )

    assert attempt("beam")[0][1] == 0
    assert attempt("conflict")[0][1] == "won"


def test_width_first_requires_path_headroom():
    m = stage()
    path = m["output_stress"]["results"][0]
    path.update(
        over_limit=True,
        port_width_mm=0.2,
        full_output_width_mm=0.5,
        rise_K=2.0,
        rise_delta_K=0.2,
        max_via_util=0.8,
    )
    nets = (path["net"],)
    menu = [("neck", nets, 1, None), ("launch", nets, 1, {}), ("flare", nets, 1, None)]

    def order():
        return ex.throat_first(ex.snapshot(0, (m, 0), ()), menu)

    assert order() == [menu[0], menu[2], menu[1]]
    path.update(max_via_util=1.01)
    assert order() == menu
    path.update(max_via_util=1, rise_K=9.9)
    assert order() == menu


def test_exact_terminal_grid_preserves_requested_spacing_and_limits():
    from haslam.physics import copper_sheet as sheet
    from shapely.geometry import box
    import numpy as np

    poly = box(0, 0, 16, 10)
    capped = sheet._triangles(poly, 0.1)
    exact = sheet._triangles(poly, 0.1, exact_pitch=True)
    assert len(exact) > len(capped)
    assert np.allclose(exact * 10, np.rint(exact * 10))
    with pytest.raises(sheet.Unsupported, match="exact sheet grid"):
        sheet._triangles(poly, 0.01, exact_pitch=True)
    with pytest.raises(sheet.Unsupported, match="mesh size limit"):
        sheet._triangles(poly, 0.05, exact_pitch=True)
    with pytest.raises(ValueError):
        ex.Config(exact_terminals=1)


def test_exact_mode_must_refine_both_original_terminals():
    from haslam.stage import terminal_guard

    a, b = stage(), stage()
    for m in [a, b]:
        m["output_stress"]["results"][0]["cases"][0].update(nodes=300)

    def solve(i, k, row, case, pitch):
        assert pitch == 0.125
        return dict(case, coarse_nodes=200, nodes=300 + i)

    assert (
        terminal_guard.check(a, b, solve, {}, exact_pitch=True)
        == "no refinement over original terminal"
    )
    a["output_stress"]["results"][0]["cases"][0]["nodes"] = 250
    assert terminal_guard.check(a, b, solve, {}, exact_pitch=True) is None
