# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M3 pipeline pieces (haslam.stage.integrate) on synthetic inputs; opt-in hooks are no-ops by default."""
import json

import numpy as np
import pytest
from shapely.geometry import box

from haslam.route.critical_grid import Grid, stage_soft_cost
from haslam.route.hotloop import hard_zone
from haslam.stage import integrate as SI


def test_exchange_rate_takes_the_cheapest_leaner_member():
    objs = ["watts", "emission", "resources"]
    par = [dict(trial=1, values=[1.0, 0, 10.0]), dict(trial=2, values=[1.5, 0, 5.0]), dict(trial=3, values=[3.0, 0, 4.0]),
           dict(trial=4, values=[2.0, 0, 12.0])]
    assert SI.exchange_rate(par, objs, 1) == pytest.approx(0.1)          # (1.5 - 1) / (10 - 5)
    assert SI.exchange_rate(par, objs, 3) is None                         # the leanest member
    assert SI.exchange_rate(par, ["watts", "emission"], 1) is None        # no resources objective


def test_soft_cost_formula_and_own_net():
    g = Grid(0.0, 0.0, 2.0, 2.0, 0.5)
    item = dict(layer="F.Cu", net="GND", raster=np.full((4, 4), 0.02), x0=0.0, y0=0.0, pitch=0.5, mask=box(0, 0, 1, 1),
                clearance=0.2, lambda_W_per_mm2=0.01)
    c = stage_soft_cost(g, [item], "SIG", "F.Cu", 0.2)
    want = 0.02 * (0.2 + 0.4) / (0.01 * (0.2 + 0.2))
    i, j = g.ij(0.5, 0.5)
    assert c[j, i] == pytest.approx(want)
    i, j = g.ij(1.75, 1.75)
    assert c[j, i] == 0.0                                                  # outside the soft zone
    assert not stage_soft_cost(g, [item], "GND", "F.Cu", 0.2).any()       # its own net joins the pour
    assert not stage_soft_cost(g, [item], "SIG", "B.Cu", 0.2).any()
    assert not stage_soft_cost(g, [dict(item, lambda_W_per_mm2=None)], "SIG", "F.Cu", 0.2).any()


def test_hard_zone_holds_stage_copper_not_soft():
    assert hard_zone("haslam-pst:cell:buck:U1:vin")
    assert not hard_zone("haslam-pst:cell:buck:U1:spread")
    assert hard_zone("haslam-crit:x") and not hard_zone("GND pour") and not hard_zone(None)


def test_plan_stage_fields_default_empty():
    from haslam.route.constraints import Plan
    assert Plan(copper=["F.Cu"]).stage_soft == []


def test_module_files_by_board_id(tmp_path):
    root = tmp_path / "mods"
    (root / "board-a").mkdir(parents=True)
    (root / "board-a" / "cell_buck_U1.module.json").write_text(json.dumps({"schema": "haslam.module/1"}))
    task = tmp_path / "boards" / "board-a" / "tasks" / "joint" / "input.kicad_pcb"
    assert [f.name for f in SI.module_files(task, root)] == ["cell_buck_U1.module.json"]
    assert SI.module_files(tmp_path / "boards" / "board-b" / "x.kicad_pcb", root) == []


def test_module_files_unreadable_root_raises(tmp_path):
    """A module folder the run cannot see (a sandbox mounts /var/tmp empty) fails the run instead of quietly giving
    the default flow."""
    import pytest
    with pytest.raises(FileNotFoundError):
        SI.module_files(tmp_path / "boards" / "board-a" / "x.kicad_pcb", tmp_path / "missing")


def test_stage_key_orders():
    good = dict(score=[0, 0, 0.010], cells={})
    worse = dict(score=[0, 0, 0.020], cells={})
    hard = dict(score=[1, 0, 0.001], cells={})
    k = lambda s, u=0, e=0, mode="tiebreak": SI.stage_key(None, u, e, mode=mode, score=s)[0]
    assert k(good) < k(worse)
    assert k(hard) < k(good, u=1)                      # tiebreak: completion first (plx/rank-physics order)
    assert k(good, u=1, mode="pst5") < k(hard, mode="pst5")   # pst5: hard physics before clean


