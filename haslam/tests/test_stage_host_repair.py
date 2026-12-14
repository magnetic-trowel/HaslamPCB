# SPDX-License-Identifier: GPL-3.0-or-later
from itertools import product
import numpy as np
import pytest
from haslam.stage.host_repair import plans, trial_text, via_current


def basis(rows, a):
    return dict(
        spans=[[(i, "F", "B") for i in row] for row in rows],
        transfer_A=a,
        capacity_A=[len(row) * via_current(0.4) for row in rows],
        rise_K=10,
        net="N",
        original_mm={i: 0.4 for row in rows for i in row},
    )


def test_exhaustive_minimum_and_infeasible():
    rng = np.random.default_rng(71)
    for i in range(60):
        groups = ["a", "b", "c"] if i % 2 else ["ab", "bc", "a"]
        data = basis(
            groups,
            rng.uniform(-1.3, 1.3, (3, 3)) * np.array(list(map(len, groups)))[:, None],
        )
        options = {k: (0.4, [(0.5, 1), (0.6, 3)]) for k in "abc"}
        peak = np.max(abs(data["transfer_A"]), axis=1)
        exact = []
        for combo in product([0.4, 0.5, 0.6], repeat=3):
            pick = dict(zip("abc", combo))
            if all(
                sum(via_current(pick[c]) for c in row) >= p
                for row, p in zip(groups, peak)
            ):
                exact.append(sum({0.4: 0, 0.5: 1, 0.6: 3}[d] for d in combo))
        for limit in [1, 2]:
            best = next(plans(data, options, mode="all", limit=limit), None)
            assert (best and best["cost"]) == pytest.approx(
                min(exact) if exact and min(exact) else None
            )


def test_one_common_split_and_one_edit_across_layers():
    opts = {"a": (0.4, [(0.6, 1)]), "b": (0.4, [(0.6, 1)])}
    data = basis(["a", "b"], [[1.2, 0], [0, 1.2]])
    assert not list(plans(data, opts, mode="some"))
    assert next(plans(data, opts, mode="all"))["cost"] == 2
    data = basis(["a", "b"], [[2.1, 0], [0, 2.1]])
    solutions = list(plans(data, opts, mode="some", limit=3))
    assert len(solutions) == 2 and all(s["cost"] == 1 for s in solutions)
    assert not list(plans(data, opts, mode="all"))
    assert next(plans(basis(["a", "a"], [[1.2], [1.1]]), opts, mode="all"))["cost"] == 1


def test_preserve_other_text_and_reject_stale_or_locked():
    data = basis(["a"], [[1.2]])
    text = (
        '(kicad_pcb (via (size 0.8) (drill 0.4) (net "N") (uuid "a")) (zone (net "N")))'
    )

    def edit(t, ring=0.1):
        return trial_text(t, data, dict(drills={"a": 0.6}), {"a"}, [0.6], annulus=ring)

    assert edit(text) == text.replace("drill 0.4", "drill 0.6")
    for bad in [
        text.replace("via", "via (locked yes)"),
        text.replace("0.4", "0.3"),
        text.replace('"N"', '"other"'),
        text.replace("via", "via blind"),
    ]:
        with pytest.raises(ValueError):
            edit(bad)
    with pytest.raises(ValueError):
        edit(text, 0.11)
    with pytest.raises(ValueError):
        list(plans(data, {"a": (0.3, [(0.6, 1)])}, mode="all"))


def test_recheck_demands_all_corners_and_exact_drills():
    from haslam.stage.host_repair import recheck

    data = dict(
        basis(["a", "b"], [[1.2, 0], [0, 1.2]]), corners=[{"p": 1.2}, {"q": 1.2}]
    )
    proposal = dict(drills={"a": 0.6, "b": 0.6})
    after = dict(data, original_mm=proposal["drills"])
    assert recheck(data, after, proposal) is None
    assert recheck(data, data, proposal)
    assert recheck(data, dict(after, corners=[]), proposal)
    assert (
        recheck(
            data, dict(after, original_mm={"a": 0.6, "b": 0.4}), dict(drills={"a": 0.6})
        )
        == "remaining corner overload"
    )
