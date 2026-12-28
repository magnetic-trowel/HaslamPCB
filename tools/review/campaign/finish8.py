# SPDX-License-Identifier: GPL-3.0-or-later
"""One frozen installed copper trial per ordinary stock and joint placement.

From an empty private folder in the R8 Linux environment, with the R8 review
checkout on PYTHONPATH for editor8.mounting_faces, run

    python finish8.py freeze FROZEN_PLACEMENT ORDINARY21 INSTALL/bin/python
    python finish8.py run INSTALL/bin/python --backend BACKEND --jobs analog1-211-ordinary
    python finish8.py run INSTALL/bin/python --backend BACKEND
    PYTHONPATH=BACKEND python finish8.py report
    python finish8.py panel FROZEN_PLACEMENT ORDINARY21 panel
    python finish8.py second LATER_INSTALL/bin/python --backend BACKEND
    PYTHONPATH=BACKEND python finish8.py contrast
    python finish8.py supplement panel supplement

The public selector receives refilled boards and the same terminal requests.
It never sees the reference measurements. Native checks gate both policies.
Run serially with the same single-threaded environment as placement8.py.
The last three commands form a separate, post-hoc experiment. They bind
the first report and never replace its choices or edit its evidence.
"""
from __future__ import annotations

import argparse
from collections import Counter
import os
from pathlib import Path
import shutil
import subprocess
import sys

from placement8 import FIELD, copy_files, digest, files, read, save, sha
from runtime8 import invoke


PARENTS = ("stock", "joint")
CONTROL = (*PARENTS, "raw", "human")
BOARD = "board.kicad_pcb"
INDEX = Path("frozen.json")
PRIMARY = Path("comparison.json")
FOLLOWUP = Path("posthoc.json")


def installed(python):
    if not python.is_absolute():
        raise ValueError("use an absolute venv interpreter")
    package, = python.parent.parent.glob("lib/python*/site-packages/haslam_review")
    return digest({str(p.relative_to(package)): sha(p) for p in package.rglob("*.py")})


def check_stats(stats, key, path, checked, *, parent=None, planned=None):
    """Bind the native control, refill and every project/input file."""
    if (stats["board"] != key.split("-")[0] or stats["input_files"] != files(path)
            or stats["input_sha256"] != sha(path)
            or stats["parent_files"] != (files(parent) if parent else None)
            or stats["status"] not in {"dc", "done"}
            or files(checked / BOARD) != {**stats["project_sha256"], ".kicad_pcb":stats["refilled_sha256"]}
            or stats["drc_sha256"] != sha(checked / "drc.json")
            or (planned and (planned["input_sha256"] != sha(path)
                             or planned["refilled_sha256"] != stats["refilled_sha256"]))):
        raise ValueError(f"mismatched evidence for {key}")


def freeze(root, index, python):
    """Copy private controls before any optional upgrades of the original DC checks."""
    cohort = read(index)
    jobs = {f"{n}-{s}-ordinary" for n in FIELD for s in (211, 347, 569)}
    if set(cohort) != jobs or INDEX.exists():
        raise ValueError("require the exact ordinary 21 and a fresh working directory")
    client = installed(python)
    Path("checker").mkdir()
    source_files = {Path(f) for f in ("cad.py", "checker/cold8.py", "checker/verify.py")}
    for p in source_files:
        shutil.copyfile(root/p, p)
    for name in sorted(FIELD):
        dest = Path("data")/name
        shutil.copytree(root/dest, dest)
    jobs = {}
    for key, row in sorted(cohort.items()):
        name, seed, _ = key.split("-")
        if (name, int(seed), "ordinary") != (row["board"], row["seed"], row["arm"]):
            raise ValueError("mismatched ordinary arm")
        data = Path("data")/name
        controls = {}
        for arm in CONTROL:
            planned = None if arm == "human" else row[arm]
            src = root / (row["human"] if arm == "human" else planned["source"])
            path = root / (f"checks/human_{name}/stats.json" if arm == "human" else planned["stats"])
            stats = read(path)
            check_stats(stats, key, src, path.parent, planned=planned)
            for f in (*source_files, data/"human.kicad_pcb", data/"fixed.json",
                      data/"roles.json", data/"loads.json", data/"checks.json"):
                if stats["sources"][f.name] != sha(f):
                    raise ValueError(f"changed verifier or fixture {f}")
            target = Path("control")/key/arm
            target.mkdir(parents=True)
            save(target/"stats.json", stats)
            controls[arm] = dict(sha256=sha(target/"stats.json"),
                                 origin=planned["origin"] if planned else "human")
            if arm in PARENTS:
                copy_files(src, target/BOARD)
                shutil.copyfile(path.parent/"drc.json", target/"drc.json")
        jobs[key] = dict(controls=controls, split=row["split"])
    save(INDEX, dict(client=client, index=sha(index), jobs=jobs))


