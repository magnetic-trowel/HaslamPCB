# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit a paired legend_check.py run without using localized KiCad messages."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from statistics import median

from haslam.board import sexpr as sx
from haslam.review import stage
from legend_check import read, stamp, verify


def native_groups(directory,expected,source,skips):
    raw = stage._files(directory/"board.kicad_pcb")
    drc = directory/"drc.json"
    if stamp(raw[".kicad_pcb"])!=source or stamp(drc.read_bytes())!=expected["drc_sha256"]:
        raise ValueError("changed board or native report")
    by_id = {}
    for fp in sx.kids(sx.parse(raw[".kicad_pcb"].decode("utf-8")),"footprint"):
        for p in sx.kids(fp,"property"):
            field = sx.value(p,"uuid")
            if not field or len(p)<3:
                continue
            if field in by_id:
                raise ValueError("duplicate field UUID")
            if p[1]=="Reference":
                if sx.flag(fp,"locked") or sx.flag(p,"locked") or skips.get(p[2])=="locked":
                    by_id[field] = "locked"
                elif skips.get(p[2],"").startswith(("unsupported","ambiguous","unresolved")):
                    by_id[field] = "unsupported"
                else:
                    by_id[field] = "reference"
            elif p[1]=="Value":
                by_id[field] = "value"
    counts = Counter()
    for row in read(drc)["violations"]:
        if row["type"].startswith("silk_"):
            items = {by_id.get(x.get("uuid")) for x in row["items"]}
            category = next((c for c in ("reference","unsupported","locked","value") if c in items),"graphics")
            counts[category] += 1
    if sum(counts.values())!=sum(expected["silk"].values()):
        raise ValueError("native count mismatch")
    return raw,counts


def audit(root):
    rows = read(root/"summary.json")
    output = {}
    for row in rows:
        directory = root/row["id"]
        cohort = row["id"].split("-")[0]
        group = output.setdefault(cohort,dict(boards=0,moves=0,before=Counter(),after=Counter(),
                                              added=0,removed=0,opens=0,errors=0))
        report = read(directory/"report.json")
        first,before = native_groups(directory/"original",row["before"],row["parent_sha256"],report["skipped"])
        final,after = native_groups(directory/"trial",row["after"],row["board_sha256"],report["skipped"])
        verify(first,final,report)
        group["boards"] += 1
        group["moves"] += len(row["moved"])
        group["before"].update(before)
        group["after"].update(after)
        group["added"] += row["added"]
        group["removed"] += row["removed"]
        group["opens"] += row["after"]["opens"]
        group["errors"] += sum(row["after"]["errors"].values())
    return dict(sha256=stamp((root/"summary.json").read_bytes()),cohorts=output,
                median_seconds=median(row["seconds"] for row in rows))


if __name__=="__main__":
    parser = ArgumentParser()
    parser.add_argument("folder",type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.folder),indent=2,allow_nan=False))
