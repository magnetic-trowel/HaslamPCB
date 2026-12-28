# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two via contact models on exact R8 native-host portfolios.

Use the full Haslam research environment. No KiCad, refill, routing or
production changes. New measurements go in a separate output directory.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import time

import annulus8 as audit


METRICS = ("loss_W", "drop_V")
TOTALS = ("probe_W", "max_drop_V")


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    with path.open("x") as out:
        json.dump(data, out, indent=1, allow_nan=False)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def totals(samples):
    """Combine nets at the same pitch and with the same contact model."""
    rows = {}
    for m, k, f in zip(METRICS, TOTALS, (math.fsum, max)):
        terms = [v for name,v in samples.items() if name.startswith(m+"/")]
        require(terms and all(len(v) == 2 for v in terms), "incomplete pitch pair")
        rows[k] = [f(v[i] for v in terms) for i in range(2)]
    return rows


def portfolio(path, meta):
    for filename, expected in meta["files"].items():
        require(digest(path/filename) == expected, "archive changed " + str(path/filename))
    p = read(path/"trials/portfolio.json")
    d = read(path/"trials/comparison.json")
    request = read(path/"request.json")
    records = d["records"]
    loads = p["loads"]
    require(p["pitch_mm"] == audit.PITCHES[0] and p["film"] is None and
            loads == {net:r["injection_A"] for net,r in request["results"].items()} and
            p["boards"] == {k:k+"/board.kicad_pcb" for k in records} and
            p["baseline"] == d["baseline"] == "input" and not d["unresolved"] and
            d["recommended"] == meta["selected"] and len({r["signature"] for r in records.values()}) == 1,
            "unmatched host case " + path.name)
    result = dict(selected=d["recommended"], alternative=meta["alternative"], boards={})
    for key,record in records.items():
        board = path/"trials"/p["boards"][key]
        s = audit.Snapshot(board)
        require(s.saved.board_sha256 == record["board_sha256"] and not record["issues"],
                "invalid board " + str(board))
        samples = record["samples"]
        require({name for name in samples if name.startswith(("loss_W/", "drop_V/"))}
                == {m+"/"+n for n in loads for m in METRICS}, "unexpected paired nets")
        for metric, values in totals(samples).items():
            require(all(math.isclose(v, samples[metric][i], rel_tol=1e-12)
                        for i,v in enumerate(values)), "unmatched archived total")
        data = result["boards"][key] = dict(sha256=s.saved.board_sha256, nets={})
        for net,currents in loads.items():
            archive = {m:samples[m+"/"+net] for m in METRICS}
            if any(v.net == net for v in s.board.vias):
                row = audit.measure_net(s, net, currents, record)
            else:
                # No change to this sheet in either model. Reuse exact
                # archived observations and exclude them from solver times.
                row = dict(via_count=0, injection_A=currents)
            data["nets"][net] = dict(row, archive=archive)
    return result


def collect(host, local, out):
    out.mkdir(parents=True)
    control = audit.control()
    require(control["rows"][-1]["ring_relative_error"] < .005 and
            max(r["barrel_relative_error"] for r in control["rows"]) < 1e-7, "analytic control failed")
    meta = dict(control=control, sources={}, keys=[],
                kernel_sha256=digest(Path(audit.copper_sheet.__file__)),
                solver_script_sha256=digest(Path(audit.__file__)))
    wall, cpu = time.perf_counter(), time.process_time()
    for label,source,count in (("host",host,28), ("local",local,2)):
        manifest = source/"audit.json"
        meta["sources"][label] = digest(manifest)
        records = {k:r for k,r in read(manifest)["records"].items() if r["selected"]}
        require(len(records) == count, "unexpected eligible portfolio count")
        for key, info in records.items():
            p = portfolio(source/key, info)
            meta["keys"].append(key)
            save(out/(key+".json"), p)
            print(key, len(p["boards"]), round(time.perf_counter()-wall, 2), flush=True)
        require(digest(manifest) == meta["sources"][label], "changed audit")
    meta.update(wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu)
    save(out/"run.json", meta)


def direction(before, after):
    """Strictly separated ranges only. These observations are not error bounds."""
    if max(after) < min(before):
        return "lower"
    if min(after) > max(before):
        return "higher"
    if (min(before),max(before)) == (min(after),max(after)):
        return "same"
    return "overlap"


def observations(board):
    pairs = {}
    for model in audit.MODELS:
        samples = {}
        for net,r in board["nets"].items():
            if r["via_count"]:
                rows = r[model]
                if any("error" in row for row in rows):
                    return None
                require(tuple(row["pitch_mm"] for row in rows) == audit.PITCHES, "wrong pitches")
            for m in METRICS:
                samples[m+"/"+net] = [row[m] for row in rows] if r["via_count"] else r["archive"][m]
        samples.update(totals(samples))
        pairs[model] = samples
    # Four whole-board observations. Do not mix different models on
    # different rails of one board or combine unrelated pitch extrema.
    pairs["envelope"] = {k:v+pairs["annulus"][k] for k,v in pairs["ideal"].items()}
    return pairs


