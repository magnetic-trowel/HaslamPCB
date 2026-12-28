# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent post-freeze audit of single-converter R9 evidence.

Read only the explicitly supplied verification indices and review portfolios.
No imports from the ranker, verifier or optimizer. Keep the prescribed terminal
solutions distinct from the automatically recognized circuit and cell window.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from math import cos, exp, fsum, isclose, isfinite, log, pi, sin, sqrt
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                             allow_nan=False).encode()).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def bounds(xs):
    require(xs and all(isfinite(x) for x in xs), "absent or nonfinite samples")
    return [min(xs), median(xs), max(xs)]


def pulse(c, harmonics, count):
    """Real squared Fourier coefficients of a trapezoid with separated edge centers."""
    f, a = c["frequency_Hz"], c["current_A"]
    hz, ohm = zip(*harmonics)
    require(len(hz) == 3 and min(ohm) > 0 and 0 < hz[0] < hz[1] < hz[2],
            "expected three increasing positive response samples")
    power = []
    for n in range(1, count + 1):
        h = n*f
        edge = [pi*h*c[label] for label in ("rise_s","fall_s")]
        r, s = [sin(v)/v for v in edge]
        weight = (a/(n*pi))**2 * ((r-s)**2/2 + r*s*(1-cos(2*pi*n*c["duty"])))
        if h >= hz[-1]:
            z = ohm[-1]*sqrt(h/hz[-1])
        elif h <= hz[0]:
            z = ohm[0]
        else:
            i = 0 if h <= hz[1] else 1
            p = log(h/hz[i])/log(hz[i+1]/hz[i])
            z = ohm[i]*exp(p*log(ohm[i+1]/ohm[i]))
        power.append(z*weight)
    return fsum(power), fsum(x for i,x in enumerate(power,1) if i*f > hz[-1])


def cold(a, axes, trace):
    n, loads, fv = a["native"], a["config"]["loads"], a["finite_volume"]
    require(fv["board_sha256"] == n["refilled_sha256"], "wrong refill")
    require(n["distinct_mesh"] and all(n["distinct_mesh"].values()), "repeated triangle mesh")
    require(set(fv["nets"]) == set(loads), "different FV probe set")
    totals = defaultdict(list)
    support = None
    for net, expected in loads.items():
        alt = fv["nets"][net]
        require(alt["complete"] and alt["injection_A"] == expected, "different FV probe")
        here = set()
        for row in alt["samples"]:
            key = row["pitch_mm"],tuple(row["phase"])
            here.add(key)
            totals[key].append(row["loss_W"])
            trace["FV_balance_relative"].extend([row["energy_relative"],row["kcl_relative"]])
        require(len(here) == len(alt["samples"]) == 2*len(a["key"]["fv_mm"])
                and (support is None or support == here), "inconsistent FV support")
        support = here
    for sample in n["dc"].values():
        require({net:r["injection_A"] for net,r in sample["nets"].items()} == loads,
                "different triangle probes")
        total = fsum(r["loss_W"] for r in sample["nets"].values())
        require(isclose(total,sample["sum_probe_loss_W"]), "DC sum mismatch")
        axes["triangle_W"].append(total)
        for net,r in sample["nets"].items():
            trace["dc_W/"+net].append(r["loss_W"])
            trace["via_W/"+net].append(r["via_loss_W"])
            trace["drop_V/"+net].append(r["drop_V"])
    axes["fv_W"].extend(fsum(row) for row in totals.values())
    if "drill_wall" in a:
        wall = a["drill_wall"]
        require(wall["board_sha256"] == n["refilled_sha256"] and set(wall["nets"]) == set(loads),
                "different drill-wall substrate or net set")
        sums = defaultdict(list)
        for net,data in wall["nets"].items():
            require(data["injection_A"] == loads[net] and data.get("complete",True),
                    "different drill-wall excitation")
            samples = data["samples"]
            same = {(q["pitch_mm"],tuple(q["phase"])) for q in samples}
            require(same == support and len(same) == len(samples), "drill-wall sampling changed")
            for q in samples:
                sums[q["pitch_mm"],tuple(q["phase"])].append(q["loss_W"])
                trace["wall_W/"+net].append(q["loss_W"])
        axes["wall_W"].extend(fsum(xs) for xs in sums.values())
    return sorted(support)