def select(report, card):
    """A withheld card is not permission to pick a different edit."""
    if card["board_sha256"] != report["board_sha256"]:
        raise ValueError("wrong decision parent")
    trial = card.get("trial")
    if not trial or card.get("unresolved"):
        return None
    first = report["assist"]["variants"][0]
    if first["kind"] == "projected" or any(trial[k] != first[k] for k in ("id", "kind")):
        raise ValueError("unexpected automatic trial")
    return trial


def second(report, card, old):
    """Use the public driver's order. Bind both IDs before reusing any board."""
    from driver8 import expected_ids
    if not select(report, card):
        return None
    issued = expected_ids(report, card)
    earlier = read(old/"request.json")
    previous = read(old/"next.json")
    if (not select(earlier, previous) or expected_ids(earlier, previous) != issued
            or any(earlier[k] != report[k] for k in ("board_sha256", "checks_sha256",
                                                      "loads_sha256", "fill_inputs_sha256"))):
        raise ValueError("different public trials or conditions")
    if len(issued) < 2:
        return None
    def variants(r):
        return {v["id"]:v for v in r["assist"]["variants"] if v["id"] in issued}
    options = variants(report)
    if options != variants(earlier):
        raise ValueError("different variant evidence")
    return options[issued[1]]


def check_stage(stage, parent, candidate, request, trial):
    found = files(candidate)
    if (stage["schema"] != "haslam.review.staged/1" or stage["refilled"] is not False
            or stage["variant"] != trial["id"] or stage["board"] != BOARD
            or sha(parent) != stage["parent_sha256"] or sha(candidate) != stage["board_sha256"]
            or request["loads_sha256"] != stage["loads_sha256"]
            or request["fill_inputs_sha256"] != stage["parent_fill_inputs_sha256"]
            or stage["files"] != {"board"+ext: h for ext, h in found.items()}
            or found != {**files(parent), ".kicad_pcb": sha(candidate)}):
        raise ValueError("wrong staged board, loads or sidecars")


def control(key, arm, meta):
    path = Path("control")/key/arm/"stats.json"
    if sha(path) != meta["controls"][arm]["sha256"]:
        raise ValueError("control changed")
    return read(path)


