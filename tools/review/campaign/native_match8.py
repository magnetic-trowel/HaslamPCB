# SPDX-License-Identifier: GPL-3.0-or-later
"""Match literal CLI refills to cold checker outputs, before scoring.

Run with KiCad Python in the campaign directory. Use the isolated backend
to grade actual files in the recheck directory if any CLI geometry changed.
This does not import or invoke the reviewer.
"""
import argparse
from collections import Counter
from pathlib import Path

from driver8 import BOARD,compare_geometry,files,geometry,plans,summarize
from fixtures8 import read,save,sha


def same_rules(item,board,inputs):
    """Pin the exact original rules and compare native project settings.

    The independent KiCad writer creates a new project. It drops the
    top-level schematic sheet list. No design rule, exclusion, variable,
    net class, layer setting or custom rule file can differ.
    """
    def sidecars(stamp):
        return {k:v for k,v in stamp.items() if k!=".kicad_pcb"}
    before,after=sidecars(files(item)),sidecars(files(board))
    if before!=sidecars(inputs) or before.keys()!=after.keys():
        return False
    for ext,value in before.items():
        if after[ext]==value:
            continue
        if ext!=".kicad_pro":
            return False
        a,b=(read(p.with_suffix(ext)) for p in (item,board))
        for each in (a,b):
            each.get("schematic",{}).pop("top_level_sheets",None)
        if a!=b:
            return False
    return True


def run(host,rechecks,out):
    audit=read(host/"audit.json")
    cases=plans()
    if set(cases)!=set(audit["records"]) or audit["pending"]:
        raise ValueError("incomplete driver evidence")
    summaries={}
    failures=[]
    for key,plan in cases.items():
        root=host/key
        record=audit["records"][key]
        fresh=summarize(key,plan,root)
        if (fresh["receipt_sha256"]!=record["receipt_sha256"] or not record["matching_ids"]
                or fresh["selected"]!=record["selected"]
                or fresh.get("alternative")!=record.get("alternative")):
            raise ValueError("changed receipts or selections")
        rows={}
        for layout,entry in fresh["rows"].items():
            if entry["status"]!="checked":
                continue
            chosen=record["rows"][layout]["branch"]
            if not chosen:
                raise ValueError("unissued layout")
            item=root/"trials"/layout/BOARD
            live=geometry(item)
            matches=[]
            for source,dirpath in (("direct",Path("checks")/key/chosen),
                                   ("separate",rechecks/key/layout)):
                if not (dirpath/"stats.json").is_file():
                    continue
                stats=read(dirpath/"stats.json")
                board=dirpath/BOARD
                expected={**stats["project_sha256"],".kicad_pcb":stats["refilled_sha256"]}
                if files(board)!=expected:
                    raise ValueError("changed verification geometry")
                if source=="separate" and (stats["input_files"]!=files(item)
                        or stats["parent_files"]!=files(Path("starts")/key/BOARD)):
                    raise ValueError("unbound separate verification")
                rules=same_rules(item,board,stats["input_files"])
                comparison=compare_geometry(live,geometry(board))
                matches.append(dict(source=source,checked_sha256=stats["refilled_sha256"],same_rules=rules,
                                    **{k:v["differences"] for k,v in comparison.items()}))
            hits=[m for m in matches if m["same_rules"] and m["solids"]==0 and m["edges"]==0]
            if not hits:
                failures.append(key+"/"+layout)
            rows[layout]=dict(branch=chosen,original_sha256=sha(item),matches=matches,
                              used=hits[-1] if hits else None)
        summaries[key]=dict(selected=record["selected"],alternative=record.get("alternative"),
                            status=record["status"],rows=rows)
    info=dict(audit=sha(host/"audit.json"),records=summaries,failures=failures)
    save(out,info)
    print(Counter((r["used"] or {}).get("source") for v in summaries.values() for r in v["rows"].values()))
    if failures:
        raise ValueError(f"requires new independent verification {failures}")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("host","rechecks","out"):
        p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
