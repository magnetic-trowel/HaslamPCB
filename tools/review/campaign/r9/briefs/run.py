# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze new review fixtures with the native HaslamPCB schematic, placer and router."""
import argparse
from collections import Counter
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
from shutil import copyfile, copytree
import subprocess
import sys
from time import monotonic

from contracts import CASES, SEEDS, contracts, read, save


def stage(root, name, out):
    from haslamsynth.build import build
    import schematics

    case = CASES[name]
    request = root / "tools/research/board-briefs/briefs" / (case.slug + ".md")
    raw = request.read_bytes().replace(b"\r\n", b"\n")
    if sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() != case.prompt_blob:
        raise ValueError(f"changed request {case.slug}")
    record_path = root / "tools/research/converter/parts/controller" / (case.part + ".json")
    record = read(record_path)
    design = getattr(schematics, name.removeprefix("r9"))(record)
    if design.slug != name:
        raise ValueError(design.slug)
    dest = out / "data" / name
    src = out / "build" / name
    if dest.exists():
        raise ValueError(f"fixture already exists, use a fresh directory for {name}")
    src.mkdir(parents=True, exist_ok=True)
    if name == "r9stamp":
        design = schematics.stamp_project(src, record_path)
    _, _, status, check = build(design, src, date="2026-12-28")
    if (not status["ok"] or status["waived"] or not check.get("ran") or check.get("erc_error")
            or check.get("netlist_problems") or check["dru"] != "ok"):
        raise ValueError(f"native checks failed, see build/{name}/report.md")
    tool = root / "tools/research/llm-design/synth/scripts/sch_to_board.py"
    result = subprocess.run([os.environ["HASLAM_KICAD_PYTHON"], tool, src, "--report"],
                            capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr)
    board = json.loads(result.stdout.strip().splitlines()[-1])
    if any(p["edge_gap_mm"] < -1e-6 or p["overlaps"] for p in board["fixed_report"]):
        raise ValueError(("constraint collision", board["fixed_report"]))
    layout = (src / (name + ".kicad_pcb")).read_text()
    if any("(" + x + "\n" in layout for x in ("segment", "via", "arc", "filled_polygon")):
        raise ValueError("unexpected pre-route copper")
    dest.mkdir(parents=True)
    contracts(name, root, src, dest)
    for ext in [".kicad_pro", ".kicad_dru", ".kicad_pcb"]:
        for prefix in ["reference", "start"]:
            copyfile(src / (name + ext), dest / (prefix + ext))
    copyfile(src / (name + ".haslam_intent.json"), dest / "start.haslam_intent.json")
    for fname in ["report.md","findings.json","board.json","netlist.json","fp-lib-table"]:
        copyfile(src / fname, dest / fname)
    if (src/"footprints").exists():
        copytree(src/"footprints", dest/"footprints")
    print(name, status, check["erc_summary"], flush=True)


def route(root, folder, seed):
    """One attempt for each predeclared case/seed. Log failures as well as clean boards."""
    run = folder / str(seed)
    run.mkdir()
    copyfile(folder / "fp-lib-table", run / "fp-lib-table")
    if (folder/"footprints").exists():
        copytree(folder/"footprints", run/"footprints")
    fixed = sorted(read(folder / "fixed.json"))
    stage_log = {}

    def execute(label, cmd, timeout):
        start = monotonic()
        with (run / (label + ".log")).open("w", encoding="utf-8") as f:
            try:
                result = subprocess.run(cmd, cwd=run, stdout=f, stderr=f, timeout=timeout)
                stage_log[label] = dict(exit=result.returncode, wall_s=monotonic()-start)
                result.check_returncode()
            except subprocess.TimeoutExpired:
                stage_log[label] = dict(timeout=True, wall_s=monotonic()-start)
                raise

    def policy():
        # Native PCB saves may expand defaults in .kicad_pro. Always compare with
        # identical project rules, including the explicit custom rule file.
        for ext in [".kicad_pro",".kicad_dru"]:
            for prefix in ["placed","routed","board"]:
                copyfile(folder / ("reference" + ext), run / (prefix + ext))

    report = dict(design=folder.name, seed=seed, stages=stage_log, status="failed")
    try:
        policy()
        execute("place", [sys.executable, "-m", "haslam.cli", "place", "../start.kicad_pcb",
                          "placed.kicad_pcb", "--seed", str(seed), "--time", "25", "--workers", "1",
                          "--fix", ",".join(fixed), "--no-physics", "--recheck", "off",
                          "--report", "place.json"], 240)
        placed = read(run / "place.json")
        if placed["physics"] or sorted(placed["fixed"]["refs"]) != fixed:
            raise ValueError("placement flags changed")
        policy()
        execute("route", [sys.executable, "-m", "haslam.route.cli", "route",
                          "placed.kicad_pcb","routed.kicad_pcb", "--seed", str(seed),
                          "--time", "95", "--rounds", "2", "--no-finish",
                          "--recheck", "off", "--report", "route.json"], 360)
        routed = read(run / "route.json")
        if (routed["seed"] != seed or routed["budget_s"] != 95 or routed["opts"]["passes"]
                or routed["opts"]["rounds"] != 2):
            raise ValueError("router flags changed")
        policy()
        execute("refill", [os.environ["HASLAM_KICAD_PYTHON"], root / "tools/review/campaign/cad.py",
                           "routed.kicad_pcb", "board.kicad_pcb", "{}"], 90)
        policy()
        execute("drc", [os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--format", "json",
                        "-o", "drc.json", "board.kicad_pcb"], 90)
        drc = read(run / "drc.json")
        errors = [x for x in drc["violations"] if x["severity"] == "error"]
        report.update(sha256=sha256((run / "board.kicad_pcb").read_bytes()).hexdigest(),
                      status="unrouted" if errors or drc["unconnected_items"] else "connected",
                      errors=len(errors), opens=len(drc["unconnected_items"]),
                      warnings=dict(Counter(x["type"] for x in drc["violations"] if x["severity"] != "error")))
    except Exception as exc:
        report["failure"] = type(exc).__name__
    finally:
        save(run / "neutral.json", report)
    print(folder.name, seed, report["status"], flush=True)
    return report["status"] != "failed"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--route", type=int, choices=SEEDS, nargs="+")
    p.add_argument("--existing", action="store_true")
    p.add_argument("boards", choices=tuple(CASES), nargs="+")
    args = p.parse_args()
    root = args.root.resolve()
    output = args.out.resolve()
    synth = root / "tools/research/llm-design/synth"
    modules = [root / "haslam/src",root / "bench/src",synth / "src",synth / "scripts",
               root / "tools/review/campaign"]
    sys.path[:0] = list(map(str, modules))
    os.environ.update(PYTHONPATH=os.pathsep.join(map(str, modules)),
                      PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
                      NUMBA_NUM_THREADS="1", HASLAM_WORKERS="1", HASLAM_FR_XMX="1g", HASLAM_FR_SLOTS="4")
    if not args.existing:
        for name in args.boards:
            stage(root, name, output)
    ok = True
    for seed in args.route or []:
        for name in args.boards:
            ok &= route(root, output / "data" / name, seed)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
