# SPDX-License-Identifier: GPL-3.0-or-later
"""Neutral R9 rerouting. Run with the full HaslamPCB campaign environment."""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import time

from haslam.board.kicad_file import load
from haslam.stage import mechanics


def save(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+"\n", encoding="utf8")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def sidecars(src, dst):
    for ext in (".kicad_pro", ".kicad_dru"):
        if src.with_suffix(ext).exists():
            shutil.copyfile(src.with_suffix(ext), dst.with_suffix(ext))


def free_parts(board, anchors):
    """Match mechanical anchor identities, including isolated UUID-keyed hardware."""
    return [f for key, f in mechanics._parts(board).items() if key not in anchors]


def reset(source, data):
    """Generate the common mechanical job, including the original project's rules."""
    data.mkdir(parents=True, exist_ok=True)
    human, start = (data/(name+".kicad_pcb") for name in ("human", "start"))
    if start.exists():
        raise ValueError("choose an empty destination")
    shutil.copyfile(source, human)
    sidecars(source, human)
    sidecars(source, data/"reference.kicad_pcb")
    anchors = mechanics.prepare(human, start)
    board = load(start)
    free = free_parts(board, anchors)
    if len({(f.x, f.y) for f in free}) != 1 or any(f.locked or abs(f.rot)>1e-6 for f in free):
        raise ValueError("movable component not reset to neutral orientation at the common center")
    if set(anchors) != set(mechanics.anchor_parts(board)):
        raise ValueError("undeclared lock")
    save(data/"fixed.json", anchors)
    plane = mechanics.reference_plane(start)
    board = load(start)
    if board.tracks or board.vias:
        raise ValueError("starting board contains copper from reference")
    save(data/"reset.json", dict(original=digest(source), start=digest(start),
                                 fixed=anchors, free=sorted(f.ref for f in free),
                                 keepouts=len(board.keepouts), zones=len(board.zones),
                                 assumptions=["Retain footprint side.",
                                              "Keep externally accessible and explicitly locked parts.",
                                              ("One new back ground polygon from outline only."
                                               if plane=="B.Cu" else
                                               f"New ground on {plane} from outline and terminal sides only.")]))


def run(directory, stage, args, timeout):
    t0 = time.monotonic()
    with (directory/(stage+".log")).open("w") as log:
        try:
            code = subprocess.run([sys.executable,"-m",*map(str,args)], stdout=log, stderr=log,
                                  timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            code = None
    result = dict(exit=code, seconds=time.monotonic()-t0, timeout=timeout,
                  command=[Path(v).name if isinstance(v, Path) else v for v in args])
    save(directory/(stage+"-time.json"), result)
    return code


def prepare(data, seed, place_seconds=25, route_seconds=95, retry_timeout=False):
    folder = data/str(seed)
    if retry_timeout:
        if (folder/"placed.kicad_pcb").exists() or (folder/"routed.kicad_pcb").exists():
            raise ValueError("retry only interrupted placements before any output")
        if json.loads((folder/"place-time.json").read_text())["exit"] is not None:
            raise ValueError("first placement did not time out")
        folder.rename(folder.with_name(str(seed)+"-timeout"))
    folder.mkdir(exist_ok=False)
    start = data/"start.kicad_pcb"
    placed = folder/"placed.kicad_pcb"
    routed = folder/"routed.kicad_pcb"
    pc = run(folder, "place", ["haslam.cli", "place", start, placed, "--seed", str(seed),
                               "--time", str(place_seconds), "--workers", "1", "--fix-class",
                               "connectors,mounting,user", "--no-physics", "--recheck", "off",
                               "--report", folder/"place.json"], place_seconds+360)
    rc = None
    if placed.is_file():
        sidecars(start, placed)
        rc = run(folder, "route", ["haslam.route.cli", "route", placed, routed, "--seed", str(seed),
                                  "--time", str(route_seconds), "--rounds", "2", "--no-finish",
                                  "--recheck", "off", "--report", folder/"route.json"], route_seconds+360)
        if routed.is_file():
            sidecars(start, routed)
    print(data.name, seed, "place", pc, "route", rc, "wrote", routed.is_file(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("data", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", default=[9031,9173])
    parser.add_argument("--parallel", type=int, default=1)
    args = parser.parse_args()
    reset(args.source, args.data)
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        list(pool.map(lambda seed: prepare(args.data, seed), args.seeds))


if __name__ == "__main__":
    main()
