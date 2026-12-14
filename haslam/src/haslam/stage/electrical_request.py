# SPDX-License-Identifier: GPL-3.0-or-later
"""Translate an LLM design envelope into matched routed-host comparisons.

The LLM supplies only data it can know (pins, source impedance, effective capacitance per case,
limits that are design requirements, evidence). Everything numerical (grids, frequencies,
harmonics, pad current shares) and the choice among survivors is the engine's own."""
import hashlib
import json
import math
from pathlib import Path
from tempfile import mkdtemp

# The front's objectives: every metric the comparison measures per alternative (worst case over cases, seeds, grids).
METRICS = ("edge_ripple_V", "export_conversion_loss_W", "ac_parts_W", "capacitor_A", "barrel_rms_A",
           "export_junction_C", "ac_copper_W", "peak_ohm", "rms_V")
# The decision currency, W of loss (the evaluator's 1 mW_eq/mW): the export's conversion loss (copper at the sheet
# solve, bypass, converter packages, external ripple work) plus the capacitors' ESR loss of the harmonic currents,
# which the export leaves out (it buffers the commutation port with an ideal capacitor). ac_copper_W is reported,
# not added: the export already charges the commutation currents to the same copper.
LOSS = ("export_conversion_loss_W", "ac_parts_W")
FIELDS = ("cell", "source", "load", "frequency_Hz", "cases", "evidence", "assumptions")
OPTIONAL = ("limits",)
CASE_FIELDS = ("source_ohm", "source_H", "cap_scale")
CASE_OPTIONAL = ("why",)


def require(ok, why):
    if not ok:
        raise ValueError("stage electrical request: " + why)


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate(r):
    require(isinstance(r, dict), "expected an object with fields " + ", ".join(FIELDS + OPTIONAL))
    missing = [k for k in FIELDS if k not in r]
    unknown = sorted(set(r) - set(FIELDS + OPTIONAL))
    require(not missing, f"missing fields {missing}; required ({', '.join(FIELDS)})")
    require(not unknown, f"unknown fields {unknown}; use ({', '.join(FIELDS + OPTIONAL)}). Grids, harmonics, "
                         "pad current shares and the choice among survivors are the engine's")
    require(isinstance(r["cell"], str) and r["cell"].startswith("cell:buck:"),
            f"cell {r['cell']!r}: expected 'cell:buck:<controller ref>'")
    for key in ("source", "load"):
        pins = r[key]
        require(isinstance(pins, list) and len(pins) == 2 and all(isinstance(p, str) and "." in p for p in pins)
                and pins[0] != pins[1],
                f"{key} {pins!r}: expected two distinct 'REF.PIN' strings, [positive, return]")
    require(number(r["frequency_Hz"]) and r["frequency_Hz"] > 0,
            f"frequency_Hz {r['frequency_Hz']!r}: expected a positive finite number")
    require(isinstance(r["evidence"], str) and r["evidence"].strip(),
            "evidence: cite the source of the model inputs (non-empty text)")
    require(isinstance(r["assumptions"], list) and all(isinstance(x, str) and x.strip() for x in r["assumptions"]),
            "assumptions: expected a list of non-empty strings ([] when none)")
    limits = r.get("limits", {})
    require(isinstance(limits, dict), "limits: expected an object {metric: maximum}")
    bad = sorted(set(limits) - set(METRICS))
    require(not bad, f"limits: unknown metrics {bad}; use ({', '.join(METRICS)})")
    for k, v in limits.items():
        require(number(v) and v >= 0, f"limits.{k} {v!r}: expected a non-negative finite number in the metric's unit")
    require(isinstance(r["cases"], dict) and r["cases"], "cases: expected at least one named case")
    for name, c in r["cases"].items():
        where = f"cases.{name}"
        require(isinstance(name, str) and name.strip() and isinstance(c, dict), f"{where}: expected an object")
        missing = [k for k in CASE_FIELDS if k not in c]
        unknown = sorted(set(c) - set(CASE_FIELDS + CASE_OPTIONAL))
        require(not missing, f"{where}: missing fields {missing}; required ({', '.join(CASE_FIELDS)})")
        require(not unknown, f"{where}: unknown fields {unknown}; use ({', '.join(CASE_FIELDS + CASE_OPTIONAL)})")
        for k in ("source_ohm", "source_H"):
            require(number(c[k]) and c[k] >= 0, f"{where}.{k} {c[k]!r}: expected a non-negative finite number")
        scales = c["cap_scale"]
        require(isinstance(scales, dict) and scales,
                f"{where}.cap_scale: expected {{capacitor ref: effective/nominal C factor}}")
        for ref, x in scales.items():
            require(isinstance(ref, str) and ref and number(x) and x > 0,
                    f"{where}.cap_scale.{ref} {x!r}: expected a positive finite factor")
        require("why" not in c or (isinstance(c["why"], str) and c["why"].strip()),
                f"{where}.why: expected non-empty text (the source of this case)")
    json.dumps(r, allow_nan=False)


