# SPDX-License-Identifier: GPL-3.0-or-later
"""Instrument routing and recovery on the tracked OBD-Solar board. Use absolute PYTHONPATH."""

import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import sys
import time

import psutil

from replay_repair import HANDOFF

HERE = Path(__file__).resolve().parent
CHECK = HANDOFF.parents[2] / "synth/scripts/width_check.py"
INPUT = HANDOFF / "unplaced/obd-solar.kicad_pcb"
ARCHIVE = HANDOFF / "routed-s1/obd-solar.kicad_pcb"


def run(folder, name, args, *, external=False):
    log = folder / (name + ".log")
    t = time.monotonic()
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    peak = 0
    with log.open("w") as f:
        p = psutil.Popen(
            ([] if external else [sys.executable, "-u"]) + list(map(str, args)), stdout=f, stderr=f
        )
        while p.poll() is None:
            try:
                peak = max(peak, sum(c.memory_info().rss for c in [p, *p.children(recursive=True)]))
            except psutil.NoSuchProcess:
                pass
            time.sleep(0.02)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    row = dict(
        stage=folder.name + "/" + name,
        wall_s=time.monotonic() - t,
        cpu_s=after.ru_utime + after.ru_stime - usage.ru_utime - usage.ru_stime,
        peak_mib=peak / 2**20,
        rc=p.returncode,
    )
    with ((folder if name == "thermal" else folder.parent) / "timings.jsonl").open("a") as f:
        print(json.dumps(row), file=f)
    print(row, flush=True)
    if p.returncode and not (name == "width" and p.returncode == 1 and (folder / "width.json").exists()):
        raise RuntimeError(f"See {log}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "modes", nargs="+", choices=["normal", "recovery", "elastic", "unstaged", "thermal", "local"]
    )
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True)
    os.environ.update(
        HASLAM_STAGE_CACHE=str(root / "cache"),
        HASLAM_POWER_NETLIST=str(INPUT.parent / "netlist.json"),
        HASLAM_FR_XMX="768m",
        JAVA_TOOL_OPTIONS="-XX:TieredStopAtLevel=1 -Xms16m",
    )

    def stage(name, module, before, flags):
        folder = root / name
        folder.mkdir()
        board = folder / INPUT.name
        for ext in (".kicad_dru", ".kicad_pro", ".haslam_intent.json"):
            shutil.copy2(INPUT.with_suffix(ext), folder)
        run(folder, "run", ["-m", module, *before, board, *flags, "--report", folder / "report.json"])
        if module != "haslam.cli":
            run(
                folder,
                "drc",
                [
                    os.environ.get("HASLAM_KICAD_CLI", "kicad-cli"),
                    "pcb",
                    "drc",
                    "--refill-zones",
                    "--format",
                    "json",
                    "--severity-all",
                    "-o",
                    folder / "check.json",
                    board,
                ],
                external=True,
            )
            run(
                folder,
                "width",
                [CHECK, board, INPUT.parent / "netlist.json", "--json", folder / "width.json"],
            )
        return board

    for mode in args.modes:
        if mode == "thermal":
            run(root, "thermal", [HERE / "replay_repair.py", root / mode])
        elif mode == "local":
            judge = f'python "{CHECK}" {{pcb}} "{INPUT.parent / "netlist.json"}" --intent "{INPUT.with_suffix(".haslam_intent.json")}" --json {{out}}'
            stage(
                mode,
                "haslam.route.power_repair",
                [ARCHIVE],
                ["--seed", 1, "--tries", 2, "--route-time", 20, "--judge", judge],
            )
        elif mode in ("normal", "recovery"):
            placed = stage(
                mode + "-place",
                "haslam.cli",
                ["place", INPUT],
                ["--seed", 1, "--workers", 1, "--time", 60, "--drc", "on"],
            )
            flags = ["--time", 120] if mode == "normal" else ["--time", 320, "--passes", 1, "--rounds", 2]
            board = stage(
                mode,
                "haslam.route.cli",
                ["route", placed],
                ["--seed", 1, "--last-mile", "--finish", "--workdir", root / mode / "stages", *flags],
            )
            if mode == "normal":
                run(
                    root / "normal-place",
                    "fanout",
                    [HERE / "probe_fanout.py", placed, placed.parent / "feedback.json"],
                )
                last = stage(
                    "lastmile", "haslam.route.cli", ["lastmile", placed, board], ["--seed", 1, "--time", 100]
                )
                for label, seconds in [("finish", 150), ("extended", 500)]:
                    stage(
                        label,
                        "haslam.route.cli",
                        ["finish", placed, last],
                        ["--time", seconds, "--parts", "tails,taut,power,trim,balance,return_vias"],
                    )
        else:
            board = stage(
                mode,
                "haslam.elastic",
                [INPUT],
                [
                    "--outline",
                    "fixed",
                    "--seed",
                    1,
                    "--time",
                    180,
                    "--budget-x",
                    0.019,
                    "--finish",
                    "negotiate+bridge",
                    "--fanout-checkpoint",
                    "early",
                    "--metrics",
                    "--stages",
                    "auto" if mode == "elastic" else "none",
                    "--stage-trials",
                    1,
                ],
            )

            if mode == "elastic":
                close = board.with_suffix(".close")
                stage(
                    "staged-rescue",
                    "haslam.route.cli",
                    ["lastmile", close / INPUT.name, close / "routed" / INPUT.name],
                    ["--seed", 1, "--time", 160],
                )
            else:
                report = json.loads((board.parent / "report.json").read_text())
                bridge = report.get("bridge", {})
                if bridge.get("kept") in ("close", "lastmile"):
                    rescued = board if bridge["kept"] == "lastmile" else stage(
                        "elastic-rescue",
                        "haslam.route.cli",
                        ["lastmile", bridge["tries"]["close"]["input"], board],
                        ["--seed", 1, "--time", 160],
                    )

                    stage(
                        "elastic-finish",
                        "haslam.route.cli",
                        ["finish", bridge["tries"]["close"]["input"], rescued],
                        ["--time", 500, "--parts", "tails,taut,power,trim,balance,return_vias"],
                    )

                    if "full" in bridge["tries"]:
                        from bridge_locks import release
                        from haslam.route.critical_write import routing

                        if any(routing(INPUT)):
                            raise ValueError("Only use a fixture free of original routing")
                        folder = root / "relaxed-copy"
                        folder.mkdir()
                        for ext in (".kicad_dru", ".kicad_pro", ".haslam_intent.json"):
                            shutil.copy2(INPUT.with_suffix(ext), folder)
                        trial = folder / INPUT.name
                        count = release(
                            Path(bridge["tries"]["close"]["input"]),
                            Path(bridge["tries"]["full"]["input"]),
                            rescued,
                            trial,
                        )
                        print(f"Released {count} temporary locks on test copy")
                        stage(
                            "unlocked",
                            "haslam.route.cli",
                            ["finish", bridge["tries"]["close"]["input"], trial],
                            ["--time", 500, "--parts", "tails,taut,power,trim,balance,return_vias"],
                        )


if __name__ == "__main__":
    main()
