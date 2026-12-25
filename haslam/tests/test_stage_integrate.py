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


def _front(board, menu, **kw):
    return SI.front(board, menu, log=lambda m: None, **kw)["cell:buck:U1"]


def test_a_crowded_placement_keeps_the_leaner_variant_on_the_front_an_empty_one_drops_it():
    """Objectives stay apart: where nothing else wants the room, the leaner variant (more watts, less copper area) is
    not better on displaced routing; where the board is crowded everywhere, it displaces less, and no price is set
    between the two: both stay on the front for the pick."""
    menu = {"cell:buck:U1": [("a.module.json", _variant("watts", 0.020, 5.0, 2.0)),
                             ("a.lean.module.json", _variant("resources", 0.022, 2.0, 1.0))]}
    fr = _front(_variant_board(False), menu)
    assert {c["obj"]["displaced"] for c in fr["front"]} == {0.0}
    big = next(c for c in fr["front"] if c["module"] == "a.module.json")
    assert big["pose"] == [18.0, 12.0, 0.0] and big["obj"]["W.stage"] == 0.020          # nothing to gain: it stays
    fr = _front(_variant_board(True), menu)
    rooms = {m: min(c["obj"]["displaced"] for c in fr["front"] if c["module"] == m) for m in ("a.module.json", "a.lean.module.json")}
    assert rooms["a.module.json"] - rooms["a.lean.module.json"] > 1.0
    assert {c["module"] for c in fr["front"]} == {"a.module.json", "a.lean.module.json"}
    assert all(k in fr["front"][0]["obj"] for k in ("W.stage", "W.feed", "displaced", "area"))
    # a variant that was not held is left out
    fr = _front(_variant_board(False), menu, banned={"cell:buck:U1": {"a.module.json"}})
    assert {c["module"] for c in fr["front"]} == {"a.lean.module.json"}
    assert list(SI.menus([(f, m) for f, m in reversed(menu["cell:buck:U1"])])["cell:buck:U1"][0][:1]) == ["a.module.json"]


def test_only_dominance_prunes_and_the_pick_is_a_reference_point():
    """No limit is a gate: a candidate over a bound stays on the front unless another is no worse everywhere. The
    pick takes limits at their bound as aspirations and scales every objective by the front's own range."""
    c = lambda name, w, u, room: dict(module=name, obj={"W.stage": w, "u.overshoot": u, "displaced": room})
    cands = [c("low-loss, over the bound", 0.010, 1.30, 2.0), c("balanced", 0.020, 0.95, 2.0),
             c("margin, lossy", 0.060, 0.50, 2.0), c("dominated", 0.030, 0.97, 2.5)]
    fr = SI.non_dominated(cands)
    assert [x["module"] for x in fr] == ["low-loss, over the bound", "balanced", "margin, lossy"]
    # the pick as built decides on watts alone and says so; the other objectives are reported, not decided on
    i, rep = SI.pick(fr)
    assert fr[i]["module"] == "low-loss, over the bound" and rep["pick_axes"] == ["W"]
    assert "u.overshoot" in rep["reported_axes"] and rep["over_bound"] == {"u.overshoot": 1.3}
    assert rep["runner_up"]["delta"]["W"] == pytest.approx(0.010) and 0.5 <= rep["runner_up"]["p_pick_holds"] <= 1.0
    # every objective (axes=None): the reference-point choice
    i, rep = SI.pick(fr, axes=None)
    assert fr[i]["module"] == "balanced" and rep["aspiration"]["u.overshoot"] == 1.0
    assert "displaced" in rep["flat"] and rep["scale_of"]["u.overshoot"] == "its bound"
    assert rep["vs_lowest_watts"]["pays_W"] == pytest.approx(0.010) and rep["vs_lowest_watts"]["gains"]["u.overshoot"] == pytest.approx(0.35)
    assert 0.5 <= rep["runner_up"]["p_pick_holds"] <= 1.0
    # the intent can move the aspirations: more overshoot margin wanted, 60 mW accepted for it
    i, rep = SI.pick(fr, {"u.overshoot": 0.5, "W": 0.060}, axes=None)
    assert fr[i]["module"] == "margin, lossy"
    # no candidate inside a limit: the shared excess is no reason to choose among them, and it is said
    over = [c("a", 0.010, 2.4, 2.0), c("b", 0.011, 2.1, 2.0)]
    i, rep = SI.pick(over, axes=None)
    assert rep["no_candidate_inside"] == {"u.overshoot": 2.1} and rep["aspiration"]["u.overshoot"] == 2.1
    # a disagreement point (what the board gets without the stage) scales the watts
    i, rep = SI.pick(fr, disagreement={"W.stage": 0.5, "u.overshoot": 5.0, "displaced": 0.0, "_state": "ok"}, axes=None)
    assert rep["scale"] == "disagreement point" and rep["scale_of"]["W"].startswith("disagreement")
    assert fr[i]["module"] == "balanced" and rep["span"]["W"] == pytest.approx(0.49)
    # point estimates decide: a difference within the judge's noise is still the better guess
    near = [c("a", 0.0200, 0.95, 2.0), c("b", 0.0201, 0.95, 2.0)]
    assert [x["module"] for x in SI.non_dominated(near)] == ["a"]         # 0.5 % better is the better guess


