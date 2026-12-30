# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a frozen, equal native opportunity study. No access to external grades."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from experiment9 import read,save,sha
from sources12 import verify


PHASES = {
    "first":["raw","fit"],
    "constructor":["auto","geometry"],
    "native":["retry"],
    "old":["r11"],
    "new":["hybrid","satellite"],
}
TRIALS = {
    "unaided":["raw","retry"],
    "r11":["fit","r11"],
    "r12":["fit","hybrid"],
    "automatic":["auto","geometry"],
    "seat":["fit","satellite"],
}
# Charged retries can reuse only verified identical native input and policy.
PEERS = dict(fit=["raw"],retry=["raw"],r11=["fit"],geometry=["auto"],satellite=["hybrid"])
BUDGET = dict(time_s=210,rounds=2,pitch_mm=.5,finish=False)


def posed(folder,k,j):
    f = folder/"jobs"/k
    if not (f/"session.json").is_file():
        raise ValueError("incomplete model receipt")
    decision = read(f/"session.json")
    if sha(f/"problem.json")!=j["identity"] or j["pcb"]!=sha(Path(j["data"])/"start.kicad_pcb"):
        raise ValueError("stale shared brief")
    if "failed" in decision:
        return None
    p = f/"pose.json"
    if sha(p)!=decision["pose"]:
        raise ValueError("changed model drawing")
    return read(p)["requested"]


def options(folder,k,j,slot,prompts):
    root = folder.parent.parent
    prior = root/"runs"/k/("auto" if slot=="geometry" else "fit")
    tried = []
    if (prior/"decision.json").exists():
        tried.append(read(prior/"decision.json")["id"])
    if slot=="geometry":
        return {},dict(concepts={},priorities=["routing","loss"],tried=tried,
                       service=dict(suggest=True)),[]
    if slot=="retry":
        return posed(root/"retry",k,j),None,[]
    original = posed(root/"common",k,j)
    if slot in ("raw","fit"):
        return original,None,[]
    role = prompts[j["board"]]
    options = dict(concepts={},tried=tried,priorities=role["priorities"])
    if slot=="satellite":
        # No model role or second drawing, just fixed same-net inference.
        if original is None:
            return None,None,[]
        options.update(service=dict(suggest=True),priorities=["routing","loss"])
        return original,options,[]
    if revision:=posed(root/"coach",k,j):
        options["concepts"]["revision"] = revision
    follow = read(root/"coach/inputs.json")[k]
    if any(follow.get(n)!=v for n,v in j.items()):
        raise ValueError("different model case")
    flags = []
    if slot=="hybrid":
        options["service"] = dict(role["service"])
    if "reserve" in follow:
        p = root/"coach/jobs"/k/"reserve.json"
        if sha(p)!=follow["reserve"]:
            raise ValueError("changed escape evidence")
        flags += ["--reserve",p]
        if slot=="hybrid":
            flags.append("--optional-reserve")
            options["service"]["opens"] = read(p)["opens"]
    return original or {},options,flags


def run(args):
    root = args.root.resolve()
    jobs = read(root/"common/inputs.json")
    pins = verify(root/"selection")
    expected = {(b,s) for b,case in pins.items() for s in case["seeds"]}
    if len(jobs)!=len(expected) or {(j["board"],j["seed"]) for j in jobs.values()}!=expected:
        raise ValueError("incomplete paired sample")
    prompts = read(root/"roles/roles.json") if args.phase in ("old","new") else {}
    def trial(k):
        j = jobs[k]
        d = Path(j["data"])
        if pins[j["board"]]["inputs"]["start.kicad_pcb"]!=j["pcb"] or sha(d/"start.kicad_pcb")!=j["pcb"]:
            raise ValueError("unsealed start")
        folder = root/"runs"/k
        folder.mkdir(exist_ok=True,parents=True)
        for slot in PHASES[args.phase]:
            out = folder/slot
            if (out/"result.json").exists() or (folder/(slot+".skip")).exists():
                if args.resume:
                    continue
                raise FileExistsError(out)
            arm = {"raw":"raw","fit":"fit","retry":"raw","auto":"auto"}.get(slot,"layout")
            poses,meta,flags = ({} ,None,[]) if slot=="auto" else options(folder,k,j,slot,prompts)
            if poses is None:
                save(folder/(slot+".skip"),dict(status="missing drawing",board=j["board"],seed=j["seed"]))
                print(k,slot,"recorded",flush=True)
                continue
            proposal = folder/(slot+".json")
            save(proposal,dict(requested=poses))
            options_file = folder/(slot+".options.json")
            if meta is not None:
                save(options_file,meta)
                flags.extend(["--competition",options_file])
            if slot in ("satellite","geometry"):
                flags.extend(["--seat-from","original" if slot=="satellite" else "automatic"])
            if "--reserve" not in flags:
                for peer in PEERS.get(slot,[]):
                    if (folder/peer/"result.json").is_file():
                        flags.extend(["--share-route",folder/peer])
            cmd = [sys.executable,args.pilot,"--data",d,"--out",out,"--pose",proposal,"--arm",arm,
                   "--seed",str(j["seed"]),"--time",str(BUDGET["time_s"]),
                   "--rounds",str(BUDGET["rounds"]),"--pitch",str(BUDGET["pitch_mm"]),
                   "--cad",args.cad,"--wheel-python",args.python,*flags]
            with (folder/(slot+".log")).open("xb") as log:
                subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT)
            if not (out/"result.json").is_file():
                raise RuntimeError("missing receipt "+slot)
            row = read(out/"result.json")
            if row.get("source_intact") is not True or row.get("start_sha256")!=j["pcb"]:
                raise ValueError("source or placement changed")
            print(k,slot,"recorded",flush=True)
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(trial,jobs))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("phase",choices=PHASES)
    for name in ("root","pilot","cad","python"):
        p.add_argument(name,type=Path)
    p.add_argument("--workers",type=int,default=3)
    p.add_argument("--resume",action="store_true",help="skip durable receipts, never repeat a failed slot")
    run(p.parse_args())
