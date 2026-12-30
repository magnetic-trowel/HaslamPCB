# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only supplemental proof for pad membership on physically installed copper."""
from collections import Counter
from pathlib import Path
import copy,re,sys
import cold8
import gates12 as g
from gates12 import n,r,l

def keep(layer,stack):
    return layer in stack or not re.fullmatch(r"In(?:[1-9]|[12][0-9]|30)\.Cu",layer)

def normalize(board):
    stack=board.stackup.copper
    assert stack[0]=="F.Cu" and stack[-1]=="B.Cu"
    clone=copy.copy(board);clone.footprints=[];changed=Counter()
    for fp in board.footprints:
        item=copy.copy(fp);item.pads=[]
        for pad in fp.pads:
            p=copy.copy(pad);p.layers=[s for s in pad.layers if keep(s,stack)]
            if sorted(p.layers)!=sorted(pad.layers):
                changed[fp.ref]+=1
            item.pads.append(p)
        clone.footprints.append(item)
    result=cold8.contract(clone)
    return dict(physical=l.digest(result["parts"]),raw=l.digest(cold8.contract(board)["parts"]),
                layer_order=stack,touched=sum(changed.values()),refs=len(changed))

def proof(row,rec,p,code):
    native=r.read_cached(p,code,rec["job"],"native")
    issues=set(native["issues"])
    affected={s for s in issues if s in ("submitted parts","before parts","refilled parts")}
    if not affected:return None
    saved_path,b,fills=r.native_sources(p,native)
    board=n.load(l.fixture(row["data"])["source"+l.PCB])
    witnesses={"source":normalize(board),"refilled":normalize(b),"submitted":normalize(n.load(row["file"]))}
    if row.get("before"):witnesses["before"]=normalize(n.load(row["before"]))
    assert l.bind(row)==rec
    ok=all(v["physical"]==witnesses["source"]["physical"] and v["layer_order"]==witnesses["source"]["layer_order"]for v in witnesses.values())
    assert not native["strict"]
    clean=native["submitted_clean"]and native["refill_clean"]and not native["changed_fill_mm2"]
    return dict(witnesses=witnesses,physical_match=ok,primary=False,issues=sorted(issues),only_gap=ok and clean and issues==affected)

def check(folder,plan,dest):
    pin=g.pin(plan)
    allrows=g.frozen(folder,folder/"audit.json")
    entries={};labels=[]
    for row,rec in allrows:
        job=rec["job"]
        if job not in entries:
            entries[job]=proof(row,rec,folder/job,pin["native"])
        if entries[job] is not None:
            labels.append({k:rec[k]for k in ("board","seed","arm","id","job","chosen")})
    items={k:v for k,v in entries.items()if v is not None}
    dest.mkdir(exist_ok=True,parents=True)
    g.save(dest/(folder.name+".json"),dict(code=l.sha(__file__),scope=l.sha(folder/"manifest.json"),
        records=items,labels=labels,primary_credit=False))
    print(folder.name,len(items),len(labels),Counter((v["physical_match"],v["only_gap"])for v in items.values()),flush=True)

if __name__=="__main__":
    for s in ["B.Cu","F.Cu","F.Mask","B.Mask","In1.Cu"]:
        assert keep(s,["F.Cu","In1.Cu","B.Cu"])
    assert not keep("In1.Cu",["F.Cu","B.Cu"]) and keep("In31.Cu",["F.Cu","B.Cu"])
    root=Path(sys.argv[1]);dest=Path(sys.argv[2])
    for name in sys.argv[3:]:
        check(root/name,root/("pencil/plan" if name=="drawings"else"plan"),dest)
