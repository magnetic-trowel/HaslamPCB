# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate matched sensitivity, no writing in the original referee tree."""
from collections import defaultdict
from pathlib import Path
import csv, math
from human_fv import G, check, active, g, lock, plain, dc10
import mid, rate12, warm12, balance12, compare14
from compare14 import PRIMARY, direction, required_models

PORTS={"dc_W","max_drop_V","sense_V"}
SEEDS=(12721,38867,58309)

def common_pitches(board, supports):
    """First available common supports using declared order only."""
    order=(.175,.1875) if board=="rails" else (.3,.2,.15)
    common=[x for x in order if all(x in v for v in supports)]
    return tuple(common[:2]) if len(common)>=2 else ()

def vote(a,b,need):
    if not need<=set(a) or set(a)!=set(b):
        return "missing"
    for side in (a,b):
        for v in side.values():
            if v[3]<2 or not all(map(math.isfinite,v)) or not v[0]<=v[1]<=v[2]:
                raise ValueError("invalid interval")
    return direction(a,b)

def ownership(board,seed,arm,record):
    root=G.parent/"runner/runs"/f"{board}-{seed}"
    receipt=lock.read(root/arm/"result.json")
    if not record:
        assert not receipt.get("sha256")
        return "",receipt["status"]+" "+(receipt.get("failed_stage") or "")
    owner=receipt.get("shared_arm",arm)
    sha=record["file_sha"]
    assert receipt["sha256"]==sha==lock.sha(root/arm/"board.kicad_pcb")
    assert owner in sum(PRIMARY.values(),())
    assert lock.read(root/owner/"result.json")["sha256"]==sha==lock.sha(root/owner/"board.kicad_pcb")
    return owner," | ".join(record["issues"])

def fv_notes(board,r,kind,doc):
    d=doc["dc"]
    errors=[d.get("error","")]
    for key in ("rails","overlay_rails"):
        for net,rail in d.get(key,{}).items():
            errors.append(rail.get("error",""))
            for x in rail["samples"]:
                if x.get("error"):
                    errors.append(f"{key} {net} {x['contact']} {x['pitch_mm']} {x['phase']} {x['error']}")
    why=" | ".join(filter(None,errors))
    return dict(board=board,job=r["job"],arm=r["arm"],seed=r["seed"],
        file_sha=r["file_sha"],owner=r["owner"],kind=kind,
        grid_mm=" ".join(map(str,d["pitches_mm"])),complete=d["complete"],reason=why,
        cpu_s=doc.get("cpu_s"),elapsed_s=d.get("seconds"),peak_kib=doc.get("peak_kib"))

