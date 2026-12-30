# SPDX-License-Identifier: GPL-3.0-or-later
"""Ask a designer once per circuit. No poses, reference boards or scores enter this pass."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
from time import perf_counter

from advice8 import emit, safe, short
from experiment9 import read, save, sha
from seed10 import decode
from haslam.review.concepts import priorities
from haslam.review.dc import Snapshot
from haslam.review.layout_service import Service


def prompt(item):
    return safe(item["question"]+"\n"+short(item["facts"]))


def prepare(fixture,exe,out,spool):
    prompts,manifest = {},{}
    for j in read(fixture):
        key = j["name"]
        d = Path(j["data"])
        folder = out/key
        folder.mkdir(parents=True)
        board = d/"start.kicad_pcb"
        duties = read(d/"roles.json")
        spec = dict(fixed=sorted(read(d/"fixed.json")),drive=read(d/"plan.json")["drive"],
                    service={"suggest":True})
        save(folder/"sketch.json",spec)
        checks = read(d/"checks.json")
        if (d/"thermal.json").exists():
            checks["heat"] = read(d/"thermal.json")
        checks.update(preserve_nets=duties["preserve_nets"],compact_nets=duties["compact"])
        save(folder/"checks.json",checks)
        t = perf_counter()
        cmd = ["/usr/bin/time","-f","%M %U %S","-o",folder/"role.usage",exe,board,
               "--sketch",folder/"sketch.json","--handoff","--loads",d/"loads.json",
               "--checks",folder/"checks.json"]
        with (folder/"brief.json").open("xb") as f,(folder/"role.log").open("xb") as log:
            subprocess.run(cmd,stdout=f,stderr=log,check=True,timeout=180)
        elapsed = perf_counter()-t
        item = read(folder/"brief.json")
        if item["board_sha256"]!=sha(board) or item["schema"]!="haslam.review.designer/1":
            raise ValueError("wrong circuit")
        prompts[key] = prompt(item)
        manifest[key] = dict(data=str(d),board=sha(board),request=sha(folder/"brief.json"),
                             task_s=elapsed,peak_rss_kib=int((folder/"role.usage").read_text().split()[0]))
    save(out/"jobs.json",manifest)
    emit(spool,prompts)


def validated(msg,snapshot,held):
    """A bad pin cannot replace a verified declaration or become a made-up fact."""
    answer = decode(msg)
    if ("error" in msg or not msg.get("usage") or not isinstance(answer,dict)
            or set(answer)!={"priorities","targets","exclude"}):
        raise ValueError("invalid answer")
    goals = priorities(answer["priorities"])
    service = dict(targets=answer["targets"],exclude=answer["exclude"],suggest=True)
    service["on_invalid"] = "hold"
    check = Service(snapshot.board,service,held,[],{})
    return goals,service,check.invalid


def collect(out,spool):
    jobs = read(out/"jobs.json")
    hashes = read(spool/"digests.json")
    answers = {}
    for key,j in jobs.items():
        job = out/key
        q = spool/"queue"
        design = read(job/"brief.json")
        pcb = Path(j["data"])/"start.kicad_pcb"
        f = q/(key+".1.json")
        submitted = f.with_suffix(".in")
        if (sha(pcb)!=j["board"] or sha(job/"brief.json")!=j["request"] or
                sha(submitted)!=hashes[key] or prompt(design).encode()!=submitted.read_bytes()):
            raise ValueError("stale circuit or briefing")
        r = read(f)
        item = dict(usage=r.get("usage"),duration=r.get("duration"),prompt=sha(submitted),
                    response=sha(f),task_s=j["task_s"],peak_rss_kib=j["peak_rss_kib"])
        try:
            item["priorities"],item["service"],item["rejected"] = validated(r,Snapshot(pcb),design["facts"]["fixed"])
        except (KeyError,TypeError,ValueError,OverflowError,AttributeError) as exc:
            item["failure"] = type(exc).__name__
            item.update(priorities=["routing","loss"],service={"suggest":True})
        answers[key] = item
    save(out/"roles.json",answers)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("spool",type=Path)
    p.add_argument("--fixture",type=Path)
    p.add_argument("--exe",type=Path)
    a=p.parse_args()
    if a.fixture:
        prepare(a.fixture,a.exe,a.out,a.spool)
    else:
        collect(a.out,a.spool)
