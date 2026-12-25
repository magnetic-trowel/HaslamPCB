# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The fab zip holds every copper layer of the board (fab_outputs.py), and a design's layer count reaches the board
(boardgeom). A 4-layer board's zip had no inner layers, and nothing said so (audit 2026-12-24)."""
import importlib.util
import json
import os
import subprocess
import zipfile
from pathlib import Path

import pytest

from haslamsynth import Design, boardgeom

SCRIPTS = Path(__file__).parents[1] / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


F = _load("fab_outputs")
G = "%TF.FileFunction,{f}*%\n%FSLAX46Y46*%\n%ADD10C,0.1*%\nD10*\n{body}M02*\n"
DRL = "M48\n; #@! TF.FileFunction,{f}\nMETRIC\nT1C0.300\n%\nT1\n{body}M30\n"
DRAW = "X0Y0D02*\nX1000000Y0D01*\n"


def _zip(path, **changes):
    files = {f"b-{n}": G.format(f=f, body=DRAW) for n, f in {
        "F_Cu.gtl": "Copper,L1,Top", "In1_Cu.g1": "Copper,L2,Inr", "In2_Cu.g2": "Copper,L3,Inr",
        "B_Cu.gbl": "Copper,L4,Bot", "F_Mask.gts": "Soldermask,Top", "B_Mask.gbs": "Soldermask,Bot",
        "F_Paste.gtp": "Paste,Top", "B_Paste.gbp": "Paste,Bot", "Edge_Cuts.gm1": "Profile,NP"}.items()}
    files["b-PTH.drl"] = DRL.format(f="Plated,1,4,PTH", body="X1.0Y-2.0\nX3.0Y-2.0\nX1.0Y1.0G85X2.0Y1.0\n")
    files["b-NPTH.drl"] = DRL.format(f="NonPlated,1,4,NPTH", body="X9.0Y9.0\n")
    files["b-job.gbrjob"] = "{}"
    files.update({f"b-{k}": v for k, v in changes.items()})
    with zipfile.ZipFile(path, "w") as z:
        for n, t in files.items():
            if t is not None:
                z.writestr(n, t)
    return F.read_package(path)