def exercise(key, arm, meta, python, backend, *, extra=False):
    name = key.split("-")[0]
    parent = Path("control")/key/arm/BOARD
    base = control(key, arm, meta)
    if files(parent) != base["input_files"]:
        raise ValueError("wrong parent")
    data = Path("data")/name
    old = Path("runs")/key/arm
    out = Path("posthoc")/key/arm if extra else old
    if (out/"result.json").exists():
        return
    out.mkdir(parents=True)
    row = dict(timing=[], parent=base["input_sha256"])
    def call(label, *args):
        timing, result = invoke(python, out, label, *args)
        row["timing"].append(timing)
        return result
    def finish(status):
        if files(parent) != base["input_files"]:
            raise ValueError("parent changed")
        save(out/"result.json", dict(row, status=status))
        print(key, arm, status, row.get("kind"), row.get("choice"),
              round(sum(r["wall_s"] for r in row["timing"]), 2), flush=True)
    if not base["clean"]:
        return finish("ineligible_parent")
    for filename in ("loads.json", "checks.json", "roles.json"):
        if sha(data/filename) != base["sources"][filename]:
            raise ValueError("changed electrical request")
    if extra:
        # Reissue exactly the same contact assumptions, including PTH faces.
        checks = read(old/"checks.json")
    else:
        from editor8 import Snapshot, mounting_faces
        checks = read(data/"checks.json")
        roles = read(data/"roles.json")
        checks.update(compact_nets=roles["compact"], preserve_nets=roles["preserve_nets"])
        mounting_faces(Snapshot(parent), checks)
    spec = out/"checks.json"
    save(spec, checks)
    loads = data/"loads.json"
    request = call("request", parent, "--loads", loads, "--checks", spec,
                   "--pitch", ".5", "--refine", "--assist")
    if not request:
        return finish("assist_failed")
    if request["board_sha256"] != row["parent"]:
        raise ValueError("wrong board")
    report = out/"request.json"
    card = call("next", "--report", report, "--next")
    if not card:
        return finish("card_failed")
    trial = select(request, card)
    row.update(step=card["step"], proposals=len(request["assist"]["variants"]))
    if not trial:
        return finish("withheld")
    if extra:
        option = second(request, card, old)
        if not option:
            return finish("no_second")
        first = read(old/"result.json")
        if first.get("native_clean"):
            first_path = old/"verified"
            first_stats = read(first_path/"stats.json")
            check_stats(first_stats, key, old/"trial"/BOARD, first_path, parent=parent)
            check_stage(read(old/"stage.json"), parent, old/"trial"/BOARD, request, trial)
            if first["trial"] != trial["id"] or not first_stats["clean"]:
                raise ValueError("different first receipt")
            row["first"] = trial["id"]
        row["compact_alternate"] = bool(trial.get("without_compact_additions"))
        trial = option
    row.update(kind=trial["kind"], trial=trial["id"])
    staged = out/"trial"
    receipt = call("stage", parent, "--report", report, "--variant", trial["id"], "--stage", staged)
    if not receipt:
        return finish("stage_failed")
    candidate = staged/BOARD
    check_stage(receipt, parent, candidate, request, trial)
    verified = out/"verified"
    cmd = [sys.executable, "checker/cold8.py", name, candidate, verified, "--parent", parent, "--dc-only"]
    with (out/"native.log").open("xb") as log:
        run = subprocess.run(cmd, env=dict(os.environ, PYTHONPATH=backend), stdout=log, stderr=subprocess.STDOUT)
    if run.returncode:
        return finish("native_failed")
    stats = read(verified/"stats.json")
    check_stats(stats, key, candidate, verified, parent=parent)
    if any(stats[k] != base[k] for k in ("contract_sha256", "sources")):
        raise ValueError("changed verifier, probes, rules or circuit")
    row["native_clean"] = stats["clean"]
    if not stats["clean"]:
        return finish("rejected")
    saved = out/"portfolio.json"
    boards = dict(input=os.path.relpath(parent, out), alternative="verified/"+BOARD)
    if extra:
        boards = {"input":boards["input"], "trial-02":boards["alternative"]}
        if row.get("first"):
            boards["trial-01"] = os.path.relpath(first_path/BOARD, out)
    save(saved, dict(boards=boards, baseline="input", loads=read(loads), checks=checks, pitch_mm=.5))
    decision = call("decision", "--portfolio", saved)
    if not decision:
        return finish("portfolio_failed")
    if any(decision["records"][k]["board_sha256"] != sha(out/p) for k,p in boards.items()):
        raise ValueError("changed portfolio boards")
    row.update(choice=decision["recommended"], unresolved=decision["unresolved"])
    if extra:
        view = call("readout", "--report", out/"decision.json", "--actions", "--limit", 0)
        if not view or view["recommended"] != row["choice"]:
            return finish("readout_failed")
        row["alternative"] = view.get("alternative")
    return finish("checked")


def policies(run):
    """Apply native gating and two predeclared decisions before scoring."""
    passed = run.get("native_clean") and run["status"] in ("checked", "portfolio_failed")
    public = (passed and run["status"] == "checked"
              and run["choice"] == "alternative" and not run["unresolved"])
    return dict(first=bool(passed), public=bool(public))


