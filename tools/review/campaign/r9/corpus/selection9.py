# SPDX-License-Identifier: GPL-3.0-or-later
"""Check frozen trial selection and alternatives against independent evidence.

The run manifest is an allowlist. It alone defines the scored trial IDs, including
the model's selected retry and any separate automatic fallback. Never scan old
trial directories or select an arm by its measured result.
"""
from collections import Counter, defaultdict
import argparse
from hashlib import sha256
from pathlib import Path
import json

from replay9 import read, require, front, direction, screen_range
from rank9 import bind_integrity, grade, pair


def estimates(row):
    """Use only nominal signals with the same prescribed drive and victim."""
    cells = row["samples"]
    out = {}
    for key,method in (("probe_W","dc"),("layout_W","layout")):
        if key in cells:
            out[method] = screen_range(cells,key)
    for prefix,method in (("pulse_W","pulse"),("charge_W","charge"),
                          ("tracking_pF","tracking_charge")):
        candidates = [k for k in cells if k.startswith(prefix+"/")]
        if len(candidates)==1:
            out[method] = screen_range(cells,candidates[0])
    for key in cells:
        mode = {"coupled_pF":"fixed","coupled_tracking_pF":"tracking"}.get(key.split("/")[0])
        if mode:
            label = key.rsplit("/",1)[-1].replace("~1","/").replace("~0","~")
            out["clamped_A/"+mode+"/"+label] = screen_range(cells,key)
    return out


def expectation(left,right,cmp):
    """Count one comparison per board pair and quantity, not one per solver."""
    a,b = [(p.get("screen") or {}).get("ranges",{}) for p in (left,right)]
    if not cmp.get("eligible") or cmp["same_copper"]:
        return {}
    out = {}
    for key in sorted(a.keys() & b.keys()):
        prefixes = {"dc":"dc_W/","layout":"subtotal_W/",
                    "charge":"charge_W","tracking_charge":"tracking_cycle_W",
                    "pulse":("cell_pulse_W","terminal_pulse_W")}.get(key)
        labels = {row["envelope"] for q,row in cmp["axes"].items()
                  if (q.startswith(prefixes) if prefixes else q==key)}
        if not labels:
            continue
        estimate = direction(a[key],b[key])
        if len(labels)==1:
            oracle, = labels
        elif {"lower","higher"}<=labels:
            oracle = "method reversal"
        else:
            oracle = "unresolved"
        decisive = {"lower","higher"}
        status = ("inconclusive" if estimate not in decisive or oracle not in decisive else
                  "agree" if estimate==oracle else "reverse")
        out[key] = dict(screen=estimate,independent=oracle,status=status)
    return out


def family(row, layout):
    if row["id"] == "input":
        return "parent"
    if layout.parent.parent.name != "trials":
        return "retry" if row["arm"].startswith("retry") else "ordinary"
    root = layout.parents[2]
    evidence = read(root/"receipt.json")
    name = row["id"]
    require(layout.parent.name == name, "trial ID/path mismatch")
    require(name in evidence["proposals"], "no proposal provenance")
    return evidence["proposals"][name]


def receipt(row, path, inputs, pcb):
    """Check frozen start, project and submitted layout digests."""
    files = row["files"]
    require(files[".kicad_pcb"] == pcb, "manifest/verification board mismatch")
    require(all(k in (".kicad_pcb",".kicad_pro",".kicad_dru") for k in files),
            "unexpected layout artifact")
    disk = {s:sha256(path.with_suffix(s).read_bytes()).hexdigest()
            for s in (".kicad_pcb",".kicad_pro",".kicad_dru")
            if path.with_suffix(s).is_file()}
    require(files == disk, "submitted file or sidecar changed")
    if row["id"] == "input":
        require(files == inputs, "different input layout or rules")
    same = all(files.get(s)==inputs.get(s) for s in (".kicad_pro",".kicad_dru"))
    review = None
    if path.parent.parent.name == "trials":
        base = path.parents[2]
        contract = read(base/"receipt.json")
        require(contract["parent"] == inputs, "different proposal parent")
        trial = read(base/"trials/comparison.json")
        require(trial["records"][row["id"]]["board_sha256"] == pcb,
                "different comparison layout")
        require(row["automatic"] == (contract["chosen"] == row["id"]),
                "automatic selection differs from receipt")
        review = dict(screen_front=row["id"] in trial["frontier"],
                      screen_recommended=row["id"] == trial["recommended"],
                      ranges=estimates(trial["records"][row["id"]]),source=base.parent.name)
    return family(row,path), same, review


