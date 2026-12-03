# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam's part identity table (haslam/src/haslam/circuit/part_kinds.json) from the datasheet library
(datasheet_prompt.md): for each identified part whose library kind names one IC subtype, the part-number
pattern, the subtype, the manufacturer and the datasheet. haslam.circuit.roles reads it before its name
patterns: a datasheet that identifies the part outranks a part-number prefix that several vendors share
('XC6206' is a Torex LDO, not a Xilinx FPGA).

    python build_part_kinds.py [LIBRARY] [--table haslam/src/haslam/circuit/part_kinds.json]
"""
import argparse
import glob
import json
import os
import re
import sys

# library kind -> haslam IC subtype. Library kinds that span several subtypes ('driver': LED, gate and motor
# drivers; 'amplifier'; 'other') or that are not ICs ('module', 'mosfet', 'diode') are left out
SUBTYPE = {"linear_regulator": "regulator_linear", "switching_regulator": "regulator_switching",
           "charger": "charger", "load_switch": "load_switch", "mcu": "mcu"}


def pattern(f):
    """The facts file's part-number regex, checked against its own query (as build_part_table.entry), or None."""
    pat = f.get("match") or re.escape(f.get("part") or "")
    try:
        if not pat or not re.search(pat, f.get("query") or "", re.I):
            pat = re.escape(f.get("part") or f.get("query") or "")
    except re.error:
        return None
    return re.sub(r"\$$", r"\\b", pat) or None


def entry(f):
    """A table entry for one facts file, or None."""
    if not f.get("identified") or f.get("kind") not in SUBTYPE:
        return None
    pat = pattern(f)
    if not pat:
        return None
    ds = f.get("datasheet") or {}
    return dict(match=pat, part=f.get("part") or f.get("query"), subtype=SUBTYPE[f["kind"]], library_kind=f["kind"],
                source=f"{f.get('manufacturer') or ''} {f.get('part') or f.get('query')} datasheet {ds.get('url') or ''}".strip())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("library", nargs="?", default=os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets"))
    ap.add_argument("--table", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                                                   "haslam", "src", "haslam", "circuit", "part_kinds.json"))
    a = ap.parse_args(argv)
    lib = os.path.expanduser(a.library)
    out, seen = [], set()
    for p in sorted(glob.glob(f"{lib}/facts/*.json")):
        e = entry(json.load(open(p)))
        if e and e["match"].lower() not in seen:
            seen.add(e["match"].lower())
            out.append(e)
    doc = ("Part identities from the datasheet library (tools/research/physics/build_part_kinds.py): match is a "
           "case-insensitive part-number regex (haslam.excite.beliefs.match_rank rules), subtype the haslam IC subtype "
           "the datasheet states. Generated; edit the library, not this file.")
    with open(a.table, "w") as fh:
        json.dump({"_doc": doc, "parts": out}, fh, indent=1)
        fh.write("\n")
    print(f"part identities: {len(out)} from the datasheet library -> {a.table}")


if __name__ == "__main__":
    sys.exit(main())
