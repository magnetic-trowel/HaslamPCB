#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the value fields of a folder of boards hold: python tools/research/parts/value_fields.py BOARDS [--jobs N]

BOARDS holds <board>/board.kicad_pcb. Printed, for resistors, capacitors, inductors, beads and crystals by their reference:
1. fields that are digits only: parts by the number of significant digits, and those that are no value (haslam.circuit.values.order_number);
2. the 5 %, 50 % and 95 % values written with a unit, by body, one value counted once per board: haslam.circuit.values.CLASS_VALUES;
3. the readings outside what parts of the kind have, which show the parser's faults.
The board files are read by text, not loaded."""
import argparse
import collections
import re
import statistics
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "haslam" / "src"))
from haslam.circuit import capacitors, values as V  # noqa: E402

TOKEN = r'(?:"((?:[^"\\]|\\.)*)"|([^\s()"]+))'
FOOTPRINT = re.compile(r"\n\s*\((?:footprint|module)\s+" + TOKEN)
REFERENCE = re.compile(r'\((?:fp_text reference|property "Reference")\s+' + TOKEN)
VALUE = re.compile(r'\((?:fp_text value|property "Value")\s+' + TOKEN)
KINDS = {"R": ("resistance", V.resistance, (1e-4, 1e9)), "C": ("capacitance", V.capacitance, (5e-14, 1e-2)),
         "L": ("inductance", V.inductance, (1e-10, 0.05)), "FB": ("impedance", None, None), "Y": ("frequency", V.frequency, (1e4, 1e9))}
OHM = re.compile(r"(?<![\d.])" + V.NUM + r"\s*(?:R|ohm|Ω)", re.I)


def fields(path):
    """[(kind, value, footprint)] of a board's passive parts."""
    text = path.read_text(errors="replace")
    at = [m.start() for m in FOOTPRINT.finditer(text)] + [len(text)]
    word = lambda m: (m.group(1) or m.group(2) or "") if m else ""
    out = []
    for a, b in zip(at, at[1:]):
        block = text[a:b]
        m = re.match(r"(R|C|L|FB|Y)\d", word(REFERENCE.search(block)))
        if m:
            out.append((m.group(1), word(VALUE.search(block)), word(FOOTPRINT.match(block))))
    return out


def body(kind, lib):
    p = V.package(lib)
    rows = V.CLASS_VALUES[KINDS[kind][0]]
    key = "polar" if kind == "C" and capacitors.of("", lib).polarized else "tht" if p.through_hole else p.size or ""
    return key if key in rows else ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("boards", type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    paths = sorted(a.boards.glob("*/board.kicad_pcb"))
    bare, wrong, seen, odd = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter), collections.defaultdict(list), set()
    with Pool(a.jobs) as pool:
        for rows in pool.imap_unordered(fields, paths, chunksize=16):
            once = set()
            for kind, value, lib in rows:
                quantity, read, limits = KINDS[kind]
                if value.strip().isdigit():
                    bare[kind][len(value.strip().strip("0")), len(value.strip())] += 1
                if V.order_number(value, "inductance" if quantity == "impedance" else quantity):
                    wrong[kind][value] += 1
                if not re.search(r"[A-Za-zµμΩ]", value):
                    continue
                m = OHM.search(value) if read is None else None
                x = float(m.group(1)) if m else read(value) if read else None
                if x and limits and not limits[0] <= x <= limits[1]:
                    odd.add((kind, value, x))
                elif x and (kind, body(kind, lib), x) not in once:
                    once.add((kind, body(kind, lib), x))
                    seen[kind, body(kind, lib)].append(x)
    print(f"{len(paths)} boards")
    for kind in KINDS:
        n = sum(bare[kind].values())
        print(f"{kind}: {n} fields of digits only; by (significant digits, length) " + ", ".join(f"{k}: {v}" for k, v in sorted(bare[kind].items())))
        print(f"   no value: {sum(wrong[kind].values())} parts, " + ", ".join(f"{v!r} x{c}" for v, c in wrong[kind].most_common(12)))
    for (kind, key), xs in sorted(seen.items()):
        if len(xs) > 20:
            q = statistics.quantiles(xs, n=20, method="inclusive")
            print(f"{kind} {key or 'other'}: {len(xs)} values, {q[0]:.3g} .. {q[9]:.3g} .. {q[18]:.3g}")
    for row in sorted(odd):
        print("outside:", *row)


if __name__ == "__main__":
    main()
