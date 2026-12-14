# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.stage import operating_cases as oc


@pytest.mark.parametrize("kind,vi,vo", [("buck", 3, 5), ("boost", 5, 3), ("boost", 5, 5),
                                       ("buck", float("nan"), 3)])
def test_impossible(kind, vi, vo):
    with pytest.raises(ValueError):
        oc.check_point(kind, dict(V_in=vi, V_out=vo, I=1, f=1e6))


def test_cache_lifetime(monkeypatch):
    monkeypatch.setattr(oc.thermal, "Grid", lambda *args: object())
    board, fills = object(), {}
    mesh = oc.Mesh(board, fills)
    grid = mesh(board, fills, .2, 200)
    assert grid is mesh(board, fills, .2, 200)
    assert grid is not mesh(board, fills, .1, 200)
    assert grid is not mesh(board, fills, .2, 400)
    for args in [(object(), fills), (board, {})]:
        with pytest.raises(ValueError):
            mesh(*args, .2, 200)


def test_refill_inputs(tmp_path):
    from haslam.stage.interface import InterfaceChecks
    board = tmp_path / "test.kicad_pcb"
    board.write_bytes(b"geometry")
    key = InterfaceChecks._key(board)
    for ext in (".kicad_pro", ".kicad_dru", ".kicad_pcb"):
        board.with_suffix(ext).write_bytes(b"change")
        new = InterfaceChecks._key(board)
        assert key != new
        key = new
