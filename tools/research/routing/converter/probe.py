# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from repo root with haslam installed. Abstract test geometry only."""

import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

from shapely.geometry import box, LineString
from shapely.ops import unary_union
from haslam.board.kicad_file import load
from haslam.route import power_copper as pc

sys.path[:0] = ["haslam/tests", "tools/research/llm-design/synth/scripts"]
import critical_fixtures as F
import width_check as wc

# Input port -> ideal isolated converter -> lumped USB-C port.
rails = [
    ("VIN", "J1", "U1", 104, 134, 106),
    ("PGND", "U1", "J1", 104, 134, 113),
    ("VBUS", "U1", "J2", 142, 172, 106),
    ("GND", "J2", "U1", 142, 172, 113),
]
F.SIZE = (76, 20)


def fixture(d, length, split):
    parts = []
    seg = ""
    for i, (net, src, dst, x, z, y) in enumerate(rails):
        for j, u in enumerate((x, z)):
            ref = ("J1", "U1", "J2")[0 if u == 104 else 2 if u == 172 else 1]
            pad = (str(i + 1), net, 0, 0, 2, 2, "smd", 0, net, "passive")
            parts.append((ref, ref, "Test:Port", u, y, 0, [pad], (1, 1)))
        points = [x, x + 2, z - 2, z] if split else [x, z]
        for k, (left, right) in enumerate(zip(points, points[1:])):
            seg += f'\t(segment\n\t\t(start {left} {y})\n\t\t(end {right} {y})\n\t\t(width 0.25)\n\t\t(layer "F.Cu")\n\t\t(net "{net}")\n\t\t(uuid "{F._u(500+10*i+k)}")\n\t)\n'
        if length and net in ("VIN", "VBUS"):
            for j, v in enumerate((y - 1.05, y + 1.05)):
                r = f"X{i}{j}"
                pad = ("1", r, 0, 0, length, 1, "smd", 0, "", "passive")
                parts.append((r, r, "Test:Obstacle", (x + z) / 2, v, 0, [pad], (length / 2, 0.5)))
    F.PARTS = []
    for ref in sorted({p[0] for p in parts}):
        group = [p for p in parts if p[0] == ref]
        _, val, lib, x, y, rot, _, size = group[0]
        pads = [(a, b, u - x, v - y, *tail) for _, _, _, u, v, _, [(a, b, _, _, *tail)], _ in group]
        F.PARTS.append((ref, val, lib, x, y, rot, pads, size))
    p = F.write_board(d)
    p.write_text(p.read_text().split("\t(zone\n")[0] + seg + "\t(embedded_fonts no)\n)\n")
    return p