def compare_pool(pool, boards, geometric):
    """Separate default quality, retained trade-offs and clear missed alternatives."""
    automatic = [a for a,x in pool.items() if x["automatic"]]
    selected = [a for a,x in pool.items() if x["chosen"]]
    require(len(automatic)<=1 and len(selected)<=1, "multiple selections for same arm")
    valid = {k:x["code"] for k,x in pool.items() if x["state"]=="eligible"}
    alternative = front(valid,boards)
    result = dict(rows=pool,front=alternative,selected={},automatic={},
                  missing=[k for k,x in pool.items() if x["state"]!="eligible"])
    for which,options in (("selected",selected),("automatic",automatic)):
        if not options:
            continue
        k, = options
        row = pool[k]
        summary = result[which] = dict(arm=k,family=row["family"],state=row["state"],vs={})
        if k not in valid:
            continue
        for other,code in valid.items():
            if other==k:
                continue
            base = valid[k]
            physical = geometric.get(base)
            same = base==code or bool(physical and physical==geometric.get(code))
            cmp = pair(boards[base],boards[code])
            cmp.update(family=pool[other]["family"],same_copper=same)
            cmp["predictions"] = expectation(row,pool[other],cmp)
            summary["vs"][other] = cmp
    return result


def replay(audit, manifest, recheck, allow, arms):
    """Relabel a frozen portfolio only after exact board and sidecar equivalence.

    The comparison must still pass score(), which reads the actual files of
    both manifests. No copying of circuit measurements between layouts.
    """
    def key(row):
        label = row["arm"]
        family, = [a for a in arms if a==label or label.startswith(a+"-")]
        return row["board"],row["seed"],family,row["id"]

    def subset(rows):
        result = {}
        for row in rows:
            if f'{row["board"]}-{row["seed"]}' not in allow:
                continue
            if not any(a==row["arm"] or row["arm"].startswith(a+"-") for a in arms):
                continue
            identity = key(row)
            require(identity not in result,"duplicate trial ID")
            result[identity] = row
        return result

    old,new = subset(manifest),subset(recheck)
    require(old and old.keys()==new.keys(),"different recheck trial set")
    groups = {k:dict(arms={}) for k in allow}
    relabel,changed = {},[]
    for identity, prior in old.items():
        after = new[identity]
        board,seed,arm,trial = identity
        require(prior["files"] == after["files"],"recheck board or rules changed")
        require(prior["data"] == after["data"],"recheck evidence changed")
        if prior["chosen"]!=after["chosen"] or prior["automatic"]!=after["automatic"]:
            changed.append(dict(board=board,seed=seed,arm=arm,id=trial,
                                before={k:prior[k] for k in ("chosen","automatic")},
                                after={k:after[k] for k in ("chosen","automatic")}))
        relabel[board,seed,prior["arm"]] = after
    candidates = []
    for rec in audit["candidates"]:
        token = f'{rec["board"]}-{rec["seed"]}'
        if token not in allow:
            continue
        row = dict(rec)
        update = relabel.get((rec["board"],rec["seed"],rec["arm"]))
        if update:
            require(update["files"][".kicad_pcb"]==rec["pcb_sha256"],"incorrect recheck PCB")
            for entry in ("arm","chosen","automatic","id"):
                row[entry] = update[entry]
        require(row["arm"] not in groups[token]["arms"],"duplicate recheck labels")
        groups[token]["arms"][row["arm"]] = rec["code"]
        candidates.append(row)
    return dict(audit,groups=groups,candidates=candidates),changed


