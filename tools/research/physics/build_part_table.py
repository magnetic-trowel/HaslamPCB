# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam's board records (haslam/src/haslam/parts/board/*.json, docs/topics/data/parts-library.md#board-records) from the
datasheet library (datasheet_prompt.md): one record per facts file that states something the board physics reads
(haslam.parts.board.facts). Only values datasheet_check.py verified on their cited page are used; records written by hand
(without `library`) are kept as they are. A facts file's `match` regex is a model's work from a datasheet, so one outside
haslam.parts.library.match_problem's limits (too broad, unbounded) is refused and the part number used instead.

    python build_part_table.py [LIBRARY] [--out haslam/src/haslam/parts/board] [--add-only K1,K2]

--add-only: keep every existing record's values as they are and add only these evaluator facts (I_supply_A, ...: to the
record with the same match, else as a new record holding only what they come from): a change limited to the facts a change
needs, whatever else the library learned since the records were made.
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "haslam", "src"))
from haslam.parts import board, library  # noqa: E402
from haslam.parts.library import match_problem  # noqa: E402  the rule every record is checked against

# library value name -> (record name, factor). tj_limit_C, not tj_max_C: the library mixes absolute and operating limits
PARAMS = {"f_sw_Hz": ("clock_kHz", 1e-3), "R_on_high_ohm": ("switch_high_side_mohm", 1e3),
          "R_on_low_ohm": ("switch_low_side_mohm", 1e3), "R_ds_on_ohm": ("rds_on_mohm", 1e3),
          "V_sw_max_V": ("sw_abs_max_V", 1), "C_oss_F": ("coss_pF", 1e12), "Q_g_C": ("qg_nC", 1e9),
          "V_ds_max_V": ("vds_max_V", 1), "I_out_max_A": ("iout_max_A", 1), "I_d_max_A": ("id_A", 1),
          "I_f_max_A": ("if_avg_A", 1), "V_f_V": ("vf_V", 1), "V_rrm_V": ("vrrm_V", 1),
          "I_supply_typ_A": ("supply_A", 1), "I_supply_max_A": ("supply_max_A", 1), "V_supply_V": ("supply_V", 1),
          "V_in_max_V": ("vin_max_V", 1), "V_out_V": ("vout_V", 1), "I_q_A": ("quiescent_uA", 1e6),
          "T_j_max_C": ("tj_limit_C", 1), "theta_ja_C_W": ("theta_ja_K_W", 1), "theta_jc_C_W": ("theta_jc_K_W", 1),
          "theta_jb_C_W": ("theta_jb_K_W", 1)}
KINDS = {"switching_regulator": "controller", "charger": "charger", "mosfet": "mosfet", "driver": "driver",
         "load_switch": "load_switch", "diode": "diode", "mcu": "mcu", "module": "module"}
# evaluator fact -> the record names it comes from (--add-only)
FROM = {"I_supply_A": ("supply_A", "supply_max_A"), **{n: sum(g, ()) for n, g, *_ in board.SPANS}, **{n: (k,) for n, k, *_ in board.RATINGS}}


def pattern(f):
    """The record's match: the facts file's regex, else its part number; None when that names no single part."""
    q, pat = f.get("query") or "", f.get("match") or ""
    why = pat and match_problem(pat)        # checked before it runs: a model wrote it from a datasheet
    if why:
        print(f"{f.get('part') or q}: match {pat!r} refused ({why}); using the part number", file=sys.stderr)
    if not pat or why or not re.search(pat, q, re.I):
        pat = re.escape(f.get("part") or q)     # no regex, a refused one or one that misses its own query
    pat = re.sub(r"\$$", r"\\b", pat)       # haslam matches "value lib_id": the value is not the whole text
    return None if not pat or match_problem(pat) else pat


_SWITCH_LIMIT = re.compile(r"not (?:the )?(?:output|load|LED)|no output[- ]current rating|^switch current \(peak\)|\bswitch current limit rating"
                           r"|this is the switch|main FET current limit", re.I)
_REFERENCE = re.compile(r"feedback|reference|\bV?FB\b|trip point|threshold", re.I)


def tidy(params):
    """The params with two readings of the datasheet library put right: a switch current limit filed as an output current
    becomes current_limit_A, and the feedback reference of an adjustable part filed as its output voltage reference_V."""
    out = {}
    for k, p in params.items():
        if k == "iout_max_A" and _SWITCH_LIMIT.search(p["cond"]):
            k = "current_limit_A"
        elif k == "vout_V" and p.get("typ", 9) < 1.4 and _REFERENCE.search(p["cond"]) and not re.search(r"\bfixed\b", p["cond"], re.I):
            k = "reference_V"
        out[k] = p
    return out


