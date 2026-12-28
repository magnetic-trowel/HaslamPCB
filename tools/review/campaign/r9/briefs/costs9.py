# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read a frozen R9 campaign. Emit aggregate service costs, never prompts or IDs.

Each case has one shared start and first edit. Each treatment then pays for
its own additional checks, proposals and final blind choice. The campaign
counts the shared prefix once. Only disjoint *outer* timers are additive.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median


def read(file):
    return json.loads(file.read_bytes())


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("invalid resource observation")
    return value


TOKEN_KEYS = ("input_tokens", "cached_input_tokens", "cache_write_input_tokens",
              "output_tokens", "reasoning_output_tokens")


@dataclass
class Ledger:
    timers: list = field(default_factory=list)
    tokens: dict = field(default_factory=lambda: defaultdict(Counter))
    items: Counter = field(default_factory=Counter)
    failures: Counter = field(default_factory=Counter)
    missing: Counter = field(default_factory=Counter)

    def model(self, name, record):
        self.items["model_calls"] += 1
        if record.get("wall_s") is None:
            self.missing[name + ".wall_s"] += 1
        else:
            self.timers.append((name, "model", number(record["wall_s"]), None, None))
        usage = record.get("usage") or {}
        if not all(k in usage for k in ("input_tokens", "output_tokens")):
            self.missing[name + ".usage"] += 1
            return
        if any(k not in usage for k in ("cached_input_tokens", "reasoning_output_tokens")):
            self.missing[name + ".token_breakdown"] += 1
        u = {k: number(usage.get(k, 0)) for k in TOKEN_KEYS}
        if (any(type(n) is not int for n in u.values())
                or u["cached_input_tokens"] > u["input_tokens"]
                or u["reasoning_output_tokens"] > u["output_tokens"]):
            raise ValueError("invalid token subsets")
        self.items.update(u)
        self.tokens[name].update(u)
        self.items["total_tokens"] += u["input_tokens"] + u["output_tokens"]
        self.items["metered_calls"] += 1

    def local(self, name, task, record):
        if record.get("task") != task:
            raise ValueError("timer stage mismatch")
        self.timers.append((name + "." + task, task, number(record["wall_s"]),
                            number(record["cpu_s"]), number(record["max_rss_KiB"])))
        # The reviewer and host can return 1 for a valid conditional result.
        if record["exit"] not in ((0, 1) if task in {"review","next","host"} else (0,)):
            self.failures[name + "." + task + ".process"] += 1

    def timings(self, folder, name, tasks, expected=(), receipt=()):
        saved = {t["task"]: t for t in receipt}
        if len(saved) != len(receipt) or not saved.keys() <= set(tasks):
            raise ValueError("unexpected or repeated timer")
        found = set()
        for task in tasks:
            f = folder / (task + "-timing.json")
            t = read(f) if f.is_file() else saved.get(task)
            if task in saved and saved[task] != t:
                raise ValueError("inconsistent receipt and process timer")
            if t is None:
                if task in expected:
                    self.missing[name + "." + task] += 1
                continue
            self.local(name, task, t)
            found.add(task)
        return found


def combine(*rows):
    result = Ledger()
    for row in rows:
        result.timers.extend(row.timers)
        for name, usage in row.tokens.items():
            result.tokens[name].update(usage)
        result.items.update(row.items)
        result.failures.update(row.failures)
        result.missing.update(row.missing)
    return result


def attempt(cost, folder, stage, queue_record=None):
    path = folder / "outcome.json"
    record = read(path) if path.is_file() else {}
    status = record.get("status")
    expected = {"apply","refill","drc"} if "native" in record or status in {"checked","failed"} else set()
    seen = cost.timings(folder, stage, ("apply","refill","drc"), expected)
    if queue_record is not None and queue_record.is_file():
        raw = read(queue_record)
        if record and (raw["duration"] != record["wall_s"] or raw.get("usage") != record.get("usage")):
            raise ValueError("edit usage differs from model session")
        if not record:
            # A session can finish before the geometry application fails.
            cost.model(stage + ".model", dict(wall_s=raw["duration"],usage=raw.get("usage")))
            cost.items["model_edit_turns"] += 1
    if not record:
        cost.missing[stage + ".outcome"] += 1
        return
    cost.model(stage + ".model", record)
    cost.items["model_edit_turns"] += 1
    if "apply" in seen or status in {"checked","failed"}:
        cost.items["edit_trials"] += 1
    if status == "checked" and record.get("native", {}).get("clear"):
        cost.items["eligible_edits"] += 1
    elif status == "retained":
        cost.items["no_op_turns"] += 1
    elif status == "failed":
        cost.failures[stage + ".native_rejection"] += 1
    elif status == "invalid":
        cost.failures[stage + ".invalid_edit"] += 1
    else:
        cost.missing[stage + ".classification"] += 1


