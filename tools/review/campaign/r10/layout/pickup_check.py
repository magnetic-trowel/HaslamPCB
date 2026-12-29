# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind projection first. Compare with separately identified post-route fields later.

predict: local JSON array of {id,board,key,file,files,checks,checks_sha256}. "file"
is a placed blank. "files" binds every named sidecar plus the board by extension.
compare: local object from matching opaque id to {file,sha256} for the independent
referee field.json. Keep the predictions file immutable between passes. The
identity join and truth availability are benchmark controls outside the skill.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
from statistics import median
from time import process_time, perf_counter


def check(ok,reason):
    if not ok:
        raise ValueError(reason)


def read(path,expected=None):
    content = Path(path).read_bytes()
    if expected is not None:
        check(sha256(content).hexdigest()==expected,"file digest mismatch")
    return json.loads(content)


def write(path,data):
    content = json.dumps(data,sort_keys=True,allow_nan=False,indent=1).encode("utf-8")
    with path.open("xb") as dst:
        dst.write(content)
    print(sha256(content).hexdigest(),path.name,flush=True)


def predict(manifest,out):
    from haslam.review.dc import Snapshot
    from haslam.review.layout_pickup import project
    from haslam.review.stage import _files

    inputs = read(manifest)
    results = {}
    for row in inputs:
        i = row["id"]
        check(i not in results and isinstance(i,str),"duplicate or malformed id")
        source = Path(row["file"])
        files = _files(source)
        check({k:sha256(v).hexdigest() for k,v in files.items()}==row["files"],
              "board or sidecar mismatch")
        request = read(row["checks"],row["checks_sha256"])["loops"][row["key"]]
        model = Snapshot(source)
        start,cpu = perf_counter(),process_time()
        estimate = project(model,request)
        wall,spent = perf_counter()-start,process_time()-cpu
        check(_files(source)==files,"changed projection fixture")
        results[i] = dict(board=row["board"],key=row["key"],files=row["files"],
                          checks_sha256=row["checks_sha256"],wall_s=wall,cpu_s=spent,
                          prediction=estimate)
    check(bool(results),"empty run")
    counts = Counter(r["prediction"]["status"] for r in results.values())
    print(len(results),dict(counts),flush=True)
    write(out,results)


def compare(values):
    """Order only separated spans. A lower absolute value wins this one axis."""
    x,y = values
    if max(x)<min(y):
        return -1
    if max(y)<min(x):
        return 1
    return 0


def grade(rows):
    counts = Counter()
    for r,truth in rows:
        p = r["prediction"]
        counts["checked"] += 1
        if p["status"]=="projection":
            counts["projected"] += 1
            if min(truth)*max(truth)>0 and p["polarity_consistent"]:
                t = p["scenarios"][0]["closed_nH"]*truth[0]
                counts["sign_right" if t>0 else "sign_wrong"] += 1
    for (a,x),(b,y) in combinations(rows,2):
        correct = compare(([abs(v) for v in x],[abs(v) for v in y]))
        if not correct:
            counts["field_overlap"] += 1
            continue
        counts["field_separated"] += 1
        p,q = a["prediction"],b["prediction"]
        if p["status"]!="projection" or q["status"]!="projection":
            counts["missing"] += 1
            continue
        predicted = [w["magnitude_span_nH"] for w in (p,q)]
        direction = compare(predicted)
        if not direction:
            counts["tie" if predicted[0]==predicted[1] else "overlap"] += 1
        else:
            counts["right" if direction==correct else "wrong"] += 1
    return counts


def evaluate(frozen,seal,reference,out):
    rows = read(frozen,seal)
    fields = read(reference)
    check(set(fields)<=set(rows),"unexpected field label")
    groups = defaultdict(list)
    for i,lock in fields.items():
        row = rows[i]
        result = read(lock["file"],lock["sha256"])["result"]
        values = [mesh["terminal"]["loops"][row["key"]]["coupling"]["copper_mutual_H"]*1e9
                  for mesh in result["grids"]]
        check(len(values)>=2 and all(map(math.isfinite,values)),"missing common supports")
        groups[row["board"],row["key"]].append((row,values))
    by = []
    counts = Counter()
    for (board,key),data in sorted(groups.items()):
        summary = grade(data)
        by.append(dict(board=board,key=key,**summary))
        counts.update(summary)
    timing = {k:median(row[k] for row in rows.values()) for k in ("wall_s","cpu_s")}
    summary = dict(predictions_sha256=seal,n=len(rows),missing_field=len(rows)-len(fields),
                   summary=counts,by_group=by,median=timing,
                   note="Within-schematic pairs reuse placements. This diagnostic does not assess legal yield.")
    print(dict(counts),timing,flush=True)
    write(out,summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode",required=True)
    p = modes.add_parser("predict")
    p.add_argument("manifest",type=Path)
    q = modes.add_parser("compare")
    q.add_argument("predictions",type=Path)
    q.add_argument("seal")
    q.add_argument("reference",type=Path)
    for sub in (p,q):
        sub.add_argument("out",type=Path)
    args = parser.parse_args()
    if args.mode=="predict":
        predict(args.manifest,args.out)
    else:
        evaluate(args.predictions,args.seal,args.reference,args.out)


if __name__=="__main__":
    main()
