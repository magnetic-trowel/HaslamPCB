# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.board.ref_labels: reference and value labels moved off pads after placement, nothing else touched."""
import re
import shutil
from types import SimpleNamespace

import pytest
from shapely.geometry import box

from haslam.board import pcbnew_io
from haslam.board import ref_labels as L
from haslam.board.kicad_file import load

U = "00000000-0000-0000-0000-00000000{:04d}".format


def _fp(n, ref, x, y, rot=0, label=(0, 0), locked=False, side="F"):
    m = {"F": "", "B": " (justify mirror)"}[side]
    return (f'\t(footprint "X:R" {"(locked yes) " if locked else ""}(layer "{side}.Cu") (uuid "{U(n)}") (at {x} {y} {rot})\n'
            f'(property "Reference" "{ref}" (at {label[0]} {label[1]} {rot}) (layer "{side}.SilkS") (uuid "{U(n + 1)}") '
            f'(effects (font (size 1 1) (thickness 0.15)){m}))\n'
            f'(property "Value" "10k" (at 0 2 {rot}) (layer "{side}.Fab") (uuid "{U(n + 2)}") (effects (font (size 1 1))))\n'
            f'(fp_rect (start -1.7 -0.95) (end 1.7 0.95) (stroke (width 0.05) (type solid)) (fill no) (layer "{side}.CrtYd") '
            f'(uuid "{U(n + 3)}"))\n'
            + "".join(f'(pad "{i + 1}" smd rect (at {px} 0 {rot}) (size 1 1.4) (layers "{side}.Cu" "{side}.Mask") '
                      f'(net "N{i}") (uuid "{U(n + 4 + i)}"))\n' for i, px in enumerate((-0.9, 0.9))) + ")\n")


def _write(d, *fps, size=20):
    p = d / "b.kicad_pcb"
    p.write_text('(kicad_pcb (version 20260206) (generator "pcbnew") (general (thickness 1.6)) (paper "A4") '
                 '(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (5 "F.SilkS" user) (7 "B.SilkS" user) (25 "Edge.Cuts" user) '
                 '(1 "F.Mask" user) (3 "B.Mask" user) (31 "F.CrtYd" user) (29 "B.CrtYd" user) (35 "F.Fab" user) '
                 '(33 "B.Fab" user)) (setup)\n'
                 f'(gr_rect (start 0 0) (end {size} {size}) (stroke (width 0.1) (type default)) (fill no) '
                 f'(layer "Edge.Cuts") (uuid "{U(9999)}"))\n' + "".join(fps) + ")\n")
    return p


W, H = 2.0, 1.0


def _shapes(path):
    """text_shapes without KiCad: each silkscreen reference a W x H box centred on its anchor, upright."""
    from haslam.board import transform as T
    t = path.read_text()
    out = []
    for fp in load(path).footprints:
        a, b, name = next(v for v in L._blocks(t)[fp.uuid].values() if v[2] == "Reference")
        u, v, ang = (float(g or 0) for g in L._AT.search(t, a, b).groups())
        x, y = T.rotate(u, v, fp.rot)
        w, h = (W, H) if round(ang) % 180 == 0 else (H, W)
        x, y = x + fp.x, y + fp.y
        out.append(dict(owner=fp.uuid, uuid=fp.uuid[:-4] + f"{int(fp.uuid[-4:]) + 1:04d}", text=fp.ref,
                        layer=re.search(r'\(layer "([FB])', t[a:b]).group(1) + ".Silkscreen",
                        polys=[[[(x - w / 2, y - h / 2), (x + w / 2, y - h / 2), (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)]]]))
    return dict(texts=out)


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(pcbnew_io, "text_shapes", _shapes)


def _boxes(p):
    return {t["text"]: box(*L._bounds(t["polys"])) for t in _shapes(p)["texts"]}


def _pads(p):
    from haslam.route.critical_recheck import pad_poly
    return [pad_poly(f, q) for f in load(p).footprints for q in f.pads]