def compare(key, p):
    base = {name:observations(b) for name,b in p["boards"].items()}
    for a,b in combinations(sorted(base),2):
        info = dict(key=key, before=a, after=b, selected=p["selected"],
                    relation="trial" if a=="input" else "siblings")
        if base[a] is None or base[b] is None:
            yield dict(info, unresolved=True)
            continue
        for k in sorted(base[a]["ideal"]):
            x = {m:r[k] for m,r in base[a].items()}
            y = {m:r[k] for m,r in base[b].items()}
            d = {m:direction(x[m], y[m]) for m in x}
            # A reversal at just one pitch can exist inside overlapping
            # ranges. Keep it separate from a range-separated reversal.
            deltas = {m:[v-u for u,v in zip(x[m],y[m])] for m in audit.MODELS}
            sign = [h for i,h in enumerate(audit.PITCHES)
                    if deltas["ideal"][i]*deltas["annulus"][i] < 0]
            yield dict(info, metric=k, direction=d, delta=deltas, pitch_reversal_mm=sign,
                       reversal={d["ideal"],d["annulus"]} == {"lower","higher"})


def score(out):
    meta = read(out/"run.json")
    cases, pairs, mismatches, errors, repeated = [], [], [], [], []
    time_taken = {m:Counter() for m in audit.MODELS}
    residual = 0.
    counts = Counter()
    for key in meta["keys"]:
        p = read(out/(key+".json"))
        counts["portfolios"] += 1
        counts["boards"] += len(p["boards"])
        pairs.extend(compare(key,p))
        for name,b in p["boards"].items():
            samples = observations(b)
            if samples:
                for i,h in enumerate(audit.PITCHES):
                    for metric in TOTALS:
                        a,c = (samples[m][metric][i] for m in audit.MODELS)
                        cases.append(dict(key=key, board=name, metric=metric, pitch_mm=h,
                                          ideal=a, annulus=c, delta=c-a, change_pct=100*(c/a-1)))
            for net,r in b["nets"].items():
                counts["net_cases"] += 1
                if not r["via_count"]:
                    continue
                counts["via_cases"] += 1
                info = dict(key=key, board=name, net=net)
                for m in audit.MODELS:
                    for row in r[m]:
                        time_taken[m].update({k:row[k] for k in ("wall_s", "cpu_s")})
                        time_taken[m]["solves"] += 1
                        counts["solves"] += 1
                        if "error" in row:
                            errors.append(dict(info, model=m, **row))
                        else:
                            time_taken[m].update(samples=row["sample_count"], nodes=row["nodes"])
                            residual = max(residual, row["residual"])
                    if (all("error" not in row for row in r[m]) and
                            len({row["mesh_sha256"] for row in r[m]}) == 1):
                        repeated.append(dict(info, model=m))
                for i,h in enumerate(audit.PITCHES):
                    before,after = r["ideal"][i],r["annulus"][i]
                    if "error" in before or "error" in after:
                        continue
                    for metric in METRICS:
                        a,c = before[metric],after[metric]
                        cases.append(dict(info, metric=metric, pitch_mm=h,
                                          ideal=a, annulus=c, delta=c-a, change_pct=100*(c/a-1)))
                        mismatches.append(abs(a/r["archive"][metric][i]-1))
    max_change = {}
    for metric in (*METRICS, *TOTALS):
        for pitch in audit.PITCHES:
            rows = [r for r in cases if r["metric"]==metric and r["pitch_mm"]==pitch]
            if rows:
                max_change[metric+"/"+str(pitch)] = {
                    k:max(rows,key=lambda r:abs(r[k])) for k in ("change_pct","delta")}
    def transition(rows):
        return dict(Counter(" / ".join(r["direction"][m] for m in (*audit.MODELS,"envelope"))
                            for r in rows))
    transitions = {}
    for relation in ("trial","siblings"):
        for metric in (*TOTALS,*METRICS):
            rows = [p for p in pairs if p["relation"]==relation and
                    (p.get("metric")==metric or p.get("metric","").startswith(metric+"/"))]
            transitions[relation+"/"+metric] = transition(rows)
    changes = [p for p in pairs if p.get("unresolved") or len(set(p["direction"].values())) > 1
               or p["pitch_reversal_mm"]]
    save(out/"pairs.json", pairs)
    save(out/"changes.json", changes)
    save(out/"deltas.json", cases)
    summary = dict(counts=counts, wall_s=meta["wall_s"], cpu_s=meta["cpu_s"], models=time_taken,
                   archive_max_relative_error=max(mismatches,default=None), errors=errors,
                   max_power_residual=residual, repeated_mesh=repeated, max_change=max_change,
                   transitions=transitions)
    save(out/"summary.json", summary)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("local", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    collect(args.host, args.local, args.out)
    score(args.out)
