# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage judged without its board: haslam.stage.alone and the search's context-free mode
(tools/research/power/search.py)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
import search as S  # noqa: E402

from haslam.stage import alone as AL  # noqa: E402


def _fp(ref, uuid, x, y, pads, w=1.0):
    ps = "".join(f'''
\t\t(pad "{n}" smd rect
\t\t\t(at {dx} 0)
\t\t\t(size 0.6 0.8)
\t\t\t(layers "F.Cu" "F.Mask" "F.Paste")
\t\t\t(net {i} "{net}")
\t\t\t(uuid "{uuid[:-2]}{k:02d}")
\t\t)''' for k, (n, dx, i, net) in enumerate(pads))
    return f'''\t(footprint "lib:{ref}"
\t\t(layer "F.Cu")
\t\t(uuid "{uuid}")
\t\t(at {x} {y})
\t\t(property "Reference" "{ref}"
\t\t\t(at 0 -1.5 0)
\t\t\t(layer "F.SilkS")
\t\t\t(uuid "{uuid[:-3]}f00")
\t\t)
\t\t(property "Value" "v"
\t\t\t(at 0 1.5 0)
\t\t\t(layer "F.Fab")
\t\t\t(uuid "{uuid[:-3]}f01")
\t\t)
\t\t(fp_rect
\t\t\t(start {-w} -0.7)
\t\t\t(end {w} 0.7)
\t\t\t(stroke (width 0.05) (type default))
\t\t\t(fill no)
\t\t\t(layer "F.CrtYd")
\t\t\t(uuid "{uuid[:-3]}f02")
\t\t){ps}
\t)
'''


U = "00000000-0000-0000-0000-0000000001{:02d}".format
BOARD = '''(kicad_pcb
\t(version 20241229)
\t(generator "pcbnew")
\t(general
\t\t(thickness 1.6)
\t)
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(25 "Edge.Cuts" user)
\t\t(31 "F.CrtYd" user)
\t)
\t(net 0 "")
\t(net 1 "VIN")
\t(net 2 "SW")
\t(net 3 "GND")
\t(net 4 "VOUT")
\t(net 5 "SIG")
''' + _fp("U1", U(1), 50, 50, [("1", -0.5, 1, "VIN"), ("2", 0.5, 2, "SW"), ("3", 0, 3, "GND")]) \
    + _fp("L1", U(2), 54, 50, [("1", -1.5, 2, "SW"), ("2", 1.5, 4, "VOUT")], w=2.0) \
    + _fp("C1", U(3), 46, 50, [("1", -0.5, 1, "VIN"), ("2", 0.5, 3, "GND")]) \
    + _fp("C2", U(4), 58, 50, [("1", -0.5, 4, "VOUT"), ("2", 0.5, 3, "GND")]) \
    + _fp("R9", U(5), 70, 60, [("1", -0.5, 5, "SIG"), ("2", 0.5, 3, "GND")]) + '''\t(segment
\t\t(start 46 50)
\t\t(end 50 50)
\t\t(width 0.3)
\t\t(layer "F.Cu")
\t\t(net 1)
\t\t(uuid "00000000-0000-0000-0000-000000000901")
\t)
\t(gr_rect
\t\t(start 40 40)
\t\t(end 80 70)
\t\t(stroke
\t\t\t(width 0.05)
\t\t\t(type default)
\t\t)
\t\t(fill no)
\t\t(layer "Edge.Cuts")
\t\t(uuid "00000000-0000-0000-0000-000000000902")
\t)
)
'''
CELL = dict(id="cell:buck:U1", kind="commutation_cell", controller=U(1), inductor=U(2), caps=[U(3)],
            output_caps=[U(4)], loop=[], switches={}, vin="VIN", sw="SW", gnd="GND", vout="VOUT")


def _board(tmp_path):
    p = tmp_path / "board.kicad_pcb"
    p.write_text(BOARD)
    return p


