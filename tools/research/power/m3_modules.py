# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage modules for the M3 pipeline (haslam.stage.integrate) from a stage search's output (search.py).

    m3_modules.py SEARCH_DIR OUT_DIR [--facts FACTS_DIR] [--netlist PATTERN] [--boards ID ...] [--menu all|three]

Per <board>.<cell>.pareto.json in SEARCH_DIR the cell's menu: every member of the search's own Pareto set whose
judged board (<board>.<cell>.t<trial>.kicad_pcb) is there (--menu three: only haslam.stage.integrate.menu_members'
lowest-watts, knee and lowest-resources members). Each is exported with haslam.stage.macro.export (hot-loop copper
held, soft spreading zone apart) to OUT_DIR/<board>/<cell>.t<trial>.module.json (the cell's older modules there are
removed), with:
- menu: role ("watts" | "knee" | "resources" | None), the member's judged watts and resources (mm^2 of routing
  displaced in the search's context), and port_class: its rect_dir/ind_dir/out_dir/cin_split/ind_flip knobs (where
  the rectifier, the inductor and the output capacitors sit about the controller: which sides the input enters and
  the output leaves);
- judged (from the search's trials.jsonl): the judged terms, stage_W (the terms without the judged board's own
  copper loss: the feed loss is an objective of the pose), limit_u per limit (CVaR20 over the corners where the
  record has the per-corner limit_us, else its stored worst corner); integrate.variant_vector carries each as an
  objective of its own: no member is filtered out by a limit;
- facts: the operating facts the stage was judged with (FACTS_DIR's and the search's own), for the pipeline's judge;
- exchange.lambda_W_per_mm2: integrate.exchange_rate on the search's own Pareto set around the lowest-watts member,
  the same on every variant of the cell (None without a resources objective or a leaner member);
- feeds {"REF.NUM": A}: the evaluator's DC plan of the board (haslam.physics.feeds.pad_currents: every pad's own
  current, positive into the copper) under the search's facts (FACTS_DIR/<board>.facts.json);
- currents {vin, vout, gnd} (A) from the ledger at the same facts (reported; the pipeline reads feeds);
- source.trial, objectives, values, and the trial's knobs (haslam.stage.integrate.legalize synthesizes the copper
  again from them when the stage, moved, is not legal on the placed board).
