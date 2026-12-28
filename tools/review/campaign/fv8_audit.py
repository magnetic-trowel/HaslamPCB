# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the predeclared R8 Cartesian audit from completed cold8 checks.

    python fv8_audit.py CAMPAIGN PRIVATE_OUTPUT [--motor CAMPAIGN/local]

No editor calls, model calls or copied board data. The separate output folder
is private because it contains exact currents, hashes and diagnostic reports.
Optional --checks and --motor-checks point to other *completed* checker roots.
With --cards, replay the two proposals on the installed, no-edit review cards
in the same preregistered cases. Do not substitute a preferred candidate.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import chdir
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median

import fv8

KEYS = ("analog1-211", "usb1-347", "buck5-347", "down1-211", "up3-569", "buck6-211")
ARMS = ("start", "ordinary", "experiments", "distribution")
MOTOR = ("start", "center2", "center4", "center8", "joint", "sided", "distribution",
         "follow", "redistribute", "reverse")
TRANSFER = {"analog1-211": ("U1.3", "R4.2"), "buck5-347": ("R2.2", "U1.6")}
SOURCE = sha256(Path(fv8.__file__).read_bytes()).hexdigest()


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


@dataclass(frozen=True)
class Checked:
    board: Path
    loads: Path
    stats: dict


def checked(campaign, extra, key, arm, reference=None):
    """Validate immutable inputs, native clearance, receipt and matched problem."""
    folder = campaign/"starts"/key if arm == "start" else campaign/"live"/key/arm
    source = folder/"board.kicad_pcb"
    if arm != "start":
        outcome = read(folder/"outcome.json")
        if outcome.get("clear") is not True:
            raise ValueError("draft invalid")
        if outcome.get("board_sha256") != sha(source):
            raise ValueError("stale draft")
    data = campaign/"data"/key.split("-")[0]
    loads = data/"loads.json"
    path = campaign/"checks"/key/arm
    if extra and not (path/"stats.json").exists():
        path = extra/key/arm
    stats = read(path/"stats.json")
    if not (stats.get("clean") and stats.get("status") in {"dc", "done"}
            and stats.get("input_sha256") == sha(source)):
        raise ValueError("failed or unmatched cold check")
    for name, field in (("board.kicad_pcb", "refilled_sha256"), ("drc.json", "drc_sha256"),
                        ("audit.json", "audit_sha256")):
        if stats[field] != sha(path/name):
            raise ValueError("stale cold check")
    for name in ("loads.json", "checks.json", "human.kicad_pcb", "fixed.json", "roles.json"):
        if (data/name).exists() and stats["sources"].get(name) != sha(data/name):
            raise ValueError("changed campaign data")
    if reference and any(stats[k] != reference.stats[k] for k in ("contract_sha256", "sources")):
        raise ValueError("changed circuit, rules or checker")
    return Checked(path/"board.kicad_pcb", loads, stats)


def samples(folder, name, board, loads, nets, pitches, sense=None):
    """Reuse a local solve only for identical files, method, masks and grids."""
    file = folder/(name+".json")
    identity = dict(version=SOURCE, board_sha256=sha(board), loads_sha256=sha(loads))
    raw = read(file) if file.exists() else {}
    grid = [(p, list(phase)) for p in pitches for phase in fv8.PHASES]

    def matches():
        if any(raw.get(k) != v for k, v in identity.items()) or set(raw["nets"]) != set(nets):
            return False
        for n, row in raw["nets"].items():
            if not row.get("complete") or row["injection_A"] != read(loads)[n]:
                return False
            if [(s["pitch_mm"], list(s["phase"])) for s in row["samples"]] != grid:
                return False
            if any(s.get("sense", []) != list(sense or ()) for s in row["samples"]):
                return False
        return True

    if not matches():
        # The largest installed card has 470 mm² on a single driven net,
        # over 750k cells at the declared 25 µm pitch. Retain identical
        # pitches for every arm, including the two independent origins.
        raw = fv8.study(board, loads, nets, pitches, shifted=True, max_cells=850_000, sense=sense)
        raw["version"] = SOURCE
        write(file, raw)
        if not matches():
            raise ValueError("unresolved Cartesian study")
    for row in raw["nets"].values():
        for s in row["samples"]:
            if not (0 < s["loss_W"] < math.inf and 0 < s["drop_V"] < math.inf
                    and 0 <= s["kcl_relative"] < 1e-7 and 0 <= s["energy_relative"] < 1e-7):
                raise ValueError("nonphysical sample")
    return {k: row["samples"] for k, row in raw["nets"].items()}