def load(board,plan,supplement,attempts):
    root=G/("both-"+board)
    rows=g.frozen(root,root/"audit.json")
    scope=g.readpacket(root/"support"/(board+".json"))
    assert scope["lock"]==lock.digest([rec for _,rec in rows])
    assert scope["program"]==lock.sha(g.__file__) and scope["fieldplan"]==lock.digest(plan)
    sealed=g.readpacket(root/"judgments.json")
    assert sealed["fieldplan"]==scope["fieldplan"] and sealed["manifest"]==lock.read(root/"manifest.json")["manifest_sha256"]
    assert sealed["file"]==lock.sha(rate12.__file__) and sealed["program"]==lock.sha(rate12.p.__file__)
    byid={(r["seed"],r["arm"]):r for r in sealed["records"]}
    assert len(byid)==len(rows)==len(sealed["records"])
    pool={}
    for (seed,arm),r in byid.items():
        r["owner"]="human" if arm=="human" else ownership(board,seed,arm,r)[0]
        assert r["file_sha"]==lock.sha(root/r["job"]/"native/candidate.kicad_pcb")
    for row,rec in rows:
        job=rec["job"]
        r=byid[rec["seed"],rec["arm"]]
        assert r["job"]==job and r["board"]==board and r["case"]==rec["case"]
        if job in pool:
            aliases=[x for x in byid.values() if x["job"]==job]
            assert all(x["strict"] and x["file_sha"]==r["file_sha"] and
                       (r["arm"]=="human")== (x["arm"]=="human") for x in aliases)
            continue
        native,saved=g.entry(root,plan,row,rec)
        assert r["strict"]==native["strict"]
        if not r["strict"]:
            continue
        assert saved and not r["changed_fill"]
        human=r["arm"]=="human"
        h=root/job
        if human:
            original=g.readpacket(h/"submitted_dc.json")
            assert original["job"]==job and original["dc_code"]==plan["dc"] and original["strict_as_saved"]
            dc=original["dc"]
        else:
            dc=rate12.r.read_cached(h,plan["dc"],job,"dc")
        assert dc["pitches_mm"]==r["fv_mm"] and bool(dc["complete"])==r["fv_complete"]
        attempts.append(fv_notes(board,r,"registered",dict(dc=dc)))
        if board=="rails":
            if human:
                near=g.readpacket(G/"human"/job/"fv-near.json")
                assert near["binding"]["job"]==job and near["binding"]["fieldplan"]==mid.PLAN
                attempts.append(fv_notes(board,r,"near",near))
            attempts.append(fv_notes(board,r,"active",active(job,human)))
            fresh=mid.active(job,human)
            attempts.append(fv_notes(board,r,"intermediate",fresh))
            dc=fresh["dc"]
        code,cf,src,asks=rate12.p.pages(root,G/"plan",row,rec)
        probes={}
        for pitch in asks:
            f=h/f"probe-{pitch}.json"
            probe=g.readpacket(f)
            assert probe["binding"]==code and probe["mesh_sha256"]==r["fields"][str(pitch)]["mesh"]
            probes[pitch]=(probe,f,root/"heat"/job/f.name)
        if board=="register" and human and supplement:
            assert .15 in scope["selected"]["paired"]
            out=G/"human-register-015"
            f=out/"single.json"
            v=g.readpacket(f)
            assert lock.sha(f)=="0e20626dc8109d5907f4aeabeae0ba6b2ee2745b74453146054d7e6c8dbc0f13"
            assert all(v["binding"][k]==code[k] for k in ("job","fieldplan","gates","board"))
            assert not v["primary_credit"]
            probes[.15]=(v,f,out/"heat.json")
        for pitch,(p,_,_) in probes.items():
            assert any(q["pitch"]==pitch and job in q["passed"] for q in scope["trace"])
            assert p["pitch_mm"]==pitch and p["window_mm"]==cf["window_mm"]
            assert lock.digest(p["stackup"])==cf["stackup_sha256"]
        pool[job]=(native,probes,src,dc)
    return byid,pool

def secondary(items,job):
    results=[]
    for probe,f,h in items:
        if not h.exists():
            return {}
        warm=g.readpacket(h)
        assert warm["primary"]==lock.sha(f) and warm["grid"]==probe["mesh_sha256"]
        assert warm["job"]==job and warm["pitch_mm"]==probe["pitch_mm"]
        if h.name=="heat.json":
            assert lock.sha(h)=="95ffff1d4b39f2592cf074b934e6cf9aa9677616411992d033a5beaadc15a068"
            assert not warm["primary_credit"]
        else:
            assert warm["binding"]==warm12.code()
        if warm["status"]!="solved":
            return {}
        results.append(warm)
    interval=balance12.interval(results)
    return {"thermal_area_rise_K":{"cut":dict(interval,count=4)}}

def measure(job,data,pitches):
    native,probes,src,dc=data
    if not pitches:
        return dict(axes=rate12.bare_fv(dc),electric={})
    items=[probes[p] for p in pitches]
    points=[x[0] for x in items]
    assert points[0]["inputs"]==points[1]["inputs"]
    report=rate12.recalc(native,dc,points,True,src)
    report["axes"].update(secondary(items,job))
    return report

def emit(path,rows):
    with open(path,"w",newline="") as f:
        out=csv.DictWriter(f,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)

def interval(u):
    return [u[k] for k in ("low","median","high","count")]

