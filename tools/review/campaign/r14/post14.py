# SPDX-License-Identifier: GPL-3.0-or-later
"""One manifest per routed control, using precommitted controls and independent authors."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from options14 import R13, read, save, stamp, experiment, bundle

R14 = "decc483a89a182b44f63e972945489d45d578d15625a6e6cfc530c86bed6219a"


def verify(parent, rows):
    for row in rows:
        if (row["board"],int(row["seed"]),row["parent_arm"],row["parent_sha256"])!=(
                parent["board"],int(parent["seed"]),parent["arm"],parent["sha256"]):
            raise ValueError("candidate refers to another control")
        if bundle(Path(row["file"]))!={**parent["files"],".kicad_pcb":row["sha256"]}:
            raise ValueError("changed file or sidecar")


def one(path, a, wheels, sources):
    parent=read(path)
    name=parent["board"]
    case=f'{name}-{parent["seed"]}-{parent["arm"]}'
    root=a.work/"offers"/case
    root.mkdir(parents=True,exist_ok=True)
    if parent["files"]!=bundle(Path(parent["file"])):
        raise ValueError("changed starting bundle")
    data=Path(parent["data"])
    out=[]
    methods=["r13","r14"]
    if (path.parent/"submitted.json").exists():
        submitted=read(path.parent/"submitted.json")
        verify(parent,submitted)
        out.extend(submitted)
        methods.extend(["model-origin","model-plain"])
    for method in methods:
        inputs=None
        if method.startswith("model"):
            folder=path.parent
            inputs=dict(parent=folder/"starts"/name/"board.kicad_pcb",
                        edit=folder/"requested"/name/method[6:]/"edit.json")
            if not inputs["edit"].exists():
                if not (root/(method+".absent.json")).exists():
                    save(root/(method+".absent.json"),dict(reason="missing proposal"))
                continue
        wheel=wheels[method=="r13"]
        dest=root/method
        if a.resume and (dest/"outcomes.json").exists():
            result=read(dest/"outcomes.json")
            if result["wheel"]!=stamp(wheel) or result["inputs"]["checks"]!=stamp(data/"checks.json"):
                raise ValueError("stale wheel or checks")
            if not result["held"] and not result["submitted"]:
                raise ValueError("incomplete execution")
        else:
            result=experiment(parent,data,dest,wheel,a.cad,sources[name],method,inputs)
        verify(parent,result["submitted"])
        out.extend(result["submitted"])
        print(case,method,len(result["submitted"]),result["held"],flush=True)
    destination=a.work/("queued" if out else "empty")/(case+".json")
    destination.parent.mkdir(exist_ok=True)
    if a.resume and destination.exists() and read(destination)==out:
        return
    temp=destination.with_suffix(".tmp")
    if destination.exists():
        raise FileExistsError(destination)
    save(temp,out)
    temp.rename(destination)
    print(case,"sealed",len(out),stamp(destination),flush=True)


if __name__=="__main__":
    p=ArgumentParser()
    for item in ("work","sources","cad","r13","r14"):
        p.add_argument(item,type=Path)
    p.add_argument("parents",nargs="+",type=Path)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--resume",action="store_true")
    args=p.parse_args()
    installs=[args.r14.resolve(),args.r13.resolve()]
    if list(map(stamp,installs))!=[R14,R13]:
        raise ValueError("changed wheel")
    probes=read(args.sources)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        list(executor.map(lambda f:one(f,args,installs,probes),args.parents))
