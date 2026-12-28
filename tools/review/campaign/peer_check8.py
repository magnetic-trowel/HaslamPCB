# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the R8 peer host against frozen automatic and ordinary copies.

Run under KiCad Python in editorR8. Only saved boards are loaded. No refill,
DRC, electrical solve, recommendation or selection is performed here.
"""
import argparse
from collections import Counter
from pathlib import Path

import driver8 as d
from driver8_rings import coverage
from fixtures8 import read, save, sha
from native_match8 import same_rules


BLOCKED = "power0-347"
EDITOR_FAILURE = "down1-347"
AUTO = ("input", "trial-01", "trial-02")


def ordinary(key, parent, submitted):
    """Bind the exact pre-refill candidate to its independent native receipt."""
    source = Path("live")/key/"ordinary"/d.BOARD
    root = Path("checks")/key/"ordinary"
    if key == EDITOR_FAILURE:
        if source.exists() or submitted is not None or not (root/"failed.json").is_file():
            raise ValueError("unexpected board for original editor failure")
        return None
    stats = read(root/"stats.json")
    board = root/d.BOARD
    expected = {**stats["project_sha256"], ".kicad_pcb":stats["refilled_sha256"]}
    if (stats["status"] != "done" or stats["parent_files"] != parent
            or submitted != d.files(source) or submitted != stats["input_files"]
            or stats["input_sha256"] != sha(source) or d.files(board) != expected
            or sha(root/"drc.json") != stats["drc_sha256"]):
        raise ValueError("ordinary candidate or reference changed")
    raw = d.native_record(root/"drc.json", None)
    if stats["errors"] != raw["errors"] or stats["opens"] != raw["opens"]:
        raise ValueError("ordinary native results changed")
    return board, raw, submitted


def physical(reference, actual, original, locks):
    """Compare contacts, locks, saved objects and independent net surfaces."""
    before, after = (d.geometry(path, locked=True) for path in (reference, actual))
    delta = d.compare_geometry(before, after)
    def context(path):
        chunks = d.native_text(path)
        pads = [s for s in chunks if s.startswith(b"\t(footprint ")]
        setup = [s for s in chunks if s.startswith((b"\t(general", b"\t(layers", b"\t(setup"))]
        if not pads or len(setup) != 3:
            raise ValueError("missing footprint or board settings")
        return chunks, pads, setup
    (text0, pads0, setup0), (text1, pads1, setup1) = map(context, (reference, actual))
    vias = [Counter({k:n for k,n in shapes.items() if k[0]=="PCB_VIA"})
            for shapes, _, _ in (before, after)]
    objects = not any(v["differences"] for v in delta.values())
    contacts = pads0 == pads1 and vias[0] == vias[1]
    # On down1-569 KiCad's Boolean subtraction leaves residual polygons even
    # on a byte-identical self-comparison. Prefer exact geometry and text.
    surfaces = None
    if not (objects and text0 == text1):
        surfaces = coverage([reference, actual])
        if [v["tolerance_nm"] for v in surfaces] != [1000, 100]:
            raise ValueError("incomplete copper projections")
    return dict(reference_sha256=sha(reference), board_sha256=sha(actual), geometry=delta,
                same_objects=objects, same_text=text0==text1,
                same_rules=setup0==setup1 and same_rules(actual, reference, original),
                same_locks=before[2]==after[2]==locks, same_contacts=contacts,
                same_copper=contacts and (surfaces is None or all(v["changed_mm2"]==0 for v in surfaces)),
                surfaces=surfaces)


def locked_net_changes(parent, candidate):
    """Inspect the unmodified submission when the host refused to copy it."""
    before, after = (d.geometry(path, locked=True) for path in (parent, candidate))
    nets = sorted({route[1] for route in before[2][1]})
    def changed(a, b):
        return Counter(route[1] for route in (a[0]-b[0]).elements() if route[1] in nets)
    return dict(same_locked_objects=before[2]==after[2], removed=changed(before,after),
                added=changed(after,before))


def native(folder, row):
    """Check the peer's own DRC file before comparing it with a different run."""
    issued = row.get("native")
    if row["status"] == "failed":
        if issued is not None or not row.get("reason"):
            raise ValueError("unexplained failed trial")
        return d.native_record(folder/"drc.json", None)
    if not issued or issued["refilled"] is not True or issued["board_sha256"] != sha(folder/d.BOARD):
        raise ValueError("missing refill or changed public board")
    raw = read(folder/"drc.json")
    blocked = {"unconnected_items", "shorting_items", "shorting_items_net", "shorting_nets", "short_circuit"}
    if ("warning" not in raw["included_severities"] or not raw["kicad_version"].startswith("10.")
            or any(r["key"] in blocked for r in raw["ignored_checks"])
            or any(r["severity"] not in ("error","warning") for r in raw["violations"])):
        raise ValueError("incomplete KiCad 10 report")
    report = d.native_record(folder/"drc.json", issued)
    eligible = not report["errors"] and not report["opens"]
    if issued["eligible"] is not eligible or row["status"] != ("checked" if eligible else "rejected"):
        raise ValueError("native status disagrees with errors or opens")
    return report


