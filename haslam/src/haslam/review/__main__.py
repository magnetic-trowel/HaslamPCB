# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect a saved board, optionally solving explicitly loaded nets."""
import argparse
import json
import math
from pathlib import Path

from .summary import compare_refinements, digest, present, read_json
from . import __version__
from .rule_inputs import RuleInputError


def _design(board):
    """Match electrical design, outline and process independently of the routed poses."""
    from haslam.board.transform import flip_layer
    parts = []
    for f in board.footprints:
        pads = []
        for p in f.pads:
            pad = p.to_dict()
            for key in ("uuid", "x", "y"):
                pad.pop(key)
            if "haslam_pose_unknown" in f.attrs:
                # Neutral snapshots without component poses use board coordinates.
                for key in ("lx", "ly", "lrot"):
                    pad.pop(key)
            else:
                for key in ("lx", "ly", "lrot"):
                    pad[key] = round(pad[key], 8) or 0
                if f.side == "B":
                    pad["layers"] = [flip_layer(k, len(board.stackup.copper)) for k in pad["layers"]]
            pad["layers"].sort()
            pads.append(digest(pad))
        parts.append(digest([f.ref, f.lib_id, f.value, sorted(f.attrs), sorted(pads),
                             f.jumpers, f.net_ties]))
    rules = board.rules.to_dict()
    rules.pop("source")  # The sidecar basename changes when copying a board.
    return digest([board.stackup.to_dict(), board.thickness, rules,
                   sorted(g.normalize().wkb_hex for g in board.outline), sorted(parts),
                   sorted((n, net.netclass) for n, net in board.nets.items() if net.pads)])


def inspect(path, loads, *, pitch=.125, field=False, two_pad=False, refine=False, tracks=False, widths=(), film=None,
            fixed=(), compact=(), sections=False, probe_snapshot=None, taps=None):
    from haslam.materials import VIA_PLATING_MM
    from .dc import Snapshot
    from .trade import preserved
    board = path if isinstance(path, Snapshot) else Snapshot(path)
    rows, resistance = {}, {}
    if two_pad:
        for net, pads in sorted(board.pads.items()):
            if not net or net in loads or len(pads) != 2:
                continue
            a, b = sorted(p[0] for p in pads)
            if a == b:
                resistance[net] = {"error": "ambiguous terminal"}
                continue
            r = board.solve(net, {a: 1., b: -1.}, pitch=pitch)
            resistance[net] = (r if "error" in r else
                               dict(terminals=[a, b], resistance_ohm=r["drop_V"], fills=r["fills"]))
    for net, injection in loads.items():
        try:
            row = rows[net] = board.solve(net, injection, pitch=pitch, field=field, film=film,
                                          tracks=tracks or bool(widths), sections=sections)
            if refine and "error" not in row:
                fine = board.solve(net, injection, pitch=pitch/2, film=film)
                if "error" in fine:
                    row["refinement"] = fine
                else:
                    row["refinement"] = dict(pitch_mm=pitch/2, nodes=fine["nodes"],
                                             mesh_sha256=fine["mesh_sha256"], sample_count=fine["sample_count"],
                                             same_mesh=row["mesh_sha256"]==fine["mesh_sha256"],
                                             denser=fine["sample_count"]>row["sample_count"],
                                             drop_V=fine["drop_V"], loss_W=fine["loss_W"],
                                             delta_V=fine["drop_V"]-row["drop_V"],
                                             delta_W=fine["loss_W"]-row["loss_W"])
                    for name in ("concentration_W_A2_mm4","j_eff_A_mm2"):
                        if name in fine:
                            row["refinement"][name]=fine[name]
                    if "mesh_recovery" in fine:
                        row["refinement"]["mesh_recovery"] = fine["mesh_recovery"]
                    if fine.get("vias"):
                        row["refinement"]["vias"] = fine["vias"]
                    if taps and net in taps:
                        row["refinement"]["pad_V"] = {k:v for k,v in fine["pad_V"].items() if k in taps[net]}
                        if fine.get("ideal_pad_groups"):
                            row["refinement"]["ideal_pad_groups"] = fine["ideal_pad_groups"]
                    if film is not None:
                        row["refinement"].update(rise_K=fine["rise_K"], delta_K=fine["rise_K"]-row["rise_K"])
            if net in getattr(board,"grid_variants",{}) and "error" not in row:
                from .fill_precision import measure
                row["grid_check"] = measure(board,net,injection,pitch,film)
                if refine and "error" not in row["refinement"]:
                    row["refinement"]["grid_check"] = measure(board,net,injection,pitch/2,film)
            if widths and "error" not in row:
                from .probe import widths as probe_widths
                row["width_probe"] = probe_widths(probe_snapshot if probe_snapshot is not None else board,
                                                  net, injection, row, widths, film=film,
                                                  fixed=fixed, compact=compact)
        except ValueError as exc:
            rows[net] = {"error": str(exc)}
    report = dict(schema="haslam.review.dc/1", board_sha256=board.saved.board_sha256,
                design_sha256=_design(board.board), preserved_sha256=preserved(board, fixed),
                fill_inputs_sha256=digest(board.saved.inputs),
                solver_version=__version__, loads_sha256=digest(loads),
                coverage="saved board only, no zone refill, schematic check or DRC",
                assumptions=dict(copper_C=20, via_plating_mm=VIA_PLATING_MM,
                                 effective_film_W_m2K=film,
                                 thermal=("per-net steady copper and via spreading, fixed resistivity, "
                                          "no background, component or mutual heating" if film else "off"),
                                 pads="ideal component pads and plated pad barrels",
                                 via_lands="sheet copper to the equipotential drill rim",
                                 stackup=board.board.stackup.source,
                                 copper_mm=board.thickness, copper_source=board.board.stackup.cu_source),
                connectivity=board.connectivity, warnings=list(board.warnings),
                zone_layers=[dict(id=r.zone, layer=r.layer, net=r.net, status=r.status)
                             for r in board.saved.layers],
                via_columns=["x_mm", "y_mm", "from_layer", "downward_A", "loss_W"],
                two_pad=resistance, results=rows)
    if getattr(board,"refill_evidence",None):
        report["refill_evidence"]=board.refill_evidence
    if board.saved.teardrops:
        report["teardrops"] = board.saved.teardrops
    return report


