# SPDX-License-Identifier: GPL-3.0-or-later
"""Private local coupon test on KiCad refills. No board writes or operating claims.

This tests whether the local model orders alternative contacts like a finer
mesh of the SAME window. The remote probes are synthetic. They must never
substitute for actual source and return contacts in a host decision.
"""
import argparse
import json
import time

import numpy as np
import shapely as sh
from shapely.affinity import translate
from shapely.geometry import box

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of, pad_poly
from haslam.stage import assembly
from haslam.stage.contact_sheet import ContactSheet
from haslam.stage.port_moves import (SiteBank, buck_spectrum, impedances,
                                     rank_poses, resistance, solve)
from haslam.stage.port_pose import translations

OFFSETS = [(0, 1), (1, 0), (-1, 0), (0, -1), (0, .5), (.5, 0), (-.5, 0), (0, -.5)]


def samples(board, fills):
    for fp in board.footprints:
        if not fp.ref.startswith("C") or len(fp.pads) != 2 or fp.locked:
            continue
        a, c = fp.pads
        if a.kind != "smd" or c.kind != "smd" or a.net == c.net:
            continue
        layer = fp.side+".Cu"
        if layer not in a.layers or layer not in c.layers:
            continue
        wet = [pad_poly(fp, p, layer) for p in fp.pads]
        regions = [next((g for g in fills.get(p.net, {}).get(layer, ()) if g.covers(w)), None)
                   for p, w in zip(fp.pads, wet)]
        if any(g is None for g in regions):
            continue
        offsets = [(x, y) for x, y in OFFSETS if all(
            g.covers(translate(w, x, y)) for g, w in zip(regions, wet))]
        if offsets:
            yield fp, regions, wet, offsets


def window(pad, region, original, offsets):
    sites = [translate(original, x, y) for x, y in [(0, 0), *offsets]]
    clip = region.intersection(box(pad.x-4, pad.y-4, pad.x+4, pad.y+4))
    metal, = [g for g in sh.get_parts(clip) if all(g.covers(p) for p in sites)]
    outside = metal.difference(sh.union_all(sites).buffer(.05)).buffer(-.13)
    if outside.is_empty:
        raise ValueError("no space for test probes")

    def probe(pt):
        coords = sh.get_coordinates(outside)
        x, y = coords[np.linalg.norm(coords-[pt.x, pt.y], axis=1).argmax()]
        return box(x-.07, y-.07, x+.07, y+.07)

    a = probe(outside.representative_point())
    return metal, [a, probe(a.centroid)], sites


def test_cases():
    ac, _ = buck_spectrum(1.2, 3., .6, 64)
    return [([1.2, 0.], ac[:, 0], impedances(1.8e5*np.arange(1, 65),
             [ext, (.002, 2e-9, 10e-6)]), np.empty((64, 0)))
            for ext in [(.003, 1e-9, None), (.03, 150e-9, None), (.001, 67e-9, None)]]


def compare(windows, veto):
    d = np.array([[1, -1, 0], [0, -1, 1]])
    cases = test_cases()

    def make(m, w, h):
        return ContactSheet(m, w, pitch_mm=h, thickness_mm=.035)

    start = time.monotonic()
    banks = []
    for m, w, pads in windows:
        bank = SiteBank(make(m, w+[pads[0]], .2), 2, d, specific=5e-5)
        for j, p in enumerate(pads[1:], 1):
            bank.add_mask(j, p)
        banks.append(bank)
    setup = time.monotonic()-start
    poses = {j: [j or (None, 2)]*2 for j in range(len(windows[0][2]))}
    ranked = rank_poses(banks, poses, 0, cases)
    prediction = {j: v["prediction"].delta["loss"] for j, v in ranked.items()}
    screened = time.monotonic()
    direct = []
    for j in poses:
        r = sum(resistance(make(m, w+[pads[j]], .125), d, groups=[0, 1, 2],
                           specific=5e-5, leads=0.)[0] for m, w, pads in windows)
        direct.append(max(solve(r, *case).loss_W for case in cases))
    return dict(predicted_W=prediction, direct_W=direct, first=next(iter(ranked)),
                guarded=min((j for j in poses if not veto[j]), key=prediction.get),
                setup_s=setup, rank_s=screened-start-setup, direct_s=time.monotonic()-screened)


def run(path):
    board = load(path)
    fills = fills_of(path)
    permissions = assembly.permissions(board, path)
    for fp, regions, wet, offsets in samples(board, fills):
        row = dict(ref=fp.ref, offsets_mm=[(0, 0), *offsets], verified=False)
        try:
            windows = [window(p, g, w, offsets) for p, g, w in zip(fp.pads, regions, wet)]
            guard = translations(board, fills, fp, offsets, permissions=permissions)
            row["veto"] = [(), *guard.values()]
            row.update(compare(windows, row["veto"]))
        except (ValueError, RuntimeError, ArithmeticError, sh.errors.GEOSException) as exc:
            row["unsupported"] = str(exc)
        yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board")
    for row in run(parser.parse_args().board):
        print(json.dumps(row), flush=True)
