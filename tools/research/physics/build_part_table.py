# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam's part table (haslam/src/haslam/excite/parts.json) from the datasheet library (datasheet_prompt.md):
for regulators, converters and power switches, the values the evaluator's cell model reads, each with
its datasheet and page; current ratings (a converter's I_out max, a switch's I_D or a rectifier's I_F max: the
default operating load, haslam.excite.loads) and a processor's or module's supply current (I_supply_A: the DC
band's load, haslam.excite.dc). Only values datasheet_check.py verified on their cited page are used; entries
written by hand (without "from_library") are kept as they are. A facts file's `match` regex is a model's work from
a datasheet, so one outside haslam.excite.beliefs.match_problem's limits (too broad, unbounded) is refused and the
part number used instead.

    python build_part_table.py [LIBRARY] [--table haslam/src/haslam/excite/parts.json] [--add-only K1,K2]

--add-only: keep every existing entry's data as it is and add only these fields (to the entry with the same match,
else as a new entry holding only them): a table change limited to the fields a change needs, whatever else the
library learned since the table was built.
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
# current ratings (one value: the typical where the datasheet gives one, else its max, else its min) by kind
RATINGS = {"switching_regulator": {"I_out_max_A": "I_out_max_A"}, "charger": {"I_out_max_A": "I_out_max_A"},
           "mosfet": {"I_d_max_A": "I_d_max_A"}, "diode": {"I_f_max_A": "I_f_max_A"}}
# a consumer's supply current: [typ / 3, typ, max] (max only where it is at most 10 x typ: a driver's "max" can be its
# load's current), else [typ / 3, typ, 3 typ], the DC band's class-band width around the datasheet's typical
SUPPLY_KINDS = ("mcu", "module")


def entry(f):
    """A part table entry for one facts file, or None (nothing verified that the cell model reads)."""
    kind = f.get("kind")
    if not f.get("identified") or kind not in KINDS + tuple(RATINGS) + SUPPLY_KINDS:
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
    data, cites, per = {}, [], {}
    vals = f.get("values") or {}
    for k, name in (FIELDS if kind in KINDS else {}).items():
        v = vals.get(k)
        if not isinstance(v, dict) or not v.get("verified") or name in data:
            continue
        nums = [v.get(x) for x in ("min", "typ", "max") if isinstance(v.get(x), (int, float))]
        if not nums:
            continue
        data[name] = nums[0] if len(nums) == 1 else [min(nums), max(nums)]
        cites.append(f"{k} p.{v.get('page')}")
    for k, name in RATINGS.get(kind, {}).items():
        v = vals.get(k)
        x = next((v.get(c) for c in ("typ", "max", "min") if isinstance(v, dict) and v.get("verified")
                  and isinstance(v.get(c), (int, float)) and v.get(c) > 0), None)
        if x is not None:
            data[name] = x
            cites.append(f"{k} p.{v.get('page')}")
            per[name] = cites[-1]
    t, m = vals.get("I_supply_typ_A"), vals.get("I_supply_max_A")
    if kind in SUPPLY_KINDS and isinstance(t, dict) and t.get("verified") and isinstance(t.get("typ"), (int, float)) \
            and t["typ"] > 0:
        typ = t["typ"]
        mx = m.get("max") if isinstance(m, dict) and m.get("verified") and isinstance(m.get("max"), (int, float)) else None
        data["I_supply_A"] = [typ / 3, typ, mx if mx and typ <= mx <= 10 * typ else 3 * typ]
        cites.append(f"I_supply_typ_A p.{t.get('page')}" + (f", I_supply_max_A p.{m.get('page')}" if mx and typ <= mx <= 10 * typ else ""))
        per["I_supply_A"] = cites[-1]
    if not data:
        return None
    return dict(match=pat, data=data, cites=per, from_library=os.path.basename(ds.get("pdf") or "") or True,
                source=f"{f.get('manufacturer') or ''} {f.get('part') or f.get('query')} datasheet "
                       f"{ds.get('url') or ''} ({'; '.join(cites)})".strip())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("library", nargs="?", default=os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets"))
    ap.add_argument("--add-only", default="", help="comma-separated fields: add only these (module docstring)")
    ap.add_argument("--table", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                                                   "haslam", "src", "haslam", "excite", "parts.json"))
    a = ap.parse_args(argv)
    lib = os.path.expanduser(a.library)
    table = json.load(open(a.table))
    new = [e for e in (entry(json.load(open(p))) for p in sorted(glob.glob(f"{lib}/facts/*.json"))) if e]
    if a.add_only:
        only = set(a.add_only.split(","))
        old = table.get("parts", [])
        by = {e["match"].lower(): e for e in old}
        added = 0
        for e in new:
            d = {k: v for k, v in e["data"].items() if k in only}
            if not d:
                continue
            o = by.get(e["match"].lower())
            if o is None:
                o = {k: v for k, v in e.items() if k != "cites"}
                o["data"] = d
                old.append(o)
                by[e["match"].lower()] = o
            else:
                d = {k: v for k, v in d.items() if k not in o["data"]}
                if not d:
                    continue
                o["data"].update(d)
                o["source"] = o.get("source", "") + f" (+ {'; '.join(e['cites'][k] for k in sorted(d))})"
            added += 1
        table["parts"] = old
        with open(a.table, "w") as fh:
            json.dump(table, fh, indent=1)
            fh.write("\n")
        print(f"part table: {added} library entries gave {', '.join(sorted(only))} -> {a.table}")
        return 0
    for e in new:
        e.pop("cites", None)
    keep = [e for e in table.get("parts", []) if not e.get("from_library")]
    seen = {e["match"].lower() for e in keep}
    new = [e for e in new if e["match"].lower() not in seen]
    table["parts"] = keep + new
    with open(a.table, "w") as fh:
        json.dump(table, fh, indent=1)
        fh.write("\n")
    print(f"part table: {len(keep)} hand-written + {len(new)} from the datasheet library -> {a.table}")


if __name__ == "__main__":
    sys.exit(main())