def test_the_front_ends_at_the_runs_deadline():
    """A stage step past the run's budget raises OutOfTime (the run then delivers the default flow) instead of
    walking every pose of every variant; a variant with no legal pose reports which checks refused its poses."""
    menu = {"cell:buck:U1": [("a.module.json", _variant("watts", 0.020, 5.0, 2.0))]}
    with pytest.raises(SI.OutOfTime):
        _front(_variant_board(False), menu, stop=lambda: True)
    assert _front(_variant_board(False), menu, stop=lambda: False)["front"]
    sp = SI.StagePose(_variant_board(False), menu["cell:buck:U1"][0][1])
    assert not sp.legal((-500.0, -500.0, 0.0)) and sp.fail_counts() == {"off the board": 1}


def test_the_room_floor_never_exceeds_room_and_changes_no_kept_pose(monkeypatch):
    """room_floor is a lower bound of room() at every pose and quarter turn; pose_front skips only the poses it
    proves cannot be kept, so the kept poses are the same as with every room() computed."""
    for crowded in (False, True):
        b = _variant_board(crowded)
        m = _variant("watts", 0.020, 5.0, 2.0)
        sp = SI.StagePose(b, m)
        qs = list(sp.poses())
        assert qs
        for q in qs[::7]:
            assert sp.room_floor(q[:3]) <= sp.room(q[:3]) + 1e-9
            assert sp.room_floor(q[:3]) <= sp.room(q[:3], "track") + 1e-9
            for mode in ("track", "need", "full"):        # the feed strips' floor never above their share of room()
                assert sp.feed_floor(q[:3], mode) <= sp.room(q[:3], mode) - sp.room(q[:3]) + 1e-9
        if crowded:
            assert max(sp.room_floor(q[:3]) for q in qs) > 0.0         # the bound prunes something there
        got = SI.pose_front(SI.StagePose(b, m), ("track",))
        monkeypatch.setattr(SI.StagePose, "room_floor", lambda self, pose: 0.0)
        monkeypatch.setattr(SI.StagePose, "feed_floor", lambda self, pose, mode: 0.0)
        ref = SI.pose_front(SI.StagePose(b, m), ("track",))
        monkeypatch.undo()
        assert [(r["pose"], r["room_mm2"]) for r in got] == [(r["pose"], r["room_mm2"]) for r in ref]


