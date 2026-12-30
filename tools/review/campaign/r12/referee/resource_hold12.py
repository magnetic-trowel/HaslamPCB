# SPDX-License-Identifier: GPL-3.0-or-later
"""Register an explicit human-reference FV omission after a resource cutoff.

This performs the original geometric gates again, on a separately verified
human artifact only. There is deliberately no DC result. The attempted solver
and grade are recorded alongside the independent hold producer. No primary
artifact or field receipt is overwritten.
"""
from pathlib import Path
import argparse
import json
import time
import gates12 as g
from gates12 import l,n


def hold(root,folder,episode):
    info=json.loads(episode.read_text())
    assert info["status"]=="resource hold" and info["available_kib"]<4*1024**2
    assert min(info["cpu_s"],info["elapsed_s"],info["peak_kib"])>0
    plan=g.pin(folder)
    frozen=g.frozen(root,root/"audit.json")
    targets=[(row,rec)for row,rec in frozen if rec["job"]==info["job"]]
    assert targets and all(row["arm"]=="human" and rec["board"]==info["board"]for row,rec in targets)
    row,rec=targets[0]
    target=root/rec["job"]/"submitted_dc.json"
    if target.exists():
        raise FileExistsError("refusing to replace a receipt")
    t=time.perf_counter()
    native,saved=g.entry(root,plan,row,rec)
    assert saved and native["submitted_clean"]
    path,b,fills=saved
    groups=n.graph(b,fills)
    split=[net for net,stat in groups.items()if stat["open_groups"]]
    issues=[]
    source=n.load(l.fixture(row["data"])["source"+l.PCB])
    geometry=n.check_identity(source,b,l.read(Path(row["data"])/"fixed.json"),issues,"submitted",
        source_path=l.fixture(row["data"])["source"+l.PCB],submitted_path=path)
    assert l.sha(path)==plan["boards"][row["board"]]["human"][l.PCB]
    assert l.bind(row)==rec
    packet=dict(job=rec["job"],case=rec["case"],board=row["board"],
        program=l.sha(g.__file__),dc_code=plan["dc"],authority="submitted",
        strict_as_saved=not split and not issues,primary_credit=False,
        gate_clean=native["submitted_clean"],errors=native["original"]["errors"],
        opens=native["original"]["opens"],exclusions=native["original"]["excluded_errors"],
        refill_clean=native["refill_clean"],fill_change=native["changed_fill_mm2"],
        issues=native["issues"],native_strict=native["strict"],nets=groups,
        disconnected=split,submitted_issues=issues,submitted_geometry=geometry,
        status="unavailable",resource_hold=info,producer=l.sha(__file__),
        episode_sha256=l.sha(episode),seconds=info["elapsed_s"],cpu_s=info["cpu_s"],
        peak_kib=info["peak_kib"],geometric_recheck_s=time.perf_counter()-t)
    assert "dc" not in packet
    g.save(target,packet)
    assert g.submitted_dc(root,folder,row,rec)[-1]=="cached"
    print(rec["board"],packet["strict_as_saved"],packet["status"],"geometry only")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("root","folder","episode"):
        parser.add_argument(arg,type=Path)
    hold(**vars(parser.parse_args()))