def assisted(cost, folder, arm, info):
    receipt = read(folder / "receipt.json") if (folder / "receipt.json").is_file() else {}
    state = receipt.get("state")
    if receipt and (receipt.get("mode") != arm or receipt.get("parent") != info["files"]):
        raise ValueError("assisted arm or start mismatch")
    expected = {"review"}
    if state != "review failure":
        expected.add("next")
    if state in {"host failure", "decided", "withheld"}:
        expected.add("host")
    cost.timings(folder, arm, ("review","next","host"), expected, receipt.get("operations", []))
    if not receipt:
        cost.missing[arm + ".receipt"] += 1
        return
    cost.items["planned_host_edits"] += number(receipt["count"])
    if state != "decided":
        reason = {"review failure":"review", "blocked":"blocked", "host failure":"host",
                  "withheld":"withheld"}.get(state, "unknown")
        cost.failures[arm + "." + reason] += 1
    path = folder / "trials/result.json"
    if not path.is_file():
        if state in {"decided","withheld"}:
            cost.missing[arm + ".result"] += 1
        return
    data = read(path)
    if data["parent_sha256"] != info["files"][".kicad_pcb"]:
        raise ValueError("trial parent differs from shared input")
    if data["selected"] and receipt["chosen"] != data["selected"]:
        raise ValueError("host and saved trial decisions disagree")
    cost.items["requested_host_edits"] += number(receipt["count"])
    cost.items["host_compare_s"] += number(data.get("compare_s", 0))
    for key, row in data["rows"].items():
        # Row timers are contained in host. Concurrent native jobs may overlap.
        cost.items["host_staging_s"] += number(row.get("stage_s", 0))
        if "native_s" in row:
            cost.items["host_native_checks"] += 1
            cost.items["host_native_worker_s"] += number(row["native_s"])
        if key in ("input","candidate"):
            cost.items["host_rechecks"] += 1
        elif key.startswith("trial-"):
            cost.items["edit_trials"] += 1
            cost.items["host_edit_trials"] += 1
            if row["status"] == "checked" and row.get("native", {}).get("eligible"):
                cost.items["eligible_edits"] += 1
        else:
            raise ValueError("unknown host trial role")
        if row["status"] != "checked" or not row.get("native", {}).get("eligible"):
            where = "native" if "native_s" in row else "stage"
            cost.failures[arm + ".trial_" + where] += 1


def decisions(folder, tags):
    frozen = folder / "frozen.json"
    pins = read(frozen) if frozen.is_file() else {}
    for file in ("choices.json","private.json"):
        if file in pins and sha256((folder/file).read_bytes()).hexdigest() != pins[file]:
            raise ValueError("changed selection manifest")
    jobs = read(folder / "private.json")
    selected = {}
    used = set()
    for choice in read(folder / "choices.json"):
        job = choice["job"]
        row = jobs[job]
        key, arm = choice["key"], choice["arm"]
        if job in used or (key,arm) in selected:
            raise ValueError("duplicate choice")
        used.add(job)
        if row["key"] != key or row["arm"] != arm or row["automatic"] != choice["automatic"]:
            raise ValueError("mismatched selection metadata")
        if arm not in tags or (arm in ("r8","r9") and row.get("tag") != tags[arm]):
            raise ValueError("selection belongs to a different arm or build")
        if choice["choice"] not in row["options"]:
            raise ValueError("ineligible choice")
        raw_file = folder / "queue" / (job + ".1.json")
        if Path(job).name != job:
            raise ValueError("invalid decision key")
        if raw_file.is_file():
            raw = read(raw_file)
            if raw["duration"] != choice["wall_s"] or raw.get("usage") != choice.get("usage"):
                raise ValueError("decision usage differs from model session")
        selected[key,arm] = (choice,len(row["options"]))
    return selected