def test_alone_keeps_only_the_members_on_an_outline_they_cannot_reach(tmp_path):
    from haslam.board.kicad_file import load
    src = _board(tmp_path)
    rec = AL.alone(src, tmp_path / "alone.kicad_pcb", CELL, margin_max=2.0)
    b = load(tmp_path / "alone.kicad_pcb")
    assert sorted(fp.ref for fp in b.footprints) == ["C1", "C2", "L1", "U1"] == rec["members"]
    assert not b.tracks and not b.vias and not b.zones
    assert rec["removed"] == {"footprint": 1, "segment": 1, "gr_rect": 1}
    # the outline: a square around the anchor whose half side is the members laid end to end plus every gap, the margin
    x0, y0, x1, y1 = rec["outline"]
    r = rec["reach_mm"]
    assert (x0, x1) == (pytest.approx(50 - r, abs=1e-3), pytest.approx(50 + r, abs=1e-3))
    assert (y1 - y0) == pytest.approx(2 * r, abs=1e-3)
    diag = sum(2 * (w ** 2 + 0.7 ** 2) ** 0.5 for w in (1.0, 2.0, 1.0, 1.0))
    edge = float(getattr(load(src).rules, "edge_clearance", 0.0) or 0.0)
    # 4 members x the largest gap knob (3 mm) + the margin asked + the board's copper-to-edge clearance
    assert r == pytest.approx(diag + 4 * 3.0 + 2.0 + edge, abs=0.01)
    assert r == pytest.approx(AL.reach(load(src), CELL, margin_max=2.0), abs=1e-3)
    assert b.outline and b.outline[0].bounds == pytest.approx((x0, y0, x1, y1), abs=0.1)
    # nothing of the source layout decides the size: the same members elsewhere on a larger board give the same reach
    big = tmp_path / "big.kicad_pcb"
    big.write_text(BOARD.replace("(end 80 70)", "(end 300 300)"))
    assert AL.alone(big, tmp_path / "a2.kicad_pcb", CELL, margin_max=2.0)["reach_mm"] == rec["reach_mm"]


def test_alone_refuses_a_board_it_cannot_cut_exactly(tmp_path):
    src = _board(tmp_path)
    with pytest.raises(ValueError, match="members not found exactly once"):
        AL.alone(src, tmp_path / "x.kicad_pcb", dict(CELL, caps=[U(3)], output_caps=[U(4), U(99)], inductor=U(2)),
                 board=type("B", (), dict(footprints=[type("F", (), dict(uuid=U(i), ref=f"X{i}", pads=[], x=0, y=0,
                                                                         courtyard=None, body=None, rot=0, side="F",
                                                                         locked=False, graphics=[]))()
                                                      for i in (1, 2, 3, 4, 99)], stackup=None, rules=None))())


def test_outline_fitted_to_the_posed_members_never_cuts_the_copper(tmp_path):
    from haslam.board.kicad_file import load
    src = _board(tmp_path)
    dst = tmp_path / "alone.kicad_pcb"
    AL.alone(src, dst, CELL, margin_max=2.0)
    b = load(dst)
    x0, y0, x1, y1 = AL.fit_bounds(b, CELL, margin=1.5, spread=2.0)
    # members span x 45..59, y 49.3..50.7; pad = margin + spread + one copper clearance (+ edge clearance)
    assert x0 <= 45 - 3.5 and x1 >= 59 + 3.5 and y0 <= 49.3 - 3.5 and y1 >= 50.7 + 3.5
    assert x1 - x0 < 30 and y1 - y0 < 20                             # and far smaller than the unreachable outline
    for v, c in ((x0, 50), (x1, 50), (y0, 50), (y1, 50)):           # whole millimetres from the anchor's centre
        assert abs((v - c) - round(v - c)) < 1e-9
    AL.set_outline(dst, (x0, y0, x1, y1))
    assert load(dst).outline[0].bounds == pytest.approx((x0, y0, x1, y1), abs=0.1)
    (tmp_path / "two.kicad_pcb").write_text(BOARD)
    with pytest.raises(ValueError, match="rectangular outlines"):    # not a board `alone` drew: 2 after another is added
        t = (tmp_path / "two.kicad_pcb").read_text()
        i = t.index("\t(gr_rect")
        (tmp_path / "two.kicad_pcb").write_text(t[:i] + t[i:t.rindex(")")] + t[i:])
        AL.set_outline(tmp_path / "two.kicad_pcb", (0, 0, 1, 1))


