# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the installed finite-ring reviewer's three signed tap samples against FV8.

Read a tap_replay8 archive. Use the same native host copies as sense8 and
the same prescribed currents, meshes and grid phases for the Cartesian check.
"""
import argparse
from itertools import combinations
import math
from pathlib import Path
import time

from haslam.review import __version__, dc
from haslam.review.fills import read_saved_copper
import fv8
from annulus_verify8 import finite_sheets
from sense8 import (CASES, PITCHES, cases, digest, direction, finite_element, magnitude, polarity,
                    read, require, write)


def installed(info, portfolio, report, replay):
    key, choice = info["key"], info["choice"]
    sense = {info["label"]:{k:info[k] for k in ("net","positive","negative")}}
    row = report["records"][choice]
    axis = "sense_V/"+info["label"]
    signed = row["signed"][axis]
    check = row["confirmation"]
    require(not report["unresolved"] and not row["issues"] and not row["missing"]
            and not check["repeated"] and tuple(check["requested_mm"]) == PITCHES,
            "invalid or incomplete client comparison")
    require((replay["key"],replay["choice"]) == (key,choice)
            and row["board_sha256"] == replay["board_sha256"] == info["board_sha256"]
            and row["sense"] == portfolio["checks"]["sense"] == sense
            and portfolio["loads"][info["net"]] == info["injection_A"], "client input mismatch")
    require(len(signed) == len(PITCHES) and all(math.isfinite(x) for x in signed)
            and signed == replay["signed_V"] and list(map(abs,signed)) == row["samples"][axis],
            "client sample mismatch")
    return signed


def independent(source, info):
    saved, board = read_saved_copper(source, with_board=True)
    require(saved.board_sha256 == info["board_sha256"] and not saved.warnings, "invalid geometry")
    net, drive = info["net"], info["injection_A"]
    pair = info["positive"],info["negative"]
    sheets, links = fv8.net_model(saved, board, net, {pair[0]:0.,pair[1]:0.,**drive})
    sheets = finite_sheets(sheets,board,net)
    samples = []
    for h in CASES[info["key"]][-1]:
        for phase in fv8.PHASES:
            r = fv8.transfer(sheets,drive,pair,h,links=links,phase=phase)
            signed = r["port_V"][pair[0]] - r["port_V"][pair[1]]
            require(r["sense_V"] == signed and math.isfinite(signed), "invalid FV offset")
            samples.append(dict(r,signed_V=signed,reverse_V=r["reverse_ohm"]*r["active_A"]))
    return samples, sum(v.net == net for v in board.vias)


def fields(source, info, signed):
    """Read the pad field separately from the installed client's reports."""
    snapshot = dc.Snapshot(source)
    require(snapshot.saved.board_sha256 == info["board_sha256"], "field input mismatch")
    taps = info["positive"], info["negative"]
    rows = []
    for pitch,observed in zip(PITCHES,signed,strict=True):
        r = finite_element(snapshot,info["net"],info["injection_A"],taps,pitch)
        r["client_minus_field_V"] = observed-r["signed_V"]
        require(abs(r["client_minus_field_V"]) <= 1e-14, "inconsistent client and pad field")
        require(all(p["mesh_sha256"] != r["mesh_sha256"] for p in rows),"repeated field mesh")
        rows.append(r)
    return rows


def collect(root, client, out, *, field=False):
    out.mkdir(parents=True)
    start, cpu = time.perf_counter(), time.process_time()
    replay = read(client/"replay.json")["records"]
    index = {(r["key"],r["choice"]):r for r in replay}
    require(len(index) == len(replay) == len(CASES)*3, "duplicate or incomplete client data")
    records = []
    for info,source,_,_ in cases(root):
        key, choice = info["key"],info["choice"]
        folder = client/key
        result = folder/"taps.json"
        signed = installed(info,read(folder/"taps-portfolio.json"),read(result),index[key,choice])
        row = dict(info,client_sha256=digest(result),pitches_mm=PITCHES,signed_V=signed)
        if field:
            row["fem"] = fields(source, info, signed)
        else:
            row["fv"],row["via_count"] = independent(source,info)
        write(out/(key+"-"+choice+".json"),row)
        records.append(row)
        print(key,choice,round(time.perf_counter()-start,2),flush=True)
    write(out/"records.json", records)
    write(out/"run.json", dict(wall_s=time.perf_counter()-start, cpu_s=time.process_time()-cpu,
                                version=__version__, method="pad_field" if field else "fv",
                                dc_sha256=digest(Path(dc.__file__)), fv_sha256=digest(Path(fv8.__file__)),
                                client_sha256=digest(client/"replay.json")))
    return records


def score(records):
    stats, views, pairs = [], {}, []
    for r in records:
        fem = r["signed_V"]
        fv = [v["signed_V"] for v in r["fv"]]
        fine = math.fsum(fv[-2:])/2
        v = dict(client=fem, first_two=fem[:2], last_two=fem[1:], fv=fv, envelope=fem+fv)
        views[r["key"],r["choice"]] = v
        stats.append(dict(key=r["key"],choice=r["choice"],fv_finest_mean_V=fine,
                          fv_phase_span_V=abs(fv[-1]-fv[-2]),
                          fv_pitch_change_V=fine-math.fsum(fv[:2])/2,
                          fem_minus_fv_V=[s-fine for s in fem],
                          signs={k:polarity(a) for k,a in v.items()}))
    require(len(views) == len(records) == len(CASES)*3, "incomplete sense comparison")
    for key in CASES:
        for x,y in combinations(("input","trial-01","trial-02"),2):
            a,b = views[key,x],views[key,y]
            row = dict(key=key,before=x,after=y)
            for method in a:
                row[method] = dict(signed=direction(a[method],b[method]),
                                   magnitude=direction(magnitude(a[method]),magnitude(b[method])))
            pairs.append(row)
    return stats,pairs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path,help="R8 archive with host8 and data")
    parser.add_argument("client",type=Path,help="installed tap_replay8 outputs")
    parser.add_argument("out",type=Path)
    parser.add_argument("--fields",action="store_true",help="instead verify direct pad voltages and reciprocity")
    args = parser.parse_args()
    records = collect(args.root,args.client,args.out,field=args.fields)
    if not args.fields:
        values, changes = score(records)
        write(args.out/"summary.json",values)
        write(args.out/"pairs.json",changes)
