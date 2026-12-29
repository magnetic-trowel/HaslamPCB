# SPDX-License-Identifier: GPL-3.0-or-later
"""Build an immutable list of all native-clean pilot layouts for independent review."""
from __future__ import annotations

import argparse
import re
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def build(inputs, results, arms, *, series=""):
    if series and not re.fullmatch(r"[a-zA-Z0-9_-]+",series):
        raise ValueError("expected a simple series name")
    if not arms or len(set(arms))!=len(arms):
        raise ValueError("supply distinct trial arms")
    rows = []
    statuses = Counter()
    ledger = []
    for key,case in sorted(inputs.items()):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+",key):
            raise ValueError("expected a simple trial key")
        data = Path(case["data"])
        for arm in arms:
            if not re.fullmatch(r"[a-zA-Z0-9_-]+",arm):
                raise ValueError("expected a simple arm")
            label = f"{series}-{arm}" if series else arm
            out = results / key / arm
            report = read(out/"result.json")
            if (report["arm"]!=arm or report["name"]!=case["board"] or report["seed"]!=case["seed"]
                    or report["start_sha256"]!=case["pcb"]):
                raise ValueError("manifest identity mismatch")
            statuses[report["status"]] += 1
            ledger.append(dict(board=case["board"],seed=case["seed"],arm=label,id=f"{key}-{label}",
                               file=str((out/"result.json").resolve()),outcome=report))
            if report["status"] not in ("measured","unresolved"):
                continue
            file = (out / "board.kicad_pcb").resolve()
            hashes = {ext:sha256(file.with_suffix(ext).read_bytes()).hexdigest()
                      for ext in (".kicad_pcb",".kicad_pro",".kicad_dru")
                      if file.with_suffix(ext).is_file()}
            if report.get("errors") or report.get("opens") or hashes[".kicad_pcb"]!=report["sha256"]:
                raise ValueError("layout changed or failed DRC")
            if report.get("source_intact") is False or ("source_files" in report and
                    {**hashes,".kicad_pcb":case["pcb"]}!=report["source_files"]):
                raise ValueError("source or project changed")
            rows.append(dict(board=case["board"], seed=case["seed"], arm=label, id=f"{key}-{label}", chosen=True,
                             data=str(data.resolve()), file=str(file), pcb_sha256=report["sha256"],
                             files=hashes, stage="layout", assisted=arm!="raw"))
    return rows,statuses,ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("results", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--arms", nargs="+", default=["raw","fit","aligned","guided","auto"])
    parser.add_argument("--series", default="", help="prefix independent retries with a distinct arm name")
    args = parser.parse_args()
    rows,counts,ledger = build(read(args.inputs), args.results, args.arms, series=args.series)
    with args.out.open("x",encoding="utf-8") as f:
        json.dump(rows,f,sort_keys=True,allow_nan=False,indent=2)
    with args.out.with_suffix(".ledger.json").open("x",encoding="utf-8") as f:
        json.dump(ledger,f,sort_keys=True,allow_nan=False,indent=2)
    print(len(rows), dict(counts), args.out.resolve(), sha256(args.out.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