def record(f, retrieved):
    """A board record for one facts file, or None (nothing verified that the board physics reads)."""
    kind, pat = KINDS.get(f.get("kind")), None
    if not f.get("identified") or kind is None or (pat := pattern(f)) is None:
        return None
    ds, params = f.get("datasheet") or {}, {}
    for k, v in (f.get("values") or {}).items():
        if k not in PARAMS or not isinstance(v, dict) or not v.get("verified"):
            continue
        name, factor = PARAMS[k]
        nums = {n: v[n] if factor == 1 else float(f"{v[n] * factor:.12g}") for n in ("min", "typ", "max")
                if type(v.get(n)) in (int, float)}
        if not nums:
            continue
        put = dict(nums, cond=v.get("conditions") or "", src="ds",
                   loc=f"p. {v.get('page')}" + (f", {v['table']}" if v.get("table") else ""))
        if list(nums.values()) != sorted(nums.values()):        # a P-channel sheet's signs, a table read out of order
            put.update(zip(nums, sorted(nums.values())))
            put["note"] = "limits put in rising order"
        params[name] = put
    params = tidy(params)
    rec = dict(schema=library.SCHEMA, mpn=f.get("part") or f.get("query"), manufacturer=f.get("manufacturer") or "not stated",
               **{"class": kind}, status="board record", match=pat,
               library=os.path.basename(ds.get("pdf") or "") or "no copy kept",
               sources=[dict(id="ds", kind="datasheet", url=re.sub("^http://", "https://", ds.get("url") or ""),
                             revision=ds.get("revision") or ds.get("title") or "not stated", retrieved=retrieved,
                             **({"sha256": ds["sha256"]} if ds.get("sha256") else {}))],
               params=params, **({"notes": [f["notes"]]} if f.get("notes") else {}))
    return rec if board.facts(rec) else None


def only(rec, names):
    """The record with just the values the evaluator facts `names` come from, or None."""
    keep = {k for n in names if n in board.facts(rec) for k in FROM[n]}
    params = {k: p for k, p in rec["params"].items() if k in keep}
    return dict(rec, params=params) if params else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("library", nargs="?", default=os.environ.get("HASLAM_DATASHEETS", "~/haslam-datasheets"))
    ap.add_argument("--add-only", default="", help="comma-separated evaluator facts: add only these (module docstring)")
    ap.add_argument("--out", type=Path, default=board.ROOT)
    a = ap.parse_args(argv)
    names = [n for n in a.add_only.split(",") if n]
    old = board.records(a.out)
    by = {r["match"].lower(): p for p, r in old.items()}
    write, taken = {}, set()
    for p in sorted(glob.glob(f"{os.path.expanduser(a.library)}/facts/*.json")):
        with open(p) as fh:
            rec = record(json.load(fh), datetime.date.fromtimestamp(os.path.getmtime(p)).isoformat())
        if rec is None or rec["match"].lower() in taken:
            continue
        path = by.get(rec["match"].lower())
        if names:
            have = old.get(path)
            rec = only(rec, [n for n in names if have is None or n not in board.facts(have)])
            if rec is None:
                continue
            if have is not None:
                rec = dict(have, params={**rec["params"], **have["params"]})
        elif path is not None and "library" not in old[path]:
            continue
        elif path is not None:          # what was found out about the values since: kept while the values are still there
            kept = [x for x in old[path].get("ambiguities", []) if x["keys"] and set(x["keys"]) <= set(rec["params"])]
            rec.update({"ambiguities": kept} if kept else {})
        taken.add(rec["match"].lower())
        path = path or a.out / os.path.basename(p)
        bad = library.check(rec, path if path.parent.name == "board" else None)
        if bad:
            print(f"{path.name}: {'; '.join(bad)}", file=sys.stderr)
            continue
        write[path] = rec
    if not names:
        for p, r in old.items():
            if "library" in r and p not in write:
                p.unlink()
    a.out.mkdir(parents=True, exist_ok=True)
    for p, r in write.items():
        library.write(p, r)
    print(f"board records: {len(write)} written from the datasheet library, {len(board.records(a.out))} in all -> {a.out}")


if __name__ == "__main__":
    sys.exit(main())