def score(selected, reference, pair):
    """Require two distinct DC samples on every driven net on both boards."""
    comp = pair(selected, reference)
    result = {m: comp.get(m, "unavailable") for m in ("probe_W", "drop_V")}
    if "unavailable" in comp:
        return dict(result, reason=comp["unavailable"])
    a, b = (r["dc"]["0.25"]["sum_probe_loss_W"] for r in (selected, reference))
    result.update(fine_saved_pct=100*(b-a)/b,
                  worse_rails=[n for n,r in comp["per_net"].items()
                               if "higher" in r.values()])
    return result


def warnings(path):
    return Counter(r["type"] for r in read(path)["violations"] if r["severity"] == "warning")


def witness(parent, out, loads):
    """Distinguish intentionally changed fills from post-refill edits to conductors."""
    from cold8 import _copper, _fills, load
    staged = out/"trial"/BOARD
    refilled = out/"verified"/BOARD
    old, trial, new = map(load, (parent, staged, refilled))
    def pins(b):
        return sorted((fp.ref, p.number, p.net, p.x, p.y, sorted(p.layers))
                      for fp in b.footprints for p in fp.pads)
    def contacts(b):
        return Counter(z.connect for z in b.zones)
    nets = {z.net for b in (old, new) for z in b.zones}
    before, after = (_fills(f, nets) for f in (parent, refilled))
    changed = sorted({n for n,l in set(before) | set(after) if before.get((n,l)) != after.get((n,l))})
    return dict(same_pins=pins(old) == pins(trial) == pins(new),
                same_staged_primitives=_copper(trial) == _copper(new),
                added_zone_connections=dict(contacts(new)-contacts(old)),
                removed_zone_connections=dict(contacts(old)-contacts(new)),
                changed_fill_nets=changed, changed_loaded_fills=sorted(set(changed) & loads.keys()))


def public_match(record, stats, loads):
    """Check both samples, including individual-net terminal injections."""
    errors = {}
    for i, pitch in enumerate(("0.5", "0.25")):
        sample = stats["dc"][pitch]
        for n, currents in loads.items():
            net = sample["nets"][n]
            if "error" in net:
                continue
            if currents != net["injection_A"]:
                raise ValueError("different terminal currents")
            for axis in ("loss_W", "drop_V"):
                values = record["samples"].get(axis+"/"+n)
                if values and net[axis]:
                    errors.setdefault(axis, []).append(abs(values[i]/net[axis]-1))
        if sample["sum_probe_loss_W"]:
            totals = dict(probe_W=sample["sum_probe_loss_W"],
                          max_drop_V=max(r["drop_V"] for r in sample["nets"].values()))
            for axis, total in totals.items():
                values = record["samples"].get(axis)
                if values and total:
                    errors.setdefault(axis, []).append(abs(values[i]/total-1))
    return errors


def penalties(base, candidate):
    """Reconstruct the public alternative's complete set of tracked penalties."""
    before, after = base["samples"], candidate["samples"]
    if not (before.keys() <= after.keys() and set(candidate["missing"]) <= set(base["missing"])):
        return None
    costs = {m for m in before if m.startswith(("area_mm2/", "plate_pF/"))
             and max(after[m]) > min(before[m])}
    if "land_warnings" in before:
        costs.update("land/"+ref for ref in set(candidate["land_warnings"])-set(base["land_warnings"]))
    return sorted(costs)


def second_result(row, out, old, controls, candidate, pair):
    if not row.get("native_clean"):
        return row
    row["comparisons"] = {k: score(candidate, r, pair) for k,r in controls.items()}
    stats = {"input":controls[out.name], "trial-02":candidate}
    if row.get("first"):
        stats["trial-01"] = read(old/"verified"/"stats.json")
        row["vs_first"] = score(candidate, stats["trial-01"], pair)
    if row["status"] != "checked":
        return row
    decision = read(out/"decision.json")
    records = decision["records"]
    for k,v in stats.items():
        expected = v["input_sha256"] if k == "input" else v["refilled_sha256"]
        if records[k]["board_sha256"] != expected:
            raise ValueError("changed trial in post-hoc portfolio")
    costs = {k: penalties(records["input"], v) for k,v in records.items()}
    row.update(costs=costs, frontier=decision["frontier"], missing=decision["missing"])
    view = read(out/"readout.json")
    if (row["choice"] != decision["recommended"] or row["choice"] != view["recommended"]
            or row["alternative"] != view.get("alternative")):
        raise ValueError("changed public readout")
    if row["choice"]:
        best = stats[row["choice"]]
        row["recommended_vs_human"] = score(best, controls["human"], pair)
    if row["alternative"]:
        alt = row["alternative"]
        a, b = (set(costs[i]) for i in (row["choice"], alt["choice"]))
        if not b < a or set(alt["avoids"]) != a-b or set(alt.get("remaining_vs_input", {})) != b:
            raise ValueError("public trade-offs disagree with measured records")
        row["alternate_vs_human"] = score(stats[alt["choice"]], controls["human"], pair)
    return row


