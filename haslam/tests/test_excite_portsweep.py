# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.portsweep: a copper solve moved to other values of its lumped parts equals a full solve at those values."""
import math

import numpy as np
import pytest

from haslam.em import solve as ES
from haslam.excite.portsweep import Ports

F = 1e7
W0 = 2 * math.pi * F


def _rlc(r, l, c):
    return lambda w: r + 1j * w * l + 1 / (1j * w * c)


@pytest.fixture(scope="module")
def board():
    import hotloop_fixtures as H
    from haslam.board.kicad_file import load
    from haslam.excite import evaluate as E
    from haslam.em.kicad import BoardMesh
    import pathlib
    import tempfile

    def mesh(parts):
        with tempfile.TemporaryDirectory() as d:
            p = H.write_dc_board(pathlib.Path(d))
            b = load(p)
            bm = BoardMesh(str(p), E.board_window(b), 1.0, nsub=1, b=b, fills=H.dc_fills())
            for t in ("C1.1", "C1.2", "C2.1", "C2.2", "U1.1", "U1.2"):
                bm.pad(t)
            for n, z in parts.items():
                bm.m.part(f"{n}.1", f"{n}.2", name=n, zf=z)
            return bm.m
    return mesh


BASE = dict(C1=_rlc(.005, 1e-9, 1e-5), C2=_rlc(.02, 6e-10, 1e-7))
MOVED = dict(C1=_rlc(.05, 3e-10, 2e-6), C2=_rlc(.002, 2e-9, 3e-8))


@pytest.mark.parametrize("names", (["C1"], ["C1", "C2"]))
def test_moved_parts_and_a_moved_injection_equal_a_full_solve(board, names):
    was, now = {"U1.1": 1.0, "U1.2": -1.0}, {"U1.1": 1.0, "U1.2": -.7 + .2j, "C2.2": -.3 - .2j}
    shift = {k: now.get(k, 0) - was.get(k, 0) for k in now}
    m = board(BASE)
    net = ES.Network(m)
    op = ES.Operator(net)
    v0 = ES.potentials_many(m, [was], F, net=net, op=op, light=True)[0][0]
    ports = Ports(m, net, op, F, names, [shift])
    got = ports.at(v0, {n: MOVED[n](W0) for n in names}, shift)
    want = ES.potentials_many(board({**BASE, **{n: MOVED[n] for n in names}}), [now], F, light=True)[0][0]
    pads = ["U1.1", "C1.1", "C2.1"]
    diff = lambda v: np.array([v[p] - v["U1.2"] for p in pads])
    assert np.abs(diff(want) - diff(v0)).max() > .05 * np.abs(diff(want)).max()
    assert np.abs(diff(got) - diff(want)).max() < 1e-4 * np.abs(diff(want)).max()
    # nothing moved: the solution itself
    assert all(ports.at(v0, {})[p] == v0[p] for p in pads)


def test_a_small_shift_is_balanced_as_the_pattern_it_is_part_of(board):
    """1e-5 A of a pattern of 1 A that no other pad takes back is far inside the pattern's own leak; the same share of the whole pattern is not."""
    was, shift = {"U1.1": 1.0, "U1.2": -1.0}, {"C2.1": 1e-5, "C2.2": -5e-6}
    m = board(BASE)
    net = ES.Network(m)
    op = ES.Operator(net)
    v0 = ES.potentials_many(m, [was], F, net=net, op=op, light=True)[0][0]
    now = {**was, **shift}
    got, want = Ports(m, net, op, F, ["C1"], [shift]).at(v0, {}, shift), ES.potentials_many(m, [now], F, net=net, op=op, light=True)[0][0]
    assert abs((got["C2.1"] - got["C2.2"]) - (want["C2.1"] - want["C2.2"])) < 1e-4 * abs(want["C2.1"] - want["C2.2"])
    with pytest.raises(ValueError, match="1 leave an island out of balance, 0 did not converge"):
        Ports(m, net, op, F, ["C1"], [{k: 1e5 * v for k, v in shift.items()}])


def test_shifts_that_together_leave_an_island_open_are_refused(board):
    m = board(BASE)
    net = ES.Network(m)
    op = ES.Operator(net)
    v0 = ES.potentials_many(m, [{"U1.1": 1.0, "U1.2": -1.0}], F, net=net, op=op, light=True)[0][0]
    each = [{p: 9e-4} for p in ("C2.1", "C1.1", "U1.1")]
    ports = Ports(m, net, op, F, ["C1"], each, size=1.0)
    for s in each:
        ports.at(v0, {}, s)
    with pytest.raises(ValueError, match="out of balance by 0.0027 A"):
        ports.at(v0, {}, {**each[0], **each[1], **each[2]})


def test_the_measurement_of_the_passives_prices_the_evaluators_pairs(tmp_path, monkeypatch):
    """generic_passives.py: the same pairs as the evaluator's field solve, each at the evaluator's value at the typical point (a cell's peak
    current, no pair for a converter's own input pin, no overshoot from an impedance with the capacitors in it)."""
    import json
    import pathlib
    import sys
    import hotloop_fixtures as H
    monkeypatch.syspath_prepend(str(pathlib.Path(__file__).resolve().parents[2] / "tools/parts"))
    import generic_passives as T
    from haslam.excite.evaluate import evaluate
    p = str(H.write_dc_board(tmp_path))
    ev = evaluate(p, pitch=1.0, nsub=1, fills=H.dc_fills(), dc=False, log=lambda *a: None)
    want = {(h["observer"], h["source"]): h["u"] for h in ev["harms"] if h["kind"] != "overshoot"}
    real = T.BoardMesh
    monkeypatch.setattr(T, "BoardMesh", lambda *a, **k: real(*a, fills=H.dc_fills(), **k))
    out = tmp_path / "rows.json"
    monkeypatch.setattr(sys, "argv", ["generic_passives.py", p, "--pitch", "1", "--draws", "2", "--out", str(out)])
    T.main()
    got = {(r["observer"], r["source"]): r["typical"] for r in json.loads(out.read_text())}
    assert got.keys() == want.keys() and any(s.startswith("cell:") for _, s in got)
    assert {k: got[k] for k in want} == pytest.approx(want, rel=1e-3)


def test_each_source_is_held_to_its_own_leak(board):
    """The evaluator lets an island of a switching cell keep 1 % of the cell's current and 0.1 % of any other source's."""
    was = {"U1.1": 1.0, "U1.2": -1.0}
    cell, other = {"C2.1": 8e-3, "U1.2": 1e-9}, {"C2.1": 8e-4}
    m = board(BASE)
    net = ES.Network(m)
    op = ES.Operator(net)
    v0 = ES.potentials_many(m, [was], F, net=net, op=op, light=True)[0][0]
    with pytest.raises(ValueError):
        Ports(m, net, op, F, ["C1"], [cell, other])
    ports = Ports(m, net, op, F, ["C1"], [cell, other], leak=[1e-2, 1e-3], size=[1.0, 1.0])
    ports.at(v0, {}, cell, 1e-2, 1.0), ports.at(v0, {}, other, 1e-3, 1.0)
    with pytest.raises(ValueError, match="out of balance by 0.008 A"):
        ports.at(v0, {}, cell, 1e-3, 1.0)