def test_a_rule_area_that_keeps_pours_out_is_no_place_for_the_stages_copper():
    """KiCad drops a pour inside a rule area that keeps pours out: the held stage's copper came apart after routing
    (open on its own switch node). A pose with stage copper in such an area is not legal; one on another layer is."""
    from shapely.geometry import box
    from haslam.board.model import Keepout
    m = _variant("watts", 0.020, 5.0, 2.0)
    for layer, legal in (("F.Cu", False), ("B.Cu", True)):
        b = _variant_board(False)
        x0, y0, x1, y1 = b.outline[0].bounds if isinstance(b.outline, list) else b.outline.bounds
        b.keepouts.append(Keepout(uuid="k1", name="", layers=[layer], outline=box(x0, y0, x1, y1), copperpour=True))
        sp = SI.StagePose(b, m)
        assert any(sp.legal(q[:3]) for q in sp.poses()) is legal
        if not legal:
            assert "its copper in a rule area that keeps pours out" in sp.fail_counts()


def test_a_held_part_drawn_without_a_courtyard_takes_its_pads_hull():
    """Footprints without a courtyard left the stage's courtyard union empty, and an empty geometry is never inside
    the board: every pose read 'off the board' (olimex's boost had no legal pose in any search trial)."""
    b = _variant_board(False)
    for f in b.footprints:
        f.courtyard = []
    sp = SI.StagePose(b, _variant("watts", 0.020, 5.0, 2.0))
    assert not sp.cy_all.is_empty
    assert any(sp.legal(q[:3]) for q in sp.poses())


def test_shortlist_is_spread_along_the_front():
    c = lambda k, w, u: dict(module=str(k), obj={"W.stage": w, "u.overshoot": u})
    fr = [c(k, 0.01 + 0.001 * k, 2.0 - 0.1 * k) for k in range(11)]
    got = [x["module"] for x in SI.shortlist(fr, 3)]
    assert set(got) == {"0", "10", "5"} and len(SI.shortlist(fr, 0)) == 11


def test_agreement_ranks_composed_against_judged():
    pairs = [({"W.stage": 1.0, "W.feed": 3.0}, {"W.stage": 10.0}), ({"W.stage": 2.0, "W.feed": 1.0}, {"W.stage": 20.0}),
             ({"W.stage": 3.0, "W.feed": 2.0}, {"W.stage": 15.0})]
    a = SI.agreement(pairs)
    assert set(a) == {"W.stage"} and a["W.stage"]["n"] == 3 and a["W.stage"]["spearman"] == pytest.approx(0.5)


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


def test_the_front_holds_the_pose_of_least_feed_loss_clear_of_parts_placement_will_not_move():
    """A connector the placer pins is not locked on the board: the hold looked only at locked parts, the stage
    stayed on the connector and the cell was dropped. Given the placer's immovable parts every pose on the front is
    clear of it, and the front's end of least feed loss has the stage with its input pin beside the connector."""
    import math
    from haslam.board import transform as T
    from haslam.module import plan
    b = _pinned_board()
    mod = _variant("watts", 0.020, 5.0, 2.0)
    menu = {"cell:buck:U1": [("a.module.json", mod)]}
    imm = {"uuid-J1"}
    assert SI._locked_conflict(b, plan(b, mod, "U1"), imm) == ["J1"] and not SI._locked_conflict(b, plan(b, mod, "U1"))
    feeds = {"J1.1": 1.0, "U1.1": -1.0}
    fr = _front(b, menu, immovable=imm, feeds=feeds, modes=("track",))
    j1 = next(f for f in b.footprints if f.ref == "J1")
    src = (j1.pads[0].x, j1.pads[0].y)

    def vin_pad(at):
        p = plan(b, mod, "U1", at=tuple(at))
        assert not SI._locked_conflict(b, p, imm)
        x, y, r, s = p["moves"]["uuid-U1"]
        return T.to_board(-1.0, 0.0, x, y, r, s)
    for c in fr["front"]:
        vin_pad(c["pose"])
    best = min(fr["front"], key=lambda c: c["obj"]["W.feed"])
    assert "as_placed" not in fr["variants"][0]                 # where the placer put it, it is on the connector
    assert math.dist(vin_pad(best["pose"]), src) < 6.0
    # the feed loss falls along the front as the routing displaced rises: nothing else on it
    seq = sorted(fr["front"], key=lambda c: c["obj"]["W.feed"])
    assert all(a["obj"]["room_mm2"] > b_["obj"]["room_mm2"] for a, b_ in zip(seq, seq[1:]))


