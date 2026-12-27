# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched evolutionary route slots. Retries consume the same slots as mutations."""
from pathlib import Path
import json, sys, time, shutil, resource
from haslam.stage import population as pop

class Exhausted(Exception):
    pass


def run(src,work,out,arm,name,seed):
    root=work/f"{arm}-{name}-{seed}"
    root.mkdir(exist_ok=False)
    for f in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json","switching.sqlite"):
        if (src/f).exists():
            shutil.copyfile(src/f,root/f)
    gen=src/"generation/member.json"
    key=json.loads(gen.read_text())["parent"] if gen.exists() else "n7"
    shutil.copytree(src/key,root/key)
    parent=json.loads((root/key/"fitness.json").read_text())
    original=pop.route
    times=[]
    def limited(*args,**kw):
        if len(times)>=2:
            raise Exhausted
        start=time.monotonic()
        from haslam import budget
        def cpu():
            return sum(r.ru_utime+r.ru_stime for r in map(resource.getrusage,(resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)))
        before=cpu()
        mark=budget.clock().report()["charged_s"]
        result=original(*args,**kw)
        log=root/result["tag"]/"log"
        if result.get("local"):
            span=dict(cpu=cpu()-before,child_cpu=0.)
            report=dict(ledger={"":span},charged_s=budget.clock().report()["charged_s"]-mark,local=True)
            log.write_text("[haslam.budget] "+json.dumps(report)+"\n")
        times.append(dict(tag=result["tag"],wall=time.monotonic()-start))
        pop.save(root/"slots.json",times)
        return result
    pop.route=limited
    start=time.monotonic()
    try:
        pop.evolve(root,2,seed+1,75,initial=[parent],trials=12)
    except Exhausted:
        pass
    finally:
        pop.route=original
    cpu=sum(r.ru_utime+r.ru_stime for r in map(resource.getrusage,(resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)))
    pop.save(out/(root.name+".run.json"),dict(arm=arm,board=name,seed=seed,slots=times,
             wall=time.monotonic()-start,cpu=cpu,parent=key))


if __name__=="__main__":
    src,work,out,arm,name,seed=sys.argv[1:]
    run(Path(src),Path(work),Path(out),arm,name,int(seed))
