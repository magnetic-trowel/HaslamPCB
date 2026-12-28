# SPDX-License-Identifier: GPL-3.0-or-later
"""Can an isolated recipient reproduce the public choices from the portable panel?

Use the *extracted*, trusted export_panel8.py archive. Verify it with
sha256sum -c SHA256SUMS first. Run on a fresh output path. Check both the
complete result and the card with the installed command, never via imports
from a reviewer in the working tree.
"""
import argparse
from collections import Counter
from pathlib import Path
from statistics import median

from decision8 import check_view,comparison
from fixtures8 import read,save,sha
from runtime8 import invoke


def inputs(bundle, manifest, original, changes):
    new,old=read(manifest),read(original/"portfolio.json")
    paths,prior=new.pop("boards"),old.pop("boards")
    if new!=old or paths.keys()!=prior.keys():
        raise ValueError("changed checks, settings or board list")
    expected=read(original/"decision.json")
    if set(paths)!=set(expected["records"]):
        raise ValueError("incomplete comparison")
    stamps={}
    for label,p in paths.items():
        src=(manifest.parent/p).resolve()
        rel=src.relative_to(bundle).as_posix()
        before=expected["records"][label]["board_sha256"]
        after=stamps[label]=sha(src)
        if (rel!=f"boards/{before}/board.kicad_pcb"
                or sha(original/prior[label])!=before
                or before!=after and changes.get(rel)!=dict(portable=after,verified=before)):
            raise ValueError("unrecognized portable board "+label)
        for suffix in (".kicad_pro",".kicad_dru"):
            a,b=(f.with_suffix(suffix) for f in (original/prior[label],src))
            if a.exists()!=b.exists() or a.exists() and sha(a)!=sha(b):
                raise ValueError("different project sidecar")
    return expected,stamps


def compare(old,new,stamps):
    if any(old[f]!=new[f] for f in ("baseline","prefer")) or old["records"].keys()!=new["records"].keys():
        raise ValueError("different comparison")
    prior=old["records"][old["baseline"]]["samples"]
    fresh=new["records"][new["baseline"]]["samples"]
    result=dict(layouts=len(stamps),samples=0,identical=0,directions=0,changes=[],
                added_axes=0,max_abs_by_kind={},newly_retained=sorted(set(new["frontier"])-set(old["frontier"])),
                lost=sorted(set(old["frontier"])-set(new["frontier"])),blocked=sorted(new["unresolved"]),
                selections=[old["recommended"],new["recommended"]])
    for label,record in new["records"].items():
        if record["board_sha256"]!=stamps[label]:
            raise ValueError("report does not match the exported board")
        a,b=old["records"][label]["samples"],record["samples"]
        if not a.keys()<=b.keys():
            raise ValueError("a measured axis vanished")
        for axis,samples in a.items():
            kind=axis.split("/")[0]
            drift=result["max_abs_by_kind"]
            for x,y in zip(samples,b[axis],strict=True):
                result["samples"]+=1
                result["identical"]+=int(x==y)
                drift[kind]=max(drift.get(kind,0),abs(x-y))
        if label!=old["baseline"]:
            x,y=comparison(prior,a),comparison(fresh,b)
            result["directions"]+=len(x)
            result["added_axes"]+=len(y.keys()-x.keys())
            result["changes"].extend([label,m,d,y[m]] for m,d in x.items() if y[m]!=d)
    return result


def run(python,bundle,finish,out):
    bundle=bundle.resolve()
    changes=read(bundle/"portable-paths.json")
    contrast=read(finish/"contrast.json")["rows"]
    files={p.parent.relative_to(bundle/"cases").as_posix():p for p in (bundle/"cases").glob("*/*/portfolio.json")}
    required={k.removesuffix("-ordinary")+"/"+arm for k,rows in contrast.items() for arm in rows}
    if files.keys()!=required or not files:
        raise ValueError("incomplete panel")
    results={}
    for key,manifest in sorted(files.items()):
        case,arm=key.split("/")
        original=finish/"posthoc"/(case+"-ordinary")/arm
        old,stamps=inputs(bundle,manifest,original,changes)
        folder=out/key
        folder.mkdir(parents=True)
        timing,r=invoke(python,folder,"new","--portfolio",manifest)
        if not r or timing["exit"]!=int(bool(r["unresolved"])):
            raise ValueError("invalid portfolio run "+key)
        cost,card=invoke(python,folder,"next","--report",folder/"new.json","--next")
        if not card or cost["exit"]!=timing["exit"]:
            raise ValueError("missing or invalid decision "+key)
        check_view(r,card)
        row=compare(old,r,stamps)
        before=contrast[case+"-ordinary"][arm].get("alternative") or {}
        after=card.get("alternative",{})
        row.update(alternatives=[before.get("choice"),after.get("choice")],sha256=sha(folder/"new.json"),
                   withheld=card.get("withheld"),timing=timing,card=cost,
                   faces={k:card[k]["check_facing"] for k in ("primary","alternative")
                          if k in card and card[k].get("check_facing")})
        results[key]=row
        print(key,row["selections"],row["alternatives"],len(row["changes"]),row["lost"],flush=True)
    rows=list(results.values())
    totals=Counter()
    for row in rows:
        for m in ("layouts","identical","samples","directions","added_axes","changes","lost","newly_retained","blocked"):
            totals[m]+=row[m] if isinstance(row[m],int) else len(row[m])
    summary=dict(totals,n=len(rows),same_primary=sum(len(set(r["selections"]))==1 for r in rows),
                 same_alternate=sum(len(set(r["alternatives"]))==1 for r in rows),
                 withheld=sum(bool(r["withheld"]) for r in rows),
                 with_facing_concerns=sum(bool(r["faces"]) for r in rows),
                 median_s=median(r["timing"]["wall_s"] for r in rows),
                 median_card_s=median(r["card"]["wall_s"] for r in rows),
                 median_card_B=median(r["card"]["output_B"] for r in rows),
                 peak_KiB=max(r["timing"]["max_rss_KiB"] for r in rows))
    save(out/"summary.json",dict(summary=summary,cases=results,source=sha(bundle/"SHA256SUMS")))
    print(summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("python","bundle","finish","out"):
        p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