def test_add_module_layouts_prepends(monkeypatch, tmp_path):
    from haslam.stage import macro
    (tmp_path / "a.module.json").write_text("{}")

    class Mac:
        layouts = ["own1", "own2"]
    m = Mac()
    monkeypatch.setattr(macro, "placer_layout", lambda P, mac, mod: "stage")
    macro.add_module_layouts(type("P", (), {"parts": {}})(), [m], tmp_path)
    assert m.layouts == ["stage", "own1", "own2"]


def test_stage_macro_dissolves_overlapping_macros():
    from types import SimpleNamespace as NS
    from haslam.place import clusters
    from haslam.stage.macro import stage_macro
    rot = NS(g_own=(-2, 2, -1, 1))
    parts = [NS(ref=r, movable=True, rots=[rot] * 4) for r in ("U1", "C1", "L1", "R1", "C9")]
    P = NS(parts=parts, g=0.1)
    other = clusters.Macro(members=[1, 3], anchor=3, layouts=["x"], structs=["s1"])   # C1 + R1
    keep = clusters.Macro(members=[4], anchor=4, layouts=["y"], structs=["s2"])
    macros = [other, keep]
    mod = dict(anchor=dict(ref="U1"), slots=[dict(ref="C1", pose=dict(x=1.0, y=0.0, rot=90.0, side_flip=False)),
                                            dict(ref="L1", pose=dict(x=0.0, y=2.0, rot=0.0, side_flip=False))])
    assert stage_macro(P, macros, mod) is None
    assert keep in macros and other not in macros
    st = macros[-1]
    assert st.anchor == 0 and sorted(st.members) == [0, 1, 2] and len(st.layouts) == 1 and st.rigid
    assert st.layouts[0].offsets[1] == (10, 0, 1) and st.structs == ["s1"]
    assert stage_macro(P, macros, dict(mod, anchor=dict(ref="U9"))) == "anchor not on the board"


def test_drop_keepouts(tmp_path):
    src = tmp_path / "a.kicad_pcb"
    src.write_text('(kicad_pcb\n\t(zone\n\t\t(name "module keep-out")\n\t)\n\t(zone\n\t\t(name "haslam-pst:c:vin")\n\t)\n)\n')
    assert SI.drop_keepouts(src, tmp_path / "b.kicad_pcb") == 1
    t = (tmp_path / "b.kicad_pcb").read_text()
    assert "module keep-out" not in t and "haslam-pst:c:vin" in t


def test_strip_cell_and_soft(tmp_path):
    src = tmp_path / "a.kicad_pcb"
    src.write_text('(kicad_pcb\n\t(zone\n\t\t(name "haslam-pst:cell:buck:U1:vin")\n\t)\n'
                   '\t(zone\n\t\t(name "haslam-pst:cell:buck:U1:spread")\n\t)\n'
                   '\t(zone\n\t\t(name "haslam-pst:cell:buck:U2:vin")\n\t)\n\t(zone\n\t\t(name "GND")\n\t)\n)\n')
    SI.strip_soft(src, tmp_path / "b.kicad_pcb")
    t = (tmp_path / "b.kicad_pcb").read_text()
    assert ":spread" not in t and "U1:vin" in t and "GND" in t
    SI.strip_cell(src, tmp_path / "c.kicad_pcb", "cell:buck:U1", [])
    t = (tmp_path / "c.kicad_pcb").read_text()
    assert "U1:" not in t and "U2:vin" in t and '"GND"' in t


def test_fixed_copper_reads_graphics_and_locked_routing():
    from types import SimpleNamespace as NS
    b = NS(stackup=None, copper={"/SW": {"F.Cu": [box(0, 0, 1, 1)]}},
           tracks=[NS(locked=True, uuid="t1", net="A", layer="B.Cu", start=(0, 0), end=(1, 0), width=0.2),
                   NS(locked=False, uuid="t2", net="A", layer="B.Cu", start=(0, 0), end=(1, 0), width=0.2)],
           vias=[NS(locked=True, uuid="v1", net="GND", x=0, y=0, size=0.6), NS(locked=True, uuid="v2", net="GND", x=1,
                                                                                  y=1, size=0.6)])
    got = SI.fixed_copper(b, exclude={"v2"})
    assert sorted((n, l) for n, l, _g in got) == [("/SW", "F.Cu"), ("A", "B.Cu"), ("GND", "B.Cu"), ("GND", "F.Cu")]