def _board():
    side = dict(tracks=3, zones=1, pads=9)
    return dict(copper=[dict(layer=n, **side) for n in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")], plated=3, nonplated=1,
                mask=dict(Top=9, Bot=0), paste=dict(Top=9, Bot=0))


def test_whole_package_passes_and_states_the_layer_order(tmp_path):
    order, bad = F.package_problems(_zip(tmp_path / "a.zip"), _board())
    assert bad == []
    assert [(x["order"], x["layer"], x["file"]) for x in order] == [
        (1, "F.Cu", "b-F_Cu.gtl"), (2, "In1.Cu", "b-In1_Cu.g1"), (3, "In2.Cu", "b-In2_Cu.g2"), (4, "B.Cu", "b-B_Cu.gbl")]


@pytest.mark.parametrize("change, says", [
    ({"In1_Cu.g1": None}, "copper layer 2 of 4 (In1.Cu): no Gerber file"),
    ({"In2_Cu.g2": G.format(f="Copper,L3,Inr", body="")}, "b-In2_Cu.g2: empty, but the board has 3 tracks"),
    ({"In2_Cu.g2": G.format(f="Copper,L2,Inr", body=DRAW)}, "2 files claim it"),
    ({"In3_Cu.g3": G.format(f="Copper,L5,Inr", body=DRAW)}, "copper L5 is not a layer of this 4-layer board"),
    ({"B_Cu.gbl": G.format(f="Copper,L4,Inr", body=DRAW)}, "is layer 4 of 4 (Bot)"),
    ({"F_Mask.gts": None}, "solder mask Top: 0 files"),
    ({"F_Paste.gtp": G.format(f="Paste,Top", body="")}, "9 pads have paste on that side"),
    ({"Edge_Cuts.gm1": G.format(f="Profile,NP", body="")}, "board outline (Edge.Cuts): empty"),
    ({"PTH.drl": None}, "drill: 0 plated holes in the files, 3 on the board"),
    ({"NPTH.drl": DRL.format(f="NonPlated,1,4,NPTH", body="")}, "drill: 0 nonplated holes"),
])
def test_each_missing_or_empty_file_is_named(tmp_path, change, says):
    _, bad = F.package_problems(_zip(tmp_path / "a.zip", **change), _board())
    assert any(says in b for b in bad), bad


def test_order_figures_from_the_job_file():
    st = [("Copper", 0.035), ("Dielectric", 0.2104), ("Copper", 0.0152), ("Dielectric", 1.0346), ("Copper", 0.0152),
          ("Dielectric", 0.2104), ("Copper", 0.035)]
    job = dict(GeneralSpecs=dict(LayerNumber=4, BoardThickness=1.6),
               MaterialStackup=[dict(Type=t, Thickness=v, Name=t) for t, v in st])
    o, warn = F.order_figures(job, _board()["copper"])
    assert (o["layers"], o["thickness_mm"], o["outer_copper_oz"], o["inner_copper_oz"]) == (4, 1.6, 1.0, 0.5)
    assert warn == [] and len(o["stackup"]) == 7
    job["GeneralSpecs"]["LayerNumber"], job["MaterialStackup"] = 2, []
    assert len(F.order_figures(job, _board()["copper"])[1]) == 2


def test_design_layer_count_reaches_board_json():
    """d.board(layers=4) was not written to board.json, so sch_to_board made a 2-layer board of it; and the copper
    keep-outs of a slot barrier named the outer layers only."""
    d = Design("four")
    d.board(width_mm=50, height_mm=40, layers=4, areas={"HV": (1, 1, 20, 20)},
            cuts=[boardgeom.SlotBarrier(at=20, axis="x", width_mm=2, edge_mm=8)])
    out, problems = boardgeom.board_json(d)
    assert problems == [] and out["layers"] == 4
    assert out["keepouts"] and all(k["layers"] == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"] for k in out["keepouts"])
    assert boardgeom.merge(out, {"layers": 2})[1] == [("layers", 4, 2)]
    d2 = Design("two")
    d2.board(width_mm=50, height_mm=40)
    assert boardgeom.board_json(d2)[0]["layers"] == 2
    d3 = Design("three")
    d3.board(width_mm=50, height_mm=40, layers=3)
    assert "layers must be an even number" in boardgeom.board_json(d3)[1][0]


MAKE = """
import sys, pcbnew
mm, V = pcbnew.FromMM, lambda x, y: pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
b = pcbnew.BOARD(); b.SetCopperLayerCount(4)
r = pcbnew.PCB_SHAPE(b); r.SetShape(pcbnew.SHAPE_T_RECT); r.SetStart(V(0, 0)); r.SetEnd(V(30, 20))
r.SetLayer(pcbnew.Edge_Cuts); r.SetWidth(mm(0.1)); b.Add(r)
n = pcbnew.NETINFO_ITEM(b, "GND"); b.Add(n)
for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):
    z = pcbnew.ZONE(b); z.SetLayer(layer); z.SetNet(n)
    z.Outline().NewOutline()
    for x, y in ((1, 1), (29, 1), (29, 19), (1, 19)):
        z.Outline().Append(mm(x), mm(y))
    b.Add(z)
for x in (5, 25):
    v = pcbnew.PCB_VIA(b); v.SetPosition(V(x, 10)); v.SetDrill(mm(0.3)); v.SetWidth(mm(0.6)); v.SetNet(n); b.Add(v)
t = pcbnew.PCB_TRACK(b); t.SetStart(V(5, 10)); t.SetEnd(V(25, 10)); t.SetWidth(mm(0.3)); t.SetLayer(pcbnew.F_Cu)
t.SetNet(n); b.Add(t)
pcbnew.SaveBoard(sys.argv[1], b)
"""


@pytest.mark.kicad
def test_four_layer_board_exports_its_inner_layers(tmp_path):
    """KiCad's own export of a 4-layer board, gate included; then the old layer list, which the gate must refuse."""
    script, pcb = tmp_path / "make.py", tmp_path / "four.kicad_pcb"
    script.write_text(MAKE)
    r = F.tool(["python3", str(script), str(pcb)])
    if not pcb.exists():
        pytest.skip(f"no pcbnew: {r.stderr[-200:]}")
    args = [str(pcb), str(tmp_path / "fab"), "--no-silk", "--no-review", "--no-render"]
    assert F.main(args) == 0
    rep = json.loads((tmp_path / "fab" / "fab-report.json").read_text())
    assert [x["layer"] for x in rep["layers"]] == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"] and rep["package_problems"] == []
    assert all(x["objects"] for x in rep["layers"][:3])
    z = tmp_path / "fab" / "four-gerbers.zip"
    assert sum("In" in n for n in zipfile.ZipFile(z).namelist()) == 2
    real = F.tool

    def two_layers(cmd, timeout=1800):
        return real([c.replace("In1.Cu,In2.Cu,", "") for c in cmd], timeout)
    F.tool = two_layers
    try:
        assert F.main(args) == 1
    finally:
        F.tool = real
    rep = json.loads((tmp_path / "fab" / "fab-report.json").read_text())
    assert rep["gate"] == "fail" and len(rep["package_problems"]) == 2 and not z.exists()