def bound(samples):
    """Retrospective coordinatewise minimum. Require identical method sets."""
    if not samples or any(s.keys()!=samples[0].keys() for s in samples):
        return {}
    result={}
    for name in samples[0]:
        rows=[interval(s[name]) for s in samples]
        if len({r[-1] for r in rows})!=1:
            return {}
        result[name]=[min(col) for col in zip(*rows)]
    return result

def run(boards,supplement):
    plan=check()
    slots,methods,votes,attempts=[],[],[],[]
    for board in boards:
        records,pool=load(board,plan,supplement,attempts)
        fields=sorted(compare14.planned(board))
        if board=="register":
            fields.append(("axes","thermal_area_rise_K"))
        for seed in SEEDS:
            human=records[seed,"human"]
            assert human["strict"]
            for tool,arms in PRIMARY.items():
                selected=[]
                for arm in arms:
                    x=records.get((seed,arm))
                    pair=()
                    if x and x["strict"]:
                        selected.append(x)
                        pair=common_pitches(board,[pool[y["job"]][1] for y in (human,x)])
                    owner,hold=ownership(board,seed,arm,x)
                    slots.append(dict(board=board,seed=seed,tool=tool,arm=arm,
                        file_sha=x["file_sha"] if x else "",owner=owner,hold=hold.strip(),
                        human_sha=human["file_sha"],fv_mm=" ".join(map(str,pool[x["job"]][3]["pitches_mm"])) if x and x["strict"] else "",
                        status="unsubmitted" if not x else ("strict" if x["strict"] else "native hold"),
                        strict=bool(x and x["strict"]),job=x["job"] if x else "",
                        human_job=human["job"],peec_mm=" ".join(map(str,pair)),
                        registered_evidence=bool(x and x.get("measurements",{}).get("paired",{}).get("complete")),
                        human_registered=bool(human["measurements"]["paired"]["complete"])))
                for group in [[x] for x in selected]+[selected]:
                    portfolio=group is selected
                    label="portfolio" if portfolio else group[0]["arm"]
                    parties=[human]+group
                    pair=common_pitches(board,[pool[x["job"]][1] for x in parties]) if group else ()
                    grids={tuple(pool[x["job"]][3]["pitches_mm"]) for x in parties}
                    if len(grids)!=1:
                        raise ValueError("mismatched volume support")
                    fv=next(iter(grids))
                    reports=[measure(x["job"],pool[x["job"]],pair) for x in parties]
                    for section,key in fields:
                        samples=[r[section].get(key,{}) for r in reports]
                        a,b=bound(samples[1:]),bound(samples[:1])
                        need=required_models(section,key) if key!="thermal_area_rise_K" else {"cut"}
                        needfv=key.partition("/")[0] in PORTS
                        how="paired" if pair else "missing"
                        if not group:
                            how="no strict author"
                        elif not pair and needfv:
                            need=need-{"peec"}
                            how="FV only"
                        decision=vote(a,b,need) if how in ("paired","FV only") else "missing"
                        status=dict(board=board,seed=seed,tool=tool,arm=label,
                                    members=" ".join(x["arm"] for x in group),
                                    file_sha=" ".join(x["file_sha"] for x in group),
                                    owner=" ".join(x["owner"] for x in group),human_sha=human["file_sha"],
                                    peec_mm=" ".join(map(str,pair)),fv_mm=" ".join(map(str,fv)) if needfv and group else "",
                                    axis=key,support=how,decision=decision)
                        votes.append(status)
                        for name in sorted(a.keys()&b.keys()):
                            av,bv=a[name],b[name]
                            methods.append(dict(**status,model=name,
                                method_vote=vote({name:av},{name:bv},{name}),
                                author_low=av[0],author_mid=av[1],author_high=av[2],
                                human_low=bv[0],human_mid=bv[1],human_high=bv[2],count=av[3]))
    emit("slots.csv",slots)
    emit("sweeps.csv",attempts)
    emit("decisions.csv",votes)
    emit("values.csv",methods)

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--board",choices=("register","rails"),action="append")
    parser.add_argument("--supplement",action="store_true")
    args=parser.parse_args()
    run(args.board or ("register","rails"),args.supplement)
