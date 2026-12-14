#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild campaign membership from source. Accept replacements only after fresh independent proof.

Pass the original campaign, a new output directory and optional replacement manifests.
The replacement board must be byte-identical to the original. Load definitions are
read from the specified source (a renamed cell needs a reviewed fact migration).
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks, check_references
from stage_synth import groups_of, source_circuit
from stage_proof import verify


def key(m):
    return tuple(sorted(m["cells"]))


def rebuild(src, old, replacements):
    original = Path(old["board"])
    if src != original and src.read_bytes() != original.read_bytes():
        raise ValueError("different circuit")
    for ext in (".kicad_pro", ".kicad_dru"):
        files = [x.with_suffix(ext) for x in (original, src)]
        if len({f.read_bytes() if f.exists() else None for f in files}) > 1:
            raise ValueError("different project rules")
    b = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    b.path = str(src)
    br = build(b, facts=False)
    checks = InterfaceChecks()
    current = groups_of([s for s in br["structures"] if s["kind"] == "commutation_cell"], {})
    prev = {key(r): r for r in old["groups"]}
    have = {key(m): m for m in old["modules"]}
    offered = {key(m): m for m in replacements}
    if len(offered) != len(replacements):
        raise ValueError("duplicate replacement")
    out = dict(
        board=str(src),
        groups=[],
        modules=[],
        failed=[],
        unsupported_switches=br["summary"]["unsupported_switches"],
    )
    for group in current:
        cells = group["cells"]
        ids = [c["id"] for c in cells]
        contract = checks.contract(b, cells)
        k = tuple(sorted(ids))
        row = dict(cells=ids, required=len(contract.external))
        out["groups"].append(row)
        m = offered.pop(k) if k in offered else have.get(k)
        if not m:
            row.update(error=prev.get(k, {}).get("error", "no matching module after recognition"))
            out["failed"].append(row)
            continue
        try:
            check_references(b.footprints, [r for _, r in contract.parts])
        except ValueError as exc:
            row.update(error=str(exc))
            out["failed"].append(row)
            continue
        if set(m["parts"]) != {r for _, r in contract.parts}:
            raise ValueError(f"rebuild changed members of {ids}")
        if m.get("dc_screen", {}).get("over_limit"):
            raise ValueError(f"overload {ids}")
        if any(m["quotes"].get(cid, {}).get("state") != "ok" for cid in ids):
            raise ValueError(f"bad quote {ids}")
        m["source"]["board"] = str(src)
        row.update(
            ports=len(m["escapes"]),
            verification=m["verification"],
            capacity_verified=False,
            choice=prev[k].get("choice", "baseline") if m is have.get(k) else "rebuilt",
        )
        out["modules"].append(m)
    if offered:
        raise ValueError(f"stale replacement {list(offered)}")
    owners = Counter(r for m in out["modules"] for r in m["parts"])
    if any(v > 1 for v in owners.values()):
        raise ValueError("duplicate footprint across modules")
    out["previous_groups"] = [list(k) for k in prev if k not in {key(r) for r in out["groups"]}]
    return out


def run(i, path, dest, files, source):
    old = json.loads(path.read_text())
    offers = []
    for file in files:
        x = json.loads(file.read_text())
        for m in x.get("modules", [x]):
            if m["source"]["board"] not in (source, old["board"]):
                raise ValueError("unrelated source")
            offers.append(m)
    data = rebuild(Path(source or old["board"]), old, offers)
    dst = dest / path.parent.name
    dst.mkdir(parents=True, exist_ok=True)
    tmp = dst / "trial.json"
    tmp.write_text(json.dumps(data))
    checks = verify(tmp, dst)
    if len(checks) != len(data["modules"]) or any(r["errors"] or r["opens"] or r["narrow"] for r in checks):
        raise ValueError("independent checking failed")
    tmp.replace(dst / "stage.json")
    return i, len(checks), sum(r["required"] for r in checks)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument(
        "--offers",
        type=Path,
        help="JSON keyed by 1-based campaign index, each containing files and optional source",
    )
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--cases", type=int, nargs="+")
    a = ap.parse_args()
    if a.root.resolve() == a.out.resolve():
        ap.error("use a separate destination")
    manifest = json.loads(a.offers.read_text()) if a.offers else {}
    errors = []
    with ProcessPoolExecutor(a.jobs, max_tasks_per_child=1) as pool:
        jobs = {}
        for i, p in enumerate(sorted(a.root.glob("*/stage.json")), 1):
            if a.cases and i not in a.cases:
                continue
            v = manifest.get(str(i), {})
            jobs[i] = pool.submit(run, i, p, a.out, list(map(Path, v.get("files", []))), v.get("source"))
        for i, f in jobs.items():
            try:
                print(*f.result(), flush=True)
            except Exception as exc:
                print(i, repr(exc), flush=True)
                errors.append(i)
    if errors:
        raise SystemExit(f"failed cases {errors}")