def source_row(a, sw, name, pitch, c, axes, trace, model):
    static = a["static"][pitch]
    require(not any(static["topology"][k] for k in ("joins","unresolved","not_bridged")),
            "unresolved layer topology")
    fixed = static["fixed_terminals"]
    prefix = name+"/"
    if name == "nominal":
        axes["prescribed_dc_W"].append(fixed["dc"]["watts"])
        for net,watts in fixed["dc"]["by_net_W"].items():
            trace["prescribed_W/"+net].append(watts)
    unit = fixed["drives"][sw]
    expected = {p:v for _,x,y in a["config"]["drives"][sw] for p,v in ((x,1),(y,-1))}
    require(unit["injection_A"] == expected, "different contact drive")
    spectra = [(x["Hz"],x["watts"]) for x in unit["harmonics"]]
    trace["prescribed_balance_relative"].extend(x["energy_relative"] for x in
                                               [fixed["dc"],*unit["harmonics"]])
    trace[prefix+"prescribed_L_nH"].append(unit["harmonics"][0]["L_H"]*1e9)
    charge = []
    for method in ("full","partial"):
        col = static["nets"][sw][method]
        require(col["residual"] <= col["tolerance"] and col["world_F"] >= 0,
                "invalid Maxwell solution")
        require(col["self_F"] > 0, "invalid capacitance")
        charge.append(col["self_F"]*c["swing_V"]**2*c["frequency_Hz"])
        trace[prefix+"offdiag_positive_F"].append(col["positive_offdiag_F"])
        obs = a["config"].get("observations")
        if obs and (obs["followers"] or obs["victims"]):
            cols = static["response"][method]["columns"]
            scenarios = {"fixed":[sw]}
            if obs["followers"]:
                scenarios["tracking"] = [sw,*obs["followers"]]
            for mode,active in scenarios.items():
                for n in active:
                    require(cols[n]["residual"] <= cols[n]["tolerance"], "unresolved response")
                if mode == "tracking":
                    # dV^T C dV over simultaneously moving conductors.
                    eff = fsum(cols[n]["column_F"][m] for m in active for n in active)
                    require(eff>=0,"nonphysical group capacitance")
                    axes[prefix+"tracking_cycle_W"].append(eff*c["swing_V"]**2*c["frequency_Hz"])
                for victim in obs["victims"]:
                    coupling = fsum(cols[n]["column_F"][victim] for n in active)
                    displacement = abs(coupling*c["swing_V"])/min(c["rise_s"],c["fall_s"])
                    axes[prefix+"clamped_A/"+mode+"/"+victim].append(displacement)
    axes[prefix+"hard_cycle_W"].extend(charge)

    key = a["conditions"][name]
    sub = a["full"][key]
    ev = sub["samples"][pitch]
    src = "cell:"+a["recognition"][sw]["id"]
    cell, = [r for r in ev["cells"] if r["source"] == src]
    idx = a["case_indices"][name]
    q = ev["corners"][src][idx]
    require(all(isclose(q[k],v) for k,v in {
        "f_sw_Hz":c["frequency_Hz"],"V_V":c["swing_V"],"I_A":c["current_A"],
        "t_i_s":min(c["rise_s"],c["fall_s"])}.items()), "different cell excitation")
    win = cell["window"]
    require(cell["state"] == "ok" and win["refined"] and win["skin"] and
            not win["dropped_injection"], "unresolved cell window")
    model.append([name, pitch, q, sub["current"], sub["facts"]])
    trace[prefix+"cell_duty_error"].append(q["D"]-c["duty"])
    axes[prefix+"cell_L_nH"].append(cell["L_loop_nH"])
    hs = [(h["f_MHz"]*1e6,h["R_mohm"]*1e-3) for h in cell["R_harmonics"]]
    for response, which in ((hs,"cell"),(spectra,"prescribed")):
        if which == "prescribed" and not isclose(c["frequency_Hz"],spectra[0][0]):
            continue  # The independent terminal response was sampled at the nominal frequency only.
        for count in (199,799):
            w, tail = pulse(c,response,count)
            axes[prefix+which+"_pulse_W"].append(w)
            trace[prefix+which+"_extrapolated_fraction"].append(tail/w)
            if which == "prescribed" and name == "nominal":
                if count == 199:
                    require(isclose(w,unit["nominal_pulse_W"]), "pulse convention changed")
                    trace["terminal_pulse_199_W"].append(w)
                # A diagnostic at the declared probes. Do not add hot DC, legacy AC or LI²f.
                trace["prescribed_layout_W"].extend(fixed["dc"]["watts"]+w+cap for cap in charge)
    declared = []
    for o in ev["observations"]:
        if o["scope"].get("source") != src or o["id"] not in ("loss.loop_ac", "pickup.peak"):
            continue
        require(not any(o.get(k) for k in ("open","invalid","implausible","invalid_why")),
                "invalid field observation")
        if o["id"] == "loss.loop_ac":
            trace[prefix+"backend_loop_W"].append(o["values"][idx])
        else:
            axis = prefix+"pickup_V/"+o["scope"]["observer"]
            v, u = abs(o["values"][idx]), abs(o["u"][idx])
            axes[axis].append(v)
            trace[axis+"_sensitivity"].extend([max(v-u,0.),v+u])
            if "transfer" in o:
                tr = o["transfer"]
                fund,edge = tr["fund"],tr["edge"]
                require(isclose(fund["f_Hz"],c["frequency_Hz"]) and edge["f_Hz"]>0,
                        "different pickup excitation")
                gain = abs(complex(*fund["z"]))
                coupling = abs(edge["z"][1])/(2*pi*edge["f_Hz"])
                weight = 2*abs(sin(pi*c["duty"]))/pi
                exposed = c["current_A"]*(gain*weight+coupling/min(c["rise_s"],c["fall_s"]))
                axes[axis.replace("pickup_V/","declared_pickup_V/")].append(exposed)
                declared.append(exposed)
    if declared:
        trace[prefix+"declared_max_V"].append(max(declared))


