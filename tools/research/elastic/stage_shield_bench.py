# SPDX-License-Identifier: GPL-3.0-or-later
"""Refill and compare a return detour beneath a switching trace and a quiet trace."""

import argparse
import itertools
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import shapely as sh
from haslam.board.kicad_file import load
from haslam.em.mesh import Layer, Mesh
from haslam.em.static import Stack
from haslam.route import critical_write as cw
from haslam.route import drc
from haslam.route.critical_recheck import fills_of, pad_poly
from haslam.stage import copper_shield as cs
from stage_states_bench import board_text


def fixture(offset):
    text = board_text([], []).rsplit(")", 1)[0]
    for name, layer, xy, width in [
        ("pulse", "F.Cu", [(2, 4), (10, 4)], 1.0),
        ("sense", "F.Cu", [(2, 4 + offset), (10, 4 + offset)], 0.5),
        ("return", "B.Cu", [(2, 4), (2, 8), (10, 8), (10, 4)], 1.0),
    ]:
        ref = "J" + str({"pulse": 2, "sense": 3, "return": 4}[name])
        text += f'    (footprint "probe" (layer "{layer}") (at 0 0) (property "Reference" "{ref}" (at 0 0) (layer "F.SilkS") (hide yes))\n'
        for k, (x, y) in enumerate([xy[0], xy[-1]]):
            text += f'    (pad "{k + 1}" smd rect (at {x} {y}) (size {width} {width}) (layers "{layer}") (net "{name}"))\n'
        text += ")\n"
        for u, v in itertools.pairwise(xy):
            text += cw.track_sexpr(name, layer, width, u, v)
    return text + ")\n"


def window(b, f, p, h):
    t = 0.035
    m = Mesh.over(0, 0, 12, 10, p, [Layer("F.Cu", h + t, t), Layer("B.Cu", 0, t)])
    for track in b.tracks:
        m.paint(
            int(track.layer == "B.Cu"),
            track.net,
            sh.LineString([track.start, track.end]).buffer(track.width / 2),
        )
    for n, layers in f.items():
        for layer, parts in layers.items():
            m.paint(int(layer == "B.Cu"), n, sh.union_all(parts))
    for fp in b.footprints:
        for pad in fp.pads:
            layer = int("B.Cu" in pad.layers)
            m.paint(layer, pad.net, pad_poly(fp, pad, m.layers[layer].name))
    x, y = m.centres()
    for i in [0, 1]:
        for j, u in enumerate([2, 10]):
            m.terminal(str(i) + str(j), i, mask=(abs(x - u) < 0.5) & (abs(y - 4) < 0.5))
    m.part("01", "11")
    freqs = (5e5, 3e7)
    return SimpleNamespace(
        m=m,
        sw_net="pulse",
        stack=(Stack([0, h * 0.001], [4.2]), [h * 0.001, 0.0]),
        f_fund=freqs[0],
        f_edge=freqs[1],
        lumped={v: list(m.lumped) for v in freqs},
        rscale={v: None for v in freqs},
        inj={v: {"00": 1.0, "10": -1.0} for v in freqs},
        source="fixture",
    )


def read(path):
    report = drc.run(path, path.with_suffix(".json"), cache=False)
    status = drc.summary(report)
    if (
        status["errors"]
        or status["unconnected"]
        or any(
            v["type"] in ("copper_sliver", "track_dangling", "isolated_copper")
            for v in report["violations"]
        )
    ):
        raise ValueError(status)
    return load(str(path)), fills_of(str(path))


def uniform(r, area):
    lo = 0.0
    hi = sh.box(*r.allowed.bounds).length
    best = None
    for _ in range(24):
        mid = (lo + hi) / 2
        try:
            q = r.clean(r.fixed.buffer(mid))
        except ValueError:
            lo = mid
            continue
        if (q - r.fixed).area > area:
            hi = mid
        else:
            lo = mid
            best = q
    if best is None:
        raise ValueError("no matched control")
    return best


def run(folder, offset, h):
    if not np.isfinite([offset, h]).all() or h <= 0 or not 1.25 <= offset <= 4:
        raise ValueError("invalid stack or tap spacing")
    folder.mkdir()
    path = folder / "base.kicad_pcb"
    with cw.seeded_uuids(cw.uuid_seed("shield", offset, h)):
        path.write_text(fixture(offset))
        b, f = read(path)
        w = window(b, f, 0.25, h)
        field = cs.coupling(w, "sense")
        r = cs.ground_room(
            b,
            f,
            "return",
            "B.Cu",
            room=sh.box(1, 2, 11, 8),
            protected=sh.Polygon(),
            minimum=0.25,
            guard_mm=0.025,
        )
        trials = {}
        for price in [None, 0.0, 0.5, 1.0, "uniform", "image", 2.0]:
            try:
                if price is None:
                    board, fills = b, f
                else:
                    if price == "image":
                        shape = cs.image_front(w, r, fraction=0.05)
                    elif price == "uniform":
                        ref = cs.shield(w, field, r, price=1.0)
                        shape = uniform(r, (ref - r.fixed).area)
                    else:
                        shape = cs.shield(w, field, r, price=price)
                    trial = folder / f"p{price}.kicad_pcb"
                    cw.append_items(path, trial, zones=r.zones(shape))
                    board, fills = read(trial)
                g = sh.union_all(fills.get("return", {}).get("B.Cu", []))
                if price is not None and (g - r.fixed).area <= 0:
                    raise ValueError("vanished return")
                trials[price] = [
                    cs.measure(window(board, fills, p, h), "sense")
                    for p in [0.25, 0.125]
                ]
                print(
                    json.dumps(
                        {
                            "price": price,
                            "area": (g - r.fixed).area,
                            "levels": trials[price],
                        }
                    ),
                    flush=True,
                )
            except (ValueError, ArithmeticError) as e:
                print(json.dumps({"price": price, "rejected": str(e)}), flush=True)

    if trials:
        print(json.dumps({"frontier": cs.frontier(trials)}))


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("folder", type=Path)
    a.add_argument("--gap", type=float, default=0.2)
    a.add_argument("--offset", type=float, default=1.5)
    args = a.parse_args()
    run(args.folder, args.offset, args.gap)
