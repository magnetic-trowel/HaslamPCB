# SPDX-License-Identifier: GPL-3.0-or-later
"""Profile the two routing paths on identical locked converter fixtures (Linux, psutil)."""
import argparse
import csv
import itertools
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import time

from haslam import materials

import psutil

HERE = Path(__file__).resolve().parent


def stage(d, name, args, low_startup):
    def cpu():
        r = resource.getrusage(resource.RUSAGE_CHILDREN)
        return r.ru_utime + r.ru_stime

    env = os.environ.copy()
    env.setdefault("HASLAM_STAGE_CACHE", str(d / "stage-cache"))
    if low_startup and name == "normal":
        env["JAVA_TOOL_OPTIONS"] = (env.get("JAVA_TOOL_OPTIONS", "") + " -XX:TieredStopAtLevel=1 -Xms16m").strip()
        env["HASLAM_FR_XMX"] = "512m"
    t, c, peak = time.perf_counter(), cpu(), 0
    with (d / (name + ".log")).open("w") as out:
        p = psutil.Popen([sys.executable, "-m", *args.split()], cwd=d, env=env,
                         stdout=out, stderr=subprocess.STDOUT)
        while p.poll() is None:
            try:
                peak = max(peak, sum(x.memory_info().rss for x in [p, *p.children(recursive=True)]))
            except psutil.NoSuchProcess:
                pass
            time.sleep(.02)
    row = [name, round(time.perf_counter() - t, 3), round(cpu() - c, 3), round(peak / 1048576, 1), p.returncode]
    print(d, *row, flush=True)
    with (d / "timing.csv").open("a") as f:
        csv.writer(f).writerow(row)
    if p.returncode:
        raise subprocess.CalledProcessError(p.returncode, p.args)


def fixture(d, length):
    import probe
    p = probe.fixture(d, length, 0)
    text = p.read_text().split("\t(segment\n")[0]
    p.write_text(re.sub(r'(\t\(footprint "[^"]+"\n)', r'\1\t\t(locked yes)\n', text)
                 + "\t(embedded_fonts no)\n)\n")
    pro = p.with_suffix(".kicad_pro")
    project = json.loads(pro.read_text())
    project["text_variables"] = {"HASLAM_OPERATING": "op.json"}
    pro.write_text(json.dumps(project))
    (d / "op.json").write_text(json.dumps({"parts": {"J1": {"I_A": 60 / 10.8}, "J2": {"I_A": 3}}}))
    for name in ["normal", "final", "elastic"]:
        shutil.copy(pro, d / (name + ".kicad_pro"))
    shutil.copy(HERE / "policy.json", d / "policy.json")


def sweep(d, name, pitch, pf):
    """Reread the written geometry. Each frequency is a single sinusoid, PF is displacement only."""
    import probe
    from shapely.geometry import box
    from haslam.physics import width
    b = probe.load(d / (name + ".kicad_pcb"))
    if b.zones:
        raise ValueError("This fixture requires zone-free final geometry")
    cases = itertools.product([12, 48, 120, 240], [0, 50, 60, 400], [5.1, 9, 12, 20])
    paths = []
    for i, (n, src, dst, x, z, y) in enumerate(probe.rails):
        if "GND" in n:
            x, z = z, x
        pads = [(f"{ref}.{i+1}", box(u-1, y-1, u+1, y+1), ["F.Cu"]) for ref, u in [(src, x), (dst, z)]]
        paths.append((n, pads, {pads[0][0]: 1, pads[1][0]: -1}))
    with (d / f"{name}-{pitch}-{pf}.csv").open("w") as f:
        w = csv.writer(f)
        w.writerow("vin hz vout net arms drop_mv loss_mw rise_c nodes fail".split())
        for vin, hz, vout in cases:
            for i, (net, pads, inj) in enumerate(paths):
                amps = vout * 3 / (vin * .9 * (pf if hz else 1)) if i < 2 else 3
                r = width.physics_net(net, b.tracks, b.vias, pads, {}, inj, amps, 10,
                                      v_allow=.025, frequency_hz=hz if i < 2 else 0, pitch=pitch)
                if r["resistance_model"] != "sheet":
                    raise ValueError((net, r))
                w.writerow([vin, hz, vout, net, amps, r["drop_mv"], 1000*r["loss_w"],
                            r["hot_rise_c"], r["mesh_nodes"], "+".join(r["physics_fail"])])


