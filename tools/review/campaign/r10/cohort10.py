# SPDX-License-Identifier: GPL-3.0-or-later
"""Lock anonymous holdouts before the first model response. No PCB scores here."""
from pathlib import Path
import argparse

from corpus.identity9 import distinct, fingerprint, physical, verify_history
from experiment9 import save, sha, read
from seed10 import build


# The first branch has two independent model turns with native diagnoses.
# fit and both challengers share its first sketch. The second fit uses its retry.
# Native-only choice on identical fit options separates selector from constructor.
TRIALS = {
    "native": (False, ("raw", "retry")),
    "fitted": (True, ("fit", "refit")),
    "judge": (False, ("fit", "refit")),
    "aligned": (True, ("fit", "aligned")),
    "guided": (True, ("fit", "guided")),
    "auto": (True, ("auto",)),
}
PARAMETERS = dict(time_s=95, rounds=2, pitch_mm=0.5, finish=False, reuse=False)
SOURCES = ["family10.py", "seed10.py", "cohort10.py", "retry10.py", "pilot.py", "bridge.py", "vote10.py"]


def capture(d):
    return {p.relative_to(d).as_posix():sha(p)
            for p in sorted(d.rglob("*")) if p.is_file() and not p.name.endswith(".lck")}


def earlier(roots, exclusion):
    history = verify_history(read(exclusion), set())
    for root in roots:
        if not root.is_dir():
            raise ValueError("missing development fixtures")
        for case in sorted(root.iterdir()):
            if not case.is_dir():
                continue
            for stem in ("start", "reference", "human"):
                path = case/(stem+".kicad_pcb")
                if path.exists():
                    history[sha(path)] = dict(name=case.name, **fingerprint(physical(path)))
                    break
            else:
                raise ValueError("missing development layout "+case.name)
    return history


def freeze(spec, history, scripts, wheel):
    digest = {}
    for case in spec:
        d = Path(case["data"])
        p = d/"start.kicad_pcb"
        r = fingerprint(physical(p))
        distinct(r, history)
        if fingerprint(physical(d/"reference.kicad_pcb")) != r:
            raise ValueError("schematic reference mismatch")
        name = case["name"]
        if name in digest or not case["seeds"] or len(set(case["seeds"])) != len(case["seeds"]):
            raise ValueError("missing or duplicated test cases")
        history[sha(p)] = dict(name=name, **r)
        digest[name] = dict(**r, files=capture(d), seeds=case["seeds"])
    return dict(wheel=sha(wheel), software={n:sha(scripts/n) for n in SOURCES},
                cases=digest, trials=TRIALS, parameters=PARAMETERS, model="gpt-6.3-astra")


def prepare(args):
    h = earlier(args.earlier, args.exclusions)
    spec = read(args.spec)
    lock = freeze(spec, h, args.scripts, args.wheel)
    args.work.mkdir(parents=True)
    save(args.work/"frozen.json", lock)
    print("lock", sha(args.work/"frozen.json"), flush=True)
    build(spec, args.work, args.spool)
    print("jobs", len(read(args.work/"inputs.json")), "prompts", sha(args.spool/"digests.json"))


def options(origin, first, second, trials=None):
    paths = {k:str(first/"{key}"/k) for k in ("raw","fit","auto","guided","aligned")}
    paths.update(retry=str(second/"{key}"/"raw"), refit=str(second/"{key}"/"fit"))
    result = []
    for k,(assist, arms) in TRIALS.items():
        if trials and k not in trials:
            continue
        result.append(dict(arm=k, origin=str(origin), assisted=assist,
                           alternatives={v:paths[v] for v in arms}))
    return result


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("spec","work","spool","wheel","scripts","exclusions"):
        p.add_argument(name,type=Path)
    p.add_argument("--earlier",nargs="+",required=True,type=Path)
    prepare(p.parse_args())
