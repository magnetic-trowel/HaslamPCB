# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-solve two stage_pair_bench fixtures, including a finer DC heat source."""

import argparse
import json
from pathlib import Path

import numpy as np
from haslam.board.kicad_file import load
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage import dc_screen, thermal
from haslam.stage.copper_exchange import compare_records, exchange
from shapely.geometry import box
from stage_pair_bench import fixture

NETS = ("rail", "second")


def measure(folder, report):
    record = json.loads((folder / "metrics.json").read_text())
    h = record["spacing"]
    c = fixture(record["seed"], spacing=h, topology=record["topology"])
    path = folder / "trial.kicad_pcb"
    status = drc.summary(drc.run(path, report, cache=False))
    if status["unconnected"] or status["errors"]:
        raise ValueError("DRC")
    b = load(str(path))
    expected = {
        (str(3 * j + i + 1), net, x, y)
        for j, (net, y) in enumerate(zip(NETS, (1, 9)))
        for i, x in enumerate((1, h + 1, 2 * h + 1))
    }
    pads = [p for f in b.footprints for p in f.pads]
    if (
        len(b.footprints) != 1
        or b.footprints[0].ref != "J1"
        or b.footprints[0].rot != 0
        or b.tracks
        or b.vias
        or len(pads) != 6
        or {(p.number, p.net, p.x, p.y) for p in pads} != expected
        or any(
            p.shape != "rect"
            or p.kind != "smd"
            or p.size != (1, 1)
            or p.layers != ["F.Cu"]
            for p in pads
        )
        or list(b.stackup.cu_thickness) != [0.035, 0.035]
    ):
        raise ValueError("fixture contact or stack changed")
    fills = fills_of(str(path))
    terms = record["terminals"]
    if terms != {
        name: {f"J1.{3 * j + i + 1}": r.loads[:, i].tolist() for i in range(3)}
        for j, (name, r) in enumerate(zip(NETS, c.rails))
    }:
        raise ValueError("changed operating states")
    samples = []
    for i in range(len(c.rails[0].loads)):
        inj = {pin: values[i] for u in terms.values() for pin, values in u.items()}
        plan = {
            "parts": {},
            "unknown": [],
            "sinks": [],
            "h": 10.0,
            "ambient": 25.0,
            "injection": inj,
        }
        for pitch, grid in [(0.125, 0.175), (0.1, 0.0875)]:
            scene = thermal.Scene(b, fills, plan, pitch=grid, budget=90000)
            if scene.grid.pitch != grid:
                raise ValueError("thermal grid capped")
            if pitch != 0.125:
                scene.q.fill(0)
                scene.rows = dc_screen.screen(
                    b,
                    fills,
                    [],
                    inj,
                    pitch=2 * pitch,
                    heat_grid=scene.grid.spec,
                    heat_out=dict(zip(scene.grid.names, scene.q)),
                )
            by_net = {v["net"]: v for v in scene.rows}
            if set(by_net) != set(NETS) or any(
                v["state"] != "nominal" for v in scene.rows
            ):
                raise ValueError("missing DC")
            res = scene.solve()
            if res["state"] != "estimated" or abs(res["energy_residual_W"]) > 1e-7:
                raise ValueError("thermal")
            samples.append(
                {
                    "state": i,
                    "pitch": pitch,
                    "thermal_pitch": grid,
                    "rails": [
                        [
                            by_net[n]["loss_W"] * 1000,
                            by_net[n]["drop_mV"],
                            by_net[n]["rise_K"],
                        ]
                        for n in NETS
                    ],
                    "peak_A_mm2": [by_net[n]["peak_A_mm2"] for n in NETS],
                    "nodes": [by_net[n]["nodes"] for n in NETS],
                    "K": res["peak_rise_K"],
                }
            )
    return {**status, "terminals": terms, "rows": samples, "spacing": h}, fills


def verify(parent, trial, out):
    out.mkdir()
    a, old = measure(parent, out / "before.json")
    b, new = measure(trial, out / "after.json")
    h = a["spacing"]
    if h != b["spacing"]:
        raise ValueError("changed fixture")
    deltas = exchange(
        old,
        new,
        layer="F.Cu",
        nets=NETS,
        room=box(0.5, 0.5, 1.5 + 2 * h, 9.5),
        required={
            "rail": box(0.7, 0.7, 2 * h + 1.3, 1.4),
            "second": box(0.7, 8.6, 2 * h + 1.3, 9.3),
        },
        minimum=0.2,
        clearance=0.25,
    )
    verdict = compare_records(a, b, nets=NETS, path_limit_K=10)
    for r in (a, b):
        for u, v in zip(r["rows"][::2], r["rows"][1::2], strict=True):
            if np.any(np.array(v["nodes"]) <= u["nodes"]):
                raise ValueError("DC mesh did not refine")
    area = {n: [d.added.area, d.removed.area] for (_, n), d in deltas.items()}
    # Local density peaks around ideal pad corners are mesh sensitive.
    # Keep a separate hold flag even when all port measurements improve.
    density_rise = any(
        np.any(np.array(v["peak_A_mm2"]) > u["peak_A_mm2"])
        for u, v in zip(a["rows"], b["rows"], strict=True)
    )
    result = {
        "before": a,
        "after": b,
        "decision": verdict,
        "delta_mm2": area,
        "density_review": bool(density_rise),
        "capacity_verified": False,
    }
    (out / "comparison.json").write_text(json.dumps(result))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for arg in ("parent", "trial", "out"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    result = verify(args.parent, args.trial, args.out)
    print(
        result["decision"],
        "density review" if result["density_review"] else "capacity unverified",
    )