def read(board):
    from haslam.intent.facts import sidecar
    p = sidecar(board)
    if not p.exists():
        return None
    doc = json.loads(p.read_text())
    stage = (doc.get("knobs") or {}).get("stage") or {}
    if "electrical" not in stage:
        return None
    r = stage["electrical"]
    validate(r)
    return r


def _area(pad):
    from haslam.place.legalize import pad_shape
    return float(pad_shape(pad).area)


def contact_shares(board, cell):
    """Pad current shares from the geometry. Parallel contacts of one package node (the pins of a multi-pin loop
    terminal, the lands of a repeated pad number) are joined by the package and divide the current by the
    conductance of their solder joints, which for one solder thickness is proportional to the land area:
    shares (ref.pin -> fraction, per multi-pin terminal) for the AC loop, split (ref.pin -> {pad uuid: fraction})
    for the export's repeated lands."""
    from types import SimpleNamespace
    from . import cycle
    by = {f.uuid: f for f in board.footprints}
    shares = {}
    for uid, numbers in cell["loop"]:
        if isinstance(numbers, str) or len(numbers) < 2:
            continue
        fp = by[uid]
        areas = {f"{fp.ref}.{n}": sum(_area(p) for p in fp.pads if p.number == n) for n in numbers}
        total = sum(areas.values())
        if not total > 0:
            raise ValueError(f"{fp.ref}: loop pins {numbers} have no copper area")
        shares.update({k: a/total for k, a in areas.items()})
    logical = SimpleNamespace(footprints=[SimpleNamespace(
        uuid=f.uuid, ref=f.ref, pads=[p for i, p in enumerate(f.pads)
                                      if all(q.number != p.number for q in f.pads[:i])]) for f in board.footprints])
    keys = set().union(*cycle.paths(logical, cell))
    split = {}
    for f in board.footprints:
        for n in sorted({p.number for p in f.pads if p.number}):
            lands = [p for p in f.pads if p.number == n]
            if len(lands) > 1 and f"{f.ref}.{n}" in keys:
                total = sum(_area(p) for p in lands)
                split[f"{f.ref}.{n}"] = {p.uuid: _area(p)/total for p in lands}
    return shares, split


def resolve(board_path, request):
    """The engine's numerical plan for one request on this board: pad current shares, the harmonic count whose
    truncated tail holds less than broadband.TOL of the pulse's AC energy, the AC band, and start grids at the
    narrowest contact land (a land narrower than a cell is not resolved); every grid then refines to convergence."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from shapely.ops import unary_union
    from . import broadband, cells, options
    board = load(str(board_path))
    cell, = [c for c in build(board)["structures"]
             if c["kind"] == "commutation_cell" and c["id"] == request["cell"]]
    op = cells._operating_point(board, cell, options.operating_facts(board_path))
    notes = [f"ripple {op['ripple_basis']}"] if op.get("ripple_basis") not in (None, "ideal CCM") else []
    ripple = op["dI"] if op.get("dI") is not None else 0.
    if op.get("dI") is None:
        notes.append("ripple unknown: harmonic count from the switched current alone")
    pulse = dict(current_A=op["I"], duty=op["D"], ripple_pp_A=ripple, phase_turns=0., edge_fraction=op["t_i"]*op["f"])
    harmonics = broadband.harmonics_for([pulse])
    shares, split = contact_shares(board, cell)
    owners = {cell["controller"], cell["inductor"], *cell.get("caps", ()), *cell["switches"].values()} - {None}
    refs = {p.split(".")[0] for p in request["source"] + request["load"]}
    lands = [p for f in board.footprints if f.uuid in owners or f.ref in refs for p in f.pads if p.number and p.net]
    start = min(cells._pad_w(p)[0] for p in lands)
    x0, y0, x1, y1 = unary_union(board.outline).bounds
    fine = start/2
    budget = math.ceil((x1-x0)/fine)*math.ceil((y1-y0)/fine)*len(board.stackup.copper)
    return dict(shares=shares, split=split, harmonics=harmonics, band=[op["f"], harmonics*op["f"]],
                start_mm=start, export_pitches=[start, fine], export_cells=budget, pulse=pulse, notes=notes)


def job(r, seed, plan):
    """The comparison job: r is the validated request, plan the engine's numerical plan (resolve())."""
    from .broadband import TOL
    validate(r)
    f, h = r["frequency_Hz"], plan["harmonics"]
    return dict(seeds=[seed], objectives=list(METRICS), limits=r.get("limits", {}), max_relative=TOL,
                extraction=dict(cells=[r["cell"]], source=r["source"], shares=plan["shares"], cap_ids=[],
                                pitches=[plan["start_mm"], plan["start_mm"]/2], band=plan["band"], tol=TOL),
                export=dict(feed=dict.fromkeys(r["source"], 1.), load=dict.fromkeys(r["load"], 1.),
                            split=plan["split"], pitches=plan["export_pitches"], budget=plan["export_cells"]),
                cases={name: dict(source_RL=[c["source_ohm"], c["source_H"]], scales=c["cap_scale"],
                                  frequency_Hz=f, harmonics=h, resolve_edges=True,
                                  grid_Hz=[i*f for i in range(1, h+1)])
                       for name, c in r["cases"].items()})