# ---------------------------------------------------------------------------- feeds, ports (PST9), variants (PST4)
def _vout_board():
    """A stage's output net with a decoupling capacitor 2 mm west of the stage and the load 30 mm east."""
    from place_terms_fixtures import board, cap0402, fp
    l1 = fp("L1", "L", [("1", "SW", -1.0, 0.0, 1.0, 1.0), ("2", "VOUT", 1.0, 0.0, 1.0, 1.0)], 20.0, 20.0)
    c9 = cap0402("C9", "VOUT", "GND", 13.0, 20.0)
    u5 = fp("U5", "SOT", [("1", "VOUT", -1.0, 0.0, 0.6, 0.6), ("2", "GND", 1.0, 0.0, 0.6, 0.6)], 50.0, 20.0)
    b = board([l1, c9, u5], layers=2, planes=())
    for f in b.footprints:
        for p in f.pads:
            p.x, p.y = f.x + p.lx, f.y - p.ly
    return b


def test_port_price_follows_the_load_not_the_nearest_capacitor():
    """The nearest outside VOUT pad is the capacitor (west); the DC plan gives it no current, the load (east) 2 A:
    the port goes east. Priced to the nearest pad of the net, it went west."""
    from haslam.physics import feeds as FE
    from haslam.stage import ports as PT
    b = _vout_board()
    inj = {"L1.2": 2.0, "U5.1": -2.0, "U5.2": 2.0}
    dests = FE.by_net(b, inj, skip={"uuid-L1"})["VOUT"]
    assert [d[0] for d in dests] == ["U5"] and dests[0][4] == -2.0          # the capacitor is no destination
    i_port, ext = SI.feed_price("vout", dests, 0.5)
    assert i_port == pytest.approx(2.0)
    west, east = (17.0, 20.0), (23.0, 20.0)                                  # ports on the stage region's two sides
    assert ext(*east) < ext(*west)
    assert ext(*east) == pytest.approx(FE.tree_loss([east, (49.0, 20.0)], [2.0, -2.0], 0.5))
    ch = PT.negotiate({"vout": [(0.0, *west, 0.0), (6.0, *east, 0.0)]}, {"vout": ext}, history={})
    assert ch["vout"][1:3] == east


def test_tree_edges_carry_their_own_current():
    from haslam.physics import feeds as FE
    # source at 0, a 3 A load at 10 mm, a 10 mA load 20 mm beyond it: the last edge carries 10 mA
    e = FE.tree_edges([(0, 0), (10, 0), (30, 0)], [3.01, -3.0, -0.01])
    assert sorted((round(d), round(i, 2)) for _a, _b, d, i in e) == [(10, 3.01), (20, 0.01)]
    w = 0.5
    full = sum(3.01 ** 2 * FE.RHO_OHM_MM / (FE.edge_width(3.01, w) * FE.CU_T_MM) * d for _a, _b, d, _i in e)
    assert FE.tree_loss([(0, 0), (10, 0), (30, 0)], [3.01, -3.0, -0.01], w) < 0.34 * full
    assert FE.edge_width(0.01, w) == w and FE.edge_width(3.0, w) > w       # a heavy edge is as wide as IPC-2221 asks


def test_sheet_loss_is_the_two_contact_spreading_resistance():
    import math
    from haslam.physics import feeds as FE
    rs = FE.RHO_OHM_MM / FE.CU_T_MM
    p = FE.sheet_loss([(0, 0), (20, 0)], [1.0, -1.0], [0.5, 0.5])
    assert p == pytest.approx(rs / math.pi * math.log(20 / 0.5))            # R = (R_s / pi) ln(d / r), I = 1 A
    # the ground port between the source's and the load's return pads costs less than one beyond them
    pads, amps = [(0, 0), (40, 0)], [-1.0, 3.0]                             # source takes 1 A back, load returns 3 A
    cost = lambda x: FE.sheet_loss([(x, 0)] + pads, [-2.0] + amps, [0.5, 0.5, 0.5])
    assert cost(30.0) < cost(60.0) and cost(30.0) < cost(-20.0)
    _i, ext = SI.feed_price("gnd", [("J1", ["2"], 0.0, 0.0, -1.0, 0.5), ("U5", ["2"], 40.0, 0.0, 3.0, 0.5)], 1.0,
                            poured=True)
    assert _i == pytest.approx(-2.0) and ext(30.0, 0.0) == pytest.approx(cost(30.0))


