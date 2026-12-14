# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic shared corridor experiment on KiCad fills."""

import argparse
import json
import resource
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from haslam.board.kicad_file import load
from haslam.physics import copper_sheet, width
from haslam.route import critical_write as cw
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage.copper_pair import Corridor
from haslam.stage.thermal import Scene
from shapely.affinity import translate
from shapely.geometry import box
from shapely.ops import unary_union
from stage_states_bench import board_text


def fixture(seed, pitch=0.32, n=7, spacing=5, topology="center"):
    rng = np.random.default_rng(seed)
    loads = []
    for j in range(2):
        # Two independently loaded branches joining the center terminal.
        a, b = rng.uniform(0.1, 3.5, (2, 2))
        if seed in (0, 1):
            a = b = np.full(2, 3 if seed == 0 or j == 0 else 1.5)
        if seed == 2:
            a, b = np.full((2, 2), [3, 0] if j == 0 else [0, 3])
        row = np.array([[x, -x - y, y] for x, y in [a, b]])
        if topology == "opposed":
            row = -row[:, [1, 0, 2] if j == 0 else [2, 0, 1]]
        elif topology != "center":
            raise ValueError("unknown topology")
        loads.append(row)
    return Corridor(
        np.linspace(0, 2 * spacing + 1, n),
        9,
        1,
        [[(0, 1), (spacing, spacing + 1), (2 * spacing, 2 * spacing + 1)]] * 2,
        loads,
        thickness=0.035,
        pitch=pitch,
        gap=0.4,
        clearance=0.27,
        minimum=0.2,
    )


def simple(c):
    # Longitudinal strip approximation. Equalize peak current density.
    i = np.array([np.abs(r.loads[:, [0, 2]]).max(0) for r in c.rails])
    a, b = np.clip(c.total * i[0] / i.sum(0), c.low, c.total - c.low)
    return np.clip(
        (a + b) / 2 + np.sign(b - a) * (c.x - c.x[-1] / 2) * c.slew[0] / c.x[1],
        min(a, b),
        max(a, b),
    )


