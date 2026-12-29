# SPDX-License-Identifier: GPL-3.0-or-later
"""Blank-board second tries. Share only CAD feedback and the model's proposals."""
from collections import Counter
from pathlib import Path
import argparse

from seed10 import TASK, OUTPUT, emit, read, safe, save, sha, short

AGAIN = """
Your previous placement and its native diagnostics follow. You get one more placement.
If the first passed, explore a different arrangement that could improve physics.
If it failed, use the diagnostics to correct it. Do not move fixed parts.
You can still select the first board at the end if it passed.
"""


def diagnostics(directory):
    result = read(directory/"result.json")
    routed = (directory/"drc.json").is_file()
    report = read(directory/("drc.json" if routed else "preflight.json"))
    if report["coordinate_units"] != "mm":
        raise ValueError("unknown coordinate units")
    violations = report["violations"] + (report["unconnected_items"] if routed else [])
    rows = [dict(kind=e["type"], message=e["description"],
                 objects=[dict(what=i["description"], at=i.get("pos")) for i in e.get("items", [])])
            for e in violations if e.get("severity", "error") == "error"]
    return dict(after_routing=routed, errors=len(rows), diagnostics=rows[:12],
                opens=result.get("opens") if routed else None,
                warnings=dict(Counter(e["type"] for e in violations if e.get("severity") == "warning")))


def build(origin, tested, work, spool):
    jobs, prompts = {}, {}
    for key, job in read(origin/"inputs.json").items():
        folder = origin/"jobs"/key
        old = read(folder/"session.json")
        if "failed" in old:
            prev = dict(error="Previous placement missing, invalid or incomplete")
        else:
            if old["pose"] != sha(folder/"pose.json"):
                raise ValueError("changed previous placement")
            prev = dict(read(folder/"pose.json"), native=diagnostics(tested/key/"raw"))
        new = work/"jobs"/key
        new.mkdir(parents=True)
        problem = read(folder/"problem.json")
        save(new/"problem.json", problem)
        save(new/"previous.json", prev)
        jobs[key] = dict(job, previous=sha(new/"previous.json"))
        prompts[key] = message(problem, read(new/"previous.json"))
    save(work/"inputs.json", jobs)
    emit(spool, prompts)


def message(problem, prev):
    return safe(TASK + short(problem) + AGAIN + short(prev) + OUTPUT)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("origin", type=Path)
    p.add_argument("tested", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("spool", type=Path)
    a = p.parse_args()
    build(a.origin, a.tested, a.work, a.spool)