def test_feed_copper_is_a_freedom_with_its_own_objectives():
    """The feed's width is not set by a rule: each mode is a candidate with less feed loss and more copper area."""
    b = _pinned_board()
    menu = {"cell:buck:U1": [("a.module.json", _variant("watts", 0.020, 5.0, 2.0))]}
    fr = _front(b, menu, immovable={"uuid-J1"}, feeds={"J1.1": 3.0, "U1.1": -3.0})
    by = {}
    for c in fr["front"]:
        by.setdefault(c["feed_mode"], []).append(c)
    assert set(by) >= {"track", "need"} and SI.FEED_BUILT == ("need",)
    lo = lambda m, k: min(c["obj"][k] for c in by[m])
    assert lo("need", "W.feed") < lo("track", "W.feed") and lo("need", "area") > lo("track", "area")
    assert SI.feed_width("track", 3.0, 10.0, 0.2) == 0.2 < SI.feed_width("need", 3.0, 10.0, 0.2) < SI.feed_width("full", 3.0, 10.0, 0.2) == 10.0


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


def test_feed_pours_follow_the_picked_mode():
    import haslam.stage.copper as CP
    b = _vout_board()
    mod = dict(source=dict(cell="c"))
    info = dict(fps=[b.footprints[0]], layer="F.Cu")
    old = (SI._cell_struct, CP.stage_info)
    SI._cell_struct, CP.stage_info = (lambda board, cell: {"id": cell}), (lambda board, st: info)
    try:
        feeds = {"L1.2": 2.0, "U5.1": -2.0}
        assert SI.feed_copper(b, [("m", mod)], {"c"}, feeds, {"c": "track"}) == ([], [])
        zones, rep = SI.feed_copper(b, [("m", mod)], {"c"}, feeds, {"c": "need"})
        assert zones[0][0] == "VOUT" and zones[0][3].endswith(":spread") and rep[0]["edge"] == ["L1", "U5"]
        assert rep[0]["width_mm"] == pytest.approx(SI.feed_width("need", 2.0, rep[0]["length_mm"], rep[0]["width_mm"] and 0.15), rel=1e-2)
        assert rep[0]["W_pour"] < rep[0]["W_track"]
        _z, full = SI.feed_copper(b, [("m", mod)], {"c"}, feeds, {"c": "full"})
        assert full[0]["width_mm"] > rep[0]["width_mm"] and full[0]["W_pour"] < rep[0]["W_pour"]
    finally:
        SI._cell_struct, CP.stage_info = old


def test_a_variant_carries_its_objectives_apart():
    v = SI.variant_vector(dict(judged=dict(stage_W=0.01, limit_u=dict(overshoot=1.3, pickup=0.2))))
    assert v == {"W.stage": 0.01, "u.overshoot": 1.3, "u.pickup": 0.2}       # over a bound: a value, not a verdict
    assert SI.variant_vector(dict(objectives=["watts"], values=[0.03])) == {"W.stage": 0.03}


def test_the_judge_is_needed_only_where_an_interaction_term_can_differ():
    c = lambda mod, pose, mode: dict(module=mod, pose=pose, feed_mode=mode)
    assert not SI.needs_judge([c("a", [1.0, 2.0, 0.0], "track"), c("a", [1.0, 2.0, 0.0], "need")])    # feed copper only
    assert SI.needs_judge([c("a", [1.0, 2.0, 0.0], "track"), c("a", [5.0, 2.0, 0.0], "track")])        # another pose
    assert SI.interaction("u.pickup") and not any(SI.interaction(k) for k in ("W", "W.stage", "W.feed", "area", "displaced"))