def test_port_facts_put_the_output_current_on_the_output_capacitors(tmp_path):
    from haslam.board.kicad_file import load
    b = load(_board(tmp_path))
    facts = {"cells": {"cell:buck:U1": {"I_out_A": [1.0, 2.0, 3.0]}}}
    f, ports = AL.port_facts(b, CELL, facts)
    assert ports == ["C2"] and f["parts"]["C2"]["I_A"] == [1.0, 2.0, 3.0] and "parts" not in facts
    f, ports = AL.port_facts(b, dict(CELL, output_caps=[U(4), U(3)]), facts)
    assert ports == ["C2", "C1"] and f["parts"]["C1"]["I_A"] == [0.5, 1.0, 1.5]
    assert AL.port_facts(b, CELL, {"cells": {}}) == ({"cells": {}}, [])          # no stated output current: no port
    assert AL.port_facts(b, dict(CELL, output_caps=[]), facts)[1] == []


# ---- the search's contexts ----

def test_free_context_caps_every_limit_at_one():
    u = {"overshoot": 3.0, "pickup": 0.2, "temp.junction": 0.5}
    human = {"overshoot": 4.0}
    assert S._limits_ok(u, human, S.OTHER, 0.02) <= 0 and S.margin_u(u, human) == 0.75      # human context: allowed
    assert S._limits_ok(u, {}, S.OTHER, 0.02) == pytest.approx(3.0 - 1.02) and S.margin_u(u, {}) == 3.0   # free: not


def test_a_limit_is_a_graded_objective_not_a_gate():
    """u = 1.05 on one limit is a little worse than 0.95, not categorically worse: the trial stays legal (only geometry
    constrains) and its "limits" objective is the graded price."""
    rec = lambda price, excess: dict(fidelity="full", cost_W=0.01, emission_u=0.2, limit_price=price, margin_u=1.05,  # noqa: E731
                                     drc_excess=0, other_excess=excess, resources=dict(objective_mm2=1.0))
    v, c, f = S.objective_values(rec(1.06, 0.03), list(S.OBJECTIVES))
    assert v == [0.01, 0.2, 1.0, 1.06] and c == [0.0, 0.0] and f == "full"
    assert S.objective_values(rec(1.06, 0.03), ["watts", "margin"])[1] == [0.0, 0.03]   # the parity study's reading
    assert S.objective_values(dict(rec(1.0, 0.0), drc_excess=2), list(S.OBJECTIVES))[1] == [2.0, 0.0]   # geometry is hard


def test_port_classes_keep_the_best_judged_member_of_each_and_name_the_empty_ones():
    rec = lambda t, cls, w, lp, fid="full", drc=0: dict(  # noqa: E731
        trial=t, fidelity=fid, cost_W=w if fid == "full" else None, limit_price=lp, drc_excess=drc,
        ports=dict(port_class=cls, shape="L"), resources=dict(taken_mm2={"F.Cu": 10.0}), limit_u={"overshoot": lp})
    rows = [rec(0, "vin-x/vout+x", 0.03, 0.5), rec(1, "vin-x/vout+x", 0.02, 0.9), rec(2, "vin-x/vout+x", 0.05, 0.4),
            rec(3, "vin-x/vout+y", 0.04, 0.7), rec(4, "vin+y/vout+y", None, None, fid="quote"),
            rec(5, "vin+x/vout+x", 0.001, 0.1, drc=3)]
    pc = S.port_classes(rows)
    assert pc["judged"] == {"vin-x/vout+x": 3, "vin-x/vout+y": 1} and pc["staged_not_judged"] == {"vin+y/vout+y": 1}
    b = pc["best"]["vin-x/vout+x"]
    assert b["lowest_watts"]["trial"] == 1 and b["lowest_limits"]["trial"] == 2
    assert b["lowest_watts"]["area_mm2"] == {"F.Cu": 10.0}
    assert len(pc["empty"]) == 14 and "vin+y/vout+y" in pc["empty"] and "vin+x/vout+x" in pc["empty"]   # not padded
    assert pc["note"] == "3 of 4 judged trials are in one class"