def assess(key, arm, controls, pair, *, extra=False):
    base = controls[arm]
    parent = Path("control")/key/arm/BOARD
    old = Path("runs")/key/arm
    out = Path("posthoc")/key/arm if extra else old
    run = read(out/"result.json")
    if (run["parent"] != sha(parent) or files(parent) != base["input_files"]
            or sha(parent.with_name("drc.json")) != base["drc_sha256"]):
        raise ValueError("changed parent")
    row = dict(run)
    loads = read(Path("data")/key.split("-")[0]/"loads.json")
    if run["status"] not in ("ineligible_parent", "assist_failed"):
        request = read(out/"request.json")
        checks = read(out/"checks.json")
        if (request["board_sha256"] != run["parent"] or request["loads_sha256"] != digest(loads)
                or request["checks_sha256"] != digest(checks)):
            raise ValueError("changed reviewer inputs")
        row["contact_layers"] = checks["loops"]["bypass"].get("contact_layers", {})
    candidate = None
    if "native_clean" in run:
        verified = out/"verified"
        candidate = read(verified/"stats.json")
        check_stats(candidate, key, out/"trial"/BOARD, verified, parent=parent)
        card = read(out/"next.json")
        trial = second(request, card, old) if extra else select(request, card)
        if not trial or trial["id"] != run["trial"]:
            raise ValueError("changed first trial")
        check_stage(read(out/"stage.json"), parent, out/"trial"/BOARD, request, trial)
        if run["native_clean"] != candidate["clean"]:
            raise ValueError("changed native decision")
        row["witness"] = witness(parent, out, loads)
        row.update(native_s=candidate["elapsed"], errors=candidate["errors"],
                   opens=candidate["opens"], contract_issues=candidate["contract_issues"],
                   mechanical=candidate["geometry"]["feasible_2d"],
                   warning_additions=dict(warnings(verified/"drc.json")-warnings(parent.with_name("drc.json"))))
        if candidate["clean"]:
            row["realized"] = score(candidate, base, pair)
            # Keep the provisional --next prediction separate from both
            # measurements made after the editor regenerated the copper.
            actual = candidate["dc"]["0.5"]["sum_probe_loss_W"]
            if actual and "estimated_total_uW" in trial:
                estimate = trial["estimated_total_uW"]*1e-6
                row["forecast_relative_error"] = abs(estimate/actual-1)
            directions = pair(candidate, base).get("per_net", {})
            row["forecast_rails"] = {
                n: dict(delta_W=d, loss=directions.get(n, {}).get("loss_W","unavailable"))
                for n,d in trial.get("estimated_delta_W", {}).items()}
    if extra:
        return second_result(row, out, old, controls, candidate, pair)
    row["accepted"] = policies(run)
    if run["status"] == "checked":
        decision = read(out/"decision.json")
        if run["choice"] != decision["recommended"] or run["unresolved"] != decision["unresolved"]:
            raise ValueError("changed portfolio decision")
        a, b = (decision["records"][k] for k in ("alternative", "input"))
        manifest = read(out/"portfolio.json")
        if (manifest["loads"] != loads or manifest["checks"] != checks or manifest["pitch_mm"] != .5
                or decision["baseline"] != "input" or a["board_sha256"] != candidate["refilled_sha256"]
                or b["board_sha256"] != base["input_sha256"]):
            raise ValueError("different portfolio conditions")
        row.update(relative_error=dict(input=public_match(b, base, loads),
                                       alternative=public_match(a, candidate, loads)),
                   public_higher=sorted(k for k,v in decision.get("compared_to_parent",{}).items()
                                        if v["direction"]=="higher"),
                   frontier=decision["frontier"], missing=decision["missing"],
                   matching_signature=a["signature"] == b["signature"],
                   added_land_warnings=sorted(set(a["land_warnings"])-set(b["land_warnings"])),
                   cleared_land_warnings=sorted(set(b["land_warnings"])-set(a["land_warnings"])))
    picked = {p: candidate if ok else base for p,ok in row["accepted"].items()}
    row["comparisons"] = {p: {k: score(chosen, r, pair) for k,r in controls.items()}
                          for p,chosen in picked.items()}
    return row, dict(before=base, **picked)


