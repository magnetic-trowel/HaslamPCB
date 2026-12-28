# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently reopen a trusted, extracted host_bundle8 archive with an installed wheel.

Run from the extracted archive after validating SHA256SUMS. No campaign
imports, private fixtures, KiCad, internet or editor process are needed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter


def verify_index():
    paths = json.loads(Path("portable-paths.json").read_text())
    with Path("index.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    cases = set()
    files = set()
    for item in rows:
        name = item["path"]
        if item["status"]!="checked":
            if name:
                raise ValueError("unverified file in portable index")
            continue
        actual = sha256(Path(name).read_bytes()).hexdigest()
        expected = item["verified_sha256"]
        if (actual!=item["portable_sha256"] or
                (expected!=actual and paths[name]!={"verified":expected,"portable":actual}) or
                item["errors"]!="0" or item["opens"]!="0"):
            raise ValueError("different portable file or ineligible board "+name)
        files.add(name)
        if item.get("selected")=="True":
            cases.add(item["key"])
    return files,cases


def replay(path):
    env = dict(os.environ,PATH=os.devnull)
    env.pop("PYTHONPATH",None)
    start = perf_counter()
    run = subprocess.run([sys.executable,"-I","-m","haslam_review.review","--portfolio",str(path),"--next"],
                         env=env, stdin=subprocess.DEVNULL, capture_output=True)
    actual = json.loads(run.stdout)
    saved = json.loads(path.with_name("next.json").read_text())
    if run.returncode!=int(bool(saved.get("unresolved"))):
        raise ValueError(f"exit status disagrees with saved findings on {path}")
    if actual!=saved:
        different = sorted(k for k in set(actual)|set(saved) if k not in saved or k not in actual
                           or saved[k]!=actual[k])
        raise ValueError(f"decision mismatch on {path} in {different}")
    print(path.parent.name,round(perf_counter()-start,2),len(run.stdout),flush=True)
    return len(run.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs",type=int,default=1)
    args = parser.parse_args()
    files,cases = verify_index()
    paths = sorted(Path("cases").glob("*/portfolio.json"))
    if not files or not paths or {p.parent.name for p in paths}!=cases:
        raise ValueError("incomplete archive")
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        sizes = list(pool.map(replay,paths))
    print(len(files),"board files",len(sizes),"portfolios",sum(sizes),"decision bytes")


if __name__=="__main__":
    main()