def public_choice(folder, result, brief, request):
    """Verify membership and displayed decision solely against public records."""
    rows = result["rows"]
    eligible = {n:n+"/"+d.BOARD for n,r in rows.items() if r["status"]=="checked"}
    comparison = read(folder/"comparison.json")
    portfolio = read(folder/"portfolio.json")
    records = comparison["records"]
    if (result["boards"] != eligible or portfolio["boards"] != eligible
            or records.keys() != eligible.keys() or "input" not in eligible
            or comparison["baseline"] != "input" or portfolio["baseline"] != "input"
            or portfolio["prefer"] != comparison["prefer"] or comparison["prefer"] != "probe_W"
            or any(d._digest(portfolio[k]) != request[k+"_sha256"] for k in ("loads","checks"))
            or any(v["board_sha256"] != rows[k]["native"]["board_sha256"] for k,v in records.items())):
        raise ValueError("unbound or ineligible member of public comparison")
    choice = result["selected"]
    other = result["decision"].get("alternative")
    alternative = other and other["choice"]
    if (choice != comparison["recommended"] or choice != brief["selected"]
            or choice != result["decision"]["recommended"]
            or alternative != result["next"].get("alternative",{}).get("choice")
            or any(k not in eligible or k in comparison["unresolved"]
                   for k in (choice, alternative) if k is not None)):
        raise ValueError("unchecked or inconsistent public selection")
    return dict(selected=choice, alternative=alternative, unresolved=comparison["unresolved"],
                comparison_sha256=sha(folder/"comparison.json"))


def audit(key, info, peer, reference, frozen, planned):
    old = d.summarize(key, info, reference/key)
    if old["receipt_sha256"] != frozen["receipt_sha256"]:
        raise ValueError("reference receipt changed")
    folder = peer/key
    receipt = read(folder/"receipt.json")
    _, expected = d.inputs(key, info)
    request, card = (read(folder/name) for name in ("request.json", "next.json"))
    prior = read(reference/key/"request.json")
    if (receipt["key"] != key or receipt["board"] != info["board"] or receipt["group"] != info["group"]
            or receipt["files"] != d.evidence_files(folder)
            or receipt["candidate"] != (None if key == BLOCKED else planned)
            or any(receipt[k] != v for k,v in expected.items())
            or any(v["board_sha256"] != info["board_sha256"] for v in (request, card))
            or any(request[k] != prior[k] for k in ("design_sha256", "loads_sha256",
                                                  "checks_sha256", "fill_inputs_sha256"))
            or request["assist"]["policy"] != prior["assist"]["policy"]):
        raise ValueError("changed input, policy or receipt")
    report = dict(receipt_sha256=sha(folder/"receipt.json"), reference_sha256=old["receipt_sha256"],
                  status=receipt["status"], rows={}, candidate=receipt["candidate"],
                  versions=[prior["solver_version"], request["solver_version"]])
    trials = folder/"trials"
    if key == BLOCKED:
        if (card.get("trial") or receipt["status"] != "blocked" or receipt["selected"] is not None
                or trials.exists() or old["status"] != "blocked"
                or planned != d.files(Path("live")/key/"ordinary"/d.BOARD)
                or not d.guidance(folder, report, request).get("incomplete")):
            raise ValueError("expected a blocked card with no attempted edit")
        return report
    candidate = ordinary(key, expected["parent"], receipt["candidate"])
    result, brief = read(trials/"result.json"), read(folder/"output.json")
    ids = d.expected_ids(request, card)
    variants = d.verified_variants(request)
    names = [*AUTO, "candidate"] if candidate else list(AUTO)
    status = ("withheld" if result["selected"] is None else
              "retained" if result["selected"]=="input" else "selected")
    if (len(ids) != 2 or list(result["rows"]) != names or set(brief["trials"]) != set(names)
            or receipt["status"] != status
            or result["rows"]["input"]["kind"] != "parent" or result["rows"]["input"]["id"] is not None
            or result["parent_sha256"] != info["board_sha256"] or result["selected"] != receipt["selected"]):
        raise ValueError("missing, extra or reordered public trial")
    locks = d.geometry(Path("starts")/key/d.BOARD, locked=True)[2]
    for name, row in result["rows"].items():
        path = trials/name
        if name == "candidate":
            if row["id"] is not None or row["kind"] != name or row["input_sha256"] != candidate[2][".kicad_pcb"]:
                raise ValueError("different supplied candidate")
            board, baseline, original = candidate
        else:
            board = reference/key/"trials"/name/d.BOARD
            baseline, original = old["rows"][name]["native"], expected["parent"]
            if name != "input":
                uid = ids[AUTO.index(name)-1]
                stage = read(path/"stage.json")
                staged = {"board"+ext:h for ext,h in original.items()}
                staged[d.BOARD] = stage["board_sha256"]
                if (row["id"] != uid or row["kind"] != variants[uid]["kind"] or stage["variant"] != uid
                        or stage["parent_sha256"] != info["board_sha256"]
                        or stage["loads_sha256"] != request["loads_sha256"] or stage["files"] != staged
                        or stage["parent_fill_inputs_sha256"] != request["fill_inputs_sha256"]):
                    raise ValueError("different staged automatic proposal")
        observed = native(path, row)
        prior_status = "rejected" if baseline["errors"] or baseline["opens"] else "checked"
        item = report["rows"][name] = dict(kind=row["kind"], status=row["status"], native=observed,
                                            reference_drc_sha256=sha(board.with_name("drc.json")),
                                            reference_native=baseline, same_native=observed==baseline,
                                            same_status=row["status"]==prior_status)
        if row.get("protected_changes"):
            item["protected_changes"] = row["protected_changes"]
        if row["status"] == "failed":
            item["reason"] = row["reason"]
            if name=="candidate" and not (path/d.BOARD).exists():
                item["submitted_locks"] = locked_net_changes(Path("starts")/key/d.BOARD,
                                                              Path("live")/key/"ordinary"/d.BOARD)
        if observed is not None and row.get("native"):
            change = d.delta(report["rows"]["input"]["native"]["warnings"], observed["warnings"])
            if change != brief["trials"][name].get("warning_delta_by_type",{}):
                raise ValueError("displayed warning counts changed")
        if (path/d.BOARD).exists():
            item.update(physical(board, path/d.BOARD, original, locks))
        item["regrade"] = row["status"] == "checked" and not all(item.get(k) for k in
                           ("same_text","same_objects","same_copper","same_locks","same_rules","same_native"))
    report["public"] = public_choice(trials, result, brief, request)
    d.guidance(folder, {**report, **report["public"]}, request, locks)
    return report


