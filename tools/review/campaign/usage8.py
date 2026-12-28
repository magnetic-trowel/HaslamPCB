# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit model receipts without exporting prompts, outputs or session identities."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median

from fixtures8 import read, save


SETS = ("strategies", "corrected", "semantics", "delegate", "retry", "choice", "handoff")
FIELDS = ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_output_tokens")
BANNED = {"command_execution", "mcp_tool_call", "web_search", "file_change"}


def collect(folder, threads):
    manifest, signatures = (read(folder/(n+".json")) for n in ("manifest", "digests"))
    if len(manifest) != len(signatures) or set(manifest) != set(signatures):
        raise ValueError("changed task set")
    queue = folder/"queue"
    keys = set()
    for job in manifest:
        if not re.fullmatch(r"[a-z0-9-]+", job):
            raise ValueError("invalid job key")
        key, arm = job.rsplit("-", 1)
        if (key, arm) in keys:
            raise ValueError("duplicate task")
        keys.add((key, arm))
        body = (queue/(job+".1.in")).read_bytes()
        if hashlib.sha256(body).hexdigest() != signatures[job]:
            raise ValueError("different prompt")
        row = read(queue/(job+".1.json"))
        log = (queue/(job+".1.log")).read_text(encoding="utf-8-sig").splitlines()
        events = [json.loads(line) for line in log if line.strip()]
        if any(x.get("item",{}).get("type") in BANNED for x in events):
            raise ValueError("tool access in isolated run")
        uid, = [x["thread_id"] for x in events if x["type"]=="thread.started"]
        if not uid or uid in threads or (queue/job/"thread").read_text().strip()!=uid:
            raise ValueError("missing or repeated session")
        threads.add(uid)
        turns = [x["usage"] for x in events if x["type"]=="turn.completed"]
        if len(turns)!=1 or turns[0] != row.get("usage"):
            raise ValueError("check incomplete usage receipt for "+job)
        messages = [x["item"]["text"] for x in events if x["type"]=="item.completed"
                    and x.get("item",{}).get("type")=="agent_message"]
        if (messages[-1] if messages else None) != row.get("text"):
            raise ValueError("answer receipt mismatch")
        usage = {n:row["usage"][n] for n in FIELDS}
        if (any(type(n) is not int or n<0 for n in usage.values())
                or usage["cached_input_tokens"]>usage["input_tokens"]
                or usage["reasoning_output_tokens"]>usage["output_tokens"]
                or not math.isfinite(row["duration"]) or row["duration"]<0):
            raise ValueError("invalid usage")
        total = usage["input_tokens"] + usage["output_tokens"]
        yield dict(group=folder.name, key=key, arm=arm, payload_B=len(body),
                   seconds=row["duration"], response=bool(row.get("text") and not row.get("error")),
                   **usage, tokens=total, noncached_tokens=total-usage["cached_input_tokens"])
    expected = Counter(k for k,a in keys)
    if len(set(expected.values()))!=1 or len(keys)!=len(expected)*len(set(a for k,a in keys)):
        raise ValueError("unpaired comparison")


def summary(rows):
    out = dict(sessions=len(rows), answers=sum(x["response"] for x in rows))
    for k in ("payload_B","seconds",*FIELDS,"tokens","noncached_tokens"):
        nums = [r[k] for r in rows]
        out["sum_"+k], out["median_"+k] = sum(nums), median(nums)
    return out


def run(home,dest):
    dest.mkdir(parents=True,exist_ok=True)
    threads, rows = set(), []
    for name in SETS:
        group = list(collect(home/name,threads))
        print(name,len(group),sum(x["response"] for x in group),flush=True)
        rows.extend(group)
    results = {arm:summary([r for r in rows if r["arm"]==arm]) for arm in sorted({r["arm"] for r in rows})}
    results["all"] = summary(rows)
    save(dest/"usage.json",results)
    with (dest/"usage.csv").open("w", newline="", encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(results["all"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    run(args.root,args.output)
