# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind supplementary exact FV precomputation and record scope of numerical work."""
import csv
from pathlib import Path
import sys

import grade21
import grade_dc_prefill
import dc10
import run10
import gates12 as g
import lock10 as l


def rows(work):
    root=work/"edit-socket"
    source=work/"both-socket"
    packet=g.readpacket(root/"prefill.json")
    expected=dict(receiver=l.sha(root/"audit.json"),parent=l.sha(source/"audit.json"),
                  script=l.sha(grade_dc_prefill.__file__),run=l.sha(run10.__file__),dc=l.sha(dc10.__file__))
    if packet["binding"]!=expected:raise ValueError("changed precomputation")
    controls={r["job"] for _,r in g.frozen(source,source/"audit.json")}
    jobs={rec["job"]:rec for _,rec in g.frozen(root,root/"audit.json")
          if rec["job"] not in controls and g.readpacket(root/rec["job"]/"native.json")["result"]["strict"]}
    if set(jobs)!=set(packet["jobs"]):raise ValueError("incomplete precomputation")
    for job,meta in packet["jobs"].items():
        file=root/job/"dc.json"
        if l.sha(file)!=meta["packet"] or meta["job"]!=job or meta["stages"]["dc"]!="measured":
            raise ValueError("unbound FV timing")
        dc=g.readpacket(file)["result"]
        yield dict(study=root.name,job=job,packet_sha256=l.sha(file),prefill_sha256=l.sha(root/"prefill.json"),
                   profiled=meta.get("profiled",False),seconds=meta["seconds"],cpu_s=meta["cpu_s"],
                   peak_KiB=meta["worker_peak_KiB"],startup_child_peak_KiB=meta["child_peak_KiB"],
                   fv_s=dc["seconds"],frozen_complete=dc["complete"],total_prefill_wall_s=packet["elapsed_s"])


if __name__=="__main__":
    data=list(rows(Path(sys.argv[1]).resolve()))
    with Path(sys.argv[2]).open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    print(len(data),"precomputed",sum(r["cpu_s"] for r in data),"CPU s")

