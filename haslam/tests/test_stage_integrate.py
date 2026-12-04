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
