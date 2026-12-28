# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only audit of explicitly selected native verifier artifacts."""
from collections import Counter,defaultdict
from hashlib import sha256
import argparse
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.review.dc import Snapshot
from haslam.stage import mechanics
from identity9 import contacts
from replay9 import digest,require,read


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def body(board):
    rows = {}
    for f in board.footprints:
        if not f.pads:
            continue
        lands = [(p.number,p.net,p.kind,p.shape,p.size,p.drill,round(p.lx,6),round(p.ly,6),
                  round(p.lrot%360,6),sorted(p.layers)) for p in f.pads]
        require(f.ref not in rows,"repeated reference")
        rows[f.ref] = digest([f.lib_id,f.value,f.side,sorted(digest(t) for t in lands)])
    return rows


def electrical_geometry(saved):
    """UUID-insensitive geometry digest including saved fills and footprints."""
    b = saved.board
    tracks = sorted(digest([t.net,t.width,t.layer,sorted([t.start,t.end]),t.mid]) for t in b.tracks)
    holes = sorted(digest([v.net,v.x,v.y,v.size,v.drill,v.layers]) for v in b.vias)
    poses = sorted((f.ref,f.x,f.y,f.rot%360,f.side) for f in b.footprints if f.pads)
    fills = sorted(digest([name,layer,g.normalize().wkb_hex]) for name,ls in saved.fills.items()
                   for layer,objects in ls.items() for g in objects)
    return digest([body(b),tracks,holes,poses,fills])


def physical(instance):
    return dict(stack=instance.stackup.to_dict(),height=instance.thickness,
                edge=sorted(g.normalize().wkb_hex for g in instance.outline))


def drc(path):
    data = read(path)
    return dict(opens=len(data["unconnected_items"]),
                excluded=dict(Counter(v["type"] for v in data["violations"]
                                      if v["severity"]=="error" and v.get("excluded"))),
                errors=dict(Counter(v["type"] for v in data["violations"]
                                    if v["severity"]=="error" and not v.get("excluded"))))


def verify(directory,row):
    ev = read(directory/"evidence.json")
    key = ev["key"]
    n = ev["native"]
    source = directory/"data"/row["board"]
    native = directory/"native"
    pcb = native/"board.kicad_pcb"
    require(sha(pcb)==n["refilled_sha256"],"refilled board changed")
    require(sha(native/"drc.json")==n["drc_sha256"],"native DRC report changed")
    require(n["input_sha256"]==row["pcb_sha256"],"wrong submitted layout")
    rules = key["fixture"]["files"]
    require(all(sha(source/name)==value for name,value in rules.items()),"source artifact changed")
    # The verifier normalizes both brief and original reference filenames to human.*.
    require("human.kicad_pcb" in rules,"reference board is missing")
    root = source/"human.kicad_pcb"
    fixed = set(read(source/"fixed.json"))
    orig = load(root)
    locked = {f.ref:f for f in orig.footprints if f.ref in fixed}
    saved = Snapshot(pcb)
    current = saved.board
    inspected = mechanics.inspect(current,locked)
    loaded = read(source/"loads.json")
    assertions = dict(
        exact_terminal_nets=contacts(orig)==contacts(current),
        package=body(orig)==body(current),
        stack_and_outline=physical(orig)==physical(current),
        rules=all(root.with_suffix(s).is_file()==pcb.with_suffix(s).is_file()
                  and (not root.with_suffix(s).is_file() or
                       sha(root.with_suffix(s))==sha(pcb.with_suffix(s))) for s in (".kicad_pro",".kicad_dru")),
        mechanical_anchors=fixed==set(locked) and not inspected["moved"],
        electrical_loads=loaded==ev["config"]["loads"])
    checks = {name:drc(native/(name+".json")) for name in ("submitted","refill","drc")}
    clean = all(not r["errors"] and not r["excluded"] and not r["opens"] for r in checks.values())
    status = all(assertions.values()) and clean and inspected["clear"]
    return dict(assertions=assertions,checks=checks,assembly=inspected["clear"],strict=status,
                physical_digest=electrical_geometry(saved),submitted_sha256=row["pcb_sha256"])


def audit(payload,cache,run,allow):
    limited = [r for r in payload["candidates"] if f'{r["board"]}-{r["seed"]}' in allow]
    require(set(allow)=={f'{r["board"]}-{r["seed"]}' for r in limited},"missing case")
    inputs = read(run/"inputs.json")
    tested = {}
    for row in limited:
        code = row["code"]
        if code in tested or code not in payload["boards"]:
            continue
        try:
            tested[code] = verify(cache/code,row)
        except (OSError,ValueError,TypeError,KeyError) as err:
            tested[code] = dict(unavailable=type(err).__name__+" "+str(err).split("/")[-1])
    results = {}
    for token in sorted(allow):
        group = payload["groups"][token]
        parent = inputs[token]["files"]
        summaries = {}
        for fp in sorted(run.glob(f"*/{token}/receipt.json")):
            job = read(fp)
            if "parent" in job:
                summaries[fp.parents[1].name] = dict(start_parity=job["parent"]==parent,
                                                   selection=job.get("chosen"))
        same = defaultdict(list)
        for k,code in group["arms"].items():
            if code in tested and "physical_digest" in tested[code]:
                same[tested[code]["physical_digest"]].append(k)
        results[token] = dict(receipts=summaries,
            same_copper=[sorted(names) for names in same.values() if len(names)>1])
    return dict(info=results,boards=tested)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("cache",type=Path)
    p.add_argument("run",type=Path)
    p.add_argument("--allow",nargs="+",required=True,help="Authorized BOARD-SEED values")
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    data = audit(read(args.audit),args.cache,args.run,args.allow)
    args.out.write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")
    print("checked",len(data["boards"]),"strict",sum(r.get("strict",False) for r in data["boards"].values()))
