# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam's part table (haslam/src/haslam/excite/parts.json) from the datasheet library (datasheet_prompt.md):
for regulators, converters and power switches, the values the evaluator's cell model reads, each with
its datasheet and page. Only values datasheet_check.py verified on their cited page are used; entries
written by hand (without "from_library") are kept as they are. A facts file's `match` regex is a model's work from
a datasheet, so one outside haslam.excite.beliefs.match_problem's limits (too broad, unbounded) is refused and the
part number used instead.

    python build_part_table.py [LIBRARY] [--table haslam/src/haslam/excite/parts.json]
"""
import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "haslam", "src"))
from haslam.excite.beliefs import match_problem  # noqa: E402  the rule the committed table is tested against

# library value name -> part table name (the names haslam.excite.params reads)
FIELDS = {"f_sw_Hz": "f_sw_Hz", "R_on_high_ohm": "r_on_ohm", "R_ds_on_ohm": "r_on_ohm", "V_sw_max_V": "v_sw_max_V",
          "C_oss_F": "c_sw_F"}
KINDS = ("switching_regulator", "charger", "mosfet", "driver", "load_switch")


def entry(f):
    """A part table entry for one facts file, or None (nothing verified that the cell model reads)."""
    if not f.get("identified") or f.get("kind") not in KINDS:
        return None
    q, pat = f.get("query") or "", f.get("match") or ""
    why = pat and match_problem(pat)        # checked before it runs: a model wrote it from a datasheet
    if why:
        print(f"{f.get('part') or q}: match {pat!r} refused ({why}); using the part number", file=sys.stderr)
    if not pat or why or not re.search(pat, q, re.I):
        pat = re.escape(f.get("part") or q)     # no regex, a refused one or one that misses its own query
    pat = re.sub(r"\$$", r"\\b", pat)       # haslam matches "value lib_id": the value is not the whole text
    if not pat or match_problem(pat):       # a part number too short to name one part
        return None
    ds = f.get("datasheet") or {}
    data, cites = {}, []
    for k, name in FIELDS.items():
        v = (f.get("values") or {}).get(k)
        if not isinstance(v, dict) or not v.get("verified") or name in data:
            continue
        nums = [v.get(x) for x in ("min", "typ", "max") if isinstance(v.get(x), (int, float))]
        if not nums:
            continue
        data[name] = nums[0] if len(nums) == 1 else [min(nums), max(nums)]
        cites.append(f"{k} p.{v.get('page')}")
    if not data:
        return None
    return dict(match=pat, data=data, from_library=os.path.basename(ds.get("pdf") or "") or True,
                source=f"{f.get('manufacturer') or ''} {f.get('part') or f.get('query')} datasheet "
                       f"{ds.get('url') or ''} ({'; '.join(cites)})".strip())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("library", nargs="?", default=os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets"))
    ap.add_argument("--table", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                                                   "haslam", "src", "haslam", "excite", "parts.json"))
    a = ap.parse_args(argv)
    lib = os.path.expanduser(a.library)
    table = json.load(open(a.table))
    keep = [e for e in table.get("parts", []) if not e.get("from_library")]
    new = [e for e in (entry(json.load(open(p))) for p in sorted(glob.glob(f"{lib}/facts/*.json"))) if e]
    seen = {e["match"].lower() for e in keep}
    new = [e for e in new if e["match"].lower() not in seen]
    table["parts"] = keep + new
    with open(a.table, "w") as fh:
        json.dump(table, fh, indent=1)
        fh.write("\n")
    print(f"part table: {len(keep)} hand-written + {len(new)} from the datasheet library -> {a.table}")


if __name__ == "__main__":
    sys.exit(main())
