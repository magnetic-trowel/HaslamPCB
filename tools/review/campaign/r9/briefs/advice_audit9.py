# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit an existing assisted campaign without running a solver or editing boards.

Match the proposed ID to its actual trial, then distinguish that trial from the
host selection. Compare screen estimates with paired post-refill samples only.
This is a diagnostic of guidance quality. It does not independently validate EM.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def paired(before, after, estimate):
    if not before or len(before) != len(after):
        raise ValueError("unpaired samples")
    if not all(type(x) in (int, float) and math.isfinite(x) for seq in (before, after) for x in seq):
        raise ValueError("expected scalar samples")
    delta = [b - a for a, b in zip(before, after)]
    return dict(
        fine_before=before[-1], fine_after=after[-1], estimate=estimate,
        estimate_error=None if estimate is None else estimate - after[-1],
        paired_delta=delta,
        spread_of_deltas=max(delta) - min(delta),
        samples_overlap=max(min(before), min(after)) <= min(max(before), max(after)),
        sign_reversal=min(delta) < 0 < max(delta),
    )


def metrics(rows, first, second, trial, switch):
    fields = {
        "dc_uW": ("probe_W", "estimated_total_uW"),
        "pulse_uW": ("pulse_W/" + switch, "estimated_pulse_uW"),
        "charge_uW": ("charge_W/" + switch, "estimated_charge_uW"),
        "layout_uW": ("layout_W", "estimated_layout_uW"),
    }

    def values(key, who):
        return [1e6 * v for v in rows[who]["samples"][key]]

    return {label: paired(values(k, first), values(k, second), trial.get(e))
            for label, (k, e) in fields.items()}


def diagnostic(folder):
    nxt = load(folder / "next.out")
    host = load(folder / "host.out")
    result = load(folder / "trials/result.json")
    board_dir = (folder / "trials").resolve()
    compare = load(board_dir / "comparison.json")
    records = compare["records"]
    baseline = compare["baseline"]
    selected = host["selected"]
    if selected != result["selected"] or selected not in records:
        raise ValueError("host decision mismatch")
    if nxt["board_sha256"] != result["parent_sha256"]:
        raise ValueError("stale advice")
    if len(nxt.get("switching", {})) != 1:
        return {"unsupported": "expected one declared switch"}
    switch, = nxt["switching"]
    trial = nxt.get("trial") or {}
    matches = [k for k, row in result["rows"].items() if row.get("id") == trial.get("id")
               and trial.get("id") is not None]
    if len(matches) > 1:
        raise ValueError("ambiguous proposal ID")
    proposal = matches[0] if matches else None
    for label in {baseline, selected, proposal} - {None}:
        if label not in records:
            continue
        board = (board_dir / result["boards"][label]).resolve()
        if not board.is_relative_to(board_dir):
            raise ValueError("unexpected trial location")
        if sha256(board.read_bytes()).hexdigest() != records[label]["board_sha256"]:
            raise ValueError("changed snapshot")
    detail = host.get("decision", {})
    primary = detail.get("primary", {})
    table = result.get("table", {}).get("rows", {})
    land = table.get(selected, {}).get("new_land_warnings", [])
    alternatives = detail.get("alternative") or {}
    row = dict(
        switch=switch,
        next_bytes=(folder / "next.out").stat().st_size,
        host_bytes=(folder / "host.out").stat().st_size,
        proposal=proposal, selected=selected,
        selected_proposal=selected == proposal,
        proposed_kind=trial.get("kind"),
        estimated_scope=trial.get("model"),
        residual=metrics(records, baseline, selected, {}, switch),
        observed_new_land_warnings=land,
        new_land_warnings_missing=sorted(set(land) - set(primary.get("new_land_warnings", []))),
        alternatives_on_frontier=[x for x in compare["frontier"] if x not in {selected,baseline}],
        displayed_alternative=alternatives.get("choice"),
        drive_without_receiver=nxt.get("roles", {}).get("drive_without_receiver", []),
        drive_area_mm2=[table.get(label, {}).get("drive_area_mm2") for label in (baseline, selected)]
    )
    if proposal in records:
        row["matched"] = metrics(records, baseline, proposal, trial, switch)
    elif proposal is None:
        row["unmatched"] = "not materialized"
    else:
        row["unmatched"] = "no eligible post-refill evaluation"
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    reports = {}
    for folder in sorted(args.arm.iterdir()):
        if not folder.is_dir():
            continue
        if not (folder / "next.out").is_file():
            reports[folder.name] = {"unsupported":"no next guidance"}
        elif not (folder / "trials/comparison.json").is_file():
            reports[folder.name] = {"unsupported":"no comparison"}
        else:
            reports[folder.name] = diagnostic(folder)
    args.output.write_text(json.dumps(reports, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
