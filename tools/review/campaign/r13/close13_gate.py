# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-bind parent and trial copies for independent development-only native gates."""

from argparse import ArgumentParser
from pathlib import Path

import lock10 as lock
import run10


def export(args):
    rows = []
    seen = {tuple(sorted(r["files"].items())) + (r["board"], r["seed"])
            for previous in args.skip for r in lock.read(previous)}
    for path in sorted(args.trials.resolve().glob("*/report.json")):
        test = lock.read(path)
        board, seed, arm = path.parent.name.split("-")
        base = args.pilot.resolve() / (board + "-" + seed) / arm
        inputs = {"origin": test["parent"]}
        inputs.update({k: v["sha256"] for k,v in test["edits"].items()})
        for mode, digest in inputs.items():
            if args.edits_only and mode == "origin":
                continue
            if args.survivors:
                if mode == "origin":
                    continue
                trial = test["edits"][mode]
                if any(trial[k]["opens"] or trial[k]["errors"] for k in ("refilled","saved")):
                    continue
            src = (base if mode == "origin" else path.parent / mode) / "board.kicad_pcb"
            if digest != lock.sha(src):
                raise ValueError("altered artifact")
            files = lock.hashes(lock.board_files(src))
            key = tuple(sorted(files.items())) + (board, int(seed))
            if args.unique and key in seen:
                continue
            seen.add(key)
            rows.append(dict(board=board, seed=int(seed), data=str(args.data.resolve()/board),
                             id=args.label, stage="layout", arm=arm+mode, chosen=True, file=str(src),
                             files=files))
    if not rows or args.out.exists():
        raise ValueError("require completed trials and a new manifest")
    lock.seal(rows)
    lock.write(args.out, rows)
    print(len(rows), lock.sha(args.out))


def report(args):
    records = lock.read(args.root / "manifest.json")["rows"]
    for rec in records:
        native = run10.read_cached(args.root / rec["job"], run10.fingerprint("native"), rec["job"], "native")
        print(rec["board"], rec["seed"], rec["arm"], native["strict"], native["issues"])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="op", required=True)
    export_args = s.add_parser("export")
    export_args.add_argument("--survivors", action="store_true")
    export_args.add_argument("--label", default="pilot")
    export_args.add_argument("--edits-only", action="store_true")
    export_args.add_argument("--unique", action="store_true")
    export_args.add_argument("--skip", nargs="+", default=[], type=Path)
    for key in ("data","pilot","trials","out"):
        export_args.add_argument(key, type=Path)
    s.add_parser("report").add_argument("root", type=Path)
    args = p.parse_args()
    (export if args.op == "export" else report)(args)
