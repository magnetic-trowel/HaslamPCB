# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict paired edit diagnostics. Never rerank a frozen menu or award primary credit."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import balance12 as b
import contact12 as c
import split12 as s
from warm12 import g, l, plain

AXES = ("dc_W", "max_drop_V")
DIRECTIONS = ("lower", "higher", "overlap", "equal", "reversal", "same", "missing", "held")


def alias(row):
    # A case binds the electrical scenario. Two seeds can reuse the same
    # choice label for distinct artifacts, or the same file on both seeds.
    return row["arm"], row["id"], row["case"], row["seed"], row["job"]


def direction(a, b, same):
    if not a or not b or set(a) != set(b):
        return "missing"
    if same:
        assert a == b
        return "same"
    result = c.s.compare_axis(a, b)
    return "missing" if result == "unavailable" else result


def contact_record(run, folder, item):
    """Verify the entire extra sweep before using an additional measurement."""
    job = item["job"]
    path = folder / (job + ".json")
    if not path.is_file():
        return None
    dcfile = run / job / "dc.json"
    old = g.readpacket(dcfile)
    row = g.readpacket(path)
    assert old["job"] == row["job"] == job and row["board"] == item["board"]
    assert row["original"] == l.sha(dcfile) and row["program"] == l.sha(c.__file__)
    assert row["prior_complete"] == old["result"]["complete"] == item["fv_complete"]
    check = plain(c.merge(old["result"], row["sweep"]))
    assert row["supplement"] == check
    return check


def fv(item, replacement):
    if replacement:
        return replacement["pitches_mm"], replacement.get("metrics", {})
    return item["fv_mm"], item["fv"] if item.get("fv_complete") else {}


def fields(run, item, scope):
    """Require both archived electromagnetic grids. Never use a lone field solution."""
    job = item["job"]
    mm = item["measurements"].get(scope, {}).get("probe_mm", [])
    if len(set(mm)) != 2:
        return None
    packets = [g.readpacket(run / job / f"probe-{pitch}.json") for pitch in mm]
    if not all("terminal" in q for q in packets):
        return None
    assert [q["pitch_mm"] for q in packets] == mm
    assert all(q["binding"]["job"] == job for q in packets)
    assert len({q["mesh_sha256"] for q in packets}) == 2
    a, z = packets
    assert all(a[t] == z[t] for t in ("inputs", "window_mm", "stackup"))
    dc = [q["terminal"]["dc"] for q in packets]
    values = dict(dc_W=c.s.interval([q["loss_W"] for q in dc]),
                  max_drop_V=c.s.interval([max(q["drop_V"].values()) for q in dc]))
    for axis in AXES:
        ref = item["measurements"][scope]["axes"].get(axis, {}).get("peec")
        if ref:
            assert ref == values[axis]
    return (mm, a["inputs"], a["window_mm"], a["stackup"]), values


def observations(run, item, reference, case, thermal, supplements, scope):
    same = item["artifact_sha"] == reference["artifact_sha"]
    names = ("original_fv", "contact_fv", "original_both", "contact_both")
    status = {f"{label}/{key}": "missing" for label in names for key in AXES}
    status.update(area="missing", split="missing")
    row = dict(board=item["board"], seed=item["seed"], arm=item["arm"], id=item["id"],
               baseline=case, reference=reference["id"], same=same, scope=scope, status=status)
    assert item["case"] == reference["case"]
    if not item["strict"] or not reference["strict"]:
        row["status"] = dict.fromkeys(status, "held")
        return row
    pair = item, reference
    joined = [fields(run, q, scope) for q in pair]
    extra = [supplements.get(q["job"]) for q in pair]
    if bool(extra[0]) != bool(extra[1]):
        raise ValueError("contact replacement covers only one side")
    row["contact_substitution"] = bool(extra[0])
    for name, logs in (("original", (None, None)), ("contact", extra)):
        (a, x), (d, y) = [fv(q, delta) for q, delta in zip(pair, logs)]
        if a != d or len(set(a)) != 2 or not x or not y:
            continue
        for axis in AXES:
            status[f"{name}_fv/{axis}"] = direction(x[axis], y[axis], same)
            if all(joined) and joined[0][0] == joined[1][0]:
                xa = dict(x[axis], peec=joined[0][1][axis])
                ya = dict(y[axis], peec=joined[1][1][axis])
                status[f"{name}_both/{axis}"] = direction(xa, ya, same)
    for label, records in thermal.items():
        u, v = [records[alias(q)] for q in pair]
        result = b.compare(u, v, scope)
        if result is not None:
            status[label] = result["direction"]
    return row