def run(job):
    root, seed, method, spacing, topology = job
    dest = root / f"{seed}-{method}"
    dest.mkdir()
    t = time.monotonic()
    out = {"seed": seed, "method": method, "spacing": spacing, "topology": topology}
    try:
        c = fixture(seed, spacing=spacing, topology=topology)
        if method in ("taper", "trapezoid"):
            c = fixture(seed, 0.32, 2 if method == "taper" else 4, spacing, topology)
        w = {
            "taper": lambda: c.optimize(objective="pareto", reference=c.optimize(True)),
            "trapezoid": lambda: c.optimize(
                objective="pareto", reference=c.optimize(True)
            ),
            "equal": lambda: np.full(len(c.x), c.total / 2),
            "straight": lambda: c.optimize(True),
            "strip": lambda: simple(c),
            "shape": c.optimize,
            "pareto": lambda: c.optimize(
                objective="pareto", reference=c.optimize(True)
            ),
            "rails": lambda: c.optimize(objective="rails", reference=c.optimize(True)),
            "linear": lambda: np.interp(
                c.x,
                [0, c.x[-1]],
                fixture(seed, 0.32, 2, spacing, topology).optimize(
                    objective="balanced"
                ),
            ),
            "drop": lambda: c.optimize(objective="drop"),
            "balanced": lambda: c.optimize(objective="balanced"),
            "guarded": lambda: c.optimize(preserve_drop=True),
            "fine": lambda: fixture(seed, 0.16, 13, spacing, topology).optimize(),
        }[method]()
        if method == "fine":
            c = fixture(seed, 0.16, 13, spacing, topology)
        out.update(
            w=w.tolist(),
            pred=(c.evaluate(w)[0] * 1000).tolist(),
            opt_s=time.monotonic() - t,
        )
        pads = [(x, y) for y in [1, 9] for x in [1, 1 + spacing, 1 + 2 * spacing]]
        text = board_text(pads, []).replace(
            "(end 12 10)", f"(end {2 * spacing + 2} 10)"
        )
        for k in (4, 5, 6):
            text = text.replace(
                next(l for l in text.splitlines() if f'(pad "{k}"' in l),
                next(l for l in text.splitlines() if f'(pad "{k}"' in l).replace(
                    '"rail"', '"second"'
                ),
            )
        src = dest / "base.kicad_pcb"
        src.write_text(text)
        path = dest / "trial.kicad_pcb"
        names = ["rail", "second"]
        shapes = [translate(p, 0.5, 0.5) for p in c.polygons(w)]
        zones = c.zones(load(str(src)), names, "F.Cu", (0.5, 0.5), w, clearance=0.25)
        with cw.seeded_uuids(cw.uuid_seed("pair", seed, method)):
            cw.append_items(src, path, zones=zones)
        info = drc.summary(drc.run(path, dest / "drc.json", cache=False))
        out.update(info)
        if info["errors"] or info["unconnected"]:
            raise ValueError("DRC")
        b = load(str(path))
        fills = fills_of(str(path))
        geo = [unary_union(fills[name]["F.Cu"]) for name in names]
        out.update(
            area=[p.area for p in geo],
            gap=geo[0].distance(geo[1]),
            refill_s=time.monotonic() - t - out["opt_s"],
        )
        if out["gap"] < 0.25 or any(
            p.geom_type != "Polygon" or p.difference(q.buffer(0.002)).area > 1e-6
            for p, q in zip(geo, shapes)
        ):
            raise ValueError("fill")
        film = (
            width.film_g(width.W_SHEET, 0.035, 10.0, True, "ipc2221")
            * 1e-3
            / width.W_SHEET
        )
        rows = []
        peak_density = []
        for i in range(len(c.rails[0].loads)):
            inj = {}
            for j, r in enumerate(c.rails):
                inj.update(
                    {f"J1.{j * 3 + k + 1}": float(a) for k, a in enumerate(r.loads[i])}
                )
            for h, th in [(0.25, 0.35), (0.125, 0.175)]:
                stats = []
                for j, r in enumerate(c.rails):
                    contacts = [
                        (str(k), box(x - 0.5, y - 0.5, x + 0.5, y + 0.5), ["F.Cu"])
                        for k, (x, y) in enumerate(pads[j * 3 : j * 3 + 3])
                    ]
                    if not all(
                        geo[j].intersection(p).area > 0.95 for _, p, _ in contacts
                    ):
                        raise ValueError("contact")
                    v = r.loads[i]
                    amps = v[v > 0].sum()
                    m = copper_sheet.evaluate(
                        names[j],
                        [],
                        [],
                        contacts,
                        fills[names[j]],
                        {str(k): a for k, a in enumerate(v)},
                        {"F.Cu": 0.035},
                        1.6,
                        {"F.Cu": film},
                        pitch=h,
                    )
                    peak_density.append(float(m["j"] * amps))
                    stats.append(
                        [
                            m["power"] * amps**2 * 1000,
                            m["drop"] * amps * 1000,
                            m["rise"] * amps**2,
                        ]
                    )
                scene = Scene(
                    b,
                    fills,
                    {
                        "parts": {},
                        "unknown": [],
                        "sinks": [],
                        "h": 10.0,
                        "ambient": 25.0,
                        "injection": inj,
                    },
                    pitch=th,
                    budget=90000,
                )
                if len(scene.rows) != 2 or any(
                    r["state"] != "nominal" for r in scene.rows
                ):
                    raise ValueError(str(scene.rows))
                res = scene.solve()
                if res["state"] != "estimated" or abs(res["energy_residual_W"]) > 1e-7:
                    raise ValueError("thermal")
                rows.append(
                    {
                        "state": i,
                        "pitch": h,
                        "thermal_pitch": scene.grid.pitch,
                        "rails": stats,
                        "mW": sum(z[0] for z in stats),
                        "K": res["peak_rise_K"],
                    }
                )
        out.update(
            rows=rows,
            peak_A_mm2=peak_density,
            terminals={
                name: {
                    f"J1.{3 * j + i + 1}": rail.loads[:, i].tolist() for i in range(3)
                }
                for j, (rail, name) in enumerate(zip(c.rails, names))
            },
        )
    except Exception:  # noqa: BLE001 - retain traceback for every failed experiment
        import traceback

        out["failure"] = traceback.format_exc()
    out.update(
        seconds=time.monotonic() - t,
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    )
    (dest / "metrics.json").write_text(json.dumps(out))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument(
        "--methods", nargs="+", default=["equal", "straight", "strip", "shape"]
    )
    ap.add_argument("--spacing", type=int, default=5)
    ap.add_argument("--topology", choices=["center", "opposed"], default="center")
    args = ap.parse_args()
    args.root.mkdir()
    with ProcessPoolExecutor(3) as pool:
        for row in pool.map(
            run,
            [
                (args.root, s, m, args.spacing, args.topology)
                for s in args.seeds
                for m in args.methods
            ],
        ):
            print(json.dumps(row), flush=True)