def test_soft_zones_do_not_overlap():
    """Feed pours crossing at one priority were a KiCad zones_intersect error (smoke), of different nets and of one
    net alike: one net's touching pours are one zone, and a later net's are cut back from the earlier by the
    clearance."""
    from shapely.geometry import Polygon
    b = _vout_board()
    ring = lambda x0, y0, x1, y1: [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]]
    zs = SI._apart(b, [("VOUT", "F.Cu", ring(0, 4, 20, 6), "a:spread", 0, 0.15), ("VIN", "F.Cu", ring(9, 0, 11, 10), "b:spread", 0, 0.15),
                       ("VOUT", "F.Cu", ring(15, 5, 17, 9), "c:spread", 0, 0.15), ("VIN", "B.Cu", ring(9, 0, 11, 10), "d:spread", 0, 0.15)])
    P = [(n, l, Polygon(r[0], r[1:])) for n, l, r, *_ in zs]
    vout = [g for n, l, g in P if n == "VOUT"]
    assert len(vout) == 1 and vout[0].area == pytest.approx(40.0 + 6.0)                    # the two touching pours: one zone
    vin_f = [g for n, l, g in P if n == "VIN" and l == "F.Cu"]
    assert len(vin_f) == 2 and all(g.distance(vout[0]) >= 0.15 - 1e-9 for g in vin_f)      # cut in two around it
    assert any(n == "VIN" and l == "B.Cu" and g.area == pytest.approx(20.0) for n, l, g in P)   # another layer: whole


def test_feed_pours_follow_the_routed_tracks():
    """A straight strip between the pads is cut by whatever lies across it (smoke: a 1 A input feed needed 0.29 mm
    and reached 0). Where the net is routed the pour lies along its tracks, on each track's layer."""
    import haslam.stage.copper as CP
    from shapely.geometry import LineString, Point, Polygon
    from haslam.board.model import Track
    b = _vout_board()
    mod = dict(source=dict(cell="c"))
    info = dict(fps=[b.footprints[0]], layer="F.Cu")
    # the router went around: up, across on the back, down
    b.tracks = [Track(uuid="t1", net="VOUT", layer="F.Cu", width=0.15, start=(21.0, 20.0), end=(21.0, 30.0)),
                Track(uuid="t2", net="VOUT", layer="B.Cu", width=0.15, start=(21.0, 30.0), end=(49.0, 30.0)),
                Track(uuid="t3", net="VOUT", layer="F.Cu", width=0.15, start=(49.0, 30.0), end=(49.0, 20.0)),
                Track(uuid="t4", net="GND", layer="F.Cu", width=0.15, start=(30.0, 10.0), end=(30.0, 25.0))]
    old = (SI._cell_struct, CP.stage_info)
    SI._cell_struct, CP.stage_info = (lambda board, cell: {"id": cell}), (lambda board, st: info)
    try:
        zones, rep = SI.feed_copper(b, [("m", mod)], {"c"}, {"L1.2": 2.0, "U5.1": -2.0}, {"c": "need"})
    finally:
        SI._cell_struct, CP.stage_info = old
    by = {}
    for net, layer, rings, name, _p, _t in zones:
        assert net == "VOUT" and name.endswith(":spread")
        by.setdefault(layer, []).append(Polygon(rings[0], rings[1:]))
    assert set(by) == {"F.Cu", "B.Cu"} and rep[0]["along"] == "the net's routed tracks"
    w = rep[0]["width_mm"]
    assert any(g.contains(Point(35.0, 30.0)) for g in by["B.Cu"])                    # along the back-side track
    assert all(g.distance(Point(35.0, 20.0)) > 5.0 for gs in by.values() for g in gs)   # not on the straight line
    back = by["B.Cu"][0]
    assert back.intersection(LineString([(35.0, 25.0), (35.0, 35.0)])).length == pytest.approx(w, rel=1e-2)


