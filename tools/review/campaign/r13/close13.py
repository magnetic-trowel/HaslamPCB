# SPDX-License-Identifier: GPL-3.0-or-later
"""Development only. Repair copies of mechanically viable near misses without a JVM."""

from argparse import ArgumentParser
import hashlib
import json
import os
import resource
from pathlib import Path
import subprocess
from time import monotonic

from haslam.budget import now
from haslam.route import bridge, drc, lastmile, critical_write


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text())


def measure(p, name, refill=False):
    out = p.parent / (name + ".json")
    argv = [os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--all-track-errors",
            "--format", "json", "-o", str(out)]
    if refill:
        argv.extend(["--refill-zones", "--save-board"])
    subprocess.run([*argv, str(p)], cwd=p.parent, check=True, timeout=90,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    data = read(out)
    return dict(opens=len(data["unconnected_items"]),
                errors=sum(x["severity"] == "error" for x in data["violations"]),
                warnings=sum(x["severity"] == "warning" for x in data["violations"]))


def repair(src, wd, limit, modes):
    before = read(src / "result.json")
    parent = src / "board.kicad_pcb"
    placed = src / "placed.kicad_pcb"
    if (before["sha256"] != sha(parent) or before["placed_sha256"] != sha(placed)
            or before["errors"] or before["pre_errors"] or not before["source_intact"]
            or before["opens"] < 1):
        raise ValueError("ineligible or changed input")
    wd.mkdir(parents=True)
    t = monotonic()
    cpu = os.times()
    a = drc.stage_board(placed, placed, wd / "placement")
    b = drc.stage_board(parent, parent, wd / "submitted")
    initial = measure(b, "drc")
    if initial["opens"] != before["opens"] or initial["errors"]:
        raise ValueError("native count changed")
    report = dict(parent=sha(parent), initial=initial, edits={})
    info = bridge.pcbnew_io.export_dsn(a, wd / "board.dsn")
    opts = bridge._settings.merge("bridge", bridge.DEFAULT_OPTS, {})
    opts.update(seed=before["seed"], severities=bridge.severities(a))
    plan = bridge.constraints.plan(info, a, opts)
    plan.plane_policy = bridge.plane_policy(opts)
    plan.pad_shapes = opts.get("pad_shapes") or "kicad"
    fixed = {x["uuid"] for x in critical_write.routing(b) if x.get("locked")}
    fills = bridge.pcbnew_io.zone_fills(b)["zones"]
    nets = sorted(lastmile.open_nets(read(b.parent / "drc.json")))
    for mode in modes:
        start = monotonic()
        out = wd / mode
        out.mkdir()
        attempt = out / "attempt.kicad_pcb"
        # Always restart from the unmodified submitted board. Avoid automatic
        # via-in-pad and any fallback to the external rip-up router.
        result = lastmile.close(b, info, plan, fills, attempt, nets=nets,
                               fixed=fixed, sev=opts["severities"], rip=mode != "join",
                               txn=True, pad_retry=False, edge_retry=mode == "edge",
                               deadline=now() + limit)
        if sha(b) != before["sha256"]:
            raise ValueError("staged input changed")
        c = drc.stage_board(attempt, b, out)
        fresh = measure(c, "refilled", True)
        saved = measure(c, "saved")
        report["edits"][mode] = dict(joined=result["joined"], ripped=len(result["ripped"]),
            added=len(result["added"]), pruned=len(result.get("pruned", [])),
            refilled=fresh, saved=saved, wall_s=round(monotonic()-start, 3), sha256=sha(c))
        print(wd.name, mode, initial, saved, flush=True)
    report["wall_s"] = round(monotonic()-t, 3)
    report["cpu_s"] = round(sum(os.times()[:4])-sum(cpu[:4]), 3)
    report["peak_kib"] = max(resource.getrusage(c).ru_maxrss for c in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    report["limit_s"] = limit
    if sha(parent) != before["sha256"] or sha(placed) != before["placed_sha256"]:
        raise ValueError("pilot mutated")
    (wd/"report.json").write_text(json.dumps(report, indent=2))


def main(args):
    seen = {}
    failures = []
    for f in sorted(args.pilot.resolve().glob("*/*/result.json")):
        r = read(f)
        if (r.get("errors") != {} or r.get("pre_errors") != {}
                or (r.get("opens") or 0) < 1 or (args.near and r["opens"] > 4)):
            continue
        src = f.parent
        key = src.parent.name + "-" + src.name
        if args.arms and src.name not in args.arms:
            continue
        identity = tuple((p.name, sha(p)) for p in sorted(src.glob("board.kicad_*"))
                         if p.suffix != ".kicad_prl")
        if (r.get("source_intact") is not True
                or r["sha256"] != sha(src / "board.kicad_pcb")
                or r["placed_sha256"] != sha(src / "placed.kicad_pcb")):
            raise ValueError("changed pilot input")
        if args.resume and (args.out / key / "report.json").exists():
            record = read(args.out / key / "report.json")
            if (record["parent"] != r["sha256"] or set(record["edits"]) != set(args.modes)
                    or record.get("limit_s", args.seconds) != args.seconds
                    or any(sha(args.out / key / mode / "board.kicad_pcb") != row["sha256"]
                           for mode, row in record["edits"].items())):
                raise ValueError("mismatched existing trial")
            seen[identity] = args.out / key
            continue
        if args.unique and identity in seen:
            if args.alias:
                previous = seen[identity]
                prior = read(previous / "report.json")
                if sha(src / "board.kicad_pcb") != r["sha256"] or r["sha256"] != prior["parent"]:
                    raise ValueError("changed alias")
                for mode in args.modes:
                    parent = previous / mode / "board.kicad_pcb"
                    if sha(parent) != prior["edits"][mode]["sha256"]:
                        raise ValueError("edited artifact changed")
                    drc.stage_board(parent, parent, args.out / key / mode)
                prior["alias"] = previous.name
                (args.out / key / "report.json").write_text(json.dumps(prior, indent=2))
            print(key, "same board and rules")
            continue
        try:
            repair(src, args.out.resolve()/key, args.seconds, args.modes)
            seen[identity] = args.out / key
        except Exception as exc:
            failures.append(key)
            print(key, "failed", type(exc).__name__, str(exc)[:400], flush=True)
    if failures:
        raise SystemExit("incomplete cases " + str(failures))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("pilot", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seconds", type=int, default=40)
    p.add_argument("--modes", nargs="+", choices=["join","txn","edge"], default=["join","txn","edge"])
    p.add_argument("--resume", action="store_true")
    p.add_argument("--unique", action="store_true")
    p.add_argument("--near", action="store_true")
    p.add_argument("--alias", action="store_true")
    p.add_argument("--arms", nargs="+")
    main(p.parse_args())