def selection(cost, arm, item):
    if item is None:
        cost.missing[arm + ".selection"] += 1
        return
    r, count = item
    cost.model(arm + ".selection", r)
    cost.items["eligible_options"] += count
    cost.items["forced_choices"] += int(count == 1)
    cost.items["automatic_inputs"] += int(r["automatic"] == "input")
    if r["status"] == "decided":
        cost.items["decisions"] += 1
        cost.items["discretionary_decisions"] += int(count > 1)
        cost.items["input_choices"] += int(r["choice"] == "input")
        cost.items["automatic_overrides"] += int(r["choice"] != r["automatic"])
    else:
        cost.failures[arm + ".invalid_choice"] += 1


def totals(ledger):
    data = Counter(ledger.items)
    for field in (*TOKEN_KEYS, "model_calls", "metered_calls", "total_tokens", "decisions",
                  "eligible_options", "forced_choices", "input_choices", "automatic_inputs",
                  "discretionary_decisions", "planned_host_edits",
                  "automatic_overrides", "edit_trials", "eligible_edits", "no_op_turns",
                  "model_edit_turns", "host_edit_trials", "host_rechecks", "host_native_checks",
                  "host_native_worker_s", "host_staging_s", "host_compare_s", "requested_host_edits"):
        data.setdefault(field, 0)
    wall, cpu, rss = Counter(), Counter(), Counter()
    for _, task, sec, work, peak in ledger.timers:
        family = "native" if task in {"refill","drc"} else task
        wall[family] += sec
        if work is not None:
            cpu[family] += work
            rss[family] = max(rss[family],peak)
    for family in ("model", "apply","native","review","next","host"):
        data[family+"_wall_s"] = wall[family]
        if family != "model":
            data[family+"_cpu_s"] = cpu[family]
            data[family+"_max_rss_KiB"] = rss[family] or None
    data["peak_rss_KiB"] = max(rss.values(),default=None) or None
    data["local_cpu_s"] = sum(cpu.values())
    data["service_s"] = sum(wall.values())
    data["local_wall_s"] = sum(v for k,v in wall.items() if k!="model")
    data["proposal_turns"] = data["model_edit_turns"] + data["host_edit_trials"]
    return dict(data)


def summarize(rows):
    ledger = combine(*rows)
    data = totals(ledger)
    by_stage = defaultdict(list)
    for name, task, sec, cpu, rss in ledger.timers:
        by_stage[name].append((sec,cpu,rss))
    stages = {}
    for name, samples in by_stage.items():
        sec, cpu, rss = zip(*samples)
        stats = dict(calls=len(sec),wall_s=sum(sec),median_wall_s=median(sec))
        if cpu[0] is not None:
            stats.update(cpu_s=sum(cpu),median_cpu_s=median(cpu),peak_rss_KiB=max(rss))
        elif name in ledger.tokens:
            stats["tokens"] = dict(ledger.tokens[name])
        stages[name] = stats
    cases = [totals(row) for row in rows if not row.missing]
    keys = ("service_s","model_wall_s","local_wall_s","local_cpu_s","peak_rss_KiB",
            "review_wall_s","host_wall_s","native_wall_s","host_native_worker_s",
            "model_calls","input_tokens","cached_input_tokens","output_tokens",
            "reasoning_output_tokens","total_tokens","proposal_turns","eligible_edits")
    mids = {k:median(r.get(k,0) for r in cases) for k in keys
            if cases and k in data and all(r.get(k,0) is not None for r in cases)}

    def rate(n, t):
        return n/t if t and not ledger.missing else None

    throughput = dict(
        decisions_per_serial_hour=rate(3600*data.get("decisions",0), data["service_s"]),
        discretionary_decisions_per_serial_hour=rate(3600*data["discretionary_decisions"], data["service_s"]),
        edits_per_serial_hour=rate(3600*data.get("edit_trials",0), data["service_s"]),
        eligible_edits_per_serial_hour=rate(3600*data.get("eligible_edits",0), data["service_s"]),
        output_tokens_per_model_s=rate(data.get("output_tokens",0), data["model_wall_s"]),
    )
    return dict(cases=len(rows),fully_metered_cases=len(cases),observed=data,
                median_per_metered_case=mids,throughput=throughput,stages=stages,
                failures=dict(ledger.failures),missing=dict(ledger.missing))