@pytest.mark.kicad
def test_a_held_stage_that_cuts_another_nets_pour_is_found(tmp_path):
    """foreign_cuts: a stage's vias that ring a connector's ground pin cut the ground pour around it; KiCad's
    refilled connectivity then has the ground pads in two pieces where the board without the stage has one."""
    import math
    from haslam.board import pcbnew_io
    from haslam.route.critical_write import via_sexpr
    import critical_fixtures as CF
    if not pcbnew_io.available():
        pytest.skip("no Python with pcbnew")
    j9 = ("J9", "Conn", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", 133.0, 123.0, 0.0,
          [("1", "VIN", 0.0, -1.0, 1.4, 1.4, "thru_hole", 0.8, "Pin_1", "passive"),
           ("2", "GND", 0.0, 1.0, 1.4, 1.4, "thru_hole", 0.8, "Pin_2", "passive")], (1.6, 2.4))
    p = CF.write_board(tmp_path, extra=[j9])
    ring, uids = [], []
    for k in range(40):
        a = 2 * math.pi * k / 40
        u = f"00000000-0000-4000-8000-{k:012d}"
        uids.append(u)
        ring.append(via_sexpr("VIN", 133.0 + 3.0 * math.cos(a), 124.0 + 3.0 * math.sin(a), 0.6, 0.3, uid=u))
    text = p.read_text().rstrip()
    p.write_text(text[:-1] + "".join(ring) + ")\n")
    rep = dict(held=[dict(cell="cell:test", via_uuids=uids)])
    cuts = SI.foreign_cuts(p, rep, tmp_path / "wd")
    assert "GND" in cuts.get("cell:test", {})
    a, b = cuts["cell:test"]["GND"]
    assert a > b


def test_soften_out_names_only_the_pour_outside_the_hot_loop_soft(tmp_path):
    """A buck's output pour (outside its hot loop) becomes soft; its input, switch-node and ground pours stay hard
    (haslam.route.hotloop.hard_zone); a boost's input is its soft side."""
    from haslam.route.hotloop import hard_zone
    p = tmp_path / "b.kicad_pcb"
    names = [f"haslam-pst:cell:buck:U1:{r}" for r in ("vin", "vout", "sw", "gnd")] + ["haslam-pst:cell:boost:U2:vin",
                                                                                      "haslam-pst:cell:boost:U2:vout"]
    p.write_text("".join(f'(zone (name "{n}"))\n' for n in names))
    SI.soften_out(p, ["cell:buck:U1", "cell:boost:U2"])
    got = {n: hard_zone(m) for n, m in zip(names, __import__("re").findall(r'\(name "([^"]+)"\)', p.read_text()))}
    assert got == {names[0]: True, names[1]: False, names[2]: True, names[3]: True, names[4]: False, names[5]: True}


def test_the_hold_judges_a_stage_by_the_boards_own_rules(tmp_path, monkeypatch):
    """hold() copied the board without its project, so its conflicts read the loader's default copper-to-edge
    clearance (0.5 mm) instead of the board's own (0 here): every pose front() found legal near the edge was refused
    as 'a held part off the board' and the cell was dropped (ericmullally power-supply, j101-staged-builder)."""
    import shutil
    from pathlib import Path
    import haslam.module as M
    data = Path(__file__).parent / "data" / "board"
    src = tmp_path / "placed.kicad_pcb"
    shutil.copy2(data / "fixture.kicad_pcb", src)
    pro = json.loads((data / "fixture.kicad_pro").read_text())
    pro["board"]["design_settings"]["rules"]["min_copper_edge_clearance"] = 0.0
    src.with_suffix(".kicad_pro").write_text(json.dumps(pro))
    seen = []
    monkeypatch.setattr(M, "plan", lambda b, m, anchor, at=None, inside=None: dict(unmatched=[], moves={}, zones=[],
                                                                                    vias=[]))
    monkeypatch.setattr(SI, "conflicts", lambda b, p, **kw: seen.append(b.rules.edge_clearance) or
                        ["a held part off the board"])
    mod = dict(source=dict(cell="cell:buck:U1"), anchor=dict(ref="U1"))
    r = SI.hold(src, tmp_path / "held.kicad_pcb", [("a.module.json", mod)], log=lambda *_: None)
    assert seen == [0.0] and r["skipped"]
    assert (tmp_path / "held.kicad_pro").exists()          # the held board keeps the project too


