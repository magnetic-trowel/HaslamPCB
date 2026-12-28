# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only audit for the optional signed-off neutral benchmark control.

This verifier has no editing capability. Call it only with a host-pinned
manifest and independently held authorization records.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

import cold8
import verify


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, allow_nan=False).encode()).hexdigest()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def signature(board):
    items = [*board.tracks, *board.vias]
    values = {x.uuid:{k:v for k,v in asdict(x).items() if k!="locked"} for x in items}
    require(len(items)==len(values) and all(values), "missing or duplicate routing identifier")
    return digest(values), {x.uuid:x.net for x in items if x.locked}


def only_lock_edits(original, derived, expected):
    """One deleted standalone lock line per formerly locked route, no other changes.

    signature() separately requires every authorized route's flag to be gone.
    Matching the number of deleted lines then rules out any unrelated deletion.
    """
    new = derived.read_bytes().splitlines(keepends=True)
    i = removed = 0
    for line in original.read_bytes().splitlines(keepends=True):
        if i < len(new) and line == new[i]:
            i += 1
        elif line.strip() == b"(locked yes)":
            removed += 1
        else:
            return False
    return removed == expected and i == len(new)


def check(bundle, records, archives=(), *, neutral=None):
    out = {}
    rows = cold8.read(bundle / "inputs.json")
    for name, row in rows.items():
        data, seed = Path(row["data"]), str(row["seed"])
        inputs, pinned = data/seed, records/data.name/seed
        auth, evidence = (cold8.read(pinned/(k+".json")) for k in ("authorization","provenance"))
        require(auth["fixture"] == row["board"] == data.name and row["seed"] == auth["seed"], "wrong fixture")
        require(auth["authorization_sha256"] == digest({k:v for k,v in auth.items()
                if k!="authorization_sha256"}), "broken authorization")
        require(all(evidence[k]==v for k,v in auth.items()), "different evidence")
        start = bundle / "starts" / name / "board.kicad_pcb"
        files = {ext:verify.sha(start.with_suffix(ext)) for ext in row["start"]}
        require(files == row["files"] and row["native"]["versions"] and
                all(files == v for v in row["native"]["versions"]),
                "staged bytes changed")
        before = (neutral or bundle.parent/"machine") / name / "board.kicad_pcb"
        original_start = {ext:verify.sha(before.with_suffix(ext)) for ext in row["start"]}
        require(row["start"] == original_start and evidence["derived_sha256"] ==
                original_start[".kicad_pcb"], "unapproved derived board")
        ids = auth["sha256"]
        raw = inputs / "routed.kicad_pcb"
        if not raw.is_file():
            raw, = [p for p in archives if verify.sha(p)==ids["raw"]]
        src = inputs / "board.kicad_pcb"
        originals = dict(start=data/"start.kicad_pcb", placed=inputs/"placed.kicad_pcb",
                         board=src if src.is_file() else raw, raw=raw,
                         fixed=data/"fixed.json", place=inputs/"place.json", route=inputs/"route.json")
        rules = cold8.trusted_projects(data)
        originals.update(rules)
        require({n:verify.sha(p) for n,p in originals.items()} == ids, "neutral input or provenance changed")
        require(all(ids[ext] == original_start[ext] == files[ext] for ext in rules), "changed process rules")
        for tag in ("start","placed"):
            board = cold8.load(originals[tag])
            require(not board.tracks and not board.vias, "inherited route")
        route = cold8.read(originals["route"])
        require(not route["fixed_items"] and not route["soft_items"] and str(route["seed"])==seed,
                "protected pre-route items or wrong seed")
        added = sum(s["added"] for s in route["repair"]["rounds"]
                    if s.get("kept") and s.get("level")=="last_mile free")
        original = cold8.load(originals["board"])
        derived, refilled = cold8.load(before), cold8.load(start)
        geo, locks = signature(original)
        require((geo,locks) == signature(cold8.load(raw)) and locks == auth["generated_locks"]
                and len(locks) == added, "unexplained locks")
        require(geo == auth["geometry_sha256"] and signature(derived) == (geo, {}),
                "physical routing changed")
        require(only_lock_edits(originals["board"], before, len(locks)), "non-lock edit")
        require(signature(refilled)==(geo,{}) and cold8._copper(derived)==cold8._copper(refilled) and
                cold8.contract(derived)==cold8.contract(refilled) and
                sorted((f.ref,cold8._pose(f)) for f in derived.footprints) ==
                sorted((f.ref,cold8._pose(f)) for f in refilled.footprints), "physical edits on refill")
        out[name] = dict(approved=auth["authorization_sha256"], start=files[".kicad_pcb"],
                         source=ids["board"], authorized_start=evidence["derived_sha256"],
                         geometry=geo, released=dict(Counter(locks.values())))
    return out


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("bundle", type=Path)
    cli.add_argument("records", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--raw", action="append", type=Path, default=[])
    cli.add_argument("--neutral", type=Path)
    args = cli.parse_args()
    cold8._write(args.out, check(args.bundle, args.records, args.raw, neutral=args.neutral))