def direction(before, after):
    if max(after) < min(before):
        return "lower"
    if min(after) > max(before):
        return "higher"
    return "overlap"


def mean(values):
    return math.fsum(values)/len(values)


def rail(case, folder, key, arm, net):
    is_return = net == "GND"
    pitches = ([.0525, .0375, .028] if is_return else [.05, .0375, .025]
               if key == "down1-211" else [.05, .025, .0125])
    stats = case.stats
    fem = [stats["dc"][h]["nets"][net] for h in ("0.5", "0.25")]
    if (not stats.get("distinct_mesh", {}).get(net) or
            fem[0].get("mesh_sha256") == fem[1].get("mesh_sha256") or
            any(v["injection_A"] != read(case.loads)[net] for v in fem)):
        raise ValueError("unmatched load or mesh cap")
    token = f"{key}-{arm}-" + ("gnd" if is_return else "rail")
    rows = samples(folder, token, case.board, case.loads, [net], pitches)[net]
    loss = [r["loss_W"] for r in rows]
    estimate = mean(loss[-2:])
    return dict(net=net, board_sha256=sha(case.board), pitches_mm=pitches, fv_W=loss,
                fv_V=[r["drop_V"] for r in rows], fem_W=[r["loss_W"] for r in fem],
                fem_V=[r["drop_V"] for r in fem], estimate_W=estimate,
                fem_gap_pct=100*(fem[-1]["loss_W"]/estimate - 1),
                pitch_shift_pct=100*abs(mean(loss[-4:-2])/estimate - 1),
                phase_shift_pct=100*abs(loss[-1]-loss[-2])/estimate,
                kcl_relative=max(r["kcl_relative"] for r in rows),
                energy_relative=max(r["energy_relative"] for r in rows))


def compare(a, b):
    # Use the envelope of the two finest levels including both grid phases.
    return dict(fv_direction=direction(a["fv_W"][2:], b["fv_W"][2:]),
                fem_direction=direction(a["fem_W"], b["fem_W"]),
                fv_drop=direction(a["fv_V"][2:], b["fv_V"][2:]),
                fem_drop=direction(a["fem_V"], b["fem_V"]),
                fv_change_pct=100*(b["estimate_W"]/a["estimate_W"] - 1),
                fem_change_pct=100*(b["fem_W"][-1]/a["fem_W"][-1] - 1))


def summary(rows):
    levels = [r for r in rows if "estimate_W" in r]
    pairs = [r["pair"] for r in levels if "pair" in r]
    if not pairs:
        return dict(levels=len(levels), pairs=0)
    gaps = [abs(r["fem_gap_pct"]) for r in levels]
    delta = [abs(p["fv_change_pct"]-p["fem_change_pct"]) for p in pairs]
    return dict(levels=len(levels), pairs=len(pairs),
                loss=Counter(p["fv_direction"]+"/"+p["fem_direction"] for p in pairs),
                drop=Counter(p["fv_drop"]+"/"+p["fem_drop"] for p in pairs),
                median_gap_pct=median(gaps), max_gap_pct=max(gaps),
                median_change_gap_pp=median(delta), max_change_gap_pp=max(delta),
                maxima={k:max(r[k] for r in levels) for k in (
                    "pitch_shift_pct", "phase_shift_pct", "kcl_relative", "energy_relative")})


def shared(case, folder, key, arm):
    pitches = [.075, .045] if key == "analog1-211" else [.085, .055]
    sense = TRANSFER[key]
    s = samples(folder, f"{key}-{arm}-transfer", case.board, case.loads,
                ["GND"], pitches, sense)["GND"]
    return dict(sense=sense, signed_V=mean([v["sense_V"] for v in s[-2:]]),
                transfer_ohm=[v["transfer_ohm"] for v in s],
                reciprocity=max(v["reciprocity_relative_to_bound"] for v in s))


