# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently reopen a trusted, extracted host_bundle8 archive with an installed wheel.

Run from the extracted archive after validating SHA256SUMS. No campaign
imports, private fixtures, KiCad, internet or editor process are needed.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter


def verify_index():
    paths = json.loads(Path("portable-paths.json").read_text())
    with Path("index.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    cases = defaultdict(dict)
    blocked = set()
    files = set()
    for item in rows:
        name = item["path"]
        if item["status"]!="checked":
            if name:
                raise ValueError("unverified file in portable index")
            if item["label"]=="host" and item["status"]=="blocked":
                blocked.add(item["key"])
            elif item["label"]!="human" or item["status"]!="ineligible":
                raise ValueError("unexpected index status")
            continue
        actual = sha256(Path(name).read_bytes()).hexdigest()
        expected = item["verified_sha256"]
        if (actual!=item["portable_sha256"] or
                (expected!=actual and paths[name]!={"verified":expected,"portable":actual}) or
                item["errors"]!="0" or item["opens"]!="0"):
            raise ValueError("different portable file or ineligible board "+name)
        files.add(name)
        case = cases[item["key"]]
        if item["label"] in case:
            raise ValueError("duplicate board label")
        case[item["label"]] = item
    if blocked.intersection(cases):
        raise ValueError("blocked case includes checked boards")
    return files, cases, blocked


def independent_front(samples, axes, point):
    """Compute dominance on the archived comparable axes, independent of the editor."""
    if not axes or len(set(axes))!=len(axes):
        raise ValueError("missing or repeated independent axes")
    for row in samples.values():
        for m in axes:
            if not row.get(m) or any(not math.isfinite(v) for v in row[m]):
                raise ValueError("missing independent measurement")

    def dominates(a, b):
        pairs = [(a[m][-1],b[m][-1]) if point else (max(a[m]),min(b[m])) for m in axes]
        return all(x<=y for x,y in pairs) and any(x<y for x,y in pairs)

    return {k for k,v in samples.items() if not any(
        dominates(other,v) for label,other in samples.items() if label!=k)}


def audit_case(rows, measurements, nets, evidence, result, card):
    """Validate the join, then count strict per-board wins and distinct kinds of omissions."""
    boards = set(rows)-{"human"}
    choice = result["recommended"]
    if (not nets or "input" not in boards or choice not in boards
            or {k for k,r in rows.items() if r["selected"]=="True"}!={choice}
            or card["recommended"]!=choice or choice in result["unresolved"]
            or set(rows)!=set(measurements) or boards!=set(evidence["eligible"])
            or boards!=set(result["records"]) or result["baseline"]!="input"):
        raise ValueError("inconsistent inputs or selection")
    rails = {m+"/"+n for m in ("drop_V","loss_W") for n in nets}
    axes = evidence["axes"]["extended"]
    if rails!=set(evidence["axes"]["rails"]) or not rails.issubset(axes):
        raise ValueError("incomplete rail coverage")
    for label, sample in measurements.items():
        row = rows[label]
        if label!="human" and result["records"][label]["board_sha256"]!=row["portable_sha256"]:
            raise ValueError("measured a different board")
        if {m for m in sample if m.startswith(("loss_W/","drop_V/"))}!=rails:
            raise ValueError("different load nets")
        if any(len(sample[m])!=2 or not all(math.isfinite(x) and x>=0 for x in sample[m])
               for m in rails|{"probe_W","drop_V"}):
            raise ValueError("invalid DC samples")
        for j,grid in enumerate(("coarse","fine")):
            power = math.fsum(sample["loss_W/"+n][j] for n in nets)
            drop = max(sample["drop_V/"+n][j] for n in nets)
            if (not math.isclose(power,sample["probe_W"][j],rel_tol=1e-12)
                    or sample["probe_W"][j]!=float(row["loss_"+grid+"_W"])
                    or sample["drop_V"][j]!=drop or drop!=float(row["drop_"+grid+"_V"])):
                raise ValueError("aggregate disagrees with rails or index")

    selected = measurements[choice]
    totals = Counter()
    for baseline in ("input","human"):
        if baseline in measurements:
            ref = measurements[baseline]
            totals[baseline+"_pairs"] += 1
            totals[baseline+"_wins"] += int(all(max(selected[m])<min(ref[m]) for m in ("probe_W","drop_V")))
            totals[baseline+"_worse_rail"] += int(any(min(selected[m])>max(ref[m]) for m in rails))
    base = measurements["input"]["probe_W"][-1]
    if base<=0:
        raise ValueError("undefined percentage saving")
    gain = 100*(1-selected["probe_W"][-1]/base)
    extra = card.get("check_next",{}).get("choice")
    omissions = []
    for level in ("fine","sampled"):
        front = independent_front({k:measurements[k] for k in boards}, axes, level=="fine")
        hidden = front-set(result["frontier"])
        outside = hidden-{"input"}-set(result["unresolved"])
        data = evidence["fronts"]["extended"][level]
        if (set(data["members"])!=front or set(data["hidden"])!=hidden
                or set(data["outside_archive"])!=outside):
            raise ValueError("independent front or retained members changed")
        totals[level+"_members"] += len(front)
        totals[level+"_visible"] += len(front)-len(hidden)
        for name in sorted(hidden):
            reason = ("input" if name=="input" else "unresolved" if name in result["unresolved"]
                      else "check_next" if name==extra else "outside_shortlist")
            totals[level+"_"+reason] += 1
            omissions.append((level,name,reason))
    return gain,totals,omissions


def replay(path, audit=False):
    env = dict(os.environ,PATH=os.devnull)
    env.pop("PYTHONPATH",None)
    start = perf_counter()
    def invoke(*args):
        return subprocess.run([sys.executable,"-I","-m","haslam_review.review",*args],
                              env=env, stdin=subprocess.DEVNULL, capture_output=True)
    saved = json.loads(path.with_name("next.json").read_text())
    full = None
    if audit:
        raw = invoke("--portfolio",str(path))
        if raw.returncode!=int(bool(saved.get("unresolved"))):
            raise ValueError("portfolio exit status changed")
        full = json.loads(raw.stdout)
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/"comparison.json"
            file.write_bytes(raw.stdout)
            run = invoke("--report",str(file),"--next")
    else:
        run = invoke("--portfolio",str(path),"--next")
    actual = json.loads(run.stdout)
    if run.returncode!=int(bool(saved.get("unresolved"))):
        raise ValueError(f"exit status disagrees with saved findings on {path}")
    if actual!=saved:
        different = sorted(k for k in set(actual)|set(saved) if k not in saved or k not in actual
                           or saved[k]!=actual[k])
        raise ValueError(f"decision mismatch on {path} in {different}")
    print(path.parent.name,round(perf_counter()-start,2),len(run.stdout),flush=True)
    return len(run.stdout), full, actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs",type=int,default=1)
    parser.add_argument("--audit",action="store_true",
                        help="recompute gains, disjoint wins and front retention from saved independent samples")
    args = parser.parse_args()
    files,cases,blocked = verify_index()
    paths = sorted(Path("cases").glob("*/portfolio.json"))
    if not files or not paths or {p.parent.name for p in paths}!=set(cases):
        raise ValueError("incomplete archive")
    reports = json.loads(Path("assessment/front.json").read_text()) if args.audit else None
    if args.audit and set(reports)!=set(cases):
        raise ValueError("incomplete independent assessment")
    totals, gains, notes, sizes = Counter(), [], {}, []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for path,(size,full,card) in zip(paths,pool.map(lambda p:replay(p,args.audit),paths),strict=True):
            sizes.append(size)
            if args.audit:
                key = path.parent.name
                samples = json.loads(path.with_name("measurements.json").read_text())
                nets = set(json.loads(path.with_name("loads.json").read_text()))
                gain,counts,hidden = audit_case(cases[key],samples,nets,reports[key],full,card)
                gains.append(gain)
                totals.update(counts)
                if hidden:
                    notes[key] = hidden
    print(len(files),"board files",len(sizes),"portfolios",sum(sizes),"decision bytes")
    if args.audit:
        print(json.dumps(dict(counts=totals,blocked=sorted(blocked),omissions=notes,
                  mean_saved_pct=math.fsum(gains)/(len(gains)+len(blocked)),
                  distinct_human_boards=len({case["human"]["independent_sha256"]
                                             for case in cases.values() if "human" in case})),sort_keys=True))


if __name__=="__main__":
    main()
