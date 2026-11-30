# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""mkbatch.py ARM SEEDS OUTROOT [route options...] > batch: one corpus_arm.sh line per testbed task and seed."""
import os
WORK = os.environ.get("PW_WORK", f"/var/tmp/{os.environ.get('USER', '')}/power-width")
import json, math, sys, glob, os
arm, seeds, outroot, opts = sys.argv[1], sys.argv[2].split(","), sys.argv[3], " ".join(sys.argv[4:])
scan = {json.loads(l)["id"]: json.loads(l) for l in open(f"{WORK}/corpus/scan.jsonl")}
X = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus_arm.sh")
for t in sorted(glob.glob(f"{WORK}/corpus/tasks/*/")):
    i = os.path.basename(t.rstrip("/")); fp = scan[i]["n_fp"]
    T = min(1800, int(600 * math.sqrt(max(fp, 20) / 40)))
    for s in seeds:
        print(f"{X} $PWD {t.rstrip('/')} {outroot}/{arm}/{i}/s{s} {s} {T} {opts}")
