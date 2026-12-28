# SPDX-License-Identifier: GPL-3.0-or-later
"""Ship actual host choices and independent grades from a regrade8 directory.

Never infer the location of a board from its rank. Read the checked
receipt, verify the native board and the refilled control and include
the original *host* revision in the replayable portfolio.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from bundle8 import Bundle, checked, encoded
from driver8 import BOARD, files, plans
from export_panel8 import insert
from finish8 import check_stats
from fixtures8 import read, sha
from host_score8 import evidence, evaluate
from outcomes8 import load
from regrade8 import collect


INTRO = """# Haslam Review {version} • Saved layout trials

Use index.csv for the case list and physical files. Each cases/ folder
holds the first action card and, when feasible, a complete comparison.
Start with a verified local installation of the separate review wheel.
Run from this directory, for example

    haslam-review --portfolio cases/buck5-211/portfolio.json --next
    haslam-review --portfolio cases/buck5-211/portfolio.json --summary --limit 0
    haslam-review --portfolio cases/buck5-211/portfolio.json --refine --next

The command replays the saved, refilled options without KiCad or model
access. The selected layout was decided before an independent refill,
native rule, connectivity and field check. Compare signals in next.json
and the independent readings in measurements.json and assessment/.
Use trials.json to map the file labels to proposal types. A switch-held
trial reuses the first proposal's other edits and omits compact additions.
Switch-follow widens along the active path. Switch-bridge tries a direct
path inside the same proposed copper. A balanced alternative can differ
elsewhere too. Every comparison uses the original input as baseline.
All numbers are simulations. A lower sum of diagnostic DC probe losses
does not establish higher converter efficiency. In particular, compare
the compact alternative, any new facing area and the return paths. Check
the per-net and assembly warnings before choosing. Operating conditions
and material assumptions need confirmation.

The independent full backend used its frozen contact law, including
equipotential via lands. The lightweight reviewer models current spreading
through via lands, so the measurements can differ. Incomplete cases have
no electrical win. Human references recur across routing seeds. Use the
raw .kicad_pcb with the sibling settings and rules in the same folder.
The service, scripts, external 3D libraries and schematics are separate.
No examples are approved for manufacture. Original board licenses apply.

