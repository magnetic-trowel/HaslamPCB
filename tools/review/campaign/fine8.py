# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay paired native revisions one pitch finer in an isolated client.

Keep the original choices frozen. Check the common mesh, declared axes,
numerical direction and frontier retention. Repeated meshes or failed
checks cannot provide additional evidence. This measures sensitivity,
not the difference from an independent field solver.
"""
import argparse
from collections import Counter
import math
from pathlib import Path
from statistics import median

from decision8 import comparison
from fixtures8 import read,save,sha
from runtime8 import invoke


def describe(first,second):
    for key in ("baseline","prefer"):
        if first[key]!=second[key]:
            raise ValueError("different comparison")
    a,b=first["records"],second["records"]
    if a.keys()!=b.keys() or any(a[k]["board_sha256"]!=b[k]["board_sha256"] for k in a):
        raise ValueError("different copper")
    base=first["baseline"]
    blocked=set(first["unresolved"]) | set(second["unresolved"])
    if base in blocked:
        blocked=set(a)
    checks={}
    midpoints=0
    for k,r in a.items():
        x,y=r["samples"],b[k]["samples"]
        for m in x.keys() & y.keys():
            if len(x[m])!=len(y[m]) or not math.isclose(x[m][-1],y[m][0],rel_tol=2e-10,abs_tol=1e-18):
                raise ValueError(f"changed common sample on {k} / {m}")
            midpoints+=1
        if k==base or k in blocked:
            continue
        before=comparison(a[base]["samples"],x)
        after=comparison(b[base]["samples"],y)
        checks[k]={m:dict(before=before[m],after=after[m],old=x[m][-1],new=y[m][-1],
                          base_old=a[base]["samples"][m][-1],base_new=b[base]["samples"][m][-1])
                   for m in sorted(before.keys() & after.keys())}
    complete=not blocked and all(r["samples"].keys()==b[k]["samples"].keys() for k,r in a.items())
    return dict(layouts=len(a),old=first["recommended"],new=second["recommended"],matched=complete,
                old_front=first["frontier"],new_front=second["frontier"],
                blocked=sorted(blocked),overlap_samples=midpoints,checks=checks,
                issues=second["unresolved"],missing=second["missing"])


def summary(rows):
    complete={k:r for k,r in rows.items() if r["matched"]}
    def matrix(name):
        changes=[m[name] for r in rows.values() for m in r["checks"].values() if name in m]
        shift=[100*abs(item["new"]/item["old"]-1) for item in changes if item["old"]]
        return dict(n=len(changes),counts=dict(Counter(q["before"]+" to "+q["after"] for q in changes)),
                    abs_shift_pct_median=median(shift) if shift else None,
                    abs_shift_pct_max=max(shift,default=None))
    return dict(starts=len(rows),checked_layouts=sum(r["layouts"] for r in rows.values()),
                complete=len(complete),overlap_samples=sum(r["overlap_samples"] for r in rows.values()),
                changed_choice=[k for k,r in complete.items() if r["old"]!=r["new"]],
                fine_front=sum(len(r["new_front"]) for r in complete.values()),
                retained=sum(len(set(r["new_front"]) & set(r["old_front"])) for r in complete.values()),
                newly_retained={k:sorted(set(r["new_front"])-set(r["old_front"])) for k,r in complete.items()
                                if not set(r["new_front"])<=set(r["old_front"])},
                blocked={k:r["blocked"] for k,r in rows.items() if r["blocked"]},
                loss=matrix("probe_W"),drop=matrix("max_drop_V"),
                median_s=median(r["time"]["wall_s"] for r in rows.values()) if rows else None,
                peak_KiB=max((r["time"]["max_rss_KiB"] for r in rows.values()),default=None))


def replay(python,path,out):
    spec=read(path)
    file=path.with_name("comparison.json")
    before=read(file)
    parent=path.parent
    files={k:(parent/v).resolve() for k,v in spec["boards"].items()}
    if (set(files)!=set(before["records"]) or any(
            sha(v)!=before["records"][k]["board_sha256"] for k,v in files.items())):
        raise ValueError(f"stale comparison in {parent}")
    pitch=spec["pitch_mm"]/2
    out.mkdir(parents=True)
    manifest=out/"portfolio.json"
    save(manifest,dict(spec,boards={k:str(v) for k,v in files.items()},pitch_mm=pitch))
    timing,fine=invoke(python,out,"fine","--portfolio",manifest)
    if not fine or bool(timing["exit"])!=bool(fine["unresolved"]):
        raise ValueError("incomplete fine run")
    if any(sha(v)!=before["records"][k]["board_sha256"] for k,v in files.items()):
        raise ValueError("changed board during replay")
    return dict(describe(before,fine),source=sha(path),coarse=sha(file),fine=sha(out/"fine.json"),
                pitch_mm=pitch,time=timing)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("python",type=Path)
    p.add_argument("root",type=Path,help="native host run")
    p.add_argument("out",type=Path)
    p.add_argument("--keys",nargs="+")
    args=p.parse_args()
    if not args.python.is_absolute():
        raise ValueError("use an absolute installed client Python")
    rows={}
    missing=[]
    for trial in sorted(args.root.glob("*/trials/result.json")):
        key=trial.parents[1].name
        if args.keys and key not in args.keys:
            continue
        manifest=trial.with_name("portfolio.json")
        if not manifest.is_file():
            if read(trial).get("selected"):
                raise ValueError("expected a saved comparison")
            missing.append(key)
            continue
        row=rows[key]=replay(args.python,manifest,args.out/key)
        print(key,row["matched"],row["old"],row["new"],row["blocked"],flush=True)
    if not rows or args.keys and (set(rows)|set(missing))!=set(args.keys):
        raise ValueError("missing trials")
    totals=summary(rows)
    print(totals,flush=True)
    save(args.out/"summary.json",dict(rows=rows,unavailable=missing,summary=totals))


if __name__=="__main__":
    main()