def split_contacts(case, folder, arm):
    """Use two declared alternatives on the same pair of driver output nets."""
    pins = {"/A01B": ("U1.B1.1", "U1.B1.2"), "/A02B": ("U1.B1.5", "U1.B1.6")}
    result = {}
    for label in ("nominal", "paired"):
        data = read(case.loads)
        drives = {n: data[n] for n in pins}
        if label == "paired":
            for net, (a, b) in pins.items():
                if b in drives[net]:
                    raise ValueError("unexpected original bridge split")
                drives[net][b] = drives[net][a] = drives[net][a]/2
        loads = folder/(label+".json")
        loads.write_text(json.dumps(drives, sort_keys=True))
        rows = samples(folder, f"motor3-{arm}-{label}", case.board, loads,
                       list(pins), [.06, .03])
        watts = [math.fsum(pair) for pair in zip(*(
            [s["loss_W"] for s in rows[n]] for n in pins), strict=True)]
        result[label] = dict(samples_W=watts, estimate_W=mean(watts[-2:]))
    return result


def card_choices(root):
    """Read the immutable first two driver trials before loading field results."""
    from workflow8 import public_actions

    with chdir(root):
        return {k: public_actions(k, False) for k in KEYS}


def audit(args):
    choices = card_choices(args.campaign) if args.cards else None
    folder = args.output
    folder.mkdir(parents=True, exist_ok=True)
    rows, transfer, motor = [], [], []
    for key in KEYS:
        base = checked(args.campaign, args.checks, key, "start")
        measured = base.stats["dc"]["0.25"]["nets"]
        if set(measured) != set(read(base.loads)):
            raise ValueError("incomplete baseline")
        peak = max((n for n in measured if n != "GND"), key=lambda n: measured[n]["loss_W"])
        nets = [peak, "GND"] if key == "analog1-211" else [peak]
        baseline = {}
        arms = tuple(dict.fromkeys(("start", *choices[key].values()))) if choices else ARMS
        for arm in arms:
            print("Measuring", key, arm, flush=True)
            try:
                case = base if arm == "start" else checked(args.campaign, args.checks, key, arm, base)
            except (FileNotFoundError, ValueError) as e:
                reason = "missing data" if isinstance(e, FileNotFoundError) else str(e)
                rows.extend(dict(key=key, arm=arm, net=n, unavailable=reason) for n in nets)
                continue
            for n in nets:
                reading = rail(case, folder, key, arm, n)
                if arm == "start":
                    baseline[n] = reading
                else:
                    reading["pair"] = compare(baseline[n], reading)
                rows.append(dict(key=key, arm=arm, **reading))
            if key in TRANSFER:
                transfer.append(dict(key=key, arm=arm, **shared(case, folder, key, arm)))
    if args.motor:
        sub = folder/"bridge"
        sub.mkdir(exist_ok=True)
        base = checked(args.motor, args.motor_checks, "motor3-local", "start")
        for arm in MOTOR:
            try:
                case = checked(args.motor, args.motor_checks, "motor3-local", arm, base)
            except (FileNotFoundError, ValueError) as e:
                reason = "missing data" if isinstance(e, FileNotFoundError) else str(e)
                motor.append(dict(arm=arm, unavailable=reason))
                continue
            motor.append(dict(arm=arm, **split_contacts(case, sub, arm)))
    result = dict(method_sha256=SOURCE, rows=rows, transfer=transfer, motor=motor,
                  summary=summary(rows), rails=summary([r for r in rows if r["net"] != "GND"]))
    if choices is not None:
        result["cards"] = choices
    write(folder/"audit.json", result)
    print(json.dumps(result["summary"], indent=2))
    omitted = [r for r in rows + motor if "unavailable" in r]
    for item in omitted:
        print(item.get("key", "motor3-local"), item["arm"], item["unavailable"])
    return any(item["unavailable"] != "draft invalid" for item in omitted)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--checks", type=Path)
    p.add_argument("--cards", action="store_true", help="use the installed review's first two trials")
    p.add_argument("--motor", type=Path)
    p.add_argument("--motor-checks", type=Path)
    raise SystemExit(2 if audit(p.parse_args()) else 0)