def paired_costs(baseline, treatment):
    """Difference within each matched case, independent of the timing order."""
    pairs = [(totals(a),totals(b)) for a,b in zip(baseline,treatment)
             if not a.missing and not b.missing and a.items["decisions"] and b.items["decisions"]]
    axes = ("total_tokens","model_wall_s","local_cpu_s","local_wall_s","review_wall_s",
            "host_wall_s","host_native_worker_s","service_s","eligible_edits")
    return dict(decided_pairs=len(pairs), median_delta={
        k:median(y[k]-x[k] for x,y in pairs) for k in axes if pairs})


def report(root, r8, r9, select="select", require_retry=False):
    root = Path(root)
    inputs = read(root / "inputs.json")
    tags = {"ordinary": None, "r8":r8, "r9":r9, "retry":"retry"}
    choices = decisions(root/select,tags)
    eligible = {k for k,meta in inputs.items() if meta["native"]["clear"]}
    if any(k not in eligible for k,arm in choices):
        raise ValueError("choice without an eligible start")
    retry = any(a=="retry" for _,a in choices) or (root/"retry").is_dir()
    if not retry and not require_retry:
        del tags["retry"]
    shared, actual, solo = [], [], defaultdict(list)
    for key, info in sorted(inputs.items()):
        if Path(key).name != key or key in (".",".."):
            raise ValueError("invalid case key")
        prefix = Ledger()
        prefix.timings(root/"starts"/key,"start",("refill","drc"),("refill","drc"))
        if key in eligible:
            attempt(prefix,root/"ordinary"/key,"first",root/"first/queue"/(key+".1.json"))
        else:
            prefix.failures["start.native_rejection"] += 1
        shared.append(prefix)
        increments = []
        for arm,tag in tags.items():
            extra = Ledger()
            if key in eligible:
                if arm == "retry":
                    for i in (2,3,4):
                        attempt(extra,root/"retry"/key/str(i),"retry"+str(i),
                                root/f"attempt-{i}"/"queue"/(key+".1.json"))
                elif tag:
                    assisted(extra,root/tag/key,arm,info)
                selection(extra,arm,choices.get((key,arm)))
            solo[arm].append(combine(prefix,extra))
            increments.append(extra)
        actual.append(combine(prefix,*increments))
    return dict(
        schema="haslam.review.costs/1", starts=len(inputs), eligible_starts=len(eligible),
        schematic_count=len({s["board"] for s in inputs.values()}),
        retry_present=retry, actual=summarize(actual), shared=summarize(shared),
        standalone={arm:summarize(items) for arm,items in solo.items()},
        paired={"r9_minus_"+name:paired_costs(items,solo["r9"])
                for name,items in solo.items() if name!="r9"},
        scope=[
            "Counts only the selected comparison. Shared start checks and the first edit run once in actual and once per standalone arm.",
            "Service seconds sum recorded outer timers. Serial rates exclude scheduling and parallelism. No makespan was recorded.",
            "Host includes trial staging, native work and comparison. Nested worker seconds can overlap and are never added again.",
            "Native outside host includes start and independent edit refill and DRC. CPU and maximum child RSS are local wait4 observations. No remote memory data.",
            "Cached input and reasoning output are subsets. Total tokens equal input plus output. No monetary rates assumed.",
            "Rechecked input and imported candidates do not create new proposals. A forced selection has just one eligible option.",
            "Failures can overlap. Missing telemetry suppresses rates. Board generation and independent solver audits are outside this accounting."
        ])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("campaign",type=Path)
    p.add_argument("--r8",required=True)
    p.add_argument("--r9",required=True)
    p.add_argument("--select",default="select")
    p.add_argument("--require-retry",action="store_true")
    p.add_argument("--output",type=Path,required=True)
    a = p.parse_args()
    result = report(a.campaign,a.r8,a.r9,a.select,a.require_retry)
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n")
    for name, body in {"actual":result["actual"], **result["standalone"]}.items():
        r = body["observed"]
        print(name, "metered", body["fully_metered_cases"], "/", body["cases"],
              "sessions", r.get("model_calls",0), "tokens", r.get("total_tokens",0),
              "service_s", round(r["service_s"],2), "cpu_s", round(r["local_cpu_s"],2))


if __name__ == "__main__":
    main()
