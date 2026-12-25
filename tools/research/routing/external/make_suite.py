# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the fixed router test set (bench/suites/router-set.csv) and its placements.

    python3 make_suite.py --starts DIR --errors t2.json --causes keep.json --tasks CACHE --out PLACEMENTS --csv CSV

The set tests routers alone: every row is one placed, unrouted board. Two kinds:
- human: boards whose human placement the pinned fork left open (HUMAN below, the failure analysis of 2026-12-24);
- starts: boards that were not clean in every one of the 16 starts of experiment starts-16. The row is the first
  start that ended with opens and no DRC error of its own, and with no open at a pad no track can reach or at a
  net tie walled off by its own copper (no router can close those). Boards whose task rules are tighter than their
  own source design (TIGHT) are left out.
The placements are copies of other people's boards, so only their hashes are committed. PLACEMENTS/<row>/ holds
board.kicad_pcb with its project files; `--check` compares a stored folder with the csv."""
import argparse
import csv
import glob
import hashlib
import json
import math
import os
import re
import shutil
from pathlib import Path

HUMAN = ("antmicro-myra-sip-interposer-myra-sip-interposer", "controlpaths-cp-som-one-som-fpga",
         "crimier-mykicad-blep-hackerboard", "dachtire-fercus-fercus-dongle-2",
         "einrainerzufall-smart-curtain-smart-curtain", "eurovibes-belegt-belegt", "fantomsam-nixie-clock-dcf-rtc-dcf-hw",
         "ivanxblue-ivan-torvalds-guitarpedal-usb-stomp", "jordanaceto-rust-ribbon-controller-ribbon-controller",
         "pcbcorpus-zhiayang-mikoto-mikoto", "yukidama-patchouli-prj-4")
TIGHT = ("sparkfun-edison", "groundstudio", "cmnybo", "ut8ifg", "protocentral")
# causes.json does not know pads beyond a Margin line; on this board only start 11 had an open elsewhere
MARGIN_ONLY = {"marciobulla-photogatev2-board": 11}
FIELDS = ("row", "board", "placement", "start", "pads", "copper_layers", "time_s", "fork_opens", "sha256")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def task_input(cache, board, kind):
    got = []
    for d in glob.glob(f"{cache}/{glob.escape(board)}.*"):
        try:
            spec = json.loads(Path(d, "task.json").read_text())["task_spec"]
        except (OSError, ValueError, KeyError):
            continue
        p = Path(d, kind, "input", "board.kicad_pcb")
        if spec == 12 and p.exists():
            got.append((os.path.getmtime(d), str(p)))
    return Path(max(got)[1]) if got else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--starts"), ap.add_argument("--errors"), ap.add_argument("--causes"), ap.add_argument("--tasks")
    ap.add_argument("--out", required=True), ap.add_argument("--csv", required=True), ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        bad = [r["row"] for r in csv.DictReader(open(a.csv)) if not Path(a.out, r["row"], "board.kicad_pcb").exists()
               or sha(Path(a.out, r["row"], "board.kicad_pcb")) != r["sha256"]]
        raise SystemExit(f"differ or missing: {bad}" if bad else 0)
    runs, causes, rows = json.load(open(a.errors)), json.load(open(a.causes)), []
    picks = [(b, "human", "", "", task_input(a.tasks, b, "route"), task_input(a.tasks, b, "route")) for b in HUMAN]
    for b, o in sorted(runs.items()):
        if all(u == 0 and not e for _, u, e, _ in o["F"]) or b.startswith(TIGHT):
            continue
        walled = {r[1]: r[5] + r[6] for r in causes.get(b, [])}
        s = next((k for k, u, e, _ in o["F"] if u and not e and not walled.get(k)
                  and MARGIN_ONLY.get(b, k) == k), None)
        if s is None:
            print("no usable start:", b)
            continue
        src = Path(a.starts, b, f"{s:02d}", "it00", "placed.kicad_pcb")
        picks.append((b, "starts-16", s, dict((k, u) for k, u, _, _ in o["F"])[s], src, task_input(a.tasks, b, "place-fixed")))
    for b, kind, start, opens, pcb, proj in picks:
        row = f"{b}.{'human' if kind == 'human' else 's%02d' % start}"
        d = Path(a.out, row)
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pcb, d / "board.kicad_pcb")
        for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
            if proj.with_suffix(ext).exists():
                shutil.copy2(proj.with_suffix(ext), d / f"board{ext}")
        t = (d / "board.kicad_pcb").read_text(errors="replace")
        assert not re.search(r"^\s*\((segment|via|arc)\b\s*$|^\t\((segment|via)", t, re.M), f"{row} has tracks"
        fp = len(re.findall(r"^\s*\(footprint ", t, re.M))
        layers = len(re.findall(r'^\s*\(\d+ "(?:F|B|In\d+)\.Cu"', t, re.M))
        rows.append(dict(row=row, board=b, placement=kind, start=start, pads=len(re.findall(r"^\s*\(pad ", t, re.M)),
                         copper_layers=layers, time_s=round(max(900.0, 900.0 * math.sqrt(fp / 40)), 0), fork_opens=opens,
                         sha256=sha(d / "board.kicad_pcb")))
    with open(a.csv, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "rows")


if __name__ == "__main__":
    main()