def report(index, *, extra=False):
    sys.path.insert(0, str(Path("checker").resolve()))
    from cold8 import pair
    rows = {}
    if extra:
        followup = read(FOLLOWUP)
        if followup["first"] != sha(PRIMARY):
            raise ValueError("changed primary results")
        for key, meta in index["jobs"].items():
            controls = {a: control(key, a, meta) for a in CONTROL}
            rows[key] = {a: assess(key, a, controls, pair, extra=True) for a in PARENTS}
        save(Path("contrast.json"), dict(followup, rows=rows))
        for arm in PARENTS:
            print(arm, Counter((r[arm]["status"], r[arm].get("choice"), bool(r[arm].get("alternative")))
                               for r in rows.values()))
        return
    for key, meta in index["jobs"].items():
        controls = {a: control(key, a, meta) for a in CONTROL}
        baselines = {a: dict(score(s, controls["human"], pair), clean=s["clean"],
                             distinct_mesh=s["distinct_mesh"]) for a,s in controls.items()}
        outcomes, picks = {}, {}
        for arm in PARENTS:
            outcomes[arm], picks[arm] = assess(key, arm, controls, pair)
            outcomes[arm]["origin"] = meta["controls"][arm]["origin"]
        cross = {p: score(s, picks["stock"][p], pair) for p,s in picks["joint"].items()}
        rows[key] = dict(split=meta["split"], controls=baselines, joint_vs_stock=cross, **outcomes)
    save(PRIMARY, dict(index=index["index"], client=index["client"], rows=rows))
    for arm in ("raw", *PARENTS):
        print(arm, "vs human", *(Counter(r["controls"][arm][k] for r in rows.values())
                                 for k in ("probe_W","drop_V")))
    for p in ("before", "first", "public"):
        print(p, "joint vs stock", *(Counter(r["joint_vs_stock"][p][k] for r in rows.values())
                                     for k in ("probe_W","drop_V")))
    for arm in PARENTS:
        cases = [r[arm] for r in rows.values()]
        print(arm, Counter(row["status"] for row in cases))
        for policy in ("first", "public"):
            print(policy, "accepted", sum(row["accepted"][policy] for row in cases))
            for ref in CONTROL:
                scores = [row["comparisons"][policy][ref] for row in cases]
                print(ref, *(Counter(r[k] for r in scores) for k in ("probe_W","drop_V")))


def measurements(stats):
    complete = bool(stats["clean"] and stats["distinct_mesh"] and all(stats["distinct_mesh"].values()))
    fields = dict(clean=stats["clean"], opens=stats["opens"], errors=sum(stats["errors"].values()),
                  mechanical=stats["geometry"]["feasible_2d"], dc_complete=complete)
    for level, pitch in (("coarse", "0.5"), ("fine", "0.25")):
        sample = stats["dc"][pitch]
        fields[f"probe_{level}_uW"] = sample["sum_probe_loss_W"]*1e6 if complete else None
        fields[f"worst_{level}_mV"] = max(r["drop_V"] for r in sample["nets"].values())*1e3 if complete else None
    return fields


def tradeoffs(folder, trial="alternative"):
    """Report comparable axes only. One compact net and one bypass per fixture."""
    records = read(folder/"decision.json")["records"]
    before, after = records["input"], records[trial]
    def delta(axis):
        b, a = before["samples"], after["samples"]
        matched = [m for m in a.keys() & b.keys() if m.startswith(axis+"/")]
        if len(matched)==1:
            m, = matched
            return a[m][-1]-b[m][-1]
    complete = all("land_warnings" in r["samples"] for r in (before, after))
    added = sorted(set(after["land_warnings"])-set(before["land_warnings"])) if complete else []
    return dict(land_complete=complete, added_land_warnings="|".join(added),
                compact_delta_mm2=delta("area_mm2"), plate_delta_pF=delta("plate_pF"),
                bypass_delta_mm2=delta("drive_area_mm2"))