def summarize(a, nominal_only=False):
    require(a["status"] == "done", "unsealed evidence")
    n, config, key = a["native"], a["config"], a["key"]
    result = dict(pcb_sha256=n["input_sha256"], admissible=False, issues=[],
                  native={k:n[k] for k in ("clean","strict","original","opens","errors",
                                           "excluded_errors","geometry","contract_issues")})
    if a.get("skipped"):
        result["issues"].append(a["skipped"])
        return result
    axes, trace, model = defaultdict(list), defaultdict(list), []
    try:
        sw, = config["drives"]
        require(a["recognition"][sw]["class"] == config["op"]["topology"], "wrong topology")
        support = cold(a,axes,trace)
        grids = [str(x) for x in key["field_mm"]]
        require(len({a["static"][h]["mesh_sha256"] for h in grids}) == len(grids) >= 2,
                "repeated or single field grid")
        available = set(a["conditions"])
        require("nominal" in available and available <= set(config["points"]), "unavailable nominal")
        measured = {"nominal"} if nominal_only else available
        comparison = dict(scope="nominal" if nominal_only else key.get("scope"),
                          measured=sorted(measured),missing=sorted(set(config["points"])-measured))
        result["coverage"] = dict(comparison,receipt_scope=key.get("scope"),
                                   outside_comparison=sorted(available-measured))
        for corner in sorted(measured):
            for h in grids:
                source_row(a,sw,corner,h,config["points"][corner][sw],axes,trace,model)
        result.update(
            axes={k:bounds(xs) for k,xs in axes.items()},
            diagnostics={k:bounds(xs) for k,xs in trace.items()},
            operating=dict(exact_nominal_ports=a["full"][a["conditions"]["nominal"]]["current"]["matches"],
                           exact_duties=all(isclose(q["D"],config["points"][name][sw]["duty"])
                                            for name,_,q,_,_ in model),
                           model_inputs=a["model_inputs"]),
            contract=digest([key["fixture"],key["backend"],key["files"],config, n["stackup"],
                             a["recognition"],a["model_inputs"],sorted(n["dc"]),support,model,comparison]),
            admissible=bool(n["clean"] and n["strict"] and not n["original"]["errors"]
                            and not n["original"]["opens"] and n["geometry"]["feasible_2d"]
                            and n["geometry"]["same"] and not n["contract_issues"]))
    except (KeyError,IndexError,ValueError,TypeError,ArithmeticError) as exc:
        result["issues"].append(type(exc).__name__+" "+str(exc))
    return result


def direction(x,y):
    if x[2] < y[0]:
        return "lower"
    if y[2] < x[0]:
        return "higher"
    if x[0] == y[0] == x[2] == y[2]:
        return "equal"
    return "overlap"


def same_layout(a,b):
    shape = a.get("physical_digest")
    return a["pcb_sha256"] == b["pcb_sha256"] or bool(shape and shape==b.get("physical_digest"))


