# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Exercise a power19.json pipeline result on a stripped, renamed KiCad fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys

from haslam.board.kicad_file import load
from haslam.board.pcbnew_io import kicad_python
from haslam.module import apply
from haslam.stage import integrate
from haslam.stage.converter import bind

SYNTH = Path(__file__).resolve().parents[1] / "llm-design/synth"
sys.path[:0] = [str(SYNTH/"src"), str(SYNTH/"scripts")]
from haslamsynth.ir import Design, PartDef, PinDef
from pipeline import Ctx, bind_power
from kicad_command import kicad_cli


def verify(directory):
    ctx = Ctx(directory)
    if not ctx.gate_ok("power") or ctx.out.exists():
        raise ValueError("use a fresh test directory after the power stage, with no existing out")
    recipe = Path(ctx.status["power"]["recipe"])
    r = json.loads(recipe.read_text())
    d = Design("host-test")
    b = d.block("supply")
    # Synthetic pin lists for the IR test only. No ratings or production qualification.
    cards = {p["value"]: PartDef(mpn=p["value"], pins=[PinDef(q["number"]) for q in p["pads"]],
                                 footprint="Test:Land") for p in r["parts"].values()}
    cv = b.power_module(cards, vin=d.net("BAT"), vout=d.net("CORE"), gnd=d.net("GND"), recipe=recipe)
    assert cv.i_out == (.005, .01025, .05) and cv.ref == "U301"
    ctx.out.mkdir()
    board = ctx.out / (ctx.slug + ".kicad_pcb")
    source = recipe.parent / "search/selected" / r["selection"]["choices"][0]["board"]
    # The no-pour DRL fixture writes its two jacks last, followed by all copper.
    s, sep, tail = source.read_text().partition('(footprint "M9:Input"')
    assert sep and '(segment ' in tail and '(segment ' not in s
    s += ')'
    for k, v in r["parts"].items():
        s = s.replace(f'"{k}"', '"'+v["ref"]+'"')
    board.write_text(s.replace('"VIN"', '"BAT"').replace('"OUT"', '"CORE"'))
    subprocess.run([*kicad_python(), "-c", """
import pcbnew, sys
p = sys.argv[1]
b = pcbnew.LoadBoard(p)
pcbnew.SaveBoard(p,b)
""", str(board)], check=True)
    folder = bind_power(ctx)
    modules = integrate.load_modules(integrate.module_files(board, folder))
    host = load(board)
    assert integrate.front(host, integrate.menus(modules))[modules[0][1]["source"]["cell"]]["front"]
    assert integrate.hold(board, ctx.out/"held.kicad_pcb", modules)["held"]
    dst = ctx.out/"placed.kicad_pcb"
    result = apply(board, dst, modules[0][0], cv.ref, at=(35,28,0))
    assert set(result["locked"]) == {p["ref"] for p in r["parts"].values()}
    report = ctx.out/"report.json"
    subprocess.run([*kicad_cli(), "pcb", "drc", "--refill-zones",
                    "--severity-error", "--format", "json", "-o", report, dst], check=True)
    drc = json.loads(report.read_text())
    assert not drc["unconnected_items"] and not drc["violations"]
    for field in ("stack", "value", "land", "net"):
        bad = json.loads(recipe.read_text())
        c = bad["parts"]["C1"]
        if field == "stack":
            bad["stack"]["er"] = [1.]
        elif field == "value":
            c["value"] = "wrong"
        elif field == "land":
            c["pads"][0]["land"][0] += .1
        else:
            c["pads"][0]["net"] = "GND"
        try:
            bind(host, bad)
        except ValueError:
            continue
        raise AssertionError("accepted altered "+field)
    print("PASS schematic wiring, binding, stage hold, rotated transfer, DRC, four mismatch checks")


if __name__ == "__main__":
    verify(sys.argv[1])
