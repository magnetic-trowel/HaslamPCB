# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct raw pin pickup from transfer phasors, independently of intent scoring.

Pass coarse/fine evaluation JSONs in any order for one unchanged layout.
The spread is empirical, not an error bound or a receiver response.
"""
import argparse
import json
import math
from pathlib import Path


def partition(band):
    """Check receiving-side copper work against the original bilinear products.

    A net's share is signed. Removing a conductor would change both currents,
    so these are diagnostics and cannot predict the benefit of removing it.
    """
    work = {k: complex(*v) for k, v in band["work_ohm"].items()}
    scale = 1e9 / (math.tau * band["f_Hz"])
    rows = {}
    for kind in ("magnetic", "shared"):
        parts = {k: complex(*v) for k, v in band["net_work_ohm"][kind].items()}
        total = sum(parts.values())
        if not math.isclose(abs(total - work[kind]), 0, abs_tol=1e-12 + 1e-9 * sum(map(abs, parts.values()))):
            raise ValueError("failed " + kind + " work partition")
        rows[kind] = {k: z.imag * scale for k, z in sorted(parts.items(), key=lambda kv: -abs(kv[1].imag))}
    if abs(sum(work.values()) - complex(*band["z"])) > 1e-12:
        raise ValueError("transfer components do not close")
    return dict(reactive_nH={k: v.imag * scale for k, v in work.items()}, by_net_nH=rows,
                closure_residual_mohm=abs(work["residual"]) * 1e3)


def inspect_point(report, source, observer):
    hits = [o for o in report["observations"] if o["id"] == "pickup.peak"
            and o["scope"].get("observer") == observer and o["scope"].get("source") == source]
    if len(hits) != 1 or hits[0].get("invalid") or hits[0].get("open"):
        raise ValueError("expected a single valid pickup transfer")
    ob = hits[0]
    fund, edge = (ob["transfer"][name] for name in ("fund", "edge"))
    zf = complex(*fund["z"])
    ze = complex(*edge["z"])
    le = ze.imag / math.tau / edge["f_Hz"]
    drives, peaks = [], []
    for c, got in zip(report["corners"][source], ob["values"], strict=True):
        current = c["I_A"]
        turnoff = c.get("I_pk_A", current)
        duty = c.get("D", .5)
        drives.append((current, turnoff, duty, c["t_i_s"]))
        base = abs(zf) * abs(1 - complex(math.cos(math.tau*duty), math.sin(math.tau*duty))) * current / math.pi
        pulse = abs(le) * turnoff / c["t_i_s"]
        if not math.isfinite(got) or not math.isclose(base + pulse, got, rel_tol=1e-9, abs_tol=1e-12):
            raise ValueError("inconsistent peak at corner " + str(len(peaks)))
        peaks.append((got, base, pulse))
    worst = max(range(len(peaks)), key=lambda i: peaks[i][0])
    topology = report["mesh"].get("topology")
    issues = ("splits", "joins", "unresolved", "not_bridged")
    return dict(pitch_mm=report["pitch"], signed_nH=le*1e9, fundamental_mohm=abs(zf)*1e3,
                edge_work=partition(edge) if "net_work_ohm" in edge else None,
                fund_work=partition(fund) if "net_work_ohm" in fund else None,
                topology_flags={k: len(topology[k]) for k in issues if topology.get(k)} if topology else None,
                edge_pad_residual_mohm=abs(ze-complex(*edge["zj"]))*1e3 if "zj" in edge else None,
                nominal_V=peaks[0][0], worst_corner=worst, worst_V=peaks[worst][0],
                worst_fund_V=peaks[worst][1], worst_edge_V=peaks[worst][2]), (
                    report["board"], report["mesh"]["nsub"], fund["f_Hz"], edge["f_Hz"], drives)


def sweep(reports, source, observer):
    rows = []
    for report in reports:
        row, drive = inspect_point(report, source, observer)
        if rows and drive != reference:
            raise ValueError("different board path, excitation or thickness discretization")
        reference = drive
        rows.append(row)
    rows.sort(key=lambda r: -r["pitch_mm"])
    for coarse, fine in zip(rows, rows[1:]):
        if coarse["pitch_mm"] == fine["pitch_mm"]:
            raise ValueError("duplicate mesh pitch")
        fine["step_V"] = fine["worst_V"] - coarse["worst_V"]
        fine["sign_flip"] = fine["signed_nH"] * coarse["signed_nH"] < 0
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("observer")
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(sweep((json.loads(p.read_text()) for p in args.reports), args.source, args.observer),
                     indent=2, allow_nan=False))
