# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rail physics of routed boards: haslam's full board evaluation (haslam.excite.evaluate) of each board, and what it
says about the board's power rails, checked against the board's limits.

Per board, in a child process (its memory is returned between boards; its peak RSS, wall and CPU are recorded):
  python -m haslam.excite.evaluate BOARD -o NAME.eval.json [--intent FACTS] [--project DIR] [--drc DRC | --no-drc]
  python -m haslam.intent status NAME.eval.json -o NAME.status.json --no-advice [--intent INTENT]   (mW_eq)
and `summarize` reads the evaluation (no haslam import, so the reader and its tests need no venv):
- copper loss (W, the median corner as the per-experiment analyses read it): rail copper (the nets the DC band drops a
  load's voltage on, or asks about as a rail) and return copper (the other priced nets: grounds and returns), DC and
  switching-harmonic copper, hot-loop, switch-node and part losses; the status cost tier (mW_eq);
- each rail -> load drop (V), the hottest track's rise (K), part junction temperatures (C);
- limit checks at the typical point (the evaluator's own u = value / limit, index 0 of its corners), one per
  observation with a limit: every rail -> load drop against drop_share x the rail's voltage, the hottest track's rise
  against dT_max_K, the copper loss against copper_loss_share x the delivered
  power, each part's junction against its class rating; and every rail whose loads the copper cannot reach (an open
  rail: no current at all) as a failed check. A check fails when u > 1. The limits are the evaluator's: the operating
  facts' `requirements` when they state them, else haslam.excite.dc's priors (marked `prior`). A check is `assumed`
  when its limit is a prior or the values it rests on (a rail's current or voltage, a part's rating, the ambient)
  are class priors the evaluator asks about (its `questions`, estimated from the parts); those are listed with it,
  so a failure on an assumption reads as one, and stating the fact settles it.

Runs in a venv with the haslam package (haslamres builds one), from a folder with haslam on PYTHONPATH or installed:
  python rails_board.py --board NAME=PATH [--drc NAME=DRC.json] ... --raw DIR --out OUT.json
                        [--project DIR] [--intent FILE] [--pintypes FILE]
Writes OUT.json {boards: {NAME: summary | {error}}, requirements, intent, pintypes} and DIR/NAME.eval.json (the raw
evaluation, which haslamres keeps gzipped beside the summary).
"""
import argparse
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

LOSS_IDS = ("loss.copper", "loss.copper_ac", "loss.loop", "loss.loop_ac", "loss.swnode", "loss.part")
# observation id -> (check kind, the operating facts' requirement that sets its limit, or None: a part's class rating)
LIMITED = {"drop.rail": ("drop", "drop_share"), "heat.track": ("track_heat", "dT_max_K"),
           "loss.copper": ("copper_loss", "copper_loss_share"), "temp.junction": ("junction", None)}
RAIL_CHECKS = ("drop", "track_heat", "copper_loss", "open")     # what the rails must meet; junction is the parts'
# the requirements and the haslam.excite.dc prior each falls back to (read from the evaluator, never set here)
REQUIREMENT_PRIORS = {"drop_share": "DROP_SHARE", "copper_loss_share": "LOSS_SHARE", "dT_max_K": "DT_MAX"}
ASSUMED_SHOWN = 6        # assumptions listed per check (the evaluator's questions list them all)


def _med(o):
    v = o.get("values") or []
    return float(statistics.median(v)) if v else None


def _typ(xs):
    return float(xs[0]) if xs else None


def _related(questions, *keys):
    """The evaluator's questions (values resting on class priors) about a rail, net, part or load: those whose rail is
    one of `keys` or whose subject names one (dc:LOAD@RAIL, heat:PART, cell outputs by their rail)."""
    out = []
    for q in questions:
        subj = str(q.get("subject") or "")
        names = {subj, subj.split(":", 1)[-1]} | set(subj.split(":", 1)[-1].split("@"))
        if q.get("rail") in keys or names & set(keys):
            out.append(q)
    return out


def _assumed(qs, limit_source, limit_basis):
    rows = [f"{q.get('subject')} {q.get('name')}: {str(q.get('basis') or '')[:160]}" for q in qs]
    if limit_source != "intent":
        rows.insert(0, f"limit: {limit_basis} ({limit_source})")
    return rows


def summarize(ev, status=None, requirements=None):
    """The rail physics of one evaluation (haslam.excite.evaluate's JSON), status: haslam.intent status JSON or None,
    requirements: {name: {value, source}} (rails_board.requirements). Pure: no haslam import."""
    requirements = requirements or {}
    obs = ev.get("observations") or []
    questions = [q for q in ev.get("questions") or [] if isinstance(q, dict)]
    loss = {}
    for k in LOSS_IDS:
        xs = [o for o in obs if o.get("id") == k and o.get("values") and not o.get("invalid") and not o.get("invalid_why")]
        if xs:
            loss[k] = dict(median_W=sum(_med(o) for o in xs), n=len(xs))
    # rail / return copper: the copper loss's split by net (the typical point's) scaled to the median corner
    rails, priced, by_net = set(), set(), {}
    for o in obs:
        sc = o.get("scope") or {}
        if o.get("id") == "drop.rail" and sc.get("rail"):
            rails.add(sc["rail"])
        elif o.get("id") == "loss.copper" and o.get("values"):
            bn = {k: float(v) for k, v in (sc.get("by_net") or {}).items() if v}
            tot = sum(bn.values())
            f = _med(o) / tot if tot > 0 else 0.0
            for k, v in bn.items():
                by_net[k] = by_net.get(k, 0.0) + v * f
            priced |= set(sc.get("nets") or [])
    rails |= {q.get("rail") for q in questions if q.get("rail")}
    rails |= set(ev.get("dc_open_rails") or {})
    returns = priced - rails
    checks = []
    drops, heat, tj = [], None, []
    for o in obs:
        if o.get("id") not in LIMITED or not o.get("u"):
            continue
        kind, req = LIMITED[o["id"]]
        sc, ref = o.get("scope") or {}, o.get("reference") or {}
        us = [float(u) for u in o["u"]]
        r = requirements.get(req) or {} if req else {}
        lim_src = r.get("source") or ("class rating" if req is None else "prior")
        lim_basis = ref.get("basis") or req or "limit"
        if kind == "drop":
            subject, qs = f"{sc.get('rail')}->{sc.get('load')}", _related(questions, sc.get("rail"), sc.get("load"))
            drops.append(dict(rail=sc.get("rail"), load=sc.get("load"), V=_med(o), V_typ=_typ(o.get("values")),
                              limit_V=ref.get("value"), u=us[0], u_worst=max(us)))
        elif kind == "track_heat":
            nets = sc.get("nets") or []
            subject, qs = f"{'/'.join(nets)}@{sc.get('layer')}", _related(questions, *nets)
            heat = dict(nets=nets, layer=sc.get("layer"), width_mm=sc.get("width_mm"), K=_med(o),
                        K_typ=_typ(o.get("values")), limit_K=ref.get("value"), u=us[0], u_worst=max(us))
        elif kind == "copper_loss":
            subject = "copper"
            qs = [q for q in questions if q.get("kind") == "assumed_load" or q.get("name") == "I_A"]
        else:
            part = sc.get("part")
            subject, qs = part, _related(questions, part, "heat")
            tj.append(dict(part=part, C=_med(o), C_typ=_typ(o.get("values")), limit_C=ref.get("value"), u=us[0],
                           u_worst=max(us)))
        bad = o.get("invalid") or o.get("invalid_why") or o.get("implausible")
        a = _assumed(qs, lim_src, lim_basis)
        checks.append(dict(kind=kind, subject=subject, value=_typ(o.get("values")), limit=ref.get("value"),
                           unit=o.get("unit"), u=round(us[0], 6), u_worst=round(max(us), 6),
                           ok=None if bad else us[0] <= 1.0, limit_source=lim_src, assumed=a[:ASSUMED_SHOWN],
                           n_assumed=len(a), **({"invalid": str(bad)[:300]} if bad else {})))
    for rail, d in sorted((ev.get("dc_open_rails") or {}).items()):
        d = d if isinstance(d, dict) else {}
        checks.append(dict(kind="open", subject=rail, value=None, limit=None, unit=None, u=None, u_worst=None, ok=False,
                           limit_source="copper", assumed=[], n_assumed=0, loads=list(d.get("loads") or []),
                           note=str(d.get("note") or "")[:300]))
    not_computed = list((ev.get("total") or {}).get("not_computed") or [])
    dc_notes = [n for n in ev.get("notes") or [] if str(n).startswith("DC:")]
    dc = "not_computed" if "dc" in not_computed or (not drops and any("DC band is not computed" in str(n) for n in dc_notes)) \
        else "partial" if ev.get("dc_open_rails") else "ok"
    fails = [c for c in checks if c["ok"] is False]
    # an open rail fails once for each load it cuts: counted once, leaving a rail out would hide its loads' failed drops
    count = lambda cs: sum(max(1, len(c["loads"])) if c["kind"] == "open" else 1 for c in cs)
    by_kind = {}
    for c in fails:
        by_kind[c["kind"]] = by_kind.get(c["kind"], 0) + 1
    dV = [d["V"] for d in drops if d["V"] is not None]
    return dict(
        rail_W=sum(v for k, v in by_net.items() if k in rails), return_W=sum(v for k, v in by_net.items() if k in returns),
        copper_W=(loss.get("loss.copper") or {}).get("median_W"), copper_ac_W=(loss.get("loss.copper_ac") or {}).get("median_W"),
        loss_W={k: v["median_W"] for k, v in loss.items()},
        drop_sum_V=sum(dV) if dV else None, drop_max_V=max(dV) if dV else None,
        drop_max_u=max((d["u"] for d in drops), default=None),
        heat_track_K=(heat or {}).get("K"), heat_track_u=(heat or {}).get("u"),
        tj_max_C=max((t["C"] for t in tj if t["C"] is not None), default=None),
        tj_max_u=max((t["u"] for t in tj), default=None),
        n_checks=sum(1 for c in checks if c["ok"] is not None),
        limit_fail=count(fails), rail_fail=count(c for c in fails if c["kind"] in RAIL_CHECKS),
        open_loads=sum(len(c["loads"]) for c in fails if c["kind"] == "open"),
        junction_fail=by_kind.get("junction", 0), fail_by_kind=by_kind,
        limit_fail_assumed=sum(1 for c in fails if c["n_assumed"]),
        limit_fail_worst=sum(1 for c in checks if c["u_worst"] is not None and c["u_worst"] > 1.0),
        limit_unknown=sum(1 for c in checks if c["ok"] is None) + (1 if dc == "not_computed" else 0),
        dc_band=dc, dc_notes=dc_notes[:10], open_rails=sorted(ev.get("dc_open_rails") or {}),
        mW_eq=((status or {}).get("tiers") or {}).get("cost"),
        complete=(ev.get("total") or {}).get("complete"), not_computed=not_computed,
        rails=sorted(rails), returns=sorted(returns), by_net_W=dict(sorted(by_net.items())),
        drops=drops, heat_track=heat, junctions=tj, checks=checks,
        questions=len(questions), requirements=requirements, seconds=ev.get("seconds"), pitch=ev.get("pitch"),
        rules=ev.get("rules"), drc=ev.get("drc"))


def requirements(facts):
    """{name: {value, source}} of the limits the evaluator applies: the facts' `requirements` (source intent), else
    haslam.excite.dc's prior (source prior)."""
    from haslam.excite import dc as DC
    req = (facts or {}).get("requirements") or {}
    return {k: dict(value=float(req[k]), source="intent") if k in req else
            dict(value=float(getattr(DC, c)), source="prior", basis=f"haslam.excite.dc.{c}")
            for k, c in REQUIREMENT_PRIORS.items()}


# The evaluation must be a function of the board alone. haslam's settings from the environment are dropped (a
# HASLAM_CELL_MAX_CELLS, HASLAM_HOTLOOP_OWN_WINDOW or HASLAM_CELLS_INVERTING set in the job's environment would change
# the values), and the switching cells' window solves get no memory budget (HASLAM_CELL_WINDOW_GB=0): a limit set on
# this process would coarsen a window's pitch (haslam.excite.hotloop.window_budget), and one layout read at 0.0625 and
# 0.125 mm differs by up to 11 % in L_loop. Every window solves at CELL_PITCH; its memory is the layout's, which
# haslamres declares to the queue from the board's measured history. Kept: where things are and how many threads (no
# value depends on them).
EVAL_ENV = {"HASLAM_CELL_WINDOW_GB": "0"}
ENV_KEEP = ("HASLAM_DEADLINE", "HASLAM_HOME", "HASLAM_KICAD_WRAP", "HASLAM_KICAD_PYTHON", "HASLAM_KICAD_CLI",
            "HASLAM_TMPDIR", "HASLAM_PCBNEW_WORKER", "HASLAM_EM_THREADS", "HASLAM_EM_BLAS_THREADS", "HASLAM_WORKERS",
            "HASLAM_NO_NUMBA")


def eval_env(env=None):
    """The child's environment: `env` (default os.environ) without haslam's settings, with EVAL_ENV."""
    env = dict(os.environ if env is None else env)
    return {k: v for k, v in env.items() if not k.startswith("HASLAM_") or k in ENV_KEEP} | EVAL_ENV


def _run(cmd, log):
    """Run cmd (output to log) in eval_env(); (rc, wall s, CPU s, peak RSS GB) of the child alone (os.wait4)."""
    t0 = time.time()
    with open(log, "ab") as f:
        f.write(f"\n$ {' '.join(map(str, cmd))}\n".encode())
        f.flush()
        p = subprocess.Popen([str(x) for x in cmd], stdout=f, stderr=subprocess.STDOUT, env=eval_env())
        _, st, ru = os.wait4(p.pid, 0)
        p.returncode = os.waitstatus_to_exitcode(st)
    return p.returncode, time.time() - t0, ru.ru_utime + ru.ru_stime, ru.ru_maxrss / (1 << 20)


def measure(name, path, raw, log, facts_file=None, intent_file=None, project=None, drc=None):
    ev_p, st_p = Path(raw) / f"{name}.eval.json", Path(raw) / f"{name}.status.json"
    cmd = [sys.executable, "-m", "haslam.excite.evaluate", path, "-o", ev_p]
    cmd += ["--intent", facts_file] if facts_file else []
    cmd += ["--project", project] if project else []
    cmd += ["--drc", drc] if drc else ["--no-drc"]
    rc, wall, cpu, peak = _run(cmd, log)
    usage = dict(wall_s=round(wall, 1), cpu_s=round(cpu, 1), peak_rss_gb=round(peak, 3))
    if rc or not ev_p.exists():
        return dict(error=f"haslam.excite.evaluate exit {rc}", **usage)
    with open(ev_p) as f:
        ev = json.load(f)
    sc = [sys.executable, "-m", "haslam.intent", "status", ev_p, "-o", st_p, "--no-advice"]
    sc += ["--intent", intent_file] if intent_file else []
    src, _, _, _ = _run(sc, log)
    st = json.loads(st_p.read_text()) if st_p.exists() else None
    return dict(ev=ev, status=st, status_error=None if st else f"haslam.intent status exit {src}", **usage)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", action="append", default=[], metavar="NAME=PATH")
    ap.add_argument("--drc", action="append", default=[], metavar="NAME=DRC.json",
                    help="the scorer's DRC report of a board (a cell with an unconnected loop member is open)")
    ap.add_argument("--raw", required=True, help="folder for each board's raw evaluation NAME.eval.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--project", help="folder with the board's board.kicad_pro / .kicad_dru (its design rules)")
    ap.add_argument("--intent", help="the board's haslam.intent/1 file (its operating facts and terms)")
    ap.add_argument("--pintypes", help="pintypes.json for this board (pin names and types from its schematic)")
    a = ap.parse_args()
    os.makedirs(a.raw, exist_ok=True)
    log = Path(a.raw) / "rails.log"
    t0 = time.time()
    rec = dict(boards={}, env=EVAL_ENV)
    try:
        from haslam.board.pinfacts import from_pintypes
        from haslam.intent import facts as F
        doc = F.load_doc(a.intent) if a.intent else None
        facts = dict(F.facts_of(doc))
        rec["intent"] = dict(file=a.intent, sha256=hashlib.sha256(Path(a.intent).read_bytes()).hexdigest()) if a.intent else None
        if a.pintypes and os.path.exists(a.pintypes) and not facts.get("pins"):
            pt = json.loads(Path(a.pintypes).read_text())
            facts["pins"] = from_pintypes(pt)
            rec["pintypes"] = dict(file=a.pintypes, sha256=hashlib.sha256(json.dumps(pt, sort_keys=True).encode()).hexdigest(),
                                   commit=pt.get("commit"), refs=len(facts["pins"]))
        rec["requirements"] = requirements(facts)
        facts_file = None
        if facts:
            fd, facts_file = tempfile.mkstemp(prefix="facts-", suffix=".json", dir=a.raw)
            with os.fdopen(fd, "w") as f:
                json.dump(facts, f)
    except Exception as e:  # noqa: BLE001
        rec.update(error=f"{type(e).__name__}: {e}"[:500], traceback=traceback.format_exc()[-3000:])
        facts_file = None
    drcs = dict(s.partition("=")[::2] for s in a.drc)
    for spec in a.board if "error" not in rec else ():
        name, _, path = spec.partition("=")
        try:
            m = measure(name, path, a.raw, log, facts_file, a.intent, a.project, drcs.get(name))
            if m.get("error"):
                rec["boards"][name] = m
                continue
            s = summarize(m["ev"], m["status"], rec["requirements"])
            s.update(wall_s=m["wall_s"], cpu_s=m["cpu_s"], peak_rss_gb=m["peak_rss_gb"], status_error=m["status_error"],
                     drc_given=bool(drcs.get(name)))
            rec["boards"][name] = s
        except Exception as e:  # noqa: BLE001
            rec["boards"][name] = dict(error=f"{type(e).__name__}: {e}"[:500], traceback=traceback.format_exc()[-3000:])
    rec["wall_s"] = round(time.time() - t0, 2)
    with open(a.out, "w") as f:
        json.dump(rec, f, indent=1, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