def main(argv=None, *, session=None):
    if argv is None and session is None:
        from . import cli_threads
        cli_threads()
    try:
        return _main(argv, session=session)
    except RuleInputError as exc:
        print(json.dumps(exc.report(), allow_nan=False))
        return 1
    except MemoryError:
        # The normal CLI emits one object per request. Preserve that contract
        # if an allocator refuses a mesh or a sparse factorization.
        print('{"schema":"haslam.review.blocked/1","section":"resources","file_type":"review",'
              '"reason":"Memory allocation failed. No comparison is available.",'
              '"step":"Keep inputs. Check available memory and mesh settings. Retry the entire request."}')
        return 1


def pitch_request(value):
    if value == "auto":
        return value
    try:
        return float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a pitch in mm or auto") from None


def _main(argv=None, *, session=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    if session is None:
        parser.add_argument("--batch", type=Path, help="ordered JSON array of argument arrays, one report per line")
        parser.add_argument("--stage", type=Path, help="write one variant or a routed --assist shortlist into a new, empty directory")
        parser.add_argument("--frontier", type=Path, help="compare named full reports on explicit physical axes")
    parser.add_argument("--drc-report",type=Path,help="summarize native KiCad DRC JSON, opens and conflict anchors")
    parser.add_argument("--router-report",type=Path,help="inspect a HaslamPCB routing log, optionally with --drc-report")
    parser.add_argument("--charge",type=Path,help="one-volt capacitance and clamped victim tests, JSON sources")
    parser.add_argument("--checks", type=Path, help="JSON with suggest, parts, preserve_nets, compact_nets, returns, loops, switching or edits")
    placement = parser.add_mutually_exclusive_group()
    placement.add_argument("--reserve", type=Path, help="optional local connections for a placed unrouted board")
    placement.add_argument("--legend", type=Path, help="check reference text or stage explicitly permitted moves")
    placement.add_argument("--draft", type=Path, help="fit and draw one blank board, optionally --stage a copy")
    placement.add_argument("--paths", type=Path, help="explicit anchored traces, vias and pours on a placed blank board")
    placement.add_argument("--sketch", type=Path, help="blank-board pin geometry for an agent, JSON with fixed refs")
    placement.add_argument("--layout", type=Path, help="pre-route placement request with fixed refs and optional sketch")
    placement.add_argument("--plan", type=Path, help="placement JSON with move and paths, or requested poses to legalize")
    placement.add_argument("--settle", type=Path, help="joint pre-route poses with fixed references and optional drive")
    parser.add_argument("--refill-record", type=Path, help="trusted editor refill attestation for the candidate")
    parser.add_argument("--receipt", type=Path, help="check staged routes, design and operating inputs after saving")
    parser.add_argument("board", type=Path, nargs="?")
    parser.add_argument("--simulation", type=Path, help="read a trusted haslam.sim result for this exact board")
    parser.add_argument("--before-simulation", type=Path, help="matching simulation result for --before")
    parser.add_argument("--report", type=Path, help="read a previous full JSON report without solving again")
    views = parser.add_mutually_exclusive_group()
    views.add_argument("--preflight", action="store_true", help="check an --edit, saved terminals with --before, or --portfolio identity without solving")
    views.add_argument("--actions", action="store_true", help="compact measurements and screened editor actions")
    parser.add_argument("--priorities", help="comma-separated ordered goals for --handoff on a saved --assist report")
    views.add_argument("--spread", choices=("fin","via"), help="screen a thermal pour or via trial on BOARD from a matching --report")
    views.add_argument("--handoff", action="store_true", help="compact designer or reviewer brief from --sketch or a full saved report")
    views.add_argument("--next", action="store_true", help="one next step or blocking witness")
    views.add_argument("--summary", action="store_true", help="show compact findings and evidence IDs")
    views.add_argument("--tradeoffs", action="store_true", help="side-by-side ranges with BOARD --before ORIGINAL --loads FILE, or a portfolio comparison")
    views.add_argument("--evidence", help="expand one finding ID")
    views.add_argument("--variant", help="expand a trial ID or use 'all' for a small table from --report")
    views.add_argument("--netlist", action="store_true", help="compact schematic evidence for role confirmation")
    parser.add_argument("--limit", type=int, help="rows, 0 for all (default 5, all changes in a comparison --next)")
    parser.add_argument("--loads", type=Path, help='JSON by net, e.g. {"VIN":{"J1.1":1,"U1.3":-1}}')
    parser.add_argument("--film", type=Path, help="effective W/(m² K) by copper layer in JSON for per-net rise")
    parser.add_argument("--pitch", type=pitch_request, help="mesh pitch in mm (default 0.125), or auto for a geometry-sized first pair with --refine")
    parser.add_argument("--field", action="store_true", help="include every triangle's center, density vector and loss")
    parser.add_argument("--tracks", action="store_true", help="attribute loaded-net sheet loss to individual tracks")
    parser.add_argument("--guide", choices=("rails","traces","experiments"),
                        help="explain loaded paths, sample stroke currents or measure centered widening")
    parser.add_argument("--assist", action="store_true", help="explain loss and propose separate copper trials")
    parser.add_argument("--lands", action="store_true", help="screen two-land copper balance on saved fills")
    parser.add_argument("--edit", type=Path, help="project an approximate copper edit onto available space")
    parser.add_argument("--probe-width-mm", type=float, action="append", default=[],
                        help="try widening one unlocked track per loaded net in memory (repeatable)")
    parser.add_argument("--two-pad", action="store_true", help="also measure unloaded two-terminal nets in ohms")
    parser.add_argument("--refine", action="store_true", help="one additional mesh for loaded nets or a baseline portfolio")
    parser.add_argument("--before", type=Path, help="compare using the same loads and mesh settings")
    parser.add_argument("--inspect", action="store_true", help="show pin, mechanical and role evidence")
    parser.add_argument("--intent", type=Path, help="inspect scenarios and access. Pass one scenario's complete loads via --loads")
    parser.add_argument("--copper", action="store_true", help="screen alternative connections on loaded nets")
    parser.add_argument("--copper-limit", type=int, help="maximum additions to measure with --copper")
    if session is None:
        parser.add_argument("--portfolio", type=Path, help="remeasure matched layouts with mesh replay")
    parser.add_argument("--families",type=Path,help="stage matched parent edits or read parent-to-edit groups in a charged handoff")
    parser.add_argument("--copper-preview",action="store_true",help="quick matched DC screen of all saved parent and child routes")
    parser.add_argument("--open-bridge",type=Path,help="read-only short connection proposal from a matching native DRC report")
    parser.add_argument("--release-wire",action="store_true",help="also consider removing one geometrically redundant unlocked track")
    parser.add_argument("--detour-wire",action="append",metavar="NET",help="permit rerouting one unlocked segment of this net as part of a bridge")
    parser.add_argument("--coach",action="store_true",help="compact author revision brief from native DRC and optional measured report")
    args = parser.parse_args(argv)
    if args.coach:
        allowed = {"board","coach","drc_report","loads","checks","report"}
        if not (args.board and args.drc_report and args.loads and args.checks) or any(
                k not in allowed and v != parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use BOARD --coach --drc-report FILE --loads FILE --checks FILE [--report FILE]")
        from .coach import feedback
        try:
            result = feedback(args.board,read_json(args.checks),read_json(args.loads),
                              read_json(args.drc_report),read_json(args.report) if args.report else None)
            print(json.dumps(result,allow_nan=False))
        except (ValueError,TypeError,KeyError,AttributeError,OSError) as exc:
            parser.error(str(exc))
        return 0
    if args.open_bridge or args.release_wire or args.detour_wire:
        if not args.board or not args.open_bridge or any(
                k not in {"board","open_bridge","release_wire","detour_wire"} and value!=parser.get_default(k)
                for k,value in vars(args).items()):
            parser.error("use BOARD --open-bridge DRC.json [--release-wire] [--detour-wire NET] alone")
        from .open_bridge import propose as propose_bridge
        try:
            output=propose_bridge(args.board,read_json(args.open_bridge),release=args.release_wire,
                                  detour=args.detour_wire or ())
        except (ValueError,TypeError,KeyError,AttributeError,OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(output,allow_nan=False))
        return int(output["proposal"] is None)
    if args.copper_preview:
        if not (getattr(args,"portfolio",None) and args.families) or any(
                k not in {"portfolio","families","copper_preview"} and v!=parser.get_default(k)
                for k,v in vars(args).items()):
            parser.error("use --portfolio FILE --families FILE --copper-preview")
        from .families import preview
        try:
            output=preview(args.portfolio,read_json(args.portfolio),read_json(args.families))
        except (OSError,KeyError,TypeError,ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(output,allow_nan=False))
        return int(bool(output["holds"]))
    if args.priorities is not None and not (args.handoff and args.report):
        parser.error("--priorities requires --report and --handoff")
    if args.handoff and (not (args.report or args.sketch) or args.limit is not None):
        parser.error("use --handoff with --sketch or --report")
    if args.tradeoffs and not (args.report or getattr(args,"portfolio",None) or (args.board and args.before)):
        parser.error("--tradeoffs requires BOARD --before ORIGINAL --loads FILE, a saved comparison or a baseline portfolio")
    limit = 5 if args.limit is None else args.limit
    if limit < 0:
        parser.error("--limit must be nonnegative")
    if args.preflight and getattr(args,"portfolio",None):
        if any(k not in {"portfolio","preflight","charge"} and v!=parser.get_default(k)
               for k,v in vars(args).items()):
            parser.error("--portfolio --preflight accepts optional --charge only")
        from .portfolio import evaluate
        try:
            sources=None
            if args.charge:
                from .charge import validate
                sources=read_json(args.charge)
                validate(sources)
            output=evaluate(read_json(args.portfolio),manifest=args.portfolio,
                            session=session,preflight=True,charge_request=sources)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            parser.error(str(exc))
        print(json.dumps(output,allow_nan=False))
        return int(bool(output["holds"]))
    if args.preflight:
        allowed = {"board","limit","preflight"}
        if args.before:
            allowed.update(("before","refill_record"))
        else:
            if not (args.edit and args.loads):
                parser.error("--preflight needs --edit with --loads or a saved --before")
            allowed.update(("edit","loads","checks","intent"))
        if any(k not in allowed and v != parser.get_default(k) for k,v in vars(args).items()):
            parser.error("--preflight checks an original edit or two saved files separately, without solving")

    def read(path):
        try:
            return read_json(path)
        except (OSError, ValueError) as exc:
            parser.error(f"{path}: {exc}")

    family_run=bool(args.families and getattr(args,"portfolio",None) and args.charge and args.tradeoffs and args.refine)
    if args.families and not family_run:
        if args.assist and args.loads and getattr(args,"stage",None):
            common=("loads","checks","charge","intent","film","pitch","refine")
            if any(k not in {"families","assist","stage",*common} and v!=parser.get_default(k)
                   for k,v in vars(args).items()):
                parser.error("use --families FILE --assist --loads FILE --stage EMPTY_DIRECTORY with shared inputs")
            from .families import stage as stage_families
            options=[]
            for k in common:
                value=getattr(args,k)
                if value!=parser.get_default(k):
                    options.append("--"+k)
                    if value is not True:
                        options.append(str(value))
            try:
                result=stage_families(args.families,read(args.families),args.stage,options,main)
            except (OSError,ValueError) as exc:
                parser.error(str(exc))
            print(json.dumps(result,allow_nan=False))
            return int(any(r["status"]=="held" for r in result["parents"].values()))
        if not (args.handoff and args.report) or any(
                k not in {"families","report","handoff"} and v!=parser.get_default(k)
                for k,v in vars(args).items()):
            parser.error("use --families with staged assist or a saved portfolio handoff")

    if args.drc_report or args.router_report:
        if any(k not in {"drc_report","router_report","limit"} and v!=parser.get_default(k)
               for k,v in vars(args).items()):
            parser.error("use --drc-report FILE and/or --router-report FILE with optional --limit")
        from .attempt import read_attempt
        try:
            observation=read_attempt(args.drc_report,args.router_report,limit=limit)
        except (OSError,ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(observation,allow_nan=False))
        return int(bool(observation["holds"]))

    if args.tradeoffs and args.report and args.board:
        allowed={"tradeoffs","report","board","loads","checks","intent","film","charge","refine"}
        if not args.loads or any(k not in allowed and v!=parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use ROUTED --report DIR/batch.json --tradeoffs --loads FILE and original inputs")
        from .copper_followup import review_all
        try:
            inputs={name:read(path) for name,path in (
                ("checks",args.checks),("intent",args.intent),("film",args.film),("sources",args.charge)) if path}
            result=review_all(args.board,args.report,read(args.loads),refine=args.refine,**inputs)
        except RuleInputError:
            raise
        except (OSError,KeyError,TypeError,ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(result,allow_nan=False))
        return int(bool(result["holds"]))

    if args.tradeoffs and args.before:
        allowed={"tradeoffs","board","before","refill_record","charge","refine","pitch","receipt",
                 "loads","checks","intent","film"}
        if not args.board or not args.loads or any(
                k not in allowed and v!=parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use BOARD --before ORIGINAL --loads FILE --tradeoffs with optional "
                         "--checks, --intent, --film, --receipt, --refill-record, --charge, --pitch or --refine")
        from .pair import review
        def optional(path):
            if path is None:
                return None
            value=read(path)
            if not isinstance(value,dict):
                parser.error("expected a JSON object in "+str(path))
            return value
        try:
            output=review(args.board,args.before,read(args.loads),checks=optional(args.checks),
                          film=optional(args.film),intent=optional(args.intent),pitch=args.pitch,
                          refill=optional(args.refill_record),sources=optional(args.charge),receipt=optional(args.receipt),
                          refine=args.refine,session=session)
        except RuleInputError:
            raise
        except (OSError,KeyError,TypeError,ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(output,allow_nan=False))
        return int(bool(output["holds"]))

    if args.charge and getattr(args,"portfolio",None):
        allowed={"charge","portfolio","tradeoffs","refine","families"}
        if not args.tradeoffs or any(k not in allowed and v!=parser.get_default(k)
                                     for k,v in vars(args).items()):
            parser.error("use --portfolio FILE --tradeoffs --charge FILE with optional --refine")
        from .pair import alternatives
        try:
            sources=read(args.charge)
            output=alternatives(args.portfolio,sources,refine=args.refine)
            if family_run:
                from .families import isolate,dc_recheck
                from .pair import screen_manifest
                manifest=read(args.portfolio)
                output["family_review"]=isolate(output,read(args.families),manifest,sources,
                    lambda subset:screen_manifest(args.portfolio,sources,subset,True))
                if output["holds"]:
                    output["dc_recheck"]=dc_recheck(args.portfolio,output,manifest,read(args.families))
        except RuleInputError:
            raise
        except (OSError,KeyError,TypeError,ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(output,allow_nan=False))
        return int(bool(output["holds"]))

    proposal_charge = None
    if args.charge and args.assist:
        allowed = {"board","charge","assist","loads","checks","intent","edit","film","pitch",
                   "refine","refill_record","receipt","limit","lands","guide","summary","tracks","field","stage"}
        if (not args.board or not args.loads or not args.checks or
                any(k not in allowed and v!=parser.get_default(k) for k,v in vars(args).items())):
            parser.error("use BOARD --assist --charge SOURCES --loads FILE --checks FILE for joint proposals")
        proposal_charge = read(args.charge)
        if not isinstance(proposal_charge,dict) or not proposal_charge:
            parser.error("expected a nonempty object of charge sources")
    elif args.charge:
        allowed = {"board","charge","before","refill_record","refine"}
        if not args.board or any(k not in allowed and v!=parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use BOARD --charge SOURCES with optional --before, --refill-record and --refine")
        from .dc import Snapshot
        from . import charge
        snapshot=session.snapshot if session else Snapshot
        try:
            old=snapshot(args.before) if args.before else None
            after=snapshot(args.board,previous=old.saved if old and not args.refill_record else None)
            if args.refill_record:
                after=after.with_refill(read(args.refill_record))
            result=charge.run(after,read(args.charge),before=old,shift=args.refine)
        except RuleInputError:
            raise
        except (OSError, ValueError) as err:
            parser.error(str(err))
        print(json.dumps(result,allow_nan=False))
        return int(bool(result["holds"]))

    if args.spread:
        allowed = {"board","report","spread","refill_record"}
        if not (args.board and args.report) or any(
                k not in allowed and v != parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use BOARD --report FILE --spread fin|via and optional --refill-record")
        from .dc import Snapshot
        from .focus_probe import spread
        try:
            snapshot = (session.snapshot if session else Snapshot)(args.board)
            if args.refill_record:
                snapshot = snapshot.with_refill(read(args.refill_record))
            report = read(args.report)
            if report.get("assist",{}).get("schema")!="haslam.review.assist/1":
                raise ValueError("need a full --assist --refine review with loads and heat checks")
            from .exchange import open_review
            check,held = open_review(report)
            if held:
                print(json.dumps(check,allow_nan=False))
                return 1
            plan = spread(snapshot,report,mode=args.spread)
            print(json.dumps(plan,allow_nan=False))
            return int("edit" not in plan)
        except RuleInputError:
            raise
        except (OSError,KeyError,ValueError,TypeError,IndexError,AttributeError,ArithmeticError) as exc:
            parser.error(f"invalid spreading request ({exc})")
    if args.simulation or args.before_simulation:
        allowed = {"board", "simulation", "before", "before_simulation", "limit"}
        if not args.board or not args.simulation or any(
                k not in allowed and v != parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use BOARD --simulation FILE with optional --before BOARD --before-simulation FILE or --limit")
        from .simulation import summarize
        try:
            data = summarize(args.board, args.simulation, before=args.before,
                             baseline=args.before_simulation, limit=limit)
            print(json.dumps(data, allow_nan=False))
        except (AttributeError,KeyError,TypeError,IndexError,ArithmeticError,ValueError,OSError) as exc:
            parser.error(f"invalid simulation evidence ({exc})")
        return 0
    if args.copper_limit is not None and (not args.copper or args.copper_limit < 1):
        parser.error("--copper-limit requires --copper and a positive integer")
    def comparison_view(report):
        if args.tradeoffs:
            from .contrast import contrasts
            return contrasts(report)
        from .trade import compact, decision, table
        if args.next:
            return decision(report,args.limit or 0)
        return (table if args.summary else compact)(report,limit)

    if getattr(args, "portfolio", None):
        if any(k not in {"portfolio","actions","next","summary","tradeoffs","limit","refine"} and v != parser.get_default(k) for k, v in vars(args).items()):
            parser.error("--portfolio accepts --next, --summary, --tradeoffs or --actions with a baseline and optional --limit or --refine")
        from .portfolio import load
        try:
            result = load(args.portfolio,refine=args.refine)
        except RuleInputError:
            raise
        except (OSError, KeyError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        if result.get("schema")=="haslam.review.choices/1":
            view = comparison_view(result) if args.actions or args.summary or args.tradeoffs or args.next else result
            print(json.dumps(view,allow_nan=False))
            return int(bool(result["unresolved"]))
        if args.actions or args.next or args.summary or args.tradeoffs or args.limit!=parser.get_default("limit"):
            parser.error("comparison views require a baseline")
        print(json.dumps(result, allow_nan=False))
        return int(bool(result["ranking"]["unresolved"]))
    if getattr(args, "frontier", None):
        if any(k != "frontier" and v != parser.get_default(k) for k, v in vars(args).items()):
            parser.error("--frontier must be used alone")
        from .frontier import load
        try:
            ranking = load(args.frontier)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(ranking, allow_nan=False))
        return int(bool(ranking["unresolved"]))
    if getattr(args, "batch", None):
        if any(k != "batch" and v != parser.get_default(k) for k, v in vars(args).items()):
            parser.error("--batch must be used alone")
        from .session import batch
        try:
            return batch(read(args.batch))
        except ValueError as exc:
            parser.error(str(exc))
    def relay(report):
        from .exchange import handoff
        try:
            goals = [g.strip() for g in args.priorities.split(",")] if args.priorities is not None else []
            view,blocked = handoff(report,priorities=goals)
            if args.families:
                from .families import feedback
                if report.get("schema")!="haslam.review.alternatives/1":
                    raise ValueError("families require a charged comparison")
                view["routed_feedback"]=feedback(report,read(args.families))
                if "dc_recheck" in report:
                    view["dc_recheck"]=report["dc_recheck"]
                scoped=report.get("family_review",{})
                if "recheck" in scoped:
                    if scoped["original"]!=view["routed_feedback"] or not report["holds"]:
                        raise ValueError("changed family review")
                    subset=scoped["recheck"]
                    if (set(subset["order"])!=set(report["order"])-set(scoped["excluded"]) or
                            any(report["board_sha256"][n]!=v for n,v in subset["board_sha256"].items())):
                        raise ValueError("unmatched family subset")
                    from .summary import digest as family_digest
                    if (family_digest(subset)!=scoped["recheck_digest"] or
                            feedback(subset,scoped["subgroups"])!=scoped["feedback"]):
                        raise ValueError("changed family recheck")
                    view["separate_check"]=dict(status=subset["status"],scope=scoped["scope"],
                        excluded=scoped["excluded"],feedback=scoped["feedback"])
            print(json.dumps(view,allow_nan=False))
            return int(blocked)
        except (KeyError,TypeError,ValueError,AttributeError,IndexError) as exc:
            parser.error(f"invalid handoff: {exc}")

    def output(report):
        if args.handoff:
            return relay(report)
        if args.tradeoffs and (not isinstance(report,dict) or report.get("schema")!="haslam.review.choices/1"):
            parser.error("--tradeoffs requires a saved baseline comparison. To compare two boards directly, "
                         "use BOARD --before ORIGINAL --loads FILE --tradeoffs")
        try:
            if isinstance(report,dict) and report.get("schema") in ("haslam.review.lanes/1","haslam.review.drawing/1"):
                if report["schema"]=="haslam.review.drawing/1":
                    from .drawing import compact as lanes
                else:
                    from .reservations import compact as lanes
                if not (args.next or args.variant or args.actions or args.summary):
                    parser.error("use --next or --variant with a routing report")
                try:
                    view = lanes(report, args.variant or (None if args.next else "all"))
                    print(json.dumps(view,allow_nan=False))
                    return 0
                except (AttributeError,TypeError,KeyError,ValueError) as exc:
                    parser.error(f"invalid routing report: {exc}")
            if isinstance(report,dict) and report.get("schema")=="haslam.review.layout/1":
                from .sketch import compact as layout_summary
                if not (args.next or args.variant or args.summary or args.actions):
                    parser.error("use --next or --variant with a placement report")
                try:
                    view = layout_summary(report,args.variant or (None if args.next else "all"))
                except (KeyError,TypeError,AttributeError,IndexError) as exc:
                    parser.error(f"invalid placement report: {exc}")
                print(json.dumps(view,allow_nan=False))
                return int(not view["count"])
            if isinstance(report,dict) and report.get("schema")=="haslam.review.blocked/1":
                print(json.dumps({k:report[k] for k in ("schema","section","file_type","reason","step")
                                  if isinstance(report.get(k),str)},allow_nan=False))
                return 1
            if isinstance(report,dict) and report.get("schema")=="haslam.review.alternatives/1":
                if args.variant is None and not args.summary:
                    parser.error("use --handoff or --variant ID for a saved charged comparison")
                from .alternatives_brief import brief
                try:
                    view,held=brief(report,args.variant)
                except (TypeError,KeyError,AttributeError,IndexError) as exc:
                    parser.error(f"invalid saved menu: {exc}")
                print(json.dumps(view,allow_nan=False))
                return int(held)
            if isinstance(report,dict) and report.get("schema")=="haslam.review.choices/1":
                if not (args.summary or args.tradeoffs or args.actions or args.next or args.variant=="all"):
                    parser.error("use --next for the choice, --variant all for ranges, --summary, --tradeoffs or --actions for details")
                try:
                    from .trade import ranges
                    view = ranges(report) if args.variant=="all" else comparison_view(report)
                except (KeyError,TypeError,IndexError,AttributeError,ValueError) as exc:
                    parser.error(f"invalid saved comparison: {exc}")
                print(json.dumps(view,allow_nan=False))
                return int(bool(report["unresolved"]))
            if args.variant is not None:
                from .assist import expand, options
                view = options(report) if args.variant=="all" else expand(report, args.variant)
            elif args.netlist:
                from .assist import netlist
                view = netlist(report)
            elif args.next:
                from .actions import next_step
                view = next_step(report)
            elif args.actions:
                from .actions import compact
                view = compact(report, limit)
            else:
                view = present(report, limit=limit, evidence=args.evidence) if args.summary or args.evidence else report
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(view, allow_nan=False))
        return int(bool(report.get("intent_conflicts") or report.get("change",{}).get("intent_conflicts"))
                   or bool(report.get("placement", {}).get("intent_blocked"))
                   or any("error" in row for row in report["results"].values())
                   or any("error" in row for rows in report.get("checks", {}).values() for row in rows.values()))


    if args.legend:
        allowed = {"board","legend","stage","next"}
        if not args.board or any(k not in allowed and v!=parser.get_default(k)
                                 for k,v in vars(args).items()):
            parser.error("use BOARD --legend FILE with optional --stage DIR or --next")
        from . import silk_text
        destination = getattr(args,"stage",None)
        try:
            result = silk_text.compose(args.board,read(args.legend),destination=destination)
        except RuleInputError:
            raise
        except (TypeError,ValueError,OSError,KeyError) as exc:
            parser.error(str(exc))
        print(json.dumps(silk_text.compact(result) if args.next else result,allow_nan=False))
        return int(bool(destination and not result["staged"]))
    if args.draft:
        allowed = {"board","draft","stage","loads","checks","intent","next"}
        if not args.board or any(k not in allowed and v!=parser.get_default(k)
                                 for k,v in vars(args).items()):
            parser.error("use BOARD --draft FILE with optional --stage DIR, --next, --loads, --checks or --intent")
        from .draft import compact as draft_view, compose
        try:
            result = compose(args.board,read(args.draft),
                             loads=read(args.loads) if args.loads else {},
                             checks=read(args.checks) if args.checks else {},
                             intent=read(args.intent) if args.intent else None,
                             destination=getattr(args,"stage",None))
            print(json.dumps(draft_view(result) if args.next else result,allow_nan=False))
            return int(not result["ready"])
        except RuleInputError:
            raise
        except (TypeError, ValueError, OSError, KeyError) as exc:
            parser.error(str(exc))
    if args.reserve or args.paths:
        allowed = {"board","reserve","paths","checks","intent"}
        if not args.board or any(k not in allowed and v!=parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use BOARD with --reserve or --paths and optional --intent or --checks")
        from .dc import Snapshot
        if args.paths:
            from .drawing import plan as reserve
        else:
            from .reservations import plan as reserve
        try:
            report = reserve((session.snapshot if session else Snapshot)(args.board),read(args.reserve or args.paths),
                             checks=read(args.checks) if args.checks else {},
                             intent=read(args.intent) if args.intent else None)
            print(json.dumps(report,allow_nan=False))
            return int(bool(args.paths and not report["options"]))
        except RuleInputError:
            raise
        except (ValueError,TypeError,KeyError,OSError) as exc:
            parser.error(str(exc))
    if args.sketch or args.layout:
        # This is a geometry-only exchange. On an unrouted design the net
        # currents describe future use. Do not solve the placeholder copper.
        allowed = {"board","sketch","layout","loads","checks","intent","handoff"}
        if not args.board or any(k not in allowed and v != parser.get_default(k)
                                 for k, v in vars(args).items()):
            parser.error("use BOARD with --sketch or --layout and optional --loads, --checks, --intent")
        from .dc import Snapshot
        from .sketch import planning
        try:
            board = (session.snapshot if session else Snapshot)(args.board)
            result = planning(board, read(args.sketch or args.layout), solve=bool(args.layout),
                              loads=read(args.loads) if args.loads else {},
                              checks=read(args.checks) if args.checks else {},
                              intent=read(args.intent) if args.intent else None)
            if args.handoff:
                return relay(result)
            print(json.dumps(result, allow_nan=False))
        except RuleInputError:
            raise
        except (TypeError, ValueError, OSError, KeyError) as exc:
            parser.error(str(exc))
        return int(bool(args.layout and not result["placement"].get("alternatives")))
    if args.variant is not None and not args.report:
        parser.error("--variant requires a saved --report")
    destination = getattr(args,"stage",None)
    if destination and args.assist:
        allowed={"board","assist","stage","loads","checks","charge","intent","film","pitch","refine",
                 "refill_record","receipt"}
        if not (args.board and args.loads) or any(
                k not in allowed and v!=parser.get_default(k) for k,v in vars(args).items()):
            parser.error("use ROUTED --assist --loads FILE --stage EMPTY_DIRECTORY and optional review inputs")
    elif destination:
        if not (args.board and args.report and args.variant) or any(
                k not in {"stage","board","report","variant"} and v!=parser.get_default(k)
                for k,v in vars(args).items()):
            parser.error("use BOARD --report FILE --variant ID --stage EMPTY_DIRECTORY")
        from .dc import Snapshot
        from .stage import stage
        try:
            report = read(args.report)
            if isinstance(report,dict) and report.get("schema")=="haslam.review.layout/1":
                from .sketch import stage_layout
                result=stage_layout(Snapshot(args.board),report,args.variant,destination)
            elif isinstance(report,dict) and report.get("schema")=="haslam.review.drawing/1":
                from .drawing import write
                result=write(Snapshot(args.board),report,args.variant,destination)
            elif isinstance(report,dict) and report.get("schema")=="haslam.review.lanes/1":
                from .reservations import write
                result=write(Snapshot(args.board),report,args.variant,destination)
            elif args.variant=="all":
                from .copper_followup import stage_all
                result=stage_all(Snapshot(args.board),report,destination)
                print(json.dumps(result,allow_nan=False))
                return int(bool(result["holds"]))
            else:
                result=stage(Snapshot(args.board),report,args.variant,destination)
        except RuleInputError:
            raise
        except (KeyError, TypeError, ValueError, OSError) as exc:
            parser.error(str(exc))
        print(json.dumps(result,allow_nan=False))
        return 0
    if args.report:
        if (args.checks or args.receipt or args.refill_record or args.plan or args.intent or args.inspect or args.copper
                or args.guide or args.assist or args.edit or args.settle or args.lands):
            parser.error("check and refill inputs require a board")
        if args.board or args.before or args.loads or args.film or args.field or args.tracks or args.two_pad or args.refine or args.pitch is not None or args.probe_width_mm:
            parser.error("--report cannot be combined with board inputs or solver options")
        if not (args.summary or args.tradeoffs or args.evidence or args.actions or args.next or args.variant or args.netlist or args.handoff):
            parser.error("choose --handoff, --next, --summary, --actions, --variant, --netlist or --evidence for --report")
        return output(read(args.report))
    if not args.board:
        parser.error("expected a board or --report")
    if args.pitch is None:
        args.pitch = .125
    from .dc import Snapshot
    loads = read(args.loads) if args.loads else {}
    if not isinstance(loads, dict):
        parser.error("expected a JSON object keyed by net")
    if args.probe_width_mm and (not loads or any(not math.isfinite(w) or w <= 0 for w in args.probe_width_mm)):
        parser.error("width probes require explicit loads and positive finite widths")
    film = read(args.film) if args.film else None
    if args.film and (not loads or not isinstance(film, dict) or not film):
        parser.error("--film requires loads and a JSON object keyed by copper layer")
    snapshot = session.snapshot if session else Snapshot
    old_board = snapshot(args.before) if args.before else None
    board = snapshot(args.board, previous=old_board.saved if old_board and not args.refill_record else None)
    if args.refill_record:
        try:
            board=board.with_refill(read(args.refill_record))
        except ValueError as exc:
            parser.error(str(exc))
    fixed = switches = ()
    taps = None
    checks = {}
    if args.checks:
        from .checks import analyze, compact_nets, protected, sense_ports
        checks = read(args.checks)
        try:
            fixed = protected(checks)
            switches = compact_nets(checks)
            taps = sense_ports(checks)
        except ValueError as exc:
            parser.error(str(exc))
    sizing = None
    if args.pitch == "auto":
        if not args.refine:
            parser.error("--pitch auto needs --refine for a distinct second sample")
        from .dc import pitch_plan
        try:
            sizing = pitch_plan(board, old_board, heat=bool(checks.get("heat")))
        except ValueError as exc:
            parser.error(str(exc))
        args.pitch = sizing["first_mm"]
    inventory = None
    if args.inspect or args.intent or args.netlist:
        from .intent import inspect as inspect_intent
        try:
            request = read(args.intent) if args.intent else None
            if args.intent and not isinstance(request,dict):
                parser.error("--intent requires a JSON object")
            inventory = inspect_intent(board, request, loads=loads if args.loads else None)
        except ValueError as exc:
            parser.error(str(exc))
    if args.receipt:
        from . import realization
        try:
            confirmation = realization.verify(board.board,read(args.receipt),loads=loads,checks=checks,
                                              intent=request if args.intent else None,film=film,charge=proposal_charge)
        except ValueError as exc:
            parser.error(str(exc))
    guide = args.guide or ("traces" if args.assist or args.edit else None)
    if (guide or args.copper) and not loads and inventory and inventory["scenarios"]:
        parser.error("pass one complete --intent scenario's loads object via --loads")
    if guide and not loads:
        parser.error("guidance requires explicit loads, use --two-pad for resistance alone")
    search = board
    if args.intent:
        from .access_guard import conflicts, declared, constrained, regions
        if guide or args.copper or args.probe_width_mm:
            search = constrained(board,regions(request))
    if args.preflight:
        from .edit_screen import preflight
        from shapely.errors import GEOSException
        try:
            screening = preflight(search, before=old_board, edit=read(args.edit) if args.edit else None,
                                  loads=loads, checks=checks if args.checks else None, limit=limit,
                                  intent_issues=declared(inventory["preflight"]) if args.intent else ())
        except (ValueError, ArithmeticError, GEOSException) as exc:
            parser.error(str(exc))
        print(json.dumps(screening,allow_nan=False))
        return int(bool(screening.get("blocked_by") or screening.get("conflict_count")
                        or screening.get("count") or any(screening["unresolved_fill"].values())))
    report = inspect(board, loads, pitch=args.pitch, field=args.field, two_pad=args.two_pad, refine=args.refine,
                     tracks=args.tracks, widths=args.probe_width_mm, film=film, fixed=fixed, compact=switches,
                     sections=bool(guide),probe_snapshot=search,taps=taps)
    if sizing is not None:
        report["pitch_plan"] = sizing
    if args.receipt:
        report["staging_evidence"] = confirmation
    if args.checks:
        report["checks_sha256"] = digest(checks)
        try:
            report["checks"] = analyze(board, checks, args.pitch, args.refine,results=report["results"])
        except ValueError as exc:
            parser.error(str(exc))
    if inventory is not None:
        report["inspect"] = inventory
    if args.intent:
        report["intent"] = request
        report["intent_conflicts"] = declared(inventory["preflight"])
    # Previewing assembly balance needs the saved-board lands before
    # composing any alternatives, including an edit with automatic help.
    if args.lands or args.assist or args.edit:
        from .assist import lands
        report["lands"] = lands(board)
    if guide:
        from .assist import build, intent
        from .guide import analyze as guidance
        try:
            policy = intent(board, loads, checks)
            report["guide"] = guidance(search,report,fixed=fixed,compact=policy["compact_nets"],
                                       experiments=(limit or sum(len(a) for a in board._strokes.values()))
                                       if guide=="experiments" else 0,film=film)
            report["guide"].update(detail=guide,policy=policy)
            if args.assist or args.edit:
                proposal = read(args.edit) if args.edit else None
                if args.edit and not isinstance(proposal, dict):
                    parser.error("--edit requires an object with proposed edits")
                report["assist"] = build(board, report, loads, policy, pitch=args.pitch,
                                         edit=proposal, automatic=args.assist, loops=checks.get("loops"),
                                         **({"charge":proposal_charge} if proposal_charge is not None else {}))
        except ValueError as exc:
            parser.error(str(exc))
    if old_board is not None or "lands" in report or board.saved.layers:
        from .spokes import changes, observe
        report["thermal_relief"] = changes(observe(board),
                                          observe(old_board) if old_board is not None else None,limit=0)
    if args.copper:
        from .edits import propose
        if not loads:
            parser.error("--copper requires explicit loads")
        try:
            report["copper"] = propose(search, loads, pitch=args.pitch, film=film, fixed=fixed, compact=switches,
                                       limit=args.copper_limit)
            if args.intent:
                report["warnings"].insert(0,"Raw --copper edits need separate access checks. Use --assist to stage.")
        except ValueError as exc:
            parser.error(str(exc))
    if args.plan:
        from .placement import plan
        try:
            report["placement"] = plan(board, read(args.plan), fixed)
        except ValueError as exc:
            parser.error(str(exc))
    if args.settle:
        from .assist import settle
        try:
            report["placement"] = settle(board, read(args.settle), loads, fixed)
        except ValueError as exc:
            parser.error(str(exc))
    if args.intent and "placement" in report:
        from .intent import screen_placement
        screen_placement(board, request, report["placement"])
    if "placement" in report:
        report["placement"]["unrouted"] = not (
            board.board.tracks or board.board.vias or board.board.zones or board.board.copper)
    if args.before:
        old = inspect(old_board, loads, pitch=args.pitch, two_pad=args.two_pad, refine=args.refine,
                      film=film, fixed=fixed, taps=taps)
        metrics = ("drop_V", "loss_W", "rise_K") if film else ("drop_V", "loss_W")
        delta = report["change"] = dict(before_sha256=old["board_sha256"], results={})
        if "lands" in report:
            delta["previous_lands"] = lands(old_board)
        changed_fixed = report["preserved_sha256"] != old["preserved_sha256"]
        if changed_fixed:
            from .access_guard import protected_changes
            delta["protected_geometry_changed"] = True
            delta["protected_changes"] = protected_changes(old_board,board,fixed)
            report["warnings"].insert(0, "Protected geometry changed. Review fixed poses, copper, fills and keepouts.")
        design_changed = changed_fixed or report["design_sha256"] != old["design_sha256"]
        if args.intent:
            try:
                previous = conflicts(old_board,request,loads=loads if args.loads else None)
            except ValueError as exc:
                parser.error(str(exc))
            if previous or report["intent_conflicts"]:
                delta["intent_conflicts"] = dict(before=previous,after=report["intent_conflicts"])
                report["warnings"].insert(0,"Declared constraints unresolved. Inspect --intent conflicts before comparing.")
                design_changed = True
        if design_changed:
            delta.update(design_changed=True, before_design_sha256=old["design_sha256"])
            report["warnings"].insert(0, "Design changed. Numerical comparisons unresolved.")
        if args.checks:
            delta["previous_checks"] = analyze(old_board, checks, args.pitch, args.refine,results=old["results"])
        if not design_changed and (loads or args.checks):
            from .neighbors import watch
            old["checks"] = delta.get("previous_checks",{})
            driven = set(loads) | set(switches)
            pair = [watch(s,driven,r,()) for s,r in ((old_board,old),(board,report))]
            if all(pair):
                delta["neighbors"] = pair
        a, b = set(old["connectivity"]["split_nets"]), set(report["connectivity"]["split_nets"])
        delta["split_nets"] = dict(added=sorted(b-a), removed=sorted(a-b))
        from .net_tie import contact_delta
        added,removed = contact_delta(old["connectivity"],report["connectivity"])
        delta["possible_shorts"] = dict(added=added, removed=removed)
        def terminals(result):
            return {net: sorted(k for g in groups for k in g)
                    for net, groups in result["connectivity"]["terminal_groups"].items()}
        ta, tb = terminals(old), terminals(report)
        changed = delta["changed_terminals"] = sorted(n for n in ta.keys() | tb.keys() if ta.get(n) != tb.get(n))
        delta["two_pad"] = {}
        for net in old["two_pad"].keys() | report["two_pad"].keys():
            prior, current = old["two_pad"].get(net, {}), report["two_pad"].get(net, {})
            if design_changed or net in changed or "error" in prior or "error" in current or not prior or not current:
                delta["two_pad"][net] = {"unresolved": True}
            else:
                delta["two_pad"][net] = dict(resistance_ohm=current["resistance_ohm"]-prior["resistance_ohm"],
                                              requires_refill=bool(current["fills"] or prior["fills"]))
        for net, row in report["results"].items():
            prev = old["results"][net]
            if design_changed or net in changed or "error" in row or "error" in prev:
                change = dict(unresolved=True, before=prev.get("error"), after=row.get("error"))
            else:
                change = {k: row[k]-prev[k] for k in metrics}
                if args.refine:
                    compare_refinements(change, prev, row)
                if row["fills"] or prev["fills"]:
                    change["conditional"] = "verify pours with an editor refill"
            delta["results"][net] = change
    if destination and args.assist:
        from .copper_followup import stage_all
        try:
            result=stage_all(board,report,destination)
        except RuleInputError:
            raise
        except (OSError,KeyError,TypeError,ValueError) as exc:
            parser.error(str(exc))
        print(json.dumps(result,allow_nan=False))
        return int(bool(result["holds"]))
    return output(report)


if __name__ == "__main__":
    raise SystemExit(main())
