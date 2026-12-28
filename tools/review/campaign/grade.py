# SPDX-License-Identifier: GPL-3.0-or-later
"""An independent, restartable grader. No access to treatment prompts or choices."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time


def grade(job, revision):
    board = job.split("-")[0]
    src = Path("runs") / job / revision
    target = Path("checks") / job / revision
    target.mkdir(parents=True,exist_ok=True)
    path = src / "board.kicad_pcb"
    if not path.is_file() or (src / "error.txt").is_file():
        (target / "failed.json").write_text(json.dumps({"editor": "no usable layout"}))
        return "no layout"
    with (target / "verify.log").open("a") as log:
        r = subprocess.run([sys.executable, "verify.py", board, path, target],
                           stdout=log, stderr=log, timeout=1200)
    row = json.loads((target / "stats.json").read_text())
    if r.returncode or row["status"] != "done":
        return "error"
    return "clean" if row["clean"] else "flagged"


def main():
    planned = [(job,label) for job in json.loads(Path("manifest.json").read_text()) for label in "AB"]
    submitted = set()
    running = {}
    with ThreadPoolExecutor(4) as pool:
        while running or len(submitted) < len(planned):
            for key, task in list(running.items()):
                if task.done():
                    try:
                        verdict = task.result()
                    except Exception as exc:
                        verdict = repr(exc)
                    print(*key, verdict, flush=True)
                    del running[key]
            for key in planned:
                if len(running) >= 4:
                    break
                if key not in submitted and (Path("runs").joinpath(*key)/"result.json").exists():
                    running[key] = pool.submit(grade,*key)
                    submitted.add(key)
            time.sleep(2)


if __name__ == "__main__":
    main()
