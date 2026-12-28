# SPDX-License-Identifier: GPL-3.0-or-later
"""Aggregate the registered choices separately from diagnostic replays."""
from collections import Counter
import argparse
from pathlib import Path
from statistics import median
from audit import read_csv
from results import ARMS, compare, read


def print_counts(out):
    sessions=read_csv(out/"sessions.csv")
    records=read_csv(out/"candidates.csv")
    lookup={(r["board"],r["seed"],r["arm"],r["revision"]):r for r in records}
    selected=[r for r in records if r["selected"] and r["arm"]!="human"]
    for k in ("first_action","second_action"):
        print(k,Counter(s[k] for s in sessions))
    for kind,group in (("human",[r for r in records if r["arm"]=="human"]),("selected",selected),
                       ("A",[r for r in records if r["revision"]=="A"]),("B",[r for r in records if r["revision"]=="B"])):
        print(kind,len(group), "clean",sum(r["clean"] for r in group),
              "opens",sum(bool(r["opens"]) for r in group),"DRC error",sum(bool(r["native_errors"]) for r in group),
              "mechanical",sum(r["mechanical"] is False for r in group),
              "no layout",sum(r["status"]=="no layout" for r in group),
              "screen failures",sum(bool(r.get("screen_error")) for r in group))
    for arm in ARMS:
        group=[s for s in sessions if s["arm"]==arm]
        print(arm, "boards with clean",len({s["board"] for s in group if s["clean"]}),
              "paired clean",Counter((s["clean"],next(r["clean"] for r in sessions if r["arm"]=="ordinary"
              and r["board"]==s["board"] and r["seed"]==s["seed"])) for s in group),
              "median seconds",round(median(s["model_s"]+s["editor_s"] for s in group),1),
              "better unchosen",sum(compare(lookup[s["board"],s["seed"],arm,other],
                                 lookup[s["board"],s["seed"],arm,s["choice"]])=="lower"
                                     for s in group if s["choice"] for other in "AB" if other!=s["choice"]))
    for board in sorted({r["board"] for r in records}):
        group=[r for r in selected if r["board"]==board and r["eligible"]]
        if not group:
            print(board,"unresolved")
            continue
        a=min(group,key=lambda r:r["probe_uW"])
        h=lookup[board,"","human",None]
        print(board,a["arm"],a["seed"],a["revision"],round(a["probe_uW"],3),
              *(compare(a,h,k) for k in ("probe_uW","drop_mV","loss_uW","nH")),
              "pickup scope matched",a["pickup_mV_matched"] and a["coarse_pickup_mV_matched"])
    for name in ("tangent","holdout"):
        rows=read(Path("projection")/name/"pairs.json")
        print(name,Counter(r.get("status") for r in rows.values()))
        print(Counter((r["status"],r["original"]["clean"],r["projected"]["clean"])
                      for r in rows.values() if r.get("projected")))
        for step in ("original","projected"):
            rs=[r[step] for r in rows.values() if r.get("projected")]
            print(step,len(rs),"clean",sum(r["clean"] for r in rs),"mechanical",sum(r["mechanical"] for r in rs),
                  "DRC",sum(sum(r["errors"].values()) for r in rs),"opens",sum(r["opens"] for r in rs))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    print_counts(parser.parse_args().out)