def test_a_held_part_without_a_courtyard_is_not_held_with_its_pad_on_a_neighbours(tmp_path):
    """conflicts compared courtyards only: a held part whose footprint draws none (fabiansteiner's DRV8837) was held
    with its pins on a neighbour's pad of another net, a short the routed board could not lose."""
    from critical_fixtures import write_board
    from haslam.board import transform as T
    from haslam.board.kicad_file import load
    b = load(write_board(tmp_path / "b"))
    fps = sorted((f for f in b.footprints if len(f.pads) == 2 and all(q.net for q in f.pads)), key=lambda f: f.ref)
    held, other = fps[0], next(f for f in fps[1:] if not {q.net for q in f.pads} & {q.net for q in fps[0].pads})
    held.courtyard, held.body = [], []
    q, p = held.pads[0], other.pads[0]
    # the held part's first pad onto the other part's first pad (another net): held at its own rotation and side
    hx, hy = T.to_board(q.lx, q.ly, 0.0, 0.0, held.rot, held.side)
    plan = dict(moves={held.uuid: (p.x - hx, p.y - hy, held.rot, held.side)}, zones=[], vias=[])
    assert any(f"{other.ref}.{p.number} on a held" in w for w in SI.conflicts(b, plan))
    far = dict(plan, moves={held.uuid: (held.x, held.y, held.rot, held.side)})        # where it stands: no conflict
    assert not any("on a held" in w for w in SI.conflicts(b, far))


def _two_pads(gap, shape="rect", dy=0.0, size=1.0, **pad):
    """Held part A with one pad at (10, 10), part B's pad `gap` mm to its right edge to edge (and `dy` up), clearance
    0.15, neither drawing a courtyard; `pad`: fields of A's pad."""
    from place_terms_fixtures import board, fp
    a = fp("A", "IC", [("1", "N1", 0, 0, size, size)], 10.0, 10.0)
    c = fp("B", "IC", [("1", "N2", 0, 0, size, size)], 10.0 + size + gap, 10.0 + dy)
    for f in (a, c):
        f.courtyard, f.body = [], []
        for q in f.pads:
            q.shape, q.x, q.y = shape, f.x, f.y
    for k, v in pad.items():
        setattr(a.pads[0], k, v)
    return board([a, c], size=(40.0, 30.0), layers=2, planes=())


HELD_A = dict(moves={"uuid-A": (10.0, 10.0, 0.0, "F")}, zones=[], vias=[])


def test_a_pad_at_exactly_the_clearance_of_a_held_pad_is_legal():
    """KiCad and the placer accept a gap equal to the rule (up to the board's arc approximation error): refused here,
    the placer is asked to move a part it finds legal."""
    assert SI.conflicts(_two_pads(0.15), HELD_A) == []
    assert SI.conflicts(_two_pads(0.146), HELD_A) == []                  # within max_error (0.005), as the placer's check
    assert SI.conflicts(_two_pads(0.14), HELD_A) == ["B.1 on a held N1 pad"]


