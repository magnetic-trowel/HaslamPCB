# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit a change of selector on an identical set of submitted designs.

Rebind every submitted file, edit request, parent and fixture before reusing
sealed solver receipts. Compare with both the previous vote on that menu
and the original independent control. A nominated alternative is never a
second vote. A second vote cannot be used to rescue primary outcomes.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import ballot10
import lock10 as lock
import matched10
import opportunities10
from run10 import independent
import score10


def key(row):
    return row["board"], row["seed"], row["arm"]


def menus(primary, replay, arms):
    """Require the entire original panel for each replayed arm."""
    for doc in (primary, replay):
        if lock.digest(doc["rows"]) != doc["manifest_sha256"]:
            raise ValueError("changed sealed input")
    if not arms or set(arms) != {r["arm"] for r in replay["rows"]}:
        raise ValueError("mismatched arms")
    original = [x for x in primary["rows"] if x["arm"] in arms]
    prior = {key(x)+(x["id"],):x for x in original}
    if len(prior) != len(original):
        raise ValueError("duplicate original label")
    groups = defaultdict(dict)
    for row in replay["rows"]:
        old = prior.pop(key(row)+(row["id"],), None)
        if old is None or old != dict(row, chosen=old["chosen"]):
            raise ValueError("changed menu or submission")
        if type(row["chosen"]) is not bool:
            raise ValueError("invalid vote")
        groups[key(row)][row["id"]] = row["chosen"]
    if prior:
        raise ValueError("omitted menu or submission")
    return groups


def one(rows):
    picked = [r for r in rows if r["chosen"]]
    if len(picked) != 1:
        raise ValueError("expected exactly one chosen submission per menu")
    return picked[0]


def contrast(candidate, reference):
    comp = score10.compare(candidate, reference)
    comp.update(reference_job=reference["job"], reference_id=reference["id"])
    if comp["both_clean"] and not comp.get("support_mismatch"):
        comp.update(median_delta=matched10.deltas(candidate["axes"], reference["axes"]),
                    subtotal_delta=matched10.deltas(candidate["projection"], reference["projection"]))
    return comp


def nominations(picks, key_text, menu, selected):
    if picks is None:
        return {}
    rec = picks[key_text]
    if (type(rec.get("eligible")) is not int or rec["eligible"] != len(menu)
            or rec.get("choice") != selected["id"]):
        raise ValueError("mismatched choice or menu size")
    labels = rec.get("alternatives", {})
    if not isinstance(labels, dict):
        raise ValueError("invalid nominations")
    out = {}
    for label, value in labels.items():
        if value is None:
            continue
        if not isinstance(value, str) or value not in menu:
            raise ValueError("nomination outside menu")
        out[label] = menu[value]
    return out


def describe(row):
    return {k:row[k] for k in ("id","job","strict","missing","artifact_sha256")}


def available_axes(menu, ref, previous, selected, suggested):
    """Identify separated improvements even if an unrelated axis is missing."""
    lower = defaultdict(set)
    axes = set(ref["axes"])
    for row in menu.values():
        axes.update(row["axes"])
        for axis, sign in score10.compare(row,ref)["direction"].items():
            if sign == "lower":
                lower[axis].add(row["artifact_sha256"])
    result = {}
    for axis in sorted(axes):
        offered = lower[axis]
        selected_lower = selected["artifact_sha256"] in offered
        retained = sorted(k for k,row in suggested.items() if row["artifact_sha256"] in offered)
        result[axis] = dict(lower=sorted(offered), previous=previous["artifact_sha256"] in offered,
                            primary=selected_lower, nominations=retained,
                            union=selected_lower or bool(retained))
    return result


def audit(report, primary, replay, reference, arms, picks=None):
    old = ballot10.paired(report,primary)
    votes = menus(primary,replay,arms)
    if reference in arms:
        raise ValueError("reference must be independent of replayed arms")
    ids = {k:"-".join(map(str,k)) for k in votes}
    if picks is not None and (len(set(ids.values())) != len(ids) or set(ids.values()) != set(picks)):
        raise ValueError("mismatched or ambiguous vote identifiers")
    records = []
    for where,choices in sorted(votes.items()):
        board,seed,arm = where
        base = one(old.get((board,seed,reference), []))
        previous = one(old[where])
        group = {q["id"]:dict(q,chosen=choices[q["id"]]) for q in old[where]}
        chosen = one(group.values())
        suggested = nominations(picks,ids[where],group,chosen)
        receipt = opportunities10.receipt(list(group.values()),base)
        peers = receipt["front"]
        rec = dict(board=board,seed=seed,arm=arm,case=chosen["case"],
                   selected=describe(chosen), previous=describe(previous),
                   reference=describe(base),
                   changed=previous["artifact_sha256"] != chosen["artifact_sha256"],
                   against_reference=contrast(chosen,base),
                   against_previous=contrast(chosen,previous),
                   opportunity=receipt, nominations={},
                   axis_support=available_axes(group,base,previous,chosen,suggested))
        for label,row in suggested.items():
            artifact = row["artifact_sha256"]
            rec["nominations"][label] = dict(
                **describe(row), same_artifact=artifact == chosen["artifact_sha256"],
                against_selection=contrast(row,chosen), against_reference=contrast(row,base),
                front_member=(artifact in peers["not_ruled_out"]
                              if artifact in peers["offered"] else None))
        records.append(rec)
    stats = {}
    for arm in sorted(arms):
        panel = [r for r in records if r["arm"] == arm]
        stats[arm] = dict(changed=sum(r["changed"] for r in panel),
                          labels=sum(r["opportunity"]["labels"] for r in panel),
                          **{k:matched10.counts([r[k] for r in panel])
                             for k in ("against_reference","against_previous")})
    return dict(reference=reference, primary_manifest=primary["manifest_sha256"],
                replay_manifest=replay["manifest_sha256"], scorer_sha256=lock.sha(score10.__file__),
                opportunity_sha256=lock.sha(opportunities10.__file__), audit_sha256=lock.sha(__file__),
                summary=stats, records=records)


def checked(path, sha):
    if lock.sha(path) != sha:
        raise ValueError("source digest mismatch")
    return lock.read(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary", type=Path)
    ap.add_argument("replay", type=Path)
    ap.add_argument("reference")
    ap.add_argument("output", type=Path)
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--picks", type=Path)
    ap.add_argument("--picks-sha256")
    args = ap.parse_args()
    independent()
    if bool(args.picks) != bool(args.picks_sha256):
        ap.error("provide both --picks and --picks-sha256, or neither")
    picks = checked(args.picks,args.picks_sha256) if args.picks else None
    trial = lock.seal(checked(args.replay,args.sha256))
    report = score10.score(args.primary)
    if report != lock.read(args.primary/"scores.json"):
        raise ValueError("primary receipts disagree with saved scores")
    result = audit(report, lock.read(args.primary/"manifest.json"), trial,
                   args.reference,args.arms,picks)
    result.update(source_sha256=args.sha256,picks_sha256=args.picks_sha256)
    lock.write(args.output,result)
    for name,row in result["summary"].items():
        print(name,row["labels"],"labels",row["changed"],"changed artifacts",
              row["against_reference"]["outcomes"],row["against_previous"]["outcomes"])
