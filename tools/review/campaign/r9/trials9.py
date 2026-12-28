# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a specified wheel and host in isolation and verify the saved receipts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import os
from pathlib import Path

from experiment9 import PCB, checked, execute, files, read, save, sha


def process(key, *, root, out, exe, driver, settings, count, pitch, solo=False):
    source, meta = checked(root, key)
    work = out/key
    work.mkdir(parents=True)
    args = [source/PCB, "--loads", source/"loads.json", "--checks", source/(settings+".json")]
    def evaluate(task, *cmd):
        timing = execute(work, task, [exe, "-I", *cmd])
        path = work/(task+".out")
        if timing["exit"] not in (0, 1) or not path.stat().st_size:
            return None
        return read(path)
    def call(task, *argv):
        return evaluate(task, "-m", "haslam_review.review", *argv)
    result = dict(key=key, mode=settings, pitch=pitch, count=count, parent=meta["files"], chosen="input",
                  request_sha256=sha(args[-1]), host_sha256=sha(driver))
    report = call("review", *args, "--refine", "--pitch", pitch, "--assist")
    result["state"] = "review failure"
    if report:
        result["review_sha256"] = sha(work/"review.out")
        result["state"] = "blocked"
        result["version"] = report.get("solver_version")
        card = call("next", "--report", work/"review.out", "--next")
        if card and isinstance(card.get("trial"), dict):
            if report["board_sha256"] != meta["files"][".kicad_pcb"] or card["board_sha256"] != report["board_sha256"]:
                raise ValueError("wrong review or next report")
            if not solo:
                candidate = root/"ordinary"/key
                feedback = read(candidate/"outcome.json")
                from fidelity import admission9
                admission9.ordinary(source,meta,candidate,feedback,{})
                if feedback["selected"] == "candidate":
                    if files(candidate/PCB) != feedback["files"]:
                        raise ValueError("changed candidate")
                    args.extend(["--candidate", candidate/PCB])
            result["state"] = "host failure"
            response = evaluate("host", driver, *args, "--report", work/"review.out", "--next",
                                "--count", count, "--out", work/"trials",
                                "--kicad-cli", os.environ["HASLAM_KICAD_CLI"])
            if response:
                row = read(work/"trials"/"result.json")
                if row["parent_sha256"] != report["board_sha256"] or row["selected"] != response["selected"]:
                    raise ValueError("saved host choice mismatch")
                result["eligibility"] = {k:v["status"] for k,v in row["rows"].items()}
                result["proposals"] = {k:v["kind"] for k,v in row["rows"].items()}
                result["state"] = "withheld" if row["selected"] is None else "decided"
                result["chosen"] = row["selected"] or "input"
                result["files"] = {k:files(work/"trials"/p) for k,p in row["boards"].items()}
                from fidelity import admission9
                if not admission9.assisted(source,meta,work,result,
                                           candidate=root/"ordinary"/key,record=True):
                    result["state"] = "withheld due to saved route mismatch"
                    result["chosen"] = "input"
    checked(root, key)
    result["operations"] = [read(p) for p in sorted(work.glob("*-timing.json"))]
    save(work/"receipt.json", result)
    print(work.name, result["state"], result["chosen"], result.get("eligibility"),
          round(sum(t["wall_s"] for t in result["operations"]), 2), flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("wheel_python", type=Path)
    p.add_argument("driver", type=Path)
    p.add_argument("--settings", choices=("r8", "r9"), required=True)
    p.add_argument("--count", type=int, default=3)
    p.add_argument("--pitch", type=float, default=.5)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--solo", action="store_true")
    a = p.parse_args()
    apply = partial(process, root=a.root.resolve(), out=a.out.resolve(), exe=a.wheel_python.absolute(),
                    driver=a.driver.resolve(), settings=a.settings, count=a.count, pitch=a.pitch, solo=a.solo)
    with ThreadPoolExecutor(a.workers) as run:
        list(run.map(apply, read(a.root/"first"/"manifest.json")))