SHA256SUMS covers the portable files. Where necessary external CAD model
and plotting paths have been removed. portable-paths.json maps old and
new byte hashes. All electrical and geometry checks precede path cleanup.
"""


def status(key, label, result):
    return dict(key=key, label=label, status=result, path="")


def metric(data):
    s=data["sample"]
    return dict(loss_coarse_W=s["probe_W"][0], loss_fine_W=s["probe_W"][-1],
                drop_coarse_V=s["drop_V"][0], drop_fine_V=s["drop_V"][-1])


def include(b, key, label, src, cold, data):
    raw, drc=checked(cold)
    if raw!=data["raw"] or not data["sample"]:
        raise ValueError("different independent evidence")
    stamp=sha(src)
    name=insert(b,src,stamp)
    item=status(key,label,"checked")
    item.update(path=name,verified_sha256=stamp,portable_sha256=b.hashes[name],
                independent_sha256=raw["refilled_sha256"],opens=raw["opens"],
                errors=sum(raw["errors"].values()),
                warnings=sum(x["severity"]=="warning" for x in drc["violations"]),
                ignored=len(drc["ignored_checks"]),**metric(data))
    b.index.append(item)
    return item


def replay_card(replay, audit, folder, key):
    """Attach new guidance only after binding every original file and decision."""
    from release_replay8 import alternative, comparisons
    expected = audit["cases"][key]
    path = replay/key
    for directory,field,names in ((folder/"trials","source",{"result.json","portfolio.json","comparison.json"}),
                                  (path,"hashes",{"comparison.json","next.json"})):
        if expected[field]!={n:sha(directory/n) for n in names}:
            raise ValueError("different card inputs on "+key)
    before = read(folder/"trials/comparison.json")
    original = read(folder/"trials/result.json")["next"]
    after = read(path/"comparison.json")
    card = read(path/"next.json")
    result = comparisons(before,after,read(folder/"trials/portfolio.json"))
    def ordered(k,value):
        if k=="area_changes":
            return sorted(value,key=lambda r:(r["label"],r["net"]))
        return value
    for k,value in result.items():
        if ordered(k,value)!=ordered(k,expected[k]):
            raise ValueError(f"replay metadata mismatch on {key} {k}")
    if not (result["same_choice"] and original["recommended"]==card["recommended"]
            and card["recommended"]==after["recommended"]
            and expected["same_alternative"]==(alternative(original)==alternative(card))
            and len(after["frontier"])==card["frontier_count"]):
        raise ValueError("selection changed, requires a separate audit on "+key)
    return card


def measured(host,ind,key,job,record,proof):
    fresh=collect(host,key,job)
    if (fresh["receipt_sha256"]!=proof["receipt_sha256"] or
            any(record[k]!=fresh.get(k) for k in ("selected","alternative","status"))):
        raise ValueError("different host receipt on "+key)
    grades={}
    for k,match in record["rows"].items():
        path=host/key/"trials"/k/BOARD
        cold=ind/key/k
        if (files(path)!=fresh["rows"][k]["files"] or
                proof["rows"][k]["verification_sha256"]!=sha(cold/"stats.json")):
            raise ValueError("changed native board or evidence")
        data=evidence(key,k,match,host,ind)
        check_stats(data["raw"],key,path,cold,parent=Path("starts")/key/BOARD)
        grades[k]=(data,cold)
    return record,grades


def with_candidate(peer,host,ind,key,record,proof,log):
    from peer_score8 import panel
    if log["status"]=="blocked":
        if record["selected"] or log["rows"]:
            raise ValueError("inconsistent blocked record")
        return record,{}
    pool,_=panel(key,peer,host,ind,log,record,proof)
    return log["public"],{k:(data,Path("checks")/key/"ordinary" if k=="candidate" else ind/key/k)
                          for k,data in pool.items()}


def case(b,folder,key,job,record,grades,*,replay=None,audit=None):
    dest=f"cases/{key}/"
    b.add(dest+"first.json",encoded(read(folder/"next.json")))
    if not record["selected"]:
        b.index.append(status(key,"host",record["status"]))
        return
    decision=read(folder/"trials/result.json")
    kinds={k:dict(kind=v["kind"],status=v["status"]) for k,v in decision["rows"].items()}
    b.add(dest+"trials.json",encoded(kinds))
    old=read(folder/"trials/portfolio.json")
    if set(old["boards"])!=set(grades) or decision["selected"]!=record["selected"]:
        raise ValueError("different portfolio")
    readings={}
    boards={}
    reference=load(job["board"],"human")
    h=Path("checks")/job["board"]/"human"
    if reference and reference["sample"]:
        include(b,key,"human",h/BOARD,h,reference)
        readings["human"]=reference["sample"]
    else:
        b.index.append(status(key,"human","ineligible"))
    for k,(data,cold) in grades.items():
        path=folder/"trials"/k/BOARD
        if old["boards"][k]!=k+"/"+BOARD:
            raise ValueError("different portfolio file")
        if reference and data["raw"]["sources"]!=reference["raw"]["sources"]:
            raise ValueError("unmatched human conditions")
        item=include(b,key,k,path,cold,data)
        item.update(selected=k==record["selected"],alternative=k==record["alternative"])
        readings[k]=data["sample"]
        boards[k]="../../"+item["path"]
    b.add(dest+"measurements.json",encoded(readings))
    b.add(dest+"portfolio.json",encoded(dict(old,boards=boards)))
    if replay is not None:
        b.add(dest+"acquired-next.json",encoded(decision["next"]))
        card = replay_card(replay,audit,folder,key)
    else:
        card = decision["next"]
    b.add(dest+"next.json",encoded(card))
    b.add(dest+"loads.json",encoded(old["loads"]))
    b.add(dest+"checks.json",encoded(old["checks"]))
    return readings


def export(host,ind,out,replay=None,peer=None):
    jobs=plans()
    cert=read(ind/"matched.json")
    log=read(ind/"checks.json")
    if (set(jobs)!=set(log["records"]) or log["plan"]!=sha(host/"plan.json")
            or read(host/"plan.json")["starts_sha256"]!=sha(Path("starts.json"))):
        raise ValueError("mismatched plan")
    tmp=out.with_suffix(".tmp")
    analysis=out.with_suffix(".audit")
    if out.exists() or tmp.exists() or analysis.exists():
        raise ValueError("provide a fresh output name")
    origin=peer or host
    if peer is None:
        evaluate(host,ind,ind/"matched.json",analysis,ind/"checks.json")
    else:
        from peer_score8 import evaluate as joint
        joint(peer,host,ind,analysis,[])
        peer_results=read(peer/"peer-check.json")["records"]
    versions={read(origin/k/"request.json")["solver_version"] for k in jobs}
    if len(versions)!=1:
        raise ValueError("mixed solver versions")
    version=versions.pop()
    audit = None
    note = ""
    if replay is not None:
        from release_replay8 import summarize
        audit = read(replay/"report.json")
        if (set(audit["cases"])!={k for k,row in cert["records"].items() if row["selected"]}
                or audit["summary"]!=summarize(audit["cases"])):
            raise ValueError("replay does not cover every measured choice")
        note = f"""
The original host ran version {version}. Its display is in acquired-next.json.
The next.json beside it uses version {audit["version"]} on the same refilled
files. The index and assessment preserve the original choices. Review
replay.json for changes to metrics or displayed alternatives. Times include
process startup under concurrent workloads.
"""
        version=audit["version"]
    if peer is not None:
        note+="""
The candidate is the ordinary model edit on this same placement. The
comparison also includes the automatic edits. Only independently matched
copper is included. Failed or protected copies receive no performance
credit. See assessment/choices.csv for disposition and the differences
against automatic selection. Positive vs_auto values are savings.
"""
    with ZipFile(tmp,"x") as z:
        b=Bundle(z)
        for f in sorted(analysis.iterdir()):
            b.add("assessment/"+f.name,f.read_bytes())
        for key,job in jobs.items():
            args=cert["records"][key],log["records"][key]
            checked=(measured(host,ind,key,job,*args) if peer is None else
                     with_candidate(peer,host,ind,key,*args,peer_results[key]))
            case(b,origin/key,key,job,*checked,replay=replay,audit=audit)
        if audit is not None:
            b.add("replay.json",encoded(audit))
        b.finish(INTRO.format(version=version)+note)
    with ZipFile(tmp) as z:
        if (z.testzip() or set(z.namelist())!=set(b.hashes) or len(z.namelist())!=len(b.hashes)
                or any(sha256(z.read(k)).hexdigest()!=v for k,v in b.hashes.items())):
            raise ValueError("archive failed verification")
    tmp.replace(out)
    print(len(jobs),Counter(r["status"] for r in b.index),
          len({r["path"] for r in b.index if r["path"]}),"unique files",len(b.substitutions),"path edits")
    print(out.name,out.stat().st_size,sha(out))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("host","ind","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--replay",type=Path,help="release_replay8.py output for exactly these host files")
    p.add_argument("--peer",type=Path,help="add saved-candidate arm after exact independent native matching")
    export(**vars(p.parse_args()))
