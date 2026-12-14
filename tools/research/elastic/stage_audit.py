# SPDX-License-Identifier: GPL-3.0-or-later
"""Local only. Emit one JSON record per board, archive or selected fixed-core replay."""
import argparse
import contextlib
import sys
import json
import resource
import time
import tempfile
from pathlib import Path

import stage_synth as synth
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage import cells, copper, interface, options


def inventory(path, root):
    board = load(str(path))
    with path.open("rb") as stream:
        indented = stream.read(1).isspace()
    if board.version < 20200000 or indented:
        # The text cutter consumes modern footprint blocks. Match the production resave.
        from collections import Counter
        from haslam.board import pcbnew_io
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "board.kicad_pcb"
            pcbnew_io.resave(str(path), str(target))
            converted = load(str(target))
            def netlist(b):
                return Counter((fp.ref, p.number, p.net) for fp in b.footprints for p in fp.pads)
            if netlist(board) != netlist(converted):
                raise ValueError("legacy conversion changed pad connectivity")
            return measure(path, root, target, converted)
    return measure(path, root, path, board)


def measure(path, root, src, board):
    structures = build(board, facts=False)["structures"]
    selected = [s for s in structures if s["kind"] == "commutation_cell"]
    groups = synth.groups_of(selected, {f.uuid: f for f in board.footprints})
    facts = root / "facts" / (path.parent.name + ".facts.json")
    facts = json.loads(facts.read_text()) if facts.exists() else None
    external = conflicts = verified_pads = 0
    errors = []
    for group in groups:
        members = {f.uuid for c in group["cells"] for f in copper.stage_info(board, c)["fps"]}
        nets = [{p.net for f in board.footprints if (f.uuid in members) == inside
                 for p in f.pads if p.net} for inside in (True, False)]
        external += len(nets[0] & nets[1])
        if hasattr(interface, "Contract"):
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "group.kicad_pcb"
                try:
                    synth.alone_union(src, target, group["cells"], 1.0, board=board)
                    core = load(str(target))
                    contract = interface.Contract(board, members)
                    contract.check(core)
                    verified_pads += sum(contract.pads.values())
                except Exception as exc:
                    errors.append(dict(cells=[c["id"] for c in group["cells"]], error=repr(exc)))
        conflicts += len({u for d in structures if d["kind"] == "decap" and d["ic"] not in members
                          for u in d.get("hf_caps", []) if u in members})
    ops = [cells._operating_point(board, c, facts) for c in selected if c["class"] == "boost"]
    return dict(cells=len(selected), groups=len(groups), external=external, hf_overlap=conflicts,
                boost=ops, vip=options.via_in_pad(path), extraction_errors=errors, verified_pads=verified_pads)


def archive(path, root, out, adaptive=False):
    record = json.loads(path.read_text())
    front = sorted(record["pareto"], key=lambda t: t["watts"])
    def source(t):
        return path.with_name(path.name.replace(".pareto.json", ".t%d.kicad_pcb" % t["trial"]))
    if not out:
        return dict(count=len(front), vip=sum(bool(copper.vias_in_pads(load(str(source(t))))) for t in front))
    if adaptive:
        trials = []
        for t in front:
            core = source(t)
            if copper.vias_in_pads(load(str(core))):
                continue
            dst = out / core.stem
            result = dict(trial=t["trial"], attempts=[])
            trials.append(result)
            checks = interface.InterfaceChecks()
            for k, policy in enumerate([{}, dict(grid=.075, yield_fill=True, reroute=True),
                                        dict(grid=.05, yield_fill=True, reroute=True, protect=None, price_copper=True)]):
                try:
                    result.update(replay(root, record, core, dst / f"p{k}.kicad_pcb", checks=checks, **policy))
                    result["policy"] = k
                    break
                except Exception as exc:
                    result["attempts"].append(repr(exc))
        return dict(eligible=trials, excluded=len(front)-len(trials))
    return replay(root, record, source(front[0]), out / path.stem / "closed.kicad_pcb")


def replay(root, record, core, dst, **policy):
    full = load(str(root / "boards" / record["board"] / "board.kicad_pcb"))
    b = load(str(core))
    cell = next(c for c in build(b, facts=False)["structures"] if c["id"] == record["cell"])
    refs = {f.ref for f in b.footprints}
    external = {p.net for f in full.footprints if f.ref not in refs for p in f.pads if p.net}
    facts = json.loads((root / "facts" / (record["board"] + ".facts.json")).read_text())
    currents = synth.boundary_currents(full, refs, external, facts)
    dst.parent.mkdir(parents=True, exist_ok=True)
    result = interface.reserve(core, dst, [cell], full, currents=currents, **policy)
    return dict(status="isolated", exits=len(result["nets"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("--replay", type=Path, help="run only lowest-loss fixed-core replays here")
    parser.add_argument("--adaptive", action="store_true", help="replay every eligible core with progressive repair")
    args = parser.parse_args()
    if args.adaptive and not args.replay:
        parser.error("--adaptive needs --replay DIR")
    root = args.pack.resolve()
    for pattern in ("boards/*/*.kicad_pcb", "local-inputs/*/*.kicad_pcb", "reference/pst-m3*/*.pareto.json"):
        archived = pattern.startswith("reference")
        if args.replay and not archived:
            continue
        for path in sorted(root.glob(pattern)):
            start = time.monotonic()
            row = dict(case=str(path.relative_to(root)))
            try:
                with contextlib.redirect_stdout(sys.stderr):
                    row.update(archive(path, root, args.replay, args.adaptive) if archived else inventory(path, root))
            except Exception as exc:
                row.update(error=repr(exc))
            row.update(seconds=time.monotonic()-start, rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