def compare(a,b):
    if (not a.get("contract") or a["contract"] != b.get("contract")
            or set(a["axes"]) != set(b["axes"])):
        return dict(eligible=False, unavailable="different or incomplete support")
    x,y = a["axes"],b["axes"]
    same = same_layout(a,b)
    signs = {k:"equal" if same else direction(x[k],y[k]) for k in x}
    point = {k:"equal" if same else direction([x[k][1]]*3,[y[k][1]]*3) for k in x}
    other = {k:direction(a["diagnostics"][k],b["diagnostics"][k])
             for k in a["diagnostics"].keys() & b["diagnostics"].keys()
             if k.endswith("_sensitivity") or k in ("prescribed_layout_W","nominal/backend_loop_W")}
    sensitivity = {k:s if same else other.get(k+"_sensitivity",s) for k,s in signs.items()}

    def relation(series):
        s = set(series.values())
        if s <= {"equal"}:
            return "tie"
        if s <= {"equal","lower"}:
            return "dominates"
        if s <= {"equal","higher"}:
            return "dominated"
        if {"higher","lower"} <= s:
            return "tradeoff"
        return "unresolved"
    return dict(eligible=bool(a["admissible"] and b["admissible"]), direction=signs,
                diagnostic_direction=other, robust=relation(signs), median=relation(point),
                with_pickup_sensitivity=relation(sensitivity))


def collect(paths, cache, allow, nominal_only=False):
    records, runs = {}, {}
    for path in paths:
        index = read(path)
        selected = [r for r in index["candidates"] if f'{r["board"]}-{r["seed"]}' in allow]
        for code in {r["code"] for r in selected} & set(index["records"]):
            receipt = index["records"][code]
            require(digest(receipt["key"]) == code, "changed key")
            if code in records:
                require(records[code] == receipt["evidence_sha256"], "evidence mismatch")
            records[code] = receipt["evidence_sha256"]
        for r in selected:
            key = (r["board"],r["seed"],r["arm"])
            require(key not in runs or runs[key] == r, "ambiguous arm "+str(key))
            runs[key] = r
    require({f"{board}-{seed}" for board,seed,_ in runs} == set(allow), "missing requested layouts")
    boards = {}
    for r in runs.values():
        k = r["code"]
        if k not in records:
            continue
        if k not in boards:
            data = (cache/k/"evidence.json").read_bytes()
            require(sha256(data).hexdigest() == records[k], "changed evidence")
            a = json.loads(data)
            require(a["key"]["board"] == r["board"], "wrong board")
            boards[k] = summarize(a,nominal_only)
        require(r["pcb_sha256"] == boards[k]["pcb_sha256"], "wrong layout")
    return runs,boards


def front(group, boards):
    eligible = {name:boards[c] for name,c in group.items()
                if c in boards and boards[c]["admissible"]}
    if not eligible:
        return dict(unavailable="no admissible layouts")
    dominated = {k:set() for k in ("median","robust","with_pickup_sensitivity")}
    for a,b in combinations(eligible,2):
        cmp = compare(eligible[a],eligible[b])
        if not cmp["eligible"]:
            return dict(unavailable="unmatched support")
        for criterion,drop in dominated.items():
            if cmp[criterion] in ("dominated","dominates"):
                drop.add(a if cmp[criterion] == "dominated" else b)
    return {k:sorted(set(eligible)-drop) for k,drop in dominated.items()}


def screen_range(samples, key):
    """Recover independent mesh ranges, avoiding cancellation across nets or physics."""
    actual = bounds(samples[key])
    terms = []
    if key=="probe_W":
        terms = [v for k,v in samples.items() if k.startswith("loss_W/")]
    if key=="layout_W":
        pulse = [k for k in samples if k.startswith("pulse_W/")]
        if len(pulse)==1:
            node = pulse[0].split("/",1)[1]
            parts = ["probe_W",pulse[0],"charge_W/"+node]
            if all(k in samples for k in parts):
                terms = [screen_range(samples,k) for k in parts]
    if terms:
        return [fsum(min(v) for v in terms), actual[1], fsum(max(v) for v in terms)]
    return actual


