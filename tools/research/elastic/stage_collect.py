#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Add isolated repairs to a saved campaign only after an independent proof."""

import argparse
import json
from pathlib import Path
from stage_proof import verify


def collect(path, destination, candidates):
    data = json.loads(path.read_text())
    target = destination / path.parent.name
    if path.resolve() == (target / path.name).resolve():
        raise ValueError("use a new campaign directory")
    target.mkdir(parents=True, exist_ok=True)
    additional = []
    for module in candidates:
        if module["source"]["board"] != data["board"]:
            continue
        (row,) = [r for r in data["groups"] if r["cells"] == module["cells"]]
        if "error" not in row or any(m["cells"] == row["cells"] for m in data["modules"]):
            raise ValueError("repair would replace an incumbent")
        if module.get("dc_screen", {}).get("over_limit") or any(
            not a["meets_full_output"] for a in module.get("output_audit", [])
        ):
            raise ValueError("overload or inadequate declared output landing")
        row.update(
            initial_error=row.pop("error"),
            verification=module["verification"],
            choice="recovery",
            ports=len(module["ports"]),
            capacity_verified=False,
        )
        data["modules"].append(module)
        additional.append(module)
    data["failed"] = [r for r in data["groups"] if "error" in r]
    if additional:
        temp = target / "new.json"
        temp.write_text(json.dumps(dict(data, modules=additional)))
        checks = verify(temp, target)
        if len(checks) != len(additional) or any(r["errors"] or r["opens"] or r["narrow"] for r in checks):
            raise ValueError("independent proof failed")
    (target / path.name).write_text(json.dumps(data))
    return len(additional)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("candidates", type=Path, nargs="+")
    args = parser.parse_args()
    offers = [json.loads(p.read_text()) for p in args.candidates]
    total = sum(collect(p, args.destination, offers) for p in sorted(args.root.glob("*/stage.json")))
    if total != len(offers):
        raise ValueError("unmatched candidate source")
    print("Rechecked repairs", total)