A context-free search's file (its "front": per member the full objective vector, no gates; boards named by each
member's "board") is read from that front; an older file holds the search's feasible members only.
Modules are hardware-specific data: they stay local (never committed).
"""
import argparse
import json
import sys
from pathlib import Path


def currents(board_path, cell, facts):
    from haslam.stage.ledger import stage_facts
    d = stage_facts(str(board_path), cell, {"intent": facts} if facts else None)
    v = {k: (x.get("value") if isinstance(x, dict) else x) for k, x in d.items()}
    try:
        io, vi, vo, eta = float(v["I_out_A"]), float(v["V_in_V"]), float(v["V_out_V"]), float(v.get("eta") or 1.0)
    except (KeyError, TypeError, ValueError):
        return None
    return dict(vin=vo * io / (vi * eta), vout=io, gnd=io)


def _merge(a, b):
    """b over a, dicts merged key by key."""
    out = dict(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("search_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--facts", action="append", default=None,
                    help="folder of <board>.facts.json; repeat to merge several (e.g. the stated loads on the board's "
                         "connectors and the cell's operating point)")
    ap.add_argument("--boards", nargs="*", default=None)
    ap.add_argument("--netlist", default=None,
                    help="path pattern with {board} (globbed) of a board file with the whole netlist, for the per-pad "
                         "currents (feeds) when the judged boards hold the stage alone: only its parts, nets and the "
                         "facts are read, never its layout")
    ap.add_argument("--menu", default="all", choices=("all", "three"),
                    help="all: every Pareto member (the menu then spans the port-direction classes the search "
                         "found); three: the lowest-watts, knee and lowest-resources members only")
    ap.add_argument("--objectives", default=None,
                    help="comma list: the study's objective order, for Pareto files written before search.py stored it")
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.physics.feeds import pad_currents
    from haslam.stage.integrate import exchange_rate, menu_members
    from haslam.stage.macro import export
    out = Path(a.out_dir)
    rows = []
    for pj in sorted(Path(a.search_dir).glob("*.pareto.json")):
        d = json.loads(pj.read_text())
        board, cell = d["board"], d["cell"]
        if a.boards and board not in a.boards:
            continue
        tag = pj.name[len(board) + 1:-len(".pareto.json")]
        par = [p for p in d.get("pareto") or [] if p.get("values")]
        objs = (d.get("objectives") or list((par[0].get("objectives") or {}).keys() if par else [])
                or (a.objectives.split(",") if a.objectives else []))
        if not par or "watts" not in objs:
            rows.append(dict(board=board, cell=cell, module=None, why="no Pareto member with watts"))
            continue
        iw = objs.index("watts")
        roles = {m_["trial"]: r for r, m_ in menu_members(par, objs)}
        lam = exchange_rate(par, objs, min(par, key=lambda p_: p_["values"][iw])["trial"])
        facts = None
        for fd in a.facts or []:                # several folders: merged in order (a later one's entries over an earlier's)
            fp_ = Path(fd) / f"{board}.facts.json"
            if fp_.exists():
                facts = _merge(facts or {}, json.loads(fp_.read_text()))
        trials = {}
        tj = pj.parent / f"{board}.{tag}.trials.jsonl"
        if tj.exists():
            for line in tj.read_text().splitlines():
                try:
                    r_ = json.loads(line)
                    trials[r_.get("trial")] = r_
                except ValueError:
                    pass
        members = par if a.menu == "all" else [m_ for m_ in par if m_["trial"] in roles]
        fvec = {}                               # a context-free search's own front: {trial: vector}
        if (d.get("front") or {}).get("members"):
            fvec = {str(x["name"]).lstrip("t"): x["vector"] for x in d["front"]["members"]}
            if a.menu == "all":
                members = [m_ for m_ in par if str(m_["trial"]) in fvec]
        (out / board).mkdir(parents=True, exist_ok=True)
        for old in (out / board).glob(f"{tag}*.module.json"):
            old.unlink()                        # a rebuilt menu leaves no stale variant behind
        for mem in members:
            role = roles.get(mem["trial"])
            bp = pj.parent / f"{board}.{tag}.t{mem['trial']}.kicad_pcb"
            if not bp.exists() and mem.get("board") and Path(mem["board"]).exists():
                bp = Path(mem["board"])
            if not bp.exists():
                rows.append(dict(board=board, cell=cell, role=role, module=None, why=f"{bp.name} missing"))
                continue
            b = load(str(bp))
            st = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell), None)
            # a stage searched with --escapes (the trial record's own knobs say so; the Pareto member lists the
            # sampled knobs only) holds its bootstrap capacitor as a slot (haslam.stage.cells "bootstrap"), and its
            # escape setting goes with the module's knobs: the pipeline synthesizes the stage again from them
            esc = ((trials.get(mem["trial"]) or {}).get("knobs") or {}).get("_escapes")
            tr0 = trials.get(mem["trial"]) or trials.get(str(mem["trial"])) or {}
            # the module's ways in: its stage nets' edges and its signal lanes (macro.module_ports)
            m = export(str(bp), st, bootstrap=bool(esc), synth=tr0.get("synth") if esc else None,
                       currents=currents(bp, cell, facts) if esc else None,
                       driven=(tr0.get("knobs") or {}).get("_driven", False))
            m["source"].update(trial=mem["trial"], search=str(pj))
            res = mem["values"][objs.index("resources")] if "resources" in objs else None
            kn = dict(mem.get("knobs") or {}, **({"_escapes": esc} if esc else {}))
            pc = (mem.get("ports") or {}).get("port_class") or "/".join(
                str(kn.get(k)) for k in ("rect_dir", "ind_dir", "out_dir", "cin_split", "ind_flip") if k in kn)
            m.update(objectives=objs, values=mem["values"], knobs=kn,
                     menu=dict(role=role, watts=mem["values"][iw], resources_mm2=res, members=len(members),
                               port_class=pc or None),
                     exchange=dict(lambda_W_per_mm2=lam,
                                   rule="smallest dW/dR from the lowest-watts Pareto member to one using less "
                                        "routing room"))
            cur = m["currents"] = currents(bp, cell, facts)
            tr = trials.get(mem["trial"]) or trials.get(str(mem["trial"])) or {}
            terms = tr.get("terms") or {}
            if terms:
                from haslam.excite.harm import robust
                sp_ = tr.get("split_W") or {}
                lim, basis = dict(tr.get("limit_u") or {}), "the search's stored worst-corner u"
                if tr.get("limit_us"):          # per-corner u of each observation: CVaR20 of the corner-wise worst
                    for name, obs in tr["limit_us"].items():
                        if obs and obs[0]:
                            lim[name] = robust([max(o[c] for o in obs) for c in range(len(obs[0]))])[0]
                    basis = "CVaR20 over the corner samples of each limit's worst observation"
                m["judged"] = dict(
                    cost_W=tr.get("cost_W"), terms=terms, limit_u=lim, limit_basis=basis,
                    stage_W=sp_.get("stage_W") if sp_.get("stage_W") is not None else
                    sum(v for k, v in terms.items() if k != "loss.copper" and v is not None),
                    context_copper_W=terms.get("loss.copper"),
                    basis="stage_W: the judged terms without the judged board's copper loss (the search's split_W "
                          "where it has one)")
            vec = fvec.get(str(mem["trial"]))
            if vec:
                # a stage judged alone: its own stage watts and its limits, each apart. No thermal judgement there
                # (its own copper is its only heat sink).
                m["judged"] = dict(
                    stage_W=vec.get("W.stage"), limit_u={k[2:]: v for k, v in vec.items() if k.startswith("u.")},
                    limit_basis=((d.get("front") or {}).get("basis") or {}).get("u"), vector=vec,
                    shape=(mem.get("ports") or {}).get("shape"),
                    basis="the context-free search's front vector (stage alone): W.stage and each limit's u; no "
                          "thermal terms")
            m["facts"] = _merge(facts or {}, {k_: v_ for k_, v_ in (d.get("facts") or {}).items() if isinstance(v_, dict)})
            try:
                nb = b
                if a.netlist:                   # the board whose netlist carries the loads (a stage judged alone has none)
                    import glob as _glob
                    hits = sorted(_glob.glob(a.netlist.format(board=board)))
                    if not hits:
                        raise FileNotFoundError(f"--netlist: no file matches {a.netlist.format(board=board)}")
                    nb = load(hits[-1])
                m["feeds"] = {k: round(v, 6) for k, v in pad_currents(nb, facts).items()}
            except Exception as e:  # noqa: BLE001 - no DC plan: the module states no currents (reported)
                m["feeds"], m["feeds_error"] = {}, f"{type(e).__name__}: {e}"
            f = out / board / f"{tag}.t{mem['trial']}.module.json"
            f.write_text(json.dumps(m, indent=1))
            rows.append(dict(board=board, cell=cell, role=role, module=str(f), trial=mem["trial"], port_class=pc,
                             watts=mem["values"][iw], stage_W=(m.get("judged") or {}).get("stage_W"),
                             limit_u=(m.get("judged") or {}).get("limit_u"), resources_mm2=res, lam=lam,
                             feeds=len(m["feeds"]), feeds_error=m.get("feeds_error")))
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