def portfolio(path, group, boards):
    """Join by saved-board digest only. Unverified alternatives stay unresolved."""
    review = read(path)
    ids = {boards[k]["pcb_sha256"]:k for k in group.values() if k in boards}
    rec = review["records"]
    verified = {name:ids[row["board_sha256"]] for name,row in rec.items() if row["board_sha256"] in ids}
    covered = set(verified)
    short = sorted(set(rec)-covered)
    shortlist = set(review["frontier"])
    alternate = front(verified,boards)
    out = dict(review_front=sorted(shortlist), recommendation=review["recommended"],
               verified=sorted(covered), unverified=short, verified_front=alternate,
               coverage_complete=not short and not any(boards[k]["issues"] for k in verified.values()),
               lost={k:sorted(set(values)-shortlist) for k,values in alternate.items() if k!="unavailable"},
               direction_checks=[])
    for left,right in combinations(verified,2):
        cmp = compare(boards[verified[left]],boards[verified[right]])
        if not cmp["eligible"] or verified[left]==verified[right]:
            continue
        for axis, sign in cmp["direction"].items():
            label = axis.split("/")[-1]
            proxy = {"triangle_W":"probe_W","fv_W":"probe_W","prescribed_dc_W":"probe_W","wall_W":"probe_W"}.get(label)
            if axis.startswith("nominal/"):
                suffix = {"cell_pulse_W":"pulse_W/", "prescribed_pulse_W":"pulse_W/",
                          "hard_cycle_W":"charge_W/","tracking_cycle_W":"tracking_pF/"}.get(label)
                if suffix:
                    keys = [k for k in rec[left]["samples"] if k.startswith(suffix)]
                    proxy = keys[0] if len(keys)==1 else None
            if axis.startswith("nominal/clamped_A/"):
                _,_,mode,victim = axis.split("/",3)
                label = "coupled_pF" if mode=="fixed" else "coupled_tracking_pF"
                suffix = "/"+victim.replace("~","~0").replace("/","~1")
                keys = [k for k in rec[left]["samples"] if k.startswith(label+"/") and k.endswith(suffix)]
                proxy = keys[0] if len(keys)==1 else None
            if not proxy or any(not rec[x]["samples"].get(proxy) for x in (left,right)):
                continue
            estimates = [screen_range(rec[x]["samples"],proxy) for x in (left,right)]
            out["direction_checks"].append(dict(left=left,right=right,axis=axis,
                screen=direction(*estimates), independent=sign))
    return out


def report(indices,cache,allow,portfolio_root=None,nominal_only=False,profiles=()):
    runs,boards = collect(indices,cache,allow,nominal_only)
    groups = defaultdict(dict)
    for (board,seed,arm),r in runs.items():
        groups[f"{board}-{seed}"][arm] = r["code"]
    summaries = {}
    for key,group in sorted(groups.items()):
        data = summaries[key] = dict(arms=group, pending=sorted(k for k,c in group.items() if c not in boards),
                                     available_front=front(group,boards), pairs=[], portfolios={})
        for a,b in combinations(sorted(group,reverse=True),2):
            if group[a] in boards and group[b] in boards:
                data["pairs"].append(dict(left=a,right=b,**compare(boards[group[a]],boards[group[b]])))
        aliases = defaultdict(list)
        for name,code in group.items():
            if code in boards:
                aliases[boards[code]["pcb_sha256"]].append(name)
        data["identical_payloads"] = [sorted(names) for names in aliases.values() if len(names)>1]
        if portfolio_root is not None:
            for path in sorted(portfolio_root.glob(f"*/{key}/trials/comparison.json")):
                profile = path.parents[2].name
                if not profiles or profile in profiles:
                    data["portfolios"][profile] = portfolio(path,group,boards)
    return dict(schema="haslam.review.r9.independent/1", boards=boards,
                groups=summaries,candidates=list(runs.values()),nominal_only=nominal_only)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache",type=Path)
    parser.add_argument("indices",nargs="+",type=Path)
    parser.add_argument("--portfolio-root",type=Path)
    parser.add_argument("--profiles",nargs="+",default=[],help="Authorized reviewer profile folders")
    parser.add_argument("--nominal-only",action="store_true",help="Project every receipt onto nominal")
    parser.add_argument("--allow",nargs="+",required=True,help="Exact authorized BOARD-SEED pairs")
    parser.add_argument("--out",required=True,type=Path)
    args = parser.parse_args()
    result = report(args.indices,args.cache,args.allow,args.portfolio_root,args.nominal_only,args.profiles)
    args.out.write_text(json.dumps(result,allow_nan=False,sort_keys=True,indent=2)+"\n")