def panel(index, root, manifest, output):
    """Freeze relative, content-addressed native boards and one row per layout."""
    import csv
    first = read(PRIMARY)
    if not sha(manifest) == index["index"] == first["index"] or index["client"] != first["client"]:
        raise ValueError("wrong cohort or client")
    cohort = read(manifest)
    output.mkdir(parents=True)
    rows = []
    for key, meta in index["jobs"].items():
        item = cohort[key]
        data = first["rows"][key]
        title = read(Path("data")/item["board"]/"brief.json")["title"]
        for arm in CONTROL:
            base = control(key, arm, meta)
            folder = Path("runs")/key/arm
            archived = root/(item[arm]["refilled"] if arm!="human" else f"checks/human_{item['board']}/{BOARD}")
            for policy in (("before","first","public") if arm in PARENTS else ("before",)):
                post = policy != "before"
                keep = post and data[arm]["accepted"][policy]
                stats = read(folder/"verified"/"stats.json") if keep else base
                source = folder/"verified"/BOARD if keep else archived
                fingerprint = stats["refilled_sha256"]
                target = output/"boards"/fingerprint/BOARD
                if files(source) != {**stats["project_sha256"], ".kicad_pcb":fingerprint}:
                    raise ValueError("changed board or rules")
                if not target.exists():
                    copy_files(source, target)
                if files(target) != files(source):
                    raise ValueError("conflicting sidecars")
                against = data[arm]["comparisons"][policy] if post else {}
                human = against["human"] if post else data["controls"][arm]
                status = ("accepted" if keep else "retained") if post else "control"
                costs = (tradeoffs(folder) if keep and data[arm]["status"]=="checked" else
                         dict(land_complete=None, added_land_warnings=None,
                              compact_delta_mm2=None, plate_delta_pF=None, bypass_delta_mm2=None))
                rows.append(dict(case=key, board=item["board"], title=title, seed=item["seed"], split=meta["split"],
                                 layout=arm+"-"+policy if post else arm, origin=meta["controls"][arm]["origin"],
                                 status=status, **measurements(stats), eligible_human=human["probe_W"]!="unavailable",
                                 human_loss=human["probe_W"], human_drop=human["drop_V"],
                                 parent_loss=against.get(arm,{}).get("probe_W"),
                                 parent_drop=against.get(arm,{}).get("drop_V"),
                                 worse_rails_vs_human=len(human["worse_rails"]) if "worse_rails" in human else None,
                                 **costs, board_sha256=fingerprint, path=target.relative_to(output).as_posix()))
    dest = output/"cases.csv"
    with dest.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    save(output/"manifest.json", dict(rows=len(rows), boards=len({r["path"] for r in rows}),
                                       cases=sha(dest), comparison=sha(PRIMARY), index=index["index"]))


