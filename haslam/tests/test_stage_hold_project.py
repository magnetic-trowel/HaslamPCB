"""The first and every subsequent module must see the actual host project."""
from pathlib import Path
import shutil

import pytest

from haslam import module
from haslam.board import kicad_file
from haslam.stage import integrate


@ pytest.mark.parametrize("minimum,held", [(0.15, 2), (0.32, 0), (None, 0)])
def test_hold_project(tmp_path, monkeypatch, minimum, held):
    fixture = Path(__file__).parent / "data/board/fixture.kicad_pcb"
    src, dst = tmp_path / "input.kicad_pcb", tmp_path / "out.kicad_pcb"
    shutil.copyfile(fixture, src)
    extensions = [".kicad_pro", ".kicad_dru"]
    if minimum is not None:
        for ext in extensions:
            src.with_suffix(ext).write_text(fixture.with_suffix(ext).read_text().replace(
                '"min_clearance": 0.15', f'"min_clearance": {minimum}'))
    sentinels = [tmp_path / f"out.hold{i}{ext}" for i in range(3)
                 for ext in extensions + [".kicad_pcb"]]
    for path in sentinels:
        path.write_text("reserved")
    before = set(tmp_path.iterdir())
    load = kicad_file.load
    seen = []

    def checked_load(path):
        board = Path(path)
        assert board.parent.parent == tmp_path
        for ext in extensions:
            sidecar = board.with_suffix(ext)
            if minimum is None:
                assert not sidecar.exists()
            else:
                assert sidecar.read_bytes() == src.with_suffix(ext).read_bytes()
        b = load(path)
        assert b.rules.clearance == (minimum or 0.0)
        seen.append(board.name)
        return b

    def apply(cur, nxt, *args, **kwargs):
        shutil.copyfile(cur, nxt)
        return dict(zones=0, vias=0, locked=[])

    monkeypatch.setattr(kicad_file, "load", checked_load)
    monkeypatch.setattr(module, "plan", lambda *a, **kw: dict(moves={}, unmatched=[], vias_dropped=0))
    monkeypatch.setattr(module, "apply", apply)
    monkeypatch.setattr(integrate, "conflicts", lambda b, p: (
        [] if (b.rules.clearance or 0.2) <= 0.15181 else ["fixed copper clearance"]))
    modules = [(f"{i}.json", dict(source=dict(cell=str(i)), anchor=dict(ref=f"U{i}"))) for i in (1, 2)]
    report = integrate.hold(src, dst, modules, overlap_ok=True)
    assert len(report["held"]) == held
    assert len(report["skipped"]) == 2 - held
    assert len(seen) == 2 + bool(held)
    assert set(tmp_path.iterdir()) == before | {dst}
    assert all(path.read_text() == "reserved" for path in sentinels)
