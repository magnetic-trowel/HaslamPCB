# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently replay a terminal-test specification against unplaced starts.

No DRC, ranking, placement or field evaluation. Status here means the test has
an input contract. A later solve still has to establish numerical support.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path

import lock10 as lock
from preflight10 import preflight
from run10 import independent


def pair(a, b, nets):
    """A wildcard is valid only when the whole ordered pair has one solution."""
    def choices(token):
        if token.endswith(".*"):
            return [k for k in nets if k.rsplit(".", 1)[0] == token[:-2]]
        return [token] if token in nets else []

    hits = [(nets[i], i, j) for i in choices(a) for j in choices(b)
            if i != j and nets[i] and nets[i] == nets[j]]
    if len(hits) != 1:
        raise ValueError("missing or ambiguous terminal pair")
    return hits[0]


def legs(tokens, nets):
    if not tokens or len(tokens) % 2:
        raise ValueError("unpaired terminals")
    return [pair(a, b, nets) for a,b in zip(tokens[::2], tokens[1::2], strict=True)]


def signed_currents(paths, nets):
    values = defaultdict(lambda: defaultdict(list))
    for amps, *tokens in paths:
        for net, i, j in legs(tokens, nets):
            values[net][i].append(amps)
            values[net][j].append(-amps)
    return {n:{k:math.fsum(row) for k,row in pads.items()} for n,pads in values.items()}


def verify(folder, declared):
    independent()
    import inputs10
    import native10
    from haslam.place.legalize import pad_shape

    folder = Path(folder)
    out = preflight(folder)
    issues = out["issues"]
    b = native10.load(folder/("start"+lock.PCB))
    cfg = inputs10.inputs(folder, b)
    pins = defaultdict(list)
    for f in b.footprints:
        for p in f.pads:
            if p.net and p.kind != "np_thru_hole":
                pins[f"{f.ref}.{p.number}"].append(p.net)
    nets = {k:v[0] for k,v in pins.items() if len(v) == 1}
    loads = signed_currents(declared["paths"], nets)
    actual = cfg["loads"]
    if actual.keys() != loads.keys():
        issues.append("load rails")
    for net, target in loads.items():
        observed = actual.get(net, {})
        if observed.keys() != target.keys() or any(
                not math.isclose(amps, observed[k], rel_tol=1e-14) for k,amps in target.items()):
            issues.append("signed terminal currents")
    if cfg["loops"].keys() != declared.get("loops", {}).keys():
        issues.append("loop labels")
    for name,spec in declared.get("loops", {}).items():
        loop = cfg["loops"].get(name, {})
        for kind in ("drive","receiver"):
            target = legs(spec[kind], nets) if kind in spec else []
            if [tuple(leg) for leg in loop.get(kind, [])] != target:
                issues.append("mismatched "+kind)
        for k in ("current_A","di_dt_A_per_s"):
            if loop.get(k) != spec.get(k):
                issues.append("test stimulus")
    if cfg["sense"].keys() != declared.get("sense", {}).keys():
        issues.append("sense labels")
    for name,terminals in declared.get("sense", {}).items():
        probe = cfg["sense"].get(name, {})
        if pair(*terminals, nets) != tuple(probe.get(k) for k in ("net","positive","negative")):
            issues.append("sense polarity")

    watts = cfg["thermal"].get("part_W", {})
    if watts != declared.get("watts", {}):
        issues.append("declared heat")
    for ref in watts:
        parts = [f for f in b.footprints if f.ref == ref]
        if len(parts) != 1 or not any(
                pad.net and pad.kind != "np_thru_hole" and
                any(pad_shape(pad, layer).area > 0 for layer in pad.layers if layer in b.stackup.copper)
                for pad in parts[0].pads):
            issues.append("unresolved heat contact")
    if set(declared.get("fixed", [])) - lock.read(folder/"fixed.json").keys():
        issues.append("fixed interfaces")
    if set(declared.get("sensitive", [])) - b.nets.keys():
        issues.append("sensitive terminals")
    if set(declared.get("compact", [])) - set(cfg["compact"]):
        issues.append("compact loop roles")
    out["heat_scope"] = "copper and declared parts" if watts else "copper only"
    out["undeclared"] = []
    if not out["drives"]:
        out["undeclared"].extend(["switching loss","harmonic moment","AC transfer"])
    if not out["victims"]:
        out["undeclared"].append("electric victim current")
    if not out["receivers"]:
        out["undeclared"].append("receiver coupling")
    return out


def panel(inventory, terminals):
    cases = lock.read(inventory)
    expected = lock.read(terminals)
    indexed = {v["name"]:v for v in expected.values()}
    if len(indexed) != len(expected) or sorted(indexed) != sorted(row["name"] for row in cases):
        raise ValueError("ambiguous or missing test case")
    reports = {}
    for row in cases:
        key = row["name"]
        spec = indexed[key]
        if row["seeds"] != spec["seeds"]:
            raise ValueError("unexpected seeds for "+key)
        try:
            report = verify(row["data"], spec)
        except (KeyError, ValueError, ArithmeticError) as exc:
            report = dict(issues=[str(exc)])
        report["status"] = "unsupported" if report["issues"] else "input-supported"
        reports[key] = report
    return dict(panel_sha256=lock.sha(inventory), terminal_sha256=lock.sha(terminals),
                program_sha256=lock.sha(__file__), cases=reports)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inventory", type=Path)
    ap.add_argument("terminals", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    result = panel(args.inventory, args.terminals)
    lock.write(args.output, result)
    for key,check in result["cases"].items():
        print(key, check["status"], check["issues"])
    raise SystemExit(int(any(v["issues"] for v in result["cases"].values())))
