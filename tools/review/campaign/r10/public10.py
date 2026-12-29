# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze the public matched trial before opening any placement replies."""
from argparse import ArgumentParser
from pathlib import Path

from cohort10 import capture
from corpus.identity9 import distinct, fingerprint, physical
from experiment9 import read, save, sha
from seed10 import build

SCRIPTS = ("ports10.py", "terminal10.json", "mechanics.py", "PUBLIC10.md",
           "public10.py", "seed10.py", "retry10.py", "pilot.py", "bridge.py")
POLICY = dict(literal=["raw", "retry"], hybrid=["fit", "coach"],
              deterministic=["auto"], router_s=150, rounds=2, pitch_mm=0.5,
              evidence=["native", "measured"], resolution="same seed and same rules")


def lock(panel, source, wheel, *, end_to_end=False):
    cases, known = {}, {}
    scripts = SCRIPTS
    if end_to_end:
        scripts = tuple(f for f in scripts if f!="terminal10.json") + (
            "terminal17.json", "END17.md", "coach10.py", "vote10.py", "cad.py",
            "cohort10.py", "public_ledger.py", "ledger.py", "run.sha256")
    specifications = read(source/("terminal17.json" if end_to_end else "terminal10.json"))
    for job in panel:
        data = Path(job["data"])
        info = read(data/"reset.json")
        name = job["name"]
        if (name in cases or len(set(job["seeds"]))!=2 or len(job["seeds"])!=2
                or sha(data/"start.kicad_pcb")!=info["start"]
                or sha(data/"human.kicad_pcb")!=info["original"]
                or sha(data/"reference.kicad_pcb")!=info["original"]
                or specifications[info["original"][:8]]!=read(data/"diagnostic.json")
                or read(data/"diagnostic.json")["seeds"]!=job["seeds"]
                or read(data/"diagnostic.json")["name"]!=name):
            raise ValueError("panel differs from registered source, terminal probes or seeds")
        graph = fingerprint(physical(data/"start.kicad_pcb"))
        distinct(graph, known)
        known[info["original"]] = dict(graph, name=name)
        if graph!=fingerprint(physical(data/"human.kicad_pcb")):
            raise ValueError("circuit mismatch")
        cases[name] = dict(graph, files=capture(data), seeds=job["seeds"])
    if set(cases)!={s["name"] for s in specifications.values()}:
        raise ValueError("panel omission")
    return dict(protocol=POLICY, wheel=sha(wheel), cases=cases,
                source={f:sha(source/f) for f in scripts}, model="gpt-6.3-astra")


def options(origin, first, second):
    paths = {name:str(first/"{key}"/name) for name in ("raw","fit","auto")}
    paths.update(retry=str(second/"{key}"/"raw"),coach=str(second/"{key}"/"fit"))
    return [dict(arm=arm, origin=str(origin), assisted=measured, detailed=True,
                 alternatives={k:paths[k] for k in POLICY[group]})
            for arm,group,measured in (("literal","literal",False),("hybrid","hybrid",True),
                                      ("literalview","literal",True),("hybridblind","hybrid",False),
                                      ("deterministic","deterministic",True))]


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("panel", "source", "wheel", "work", "spool"):
        p.add_argument(key, type=Path)
    p.add_argument("--end-to-end", action="store_true", help="freeze the END17 panel and run identities")
    args=p.parse_args()
    panel=read(args.panel)
    receipt=lock(panel,args.source,args.wheel,end_to_end=args.end_to_end)
    args.work.mkdir(parents=True)
    save(args.work/"frozen.json",receipt)
    print("sealed",sha(args.work/"frozen.json"), flush=True)
    build(panel,args.work,args.spool)
    print("prompts",sha(args.spool/"digests.json"))
