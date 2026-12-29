# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Try alternatives on copies. Optional host for an installed Haslam Review.

The wheel never runs another program. This separate script runs KiCad 10
only if the user passes a trusted absolute CLI path. All board paths and
editor arguments are constructed here. No shell, no commands from reports.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
from time import perf_counter

if __name__ == "__main__":
    from haslam_review.review import cli_threads
    cli_threads()

from haslam_review.review import access_guard, assist, portfolio, realization
from haslam_review.review.__main__ import _design
from haslam_review.review.actions import next_step
from haslam_review.review.dc import Snapshot
from haslam_review.review.native_warnings import changes, locations
from haslam_review.review.rule_inputs import RuleInputError
from haslam_review.review.stage import stage, _files, _write
from haslam_review.review.summary import digest, read_json
from haslam_review.review.trade import compact, decision, preserved, table


BOARD = "board.kicad_pcb"


def save(path, data):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, allow_nan=False, ensure_ascii=False, indent=1)


def drc_summary(data):
    """Never pass a missing check by treating it as an empty list."""
    required = ("included_severities","unconnected_items","violations","ignored_checks")
    if (not isinstance(data,dict) or data.get("source")!=BOARD
            or not isinstance(data.get("kicad_version"),str) or not data["kicad_version"].startswith("10.")
            or not all(isinstance(data.get(k),list) for k in required)
            or not all(isinstance(v,str) for v in data["included_severities"])
            or "error" not in data["included_severities"]
            or not all(isinstance(r,dict) for k in required[1:] for r in data[k])):
        raise ValueError("expected a KiCad 10 report including errors and unconnected items")
    ignored = [r.get("key") for r in data["ignored_checks"]]
    if any(not isinstance(v,str) or not v for v in ignored):
        raise ValueError("invalid ignored check")
    if {"unconnected_items","shorting_items","shorting_items_net","shorting_nets","short_circuit"} & set(ignored):
        raise ValueError("ignored open or short checks cannot establish connectivity")
    errors, warnings = Counter(), Counter()
    for item in data["violations"]:
        if item.get("severity") not in ("error", "warning") or not isinstance(item.get("type"),str) or not item["type"]:
            raise ValueError("unknown severity or type in native report")
        (errors if item["severity"]=="error" else warnings)[item["type"]] += 1
    opens = len(data["unconnected_items"])
    return dict(eligible=not errors and not opens, opens=opens, errors=dict(errors),
                warnings=dict(warnings), warning_locations_mm=locations(data), ignored=ignored,
                version=data["kicad_version"])


def assembly(snapshot, protected):
    """A copper experiment cannot change any component, placement or protected net."""
    def component(p):
        fields = p.to_dict()
        return digest({k:fields[k] for k in ("ref","x","y","rot","side","locked","courtyard",
                      "courtyard_back","body","edge_cuts","graphics","on_board")})
    parts = sorted(component(p) for p in snapshot.board.footprints)
    keepouts = sorted(digest({k:v for k,v in obj.to_dict().items() if k!="uuid"})
                      for obj in snapshot.board.keepouts)
    return digest([_design(snapshot.board), parts, keepouts, preserved(snapshot, protected)])


class GeometryChange(ValueError):
    def __init__(self, changes, teardrops=None, *, supplied=False):
        super().__init__("candidate changed design, placement or protected geometry" if supplied else
                         "design, placement or protected geometry changed during native refill")
        self.changes = changes
        self.teardrops = teardrops


class ReassignedCopper(ValueError):
    def __init__(self, differences):
        super().__init__("route net or geometry changed during native refill")
        self.differences = differences