def supplement(original, output):
    """Keep exact chosen/alternate boards, including rows with no offer."""
    import csv
    records = read(Path("contrast.json"))
    source = read(original/"manifest.json")
    if not (source["comparison"] == records["first"] == sha(PRIMARY)
            and source["cases"] == sha(original/"cases.csv")):
        raise ValueError("unrelated primary or changed table")
    with (original/"cases.csv").open(encoding="utf-8", newline="") as stream:
        table = {(r["case"],r["layout"]):r for r in csv.DictReader(stream)}
    output.mkdir(parents=True)
    rows = []
    for key, arms in records["rows"].items():
        for arm, row in arms.items():
            old, new = (Path(folder)/key/arm for folder in ("runs", "posthoc"))
            base = table[key, arm]
            blank = dict.fromkeys(base)
            blank.update({k:base[k] for k in ("case","board","title","seed","split","origin")})
            choices = {"input":base, "trial-01":table[key,arm+"-first"]}
            if "native_clean" in row:
                stats = read(new/"verified"/"stats.json")
                alt = choices["trial-02"] = dict(blank, **measurements(stats),
                                                 board_sha256=stats["refilled_sha256"])
                folder = output/"boards"/alt["board_sha256"]
                copy_files(new/"verified"/BOARD, folder/BOARD)
                alt["path"] = (folder/BOARD).relative_to(output).as_posix()
                if row["native_clean"]:
                    compared = row["comparisons"]
                    human = compared["human"]
                    alt.update(eligible_human=human["probe_W"]!="unavailable",
                               human_loss=human["probe_W"], human_drop=human["drop_V"],
                               parent_loss=compared[arm]["probe_W"], parent_drop=compared[arm]["drop_V"],
                               worse_rails_vs_human=len(human["worse_rails"]) if "worse_rails" in human else None)
            offered = row.get("alternative") or {}
            chosen, other = row.get("choice"), offered.get("choice")
            labels = {"second":"trial-02", "chosen":chosen, "alternate":other}
            for role, which in labels.items():
                item = choices.get(which, blank)
                status = row["status"] if role == "second" else ("offered" if which else "not_offered")
                data = dict(item, layout=arm+"-"+role, status=status, trial=which)
                if which in ("trial-01", "input"):
                    src = original/item["path"]
                    dst = output/item["path"]
                    if not dst.exists():
                        copy_files(src, dst)
                    if files(dst) != files(src):
                        raise ValueError("conflicting board sidecars")
                if data["path"] and sha(output/data["path"]) != data["board_sha256"]:
                    raise ValueError("wrong board in post-hoc table")
                if which in ("trial-01", "trial-02") and item["path"]:
                    request = read((old if which=="trial-01" else new)/"result.json")
                    data.update(trial_id=request["trial"], kind=request["kind"])
                    if row["status"]=="checked" and request.get("native_clean"):
                        data.update(tradeoffs(new, which))
                else:
                    data.update(trial_id=None, kind=None)
                for label in ("chosen", "alternate"):
                    result = choices.get(labels[label], blank)
                    data[label] = labels[label]
                    for field in ("path","board_sha256"):
                        data[label+"_"+field] = result[field]
                data.update(avoids="|".join(offered.get("avoids", [])),
                            remaining="|".join(offered.get("remaining_vs_input", {})),
                            unresolved="|".join(row.get("unresolved", {})))
                rows.append(data)
    dest = output/"cases.csv"
    with dest.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    save(output/"manifest.json", dict(rows=len(rows), cases=sha(dest), first=source["cases"],
                                       contrast=sha(Path("contrast.json"))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("freeze")
    start.add_argument("root", type=Path)
    start.add_argument("index", type=Path)
    start.add_argument("python", type=Path)
    for command in ("run", "second"):
        run = sub.add_parser(command)
        run.add_argument("python", type=Path)
        run.add_argument("--backend", required=True)
        run.add_argument("--jobs", nargs="+")
    sub.add_parser("report")
    sub.add_parser("contrast")
    export = sub.add_parser("panel")
    for name in ("root", "index", "output"):
        export.add_argument(name, type=Path)
    follow = sub.add_parser("supplement")
    follow.add_argument("panel", type=Path)
    follow.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        return freeze(args.root, args.index, args.python)
    index = read(INDEX)
    if args.command == "panel":
        return panel(index, args.root, args.index, args.output)
    if args.command == "supplement":
        return supplement(args.panel, args.output)
    if args.command in ("report", "contrast"):
        return report(index, extra=args.command=="contrast")
    extra = args.command == "second"
    client = installed(args.python)
    if extra:
        primary = read(PRIMARY)
        if (index["index"] != primary["index"] or index["client"] != primary["client"]
                or primary["rows"].keys() != index["jobs"].keys()):
            raise ValueError("incomplete or unrelated primary panel")
        followup = dict(first=sha(PRIMARY), client=client)
        if FOLLOWUP.exists() and read(FOLLOWUP) != followup:
            raise ValueError("changed primary panel or second client")
        save(FOLLOWUP, followup)
    elif index["client"] != client:
        raise ValueError("changed installed reviewer")
    for key in args.jobs or index["jobs"]:
        for arm in PARENTS:
            exercise(key, arm, index["jobs"][key], args.python, args.backend, extra=extra)


if __name__ == "__main__":
    main()
