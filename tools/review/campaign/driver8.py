# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the public two-trial workflow literally, without a model or hidden grades.

Linux, from a frozen R8 campaign directory, with trusted local paths.
Run once per cohort. Only the audit subcommand reads archived editor branches.
Review-only children have no PATH or checkout. The optional host receives
the configured native environment and an explicit KiCad 10 CLI.

    nice -n 7 python3 -B driver8.py run /abs/venv/bin/python /abs/kicad-cli host8
    python3 -B driver8.py summary host8
    "$HASLAM_KICAD_PYTHON" driver8.py audit host8 --policies policies.json

To check a new kit against a prior host run in a fresh directory:

    nice -n 7 python3 -B driver8.py run /abs/new/bin/python /abs/kicad-cli host8-new \
        --script /abs/kit/review_trials.py --next
    "$HASLAM_KICAD_PYTHON" driver8.py replay host8-new --before host8 \
        --kit /abs/kit --python /abs/new/bin/python

For a progress report use --partial on the last two commands. Final runs
require every planned receipt, including failures. Compact bytes include
--next and the host's standard output. CPU includes waited-for children.
Peak RSS refers to the largest process sampled across the commands.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
from time import perf_counter

from fixtures8 import read, save, sha
from runtime8 import invoke


BOARD = "board.kicad_pcb"
DRIVER = Path(__file__).resolve().parents[1] / "review_trials.py"


def files(board):
    return {p.suffix: sha(p) for p in board.parent.glob("board.kicad_*")
            if p.suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru")}


def plans():
    result = {}
    for key, item in read(Path("starts.json")).items():
        if not item.get("source"):
            continue
        if not all(re.fullmatch(r"[a-zA-Z0-9_-]+", x) for x in (key,item["board"])):
            raise ValueError("invalid board or start")
        result[key] = item
    return result


def inputs(key, info):
    board = Path("starts") / key / BOARD
    loads = Path("data") / info["board"] / "loads.json"
    checks = Path("installed") / key / "checks.json"
    source = files(board)
    if source != {k: v for k, v in {
            ".kicad_pcb": info["board_sha256"], ".kicad_pro": info.get(".kicad_pro"),
            ".kicad_dru": info.get(".kicad_dru")}.items() if v is not None}:
        raise ValueError("unexpected input or rule change in " + key)
    return [board, "--loads", loads, "--checks", checks], dict(
        parent=source, loads_sha256=sha(loads), checks_sha256=sha(checks))


def native(exe, cli, script, args, folder, *, short=False):
    """Include the host startup and all editor subprocesses in wall and CPU time."""
    output = folder / "output.json"
    cmd = [str(exe), "-I", str(script), *map(str,args), "--report", str(folder/"request.json"),
           "--out", str(folder/"trials"), "--kicad-cli", str(cli)]
    if short:
        cmd.append("--next")
    with output.open("xb") as out, (folder/"host.log").open("xb") as log:
        begin = perf_counter()
        with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=log) as proc:
            _, status, res = os.wait4(proc.pid, 0)
            proc.returncode = os.waitstatus_to_exitcode(status)
        elapsed = perf_counter() - begin
    return dict(task="host", exit=proc.returncode, wall_s=elapsed, cpu_s=res.ru_utime+res.ru_stime,
                max_rss_KiB=res.ru_maxrss, output_B=output.stat().st_size)


def evidence_files(folder):
    return {p.relative_to(folder).as_posix(): sha(p) for p in sorted(folder.rglob("*"))
            if p.name!="receipt.json" and p.suffix in (".json", ".kicad_pcb", ".kicad_dru", ".kicad_pro")}


def run_one(key, info, folder, exe, cli, *, short=False, peer=None, switches=None):
    args, fingerprint = inputs(key, info)
    parent = info["board_sha256"]
    folder.mkdir()
    rows = []
    stage = "request_error"
    run, report = invoke(exe, folder, "request", *args, "--pitch", ".5", "--refine", "--assist")
    rows.append(run)
    selected = None
    candidate = None
    if report is not None:
        if report["board_sha256"] != parent:
            raise ValueError("wrong request board")
        stage = "card_error"
        step, card = invoke(exe, folder, "next", "--report", folder/"request.json", "--next")
        rows.append(step)
        if card is not None:
            if card["board_sha256"] != parent:
                raise ValueError("wrong next card")
            stage = "blocked"
            if isinstance(card.get("trial"), dict):
                if switches:
                    options = expected_ids(report,card,switches)
                    if switches=="all":
                        for uid in options:
                            args = [*args,"--variant",uid]
                    else:
                        args = [*args,"--count",str(len(options))]
                if peer is not None and peer.get(key) is not None:
                    path, candidate = peer[key]
                    if files(path)!=candidate:
                        raise ValueError("saved candidate changed before checking")
                    args = [*args,"--candidate",path]
                call = native(exe, cli, folder.parent/"review_trials.py", args, folder, short=short)
                rows.append(call)
                stage = "host_error"
                if call["exit"] in (0,1) and call["output_B"]:
                    response = read(folder/"output.json")
                    result = read(folder/"trials"/"result.json")
                    selected = result["selected"]
                    if result["parent_sha256"] != parent or response["selected"] != selected:
                        raise ValueError("host decision does not match its evidence")
                    stage = "withheld" if selected is None else "retained" if selected=="input" else "selected"
    if inputs(key, info)[1] != fingerprint:
        raise ValueError("input changed during review")
    data = dict(key=key, board=info["board"], group=info["group"], selected=selected,
                status=stage, timing=rows, files=evidence_files(folder), **fingerprint)
    if peer is not None:
        if candidate is not None and files(peer[key][0])!=candidate:
            raise ValueError("saved candidate changed during review")
        data["candidate"] = candidate
    if switches:
        data["switches"] = switches
    save(folder/"receipt.json", data)
    print(key, stage, selected, round(sum(x["wall_s"] for x in rows), 2), flush=True)