def loss_W(score):
    return math.fsum(score[k] for k in LOSS)


def pick(result):
    """Among the eligible nondominated survivors (explicit limits and coverage gaps already gate the frontier),
    the one with the least loss in W; ties by name."""
    return min(result["frontier"], key=lambda k: (loss_W(result["scores"][k]), int(k)))


def choose(args, modules, request):
    from haslam.elastic.stages import variant
    from . import broadband, hosted, host_feeds
    decision = dict(verified=False, state="blocked", evidence=request["evidence"],
                    assumptions=request["assumptions"])
    try:
        require(args.stage_pick and not args.no_physics and not args.no_judge and not args.optimization
                and args.ground == "auto" and args.finish in ("negotiate", "negotiate+bridge"),
                "require judged native routing and default ground and physics")
        require(modules and len(modules) == 1 and modules[0].get("cells") == [request["cell"]]
                and modules[0].get("interface_complete"), "need one complete matching module")
        from haslam.intent.facts import sidecar, typical
        facts = json.loads(sidecar(args.board).read_text()).get("facts", {})
        cell = facts.get("cells", {}).get(request["cell"], {})
        for field in ("V_in_V", "V_out_V", "I_out_A", "f_sw_Hz"):
            require((typical(cell.get(field)) or 0) > 0, "missing operating fact " + field)
        require(typical(cell["f_sw_Hz"]) == request["frequency_Hz"], "conflicting frequency")
        if not cell.get("t_i_s"):
            decision["assumptions"] = [*request["assumptions"], "transition time from model or prior"]
        plan = resolve(args.board, request)
        decision["plan"] = dict(harmonics=plan["harmonics"], band_Hz=plan["band"], start_mm=plan["start_mm"],
                                shares=plan["shares"], split=plan["split"], notes=plan["notes"])
        config = job(request, args.seed, plan)
        spec = modules[0]
        choices = {str(i): [variant(spec, i)] for i in range(1+len(spec.get("alternatives") or []))}
        directory = Path(mkdtemp(prefix="stage-replay-", dir=Path(args.out).resolve().parent)) / "runs"
        decision["directory"] = str(directory)
        seen = len(broadband.RESOLUTION)
        result = hosted.compare(args.board, choices, config, directory)
        decision["resolution"] = broadband.RESOLUTION[seen:]
        decision.update({k: result[k] for k in ("scores","frontier","blocked","failures","diagnostic") if k in result})
        if result["frontier"]:
            key = pick(result)
            trial = result["candidates"][key]["replays"][0]
            chosen = host_feeds.tagged(choices[key][0])
            decision.update(state="selected", selected=key, decided_by=list(LOSS),
                            loss_W={k: loss_W(result["scores"][k]) for k in result["frontier"]},
                            expected_sha256=trial["audit"]["board_sha256"])
            return [chosen], decision
    except Exception as exc:
        decision["error"] = f"{type(exc).__name__}: {exc}"
    return modules, decision


def confirm(decision, report, out, modules):
    """Never transfer measurements to a different final refill."""
    from .host_feeds import check_host
    if decision.get("state") != "selected":
        return
    try:
        require(hashlib.sha256(Path(out).read_bytes()).hexdigest() == decision["expected_sha256"],
                "delivered board changed after comparison")
        require(not check_host(report, modules) and not report["plane_audit"]["hazards"], "final audit failed")
        decision["state"] = "conditional"
    except Exception as exc:
        decision.update(state="recheck_required", error=str(exc))