def score(audit,integrity,manifest,run,allow,arms):
    require(len(arms)==len(set(arms)), "duplicated arm")
    allow = set(allow)
    require(allow and allow <= set(audit["groups"]), "missing cases")
    audit = bind_integrity(audit,integrity)
    tests = integrity["boards"]
    geometry = {k:r["physical_digest"] for k,r in tests.items() if r.get("physical_digest")}
    inputs = read(run/"inputs.json")
    frozen = read(manifest)
    refs = {(r["board"],r["seed"],r["arm"]):r for r in audit["candidates"]}
    checked = set()
    by_token = defaultdict(lambda:defaultdict(dict))
    for row in frozen:
        token = f'{row["board"]}-{row["seed"]}'
        if token not in allow:
            continue
        label = row["arm"]
        matches = [k for k in arms if label==k or label.startswith(k+"-")]
        if not matches:
            continue
        base, = matches
        ident = row["board"],row["seed"],label
        require(ident not in checked,"duplicate manifest arm")
        checked.add(ident)
        require(ident in refs,"missing verification label")
        actual = refs[ident]
        require(row["chosen"]==actual["chosen"], "different chosen label")
        code = actual["code"]
        path = Path(row["file"]).resolve()
        require(path.is_relative_to(run.resolve()) and path.suffix==".kicad_pcb",
                "candidate outside authorized run")
        name, sidecars, screen = receipt(row,path,inputs[token]["files"],actual["pcb_sha256"])
        data = audit["boards"].get(code)
        verified = tests.get(code)
        if not data or not verified:
            status = "pending"
        elif not data["admissible"] or not verified.get("strict") or not sidecars:
            status = "diagnostic"
        else:
            require(verified["submitted_sha256"] == actual["pcb_sha256"],
                    "different physical audit board")
            status = "eligible"
        by_token[token][base][label] = dict(code=code,state=status,family=name,sidecars=sidecars,
            screen=screen,chosen=row["chosen"],automatic=row["automatic"],id=row["id"])
    expected = {z for z in refs if f"{z[0]}-{z[1]}" in allow and
                any(z[2]==k or z[2].startswith(k+"-") for k in arms)}
    require(expected == checked,"frozen selection and solver labels differ")
    require(allow==set(by_token), "missing authorized case")
    groups = {token:{arm:compare_pool(pool,audit["boards"],geometry)
                     for arm,pool in pools.items()} for token,pools in by_token.items()}
    return dict(schema="haslam.review.r9.choice/1",sha256=sha256(manifest.read_bytes()).hexdigest(),
                labels=len(checked),unique=len({refs[k]["code"] for k in checked}),
                state=dict(Counter(row["state"] for pools in by_token.values()
                                   for pool in pools.values() for row in pool.values())),
                groups=groups)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit",type=Path)
    p.add_argument("integrity",type=Path)
    p.add_argument("run",type=Path)
    p.add_argument("manifest",type=Path)
    p.add_argument("--allow",nargs="+",required=True,help="Authorized BOARD-SEED values")
    p.add_argument("--arms",nargs="+",default=["ordinary","retry","r8","r9"])
    p.add_argument("--recheck",type=Path,help="Reconsider the same trial set without new solves")
    p.add_argument("--out",type=Path,required=True)
    a = p.parse_args()
    audit,integrity = read(a.audit),read(a.integrity)
    summary = score(audit,integrity,a.manifest,a.run,a.allow,a.arms)
    if a.recheck:
        revised,changed = replay(audit,read(a.manifest),read(a.recheck),a.allow,a.arms)
        result = summary["recheck"] = score(revised,integrity,a.recheck,a.run,a.allow,a.arms)
        result["changed"] = changed
        if "r9" in a.arms:
            result["ranking"] = grade(bind_integrity(revised,integrity),"r9",
                [k for k in ("ordinary","retry","r8","human") if k in a.arms or k=="human"])
    a.out.write_text(json.dumps(summary,allow_nan=False,sort_keys=True,indent=2)+"\n")
    print(summary["labels"],"alias labels,",summary["unique"],"solver receipts",summary["state"])
