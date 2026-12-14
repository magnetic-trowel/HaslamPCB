# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay isolated pilot, final and released choices on a complete host.

Use a fresh stage_synth --host-pilots run and a JSON list of independently
specified source/sink tests. Only writes diagnostics. No output is certified.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from haslam.board.kicad_file import load
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage import assembly, dc_screen, host_feeds, host_screen, options, thermal
from haslam.intent.facts import typical
from stage_host_input import prepare
from stage_synth import measured_quotes, source_circuit


def injections(board, facts, drives, cells):
    """Never infer a sink from an arbitrary same-net contact."""
    pins = {}
    for f in board.footprints:
        for pad in f.pads:
            pins.setdefault(f"{f.ref}.{pad.number}", []).append(pad.net)
    if not drives:
        raise ValueError("explicit export contacts required")
    for case in drives:
        a, b = case["from"], case["to"]
        if a == b or len(pins.get(a, [])) != 1 or pins[a] != pins.get(b) or not pins[a][0]:
            raise ValueError("ambiguous or unmatched drive")
        cell = cells[case["cell"]]
        rail = case.get("rail", "vout")
        if rail not in ("vin", "vout", "gnd") or cell[rail] != pins[a][0]:
            raise ValueError("drive on wrong rail")
        value = (case["current_A"] if rail == "vin" else
                 typical(facts["cells"][case["cell"]]["I_out_A"]))
        if isinstance(value, bool) or not value or not 0 < value < float("inf"):
            raise ValueError("unresolved export")
        yield {a: value, b: -value}


def evaluate(path, modules, full, facts, drives, row, drills=(), switches=None, scales=()):
    report = json.loads((path.parent / "report.json").read_text())
    row["judge"] = report["judge"]
    row["unknown"] = host_feeds.check_host(report, modules)
    row["hazards"] = len(report["plane_audit"]["hazards"])
    board = load(str(path))
    row["repeated_contacts"] = host_feeds.repeated_contacts(board)
    if assembly.check_board(board, assembly.permissions(full, full.path)):
        raise ValueError("assembly restrictions violated")
    if row["hazards"] and switches is None:
        raise ValueError("return plane hazard")
    check = path.parent / "recheck.json"
    verdict = drc.summary(drc.run(path, check, cache=False))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError("independent refill failed")
    fills = fills_of(str(path))
    row["screens"] = []
    plan = thermal.package_plan(full, facts)
    cells = {c["id"]: c for c in plan["cells"]}
    if switches is not None:
        row["switches"] = {k: host_screen.switch_checks(board, fills, cells[k], case)
                           for k, case in switches.items()}
        if row["hazards"]:
            raise ValueError("return plane hazard")
        if any(s["state"] != "nominal" or s["over_limit"]
               for results in row["switches"].values() for s in results):
            raise ValueError("switch path unresolved or overloaded")
    for flow in injections(board, facts, drives, cells):
        result, = dc_screen.screen(board, fills, [], flow, pitch=.125)
        row["screens"].append(dict(result, injection=flow))
    row["width_requests_mm"] = dc_screen.width_feedback(row["screens"], board.tracks)
    row["overloaded_vias"] = {s["net"]: s["max_via_util"] for s in row["screens"]
                              if s.get("max_via_util", 0.) > 1}
    row["next_feeds"] = host_feeds.propose_feeds(
        drives, row["screens"], row["width_requests_mm"],
        json.loads(os.getenv("HASLAM_STAGE_FEEDS", "{}")), drills)
    if any("connector_pulses" in d for d in drives):
        from haslam.stage import host_pulse
        row["connector_pulses"] = []
        for drive in drives:
            if "connector_pulses" in drive:
                key = drive["cell"]
                cases = host_pulse.examine(board, fills, drive, cells[key], typical(facts["cells"][key]["I_out_A"]),
                                           json.loads(os.getenv("HASLAM_STAGE_FEEDS", "{}")), drills)
                row["connector_pulses"].extend(dict(case, cell=key) for case in cases)
        if any(case["veto"] for case in row["connector_pulses"]):
            raise ValueError("unresolved or overloaded full-connector sensitivity")
    if scales:
        row["planar_trials"] = list(host_feeds.planar_trials(board, drives, row["screens"], scales))
    row["heat"] = [
        thermal.evaluate(board, fills, plan, requests=False, refine=False,
                         pitch=pitch, budget=220000) for pitch in (.35, .175)
    ]
    ids = sorted({case["cell"] for case in drives})
    quotes = measured_quotes(path, ids, facts, check, fills=fills)
    if set(quotes) != set(ids) or any(q["state"] != "ok" for q in quotes.values()):
        raise ValueError("missing switching loops")
    row["quotes"] = quotes
    row["loop_W"] = sum(q["quote_W"] for q in quotes.values())


def preflight(board, modules, seed):
    from haslam.elastic import stages
    from haslam.elastic.__main__ import DEFAULT_GROUND
    design, trial = stages._board_trial(str(board), [stages.compact(m) for m in modules],
                                         seed, DEFAULT_GROUND, True)
    return dict(held=len(stages.stage_bodies(design)),
                **{k: trial[k] for k in ("violations", "unrouted", "overflow_mm")})


