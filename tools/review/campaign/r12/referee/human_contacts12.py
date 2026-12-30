# SPDX-License-Identifier: GPL-3.0-or-later
"""Repeat the supplementary via-contact sweep on the exact original saved copper."""
from pathlib import Path
import argparse
import resource
import time
import contact12 as c
from contact12 import d,g,l,i,plain


def check(root,folder,dest,board):
    plan=g.pin(folder)
    jobs={rec["job"]:(row,rec)for row,rec in g.frozen(root,root/"audit.json")
          if row["arm"]=="human" and rec["board"]==board}
    if len(jobs)!=1:
        raise ValueError("expected one shared original human artifact")
    job,(row,rec)=next(iter(jobs.items()))
    base=root/job/"submitted_dc.json"
    receipt=g.readpacket(base)
    assert receipt["case"]==rec["case"]and receipt["job"]==job
    assert receipt["program"]==l.sha(g.__file__)and receipt["dc_code"]==plan["dc"]
    if not receipt["strict_as_saved"] or not receipt.get("dc"):
        print(board,"no original reference support")
        return
    initial=receipt["dc"]
    h=c.extra(initial["pitches_mm"])
    stamp=dict(primary_credit=False,scope="human as saved",board=board,job=job,original=l.sha(base),
               added_mm=h,program=l.sha(__file__),contact_program=l.sha(c.__file__))
    dest.mkdir(exist_ok=True,parents=True)
    path=dest/(job+".json")
    if path.exists():
        cached=g.readpacket(path)
        assert all(cached[k]==v for k,v in stamp.items())
        assert cached["supplement"]==plain(c.merge(initial,cached["sweep"]))
        return
    start=time.perf_counter();cpu=time.process_time()
    _,(src,b,fills)=g.entry(root,plan,row,rec)
    assert l.sha(src)==plan["boards"][board]["human"][l.PCB]
    cfg=i.inputs(row["data"],b)
    gaps=c.diagnose(b,fills,cfg,initial)
    additional=plain(d.dc_study(b,fills,cfg,pitches=[h]))
    updated=c.merge(initial,additional)
    result=plain(dict(**stamp,diagnostic=gaps,sweep=additional,supplement=updated,
                cpu_s=time.process_time()-cpu,elapsed_s=time.perf_counter()-start,
                peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    g.save(path,result)
    print(board,initial["complete"],h,updated["complete"],round(result["elapsed_s"],1),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for k in ("root","folder","dest"):
        parser.add_argument(k,type=Path)
    parser.add_argument("board")
    check(**vars(parser.parse_args()))