def native(exe, directory, original, protected, timeout, *, source, intent=None, loads=None, routes=None):
    """Refill a new copy. Check the settings and protected copper after saving."""
    path = directory/BOARD
    # Native editors may reconnect islands at save time, even with clean DRC.
    requested = realization.inventory(Snapshot(path).board)
    if routes is not None and realization.receipt(requested) != routes:
        raise ValueError("staged route changed before native refill")
    rules = {s:v for s,v in _files(path).items() if s!=".kicad_pcb"}
    with (directory/"native.log").open("xb") as log:
        subprocess.run([str(exe), "pcb", "drc", "--all-track-errors", "--format", "json",
                        "--refill-zones", "--save-board", "-o", "drc.json", BOARD],
                       cwd=directory, stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.STDOUT, check=True, timeout=timeout)
    row = drc_summary(read_json(directory/"drc.json"))
    if rules!={s:v for s,v in _files(path).items() if s!=".kicad_pcb"}:
        raise ValueError("project or custom rules changed during native refill")
    saved = Snapshot(path)
    teardrops = getattr(saved.saved, "teardrops", None)
    if assembly(saved, protected)!=original:
        raise GeometryChange(access_guard.protected_changes(source,saved,protected), teardrops)
    access_guard.require(saved,intent,loads=loads)
    delta = realization.differences(requested, realization.inventory(saved.board))
    if delta:
        raise ReassignedCopper(delta)
    row["routes_verified"] = True
    if teardrops:
        row["teardrops"] = teardrops
    return dict(row, board_sha256=saved.saved.board_sha256, refilled=True)


def regeneration(source, rows):
    """Expose generator counts separately from DRC, including rejected refills."""
    before = getattr(source.saved, "teardrops", None)
    after = {k:r.get("native", r).get("teardrops") for k,r in rows.items()
             if "native" in r or "teardrops" in r}
    if not before and not any(after.values()):
        return None

    def counts(row):
        return {k:(row or {}).get(k, 0) for k in ("enabled_items", "generated_zones", "generated_with_fill")}

    action = ("Regenerated teardrops can change losses even at equal counts. Compare only the "
              "natively refilled input and trials together." if after else before["action"])
    return dict(source=counts(before), after_refill={k:counts(r) for k,r in after.items()}, action=action)


def select(report, ids, count, *, diversify=False):
    card = next_step(report)
    if not isinstance(card.get("trial"), dict):
        raise ValueError(card["step"])
    menu = assist.options(report)
    options = menu["trials"]
    by_id = {x["id"]:x for x in options}
    if len(by_id)!=len(options):
        raise ValueError("ambiguous trial ID")
    if ids:
        if diversify:
            raise ValueError("choose explicit variants or diversify")
        if len(ids)!=len(set(ids)) or not set(ids)<=by_id.keys():
            raise ValueError("specify unique IDs from this report")
        return [by_id[k] for k in ids]
    if count<1:
        raise ValueError("provide a positive trial count or explicit IDs")
    if diversify:
        wanted = menu["planned_tests"][:count]
        if not wanted:
            raise ValueError("no ordinary alternatives to diversify")
        return [by_id[item["id"]] for item in wanted]
    if any(t.get("thermal_reserve") for t in options[:3]):
        return options[:count]
    if options[0]["kind"]=="projected" and any("corridors_from_edit" in t for t in options):
        return options[:count]
    if options[0]["kind"].startswith(("pulse-","branch-")):
        # The pulse menu interleaves the existing DC control with the
        # opposing switched-node treatment. Preserve the measured order.
        return options[:count]
    # Try the contrasting compact-node edit on a separate child. A measured
    # comparison can resolve this choice. A geometric estimate cannot.
    other = card["trial"].get("without_compact_additions")
    if count>1 and other and other["id"] in by_id:
        alternate = by_id[other["id"]]
        options = [options[0], alternate, *(r for r in options[1:] if r!=alternate)]
    middle = card["trial"].get("limited_compact_additions")
    if count>2 and middle and middle["id"] in by_id:
        # Keep the two default trials. At higher budgets measure the
        # preselected intermediate before any additional alternatives.
        item = by_id[middle["id"]]
        if item not in options[:2]:
            options = [*options[:2],item,*(r for r in options[2:] if r!=item)]
    if count>3:
        # Compare the same feed and return edits with the switch pour
        # held back, then the remaining path, before unrelated trials.
        n = 3 if middle and middle["id"] in by_id else 2
        options = options[:n]+sorted(options[n:],key=lambda item:not item["kind"].startswith("switch-"))
    return options[:count]


