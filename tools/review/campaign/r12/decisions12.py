# SPDX-License-Identifier: GPL-3.0-or-later
"""One row per decision across the locked sample, including missing boards."""
from argparse import ArgumentParser
import csv
from pathlib import Path

from outcomes12 import read


COLUMNS=("submitted","submitted_open","submitted_error","physical_hold","refill_open",
         "refill_error","fill_changed","issue","strict")


def records(report,pins,direct,parents):
    for study,rows in report["policies"].items():
        deck=direct if study=="direct" else pins
        enrolled=({(k,v["seed"]) for k,v in parents.items()} if study=="editor" else
                  {(k,i) for k,r in deck.items() for i in r["seeds"]})
        table={(v["board"],v["seed"],v["arm"]):v for v in rows}
        if len(table)!=len(rows):
            raise ValueError("duplicate submission")
        for board,seed in sorted(enrolled):
            for arm in sorted(report["groups"][study]):
                row=table.pop((board,seed,arm),{})
                yield (study,board,deck[board]["movable"],seed,arm,row.get("slot",""),
                       *(int(row[key]) if key in row else "" for key in COLUMNS))
        if table:
            raise ValueError("unregistered sample")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("report","pins","direct","parents","dest"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    with a.dest.open("x",encoding="utf-8",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(("study","board","movable","seed","arm","slot",*COLUMNS))
        writer.writerows(records(*map(read,(a.report,a.pins,a.direct,a.parents))))
