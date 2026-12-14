# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce a synthetic immutable-zone alternative and terminal mixture audit."""

import argparse
import json
from itertools import islice
from pathlib import Path

import shapely as sh
from haslam.board.kicad_file import load
from haslam.route import critical_write as cw
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage import copper_reserve as cr
from haslam.stage.contact_envelope import compare
from haslam.stage.contact_sheet import ContactSheet
from stage_states_bench import FAMILIES, HARD, LAYER, board_text, fixture


def run(folder, family, seed, mode, *, density=4):
    if type(density) is not int or density < 1:
        raise ValueError("expected a positive sampling density")
    folder.mkdir()
    taps, paths, pads, _, room, drives = fixture(family, seed)
    src = folder / "base.kicad_pcb"
    dst = folder / "trial.kicad_pcb"
    src.write_text(board_text(taps, paths))

    def read(p, report=None):
        if report is None:
            report = drc.run(p, p.with_suffix(".json"), cache=False)
        info = drc.summary(report)
        if (
            info["errors"]
            or info["unconnected"]
            or any(
                v["type"] in ("track_dangling", "copper_sliver")
                for v in report["violations"]
            )
        ):
            raise ValueError("DRC or dangling track")
        b = load(str(p))
        if sorted(
            (p.number, p.net, p.x, p.y) for f in b.footprints for p in f.pads
        ) != sorted((str(i + 1), "rail", x, y) for i, (x, y) in enumerate(taps)):
            raise ValueError("changed contacts")
        fills = fills_of(str(p))
        r = cr.reserve(
            b,
            fills,
            "rail",
            LAYER,
            room=room,
            protected=sh.Polygon(),
            minimum=0.2,
            guard_mm=0.025,
        )
        return b, fills, r

    b, f, r = read(src)
    zones, tracks = [], []
    if mode in ("track", "compact", "dense", "tips"):
        tracks = cr.reinforcements(
            b,
            r,
            step=r.minimum / (density if mode in ("dense", "tips") else 1),
            margin=0.005,
        )
    else:
        zones = r.zones(list(cr.fronts(b, r))[-1][1])
    with cw.seeded_uuids(cw.uuid_seed("refine", seed, family)):
        tracks = [(*row[:5], cw.new_uuid(), False) for row in tracks]
        original = len(tracks)
        while True:
            cw.append_items(src, dst, tracks=tracks, zones=zones)
            report = drc.run(dst, dst.with_suffix(".json"), cache=False)
            if not tracks or not any(
                v["type"] == "track_dangling" for v in report["violations"]
            ):
                break
            tracks = (cr.trim_tips if mode == "tips" else cr.without_dangling)(
                tracks, report
            )
        if mode in ("compact", "dense", "tips"):
            # Establish the run boundaries on the original chain first.
            # Otherwise compaction changes which pieces rollback withdraws.
            read(dst, report)
            keep = cr.compact_tracks(tracks, inset=0.025)
            while True:
                cw.append_items(src, dst, tracks=keep)
                report = drc.run(dst, dst.with_suffix(".json"), cache=False)
                if not any(v["type"] == "track_dangling" for v in report["violations"]):
                    break
                keep = cr.restore_support(tracks, keep, report)
            tracks = keep
    _, g, s = read(dst, report)
    added = s.fixed - r.fixed
    if (
        (r.fixed - s.fixed).area > 1e-6
        or cr.audit(f, g, "rail", LAYER)[1] > 1e-6
        or added.area <= 0
        or (added - room).area > 1e-6
    ):
        raise ValueError("unexpected refill change")

    return {
        "removed": original - len(tracks),
        "area_mm2": added.area,
        "items": len(tracks) + len(zones),
        "levels": levels(r.fixed, s.fixed, pads, drives),
    }


def levels(before, after, pads, drives):
    def model(poly):
        return ContactSheet(
            poly, [p.buffer(-0.05) for p in pads], pitch_mm=0.4, thickness_mm=0.035
        )

    seq = compare(
        model(before),
        model(after),
        drives,
        specific=5e-5,
        tolerance_W=1e-8,
        max_splits=1024,
    )
    return [
        dict(
            nodes=row.nodes,
            spread_W=row.spread_W,
            resolved=row.resolved_gain,
            **vars(row.saving),
        )
        for row in islice(seq, 3)
    ]


def paired(control, trial, family, seed):
    """Direct all-mixture comparison of two accepted synthetic refills."""
    _, _, pads, _, room, drives = fixture(family, seed)

    def sheet(folder):
        src = str(folder / "trial.kicad_pcb")
        r = cr.reserve(
            load(src),
            fills_of(src),
            "rail",
            LAYER,
            room=room,
            protected=sh.Polygon(),
            minimum=0.2,
            guard_mm=0.025,
        )
        return r.fixed

    return levels(sheet(control), sheet(trial), pads, drives)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--density",
        type=int,
        default=4,
        help="samples per minimum width for dense proposals",
    )
    parser.add_argument(
        "--compact", action="store_true", help="also benchmark capsule removal"
    )
    args = parser.parse_args()
    args.dest.mkdir()
    for family in FAMILIES + HARD:
        control = None
        for mode in (
            ("track", "zone", "compact", "dense", "tips")
            if args.compact
            else ("track", "zone")
        ):
            name = family + "-" + mode
            try:
                result = run(
                    args.dest / name, family, args.seed, mode, density=args.density
                )
                if mode == "track":
                    control = args.dest / name
                elif mode in ("compact", "dense", "tips") and control is not None:
                    result["vs_track"] = paired(
                        control, args.dest / name, family, args.seed
                    )
            except (ValueError, ArithmeticError) as exc:
                result = {"rejected": str(exc)}
            print(json.dumps(dict(name=name, **result), allow_nan=False), flush=True)
