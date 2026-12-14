# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover output loss after moving a landing. Compare at identical external contacts."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from copy import deepcopy
import json
from pathlib import Path
import time

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.physics.feeds import pad_currents
from haslam.route import critical_write, drc
from haslam.stage import interface, wire
from haslam.stage.dc_screen import qualify, screen
from haslam.stage.options import operating_facts
from stage_capacity import annotate
from stage_synth import source_circuit, measured_quotes, export


def dominates(before, after):
    """Compare independent loads separately. Require a resolved loss benefit."""

    def solved(m, key):
        return {r["net"]: r for r in m[key]["results"] if r["state"] == "nominal"}

    better = False
    for key in ("output_stress", "phase_stress", "dc_screen"):
        old, new = solved(before, key), solved(after, key)
        if old.keys() != new.keys():
            return False
        for n, r in old.items():
            s = new[n]
            if s.get("over_limit") or s.get("load_A") != r.get("load_A"):
                return False
            gain = r["loss_W"] - s["loss_W"]
            band = r["loss_delta_W"] + s["loss_delta_W"]
            if gain < -band or s["rise_K"] > r["rise_K"] + r["rise_delta_K"] + s["rise_delta_K"]:
                return False
            if key == "output_stress":
                if gain < 0 or s["rise_K"] > r["rise_K"]:
                    return False
                better |= gain > band
    return better and all(
        after["quotes"][c][k] <= q[k] + 1e-12
        for c, q in before["quotes"].items()
        for k in ("quote_W", "L_nH", "R_mohm")
    )


def improve(m, src, full, cells, facts, checks, dest):
    if m.get("cell_stress") or m["path_screen"]["state"] != "estimated":
        return
    targets = {r["net"]: 2 * r["port_width_mm"] for r in m["output_stress"]["results"] if r["state"] == "nominal"}
    if not targets or set(targets).intersection(c.get("sw") for c in cells):
        return
    dest.mkdir(exist_ok=True, parents=True)
    b = load(str(src))
    zones = wire.reinforce(b, targets, max([z.priority or 0 for z in b.zones] + [0]))
    path = critical_write.stage(src, dest, "trunk")
    with critical_write.seeded_uuids(critical_write.uuid_seed(src.read_bytes().hex(), zones)):
        critical_write.append_items(path, path, zones=zones)
    report = path.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(path, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError("refill")
    b = load(str(path))
    checks.contract(full, cells).check(b)
    fills = checks.fills(path)
    exits = deepcopy(m["escapes"])
    interface._verify_ports(path, exits, fills=fills)
    dc = qualify(screen(b, fills, exits, pad_currents(full, facts)))
    if dc["over_limit"]:
        raise ValueError("nominal overload")
    q = measured_quotes(path, m["cells"], facts, report, fills=fills)
    after = export(path, cells, q, 1.0, outside_of=full, interface=dict(nets=exits), fills=fills)
    after.update(
        dc_screen=dc,
        interface_policy=dict(m.get("interface_policy") or {}, trunk_widths=targets),
        source=dict(board=str(full.path), stage_board=str(path)),
    )
    if annotate(after, b, fills, cells, facts) or after["path_screen"]["state"] != "estimated":
        raise ValueError("lost declared path")
    if dominates(m, after):
        return after, path


def trial(i, p, dest):
    data = json.loads(p.read_text())
    src = Path(data["board"])
    b = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    b.path = str(src)
    facts = operating_facts(src)
    by = {c["id"]: c for c in build(b, facts=False)["structures"]}
    checks = interface.InterfaceChecks()
    for g, row in enumerate(data["groups"]):
        m = next((m for m in data["modules"] if m["cells"] == row["cells"]), None)
        if not m or row["choice"] != "rebuilt" or not m["output_stress"]["results"]:
            continue
        t = time.monotonic()
        out = dest / f"{i}-{g}"
        try:
            r = improve(m, Path(m["source"]["stage_board"]), b, [by[c] for c in m["cells"]], facts, checks, out)
            state = "unchanged"
            if r:
                (out / "candidate.json").write_text(json.dumps(r[0], allow_nan=False))
                state = "accepted"
        except Exception as e:
            state = type(e).__name__
            out.mkdir(exist_ok=True, parents=True)
            (out / "rejected.txt").write_text(repr(e))
        print(i, g, state, round(time.monotonic() - t, 2), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.jobs, max_tasks_per_child=1) as pool:
        jobs = [
            pool.submit(trial, i, p, a.out)
            for i, p in enumerate(sorted(a.root.glob("*/stage.json")), 1)
            if any(r.get("choice") == "rebuilt" for r in json.loads(p.read_text())["groups"])
        ]
        for job in as_completed(jobs):
            job.result()
