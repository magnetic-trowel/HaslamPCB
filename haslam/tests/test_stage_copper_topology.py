# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.copper_topology import Window, sheet
from shapely.geometry import box
from shapely.ops import unary_union


def fork(pitch=0.1):
    outer = box(1, 2, 9, 6)
    fixed = outer - box(1.6, 2.4, 8.4, 5.6)
    return Window(
        fixed,
        box(0.5, 1, 9.5, 7) - box(3, 2.6, 7, 5.4),
        box(1, 2, 1.6, 6),
        box(8.4, 2, 9, 6),
        pitch,
        35,
        2,
        0.2,
    )


def test_fork():
    w = fork()
    # Two equal parallel strips, each 69 face intervals long and four cells wide.
    f = w.baseline
    assert f.ohms == pytest.approx(69 / 8 * 1.724e-8 / 35e-6)
    assert f.watts.sum() == pytest.approx(4 * f.ohms)
    assert f.amps[:20, 40].sum() == pytest.approx(1)
    assert w.solve(w.base).ohms == pytest.approx(
        2 * sheet(w.base, w.a, w.b, 70, 2).ohms
    )
    cut = w.base.copy()
    cut[:, 30] = False
    with pytest.raises(ValueError, match="open"):
        w.solve(cut)


def test_derivative():
    w = fork()
    x = np.where(w.base, 1.0, 0.45)
    field = w.solve(x)
    i = (16, 24)
    x[i] += 1e-5
    assert (field.ohms - w.solve(x).ohms) / 1e-5 == pytest.approx(
        field.benefit[i], rel=1e-4
    )


@pytest.mark.parametrize("method", ["density", "boundary", "uniform"])
def test_vector(method):
    w = fork()
    p = w.propose(8, method)
    assert w.design.covers(p.polygon)
    assert np.all(p.binary[w.base])
    assert p.final.ohms < w.baseline.ohms
    assert w.propose(8, method).polygon.wkb == p.polygon.wkb


def test_limits():
    w = fork()
    with pytest.raises(ValueError):
        w.propose(1e8)
    with pytest.raises(ValueError):
        w.propose(2, "unknown")


@pytest.mark.kicad
def test_zone_roundtrip(tmp_path):
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as cw
    from haslam.route.critical_recheck import fills_of

    try:
        import subprocess

        cmd = pcbnew_io.kicad_python()
        version = subprocess.check_output(
            [*cmd, "-c", "import pcbnew; print(pcbnew.Version())"], text=True
        )
        if int(version.split(".")[0]) < 10:
            pytest.skip("requires KiCad 10")
    except pcbnew_io.PcbnewError:
        pytest.skip("pcbnew unavailable")
    src = tmp_path / "src.kicad_pcb"
    src.write_text("""(kicad_pcb (version 20260206) (generator "test")
    (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
    (gr_rect (start 0 0) (end 10 8) (stroke (width 0.05) (type default)) (fill no) (layer "Edge.Cuts"))
    (footprint "test" (layer "F.Cu") (at 0 0)
      (pad "1" smd rect (at 1.3 4) (size 0.6 4) (layers "F.Cu") (net "rail"))
      (pad "2" smd rect (at 8.7 4) (size 0.6 4) (layers "F.Cu") (net "rail")))
    (segment (start 1.3 2.2) (end 8.7 2.2) (width 0.4) (layer "F.Cu") (net "rail"))
    (segment (start 1.3 5.8) (end 8.7 5.8) (width 0.4) (layer "F.Cu") (net "rail")))""")
    w = fork()
    p = w.propose(8)
    zone = p.zone(load(str(src)), "rail", "F.Cu")
    results = []
    for i in range(2):
        path = tmp_path / f"trial{i}.kicad_pcb"
        with cw.seeded_uuids(cw.uuid_seed("fork")):
            cw.append_items(src, path, zones=[zone])
        shape = unary_union(fills_of(str(path))["rail"]["F.Cu"])
        assert w.design.covers(shape)
        assert w.solve(w.mask(shape) | w.base).ohms < w.baseline.ohms
        results.append((path.read_bytes(), shape.normalize().wkb))
    assert results[0] == results[1]


def test_preserve_other_layers_and_detect_vanished_fill():
    from haslam.stage.copper_topology import refill_delta

    pad = box(0, 0, 1, 1)
    wide = box(0, 0, 2, 1)
    before = {"rail": {"F.Cu": [pad], "B.Cu": [wide]}, "return": {"F.Cu": [wide]}}
    after = {**before, "rail": {"F.Cu": [wide], "B.Cu": [wide]}}

    def delta(changes):
        return refill_delta(before, changes, "rail", "F.Cu")

    assert delta(after).area == 1
    with pytest.raises(ValueError, match="no new"):
        delta(before)
    with pytest.raises(ValueError, match="displaced"):
        delta({**after, "return": {"F.Cu": [pad]}})
    with pytest.raises(ValueError, match="displaced"):
        delta({**after, "rail": {"F.Cu": [wide]}})


def test_disconnected_island_carries_no_current():
    x = np.ones((5, 8))
    x[2] = 0
    a = np.zeros_like(x, bool)
    b = a.copy()
    a[0, 0] = b[0, -1] = True
    f = sheet(x, a, b, 18, 1)
    assert not f.watts[2:].any()
    assert not f.benefit[2:].any()
    with pytest.raises(ValueError):
        sheet(x, a, b, 0, 1)


def test_component_screen_and_threshold():
    from dataclasses import replace

    w = fork()
    split = replace(w, design=w.design - box(0.4, 3, 9.6, 5))
    for method in ("boundary", "density"):
        p = split.propose(8, method, rank_components=True)
        assert p.final.ohms <= split.propose(8, method).final.ohms + 1e-8
    with pytest.raises(ValueError):
        w.propose(8, threshold=0)
    with pytest.raises(ValueError):
        replace(w, source=w.sink)


def test_shift_priorities(tmp_path):
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as cw

    w = fork()
    p = w.propose(8, "uniform")
    text = """(kicad_pcb (version 20260206) (generator "test")
    (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
"""
    src = tmp_path / "src.kicad_pcb"
    dst = tmp_path / "trial.kicad_pcb"
    old = cw.zone_sexpr(
        "return", "B.Cu", [[(1, 1), (2, 1), (2, 2), (1, 2)]], "existing"
    )
    src.write_text(text + old + ")")
    p.write_soft(src, dst, "rail", "F.Cu")
    assert [(z.name, z.priority or 0) for z in load(str(dst)).zones] == [
        ("existing", 1),
        ("stage-topology", 0),
    ]
    assert src.read_text() == text + old + ")"
    with pytest.raises(FileExistsError):
        p.write_soft(src, dst, "rail", "F.Cu")
    src.write_text(text + old.replace("(zone", "(zone (locked yes)", 1) + ")")
    with pytest.raises(ValueError, match="protected"):
        p.write_soft(src, tmp_path / "other.kicad_pcb", "rail", "F.Cu")
