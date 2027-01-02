# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare revisions to the exact R16 advice. Only hybrid saw this advice."""
from argparse import ArgumentParser
import csv
from pathlib import Path
from run17 import read,sha,draft
from runadoption16 import summarize


def report(root):
    jobs=read(root/"common/inputs.json")
    draft.validate(root,jobs)
    for key in sorted(jobs):
        folder=root/"runs"/key
        initial=read(folder/"fit/decision.json")
        packet=read(root/"hybrid/jobs"/key/"previous.json")
        plan=read(folder/"fit/plan.json")
        advice=packet["alternate_placement"]
        alternative,=[p for p in plan["alternatives"] if p["id"]==advice["alternative"]]
        if (plan["exit_plan"]["advice"]!=advice or initial["id"]!=advice["relative_to"]
                or initial["place"]!=packet["requested"]):
            raise ValueError("different shown proposal or parent")
        examples=advice["example_poses"]
        if any(alternative["place"][ref]!=pose for ref,pose in examples.items()):
            raise ValueError("different examples")
        for slot in ("retry","hybrid","capacity2"):
            end=read(folder/slot/"decision.json")
            poses=read(folder/(slot+".json"))["requested"]
            if slot=="capacity2":
                if poses!=initial["place"]:
                    raise ValueError("different starting pose")
            else:
                job=root/slot/"jobs"/key
                if sha(job/"pose.json")!=read(job/"session.json")["pose"] or read(job/"pose.json")["requested"]!=poses:
                    raise ValueError("different author request")
            summary=summarize(initial["place"],poses,end["place"],examples)
            summary["example_count"]=summary.pop("shown")
            if slot=="capacity2":
                for field in summary:
                    if field=="model_changed" or field.startswith("author_"):
                        summary[field]=None
            yield dict(case=key,slot=slot,saw_advice=slot=="hybrid",
                       initial_id=initial["id"],offered_id=alternative["id"],
                       revised_id=end.get("id"),**summary)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    root=p.parse_args().root
    rows=list(report(root))
    with (root/"adoption.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
