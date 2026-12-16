"""Margin-layer shapes are board edges for KiCad's copper-to-edge clearance (at their stroke width):
the placer's exact check reports copper on or near one, and its repair moves the part off it."""
from haslam.board.kicad_file import load, margin_shapes
from haslam.place import exact as exactmod
from haslam.place.legalize import exact_check
from haslam.place.problem import Problem
from haslam.place.state import State
from haslam.stage.copper import margin_edges


def _board(tmp_path, pad_y, margin_y=5.0, edge_clearance=0.025):
    """A 20 x 20 mm board, a dashed Margin line (0.1 mm stroke) across it at y = margin_y, and one
    movable part whose 4 x 4 mm GND pad is centred at (10, pad_y)."""
    s = ['(kicad_pcb (version 20240108) (generator "pcbnew")',
         '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user) (45 "Margin" user) '
         '(39 "F.Mask" user) (49 "F.Fab" user) (47 "F.CrtYd" user))',
         f'(setup (pad_to_mask_clearance 0) (edge_clearance {edge_clearance}))', '(net 0 "")', '(net 1 "GND")']
    for a, b in (((0, 0), (20, 0)), ((20, 0), (20, 20)), ((20, 20), (0, 20)), ((0, 20), (0, 0))):
        s.append(f'(gr_line (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (stroke (width 0.05) (type solid)) '
                 '(layer "Edge.Cuts"))')
    s.append(f'(gr_line (start 2 {margin_y}) (end 18 {margin_y}) (stroke (width 0.1) (type dash)) (layer "Margin"))')
    s.append('(footprint "t:Thermal_Pad" (layer "F.Cu") (uuid "00000000-0000-4000-8000-000000000001") '
             f'(at 10 {pad_y})'
             ' (property "Reference" "HS1" (at 0 0 0) (layer "F.Fab") (uuid "00000000-0000-4000-8000-00000000ffff"))'
             ' (attr smd)'
             ' (pad "1" smd rect (at 0 0) (size 4 4) (layers "F.Cu" "F.Mask") (net 1 "GND")))')
    path = tmp_path / "margin.kicad_pcb"
    path.write_text("\n".join(s + [")"]))
    return load(path)


def _at_input(P):
    st = State(P)
    for p in P.parts:
        if p.movable:
            st.X[p.i], st.Y[p.i] = P.grid_of(p.x0, p.y0)
            st.K[p.i] = 0
    return st


def _margin_findings(P, st):
    return [v for v in exact_check(P, st) if v["type"] == "copper_edge_clearance"]


def test_margin_shapes_carry_their_stroke(tmp_path):
    b = _board(tmp_path, pad_y=12.0)
    m = margin_shapes(b)
    assert m is not None
    x0, y0, x1, y1 = m.bounds
    assert abs(y0 - 4.95) < 1e-6 and abs(y1 - 5.05) < 1e-6      # 0.1 mm line: 0.05 mm each side
    e = margin_edges(b)                                          # grown by the board's edge clearance
    assert abs(e.bounds[1] - (4.95 - 0.025)) < 1e-3


def test_pad_across_a_margin_line_is_an_edge_clearance_error(tmp_path):
    P = Problem.build(_board(tmp_path, pad_y=6.0))               # pad spans y 4..8 over the line at 5
    st = _at_input(P)
    found = _margin_findings(P, st)
    assert found and found[0]["refs"] == ["HS1"] and "Margin" in found[0]["detail"]


def test_pad_within_the_stroke_or_the_clearance_is_an_error(tmp_path):
    # pad edge at y = 5.04: off the centre line but inside its 0.1 mm stroke (KiCad: actual 0)
    P = Problem.build(_board(tmp_path, pad_y=7.04))
    assert _margin_findings(P, _at_input(P))
    # pad edge 0.2 mm past the stroke: clear of a 0.025 mm edge clearance
    P = Problem.build(_board(tmp_path, pad_y=7.25))
    assert not _margin_findings(P, _at_input(P))


def test_no_margin_check_when_the_project_waives_edge_clearance(tmp_path):
    b = _board(tmp_path, pad_y=6.0)
    b.rules.severities["copper_edge_clearance"] = "ignore"
    P = Problem.build(b, severity="board")
    assert P.margin_edges is None
    assert not _margin_findings(P, _at_input(P))


def test_repair_moves_the_part_off_the_margin_line(tmp_path):
    P = Problem.build(_board(tmp_path, pad_y=6.0))
    st = _at_input(P)
    rep = exactmod.repair(P, st, time_s=20.0)
    assert rep["end"] == 0
    assert exact_check(P, st) == []
    hs = P.parts[0]
    _, y = st.xy(hs.i)
    assert y - 2.0 >= 5.05 + 0.025 - 1e-6 or y + 2.0 <= 4.95 - 0.025 + 1e-6
