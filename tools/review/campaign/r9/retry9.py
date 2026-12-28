# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""An unaided, equal-geometry-attempt control. Native feedback only."""
import argparse
from collections import Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from advice8 import END, emit, safe, short
from haslam.review.native_warnings import evidence as warnings
from experiment9 import FIRST, CASE, PCB, checked, files, ordinary, read


ATTEMPTS = (2,3,4)
AGAIN = """
You may submit one more independent revision of the original board below.
Previous attempts and native feedback follow the original description. Repair rejected
edits or explore a better alternative to a passing edit. Coordinates are in mm. Keep
every requested change in this revision because every change starts from the original.
Every passing copy will be available at final selection. Track names must match exactly.
"""


def case_dir(root,key,i):
    return root/"ordinary"/key if i==1 else root/"retry"/key/str(i)


def evidence(root,key,i,meta):
    """Forward only the attempted geometry and public rule descriptions."""
    trial = case_dir(root,key,i)
    info = read(trial/"outcome.json")
    row = dict(status=info["status"])
    from fidelity import admission9
    admission9.ordinary(root/"starts"/key,meta,trial,info,row)
    label = "candidate" if i==1 else f"retry-{i}"
    if (trial/"shown.json").is_file():
        attempted = read(trial/"shown.json")
        if attempted:
            row["request"] = attempted
    if "native" in info:
        native = info["native"]
        row.update(errors=dict(Counter(native["errors"])),opens=native["opens"],
                   warnings=native["warnings"])
        drc = read(trial/"drc.json")
        row.update(warnings(read(root/"starts"/key/"drc.json"),drc))
        if native["errors"] or native["opens"]:
            if drc["coordinate_units"]!="mm":
                raise ValueError("unexpected diagnostic coordinates")
            labels = {k:v for v,k in meta["trackids"].items()}
            details = []
            for error in drc["violations"]+drc["unconnected_items"]:
                if error.get("severity","error")!="error":
                    continue
                items = []
                for x in error.get("items",[]):
                    part = dict(pos=x.get("pos"),object=x["description"])
                    if x.get("uuid","")[:8] in labels:
                        part["track"] = labels[x["uuid"][:8]]
                    items.append(part)
                details.append(dict(type=error["type"],description=error["description"],items=items))
            row["first_diagnostics"] = details[:8]
            row["diagnostic_count"] = len(details)
    if row["status"]=="invalid":
        row["cause"] = "Check exact IDs, allowed shapes, nets and editor grammar."
    if info["selected"]!="candidate":
        return label,row,None
    src = trial/PCB
    if (not info["native"]["clear"] or files(src)!=info["files"] or
            any(info["files"].get(k)!=meta["files"].get(k) for k in (".kicad_pro",".kicad_dru"))):
        raise ValueError("rejected or changed trial")
    return label,row,src


def message(root,key,i):
    base,meta = checked(root,key)
    prior = {}
    for j in range(1,i):
        name,r,_ = evidence(root,key,j,meta)
        prior[name] = r
    return safe(FIRST+CASE+AGAIN+"\n"+short(read(base/"geometry.json"))+"\n"+short(prior)+END)


def main(root,i,apply=False):
    directory = root/("attempt-"+str(i))
    keys = read(root/"first"/"manifest.json")
    if not apply:
        emit(directory,{k:message(root,k,i) for k in keys})
        return
    def process(key):
        if (directory/"queue"/(key+".1.in")).read_bytes()!=message(root,key,i).encode():
            raise ValueError("native feedback changed after dispatch")
        ordinary(root,key,i)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(process,keys))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("attempt",type=int,choices=ATTEMPTS)
    p.add_argument("--apply",action="store_true")
    args = p.parse_args()
    main(args.root.resolve(),args.attempt,args.apply)