def test_port_geometry_reads_sides_and_shape_from_the_drawn_stage(tmp_path):
    from haslam.board.kicad_file import load
    b = load(_board(tmp_path))                       # C1 (input) at -x of U1, L1 then C2 (output) at +x
    g = AL.port_geometry(b, CELL, margin=1.0)
    assert g["vin"]["side"] == "-x" and g["vout"]["side"] == "+x" and g["port_class"] == "vin-x/vout+x"
    assert g["shape"] == "straight" and g["vout"]["xy"] == [7.5, 0.0]
    assert g["vout"]["at_boundary"][0] > 7.5 and abs(g["vout"]["at_boundary"][1]) < 1e-6    # on the region's edge
    by = {fp.ref: fp for fp in b.footprints}
    by["C2"].x, by["C2"].y = 50.0, 56.0             # the output capacitor moved below the controller: an L
    for p in by["C2"].pads:
        p.x, p.y = p.x - 8.0, p.y + 6.0
    g = AL.port_geometry(b, CELL, margin=1.0)
    assert g["vout"]["side"] == "+y" and g["shape"] == "L"


def test_stage_alone_drc_reference_wants_the_stage_nets_closed_and_no_error():
    it = lambda net: dict(items=[dict(description=f"Pad 1 [{net}] of C1"), dict(description=f"Pad 2 [{net}] of U1")])  # noqa: E731
    rep = dict(unconnected_items=[it("VIN"), it("GND"), it("GND"), it("BST"), it("SW")],
               violations=[dict(severity="error", type="clearance"), dict(severity="warning", type="silk")])
    ref = S.stage_reference_drc(rep, dict(vin="VIN", sw="SW", gnd="GND", vout="VOUT"))
    assert len(ref["unconnected_items"]) == 1                       # BST: a net the board routes, as open as it was
    assert [v["type"] for v in ref["violations"]] == ["silk"]
    from haslam.stage.legal import compare
    assert compare(dict(unconnected_items=[it("BST")]), ref)["ok"]
    assert compare(dict(unconnected_items=[it("BST"), it("GND")]), ref)["unconnected_nets"] == ["GND"]


def test_area_and_displaced_routing_never_share_a_name():
    """A placer multiplies its exchange rate with haslam.stage.resources' displaced routing (objective_mm2). A stage
    alone has no board demand: its record leaves objective_mm2 empty and carries plain area under its own name, the
    study reads whichever the context gives, and the Pareto file names the objective "area", not "resources"."""
    on_board = dict(resources=dict(objective_mm2=1.5, area_taken_mm2=180.0))
    alone = dict(resources=dict(objective_mm2=None, area_taken_mm2=180.0))
    assert S.study_resources(on_board) == 1.5 and S.study_resources(alone) == 180.0
    assert S.FREE_OBJECTIVE == {"resources": "area"}
    full = dict(alone, fidelity="full", cost_W=0.01, emission_u=2.0, margin_u=0.4, drc_excess=0, other_excess=0.0)
    assert S.objective_values(full, ["watts", "emission", "resources", "margin"])[0] == [0.01, 2.0, 180.0, 0.4]
