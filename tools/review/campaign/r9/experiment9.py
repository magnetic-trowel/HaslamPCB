# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare blinded matched review trials. Never read a human layout or a solver score here."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from time import perf_counter

from advice8 import BRIEF, END, emit, msg_geometry, safe, short
from apply8 import parse, request
from haslam.review.dc import Snapshot
from haslam.review.summary import read_json as read


HERE = Path(__file__).resolve().parents[1]
PCB = "board.kicad_pcb"
RULES = (".kicad_pro", ".kicad_dru")
FIRST = BRIEF.replace("Reduce copper dissipation and worst drop at the given simultaneous DC probes.",
    "Reduce layout-dependent power dissipated at the nominal operating point. "
    "Consider mean DC currents, switching of board capacitance, the pulsed loop, worst drop and other corners.")
CASE = (" Currents in loads_A are simultaneous mean DC probes at the nominal operating point. "
        "The drive is the on-minus-off commutation path. Treat current_A as the full pulse step, "
        "duty at the edge midpoints and swing_V as the whole node excursion. Assume one hard charge "
        "and discharge each cycle. Corner data are modeling assumptions, not ratings. "
        "Other corners are sensitivities only. Prioritize saving board loss while explaining trade-offs.")


def save(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=1, ensure_ascii=False, allow_nan=False, sort_keys=True)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(path):
    return {s: sha(path.with_suffix(s)) for s in (".kicad_pcb", *RULES) if path.with_suffix(s).is_file()}


def restore(source, target):
    """Only the recorded reference project is authoritative. The editor can expand defaults."""
    for suffix in RULES:
        expected = source.with_suffix(suffix)
        current = target.with_suffix(suffix)
        if expected.is_file():
            if not current.exists() or sha(expected) != sha(current):
                shutil.copyfile(expected, current)
        elif current.exists():
            raise ValueError("unexpected project or custom rules")


def execute(directory, name, argv):
    t = perf_counter()
    with (directory/(name+".out")).open("xb") as out, (directory/(name+".log")).open("xb") as log:
        with subprocess.Popen([str(x) for x in argv], cwd=directory, stdout=out, stderr=log,
                              stdin=subprocess.DEVNULL) as p:
            _, status, ru = os.wait4(p.pid, 0)
            p.returncode = os.waitstatus_to_exitcode(status)
    row = dict(task=name, exit=p.returncode, cpu_s=ru.ru_utime+ru.ru_stime,
               wall_s=perf_counter()-t, max_rss_KiB=ru.ru_maxrss)
    save(directory/(name+"-timing.json"), row)
    return row


def native(directory, reference):
    """Write the refill. Restore and independently re-open the authoritative project for DRC."""
    path = directory/PCB
    versions = []
    for task, flags in (("refill", ["--refill-zones", "--save-board"]), ("drc", [])):
        restore(reference, path)
        h = files(path)
        argv = [os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--all-track-errors",
                "--format", "json", *flags, "-o", task+".json", PCB]
        if execute(directory, task, argv)["exit"]:
            raise ValueError("external "+task+" failed")
        versions.append(files(path))
        if task == "drc" and files(path) != h:
            raise ValueError("saved files changed during read-only checks")
    raw = read(directory/"drc.json")
    if (raw["source"] != PCB or "error" not in raw["included_severities"] or
            any(any(x in r["key"] for x in ("unconnected", "shorting", "short_circuit"))
                for r in raw["ignored_checks"])):
        raise ValueError("insufficient DRC coverage")
    errors = [r["type"] for r in raw["violations"] if r["severity"] == "error"]
    opens = len(raw["unconnected_items"])
    return dict(clear=not errors and not opens, errors=errors, opens=opens, versions=versions,
                warnings=sum(r["severity"]=="warning" for r in raw["violations"]))


def prepare(root, data, seed, filename):
    name = data.name
    key = name + "-" + str(seed)
    if not re.fullmatch("[a-z0-9-]+", key):
        raise ValueError("use anonymous alphanumeric case keys")
    source = data/str(seed)/filename
    directory = root/"starts"/key
    directory.mkdir(parents=True)
    target = directory/PCB
    initial = files(source)
    shutil.copyfile(source, target)
    verified = native(directory, data/"reference.kicad_pcb")
    if initial != files(source):
        raise ValueError("draft changed during preparation")
    info = dict(board=name, seed=seed, data=str(data), start=initial, native=verified,
                files=files(target), inputs={})
    if not verified["clear"]:
        return info
    for what in ("roles", "checks", "loads", "switching", "plan", "brief"):
        info["inputs"][what] = sha(data/(what+".json"))
    loads, roles = read(data/"loads.json"), read(data/"roles.json")
    checks, switching = read(data/"checks.json"), read(data/"switching.json")
    if (set(switching["nodes"]) != set(roles["compact"]) or
            set(checks) & {"compact_nets", "preserve_nets", "switching"}):
        raise ValueError("ambiguous roles or duplicate checks")
    checks.update(compact_nets=roles["compact"], preserve_nets=roles["preserve_nets"])
    if len(switching["nodes"]) != 1:
        raise ValueError("campaign expects one declared commutating node")
    node = next(iter(switching["nodes"].values()))
    node["explore_width"] = True
    node["explore_path"] = True
    node["explore_vias"] = True
    if (data/"observations.json").is_file():
        obs = read(data/"observations.json")
        info["inputs"]["observations"] = sha(data/"observations.json")
        node["observations"] = obs
    geometry = msg_geometry(Snapshot(target), data, loads, roles)
    if geometry["critical_loop"] != checks["loops"][node["drive"]]["drive"]:
        raise ValueError("the model and the reviewer need the same loop")
    geometry.pop("title")
    # Short local symbols for the language model. Never guess which track
    # an unknown symbol was intended to match.
    mapping = {}
    for i,t in enumerate(geometry["tracks"],1):
        label = f"T{i}"
        mapping[label] = t[0]
        t[0] = label
    info["trackids"] = mapping
    geometry["corners"] = node["corners"]
    if "observations" in node:
        geometry["sensitive_inputs"] = obs["victims"]
        geometry["possible_slew_followers"] = obs["followers"]
    # Board, evaluator and source names, component research and human routes stay local.
    if any(r["name"] == "nominal" for r in node["corners"]):
        save(directory/"geometry.json", geometry)
        info["geometry_sha256"] = sha(directory/"geometry.json")
    else:
        raise ValueError("expected nominal operating point")
    save(directory/"r8.json", checks)
    save(directory/"r9.json", dict(checks, switching=dict(switching, loads="mean", operating="nominal",
                                                         hard_edges=2)))
    save(directory/"loads.json", loads)
    info["settings"] = {v:sha(directory/(v+".json")) for v in ("loads","r8","r9","drc")}
    return info


