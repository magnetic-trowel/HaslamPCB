# SPDX-License-Identifier: GPL-3.0-or-later
"""Tabulate every post-route opportunity, keeping the matched policy denominator."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text())


def collect(args):
    seen = set()
    for job in read(args.enrolled):
        for seed in job["seeds"]:
            name = f"{job['name']}-{seed}"
            for arm in args.arms:
                f = args.runs / name / arm / "result.json"
                folder = args.trials / (name + "-" + arm)
                trial = folder / "report.json"
                item = dict(board=job["name"], seed=seed, arm=arm, original="", before="",
                            status="missing", after="", errors="", warnings_delta="", charged_s="",
                            cpu_s="", process_peak_kib="", candidate="", reused=False)
                if f.exists():
                    rec = read(f)
                    opens = rec.get("opens")
                    if rec["seed"] != seed or rec["name"] != job["name"] or not rec["source_intact"]:
                        raise ValueError("misassigned result")
                    item.update(original=rec.get("sha256"), before=opens)
                    if opens is None or rec.get("errors") != {} or rec.get("pre_errors") != {}:
                        item["status"] = "no route or prior issue"
                    elif opens == 0:
                        item["status"] = "already connected"
                    elif not trial.exists():
                        item["status"] = "no receipt"
                    else:
                        result = read(trial)
                        original = sha(f.with_name("board.kicad_pcb"))
                        if result["parent"] != original or rec["sha256"] != original:
                            raise ValueError("input changed")
                        if result["initial"]["opens"] != opens:
                            raise ValueError("different baseline")
                        row = result["edits"][args.mode]
                        candidate = sha(folder / args.mode / "board.kicad_pcb")
                        if row["sha256"] != candidate:
                            raise ValueError("trial changed")
                        if result.get("alias"):
                            ref = read(args.trials / result["alias"] / "report.json")
                            if ref["parent"] != original or ref["edits"] != result["edits"]:
                                raise ValueError("different parent or output for shared copy")
                        stages = (row["saved"], row["refilled"])
                        n = max(v["opens"] for v in stages)
                        errors = max(v["errors"] for v in stages)
                        status = ("issue" if errors else "native closed" if not n else
                                  "fewer opens" if n < opens else "more opens" if n > opens else "no gain")
                        item.update(status=status, after=n, errors=errors,
                                    warnings_delta=row["saved"]["warnings"]-result["initial"]["warnings"],
                                    charged_s=round(result["wall_s"], 2),
                                    cpu_s=result.get("cpu_s", ""), process_peak_kib=result.get("peak_kib", ""),
                                    candidate=candidate, reused=bool(result.get("alias")))
                        seen.add(trial)
                if trial.exists() and trial not in seen:
                    raise ValueError("unexpected trial")
                yield item
    if seen != set(args.trials.glob("*/report.json")):
        raise ValueError("unmapped trials")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("enrolled", "runs", "trials"):
        p.add_argument(key, type=Path)
    p.add_argument("--mode", default="edge")
    p.add_argument("--arms", nargs="+", default=["raw", "fit", "capacity", "independent"])
    rows = list(collect(p.parse_args()))
    w = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
