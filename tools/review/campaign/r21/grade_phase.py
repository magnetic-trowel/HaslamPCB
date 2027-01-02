# SPDX-License-Identifier: GPL-3.0-or-later
"""Human Video grid topology diagnostic. Does not alter support or score fields."""
import itertools
from pathlib import Path
import csv
import gates12 as g
import lock10 as l
import grade21

def canonical(data):
    import re,json
    # Via array indices vary with hash iteration order. Preserve net, multiplicity, pads and all exact piece indices.
    data=json.loads(re.sub(r'"via#\d+"','"via#"',json.dumps(data)))
    return {k:sorted(v,key=lambda item:l.digest(item)) if isinstance(v,list) else v for k,v in data.items()}


def evaluate(root,study,board):
    plan=g.pin(root/"plan")
    assert l.digest(plan)==grade21.HEADER
    support=g.readpacket(study/"support"/(board+".json"))
    config=support["config"]
    assert support["fieldplan"]==l.digest(plan)
    window=config["window_mm"]
    for row,rec in g.frozen(study,study/"audit.json"):
        if row["board"]==board and row["arm"]=="human":
            _,saved=g.entry(study,plan,row,rec)
            _,b,fills=saved
            assert not any(x["open_groups"] for x in g.n.graph(b,fills).values())
            g.normal(b,config)
            g.i.inputs(row["data"],b)
            break
    else: raise ValueError(board)
    for pitch in sorted(config["support_mm"])[:3]:
        witness=next(t for t in support["trace"] if t["pitch"]==pitch)
        for i,j in itertools.product(range(4),repeat=2):
            shifted=[v+pitch*(i,j)[k%2]/4 for k,v in enumerate(window)]
            mesh,bad=g.mesh(*saved,shifted,pitch)
            if not (i or j) and l.digest(canonical(bad))!=l.digest(canonical(witness["withheld"][rec["job"]])):
                raise ValueError((bad,witness["withheld"][rec["job"]]))
            del mesh
            yield dict(board=board,job=rec["job"],pcb=row["files"][l.PCB],pitch=pitch,
                       phase_x=i/4,phase_y=j/4,accepted=not bad,
                       unresolved=len(bad.get("unresolved",[])),joins=len(bad.get("joins",[])),
                       splits=len(bad.get("splits",[])),lumped=bad.get("lumped_links",0),
                       diagnostic_sha256=l.digest(canonical(bad)))

if __name__=="__main__":
    root=Path.cwd()
    with open("phase-video.csv","x",newline="") as f:
        for i,row in enumerate(evaluate(root,root/"human","video")):
            if not i:
                w=csv.DictWriter(f,fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
            f.flush()
