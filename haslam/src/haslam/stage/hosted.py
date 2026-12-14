# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole-board rerouting and coupled electrical comparison for the stage portfolio."""
from pathlib import Path


def route_host(unrouted, modules, directory, *, seed):
    """Route one complete tagged alternative. Only accepts de novo inputs."""
    import json
    import os
    import subprocess
    import sys
    from haslam.stage import host_feeds, host_front
    from haslam.board.kicad_file import load
    board = load(str(unrouted))
    if board.tracks or board.vias or not modules:
        raise ValueError("need an unrouted host and explicit stage modules")
    folder = Path(directory).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    spec = folder/"modules.json"
    path = folder/"board.kicad_pcb"
    spec.write_text(json.dumps([host_feeds.tagged(m) for m in modules], allow_nan=False))
    env = dict(os.environ, HASLAM_PHYSICAL_PAD_BONDS="1", HASLAM_STAGE_WIDTHS="1",
               HASLAM_STAGE_ASSEMBLY="1", PYTHONUNBUFFERED="1")
    with (folder/"host.log").open("w") as log:
        subprocess.run([sys.executable, "-m", "haslam.elastic", str(unrouted), str(path),
                        "--stages", str(spec), "--no-stage-pick", "--outline", "fixed",
                        "--seed", str(seed), "--finish", "negotiate",
                        "--report", str(folder/"report.json")], stdout=log, stderr=subprocess.STDOUT,
                       check=True, env=env)
    return path, host_front.audit(path, modules)


def hosted_front(unrouted, alternatives, seeds, directory, *, cases, extraction,
                 objectives, limits, max_relative, audit_loads, route=None):
    """Minimize the worst case per objective over all required seeds and grids.

    audit_loads(path, modules) performs independent assembly, DRC and load checks
    on the final copper. Return metrics and gaps for each named load. An
    unresolved host can appear only in the diagnostic front.
    """
    import json
    import subprocess
    from hashlib import sha256
    from haslam.stage import broadband, host_front
    from haslam.route import drc
    from haslam.board.kicad_file import load
    from haslam.stage import assembly
    from haslam.stage.feedback import REJECTIONS

    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=False)
    original = load(str(unrouted))
    permissions = assembly.permissions(original, unrouted)
    route = route or route_host
    config = dict(extraction)
    pitches = tuple(config.pop("pitches"))
    seeds = tuple(seeds)
    if (not cases or len(set(pitches)) < 2 or not seeds or len(set(seeds)) != len(seeds)
            or len(set(pitches)) != len(pitches)):
        raise ValueError("need explicit cases, seeds and distinct grids")
    rows, failures = {}, {}
    for index, (name, modules) in enumerate(alternatives.items()):
        try:
            if sorted(c for m in modules for c in m["cells"]) != sorted(config["cells"]):
                raise ValueError("unmatched stage membership")
            samples, gaps, logs = [], set(), []
            basis = None
            for j, seed in enumerate(seeds):
                path, record = route(unrouted, modules, folder/f"candidate-{index}-{j}", seed=seed)
                if assembly.check_board(load(str(path)), permissions, original):
                    raise ValueError("assembly restrictions violated")
                verdict = drc.summary(drc.run(path, path.parent/"independent.json", cache=False))
                if verdict["unconnected"] or verdict["errors"]:
                    raise ValueError("failed independent DRC")
                gaps.update(record["gaps"])
                loads = audit_loads(path, modules)
                if loads.keys() != cases.keys():
                    raise ValueError("missing host load coverage")
                for case in loads.values():
                    gaps.update(case["gaps"])
                resolved = {}
                for key, case in cases.items():
                    demand = loads[key]
                    if "pulses" in demand:
                        if case.get("pulses") or case["frequency_Hz"] != demand["frequency_Hz"]:
                            raise ValueError("conflicting operating point")
                        case = dict(case, pulses=demand["pulses"])
                    resolved[key] = case
                grids = []
                for pitch in pitches:
                    data = broadband.native(path, pitch=pitch, **config)
                    ac = host_front.measurements(data, resolved, max_relative)
                    if basis is None:
                        basis = ac["basis"]
                    if basis != ac.pop("basis"):
                        raise ValueError("changed contacts between grids or seeds")
                    grids.append(dict(ac, pitch=pitch))
                    for key, demand in loads.items():
                        scalar = record["metrics"] | ac["cases"][key]
                        if scalar.keys() & demand["metrics"].keys():
                            raise ValueError("duplicate objective")
                        samples.append(scalar | demand["metrics"])
                if sha256(path.read_bytes()).hexdigest() != record["board_sha256"]:
                    raise ValueError("changed board during recheck")
                logs.append(dict(seed=seed, audit=record, loads=loads, grids=grids))
            rows[name] = dict(scope=basis, gaps=sorted(gaps), replays=logs,
                              metrics={k:max(s[k] for s in samples) for k in objectives})
        except (*REJECTIONS, subprocess.CalledProcessError) as exc:      # a model outcome or a failed host route
            failures[name] = f"{type(exc).__name__}: {exc}"
    result = host_front.archive(rows, limits=limits, objectives=objectives) if rows else dict(
        frontier=[], diagnostic=[], verified=False)
    result.update(failures=failures, candidates=rows)
    (folder/"front.json").write_text(json.dumps(result, allow_nan=False))
    return result


def compare_modules(unrouted, request, directory):
    """Run a JSON-compatible single-export portfolio with a shared load contract."""
    from haslam.stage import host_front
    from haslam.board.kicad_file import load
    import json
    base = Path(request)
    job = json.loads(base.read_text())
    modules = {key: json.loads((base.parent / filename).read_text())
               for key, filename in job.pop("alternatives").items()}
    return compare(unrouted, modules, job, directory)


def compare(unrouted, modules, job, directory):
    from haslam.stage import host_front
    from haslam.board.kicad_file import load
    job = dict(job)
    extraction = job["extraction"]
    export = job.pop("export")
    if len(extraction["cells"]) != 1 or not extraction.get("source"):
        raise ValueError("single physical feed and converter required")
    if set(extraction["source"]) != set(export["feed"]) or len(export["feed"]) != 2:
        raise ValueError("unmatched DC and AC sources")
    board = load(str(unrouted))
    from haslam.circuit.brief import build
    cell, = [c for c in build(board)["structures"]
             if c["kind"] == "commutation_cell" and c["id"] == extraction["cells"][0]]
    supply, ground = extraction["source"]
    contacts = {f.ref+"."+p.number:p.net for f in board.footprints for p in f.pads}
    if contacts[supply] != cell["rail"] or contacts[ground] != cell["gnd"] or cell["class"] != "buck":
        raise ValueError("single buck input and return required")

    def loads(path, stages):
        result = host_front.export_load(path, **export)
        return {name:result for name in job["cases"]}

    return hosted_front(unrouted, modules, directory=directory, audit_loads=loads, **job)
