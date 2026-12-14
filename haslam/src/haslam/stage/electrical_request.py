# SPDX-License-Identifier: GPL-3.0-or-later
"""Translate an LLM design envelope into matched routed-host comparisons."""
import hashlib
import json
import math
from pathlib import Path
from tempfile import mkdtemp

METRICS = ("edge_ripple_V", "export_conversion_loss_W", "capacitor_A", "barrel_rms_A",
           "export_junction_C", "ac_copper_W", "peak_ohm", "rms_V")


def require(ok, why):
    if not ok:
        raise ValueError("stage electrical request: " + why)


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def validate(r):
    keys = {"cell", "source", "load", "frequency_Hz", "cases", "limits", "evidence", "assumptions"}
    require(isinstance(r, dict) and keys <= r.keys() <= keys | {"split", "shares", "priority", "harmonics"},
            "missing or unknown fields")
    require(isinstance(r["cell"], str) and r["cell"].startswith("cell:buck:"), "expected a buck cell")
    for key in ("source", "load"):
        pins = r[key]
        require(isinstance(pins, list) and len(pins) == 2 and
                all(isinstance(p, str) and "." in p for p in pins) and pins[0] != pins[1], key)
    require(number(r["frequency_Hz"]) and r["frequency_Hz"] > 0, "frequency_Hz")
    h = r.get("harmonics", 128)
    require(type(h) is int and h >= 16, "need at least 16 bins for independent holdout tones")
    require(isinstance(r["evidence"], str) and r["evidence"].strip(), "include source evidence")
    require(isinstance(r["assumptions"], list) and all(isinstance(x, str) and x.strip()
                                                      for x in r["assumptions"]), "assumptions")
    require(isinstance(r["limits"], dict) and set(r["limits"]) <= set(METRICS)
            and all(number(v) and v >= 0 for v in r["limits"].values()), "invalid limit or unit")
    priority = r.get("priority", [])
    require(isinstance(priority, list) and all(k in METRICS for k in priority)
            and len(set(priority)) == len(priority), "priority")
    for key in ("shares", "split"):
        require(isinstance(r.get(key, {}), dict), key)
    require(isinstance(r["cases"], dict) and r["cases"], "empty cases")
    for name, c in r["cases"].items():
        require(isinstance(name, str) and name.strip() and isinstance(c, dict)
                and set(c) == {"source_ohm", "source_H", "cap_scale"}, "case fields")
        require(all(number(c[k]) and c[k] >= 0 for k in ("source_ohm", "source_H")), "source impedance")
        scales = c["cap_scale"]
        require(isinstance(scales, dict) and scales and all(number(x) and x > 0 for x in scales.values()),
                "effective capacitance factors by reference")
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


def job(r, seed):
    validate(r)
    f, h = r["frequency_Hz"], r.get("harmonics", 128)
    priority = r.get("priority", [])
    return dict(seeds=[seed], objectives=priority+[k for k in METRICS if k not in priority],
                limits=r["limits"], max_relative=.001,
                extraction=dict(cells=[r["cell"]], source=r["source"], shares=r.get("shares", {}),
                                cap_ids=[], pitches=[.3, .25], anchors=[f, 8*f, h*f], checks=[3*f, 13*f]),
                export=dict(feed=dict.fromkeys(r["source"], 1.), load=dict.fromkeys(r["load"], 1.),
                            split=r.get("split", {}), pitches=[.35, .175], budget=220000),
                cases={name:dict(source_RL=[c["source_ohm"], c["source_H"]], scales=c["cap_scale"],
                                 frequency_Hz=f, harmonics=h, resolve_edges=True,
                                 grid_Hz=[i*f for i in range(1, h+1)])
                       for name, c in r["cases"].items()})


def choose(args, modules, request):
    from haslam.elastic.stages import variant
    from . import hosted, host_feeds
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
        config = job(request, args.seed)
        spec = modules[0]
        choices = {str(i): [variant(spec, i)] for i in range(1+len(spec.get("alternatives") or []))}
        directory = Path(mkdtemp(prefix="stage-replay-", dir=Path(args.out).resolve().parent)) / "runs"
        decision["directory"] = str(directory)
        result = hosted.compare(args.board, choices, config, directory)
        decision.update({k: result[k] for k in ("scores","frontier","blocked","failures","diagnostic") if k in result})
        if result["frontier"]:
            order = config["objectives"]
            key = min(result["frontier"], key=lambda k: ([result["scores"][k][m] for m in order], int(k)))
            trial = result["candidates"][key]["replays"][0]
            chosen = host_feeds.tagged(choices[key][0])
            decision.update(state="selected", selected=key, objectives=order,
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
