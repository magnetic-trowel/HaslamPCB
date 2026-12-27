# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Check the exported boards alone, using KiCad's standalone board defaults."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def refill(archive,folder,additional,cli,workers):
    """Never extract arbitrary paths or trust a cached DRC in the packet."""
    with ZipFile(archive) as z, TemporaryDirectory() as td:
        rows=csv.DictReader(io.StringIO(z.read(folder+"matched.csv").decode()))
        names=[folder+r["layout"] for r in rows]+additional
        if not names or len(names)!=len(set(names)):
            raise ValueError("missing or duplicate layout")
        keys=[k+".kicad_pcb" for k in names]
        counts=Counter(z.namelist())
        sources=[]
        for i,key in enumerate(keys):
            if counts[key]!=1:
                raise ValueError(key)
            src=Path(td)/f"board{i}.kicad_pcb"
            src.write_bytes(z.read(key))
            sources.append(src)

        def check(item):
            name,src=item
            target=src.with_suffix(".json")
            subprocess.run([cli,"pcb","drc","--refill-zones","--all-track-errors","--severity-all",
                            "--format","json","-o",str(target),str(src)],
                           check=True,stdout=subprocess.DEVNULL)
            report=json.loads(target.read_text(encoding="utf8"))
            violations=report["violations"]
            return dict(layout=name,opens=len(report["unconnected_items"]),
                        errors=sum(x["severity"]=="error" for x in violations),
                        warnings=dict(Counter(x["type"] for x in violations if x["severity"]=="warning")),
                        file_hash=hashlib.sha256(src.read_bytes()).hexdigest())

        with ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(check,zip(names,sources)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--folder",default="deep/")
    parser.add_argument("--also",nargs="*",default=[])
    parser.add_argument("--cli",default="kicad-cli")
    parser.add_argument("--workers",type=int,default=1)
    args=parser.parse_args()
    result=refill(args.archive,args.folder,args.also,args.cli,args.workers)
    with args.output.open("x",encoding="utf8") as f:
        json.dump(result,f,indent=2)
    if any(r["errors"] or r["opens"] for r in result):
        raise SystemExit("board errors or opens detected")
