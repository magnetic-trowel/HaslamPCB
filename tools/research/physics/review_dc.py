# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired R1 benchmark. Run each mode in a separate process on disposable copies."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter
import argparse
import json
import sys


def reference(path, pitch):
    from haslam.route.power_copper import PowerCopper
    from haslam.physics import copper_sheet as sheet
    from haslam.route.critical_recheck import _z_of
    from haslam.physics.width import film_g

    t = perf_counter()
    pc = PowerCopper(path, {}, log=lambda *args: None)
    pads = defaultdict(list)
    for group in pc.sp.pads_by_fp.values():
        for p in group:
            if p.kind == 'pad' and isinstance(p.owner, tuple) and p.net:
                pads[p.net].append((f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers))
    board = pc.board
    layers, z = _z_of(board)
    thick = dict(pc.sp.tcu)
    films = {l: film_g(1, thick[l], 10, l in (layers[0], layers[-1])) / 1000 for l in layers}
    report = dict(read_s=perf_counter()-t, cases={}, film_W_m2K={l: h*1e6 for l, h in films.items()})
    for net, lands in sorted(pads.items()):
        # Longest terminal pair by geometric separation. No optimizer or
        # standalone solver participates in choosing the test cases.
        if len(lands) < 2 or len({k for k, _, _ in lands}) != len(lands):
            continue
        _, src, dst = max((a.distance(b), i, j) for i, a, _ in lands for j, b, _ in lands if i < j)
        inj = {src: 1., dst: -1.}
        row = report['cases'][net] = dict(injection=inj)
        t = perf_counter()
        try:
            # PowerCopper.fills contains refilled zones only. Include the
            # board's electrically connected drawings in the reference mesh.
            fills = {l: list(polys) for l, polys in pc.fills.get(net, {}).items()}
            for layer, polys in board.copper.get(net, {}).items():
                fills.setdefault(layer, []).extend(polys)
            result = sheet.evaluate(net, board.tracks, board.vias, lands, fills,
                                    inj, thick, board.stackup.thickness, films, pitch=pitch, z=z)
            row.update(rise_K=result['rise'], drop_V=result['drop'], loss_W=result['power'], vias=result['barrel_currents'])
        except (ValueError, ArithmeticError) as exc:
            row.update(error=str(exc))
        row['s'] = perf_counter()-t
    return report


def standalone(path, pitch, ref, thermal=False):
    from haslam.review.dc import Snapshot
    t = perf_counter()
    board = Snapshot(path)
    report = dict(read_s=perf_counter()-t, cases={}, connectivity=board.connectivity)
    for net, case in ref['cases'].items():
        t = perf_counter()
        row = board.solve(net, case['injection'], pitch=pitch, film=ref['film_W_m2K'] if thermal else None)
        row.pop('field', None)
        row['s'] = perf_counter()-t
        report['cases'][net] = row
    return report


def summarize(reference_dir, review_dir):
    import numpy as np
    times = []
    errors = defaultdict(list)
    omitted = []
    for p in sorted(reference_dir.glob("*.json")):
        ref = json.loads(p.read_text())
        got = json.loads((review_dir / p.name).read_text())
        assert ref["sha256"] == got["sha256"]
        assert ref["cases"].keys() == got["cases"].keys()
        times.append([ref["read_s"], got["read_s"],
                      *(sum(row["s"] for row in r["cases"].values()) for r in (ref, got))])
        for net, case in ref["cases"].items():
            row = got["cases"][net]
            if "error" in row or "error" in case:
                omitted.append((p.stem, net, case.get("error"), row.get("error")))
                continue
            assert case["injection"] == row["injection_A"]
            for key in ("drop_V", "loss_W"):
                errors[key+"_relative"].append(abs(row[key]/case[key]-1))
            if "rise_K" in row:
                errors["rise_relative"].append(abs(row["rise_K"]/case["rise_K"]-1))
                errors["heat_balance_relative"].append(abs(row["rejected_W"]/row["loss_W"]-1))
            via = {tuple(item[:3]): abs(item[3]) for item in row["vias"]}
            native = {tuple(item[:3]): item[3] for item in case["vias"]}
            assert via.keys() == native.keys() and len(via) == len(row["vias"]) == len(case["vias"])
            errors["via_absolute_A"].extend(abs(via[k]-native[k]) for k in via)
            losses = sum(row["sheet_loss_W"].values()) + sum(v[-1] for v in row["vias"])
            errors["balance_relative"].append(abs(losses/row["loss_W"]-1))
    t = np.array(times)
    board_times = t[:, :2]+t[:, 2:]
    print(json.dumps(dict(boards=len(t), omitted=omitted, totals_s=t.sum(axis=0).tolist(),
                          median_board_s=np.median(board_times, axis=0).tolist(),
                          faster_boards=int((board_times[:, 0] > board_times[:, 1]).sum()),
                          errors={k: dict(n=len(v), median_p95_max=np.percentile(v, [50, 95, 100]).tolist())
                                  for k, v in errors.items() if v}), indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["reference", "standalone", "compare"])
    parser.add_argument("destination", type=Path)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--pitch", type=float, default=.25)
    parser.add_argument("--thermal", action="store_true", help="use reference film in standalone mode")
    args = parser.parse_intermixed_args()
    if args.mode != "reference" and not args.reference:
        parser.error("--reference is required")
    if args.mode == "compare":
        return summarize(args.reference, args.destination)
    if not args.files or len({p.stem for p in args.files}) != len(args.files):
        parser.error("supply board files with unique stems")
    args.destination.mkdir(parents=True, exist_ok=True)
    if args.mode == "standalone":
        def block(event, params):
            if event in ("subprocess.Popen", "socket.connect", "os.system"):
                raise RuntimeError(event)
        sys.addaudithook(block)
        sys.modules.update({k: None for k in ("pcbnew", "ortools", "numba", "optuna")})
    for path in args.files:
        digest = sha256(path.read_bytes()).hexdigest()
        name = path.stem + ".json"
        if args.mode == "reference":
            report = reference(path, args.pitch)
        else:
            ref = json.loads((args.reference / name).read_text())
            assert ref["sha256"] == digest
            report = standalone(path, args.pitch, ref, args.thermal)
        assert digest == sha256(path.read_bytes()).hexdigest()
        report.update(sha256=digest, pitch_mm=args.pitch)
        (args.destination / name).write_text(json.dumps(report, allow_nan=False))
        print(name, len(report['cases']), round(report['read_s'], 3), flush=True)


if __name__ == "__main__":
    main()