def batch(root, inputs):
    root.mkdir(parents=True)
    manifest = {}
    prompts = {}
    for item in inputs:
        folder, seed, filename = item.rsplit(":", 2)
        data = Path(folder).resolve()
        key = data.name+"-"+seed
        if key in manifest:
            raise ValueError("duplicate start")
        row = prepare(root, data, int(seed), filename)
        manifest[key] = row
        if row["native"]["clear"]:
            prompt = safe(FIRST+CASE+"\n"+short(read(root/"starts"/key/"geometry.json"))+END)
            prompts[key] = prompt
            row["prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
        print(key, row["native"]["clear"], len(prompts.get(key,"")), flush=True)
    save(root/"inputs.json", manifest)
    if prompts:
        emit(root/"first", prompts)


def checked(root, key):
    row = read(root/"inputs.json")[key]
    data = Path(row["data"])
    base = root/"starts"/key
    if files(base/PCB) != row["files"] or not row["native"]["clear"]:
        raise ValueError("draft invalid or changed")
    for name, h in row["inputs"].items():
        if sha(data/(name+".json")) != h:
            raise ValueError("fixture changed after freeze")
    if "geometry_sha256" in row and sha(base/"geometry.json")!=row["geometry_sha256"]:
        raise ValueError("prompt geometry changed")
    for name,digest in row.get("settings",{}).items():
        if sha(base/(name+".json"))!=digest:
            raise ValueError("prepared settings or native report changed")
    return base, row


def translate(value, mapping):
    if not mapping or not value.get("tracks"):
        return value
    if not isinstance(value["tracks"],dict) or set(value["tracks"])-mapping.keys():
        raise ValueError("use the T-number shown in the original track list")
    return dict(value,tracks={mapping[k]:v for k,v in value["tracks"].items()})


def ordinary(root,key,attempt=1):
    base,row = checked(root,key)
    if attempt==1:
        work = root/"ordinary"/key
        folder = root/"first"
        expected = row["prompt_sha256"]
    else:
        work = root/"retry"/key/str(attempt)
        folder = root/("attempt-"+str(attempt))
        expected = read(folder/"digests.json")[key]
    queue = folder/"queue"
    work.mkdir(parents=True)
    src,dst = base/PCB,work/PCB
    if sha(queue/(key+".1.in")) != expected:
        raise ValueError("prompt changed")
    result = read(queue/(key+".1.json"))
    summary = dict(usage=result.get("usage"), wall_s=result["duration"], selected="input")
    try:
        value = parse(result)
        shown = request(value,read(base/"loads.json"),read(Path(row["data"])/"roles.json"))
        edit = translate(shown,row.get("trackids"))
        save(work/"shown.json",shown)
        save(work/"request.json",edit)
        if edit:
            restore(src, dst)
            timing = execute(work, "apply", [os.environ["HASLAM_KICAD_PYTHON"], HERE/"cad.py", src,
                                            dst, short(edit)])
            if timing["exit"] or not dst.is_file():
                raise ValueError("invalid proposed geometry")
            evidence = native(work, src)
            summary.update(native=evidence, status="failed", files=files(dst))
            from fidelity.admission9 import check
            exact = check(base,row,work,summary,edit,record=True)
            if evidence["clear"] and exact:
                summary.update(selected="candidate", status="checked")
        else:
            summary.update(status="retained")
    except (ValueError, TypeError, OverflowError) as exc:
        summary.update(status="invalid", error=str(exc)[:160])
    save(work/"outcome.json", summary)
    print(key, summary["status"], summary.get("native", {}).get("errors", []), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("prepare", "apply"))
    p.add_argument("root", type=Path)
    p.add_argument("inputs", nargs="*")
    args = p.parse_args()
    root = args.root.resolve()
    if args.command == "prepare":
        batch(root, args.inputs)
    else:
        for k in args.inputs or read(root/"first"/"manifest.json"):
            ordinary(root, k)