def review(d, name):
    """Measure refinement error and separate hot-copper sensitivity from router verdicts."""
    def read(pitch, pf):
        with (d / f"{name}-{pitch}-{pf}.csv").open() as f:
            return list(csv.DictReader(f))

    def summary(rows, factor):
        losses, failed = [], []
        for i in range(0, len(rows), 4):
            case = rows[i:i+4]
            losses.append(sum(float(x["loss_mw"]) * factor for x in case))
            if any(x["fail"] or float(x["drop_mv"]) * factor > 22.5
                   or float(x["rise_c"]) * factor > 9 for x in case):
                failed.append([float(case[0][k]) for k in ("vin", "hz", "vout")])
        return dict(cases=len(losses), failed=failed, peak_loss_mw=max(losses),
                    peak_drop_mv=max(float(x["drop_mv"]) * factor for x in rows))

    coarse, fine, low_pf = read(.25, 1.), read(.125, 1.), read(.125, .8)
    assert len(coarse) == len(fine) == len(low_pf) == 256
    change = max(abs(float(x["loss_mw"]) / float(y["loss_mw"]) - 1)
                 for x, y in zip(coarse, fine))
    result = dict(max_relative_loss_change=change, nominal=summary(fine, 1.), pf08=summary(low_pf, 1.))
    # Sensitivity only. For these uniform tracks at <=400 Hz, change bulk
    # resistivity with fixed current sharing and fixed film conductance.
    from haslam.board.kicad_file import load
    if not load(d / (name + ".kicad_pcb")).vias:
        scale = 1 + materials.ALPHA_CU * (60 - materials.T_REF_C)
        result["pf08_uniform_60C"] = summary(low_pf, scale)
    return result


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("output", type=Path)
    a.add_argument("--length", type=int, choices=[0, 1, 16], default=16)
    a.add_argument("--small-jvm", action="store_true")
    a.add_argument("--score-only", action="store_true")
    args = a.parse_args()
    d = args.output.resolve()
    if not args.score_only:
        d.mkdir(parents=True)
        fixture(d, args.length)
        stage(d, "place", "haslam.cli place board.kicad_pcb placed.kicad_pcb --seed 0 "
              "--workers 1 --time 30 --report place.json --drc on", False)
        if ((d / "placed.kicad_pcb").read_bytes() != (d / "board.kicad_pcb").read_bytes()
                or not json.loads((d / "place.json").read_text())["legal"]):
            raise ValueError("Expected legal, fixed placement identical to input")
        stage(d, "normal", "haslam.route.cli route board.kicad_pcb normal.kicad_pcb --seed 0 "
              "--time 60 --report normal.json --workdir stages", args.small_jvm)
        stage(d, "copper", "haslam.route.power_copper normal.kicad_pcb final.kicad_pcb --mode vector "
              "--vector-out zones --neck selective --optimization policy.json --report copper.json", False)
        stage(d, "elastic", "haslam.elastic board.kicad_pcb elastic.kicad_pcb --outline fixed "
              "--optimization policy.json --report elastic.json --seed 0", False)
    elastic = json.loads((d / "elastic.json").read_text())
    copper = json.loads((d / "copper.json").read_text())
    stages = elastic.get("stages", {})
    if stages.get("error") or stages.get("failed"):
        raise RuntimeError(stages)
    report = dict(normal_drc=copper["drc_out"], elastic_drc=elastic["judge"],
                  elastic_accepted=elastic["power"]["accepted"])
    for name in ("final", "elastic"):
        for pitch, pf in [(.25, 1.), (.125, 1.), (.125, .8)]:
            t = time.perf_counter()
            sweep(d, name, pitch, pf)
            print(name, pitch, pf, round(time.perf_counter() - t, 3), flush=True)
        report[name] = review(d, name)
    (d / "summary.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