def test_held_pads_are_compared_in_their_real_shape():
    """Round pads 0.172 mm apart were refused as their bounding squares; a custom pad's copper beyond its anchor was not
    seen at all."""
    from shapely.geometry import box
    assert SI.conflicts(_two_pads(-0.25, shape="circle", dy=0.9), HELD_A) == []
    assert SI.conflicts(_two_pads(-0.25, shape="circle", dy=0.8), HELD_A) != []
    wide = dict(shape="custom", outline=box(-0.5, -0.5, 1.4, 0.5))       # reaches 0.9 mm past its 1 mm anchor
    assert SI.conflicts(_two_pads(1.0), HELD_A) == []
    assert SI.conflicts(_two_pads(1.0, **wide), HELD_A) == ["B.1 on a held N1 pad"]


def test_a_pads_own_clearance_counts_against_a_held_pad():
    assert SI.conflicts(_two_pads(0.3, clearance=0.4), HELD_A) == ["B.1 on a held N1 pad"]


def test_a_held_pad_on_a_locked_parts_pad_cannot_be_cleared():
    """_locked_conflict read only courtyards and held copper: a pose with a held pad on a locked neighbour's was kept as
    if placing the other parts again could clear it."""
    b = _two_pads(0.05)
    assert SI._locked_conflict(b, HELD_A) == []
    b.footprints[1].locked = True
    assert SI._locked_conflict(b, HELD_A) == ["B"]


def test_a_bare_hole_keeps_hole_clearance_from_a_held_pad_not_copper_clearance():
    """The placer judges an unplated hole that flashes no copper by the hole clearance; a stage beside a locked mounting
    hole was refused at the copper clearance."""
    def hole(gap):
        b = _two_pads(gap)
        q = b.footprints[1].pads[0]
        q.kind, q.drill, q.shape, q.layers, q.net = "np_thru_hole", 1.0, "circle", ["*.Cu", "*.Mask"], ""
        b.rules.hole_clearance = 0.1
        return b
    assert SI.conflicts(hole(0.12), HELD_A) == []
    assert SI.conflicts(hole(0.08), HELD_A) == ["B.1 on a held N1 pad"]
    b = hole(0.12)
    b.rules.hole_clearance = 0.2                         # and a larger one binds
    assert SI.conflicts(b, HELD_A) == ["B.1 on a held N1 pad"]


@pytest.mark.parametrize("condition", ["A.memberOfFootprint('B')", "A.NetName == 'N1' && B.NetName == 'N2'"])
def test_a_custom_rule_replaces_the_class_clearance_to_a_held_pad(condition):
    """As the placer and KiCad: the last matching .kicad_dru rule is the clearance, also when it is the smaller."""
    def ruled(gap, v):
        b = _two_pads(gap)
        b.rules.custom = [dict(name="r", condition=condition, constraints=[dict(type="clearance", min=v)])]
        return b
    assert SI.conflicts(_two_pads(0.12), HELD_A) != []
    assert SI.conflicts(ruled(0.12, 0.1), HELD_A) == []
    assert SI.conflicts(ruled(0.08, 0.1), HELD_A) != []
    assert SI.conflicts(ruled(0.2, 0.3), HELD_A) != []


def test_the_hold_reports_the_nets_it_leaves_without_a_way_out(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path
    import haslam.module as M
    import haslam.route.critical_write as CW
    src = tmp_path / "placed.kicad_pcb"
    shutil.copy2(Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb", src)
    monkeypatch.setattr(M, "plan", lambda b, m, anchor, at=None, inside=None: dict(
        unmatched=[], moves={}, zones=[], vias=[], sealed=["FB"]))
    monkeypatch.setattr(SI, "conflicts", lambda b, p, **kw: [])
    monkeypatch.setattr(CW, "routing", lambda p: [])
    monkeypatch.setattr(M, "apply", lambda s, d, *a, **k: shutil.copy2(s, d) and dict(zones=0, vias=0, locked=[]))
    said = []
    mod = dict(source=dict(cell="cell:buck:U1"), anchor=dict(ref="U1"))
    r = SI.hold(src, tmp_path / "held.kicad_pcb", [("a.module.json", mod)], log=said.append)
    assert r["held"][0]["sealed"] == ["FB"] and any("FB" in s for s in said)
