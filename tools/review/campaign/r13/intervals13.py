# SPDX-License-Identifier: GPL-3.0-or-later
"""Export paired field intervals and matched direction checks without local paths."""
import argparse
import csv
import json
from pathlib import Path

from audit13 import compare


def export(study, grade, portable, fields, directions):
    refs = json.loads(grade.read_bytes())
    for row in refs["records"]:
        if not (row["strict"] or row["arm"] == "human"):
            continue
        q = row["measurements"]["paired"]
        for group, methods in (("axes", ("peec", "steady")), ("electric", ("panel",))):
            for axis, values in sorted(q[group].items()):
                for method in methods:
                    if method in values and values[method]:
                        data = values[method]
                        fields.writerow([study, row["board"], row["seed"], row["arm"],
                                         row["file_sha"], row["strict"],
                                         "|".join(map(str, q["probe_mm"])), axis, method,
                                         data["low"], data["median"], data["high"]])
    for path in portable:
        local = json.loads(path.read_bytes())
        for row in compare(local, refs):
            ids = local["board_sha256"]
            directions.writerow([study, ids[local["baseline"]], ids[row["candidate"]],
                                 row["axis"], row.get("local"), row.get("reference"), row["status"]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--study", action="append", nargs="+", required=True,
                    help="study name, judgments.json and optional matched.json files")
    args = ap.parse_args()
    with (args.out / "fields.csv").open("x", newline="") as a, (
            args.out / "directions.csv").open("x", newline="") as b:
        f, d = (csv.writer(fp, lineterminator="\n") for fp in (a, b))
        f.writerow("study,board,seed,arm,sha256,strict,grids_mm,axis,method,low,median,high".split(","))
        d.writerow("study,parent_sha256,candidate_sha256,axis,portable,reference,status".split(","))
        for name, grade, *sources in args.study:
            export(name, Path(grade), list(map(Path, sources)), f, d)