def run(d, length, mode, split, cases, pitch, decisions=None):
    p = fixture(d, length, split)
    facts = d / "op.json"
    facts.write_text(
        json.dumps(dict(parts={"J1": dict(I_A=[0.07, 1.5, 60 / 10.8], I_sustained_A=1.5), "J2": dict(I_A=3)}))
    )
    brief = dict(nets={n: dict(role="ground" if "GND" in n else "rail") for n, *_ in rails})
    options = {}
    if mode.startswith("adaptive"):
        options.update(current_cap=float(mode[-1]), current_margin=1.6)
    if mode in ("cheapest", "efficiency"):
        options["optimization"] = dict(
            objective=mode,
            nets={
                n: dict(
                    amps=60 / 10.8 if i < 2 else 3,
                    drop_mv=25,
                    rise_c=10,
                    max_width_mm=6,
                    detour_mm=3.5,
                    hz=400 if i < 2 else 0,
                )
                for i, (n, *_) in enumerate(rails)
            },
        )
    obj = pc.PowerCopper(
        p,
        dict(
            **options,
            mode="widen" if mode.startswith("adaptive") else mode,
            vector_out="zones",
            neck="selective",
            operating=str(facts),
        ),
        info=F.synth_info(load(p)),
        brief=brief,
        fills={},
        log=lambda *a: None,
    )
    if "optimization" in options:
        obj.vector_or_widen()
        if decisions:
            with open(decisions, "a") as f:
                print(
                    json.dumps(dict(mode=mode, length=length, split=split, nets=obj.stats["optimization"])),
                    file=f,
                )
    elif mode == "vector":
        obj.select_necks()
        obj.grow_vector()
    else:
        obj.widen()
    dst = d / "result.kicad_pcb"
    obj.write(dst)
    tracks = load(dst).tracks
    if "optimization" in options:
        # Recheck the written tracks in the final Space, after all other nets
        # have committed their edits. This does not replace KiCad DRC.
        for t in tracks:
            if obj.sp.track_violations(t.net, t.layer, t.width, t.start, t.end, first=True):
                raise RuntimeError(f"Clearance failure after reload: {t}")
        if len({t.uuid for t in tracks}) != len(tracks):
            raise RuntimeError("Repeated track UUID")
    for i, (net, src, sink, x, z, y) in enumerate(rails):
        ts = [t for t in tracks if t.net == net]
        zones = [g for n, l, g, _ in obj.zones if n == net]
        geom = unary_union(zones + [LineString([t.start, t.end]).buffer(t.width / 2) for t in ts])
        # Cauchy-Schwarz lower bound on DC resistance for each 1 mm slab.
        areas = [geom.intersection(box(u, 100, u + 1, 120)).area for u in range(x + 1, z - 1)]
        squares = sum(1 / a for a in areas)
        a, b = (z, x) if "GND" in net else (x, z)
        pads = [(f"{r}.{i+1}", box(u - 1, y - 1, u + 1, y + 1), ["F.Cu"]) for r, u in [(src, a), (sink, b)]]
        for vin, hz, v in cases:
            # Assumed sinusoidal AC and unity PF. Output remains DC.
            amps = v * 3 / (vin * 0.9) if i < 2 else 3
            verdict = wc.physics_net(
                net,
                tracks,
                [],
                pads,
                {"F.Cu": zones} if zones else {},
                {pads[0][0]: 1, pads[1][0]: -1},
                amps,
                10,
                v_allow=0.025,
                frequency_hz=hz if i < 2 else 0,
                pitch=pitch,
            )
            mv = squares * wc.RHO_CU / 35e-6 * amps * 1000
            yield dict(
                area_mm2=geom.area,
                Vin=vin,
                Hz=hz,
                split=split,
                mode=mode,
                obstacle_mm=length,
                net=net,
                Vout=v,
                A=round(amps, 3),
                allocated_A=round(obj.current[net], 3),
                zones=len(zones),
                mid_width_mm=round(geom.intersection(LineString([(x + 15, 100), (x + 15, 120)])).length, 3),
                gate_mV=verdict.get("drop_mv"),
                model=verdict["resistance_model"],
                net_Hz=verdict["frequency_hz"],
                R_mOhm=verdict["resistance_ohm"] * 1000 if "resistance_ohm" in verdict else None,
                loss_mW=verdict["loss_w"] * 1000 if "loss_w" in verdict else None,
                note=verdict.get("resistance_note", ""),
                min_mV=round(mv, 2),
                min_mW=round(mv * amps, 2),
                rise_C=verdict.get("hot_rise_c"),
                fail=",".join(verdict["physics_fail"]) or "-",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", action="store_true")
    parser.add_argument("--pitch", type=float, default=0.25, help="target mesh pitch in mm")
    parser.add_argument("--decisions")
    parser.add_argument(
        "--modes",
        nargs="+",
        choices=["widen", "vector", "adaptive4", "adaptive5", "adaptive6", "cheapest", "efficiency"],
        default=["widen", "vector", "adaptive4", "adaptive5", "adaptive6", "cheapest", "efficiency"],
    )
    args = parser.parse_args()
    if args.decisions:
        Path(args.decisions).write_text("")
    cases = (
        [(vin, hz, v) for vin in (12, 48, 120, 240) for hz in (0, 50, 60, 400) for v in (5.1, 9, 12, 20)]
        if args.matrix
        else [(12, 0, v) for v in (5.1, 9, 12, 20)]
    )
    with tempfile.TemporaryDirectory() as tmp:
        rows = [
            r
            for l in (0, 1, 16)
            for m in args.modes
            for split in (0, 1)
            for r in run(Path(tmp), l, m, split, cases, args.pitch, args.decisions)
        ]
    w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