def test_menu_members_come_from_the_sets_own_front():
    objs = ["watts", "emission", "resources"]
    par = [dict(trial=1, values=[1.0, 0, 10.0]), dict(trial=2, values=[1.1, 0, 5.0]), dict(trial=3, values=[3.0, 0, 4.0]),
           dict(trial=4, values=[2.0, 0, 12.0]), dict(trial=5, values=[2.5, 9, 6.0])]
    got = SI.menu_members(par, objs)
    assert [(r, m["trial"]) for r, m in got] == [("watts", 1), ("knee", 2), ("resources", 3)]
    assert [(r, m["trial"]) for r, m in SI.menu_members(par[:1], objs)] == [("watts", 1)]
    assert [(r, m["trial"]) for r, m in SI.menu_members([par[0], par[2]], objs)] == [("watts", 1), ("resources", 3)]
    assert [(r, m["trial"]) for r, m in SI.menu_members(par, ["watts", "emission"])] == [("watts", 1)]


def _variant_board(crowded):
    """An anchor U1 with one capacitor slot on a 2-layer board; crowded: two-pad nets cross the whole board, so no
    pose is free of them."""
    from place_terms_fixtures import board, cap0402, fp
    u1 = fp("U1", "IC", [("1", "VIN", -1.0, 0.0, 0.5, 0.5), ("2", "GND", 0.0, 0.0, 0.5, 0.5), ("3", "SW", 1.0, 0.0, 0.5, 0.5)],
            18.0, 12.0)
    fps = [u1, cap0402("C1", "VIN", "GND", 15.0, 12.0)]
    if crowded:
        for k in range(28):
            y = 1.2 + 0.8 * k
            fps.append(fp(f"R{k}", "R", [("1", f"S{k}", 0.0, 0.0, 0.5, 0.5)], 1.0, y))
            fps.append(fp(f"Q{k}", "R", [("1", f"S{k}", 0.0, 0.0, 0.5, 0.5)], 35.0, y))
    b = board(fps, size=(36.0, 24.0), layers=2, planes=())
    for f in b.footprints:
        for p in f.pads:
            p.x, p.y = f.x + p.lx, f.y - p.ly
    return b


def _variant(role, watts, half, search_mm2):
    return dict(schema="haslam.module/1", source=dict(cell="cell:buck:U1"), anchor=dict(ref="U1", pins={"1": "vin", "2": "gnd", "3": "sw"}),
                slots=[dict(ref="C1", pads=[dict(net="vin", x=-3.5, y=0.0), dict(net="gnd", x=-2.5, y=0.0)])],
                copper=[dict(layer="F.Cu", net="vin", outline=[[-half, -half], [half, -half], [half, half], [-half, half]])],
                vias=[], objectives=["watts", "resources"], values=[watts, search_mm2],
                menu=dict(role=role, watts=watts, resources_mm2=search_mm2),
                exchange=dict(lambda_W_per_mm2=0.002))        # (0.022 - 0.020) / (2.0 - 1.0) of the two below


def test_a_crowded_placement_picks_the_leaner_variant_an_empty_one_the_lowest_watts():
    menu = {"cell:buck:U1": [("a.module.json", _variant("watts", 0.020, 5.0, 2.0)),
                             ("a.lean.module.json", _variant("resources", 0.022, 2.0, 1.0))]}
    say = lambda m: None
    chosen, rep = SI.decide(_variant_board(False), menu, log=say)
    assert chosen[0][0] == "a.module.json" and chosen[0][2] == (18.0, 12.0, 0.0)      # nothing to gain: it stays
    assert [v["room_mm2"] for v in rep[0]["variants"]] == [0.0, 0.0]
    chosen, rep = SI.decide(_variant_board(True), menu, log=say)
    big, lean = rep[0]["variants"]
    assert big["as_placed"]["room_mm2"] - lean["as_placed"]["room_mm2"] > 1.0      # more than the search's own 1 mm^2
    assert chosen[0][0] == "a.lean.module.json" and lean["total_W"] < big["total_W"]
    assert lean["total_W"] <= lean["as_placed"]["total_W"]           # variant and pose are one decision
    # no exchange rate: the lowest-watts variant where it stands, however crowded
    for _f, m in menu["cell:buck:U1"]:
        m["exchange"] = dict(lambda_W_per_mm2=None)
    chosen, _rep = SI.decide(_variant_board(True), menu, log=say)
    assert chosen[0][0] == "a.module.json" and chosen[0][2] == (18.0, 12.0, 0.0)
    assert list(SI.menus([(f, m) for f, m in reversed(menu["cell:buck:U1"])])["cell:buck:U1"][0][:1]) == ["a.module.json"]
    # a variant that was not held is left out
    chosen, _rep = SI.decide(_variant_board(False), menu, banned={"cell:buck:U1": {"a.module.json"}}, log=say)
    assert chosen[0][0] == "a.lean.module.json"