def run(board, report, loads, checks, out, *, ids=(), count=2, prefer=None, exe=None, timeout=300, jobs=1,
        candidate=None, diversify=False):
    if type(jobs) is not int or jobs<1:
        raise ValueError("provide a positive number of native jobs")
    if board.suffix!=".kicad_pcb":
        raise ValueError("provide the original .kicad_pcb file")
    if exe and (not exe.is_absolute() or not exe.is_file()):
        raise ValueError("provide an absolute path to a trusted kicad-cli executable")
    if not math.isfinite(timeout) or timeout<=0:
        raise ValueError("timeout must be positive and finite")
    if report.get("schema")=="haslam.review.blocked/1":
        raise ValueError("the review is blocked, resolve the reported issue and run again")
    if not loads or digest(loads)!=report["loads_sha256"] or digest(checks)!=report["assist"]["policy"]["checks_sha256"]:
        raise ValueError("supply the original loads and checks")
    source = Snapshot(board)
    intent = access_guard.bound_intent(report)
    access_guard.require(source,intent,loads=loads)
    if (report["board_sha256"]!=source.saved.board_sha256
            or report["fill_inputs_sha256"]!=digest(source.saved.inputs)):
        raise ValueError("board or rules changed")
    options = select(report, ids, count, diversify=diversify)
    pitches = {row.get("pitch_mm") for row in report["results"].values()}
    if len(pitches)!=1 or any("refinement" not in r for r in report["results"].values()):
        raise ValueError("use --refine with a common pitch")
    pitch = pitches.pop()
    if type(pitch) not in (int,float) or not math.isfinite(pitch) or pitch<=0:
        raise ValueError("invalid pitch")
    policy = report["assist"]["policy"]
    if set(loads)!=set(report["results"]) or not set(policy["editable_nets"])<=loads.keys():
        raise ValueError("saved editable nets do not match the operating case")
    for net, pins in loads.items():
        if (not isinstance(pins,dict) or any(type(i) not in (float,int) or not math.isfinite(i)
                                             for i in pins.values()) or
                report["results"][net].get("injection_A")!={k:v for k,v in pins.items() if v}):
            raise ValueError("terminal currents differ from the operating case")
    roles = assist.intent(source,loads,checks)
    if any(policy.get(k)!=roles.get(k) for k in (
            "compact_nets", "preserve_nets", "compact_declared",
            "branch_widths_sha256", "branch_paths_sha256", "branch_vias_sha256")):
        raise ValueError("saved policy does not match the supplied roles")
    protected = policy["preserve_nets"]
    old = assembly(source,protected)
    original = _files(board)
    if sha256(original[".kicad_pcb"]).hexdigest()!=source.saved.board_sha256:
        raise ValueError("source changed while reading")
    # An existing revision supplied explicitly by the caller is an independent
    # competitor. No instructions, paths or trial kinds in a report can request it.
    supplied = dict(id=None, kind="candidate")
    if candidate is not None:
        options = [*options, supplied]
    candidate_files = None
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows = {}
    started = perf_counter()
    # UUID seeding and all writes performed by the editor stay serial.
    # Only run external checks on independent copies concurrently, after
    # the parent passes. Consume their results in the requested order.
    def failed(info, exc):
        info.update(status="failed", reason=str(exc))
        if isinstance(exc,ReassignedCopper):
            info["route_changes"] = exc.differences
        if isinstance(exc,GeometryChange):
            if exc.changes:
                info["protected_changes"] = exc.changes
            if exc.teardrops or getattr(source.saved, "teardrops", None):
                info["teardrops"] = exc.teardrops

    def check(key):
        start = perf_counter()
        try:
            data = native(exe,out/key,old,protected,timeout,source=source,intent=intent,loads=loads,
                          routes=rows[key]["routes"])
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            return perf_counter()-start,exc
        return perf_counter()-start,data

    def complete(key, checked):
        info = rows[key]
        seconds, value = checked
        info["native_s"] = seconds
        if isinstance(value,Exception):
            failed(info,value)
        else:
            info.update(native=value, status="checked" if value["eligible"] else "rejected")

    def prepare(i,item):
        nonlocal candidate_files
        key = "candidate" if item is supplied else (f"trial-{i:02d}" if i else "input")
        child = out/key
        info = rows[key] = dict(id=item["id"], kind=item["kind"], status="pending")
        start = perf_counter()
        try:
            if item is supplied:
                if candidate.suffix!=".kicad_pcb":
                    raise ValueError("provide a saved .kicad_pcb candidate")
                raw = _files(candidate)
                info["input_sha256"] = sha256(raw[".kicad_pcb"]).hexdigest()
                if any(raw.get(s)!=original.get(s) for s in (".kicad_pro",".kicad_dru")):
                    raise ValueError("candidate requires the same project and custom rule files")
                other = Snapshot(candidate)
                if other.saved.board_sha256!=info["input_sha256"] or _files(candidate)!=raw:
                    raise ValueError("candidate changed while reading")
                if assembly(other,protected)!=old:
                    raise GeometryChange(access_guard.protected_changes(source,other,protected), supplied=True)
                access_guard.require(other,intent,loads=loads)
                _write(child,raw)
                candidate_files = raw
                info["routes"] = realization.receipt(realization.inventory(other.board))
            elif i:
                receipt = stage(source,report,item["id"],child)
                info["routes"] = receipt["routes"]
                save(child/"stage.json",receipt)
            else:
                _write(child,original)
                info["routes"] = realization.receipt(realization.inventory(source.board))
        except (ValueError, OSError) as exc:
            failed(info,exc)
            return None
        info["stage_s"] = perf_counter()-start
        if not exe:
            info["status"] = "awaiting refill and checks"
        return key

    parent = prepare(0,dict(id=None,kind="parent"))
    if parent and exe:
        complete(parent,check(parent))
    if parent and (not exe or rows[parent]["status"]=="checked"):
        if exe and jobs>1 and len(options)>1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(jobs,len(options))) as pool:
                work = {}
                for i,item in enumerate(options,1):
                    key = prepare(i,item)
                    if key:
                        work[key] = pool.submit(check,key)
                for key,future in work.items():
                    complete(key,future.result())
        else:
            for i,item in enumerate(options,1):
                key = prepare(i,item)
                if key and exe:
                    complete(key,check(key))
    eligible = "checked" if exe else "awaiting refill and checks"
    boards = {key:key+"/"+BOARD for key,row in rows.items() if row["status"]==eligible}

    def check_files():
        if original!=_files(board):
            raise ValueError("source board or sidecar changed during review")
        if candidate_files is not None and candidate_files!=_files(candidate):
            raise ValueError("supplied candidate or sidecar changed during review")
        for key,name in boards.items():
            current = _files(out/name)
            if any(current.get(k)!=original.get(k) for k in (".kicad_pro",".kicad_dru")):
                raise ValueError("rule sidecar changed since staging")
            if exe and sha256(current[".kicad_pcb"]).hexdigest()!=rows[key]["native"]["board_sha256"]:
                raise ValueError("revision changed after native checks")
    check_files()
    result = dict(schema="haslam.review.trials/1", parent_sha256=source.saved.board_sha256,
                  selected=None, boards=boards, rows=rows,
                  pending=["Confirm mechanical fit, access, assembly, return paths and role assignments.",
                           "Inspect native warnings, ignored rules, project exclusions and schematic parity.",
                           "Verify actual switching waveforms, thermal limits and receiver response."])
    if evidence := regeneration(source, rows):
        result["teardrops"] = evidence
    if "candidate" in boards:
        result["pending"].append("Inspect other copper in the supplied revision. Only declared loads are scored.")
    if len(boards)>1 and "input" in boards:
        if prefer is None:
            from haslam_review.review.switching import default_axis
            prefer = default_axis(checks)
        manifest = dict(boards=boards, routes={k:rows[k]["routes"] for k in boards},
                        baseline="input", loads=loads, checks=checks, pitch_mm=pitch,
                        film=report["assumptions"].get("effective_film_W_m2K"), prefer=prefer)
        if intent is not None:
            manifest["intent"] = intent
        path = out/("portfolio.json" if exe else "pending.json")
        save(path, manifest)
        if exe:
            start = perf_counter()
            comparison = portfolio.load(path)
            result["compare_s"] = perf_counter()-start
            check_files()
            for key,record in comparison["records"].items():
                if record["board_sha256"] != rows[key]["native"]["board_sha256"]:
                    raise ValueError("revision changed after native checks")
            save(out/"comparison.json",comparison)
            result.update(selected=comparison["recommended"], decision=compact(comparison,limit=3),
                          next=decision(comparison), table=table(comparison))
    if not exe:
        result["pending"].insert(0,"Refill and run native checks on each copy. Exclude failed boards before comparing.")
    elif not result["selected"]:
        result["pending"].insert(0,"No comparable revision. Inspect input and trial diagnostics. Keep the original.")
    result["elapsed_s"] = perf_counter()-started
    save(out/"result.json",result)
    return result