def cohort(run, area, split, contacts, arms):
    primary = g.readpacket(run / "judgments.json")
    stable = g.readpacket(area)
    assert (stable["primary"], stable["fieldplan"]) == (primary["manifest"], primary["fieldplan"])
    assert stable["code"] == b.w.code()
    replacement = stable
    if split.exists():
        replacement = g.readpacket(split)
        assert replacement["preceding_summary"] == l.sha(area) and replacement["split"] == l.sha(s.__file__)
    thermal = {}
    for label, dataset in (("area", stable), ("split", replacement)):
        records = {}
        for item, obs in zip(primary["records"], dataset["records"], strict=True):
            assert all(item[k] == obs[k] for k in ("arm","id","seed","board","job","strict","chosen"))
            assert item["artifact_sha"] == obs["artifact"]
            assert alias(item) not in records
            records[alias(item)] = obs
        thermal[label] = records
    cases = defaultdict(list)
    supplements = {}
    for item in primary["records"]:
        cases[item["board"], item["seed"]].append(item)
        if item["strict"] and item["job"] not in supplements:
            supplements[item["job"]] = contact_record(run, contacts, item)
    for group in cases.values():
        inputs = [q for q in group if q["id"] == "input"]
        if not inputs or len({q["artifact_sha"] for q in inputs}) != 1:
            raise ValueError("missing or mismatched input")
        if len({q["strict"] for q in inputs}) != 1:
            raise ValueError("inconsistent input gate")
        chosen = {q["arm"]:q for q in group if q["chosen"]}
        if set(chosen) != set(arms) or len(chosen) != sum(q["chosen"] for q in group):
            raise ValueError("provide one locked selection per expected arm, including retained inputs")
        for q in chosen.values():
            yield observations(run,q,inputs[0],"input",thermal,supplements,"all")
            if q["arm"] != "control":
                yield observations(run,q,chosen["control"],"control",thermal,supplements,"nominated")


def summarize(rows):
    pairs = defaultdict(list)
    seen = set()
    for row in rows:
        key = row["board"], row["seed"], row["arm"], row["baseline"]
        if key in seen:
            raise ValueError("duplicate case across cohorts")
        seen.add(key)
        pairs[row["baseline"],row["arm"]].append(row)
    totals = []
    for (ref,arm), group in sorted(pairs.items()):
        axes = {}
        for axis in sorted(group[0]["status"]):
            freqs = Counter(q["status"][axis] for q in group)
            assert freqs.keys() <= set(DIRECTIONS)
            axes[axis] = {k:freqs[k] for k in DIRECTIONS}
        totals.append(dict(baseline=ref,arm=arm,count=len(group),unchanged=sum(q["same"] for q in group),
                           directions=axes))
    return totals


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    for k in ("root","area","split","contacts","output"):
        parser.add_argument(k,type=Path)
    parser.add_argument("batches",nargs="+")
    parser.add_argument("--arms",nargs="+",default=["control","deterministic","guided","hybrid"])
    a=parser.parse_args()
    rows=[]
    for n in a.batches:
        f=n+"-balance.json"
        rows.extend(cohort(a.root/n,a.area/f,a.split/f,a.contacts/n,a.arms))
    totals=summarize(rows)
    g.save(a.output,dict(program=l.sha(__file__), precedence="diagnostic only", records=rows, totals=totals))
    for q in totals:
        print(q["arm"],"vs",q["baseline"],q["count"],"unchanged",q["unchanged"])