def run(doc, drives, out, seeds, probe=False, drills=(), switches=None, scales=(), singles=False):
    from unittest.mock import patch
    with patch.dict(os.environ, HASLAM_PHYSICAL_PAD_BONDS="1", HASLAM_STAGE_WIDTHS="1",
                    HASLAM_STAGE_ASSEMBLY="1"):
        return _run(doc, drives, out, seeds, probe, drills, switches, scales, singles)


def _run(doc, drives, out, seeds, probe, drills, switches, scales, singles):
    data = json.loads(doc.read_text())
    src = Path(data["board"]).resolve()
    work = doc.with_suffix(".work")
    if host_feeds.fingerprints(src, doc, work) != json.loads((work / "host-inputs.json").read_text()):
        raise ValueError("source or experiment changed since capture")
    full = source_circuit(src, load(str(work / "board.kicad_pcb")))
    full.path = str(src)
    facts = json.loads((work / "operating.json").read_text())["facts"]
    if not data["modules"]:
        raise ValueError("no completed module to challenge")
    ids = {k for m in data["modules"] for k in m["cells"]}
    required = {(k, rail) for k in ids for rail in ("vin", "vout", "gnd")}
    if {(c["cell"], c["rail"]) for c in drives} != required:
        raise ValueError("explicit input, output and output return required for every cell")
    list(injections(full, facts, drives, {c["id"]: c for c in thermal.package_plan(full, facts)["cells"]}))
    if switches is not None:
        host_screen.validate(switches, drives, facts)
    if scales:
        from math import isfinite
        from haslam.stage import thermal_export
        if not callable(thermal_export.overlay) or any(not isfinite(x) or x < 1 for x in scales):
            raise ValueError("invalid planar trial")
    pilots = []
    for file in sorted(work.rglob("host-pilot.json")):
        raw = json.loads(file.read_text())
        if Path(raw["board"]).resolve() != src:
            raise ValueError("foreign pilot")
        pilots.append(raw["module"])
    out.mkdir(parents=True, exist_ok=False)
    board = prepare(src, out / "input")

    rows = []
    result = dict(verified=False, drives=drives, drills=drills, feeds=os.getenv("HASLAM_STAGE_FEEDS"), scope="diagnostic host construction only",
                  candidates=rows, priority=None, switches=switches, planar_scales=scales, singles=singles,
                  launch=os.getenv("HASLAM_STAGE_LAUNCH"), margin=os.getenv("HASLAM_STAGE_MARGIN"),
                  budget=os.getenv("HASLAM_BUDGET"))
    for label, modules in host_feeds.choices(data["modules"], pilots, singles=singles):
        modules = [host_feeds.tagged(m) for m in modules]
        for seed in seeds:
            t = time.monotonic()
            folder = out / f"{label}-{seed}"
            folder.mkdir()
            path = folder / "board.kicad_pcb"
            spec = folder / "modules.json"
            spec.write_text(json.dumps(modules))
            row = dict(label=label, seed=seed)
            rows.append(row)
            try:
                if probe:
                    row["probe"] = info = preflight(board, modules, seed)
                    row["probe_s"] = time.monotonic() - t
                    if info["violations"] or info["held"] != len(modules):
                        raise ValueError("screened out by placement probe, not fully routed")
                with (folder / "host.log").open("w") as log:
                    subprocess.run([sys.executable, "-m", "haslam.elastic", str(board), str(path),
                                    "--stages", str(spec) if modules else "none", "--no-stage-pick",
                                    "--outline", "fixed", "--seed", str(seed), "--finish", "negotiate",
                                    "--report", str(folder / "report.json")],
                                   stdout=log, stderr=subprocess.STDOUT, check=True)
                row["host_s"] = time.monotonic() - t
                evaluate(path, modules, full, facts, drives, row, drills, switches, scales)
                row["rank"] = host_feeds.rank(row)
            except (ValueError, ArithmeticError, RuntimeError, OSError, KeyError,
                    subprocess.CalledProcessError) as exc:
                row["failure"] = f"{type(exc).__name__}: {exc}"
            row["seconds"] = time.monotonic() - t
            eligible = [(r["rank"], r["label"], r["seed"]) for r in rows if r.get("rank")]
            result["priority"] = min(eligible)[1:] if eligible else None
            (out / "diagnostics.json").write_text(json.dumps(result, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("drives", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", nargs="+", type=int, default=[0])
    parser.add_argument("--probe", action="store_true", help="skip trial placements with violations")
    parser.add_argument("--feed-drills", nargs="+", type=float, default=[], help="candidate drill diameters in mm")
    parser.add_argument("--switches", type=Path, help="explicit per-cell switch scenarios (J112-export)")
    parser.add_argument("--singles", action="store_true", help="also hold one module at a time")
    parser.add_argument("--planar-scales", type=float, nargs="+", default=[],
                        help="suggest separate output-zone trials via J104 thermal_export")
    args = parser.parse_args()
    print(run(args.manifest, json.loads(args.drives.read_text()), args.out, args.seeds, args.probe,
              args.feed_drills, json.loads(args.switches.read_text()) if args.switches else None,
              args.planar_scales, args.singles)["priority"])