def _pinned_board():
    """_variant_board with a connector J1 (the VIN source, not locked: the placer pins it to the edge) under the
    stage's copper, and the load side free."""
    from shapely.geometry import box as bx
    from place_terms_fixtures import board, cap0402, fp
    u1 = fp("U1", "IC", [("1", "VIN", -1.0, 0.0, 0.5, 0.5), ("2", "GND", 0.0, 0.0, 0.5, 0.5), ("3", "SW", 1.0, 0.0, 0.5, 0.5)],
            30.0, 20.0)
    j1 = fp("J1", "Conn", [("1", "VIN", 0.0, -1.0, 1.5, 1.5), ("2", "GND", 0.0, 1.0, 1.5, 1.5)], 33.0, 22.0,
            court=bx(-2.0, -3.0, 2.0, 3.0))
    b = board([u1, cap0402("C1", "VIN", "GND", 27.0, 20.0), j1], layers=2, planes=())
    for f in b.footprints:
        for p in f.pads:
            p.x, p.y = f.x + p.lx, f.y - p.ly
    return b


def test_the_stage_takes_the_pose_of_least_feed_loss_clear_of_parts_placement_will_not_move():
    """A connector the placer pins is not locked on the board: the hold looked only at locked parts, the stage
    stayed on the connector and the cell was dropped. Given the placer's immovable parts the stage is posed clear
    of it, and, every other part being placed again around it, at the legal pose with the least feed loss to its
    source: turned so that its input pin faces the connector, not merely moved to the nearest free spot."""
    import math
    from shapely.geometry import Polygon
    from haslam.board import transform as T
    from haslam.module import plan
    b = _pinned_board()
    mod = _variant("watts", 0.020, 5.0, 2.0)
    menu = {"cell:buck:U1": [("a.module.json", mod)]}
    imm = {"uuid-J1"}
    say = lambda m: None
    assert SI._locked_conflict(b, plan(b, mod, "U1"), imm) == ["J1"] and not SI._locked_conflict(b, plan(b, mod, "U1"))
    near = SI.decide(b, menu, immovable=imm, log=say)[0][0][2]
    feeds = {"J1.1": 1.0, "U1.1": -1.0}
    ch, rep = SI.decide(b, menu, immovable=imm, feeds=feeds, log=say)
    best, row = ch[0][2], rep[0]["variants"][0]
    j1 = next(f for f in b.footprints if f.ref == "J1")
    cy = T.courtyard(j1, which="extent")[0]
    src = (j1.pads[0].x, j1.pads[0].y)

    def vin_pad(at):
        p = plan(b, mod, "U1", at=at)
        assert not SI._locked_conflict(b, p, imm)
        assert not any(Polygon(z["outline"]).intersects(Polygon([(q.x - 0.75, q.y - 0.75), (q.x + 0.75, q.y - 0.75),
                                                                    (q.x + 0.75, q.y + 0.75), (q.x - 0.75, q.y + 0.75)]))
                       for z in p["zones"] for q in j1.pads)
        x, y, r, s = p["moves"]["uuid-U1"]
        return T.to_board(-1.0, 0.0, x, y, r, s)
    assert near != (30.0, 20.0, 0.0)
    assert math.dist(vin_pad(best), src) < math.dist(vin_pad(near), src)
    assert row["anchors"] == {"VIN": 1} and row["feed_W"] > 0 and row["total_W"] == pytest.approx(0.020 + row["feed_W"])
    # the bound ends the search: far fewer poses examined than the grid holds
    assert row["poses_examined"] < 0.2 * sum(1 for _ in SI.StagePose(b, mod, imm, feeds).poses())
    _ = cy


