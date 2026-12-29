# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal schematic families, calibrated requests, both arms and the exact reviewer."""
from argparse import ArgumentParser
from pathlib import Path

from cohort10 import earlier, capture
from corpus.identity9 import fingerprint, distinct, physical
from draw10 import build
from experiment9 import save, sha, read


def lock(spec, history, scripts, wheel):
    cases = {}
    for job in spec:
        d = Path(job["data"])
        name = job["name"]
        r = fingerprint(physical(d/"start.kicad_pcb"))
        distinct(r,history)
        if (name in cases or not job["seeds"] or len(set(job["seeds"]))!=len(job["seeds"])
                or job["seeds"]!=read(d/"brief.json")["seeds"] or d.name!=name
                or fingerprint(physical(d/"reference.kicad_pcb"))!=r):
            raise ValueError("empty, duplicated or inconsistent holdout case")
        history[sha(d/"start.kicad_pcb")] = dict(name=name,**r)
        cases[name] = dict(**r, files=capture(d),seeds=job["seeds"])
    files = capture(scripts)
    return dict(cases=cases, wheel=sha(wheel), software=files, model="gpt-6.3-astra",
        authoring="Fresh shared first answer from a blank board. No common autorouter.",
        trials=dict(native="Literal CAD plus native feedback",hybrid="OnePass CAD then review and native",
                    hybridblind="Same physical treatment options with native-only choice"),
        policy=dict(drawings=4,native_opportunities_per_drawing=1,pitch_mm=.5,measurement_meshes=2,
                    first_shared=True,choice_if_more_than_one=True,primary="native vs hybrid",
                    alternatives="first attempt and prefix support, hybridblind selector control"),
        permissions="All new traces authorized. Let the treatment fit ordinary traces down to declared "
                    "board minima, detour through the waypoints and reseat vias within their lands. "
                    "Never relax declared preserve_nets. Retain literal drawings on failed preflight.")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("inventory","scripts","wheel","work","spool","exclusion"):
        p.add_argument(k,type=Path)
    p.add_argument("earlier",type=Path,nargs="+")
    a = p.parse_args()
    spec = read(a.inventory)
    history = earlier(a.earlier,a.exclusion)
    n = len(history)
    locked = lock(spec,history,a.scripts,a.wheel)
    a.work.mkdir(parents=True)
    save(a.work/"identity.json",dict(prior=n,**locked))
    build(spec,a.work/"first",a.spool)
    save(a.work/"seal.json",dict(identities=sha(a.work/"identity.json"),
        prompts=sha(a.spool/"digests.json"), starts=sha(a.work/"first"/"inputs.json")))
    print(n,"prior, cases",len(spec),"jobs",len(read(a.work/"first"/"inputs.json")),
          sha(a.work/"seal.json"),flush=True)