def brief(result, *, short=False):
    baseline = result["rows"]["input"].get("native")
    def native_counts(row):
        data = row.get("native")
        if not data:
            return {}
        out = dict(opens=data["opens"], errors=data["errors"],
                   warnings=sum(data["warnings"].values()), ignored=len(data["ignored"]))
        if baseline:
            delta = Counter(data["warnings"])
            delta.subtract(baseline["warnings"])
            if any(delta.values()):
                out["warning_delta_by_type"] = {k:v for k,v in sorted(delta.items()) if v}
            new = changes(baseline.get("warning_locations_mm",{}), data.get("warning_locations_mm",{}))
            if new:
                out["new_warning_locations"] = new
            if set(data["ignored"])!=set(baseline["ignored"]):
                out["ignored_changed"] = True
        return out

    def protected(row):
        info = row.get("protected_changes")
        return (dict(protected_changes=dict(info,layers=info["layers"][:2],layer_count=len(info["layers"])))
                if info else {})
    view = result.get("next" if short else "decision")
    if short and view and result.get("teardrops",{}).get("after_refill"):
        view = {k:v for k,v in view.items() if k!="teardrops"}
    return dict(selected=result["selected"], pending=result["pending"],
                decision=view,
                **({} if short else {"table":result.get("table")}),
                **({"teardrops":result["teardrops"]} if "teardrops" in result else {}),
                trials={k:dict(kind=v["kind"], status=v["status"], **({"reason":v["reason"]} if "reason" in v else {}),
                         **({"route_changes":v["route_changes"]} if "route_changes" in v else {}),
                         **protected(v), **native_counts(v)) for k,v in result["rows"].items()})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("board", type=Path)
    p.add_argument("--report", required=True, type=Path, help="saved --assist --refine report")
    p.add_argument("--loads", required=True, type=Path)
    p.add_argument("--checks", type=Path)
    p.add_argument("--out", type=Path, required=True, help="new output directory")
    p.add_argument("--candidate", type=Path, help="also check one saved copper revision with identical placement and rule files")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--variant", action="append", help="ID from the saved report, repeat for multiple edits")
    group.add_argument("--count", type=int, default=2,
                       help="up to N proposals, 2 includes a compact option, 3 adds intermediate copper and 4–5 try other switch controls when offered")
    p.add_argument("--diversify", action="store_true",
                   help="allocate --count trials across authored, independent and complementary alternatives")
    p.add_argument("--prefer", help="Choose a measured axis. Default layout_W for one declared switch, otherwise probe_W")
    p.add_argument("--next", action="store_true", help="one choice and one trade with native results")
    p.add_argument("--kicad-cli", type=Path, help="absolute path to trusted kicad-cli 10, otherwise stage only")
    p.add_argument("--timeout", type=float, default=300, help="native time per copy in seconds")
    p.add_argument("--jobs", type=int, default=1, help="concurrent native trial checks after the input passes")
    args = p.parse_args()
    try:
        result = run(args.board,read_json(args.report),read_json(args.loads),
                     read_json(args.checks) if args.checks else {},args.out,ids=args.variant,
                     count=args.count,prefer=args.prefer,exe=args.kicad_cli,timeout=args.timeout,jobs=args.jobs,
                     candidate=args.candidate,diversify=args.diversify)
    except RuleInputError as exc:
        print(json.dumps(exc.report(),allow_nan=False))
        return 1
    except (KeyError, TypeError, OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(brief(result,short=args.next),allow_nan=False))
    return int(result["selected"] is None or bool(result["decision"].get("unresolved"))
               or any(row["status"]=="failed" for row in result["rows"].values()))


if __name__=="__main__":
    raise SystemExit(main())