def test_feed_anchors_are_the_fixed_ends_of_the_dc_path():
    """A movable series part (a fuse) between the stage and the connector is placed again along the way: the fixed
    end is the connector behind it. A movable load is no end."""
    from place_terms_fixtures import board, fp
    u1 = fp("U1", "IC", [("1", "VIN", -1.0, 0.0, 0.5, 0.5), ("2", "GND", 0.0, 0.0, 0.5, 0.5), ("3", "VOUT", 1.0, 0.0, 0.5, 0.5)],
            30.0, 20.0)
    f1 = fp("F1", "Fuse", [("1", "VRAW", -1.0, 0.0, 0.5, 0.5), ("2", "VIN", 1.0, 0.0, 0.5, 0.5)], 20.0, 20.0)
    j1 = fp("J1", "Conn", [("1", "VRAW", 0.0, 0.0, 1.5, 1.5), ("2", "GND", 0.0, 2.0, 1.5, 1.5)], 5.0, 20.0)
    u5 = fp("U5", "SOT", [("1", "VOUT", -1.0, 0.0, 0.6, 0.6), ("2", "GND", 1.0, 0.0, 0.6, 0.6)], 50.0, 20.0)
    b = board([u1, f1, j1, u5], layers=2, planes=())
    for f in b.footprints:
        for p in f.pads:
            p.x, p.y = f.x + p.lx, f.y - p.ly
    feeds = {"J1.1": 1.0, "F1.1": -1.0, "F1.2": 1.0, "U1.1": -1.0, "U1.3": 2.0, "U5.1": -2.0, "U5.2": 2.0, "J1.2": -1.0}
    got = SI.feed_anchors(b, feeds, {"uuid-U1"}, {"uuid-J1"})
    assert set(got) == {"VIN"} and got["VIN"][0] == [(5.0, 20.0)] and got["VIN"][1] == [1.0]
    assert set(SI.feed_anchors(b, feeds, {"uuid-U1"}, {"uuid-J1", "uuid-U5"})) == {"VIN", "VOUT"}


def test_feed_copper_width_is_the_trade_between_i2r_and_displaced_routing():
    """w* = I sqrt(rho / (t lambda D)) between the width the current needs and the edge's own length; the pour is
    soft (named :spread) and priced for the router at I^2 rho / (t w^2) per mm^2."""
    from types import SimpleNamespace as NS
    from haslam.physics import feeds as FE
    b = _vout_board()
    for f in b.footprints:                      # no other net on the board at first
        for q in f.pads:
            if q.net == "GND":
                q.net = ""
    mod = dict(source=dict(cell="c"), exchange=dict(lambda_W_per_mm2=1e-3))
    info = dict(fps=[b.footprints[0]], layer="F.Cu")
    import haslam.stage.copper as CP
    old = (SI._cell_struct, CP.stage_info)
    SI._cell_struct, CP.stage_info = (lambda board, cell: {"id": cell}), (lambda board, st: info)
    try:
        feeds = {"L1.2": 2.0, "U5.1": -2.0}
        zones, items, rep = SI.feed_copper(b, [("m", mod)], {"c"}, feeds)
        r = rep[0]
        assert r["net"] == "VOUT" and r["edge"] == ["L1", "U5"] and r["I_A"] == 2.0
        assert r["width_mm"] == r["w_top_mm"] and r["w_trade_mm"] is None     # nothing else wants the room: full width
        assert zones[0][0] == "VOUT" and zones[0][3].endswith(":spread") and r["W_pour"] < 0.05 * r["W_class"]
        # other nets across the feed: the trade sets the width
        from place_terms_fixtures import fp
        for k in range(10):
            for ref, y in ((f"A{k}", 10.0), (f"B{k}", 30.0)):
                f = fp(ref, "R", [("1", f"S{k}", 0.0, 0.0, 0.5, 0.5)], 25.0 + 2.0 * k, y)
                f.pads[0].x, f.pads[0].y = f.x, f.y
                b.footprints.append(f)
        zones, items, rep = SI.feed_copper(b, [("m", mod)], {"c"}, feeds)
        r = rep[0]
        assert r["demand"] > 0 and r["w_need_mm"] < r["width_mm"] < r["w_top_mm"]
        assert r["width_mm"] == pytest.approx(2.0 * (FE.RHO_OHM_MM / (FE.CU_T_MM * 1e-3 * r["demand"])) ** 0.5, rel=1e-2)
        assert float(items[0]["raster"][0, 0]) == pytest.approx(4.0 * FE.RHO_OHM_MM / (FE.CU_T_MM * r["width_mm"] ** 2), rel=1e-2)
    finally:
        SI._cell_struct, CP.stage_info = old
    _ = NS
