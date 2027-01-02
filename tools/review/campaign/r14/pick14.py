# SPDX-License-Identifier: GPL-3.0-or-later
"""Identify a drawing per declared objective without any reference measurements.

Input is the primary native ledger plus isolated replies from the delivered
reviewer. Competitor results, grade files, and physical measurement tables
from the referee are not part of the selection interface.
"""
from argparse import ArgumentParser
import csv
from pathlib import Path
import re

from compare14 import PRIMARY, SMALL, LARGE, planned, write
from options14 import SEEDS, read, save, stamp
from saved_menus14 import check_summary
from saved_verdict14 import quantities

PROGRAM = "d86418d0dfddb75212a0aea7d69faeb0c9362315a6c608f0992390046184c43c"
SOURCES = Path(__file__).with_name("sources14.json")


def objectives(board):
    source = read(SOURCES)[board]
    values = dict(quantities(source, {"measurements": {}}))
    values[None, "board_K"] = ("axes", "thermal_rise_K")
    if (len(values) != 12 or len(set(values.values())) != len(values)
            or not set(values.values()) <= planned(board)):
        raise ValueError("unexpected objective map")
    return values


def load_gates(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        entries = list(csv.DictReader(f))
    gates = {}
    for row in entries:
        key = row["board"], int(row["seed"]), row["arm"]
        status = row["strict"]
        if (key in gates or row["group"] != "primary" or status not in ("", "True", "False")
                or row["submission"] not in (("submitted",) if status else ("not submitted", "failed drc"))):
            raise ValueError("invalid eligibility row")
        if status == "True":
            if not re.fullmatch("[0-9a-f]{64}", row["sha256"]):
                raise ValueError("missing candidate identity")
            gates[key] = row["sha256"]
        else:
            gates[key] = ""
    if set(gates) != {(b, s, arm) for b in SMALL | LARGE for s in SEEDS
                      for arms in PRIMARY.values() for arm in arms}:
        raise ValueError("eligibility schedule")
    return gates


def checked_reply(folder, expected, board):
    proof = read(folder / "preflight/screen.json")
    if (proof["solver_version"] != "0.12.7" or proof["board_sha256"] != expected
            or read(folder / "charge.json") != read(SOURCES)[board]):
        raise ValueError("preflight inputs")
    if proof["holds"]:
        if (folder / "handoff.json").exists():
            raise ValueError("preflight refusal with decisions")
        return "context hold", {}, set(), stamp(folder / "preflight/screen.json")
    full = folder / "run/screen.json"
    menu = read(full)
    reply = folder / "handoff.json"
    brief = read(reply)
    receipt = read(folder / "handoff.receipt")
    if (menu["board_sha256"] != expected or menu["case_sha256"] != proof["case_sha256"]
            or menu["solver_version"] != "0.12.7" or
            receipt != dict(code=int(brief["status"] == "held"), output=stamp(reply),
                            timing=stamp(folder / "handoff.time"),
                            who=dict(program=PROGRAM, menu=stamp(full), label=None))):
        raise ValueError("mismatched review or display")
    leaders = check_summary(menu, brief)
    signs = {name for axes in brief.get("polarity_changed", {}).values() for name in axes}
    return brief["status"], leaders, signs, stamp(reply)


def choose(eligible, status, label="", sign_change=False):
    if not eligible:
        return "", "no route"
    first = next(iter(eligible))
    if len(set(eligible.values())) == 1:
        return first, "only option" if len(eligible) == 1 else "same drawing"
    if status in ("held", "context hold"):
        if label:
            raise ValueError("choice on held menu")
        return "", status
    if status != "screen_only" or (label and (label not in eligible or sign_change)):
        raise ValueError("unexpected selection")
    if sign_change:
        return "", "polarity"
    if not label:
        return "", "unresolved"
    return label, "first" if label == first else "revision"


def plan(gates, replies, partial):
    for b in sorted(SMALL | LARGE):
        table = objectives(b)
        for s in SEEDS:
            for method, arms in PRIMARY.items():
                files = {k: gates[b, s, k] for k in arms if gates[b, s, k]}
                folder = replies / f"{b}-{s}-{method}"
                state, lows, signs, ticket = "", {}, set(), ""
                if len(set(files.values())) == 2:
                    if partial and not (folder / "handoff.receipt").is_file():
                        continue
                    state, lows, signs, ticket = checked_reply(folder, files, b)
                for (net, display), (section, axis) in table.items():
                    label = lows.get((net, display), ("",))[0]
                    proposed, action = choose(files, state, label, net is None and display in signs)
                    yield dict(board=b, seed=s, method=method, section=section, axis=axis,
                               initial=gates[b, s, arms[0]], revision=gates[b, s, arms[1]],
                               first_available=next(iter(files), ""), picked=proposed, action=action,
                               pcb=files.get(proposed, ""), handoff=ticket)


def freeze(native, replies, out, partial):
    config = read(replies / "build.json")
    if config["program"] != PROGRAM or config["author"] != {k: list(v) for k, v in PRIMARY.items()}:
        raise ValueError("unexpected archived tool")
    gates = load_gates(native)
    rows = list(plan(gates, replies, partial))
    if not partial and len(rows) != 72 * 12:
        raise ValueError("incomplete choice panel")
    out.mkdir()
    write(out / "actions.csv", rows)
    save(out / "binding.json", dict(program=PROGRAM, native=stamp(native), partial=partial,
                                   actions=stamp(out / "actions.csv"), plan=stamp(Path(__file__)),
                                   objectives=stamp(SOURCES)))
    print(len(rows), "pre-scoring decisions", stamp(out / "actions.csv"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("native", "replies", "out"):
        p.add_argument(name, type=Path)
    p.add_argument("--partial", action="store_true")
    freeze(**vars(p.parse_args()))