def run(peer, reference, partial=False, driver=None):
    jobs = d.plans()
    frozen = read(reference/"summary.json")
    d.checked_plan(reference, jobs)
    plan = d.checked_plan(peer, jobs)
    driver = driver or Path(d.__file__)
    if (plan["schema"] != "haslam.benchmark.peer/1" or not plan["host_next"]
            or not plan["record_sha256"] or plan["candidates"].keys() != jobs.keys()
            or plan["driver_sha256"] != sha(driver)):
        raise ValueError("unexpected peer plan")
    if (len(jobs) != 29 or not {BLOCKED, EDITOR_FAILURE} <= jobs.keys() or frozen["pending"]
            or frozen["plan_sha256"] != sha(reference/"plan.json") or frozen["records"].keys() != jobs.keys()):
        raise ValueError("incomplete panel or reference")
    records = {}
    for key, info in jobs.items():
        if partial and not (peer/key/"receipt.json").is_file():
            continue
        try:
            records[key] = audit(key, info, peer, reference, frozen["records"][key], plan["candidates"][key])
        except (ValueError, OSError, KeyError) as exc:
            raise ValueError(f"{key}: {exc}") from exc
    rows = {key+"/"+n:r for key,rec in records.items() for n,r in rec["rows"].items()}
    versions = {tuple(r["versions"]) for r in records.values()}
    if len(versions)>1:
        raise ValueError("mixed solver versions")
    summary = dict(starts=len(records), versions=sorted(versions), pending=sorted(jobs.keys()-records.keys()),
                   blocked=[k for k,r in records.items() if r["status"]=="blocked"],
                   no_candidate=[k for k,r in records.items() if r["rows"] and "candidate" not in r["rows"]],
                   statuses=Counter(r["status"] for r in rows.values()),
                   candidates=Counter(r["status"] for k,r in rows.items() if k.endswith("/candidate")),
                   projections=sum(r.get("surfaces") is not None for r in rows.values()),
                   regrade=[k for k,r in rows.items() if r["regrade"]],
                   unmatched=[k for k,r in rows.items() if "same_copper" not in r],
                   differences={m:[k for k,r in rows.items() if r.get(m) is False]
                                for m in ("same_text","same_objects","same_copper","same_contacts","same_rules",
                                          "same_locks","same_native","same_status")})
    if not partial:
        save(peer/"peer-check.json", dict(summary=summary, records=records,
                                        plans=[sha(p/"plan.json") for p in (reference,peer)]))
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("peer", type=Path, nargs="?", default=Path("host8-peer"))
    parser.add_argument("--reference", type=Path, default=Path("host8-rings"))
    parser.add_argument("--driver", type=Path, help="frozen launch copy of driver8.py if different")
    parser.add_argument("--partial", action="store_true", help="print completed cases without saving a report")
    run(**vars(parser.parse_args()))