def run(out, exe, cli, driver=DRIVER, short=False, switches=None):
    if any(not p.is_absolute() or not os.access(p,os.X_OK) for p in (exe,cli)):
        raise ValueError("supply absolute paths to trusted local executables")
    if not driver.is_absolute() or not driver.is_file():
        raise ValueError("supply the exact absolute path to the trusted host script")
    jobs = plans()
    # Check all parents before issuing the first job.
    for key, info in jobs.items():
        inputs(key,info)
    out.mkdir(parents=True)
    script = out/"review_trials.py"
    script.write_bytes(driver.read_bytes())
    package = list(exe.parent.parent.glob("lib/python*/site-packages/haslam_review-*.dist-info/RECORD"))
    save(out/"plan.json", dict(schema="haslam.benchmark.host/1", keys=list(jobs),
                              starts_sha256=sha(Path("starts.json")), host_sha256=sha(script),
                              record_sha256=sha(package[0]) if len(package)==1 else None,
                              host_next=short, **({"switches":switches} if switches else {}),
                              worker_priority=os.getpriority(os.PRIO_PROCESS,0)))
    for key, info in jobs.items():
        run_one(key, info, out/key, exe, cli, short=short, switches=switches)


def totals(times):
    return dict(wall_s=sum(t["wall_s"] for t in times), cpu_s=sum(t["cpu_s"] for t in times),
                max_rss_KiB=max(t["max_rss_KiB"] for t in times),
                compact_B=sum(t["output_B"] for t in times if t["task"] in ("next", "host")),
                request_B=sum(t["output_B"] for t in times if t["task"]=="request"))


def delta(before, after):
    """Retain increases, decreases and substitutions even at equal total count."""
    change = Counter(after)
    change.subtract(before)
    return {k:v for k,v in sorted(change.items()) if v}


def native_record(path, source):
    if not path.exists():
        if source:
            raise ValueError("missing DRC report")
        return None
    raw = read(path)
    if raw["source"]!=BOARD or "error" not in raw["included_severities"]:
        raise ValueError("incomplete DRC report")
    data = dict(opens=len(raw["unconnected_items"]), version=raw["kicad_version"],
                ignored=[r["key"] for r in raw["ignored_checks"]])
    for label in ("error","warning"):
        data[label+"s"] = dict(Counter(r["type"] for r in raw["violations"] if r["severity"]==label))
    if source and any(source[k]!=v for k,v in data.items()):
        raise ValueError("native evidence changed")
    return data


def expected_ids(report, card, switches=None):
    if not card.get("trial"):
        return []
    ids = [item["id"] for item in report["assist"]["variants"]]
    if not ids or len(ids)!=len(set(ids)) or card["trial"]["id"]!=ids[0]:
        raise ValueError("changed trial order")
    second = card["trial"].get("without_compact_additions")
    if second:
        if second["id"] not in ids[1:]:
            raise ValueError("invalid alternate ID")
        order = [ids[0],second["id"]]
    else:
        order = ids[:2]
    if switches:
        additions = [t["id"] for t in report["assist"]["variants"] if t["kind"].startswith("switch-")]
        middle = card["trial"].get("limited_compact_additions")
        if middle:
            if middle["id"] not in additions:
                raise ValueError("missing intermediate proposal")
            if middle["id"] not in order:
                order.append(middle["id"])
        if switches=="all":
            order.extend(k for k in additions if k not in order)
    return order


def summarize(key, info, folder):
    rec = read(folder/"receipt.json")
    _, original = inputs(key,info)
    if (key!=rec["key"] or any(rec[k]!=v for k,v in original.items())
            or rec["files"]!=evidence_files(folder)):
        raise ValueError("changed input or evidence for "+key)
    record = dict(rec, rows={}, receipt_sha256=sha(folder/"receipt.json"), **totals(rec["timing"]))
    if rec["status"] in ("request_error","card_error"):
        return record
    req, card = read(folder/"request.json"), read(folder/"next.json")
    if any(r["board_sha256"]!=rec["parent"][".kicad_pcb"] for r in (req,card)):
        raise ValueError("mismatched review")
    record.update(emitted=expected_ids(req,card,rec.get("switches")), step=card["step"])
    if rec["status"] in ("blocked","host_error"):
        return record
    host = folder/"trials"
    result = read(host/"result.json")
    brief = read(folder/"output.json")
    if result["parent_sha256"]!=rec["parent"][".kicad_pcb"] or (
            result["selected"]!=rec["selected"] or brief["selected"]!=rec["selected"]):
        raise ValueError("changed decision")
    decision = result.get("decision",{})
    other = decision.get("alternative")
    record.update(alternative=other and other["choice"], unresolved=decision.get("unresolved",{}),
                  table=result.get("table"), host_elapsed_s=result["elapsed_s"])
    names = ["input", *[f"trial-{i:02d}" for i in range(1,1+len(record["emitted"]))]]
    expected = [None,*record["emitted"]]
    if rec.get("candidate") is not None:
        names.append("candidate")
        expected.append(None)
    actual = list(result["rows"])
    if actual!=names and not (actual==["input"] and result["rows"]["input"]["status"]!="checked"):
        raise ValueError("host did not follow default trial order")
    for name, vid in zip(actual, expected):
        row = result["rows"][name]
        if name=="candidate" and (row["kind"]!="candidate" or
                row["input_sha256"]!=rec["candidate"][".kicad_pcb"]):
            raise ValueError("different supplied candidate")
        if row["id"]!=vid:
            raise ValueError("different trial than issued")
        item = record["rows"][name] = {k:row[k] for k in ("id","kind","status","protected_changes") if k in row}
        target = host/name
        stage = target/"stage.json"
        if stage.exists():
            receipt = read(stage)
            if receipt["variant"]!=vid or receipt["parent_sha256"]!=result["parent_sha256"]:
                raise ValueError("staged a different edit")
            item["staged_sha256"] = receipt["board_sha256"]
        if not stage.exists() and vid and row.get("native"):
            raise ValueError("missing stage evidence")
        item["files"] = files(target/BOARD)
        if row.get("native") and item["files"][".kicad_pcb"]!=row["native"]["board_sha256"]:
            raise ValueError("changed board after native checks")
        native_row = native_record(target/"drc.json",row.get("native"))
        if native_row is not None:
            item["native"] = native_row
            baseline = record["rows"]["input"].get("native")
            if baseline is not None:
                item["warning_delta"] = delta(baseline["warnings"],native_row["warnings"])
                if row.get("native") and item["warning_delta"]!=brief["trials"][name].get("warning_delta_by_type",{}):
                    raise ValueError("warning changes differ from host output")
    for choice in (rec["selected"],record["alternative"]):
        if choice and (record["rows"][choice]["status"]!="checked" or choice in record["unresolved"]):
            raise ValueError("selected an unchecked or unresolved layout")
    return record


