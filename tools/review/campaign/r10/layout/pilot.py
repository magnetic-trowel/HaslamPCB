# SPDX-License-Identifier: GPL-3.0-or-later
"""One placement decision, one native route and one cold read of the saved layout.

Developer experiment only. No editor, router or process dependency in the skill.
Pass one data directory with start PCB/project, checks, fixed, loads and plan JSON.
Use an isolated output per arm. Keep failures and the input, choose before routing.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter

from bridge import Stages, identities
from haslam.review.dc import Snapshot
from haslam.review import settle


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def save(p, data):
    p.write_text(json.dumps(data, sort_keys=True, allow_nan=False), encoding="utf-8")


def fixture_files(original,data,*,v1=False):
    """Use an unrouted PCB only. A reference may provide missing project rules."""
    files = {ext:original.with_suffix(ext) for ext in identities(original)}
    if ".kicad_pcb" not in files:
        raise ValueError("missing blank-board start")
    for ext in (() if v1 else (".kicad_pro",".kicad_dru")):
        if ext in files:
            continue
        choices = [data/(name+ext) for name in ("reference","human") if (data/(name+ext)).is_file()]
        if choices:
            if any(p.read_bytes()!=choices[0].read_bytes() for p in choices[1:]):
                raise ValueError("conflicting reference sidecars")
            files[ext] = choices[0]
    return files


def inputs(data,*,v1=False):
    loads, checks, fixed, plan = (read(data / f"{n}.json") for n in ("loads","checks","fixed","plan"))
    if not all(isinstance(v,dict) for v in (loads,checks,plan)) or not isinstance(fixed,(list,dict)):
        raise ValueError("expected loads, checks and plan objects, and a fixed map or list")
    if (data/"roles.json").exists():
        roles = read(data/"roles.json")
        for key,origin in (("compact_nets","compact"),("preserve_nets","preserve_nets")):
            if origin in roles:
                if key in checks and sorted(checks[key])!=sorted(roles[origin]):
                    raise ValueError("role declaration conflicts with checks")
                checks[key] = roles[origin]
    if (data/"switching.json").exists():
        spec = read(data/"switching.json")
        if spec.get("nodes"):
            # Existing R9 fixtures specify mean DC and a nominal hard-switching case.
            spec.setdefault("loads","mean")
            spec.setdefault("operating","nominal")
            spec.setdefault("hard_edges",2)
            if (data/"observations.json").exists() and len(spec["nodes"])==1:
                node = next(iter(spec["nodes"].values()))
                node.setdefault("observations",read(data/"observations.json"))
            if "switching" in checks and spec!=checks["switching"]:
                raise ValueError("switching declaration conflicts with checks")
            checks["switching"] = spec
    if not v1 and (data/"thermal.json").is_file():
        heat = read(data/"thermal.json")
        if not isinstance(heat,dict) or "heat" in checks and heat!=checks["heat"]:
            raise ValueError("thermal fixture conflicts with checks")
        checks["heat"] = heat
    return loads,checks,sorted(fixed),plan.get("drive",[])


def decision(args, s, intent, runner):
    loads,checks,fixed,drive = intent
    req = read(args.pose)["requested"] if args.pose and args.arm!="auto" else {}
    if not isinstance(req,dict) or req.keys() & set(fixed):
        raise ValueError("supply a pose map for movable references only")
    if args.arm=="raw":
        return None,dict(kind="model" if req else "unchanged",place=req)
    spec = dict(fixed=fixed, requested=req, drive=drive, seed=args.seed,
                limit=1 if args.arm in ("layout","fit","auto") else 3)
    if getattr(args,"competition",None):
        extra = read(args.competition)
        if (args.arm!="layout" or not runner.wheel or not isinstance(extra,dict) or
                set(extra)-{"service"}!={"concepts","priorities","tried"}):
            raise ValueError("competition requires a staged layout and explicit priorities")
        spec.update(extra,limit=3)
    if runner.wheel:
        save(runner.out/"request.json", spec)
        flags = ["start.kicad_pcb","--layout","request.json"]
        if loads:
            flags.extend(["--loads","loads.json"])
        if checks:
            flags.extend(["--checks","checks.json"])
        controls = getattr(args,"intent",None)
        if controls is not None:
            flags.extend(["--intent","intent.json"])
        full = runner.reviewer("layout",flags,output="layout.json",accept=(0,1))
        if (full["board_sha256"]!=s.saved.board_sha256 or full["inputs"]["spec"]!=spec
                or full["inputs"]["loads"]!=loads or full["inputs"]["checks"]!=checks
                or full["inputs"].get("intent")!=(read(controls) if controls else None)):
            raise ValueError("reviewer inputs differ")
        runner.ledger["solver_version"] = full["solver_version"]
        runner.ledger["request_sha256"] = full["request_sha256"]
        report = full["placement"]
    elif args.arm in ("fit","joint","corridor","settle"):
        report = settle.propose(s,req,fixed=fixed,loads=loads,drive=drive)
    else:
        from haslam.review import layout_search
        report = layout_search.propose(s,spec,loads=loads,checks=checks)
    if name:=getattr(args,"seat_from",None):
        trial = report["concept_audit"][name].get("service",{})
        chosen = None
        if trial.get("ready") and trial.get("id") not in report["tried"]:
            chosen = next((r for r in report["alternatives"] if r["id"]==trial["id"]),None)
        return report,chosen
    if "shortlist" in report and not report["shortlist"]:
        return report,None
    rows = report["alternatives"]
    desired = "guided" if args.arm=="hybrid" else args.arm
    pick = next((r for r in rows if r["kind"]==desired or desired in r.get("also",())), None)
    if pick is None and rows and args.arm in ("fit","auto","hybrid","joint","layout","settle","corridor"):
        pick = rows[0]
    return report,pick


def verify(start, saved, moves):
    rows = {f.uuid:f for f in saved.board.footprints}
    if set(rows) != {f.uuid for f in start.board.footprints}:
        raise ValueError("component IDs changed")
    for f in start.board.footprints:
        g = rows[f.uuid]
        x,y,a = moves.get(f.ref, (f.x,f.y,f.rot))
        if (f.side!=g.side or math.dist((x,y),(g.x,g.y))>2e-6
            or abs((a-g.rot+180)%360-180)>1e-6):
            raise ValueError("unexpected movement: "+f.ref)
        pins = lambda p: sorted((str(t.number), t.net or "") for t in p.pads)
        if g.ref!=f.ref or pins(g)!=pins(f):
            raise ValueError("component or terminal identity changed: "+f.ref)


def pose_hash(s):
    """Match all saved poses (not the requested edits) including board face."""
    rows = sorted((f.uuid,f.ref,f.side,round(f.x*1e6),round(f.y*1e6),f.rot%360)
                  for f in s.board.footprints)
    return sha256(json.dumps(rows,allow_nan=False).encode()).hexdigest()


def reuse(out, case, folders, source, moves):
    """Reuse a native route only on the identical start, positions and process."""
    for folder in folders:
        if not (folder / "result.json").is_file():
            continue
        past = read(folder / "result.json")
        if (past.get("status")!="measured" or past.get("pitch",.5)!=case["pitch"] or any(past.get(k)!=case[k]
                for k in ("name","seed","start_sha256","budget_s","rounds","review_inputs_sha256"))):
            continue
        old = Snapshot(folder/"placed.kicad_pcb")
        if pose_hash(old)!=case["pose_sha256"]:
            continue
        native = Snapshot(folder/"board.kicad_pcb")
        if native.saved.board_sha256!=past["sha256"]:
            raise ValueError("saved route changed")
        verify(source,old,moves)
        verify(source,native,moves)
        for ext in (".kicad_pro",".kicad_dru"):
            current,previous = out/("placed"+ext),folder/("placed"+ext)
            if current.exists()!=previous.exists() or current.exists() and current.read_bytes()!=previous.read_bytes():
                raise ValueError("different rules on a matching pose")
        for name in ("board.kicad_pcb","route.json","routed.kicad_pcb","measured.json","record.json",
                     "drc.json","preflight.json"):
            shutil.copyfile(folder/name,out/name)
        for k in ("status","sha256","opens","errors","warnings","pre_errors","pre_opens",
                  "vias","samples","issues","reported_s","review_s"):
            case[k] = past[k]
        case.update(alias_of=str(folder.resolve()), aliased_stages=past.get("aliased_stages",past["stages"]))
        return True
    return False


def reserve(runner, placed, request, variant, checks, controls):
    """Test an optional connection on a new copy, bound to this exact pose."""
    out = runner.out
    before = identities(placed)
    spec = read(request)
    save(out/"reserve.json",spec)
    flags = [placed.name,"--reserve","reserve.json"]
    if checks:
        flags.extend(["--checks","checks.json"])
    if controls:
        flags.extend(["--intent","intent.json"])
    report = runner.reviewer("reserve",flags,output="lanes.json",accept=(0,1))
    supplied = dict(spec=spec,checks=checks,intent=read(controls) if controls else None)
    if report["board_sha256"]!=before[".kicad_pcb"] or report["inputs"]!=supplied:
        raise ValueError("reservation report inputs differ")
    proposals = report["reservations"]
    runner.ledger["reservation_count"] = len(proposals)
    if not proposals:
        return None
    selected = [r for r in proposals if variant=="all" or r["id"]==variant]
    if not selected:
        raise ValueError("unknown reservation")
    receipt = runner.reviewer("prewire",[placed.name,"--report","lanes.json","--variant",variant,
                                        "--stage","reserved"],output="prewire.json")
    saved = out/"reserved"/"board.kicad_pcb"
    files = identities(saved)
    if (receipt["parent_sha256"]!=before[".kicad_pcb"] or receipt["variant"]!=variant
            or receipt["request_sha256"]!=report["request_sha256"]
            or receipt["board_sha256"]!=files[".kicad_pcb"]
            or {**files,".kicad_pcb":before[".kicad_pcb"]}!=before or before!=identities(placed)
            or sorted(receipt["nets"])!=sorted(set(r["net"] for r in selected))
            or receipt["segments"]!=sum(len(r["points_mm"])-1 for r in selected)):
        raise ValueError("reservation receipt, geometry or sidecars differ")
    target = out/"prewired.kicad_pcb"
    for ext in files:
        shutil.copyfile(saved.with_suffix(ext),target.with_suffix(ext))
    if identities(target)!=files:
        raise ValueError("staged copy mismatch")
    runner.ledger["reservation"] = receipt
    return target


def share_route(runner, peer, source, moves):
    """Pair two verified placements on one exact native copy, even if it failed.

    A native writer and text stager can serialize a silk field differently.
    Preserve both independent decisions, then use the *same* posed file for
    both native trials. Charge every shared stage, including measurements.
    """
    out,case = runner.out,runner.ledger
    prior = peer/"result.json"
    past = read(prior)
    if (past.get("status") not in ("placement DRC","DRC","measured","unresolved")
            or not past.get("source_intact") or "reservation" in past
            or any(past.get(k)!=case.get(k) for k in
                   ("name","seed","source_files","start_sha256","fixed","pose_sha256",
                    "budget_s","rounds","pitch","review_inputs_sha256","intent_sha256",
                    "native_policy_sha256"))):
        return False
    if not case.get("native_policy_sha256"):
        raise ValueError("missing native policy")
    original,placed = peer/"placed.kicad_pcb",out/"placed.kicad_pcb"
    previous,current = identities(original),identities(placed)
    if (previous.get(".kicad_pcb")!=past["placed_sha256"]
            or current.get(".kicad_pcb")!=case["placed_sha256"]
            or any({**files,".kicad_pcb":case["start_sha256"]}!=case["source_files"]
                   for files in (previous,current))
            or identities(peer/"start.kicad_pcb")!=case["source_files"]):
        raise ValueError("changed canonical copy or rules")
    for name in ("loads.json","checks.json","intent.json"):
        a,b = peer/name,out/name
        if a.exists()!=b.exists() or a.exists() and a.read_bytes()!=b.read_bytes():
            raise ValueError("different electrical or mechanical scenario")
    old = Snapshot(original)
    verify(source,old,moves)
    if pose_hash(old)!=case["pose_sha256"] or old.board.tracks or old.board.vias or old.board.copper:
        raise ValueError("expected an unmodified blank peer")
    if past["status"]!="placement DRC":
        final = peer/"board.kicad_pcb"
        if identities(final)!={**case["source_files"],".kicad_pcb":past["sha256"]}:
            raise ValueError("changed route or sidecars")
        verify(source,Snapshot(final),moves)
    # A source-matched pose alone does not make the two writer outputs
    # interchangeable as evidence. Use the already routed input verbatim.
    shutil.copyfile(placed,out/"independent_placed.kicad_pcb")
    case["independent_placed_sha256"] = case["placed_sha256"]
    shutil.copyfile(original,placed)
    if identities(placed)!=previous:
        raise ValueError("canonical geometry differs")
    case["placed_sha256"] = previous[".kicad_pcb"]
    phases = [k for k in ("preflight","route","refill","drc","measure") if k in past["stages"]]
    for label in phases:
        case["stages"][label] = past["stages"][label]
        for suffix in (".log",".usage",".json"):
            p = peer/(label+suffix)
            if p.is_file():
                shutil.copyfile(p,out/p.name)
    for name in ("board.kicad_pcb","routed.kicad_pcb","measured.json","record.json","identity.json"):
        if (peer/name).is_file():
            shutil.copyfile(peer/name,out/name)
    for key in ("status","sha256","opens","errors","warnings","pre_errors","pre_opens",
                "vias","samples","issues","reported_s","review_s","reviewer"):
        if key in past:
            case[key] = past[key]
    case.update(shared_trial_sha256=sha256(prior.read_bytes()).hexdigest(),shared_arm=past["arm"],
                shared_stages=phases, shared_s=sum(past["stages"][k]["wall_s"] for k in phases))
    return True


def experiment(args):
    out = args.out.resolve()
    out.mkdir(exist_ok=False, parents=True)
    data = args.data
    original = args.source or data/"start.kicad_pcb"
    source = out/"start.kicad_pcb"
    case = dict(name=data.name, seed=args.seed, arm=args.arm, budget_s=args.time,
                rounds=args.rounds, pitch=args.pitch, stages={}, status="failed", attempted=False)
    t = perf_counter()
    runner = Stages(out, case, args.wheel_python)
    execute = runner.run

    def policy():
        for ext in (".kicad_pro", ".kicad_dru"):
            p = source.with_suffix(ext)
            if p.is_file():
                for stem in ("placed","routed","board"):
                    shutil.copyfile(p, out / (stem+ext))

    def project():
        return fixture_files(original,data,v1=args.v1)

    def hashes():
        return {ext:sha256(p.read_bytes()).hexdigest() for ext,p in project().items()}

    try:
        frozen = case["source_files"] = hashes()
        for ext,p in project().items():
            shutil.copyfile(p,source.with_suffix(ext))
        if identities(source)!=frozen:
            raise ValueError("inputs changed during reset")
        if not args.v1 and args.wheel_python:
            # Interpreter, native backend, and helper identities are private.
            # Publish only a digest, compare within a single frozen campaign.
            policy_id = [str(args.wheel_python.absolute()),sys.executable,
                         os.getenv("HASLAM_BRIDGE_FREEROUTING"),os.getenv("HASLAM_KICAD_CLI"),
                         os.getenv("HASLAM_KICAD_PYTHON"),sha256(args.cad.read_bytes()).hexdigest()]
            case["native_policy_sha256"] = sha256(json.dumps(policy_id).encode()).hexdigest()
        intent = inputs(data,v1=args.v1)
        if args.intent:
            save(out/"intent.json",read(args.intent))
            case["intent_sha256"] = sha256((out/"intent.json").read_bytes()).hexdigest()
        case["review_inputs_sha256"] = sha256(json.dumps(intent[:2], sort_keys=True,
                                                         allow_nan=False).encode()).hexdigest()
        save(out/"loads.json",intent[0])
        save(out/"checks.json",intent[1])
        s = Snapshot(source)
        if s.board.tracks or s.board.vias or s.board.copper:
            raise ValueError("every arm needs the same unrouted start")
        refs = Counter(f.ref for f in s.board.footprints)
        if set(intent[2])-refs.keys():
            raise ValueError("unknown fixed anchor")
        case["fixed"] = sorted(set(intent[2]) | {f.ref for f in s.board.footprints
            if f.locked or not f.pads or f.edge_cuts or "haslam_pose_unknown" in f.attrs})
        case["start_sha256"] = s.saved.board_sha256
        t0 = perf_counter()
        report, choice = decision(args,s,intent,runner)
        case["plan_s"] = perf_counter()-t0
        if report is not None:
            save(out/"plan.json", report)
        if choice is None:
            case["status"] = "no candidate"
            return
        save(out/"decision.json", choice)
        moves = choice["place"]
        case.update(kind=choice["kind"], changes=len(moves))
        parts = {f.ref:f for f in s.board.footprints}
        if set(moves).intersection(case["fixed"]) or any(refs[n]!=1 or parts[n].locked for n in moves):
            raise ValueError("fixed component moved")
        if args.plan_only:
            case["status"] = "planned"
            return
        for name in ("fp-lib-table","footprints"):
            p = data / name
            if p.exists():
                (shutil.copytree if p.is_dir() else shutil.copyfile)(p,out/name)
        policy()
        placed = out/"placed.kicad_pcb"
        if not moves:
            shutil.copyfile(source,placed)
            case["placement_writer"] = "unchanged"
        elif runner.wheel and args.arm!="raw":
            runner.stage(choice,placed,frozen)
            case["placement_writer"] = "wheel"
        else:
            runner.native()
            case["placement_writer"] = "native"
        policy()
        stage = Snapshot(placed)
        verify(s, stage, moves)
        case["pose_sha256"] = pose_hash(stage)
        if not args.v1:
            case["placed_sha256"] = stage.saved.board_sha256
        if args.reserve:
            posed = placed
            placed = reserve(runner,posed,args.reserve,args.reservation_id,intent[1],args.intent)
            if placed is None:
                if not getattr(args,"optional_reserve",False):
                    case["status"] = "no reservation"
                    return
                # A geometric screen declined the prewire. No route has
                # been attempted, so spend the slot on the original pose.
                case["reservation_declined"] = True
                placed = posed
            verify(stage,Snapshot(placed),{})
        if args.placement_only:
            case["status"] = "placed"
            return
        if any(share_route(runner,peer,s,moves) for peer in args.share_route):
            return
        if reuse(out,case,args.reuse,s,moves):
            return
        execute("preflight",[os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors",
                             "--format","json","-o","preflight.json",placed.name],90)
        before = read(out/"preflight.json")
        case["pre_errors"] = dict(Counter(d["type"] for d in before["violations"]
                                         if d["severity"]=="error"))
        case["pre_opens"] = len(before["unconnected_items"])
        if case["pre_errors"]:
            case["status"] = "placement DRC"
            return
        policy()
        case["attempted"] = True
        execute("route",[sys.executable,"-m","haslam.route.cli","route",placed.name,"routed.kicad_pcb",
                        "--seed",str(args.seed),"--time",str(args.time),"--rounds",str(args.rounds),
                        "--no-finish","--recheck","off","--report","route.json"],2*args.time+170)
        routed = read(out/"route.json")
        if (routed["seed"]!=args.seed or routed["budget_s"]!=args.time or
                routed["opts"]["passes"] or routed["opts"]["rounds"]!=args.rounds):
            raise ValueError("different route policy")
        case["reported_s"] = routed["seconds"]
        policy()
        execute("refill",[os.environ["HASLAM_KICAD_PYTHON"],args.cad.resolve(),
                          "routed.kicad_pcb","board.kicad_pcb","{}"],90)
        policy()
        execute("drc",[os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors",
                       "--format","json","-o","drc.json","board.kicad_pcb"],90)
        policy()
        drc = read(out/"drc.json")
        board = Snapshot(out/"board.kicad_pcb")
        verify(s, board, moves)
        errors = [d["type"] for d in drc["violations"] if d["severity"]=="error"]
        case.update(sha256=board.saved.board_sha256, errors=dict(Counter(errors)),
                    opens=len(drc["unconnected_items"]), vias=len(board.board.vias),
                    warnings=dict(Counter(d["type"] for d in drc["violations"] if d["severity"]!="error")))
        if errors or case["opens"]:
            case["status"] = "DRC"
            return
        t0 = perf_counter()
        runner.measure(args.pitch)
        record = read(out/"record.json")
        case["review_s"] = perf_counter()-t0
        case["reviewer"] = read(out/"identity.json")
        if record["board_sha256"]!=case["sha256"]:
            raise ValueError("reviewed a different saved board")
        case["status"] = "unresolved" if record["issues"] else "measured"
        case["issues"] = record["issues"]
        case["samples"] = record["samples"]
    except Exception as exc:
        case["failure"] = type(exc).__name__
        raise
    finally:
        case["total_s"] = perf_counter()-t
        if "shared_stages" in case:
            case["executed_s"] = case["total_s"]
            case["total_s"] += case["shared_s"]
        case["peak_stage_rss_KiB"] = max((row.get("peak_rss_KiB",0) for row in case["stages"].values()),default=0)
        try:
            unchanged = (hashes()==identities(source)==case.get("source_files"))
        except (ValueError,OSError):
            unchanged = False
        case["source_intact"] = unchanged
        if not unchanged:
            case.update(status="failed",failure="source changed")
        save(out/"result.json",case)
        print(data.name, args.seed, args.arm, case["status"], case.get("errors"),
              round(case["total_s"],2), flush=True)
        if not unchanged:
            raise ValueError("fixture inputs changed during the trial")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--wheel-python", type=Path, help="isolated venv interpreter containing haslam-review")
    parser.add_argument("--placement-only", action="store_true")
    parser.add_argument("--reuse", type=Path, action="append", default=[])
    parser.add_argument("--share-route",type=Path,action="append",default=[],
                        help="pair exact matching physical trials, charge their full shared stage costs")
    parser.add_argument("--pose", type=Path)
    parser.add_argument("--competition", type=Path)
    parser.add_argument("--seat-from",choices=("original","automatic"),
                        help="ablate the pin-service operation on one specific seed")
    parser.add_argument("--optional-reserve",action="store_true",
                        help="permit the unmodified pose if no prewire is proposed")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--arm", required=True,
                        choices=("raw","fit","aligned","guided","auto","layout","hybrid",
                                 "settle","joint","corridor"))
    parser.add_argument("--time", type=int, default=95)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--pitch", type=float, default=.5)
    parser.add_argument("--cad", type=Path, default=Path(__file__).resolve().parents[2]/"cad.py")
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--v1",action="store_true",
                        help="original controls, no sidecar fallback or thermal.json import")
    parser.add_argument("--intent",type=Path,help="declared assembly and electrical intent")
    parser.add_argument("--reserve",type=Path,help="test one optional connection policy on a copy")
    parser.add_argument("--reservation-id",default="all",help="reservation ID or all (default)")
    args = parser.parse_args()
    if args.seat_from and not args.competition:
        parser.error("--seat-from requires an explicit competition request")
    if args.optional_reserve and not args.reserve:
        parser.error("--optional-reserve requires a named prewire request")
    if args.wheel_python and args.reuse:
        parser.error("frozen wheel validation always runs independent fresh stages")
    if (args.reserve or args.intent) and (not args.wheel_python or args.v1):
        parser.error("intent and reserve require the current isolated wheel")
    if args.share_route and (args.v1 or not args.wheel_python or args.reserve
                             or args.placement_only or args.plan_only):
        parser.error("--share-route needs a full unreserved trial on a current isolated wheel")
    if args.reserve and args.plan_only:
        parser.error("--reserve needs a placed copy")
    if not args.reserve and args.reservation_id!="all":
        parser.error("--reservation-id needs --reserve")
    experiment(args)
