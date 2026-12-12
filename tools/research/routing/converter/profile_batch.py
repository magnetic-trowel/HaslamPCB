# SPDX-License-Identifier: GPL-3.0-or-later
"""Warm-worker benchmark. Run from the repo root with the same environment as profile_routes.py."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from profile_routes import HERE, fixture


def commands(d, elastic):
    raw = str(d / "board.kicad_pcb")
    out = str(d / "elastic.kicad_pcb")
    policy = ["--optimization", str(d / "policy.json")]
    if elastic:
        yield "elastic", [raw, out, "--outline", "fixed", "--seed", "0", *policy]
    else:
        normal = str(d / "normal.kicad_pcb")
        yield "place", [
            raw,
            str(d / "placed.kicad_pcb"),
            "--seed",
            "0",
            "--workers",
            "1",
            "--time",
            "30",
            "--drc",
            "on",
        ]
        yield "route", [raw, normal, "--seed", "0", "--time", "60", "--workdir", str(d / "stages")]
        yield "copper", [
            normal,
            str(d / "final.kicad_pcb"),
            "--mode",
            "vector",
            "--vector-out",
            "zones",
            "--neck",
            "selective",
            *policy,
        ]


def measure(d, name, pitch, hot, *, adaptive=False, peak_only=False):
    """Rescore the written copper, with the same prescribed spectrum at each AC fundamental."""
    from haslam.physics import operating_copper
    from shapely.geometry import box
    import probe
    import itertools

    b = probe.load(d / (name + ".kicad_pcb"))
    if b.zones:
        raise ValueError("Expected zone-free fixture")
    limits = json.loads((d / "policy.json").read_text())["nets"]
    samples = []
    for vin, hz, vout in itertools.product([12, 48, 120, 240], [0, 50, 60, 400], [5.1, 9, 12, 20]):
        if peak_only and (vin, hz, vout) != (12, 400, 20):
            continue
        case = dict(vin=vin, hz=hz, vout=vout, loss_mw=0.0, drop_mv=0.0, rise_c=0.0, nodes=0, fail=[])
        for i, (net, src, dst, x, z, y) in enumerate(probe.rails):
            if "GND" in net:
                x, z = z, x
            pads = [
                (f"{ref}.{i+1}", box(u - 1, y - 1, u + 1, y + 1), ["F.Cu"]) for ref, u in [(src, x), (dst, z)]
            ]
            spec = dict(limits[net], adaptive_mesh=adaptive)
            if i < 2:
                spec["amps"] = 3 * vout / (vin * 0.9)
                if hot and hz:
                    spec["amps"] /= 0.96
                    spec["harmonics"] = [dict(h, hz=hz * k) for k, h in zip((1, 3), spec["harmonics"])]
                else:
                    spec.pop("harmonics", None)
                    spec["hz"] = hz
            r = operating_copper.evaluate(
                spec, net, b.tracks, b.vias, pads, {}, spec["injections"], pitch=pitch
            )
            if r["resistance_model"] != "sheet":
                raise RuntimeError(r)
            case["nodes"] += r["mesh_nodes"]
            case["loss_mw"] += 1000 * r["loss_w"]
            case["drop_mv"] = max(case["drop_mv"], r["drop_mv"])
            case["rise_c"] = max(case["rise_c"], r["hot_rise_c"])
            case["fail"].extend(net + "/" + k for k in r["physics_fail"])
        samples.append(case)
    return samples


def mesh_sweep(d, name, hot):
    for pitch, adaptive in [(0.25, False), (0.25, True), (0.125, False)]:
        result = measure(d, name, pitch, hot, adaptive=adaptive, peak_only=True)[0]
        print(name, pitch, adaptive, result, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--path", choices=["normal", "elastic"], required=True)
    parser.add_argument("--hot", action="store_true")
    parser.add_argument("--lengths", nargs="+", type=int, default=[0, 1, 16, 16, 16])
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    elastic = args.path == "elastic"
    folders = []
    for index, length in enumerate(args.lengths):
        d = root / f"{index}-{length}"
        d.mkdir()
        fixture(d, length)
        if args.hot:
            shutil.copy(HERE / "hot-policy.json", d / "policy.json")
        folders.append(d)
    env = dict(os.environ, HASLAM_STAGE_CACHE=str(root / "stages"))
    with (root / "jobs.jsonl").open("w") as jobs:
        for d in folders:
            for kind, argv in commands(d, elastic):
                argv += ["--report", str(d / (kind + ".json"))]
                print(json.dumps(dict(stage=kind, args=argv, log=str(d / (kind + ".log")))), file=jobs)
    import psutil

    with (root / "jobs.jsonl").open() as jobs, (root / "response.jsonl").open("w") as responses:
        t = time.perf_counter()
        p = psutil.Popen([sys.executable, "-m", "haslam.route.worker"], stdin=jobs, stdout=responses, env=env)
        peak = 0
        while p.poll() is None:
            try:
                peak = max(peak, sum(x.memory_info().rss for x in [p, *p.children(recursive=True)]))
            except psutil.NoSuchProcess:
                pass
            time.sleep(0.02)
        if p.returncode:
            raise RuntimeError(p.returncode)
        metrics = dict(wall_s=time.perf_counter() - t, peak_mib=peak / 1048576)
        (root / "summary.json").write_text(json.dumps(metrics))
        print(metrics, flush=True)
    for d in folders:
        if not elastic and (d / "placed.kicad_pcb").read_bytes() != (d / "board.kicad_pcb").read_bytes():
            raise ValueError("Fixed placement changed")
        r = json.loads((d / ("elastic.json" if elastic else "copper.json")).read_text())
        if elastic and (r["stages"].get("error") or r["stages"].get("failed") or not r["power"]["accepted"]):
            raise ValueError(r["stages"])
        verdict = r["judge" if elastic else "drc_out"]
        if verdict["unconnected"] or (verdict["counts"] if elastic else verdict["errors"]):
            raise ValueError(verdict)
        name = "elastic" if elastic else "final"
        samples = measure(d, name, 0.125, args.hot)
        (d / "measured.json").write_text(json.dumps(samples, indent=1))
        if d == folders[2]:
            mesh_sweep(d, name, args.hot)


if __name__ == "__main__":
    main()