def digest_counts(counts):
    """Hash object multiplicity independently of the CAD object's UUID or order."""
    return sha256(json.dumps(sorted(counts.items(),key=lambda t:repr(t[0])),
                              ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def geometry(path, *, locked=False):
    # KiCad Python is needed only here. Read saved copper without changing it.
    from staging8 import k, solids, protected_fills
    board = k.LoadBoard(str(path))
    nets = {z.GetNetname() for z in board.Zones()}
    routes = solids(board)
    data = routes,protected_fills(board,nets)
    if not locked:
        return data
    fixed = Counter((f.GetReference(),f.GetPosition().x,f.GetPosition().y,
                     f.GetOrientationDegrees(),int(f.GetLayer()))
                    for f in board.GetFootprints() if f.IsLocked())
    copper = Counter({k:v for k,v in routes.items() if k[-1]})
    return data + ((fixed,copper),)


def compare_geometry(first, second):
    def compare(a, b):
        return dict(public=digest_counts(a), archived=digest_counts(b),
                    differences=sum((a-b).values())+sum((b-a).values()))
    return dict(solids=compare(first[0],second[0]), edges=compare(first[1],second[1]))


def _digest(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",",":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def verified_variants(report):
    """Verify the version-bound IDs independently before matching the edit payloads."""
    binding = {k:report[k] for k in ("board_sha256","design_sha256","fill_inputs_sha256",
                                   "loads_sha256","checks_sha256","solver_version")}
    if "intent_sha256" in report.get("inspect",{}):
        binding["intent_sha256"] = report["inspect"]["intent_sha256"]
    policy = report["assist"]["policy"]
    variants = {}
    for item in report["assist"]["variants"]:
        proposal = {k:v for k,v in item.items() if k!="id"}
        vid = _digest([binding,policy,proposal])[:16]
        if vid!=item["id"] or vid in variants:
            raise ValueError("invalid or repeated version-bound trial ID")
        variants[vid] = proposal
    return variants


def native_text(path):
    """Second comparison on KiCad 10 CLI output, retaining footprint and rule details.

    Discard UUID lines and ignore order of top-level objects only. This is
    extra evidence alongside the independent native solids and fill edges.
    """
    raw = re.sub(rb'(?m)^\t+\(uuid "[0-9a-fA-F-]+"\)\r?\n', b'', path.read_bytes())
    return sorted(re.split(rb'(?m)(?=^\t\()',raw))


def directions(base, row):
    """Independent bounds on every reported axis, including least favorable net combinations."""
    def limits(samples, axis):
        if axis in ("probe_W","max_drop_V"):
            prefix, combine = ("loss_W/",math.fsum) if axis=="probe_W" else ("drop_V/",max)
            by_net = [v for k,v in samples.items() if k.startswith(prefix)]
            return tuple(combine(map(bound,by_net)) for bound in (min,max))
        return min(samples[axis]),max(samples[axis])
    result = {}
    for metric in base.keys() & row.keys():
        a,b = limits(base,metric),limits(row,metric)
        result[metric] = ("lower" if b[1]<a[0] else "higher" if b[0]>a[1]
                          else "same" if b==a else "overlap")
    return result


def _drift(stats, label, old, new):
    """Keep native units and the largest absolute change without a pass threshold."""
    for metric in old.keys() & new.keys():
        group = stats.setdefault(metric.split("/")[0],dict(count=0,different=0,max_abs=0,max_relative=0))
        for i,(x,y) in enumerate(zip(old[metric],new[metric],strict=True)):
            group["count"] += 1
            if x!=y:
                group["different"] += 1
                delta = abs(x-y)
                if delta>group["max_abs"]:
                    group.update(max_abs=delta,at=[label,metric,i],values=[x,y])
                group["max_relative"] = max(group["max_relative"],delta/max(abs(x),abs(y)))


def _check_short(data, comparison):
    """Rebuild the displayed numbers from saved evidence, independent of the reviewer."""
    records = comparison["records"]
    base = records[comparison["baseline"]]
    def fmt(v):
        return float(f"{v:.6g}")
    x = base["samples"]
    if (data["frontier_count"]!=len(comparison["frontier"])
            or any(data[k]!=comparison[k] for k in ("baseline","prefer","recommended"))
            or data["input"]!=dict(probe_uW=fmt(x["probe_W"][-1]*1e6),
                                   worst_mV=fmt(x["max_drop_V"][-1]*1e3))
            or data.get("missing",[])!=comparison["missing"]
            or data.get("unresolved",[])!=sorted(comparison["unresolved"])):
        raise ValueError("compact decision disagrees with the full comparison")
    contacts = {name:r["contact_limits"] for name,r in records.items() if r.get("contact_limits")}
    if contacts and len(contacts)==len(records) and all(c==base["contact_limits"] for c in contacts.values()):
        expected = base["contact_limits"]
    else:
        expected = dict(count=len(contacts),boards=contacts) if contacts else None
    if data.get("contact_limits")!=expected:
        raise ValueError("missing or incorrect contact caveat on native decision")
    costs = {}
    for which in ("primary","alternative"):
        if which not in data:
            continue
        shown = data[which]
        record = records[shown["choice"]]
        y = record["samples"]
        changes = directions(x,y)
        higher = {m:fmt(y[m][-1]-x[m][-1]) for m,v in changes.items() if v=="higher"}
        warnings = sorted(set(record["land_warnings"])-set(base["land_warnings"])) if "land_warnings" in changes else []
        physical = ("area_mm2/","plate_pF/","facing_mm2/","facing_pF/")
        costs[which] = {m for m in changes if m.startswith(physical) and max(y[m])>min(x[m])}
        costs[which].update("land/"+ref for ref in warnings)
        # Keep the opposing net visible even if the total overlap falls.
        # A previously unmeasured source is unknown, not a new victim.
        concerns = []
        for source in base.get("facing",{}).keys() & record.get("facing",{}).keys():
            prior = base["facing"][source]
            for victim,after in record["facing"][source].items():
                if victim not in prior:
                    concerns.append((source,victim,"new"))
                elif any(after[u] is not None and prior[victim][u] is not None
                         and after[u]>prior[victim][u] for u in ("mm2","pF")):
                    concerns.append((source,victim,"increased"))
        if sorted(concerns)!=sorted((c["source"],c["opposite"],c["change"])
                                    for c in shown.get("check_facing",[])):
            raise ValueError("wrong opposing net or change on compact decision")
        signs = sorted(m for m,v in record.get("signed",{}).items() if m in base["signed"]
                       and min(v+base["signed"][m])<0<max(v+base["signed"][m]))
        if (shown["after_uW"]!=fmt(y["probe_W"][-1]*1e6)
                or shown["saved_uW"]!=fmt((x["probe_W"][-1]-y["probe_W"][-1])*1e6)
                or shown["worst_mV"]!=fmt(y["max_drop_V"][-1]*1e3)
                or shown["loss"]!=changes["probe_W"] or shown["drop"]!=changes["max_drop_V"]
                or shown.get("higher_delta",{})!=higher
                or shown.get("overlap",[])!=sorted(m for m,v in changes.items() if v=="overlap")
                or shown.get("sign_changes",[])!=signs
                or shown.get("conditional_nets",[])!=record.get("conditional_nets",[])
                or shown.get("check_returns",[])!=sorted(record.get("return_concerns",{}))
                or ("land_warnings" not in changes and shown.get("land_balance")!="unknown")
                or shown.get("new_land_warnings",[])!=warnings):
            raise ValueError("compact trial disagrees with samples or warnings")
    if "alternative" in costs and (not costs["alternative"]<costs["primary"]
            or data["alternative"]["avoids"]!=sorted(costs["primary"]-costs["alternative"])):
        raise ValueError("unsupported compact trade-off")


def width_request(stroke, request):
    """Check the card against the first actual proposal and its saved-fill witness."""
    uid,net = stroke["uuid"],stroke["net"]
    evidence = request["guide"]["nets"][net]
    target, = [t for t in evidence["tracks"] if t["uuid"]==uid]
    direct = request["assist"]["variants"][0]["edit"].get("tracks",{}).get(uid)
    if (stroke["policy"]!=evidence["policy"] or stroke["width_mm"]!=target["width_mm"]
            or stroke["direct_resize_mm"]!=direct):
        raise ValueError("wrong width request or role on highest-loss trace")
    test = target["trial"]
    limit = test.get("centered_limit_mm")
    blocker = test.get("blocker") or {}
    warning = stroke.get("refill")
    crosses = (direct is not None and limit is not None and direct>limit and blocker.get("kind")=="fill")
    if crosses!=bool(warning) or (warning and (warning["net"]!=blocker["net"]
            or warning["fixed_fill_limit_mm"]!=limit or "refill" not in warning["action"].lower())):
        raise ValueError("incorrect fixed-fill caveat on width request")
    out = dict(uuid=uid,net=net,policy=evidence["policy"],width_mm=target["width_mm"],
               requested_mm=direct,refill=warning["net"] if warning else None)
    if "isolated_mohm_per_mm" in stroke or "exclusive_pct_of_net" in stroke:
        thickness = request["assumptions"]["copper_mm"][stroke["layer"]]
        resistance = .0172/(stroke["width_mm"]*thickness)
        fraction = 100*(target["exclusive_loss_W"]/request["results"][net]["loss_W"])
        if (stroke.get("isolated_mohm_per_mm")!=float(f"{resistance:.5g}") or
                stroke.get("exclusive_pct_of_net")!=float(f"{fraction:.5g}")):
            raise ValueError("incorrect isolated resistance or share of rail loss")
        out.update(isolated_mohm_per_mm=resistance,pct_of_net=fraction)
    return out


def contact_evidence(card, request):
    """Every loaded net with unresolved contacts must be visible on the initial card."""
    raw = request.get("connectivity",{}).get("contact_limits",[])
    announced = card.get("contact_limits",{})
    nets = set(announced.get("by_net",{}))
    if any(r["net"] in request.get("results",{}) and r["net"] not in nets for r in raw):
        raise ValueError("missing loaded contact caveat")
    if announced:
        items = [r for r in raw if r["net"] in nets]
        isolated = [r for r in items if not r["alternate_path"]]
        if (Counter(r["net"] for r in items)!=announced["by_net"]
                or len(isolated)!=announced["without_alternate"]
                or isolated and announced.get("witness") not in isolated):
            raise ValueError("incorrect contact count or alternate path")
        return dict(by_net=announced["by_net"],without_alternate=len(isolated))


def guidance(folder, row, request, locks=None):
    """The compact view must carry actionable reasons, even if no trial is selected."""
    card = read(folder/"next.json")
    notes = {}
    if limits := contact_evidence(card,request):
        notes["contacts"] = limits
    if locks and any(locks):
        fixed,copper = locks
        notes["locks"] = dict(footprints=sum(fixed.values()),routes=sum(copper.values()))
        if card.get("trial") and "lock" not in card["step"].lower():
            raise ValueError("lost lock check")
    if request.get("teardrops"):
        counts = card["teardrops"]
        if any(request["teardrops"][k]!=v for k,v in counts.items()) or "refill" not in counts["action"].lower():
            raise ValueError("missing teardrop warning on initial card")
        notes["teardrops"] = counts
    absent = sum(x["status"]!="saved_unverified" for x in request["zone_layers"])
    if absent:
        if row["status"]!="blocked" or "fill" not in card["step"].lower() or card.get("trial"):
            raise ValueError("unverified fills were not held for review")
        notes["incomplete"] = dict(layers=absent,step=card["step"])
    if row["status"]=="blocked":
        return notes
    if card.get("trial") and card["roles"]["preserve_nets"]!=request["assist"]["policy"]["preserve_nets"]:
        raise ValueError("lost protected nets on initial card")
    stroke = card.get("largest_exclusive_stroke",{})
    if stroke.get("uuid") and "policy" in stroke:
        notes["width"] = width_request(stroke,request)
    full,view = read(folder/"trials"/"result.json"),read(folder/"output.json")
    expected = full.get("next")
    if (expected and full.get("teardrops",{}).get("after_refill") and
            "teardrops" not in (view["decision"] or {})):
        # A native host can de-duplicate the standalone comparison reminder
        # when the regenerated counts remain on its top-level card.
        expected = {k:v for k,v in expected.items() if k!="teardrops"}
    if ("table" in view or view["decision"]!=expected or view["pending"]!=full["pending"]
            or set(view["trials"])!=set(row["rows"])):
        raise ValueError("expected the complete native --next view")
    for name,data in view["trials"].items():
        source = row["rows"][name]
        if data["status"]!=source["status"] or data["kind"]!=source["kind"]:
            raise ValueError("changed trial status")
        if source.get("protected_changes"):
            witness = data["protected_changes"]
            expected = source["protected_changes"]
            if (source["status"]!="failed" or row["selected"]==name or not data.get("reason")
                    or witness["layers"]!=expected["layers"][:2] or witness["layer_count"]!=len(expected["layers"])):
                raise ValueError("lost protected copper witness")
            notes["protected"] = dict(name=name,reason=data["reason"],layers=witness["layers"])
        if full["rows"][name].get("native"):
            n = source["native"]
            if (data["opens"]!=n["opens"] or data["errors"]!=n["errors"]
                    or data["warnings"]!=sum(n["warnings"].values()) or data["ignored"]!=len(n["ignored"])):
                raise ValueError("missing native checks in --next")
    if "teardrops" in notes or "teardrops" in view:
        observed = notes["regenerated"] = view["teardrops"]
        if observed!=full["teardrops"] or "refill" not in observed["action"].lower():
            raise ValueError("lost native teardrop warning")
        sources = {"source":request,**{k:r["native"] for k,r in full["rows"].items() if "native" in r}}
        for name,evidence in sources.items():
            counts = observed["source"] if name=="source" else observed["after_refill"][name]
            if any(counts[k]!=(evidence.get("teardrops") or {}).get(k,0)
                   for k in ("enabled_items","generated_zones","generated_with_fill")):
                raise ValueError("incorrect native teardrop counts")
    if row["selected"]:
        short = view["decision"]
        if (short["primary"]["choice"]!=row["selected"]
                or short.get("alternative",{}).get("choice")!=row.get("alternative")):
            raise ValueError("compact decision differs from full primary or alternative")
        _check_short(short,read(folder/"trials"/"comparison.json"))
    return notes


def _layout_pair(label, old, new, earlier, later, v0, v1, locks):
    """Bind exact edit, regenerated ID, native geometry, rules and checks separately."""
    if not old or not new:
        return dict(missing="before" if not old else "after")
    pair = dict(status=old["status"]==new["status"], native=old.get("native")==new.get("native"),
                protected=old.get("protected_changes")==new.get("protected_changes"))
    if label!="input":
        a,b = v0[old["id"]],v1[new["id"]]
        pair.update(ids=[old["id"],new["id"]],edit=a["edit"]==b["edit"],proposal=a==b)
    if any(".kicad_pcb" not in x["files"] for x in (old,new)):
        return pair
    first,second = (p/"trials"/label/BOARD for p in (earlier,later))
    left,right = geometry(first,locked=True),geometry(second,locked=True)
    result = compare_geometry(left,right)
    pair.update(bytes=old["files"]==new["files"], text=native_text(first)==native_text(second),
                before_sha256=old["files"][".kicad_pcb"], after_sha256=new["files"][".kicad_pcb"],
                locks=locks==left[2]==right[2],
                rules=all(old["files"].get(k)==new["files"].get(k) for k in (".kicad_pro",".kicad_dru")),
                solids=not result["solids"]["differences"], edges=not result["edges"]["differences"])
    if not (pair["solids"] and pair["edges"]):
        pair["differences"] = result
    return pair


def _readouts(key, earlier, later, pairs, drift):
    paths = [p/"trials"/"comparison.json" for p in (earlier,later)]
    if not all(p.exists() for p in paths):
        return {"missing_comparison":True} if any(p.exists() for p in paths) else {}
    a,b = map(read,paths)
    result = dict(frontier=a["frontier"]==b["frontier"],directions=0,changes=[],evidence_changes=[],
                  added_axes=[],removed_axes=[],
                  signs=a["sign_changes"]==b["sign_changes"],missing=a["missing"]==b["missing"],
                  dominates=a["dominated_by"]==b["dominated_by"])
    for name in sorted(a["records"].keys() | b["records"].keys()):
        if not all(name in q["records"] for q in (a,b)):
            result["evidence_changes"].append([name,"missing record"])
            continue
        old,new = (q["records"][name] for q in (a,b))
        for axis in ("land_warnings","conditional_nets","issues","missing"):
            if old[axis]!=new[axis]:
                result["evidence_changes"].append([name,axis,old[axis],new[axis]])
        if pairs[name].get("edges") and pairs[name].get("solids"):
            _drift(drift,key+"/"+name,old["samples"],new["samples"])
        if name!=a["baseline"]:
            x,y = (directions(q["records"][q["baseline"]]["samples"],q["records"][name]["samples"])
                   for q in (a,b))
            result["directions"] += len(x.keys() & y.keys())
            result["added_axes"].extend([name,k,y[k]] for k in sorted(y.keys()-x.keys()))
            result["removed_axes"].extend([name,k,x[k]] for k in sorted(x.keys()-y.keys()))
            for axis in sorted(x.keys() & y.keys()):
                if x[axis]!=y[axis]:
                    result["changes"].append([name,axis,x[axis],y[axis]])
    return result


def archived_trial(key, vid, edit, parent):
    receipt = read(Path("starts")/key/"shipped"/"dispatch.json")
    issued = {v["branch"] for v in receipt.values() if v.get("id")==vid}
    if not issued:
        return None
    if len(issued)!=1:
        raise ValueError("ambiguous receipt")
    name, = issued
    if not re.fullmatch("[a-zA-Z0-9_-]+",name):
        raise ValueError("invalid branch")
    branch = Path("live")/key/name
    old = read(branch/"outcome.json")
    if old["parent"]!="start" or files(branch/"input"/BOARD)!=parent:
        raise ValueError("archive and host parents differ")
    if edit.get("tracks"):
        short = {k[:8]:v for k,v in edit["tracks"].items()}
        if len(short)!=len(edit["tracks"]):
            raise ValueError("ambiguous track")
        edit = dict(edit,tracks=short)
    if read(branch/"decision.json")!=edit:
        raise ValueError("same ID, different editor action")
    if old.get("board_sha256") and sha(branch/BOARD)!=old["board_sha256"]:
        raise ValueError("changed archived geometry")
    return name


def audit(row, folder, policy):
    key = row["key"]
    # Compare to the frozen no-model invocation only after both public
    # decisions are fixed. In particular a blocked card can still have
    # internal variants, but none may be counted as a public suggestion.
    if "emitted" in row:
        source = Path("installed" if row["group"]=="external" else "autonomous")/key
        old, card = read(source/"request.json"),read(source/"next.json")
        if any(r["board_sha256"]!=row["parent"][".kicad_pcb"] for r in (old,card)):
            raise ValueError("changed frozen driver parent")
        before = expected_ids(old,card)
        row.update(archived_ids=before, matching_ids=before==row["emitted"])
    if row["rows"]:
        request = read(folder/"request.json")
        variants = {item["id"]:item for item in request["assist"]["variants"]}
    for layout, item in row["rows"].items():
        branch = "start"
        if item["id"]:
            branch = archived_trial(key,item["id"],variants[item["id"]]["edit"],row["parent"])
        item["branch"] = branch
        if not branch or ".kicad_pcb" not in item["files"]:
            continue
        archived = Path("starts")/key/BOARD if branch=="start" else Path("live")/key/branch/BOARD
        if not archived.is_file():
            continue
        board = folder/"trials"/layout/BOARD
        result = compare_geometry(geometry(board), geometry(archived))
        ref = files(archived)
        item.update(archived_sha256=ref[".kicad_pcb"], byte_match=ref==item["files"], geometry=result,
                    same_rules={k:v for k,v in item["files"].items() if k!=".kicad_pcb"}==
                               {k:v for k,v in ref.items() if k!=".kicad_pcb"})
    # A failed or blocked edit has only the original as fallback. This is not
    # a successful decision and its status stays separate in the summary.
    for name, chosen in (("driver2",row["selected"]),("driver2alt",row.get("alternative") or row["selected"])):
        actual = row["rows"][chosen]["branch"] if chosen else "start"
        row[name] = dict(branch=actual)
        if name in policy:
            expected = policy[name]["branch"]
            row[name].update(expected=expected,match=expected==actual)


def aggregate(rows):
    trials = [r for x in rows.values() for k,r in x["rows"].items() if k!="input"]
    chosen = [x["rows"][x["selected"]] for x in rows.values() if x["status"]=="selected"]
    result = dict(starts=len(rows), outcomes=dict(Counter(x["status"] for x in rows.values())),
                  statuses=dict(Counter(x["status"] for x in trials)), attempts=len(trials),
                  alternatives=sum(bool(x.get("alternative")) for x in rows.values()),
                  with_new_warnings=sum(any(n>0 for n in r.get("warning_delta",{}).values()) for r in chosen))
    result["native_warnings"] = {}
    for label,group in (("trials",trials),("selected",chosen)):
        issued = [t for t in group if "warning_delta" in t]
        result["native_warnings"][label] = dict(
            compared=len(issued),
            increased=dict(Counter(k for t in issued for k,n in t["warning_delta"].items() if n>0)),
            decreased=dict(Counter(k for t in issued for k,n in t["warning_delta"].items() if n<0)))
    if rows:
        from statistics import median
        for metric in ("wall_s","cpu_s","max_rss_KiB","compact_B","request_B"):
            values = [x[metric] for x in rows.values()]
            result[metric] = dict(median=median(values),max=max(values))
            if metric!="max_rss_KiB":
                result[metric]["total"] = sum(values)
        for label in ("request","next","host"):
            samples = [t for r in rows.values() for t in r["timing"] if t["task"]==label]
            if samples:
                result[label] = dict(count=len(samples),exits=dict(Counter(t["exit"] for t in samples)),
                                     **{"median_"+m:median(t[m] for t in samples)
                                        for m in ("wall_s","cpu_s","max_rss_KiB","output_B")})
    if any("driver2" in x for x in rows.values()):
        result["id_disagreement"] = [k for k,x in rows.items() if x.get("matching_ids") is False]
        result["geometry"] = {}
        for label,group in (("trials",trials),("selected",chosen)):
            checked = [t for t in group if t.get("geometry")]
            result["geometry"][label] = dict(
                checked=len(checked),byte_match=sum(t["byte_match"] for t in checked),
                matched=sum(t["same_rules"] and not any(x["differences"] for x in t["geometry"].values())
                            for t in checked))
    for name in ("driver2","driver2alt"):
        result[name+"_comparisons"] = sum("match" in x.get(name,{}) for x in rows.values())
        result[name+"_disagreement"] = [key for key,x in rows.items() if x.get(name,{}).get("match") is False]
    return result


def checked_plan(out, jobs):
    plan = read(out/"plan.json")
    if (plan["keys"]!=list(jobs) or plan["starts_sha256"]!=sha(Path("starts.json"))
            or plan["host_sha256"]!=sha(out/"review_trials.py")):
        raise ValueError("changed plan or host")
    return plan


def _pair_summary(rows, group):
    items = [t for x in rows.values() for k,t in x["layouts"].items() if (k=="input")==(group=="input")]
    fields = ["status","native","protected","rules","solids","edges","locks","bytes","text"]
    if group!="input":
        fields.extend(["proposal","edit"])
    return dict(count=len(items),**{key:sum(bool(t.get(key)) for t in items) for key in fields})


def kit_identity(plan, kit, python):
    """Verify every package file from the exact local wheel, without an install."""
    from zipfile import ZipFile
    wheel, = (kit/"dist").glob("haslam_review-*.whl")
    record, = python.parent.parent.glob("lib/python*/site-packages/haslam_review-*.dist-info/RECORD")
    if (sha(record)!=plan["record_sha256"] or
            sha(kit/"tools/review/review_trials.py")!=plan["host_sha256"]):
        raise ValueError("release kit host or installation changed")
    with ZipFile(wheel) as package:
        expected = {n:sha256(package.read(n)).hexdigest() for n in package.namelist()
                    if n.startswith("haslam_review/") and not n.endswith("/")}
    base = record.parent.parent
    actual = {p.relative_to(base).as_posix():sha(p) for p in (base/"haslam_review").rglob("*")
              if p.is_file() and "__pycache__" not in p.parts}
    if not expected or expected!=actual:
        raise ValueError("installed code does not match the release wheel")
    return dict(wheel_sha256=sha(wheel),host_sha256=plan["host_sha256"],
                record_sha256=sha(record),package_files=len(actual))


def replay(before, out, *, partial=False, kit=None, python=None):
    """Compare the literal release workflow only after both choices are saved."""
    jobs = plans()
    old_plan,plan = (checked_plan(p,jobs) for p in (before,out))
    if bool(kit)!=bool(python):
        raise ValueError("provide both --kit and --python to verify package files")
    package = kit_identity(plan,kit,python) if kit else None
    frozen = read(before/"summary.json")
    if (frozen["plan_sha256"]!=sha(before/"plan.json") or frozen["pending"] or not plan.get("host_next")
            or not old_plan["record_sha256"] or not plan["record_sha256"]):
        raise ValueError("expected a complete prior summary and a fresh --next run")
    rows,drift,versions = {},{},set()
    previous,current = {},{}
    for key,info in jobs.items():
        earlier,later = before/key,out/key
        if partial and not (later/"receipt.json").exists():
            continue
        old = previous[key] = summarize(key,info,earlier)
        new = current[key] = summarize(key,info,later)
        if old["receipt_sha256"]!=frozen["records"][key]["receipt_sha256"]:
            raise ValueError("changed original host receipt for "+key)
        a,b = (read(p/"request.json") for p in (earlier,later))
        v0,v1 = verified_variants(a),verified_variants(b)
        versions.add((a["solver_version"],b["solver_version"]))
        if a["solver_version"]==b["solver_version"] or v0.keys() & v1.keys():
            raise ValueError("expected distinct release versions and trial IDs")
        binding = ("board_sha256","design_sha256","fill_inputs_sha256","loads_sha256","checks_sha256")
        if (any(a[k]!=b[k] for k in binding) or a["assist"]["policy"]!=b["assist"]["policy"]):
            raise ValueError("changed input, checks or policy for "+key)
        locks = geometry(Path("starts")/key/BOARD,locked=True)[2]
        pairs = {name:_layout_pair(name,old["rows"].get(name),new["rows"].get(name),
                                  earlier,later,v0,v1,locks) for name in sorted(old["rows"].keys() | new["rows"].keys())}
        rows[key] = dict(receipts=[old["receipt_sha256"],new["receipt_sha256"]],
                         first_results=a["results"]==b["results"],guidance=guidance(later,new,b,locks),
                         proposal_counts=[len(v0),len(v1)],same_menu=list(v0.values())==list(v1.values()),
                         outcomes=[[r["status"],r["selected"],r.get("alternative")] for r in (old,new)],
                         layouts=pairs,measurement=_readouts(key,earlier,later,pairs,drift))
    if len(versions)>1:
        raise ValueError("mixed versions in replay")
    data = [x["measurement"] for x in rows.values() if x["measurement"]]
    summary = dict(starts=len(rows),input=_pair_summary(rows,"input"),trials=_pair_summary(rows,"trials"),
                   choices=sum(x["outcomes"][0]==x["outcomes"][1] for x in rows.values()),
                   same_menu=sum(x["same_menu"] for x in rows.values()),
                   initial_results=sum(x["first_results"] for x in rows.values()),
                   comparisons=len(data),frontiers=sum(bool(r.get("frontier")) for r in data),
                   dominance=sum(bool(r.get("dominates")) for r in data),
                   directions=sum(r.get("directions",0) for r in data),
                   direction_changes=sum(len(r.get("changes",[])) for r in data),
                   evidence_changes=sum(len(r.get("evidence_changes",[])) for r in data),
                   sign_sets=sum(bool(r.get("signs")) for r in data),
                   locked={k:sum(x["guidance"].get("locks",{}).get(k,0) for x in rows.values())
                           for k in ("footprints","routes")},
                   guidance={k:sorted(key for key,x in rows.items() if k in x["guidance"])
                             for k in ("incomplete","protected","teardrops","regenerated")})
    for group in ("added_axes","removed_axes"):
        observed = Counter(axis.split("/")[0] for r in data for _,axis,_ in r.get(group,[]))
        summary[group] = sum(observed.values())
        summary[group+"_by_type"] = dict(observed)
    widths = [x["guidance"]["width"] for x in rows.values() if "width" in x["guidance"]]
    if widths:
        summary["width_cards"] = dict(checked=len(widths),
                                      direct=sum(w["requested_mm"] is not None for w in widths),
                                      scaled=sum("isolated_mohm_per_mm" in w for w in widths),
                                      refill=sum(bool(w["refill"]) for w in widths))
    contacts = [x["guidance"]["contacts"] for x in rows.values() if "contacts" in x["guidance"]]
    if contacts:
        summary["contact_cards"] = dict(checked=len(contacts),items=sum(sum(c["by_net"].values()) for c in contacts),
                                        without_alternate=sum(c["without_alternate"] for c in contacts))
    report = dict(schema="haslam.benchmark.host_replay/1",versions=sorted(versions),package=package,
                  plans=[sha(p/"plan.json") for p in (before,out)],baseline_sha256=sha(before/"summary.json"),
                  pending=sorted(jobs.keys()-rows.keys()),records=rows,summary=summary,
                  before=aggregate(previous),after=aggregate(current),matched_geometry_drift=drift)
    save(out/("partial-replay.json" if partial else "replay.json"),report)
    print(json.dumps(summary),flush=True)
    return report


def collect(out, *, partial=False, compare=False, policies=None):
    jobs = plans()
    checked_plan(out,jobs)
    rows, pending = {}, []
    expected = read(policies) if policies else {}
    for key, info in jobs.items():
        folder = out/key
        if partial and not (folder/"receipt.json").exists():
            pending.append(key)
            continue
        rows[key] = row = summarize(key,info,folder)
        if compare:
            if policies and key not in expected:
                raise ValueError("incomplete policy for "+key)
            audit(row,folder,expected.get(key,{}))
    result = dict(plan_sha256=sha(out/"plan.json"), pending=pending, records=rows, summary=aggregate(rows))
    if policies:
        result["policies_sha256"] = sha(policies)
    filename = ("partial-" if partial else "") + ("audit.json" if compare else "summary.json")
    save(out/filename,result)
    print(json.dumps(result["summary"]),flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command",required=True)
    begin = commands.add_parser("run")
    begin.add_argument("python",type=Path)
    begin.add_argument("kicad_cli",type=Path)
    begin.add_argument("out",type=Path)
    begin.add_argument("--script", type=Path, default=DRIVER, help="trusted host script shipped with the kit")
    begin.add_argument("--next", action="store_true", help="request the native host's short decision view")
    begin.add_argument("--switches",choices=["middle","all"],
                       help="test a third switch-area option when offered or include every switch control")
    for sub in ("summary", "audit", "replay"):
        cmd = commands.add_parser(sub)
        cmd.add_argument("out", type=Path)
        cmd.add_argument("--partial", action="store_true")
        if sub=="audit":
            cmd.add_argument("--policies",type=Path)
        if sub=="replay":
            cmd.add_argument("--before",type=Path,required=True)
            cmd.add_argument("--kit",type=Path)
            cmd.add_argument("--python",type=Path)
    a = p.parse_args()
    if a.command=="run":
        run(a.out,a.python,a.kicad_cli,a.script,a.next,
            **({"switches":a.switches} if a.switches else {}))
    elif a.command=="replay":
        replay(a.before,a.out,partial=a.partial,kit=a.kit,python=a.python)
    else:
        collect(a.out, partial=a.partial, compare=a.command=="audit", policies=getattr(a,"policies",None))


if __name__=="__main__":
    main()