@pytest.mark.parametrize("rot,side", [(0, "F"), (90, "F"), (180, "F"), (37, "F"), (0, "B"), (90, "B")])
def test_a_label_on_its_own_pads_moves_beside_the_part(tmp_path, fake, rot, side):
    p = _write(tmp_path, _fp(100, "R1", 10, 10, rot, side=side))
    before = p.read_text()
    rep = L.tidy(p, log=lambda *_: None)
    assert (rep["conflicts"], rep["moved"], rep["stuck"], rep["reverted"]) == (1, 1, [], [])
    lab = _boxes(p)["R1"]
    assert not any(lab.intersects(g) for g in _pads(p))
    assert lab.distance(box(10, 10, 10, 10)) < 3                 # beside its part, not somewhere on the board
    # only the reference's place and angle changed
    strip = lambda s: re.sub(r'(\(property "Reference" "R1" )\(at [^)]*\)', r"\1", s)     # noqa: E731
    assert strip(p.read_text()) == strip(before) and p.read_text() != before


def test_a_clear_label_and_a_locked_part_are_left_alone(tmp_path, fake):
    p = _write(tmp_path, _fp(100, "R1", 5, 10, label=(0, -1.7)), _fp(200, "R2", 15, 10, locked=True))
    before = p.read_text()
    assert L.tidy(p, log=lambda *_: None)["conflicts"] == 0
    assert p.read_text() == before


def test_labels_keep_off_each_other_the_edge_and_other_parts(tmp_path, fake):
    fps = [_fp(100 + 10 * i, f"R{i}", 2.2 + 3.6 * (i % 5), 1.2 + 3.4 * (i // 5)) for i in range(20)]
    p = _write(tmp_path, *fps)
    rep = L.tidy(p, log=lambda *_: None)
    assert rep["moved"] == 20
    b, pads = _boxes(p), _pads(p)
    labs = list(b.values())
    assert not any(x.intersects(y) for i, x in enumerate(labs) for y in labs[:i] + pads)
    assert all(box(0, 0, 20, 20).covers(x) for x in labs)
    own = {f.ref: box(f.x - 1.7, f.y - .95, f.x + 1.7, f.y + .95) for f in load(p).footprints}
    for r, x in b.items():
        assert min(own, key=lambda q: x.distance(own[q])) == r or x.distance(own[r]) <= min(
            x.distance(g) for g in own.values()) + 1e-9


def test_a_label_with_no_free_spot_stays_and_is_named(tmp_path, fake):
    p = _write(tmp_path, _fp(100, "R1", 1.75, 1.0), size=2)
    before = p.read_text()
    rep = L.tidy(p, log=lambda *_: None)
    assert rep["stuck"] == ["R1 Reference"] and rep["moved"] == 0 and p.read_text() == before


def test_a_label_not_drawn_as_computed_goes_back(tmp_path, monkeypatch):
    p = _write(tmp_path, _fp(100, "R1", 10, 10))
    before, first = p.read_text(), _shapes(p)
    monkeypatch.setattr(pcbnew_io, "text_shapes", lambda path: first)
    rep = L.tidy(p, log=lambda *_: None)
    assert rep["moved"] == 0 and rep["reverted"] == [U(101)] and p.read_text() == before


def test_the_silk_clearance_is_the_largest_the_project_asks():
    dru = [dict(constraints=[dict(type="silk_clearance", min=0.1)]),
           dict(severity="ignore", constraints=[dict(type="silk_clearance", min=0.5)])]
    assert L.silk_clearance(SimpleNamespace(silk_clearance=0.05, custom=dru)) == 0.1
    assert L.silk_clearance(SimpleNamespace(silk_clearance=0.2, custom=dru)) == 0.2
    assert L.silk_clearance(SimpleNamespace(silk_clearance=0.0, custom=[])) == 0.0


@pytest.mark.skipif(not (shutil.which("kicad-cli") or __import__("os").environ.get("HASLAM_KICAD_WRAP")), reason="needs KiCad")
@pytest.mark.parametrize("rot,side", [(0, "F"), (90, "F"), (180, "F"), (270, "F"), (0, "B"), (90, "B"), (180, "B")])
def test_kicad_draws_the_label_where_it_was_computed(tmp_path, rot, side):
    p = _write(tmp_path, _fp(100, "R1", 10, 10, rot, side=side))
    rep = L.tidy(p, log=lambda *_: None)
    assert (rep["conflicts"], rep["moved"], rep["reverted"]) == (1, 1, [])
    assert L.tidy(p, log=lambda *_: None)["conflicts"] == 0
