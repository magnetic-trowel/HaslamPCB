# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslambench command line.

    haslambench doctor
    haslambench fetch   -m MANIFEST
    haslambench prepare -m MANIFEST
    haslambench run     --adapter freerouting -k 5
    haslambench report  RUN_DIR [RUN_DIR ...]
    haslambench rescore RUN_DIR [RUN_DIR ...]
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import __version__, adapters, doctor, fetch, manifest, prepare, report, runner, stopping, tools


def _split(s):
    """Comma-separated list, or @FILE with one entry per line (# comments allowed)."""
    if not s:
        return None
    if s.startswith("@"):
        lines = Path(s[1:]).read_text().splitlines()
        return [ln.split("#")[0].strip() for ln in lines if ln.split("#")[0].strip()]
    return [x for x in s.split(",") if x]


def _dirs(a):
    w = Path(a.workdir)
    return w / "cache", w / "tasks", w / "results"


def cmd_doctor(a):
    ok = True
    for name, fn in (("kicad-cli", tools.kicad_cli), ("kicad python (pcbnew)", tools.kicad_python),
                     ("freerouting", tools.freerouting_cmd)):
        try:
            print(f"ok   {name}: {fn()}")
        except tools.ToolError as e:
            ok = False
            print(f"FAIL {name}: {e}")
    for line in kicad_checks():
        print(line)
        ok = ok and not line.startswith("FAIL")
    # Only --command methods need the sandbox, so a missing bwrap is a warning, not a failure.
    bwrap = shutil.which("bwrap")
    works = bwrap and subprocess.run([bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--clearenv", "--unshare-net", "true"],
                                     capture_output=True, timeout=30).returncode == 0
    if works:
        print(f"ok   sandbox (bwrap): {bwrap}")
    else:
        print("WARN sandbox (bwrap): " + ("cannot create namespaces here, or older than 0.5" if bwrap else "not installed")
              + "; --command methods need it, or --no-sandbox (results then marked unsandboxed)")
    print("design pipeline" + (" (--pipeline: required)" if a.pipeline else " (warnings unless --pipeline)") + ":")
    for status, name, msg in doctor.pipeline_checks(strict=a.pipeline):
        ok = ok and status != "fail"
        print(f"{status.upper():4} {name}: {msg}")
    print(json.dumps(tools.versions(), indent=1))
    return 0 if ok else 1


def kicad_checks():
    """WARN/ok lines for what haslambench itself does not need but the design flow does: a KiCad version the
    docs and drift tests were checked on, and KiCad's symbol and footprint libraries (haslamsynth, S3/S5)."""
    out = []
    why = ""
    try:
        r = subprocess.run([*tools.kicad_cli(), "version"], capture_output=True, text=True, timeout=120)
        ver = r.stdout.strip().split()[-1] if r.returncode == 0 and r.stdout.strip() else ""
        why = f"exit {r.returncode}: {(r.stderr or r.stdout).strip()[-200:]}"
    except tools.ToolError:
        ver = ""                    # cmd_doctor already FAILed on finding kicad-cli
    except (OSError, subprocess.TimeoutExpired) as e:
        ver, why = "", f"{type(e).__name__}: {e}"
    if why and not ver:
        # found but does not run (a broken HASLAM_KICAD_WRAP, a missing image): every KiCad step would fail
        out.append(f"FAIL kicad version: `kicad-cli version` did not run ({why})")
    if ver:
        if ver in tools.KICAD_TESTED_VERSIONS:
            out.append(f"ok   kicad version: {ver} (tested)")
            if ver != tools.BASELINE_KICAD:
                out.append(f"WARN kicad version for benchmarks: {ver} is fine for design work, but the stored baselines "
                           f"ran on {tools.BASELINE_KICAD} and DRC differs between versions: compare benchmark results "
                           f"only on {tools.BASELINE_KICAD} (bench/scripts/setup.sh --kicad container)")
        else:
            out.append(f"WARN kicad version: {ver} is not one the docs and drift tests were checked on "
                       f"({', '.join(tools.KICAD_TESTED_VERSIONS)}): run pytest haslam/tests/test_board_dru_check.py "
                       "and follow docs/topics/kicad/drc-rule-language-reference.md"
                       "#keeping-the-checker-in-sync-with-kicad, then add it to KICAD_TESTED_VERSIONS "
                       "(bench/src/haslambench/tools.py)")
    try:
        fr = " ".join(tools.freerouting_cmd())
        if "haslam-freerouting-fork-" in fr and f"fork-{tools.CONTROL_FORK}" not in fr:
            out.append(f"WARN freerouting fork: pinned {fr} is not the control's fork {tools.CONTROL_FORK}: benchmark "
                       f"results are not comparable with the baselines; pin it: "
                       f"tools/research/routing/install_freerouting_fork.sh {tools.CONTROL_FORK} --pin")
        elif "haslam-freerouting-fork-" in fr:
            out.append(f"ok   freerouting fork: the control's ({tools.CONTROL_FORK})")
    except tools.ToolError:
        pass                        # cmd_doctor already reports a missing pin
    wrap = tools._env_cmd("HASLAM_KICAD_WRAP") or []
    # the container set-up's wrapper ends with the unpacked image's directory
    roots = [Path(wrap[-1]) / "usr/share/kicad"] if wrap and Path(wrap[-1]).is_dir() else []
    roots += [Path("/usr/share/kicad"), Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport")]
    for var, sub, what in (("KICAD10_SYMBOL_DIR", "symbols", "symbol"), ("KICAD10_FOOTPRINT_DIR", "footprints",
                                                                         "footprint")):
        env = os.environ.get(var)
        if env:
            d = Path(env)
            n = len(list(d.glob("*.kicad_sym" if sub == "symbols" else "*.pretty"))) if d.is_dir() else 0
            out.append(f"ok   kicad {what} libraries: {var}={d} ({n} libraries)" if n else
                       f"WARN kicad {what} libraries: {var}={d} holds none: fix {var} in $HASLAM_HOME/env.sh")
            continue
        found = next((r / sub for r in roots if (r / sub).is_dir()), None)
        if found:
            out.append(f"ok   kicad {what} libraries: {found} (haslamsynth: export {var}={found})")
        else:
            out.append(f"WARN kicad {what} libraries: none found; haslamsynth needs them: install kicad-{sub} "
                       f"(bench/scripts/setup.sh --kicad apt does) or export {var}=<dir>")
    return out


def _entries(a):
    es = manifest.load(a.manifest, only=_split(a.only), tiers=_split(a.tiers), tags=_split(a.tags))
    # smallest boards first, so useful results arrive early on long runs (and --limit picks small ones)
    es.sort(key=lambda e: e.get("footprints") or float("inf"))
    return es[:a.limit] if a.limit else es


def _parallel(items, fn, jobs, label):
    failures = 0
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        futs = {ex.submit(fn, it): it for it in items}
        for i, f in enumerate(as_completed(futs), 1):
            it = futs[f]
            try:
                msg = f.result()
                print(f"[{i}/{len(futs)}] {it['id']}: {msg}")
            except Exception as e:
                failures += 1
                print(f"[{i}/{len(futs)}] {it['id']}: FAILED {type(e).__name__}: {e}", file=sys.stderr)
                if getattr(fn, "verbose", False):
                    traceback.print_exc()
    print(f"{label}: {len(items) - failures} ok, {failures} failed")
    return 0 if failures == 0 else 2


def cmd_fetch(a):
    cache, _, _ = _dirs(a)
    return _parallel(_entries(a), lambda e: fetch.fetch(e, cache, force=a.force)["pcb_sha256"][:12],
                     a.jobs, "fetch")


def _facts_dir(a):
    """Where `prepare` finds the recorded facts of a board, DIR/<id>/{design-rules.json,pintypes.json}: --board-facts, else
    the results store's boards ($HASLAM_RESULTS, default ~/haslam-baselines); None when there is none."""
    d = Path(a.board_facts or Path(os.environ.get("HASLAM_RESULTS") or "~/haslam-baselines") / "boards").expanduser()
    if a.board_facts and not d.is_dir():
        raise SystemExit(f"--board-facts {d}: no such directory")
    return d if d.is_dir() else None


def _add_facts(fetched, d):
    """The recorded facts of a board that folder d holds, beside its files (prepare_board reads them)."""
    pins, rules = d / "pintypes.json", d / "design-rules.json"
    if pins.exists():   # the schematic's pin types and names (tools/haslamres/pintypes.py)
        fetched.update(pintypes=str(pins), pintypes_sha256=fetch.sha256(pins))
    if rules.exists():  # recorded rule changes (prepare.correct_rules)
        fetched["design_rules"] = str(rules)


def _overrides(a):
    """--fixed-overrides FILE: {board id: {"fix": [refs], "free": [refs]}} for place-fixed tasks."""
    return json.loads(Path(a.fixed_overrides).read_text()) if a.fixed_overrides else {}


def cmd_prepare(a):
    cache, tasks, _ = _dirs(a)
    kinds = _split(a.kinds) or list(prepare.TASK_KINDS)
    overrides, facts = _overrides(a), _facts_dir(a)
    if facts is None:
        print("note: no recorded board facts here (--board-facts): pin types, and design rules no source file states, "
              "are missing from the tasks", file=sys.stderr)

    def one(e):
        f = dict(fetch.fetch(e, cache), rules=a.rules)
        if facts:
            _add_facts(f, facts / e["id"])
        r = prepare.prepare_board(e, f, tasks, kinds=kinds, keep_locked=a.keep_locked, force=a.force,
                                  fixed_overrides=overrides.get(e["id"]))
        rd = r["reference"]["drc"]
        return (f"split={r['split']} pads={r['reference']['stats']['pads']} qualified={r['qualified']}"
                f" (unconn={rd['unconnected']} err={rd['errors']})")
    return _parallel(_entries(a), one, a.jobs, "prepare")


ROW_FIELDS = ("repo", "commit", "pcb_path", "license", "license_tier", "tags")


def _local_boards(root, pattern, only):
    """Board folders under root (e.g. PCBWorld's exacad_sorted): one board per subfolder.

    A folder's row.json (the local corpus writes one per board) supplies the manifest
    fields: repo, commit, licence, licence tier and tags.
    """
    root = Path(root)
    items = []
    dirs = [root / name for name in sorted(set(only))] if only else sorted(root.iterdir())
    for d in dirs:
        if not d.is_dir():
            continue
        pcbs = sorted(d.glob(pattern))
        if not pcbs:
            continue
        pcb = pcbs[0]
        pros = [pcb.with_suffix(".kicad_pro")] + sorted(d.glob("*.kicad_pro"))
        pro = next((p for p in pros if p.exists()), None)
        dru = pcb.with_suffix(".kicad_dru")
        fetched = {"kicad_pcb": str(pcb), "pcb_sha256": fetch.sha256(pcb)}
        if pro:
            fetched["kicad_pro"] = str(pro)
        if dru.exists():
            fetched["kicad_dru"] = str(dru)
        source = next((p for p in sorted(d.glob("source.*")) if manifest.import_format(p)), None)
        if source:   # the file the corpus imported the board from: its design rules
            fetched["source_pcb"] = str(source)
        _add_facts(fetched, d)
        entry = dict(id=d.name, repo=f"local:{root}", commit=None, pcb_path=str(pcb.relative_to(root)),
                     license="unknown (local)", license_tier=None, tags=[])
        row = d / "row.json"
        if row.exists():
            meta = json.loads(row.read_text())
            entry.update({k: meta[k] for k in ROW_FIELDS if meta.get(k) is not None})
        items.append((entry, fetched))
    missing = sorted(set(only or []) - {e["id"] for e, _ in items})
    if missing:
        print(f"warning: {len(missing)} requested boards not found under {root}: {missing[:5]}...", file=sys.stderr)
    return items


def cmd_prepare_dir(a):
    _, tasks, _ = _dirs(a)
    kinds = _split(a.kinds) or list(prepare.TASK_KINDS)
    items = _local_boards(a.dir, a.board_glob, _split(a.only))
    by_id = {e["id"]: f for e, f in items}
    overrides = _overrides(a)

    def one(e):
        r = prepare.prepare_board(e, dict(by_id[e["id"]], rules=a.rules), tasks, kinds=kinds, keep_locked=a.keep_locked,
                                  force=a.force, fixed_overrides=overrides.get(e["id"]))
        rd = r["reference"]["drc"]
        return (f"split={r['split']} pads={r['reference']['stats']['pads']} qualified={r['qualified']}"
                f" (unconn={rd['unconnected']} err={rd['errors']})")
    return _parallel([e for e, _ in items], one, a.jobs, "prepare-dir")


ARM_KEYS = ("name", "adapter", "probe", "probe_command", "freerouting", "passes")


BUILTIN = ("reference", "noop", "freerouting", "freerouting-stock", "human-freerouting")


def _probe_name(name, command):
    if command and name in BUILTIN:
        raise SystemExit(f"a command probe needs its own name, not the built-in {name!r}")
    return name


def _arms(a, sandbox):
    """--arm name=LABEL,adapter=NAME[,probe=NAME[,probe_command=TEMPLATE]][,freerouting=PATH][,passes=N]
    (repeatable): built-in adapters run interleaved in one run. A probe_command template may not
    contain commas."""
    arms = []
    for spec in a.arm:
        kv = dict(part.split("=", 1) for part in spec.split(",") if part)
        bad = set(kv) - set(ARM_KEYS)
        if bad or "adapter" not in kv or "name" not in kv:
            raise SystemExit(f"--arm {spec!r}: need name= and adapter=, allowed keys {ARM_KEYS}")
        passes = int(kv["passes"]) if kv.get("passes") else a.passes
        ad = adapters.make(kv["adapter"], passes=passes, sandbox=sandbox, freerouting=kv.get("freerouting"))
        ad.name = kv["name"]
        pr = (adapters.make(_probe_name(kv["probe"], kv.get("probe_command")), command=kv.get("probe_command"), sandbox=sandbox,
                            freerouting=kv.get("freerouting")) if kv.get("probe") else None)
        arms.append((ad, pr))
    return arms


def _stop_on_sigterm():
    """SIGTERM (a job queue's timeout or cancel) stops the run gracefully: the running attempts get it too, keep
    what they have as status `killed` (stopping.STOP), and no more start."""
    def stop(*_):
        if not stopping.STOP.is_set():
            stopping.STOP.set()
            os.write(2, b"haslambench: SIGTERM: stopping the running attempts, keeping what they have\n")
    signal.signal(signal.SIGTERM, stop)
    stopping.watch()


def cmd_run(a):
    _stop_on_sigterm()
    _, tasks, results = _dirs(a)
    sandbox = adapters.Sandbox(enabled=not a.no_sandbox, network=a.sandbox_net,
                               ro=[Path(x) for x in a.sandbox_ro or []])
    if a.arm:
        arms, ad, probe = _arms(a, sandbox), None, None
    elif a.adapter:
        arms = None
        ad = adapters.make(a.adapter, command=a.command, passes=a.passes, sandbox=sandbox,
                           freerouting=a.freerouting)
        probe = (adapters.make(_probe_name(a.probe, a.probe_command), command=a.probe_command, sandbox=sandbox,
                               freerouting=a.freerouting)
                 if a.probe else None)
        if a.label:
            ad.name = a.label
    else:
        raise SystemExit("run needs --adapter or --arm")
    run_dir = runner.run(tasks, results, ad, arms=arms, kinds=_split(a.kinds) or ["route"], k=a.k,
                         timeout=a.timeout, jobs=a.jobs, probe=probe, only=_split(a.only),
                         splits=_split(a.splits), qualified_only=not a.all, name=a.name,
                         keep_work=a.keep_work, min_movable=a.min_movable)
    if stopping.STOP.is_set():
        print(f"stopped (SIGTERM); attempts so far: {run_dir}", flush=True)
        return 143
    summary, _ = report.report([run_dir])
    md = report.to_markdown(summary)
    (run_dir / "report.md").write_text(md + "\n")
    print(md)
    print(f"\nresults: {run_dir}")
    return 0


def cmd_rescore(a):
    for d in a.run_dirs:
        run_dir = runner.rescore(d, jobs=a.jobs, force=a.force)
        summary, _ = report.report([run_dir])
        md = report.to_markdown(summary)
        (Path(run_dir) / "report.md").write_text(md + "\n")
        print(md)
    return 0


def cmd_tasks(a):
    """Qualification yield of prepared tasks by split, licence tier and tag."""
    _, tasks, _ = _dirs(a)
    recs = prepare.load_tasks(tasks, qualified_only=False)
    if not recs:
        print(f"no tasks under {tasks}")
        return 1
    def table(title, keyfn):
        groups = {}
        for r in recs:
            for k in keyfn(r):
                g = groups.setdefault(k, [0, 0])
                g[0] += 1
                g[1] += r["qualified"]
        print(f"\n| {title} | boards | qualified |\n|---|---|---|")
        for k, (n, q) in sorted(groups.items(), key=lambda kv: (-kv[1][0], str(kv[0]))):
            print(f"| {k} | {n} | {q} |")
    table("split", lambda r: [r["split"]])
    def why(r):
        if r["qualified"]:
            return []
        if not r.get("human_clean", True):
            return ["human layout not DRC-clean"]
        return [f"round trip fails: {k}" for k, v in (r.get("roundtrip") or {}).items() if not v["ok"]]
    if any(why(r) for r in recs):
        table("not qualified because", why)
    table("license tier", lambda r: [r.get("license_tier")])
    table("tag", lambda r: r.get("tags") or ["(none)"])
    if a.write_suite:
        ids = sorted(r["id"] for r in recs if r["qualified"])
        Path(a.write_suite).write_text("\n".join(ids) + "\n")
        print(f"\nwrote {len(ids)} qualified ids to {a.write_suite}")
    return 0


def cmd_report(a):
    summary, rows = report.report(a.run_dirs)
    md = report.to_markdown(summary)
    versions = report.score_versions(rows)
    if len(versions) > 1:
        md += (f"\n\n**Mixed score versions** ({', '.join(map(str, versions))}): these attempts were "
               "scored by different scorers; `haslambench rescore` the older runs before comparing.")
    md += _paired_sections(rows, a)
    print(md)
    if a.out:
        Path(a.out).write_text(md + "\n")
    return 0


def _paired_sections(rows, a):
    """Paired A/B sections of a report: each other adapter against the baseline, per kind with
    clean-based scores (route, joint). The baseline is --baseline, else the last run given
    (`haslambench report <run> <baseline-run>`) when it holds one adapter of that kind."""
    out = []
    last = str(Path(a.run_dirs[-1]))
    for kind in ("route", "joint", "joint-fixed"):
        ks = [r for r in rows if r["kind"] == kind]
        adapters = sorted({r["adapter"] for r in ks})
        if len(adapters) < 2:
            continue
        base = a.baseline if a.baseline in adapters else None
        if base is None:
            in_last = sorted({r["adapter"] for r in ks if str(Path(r.get("run", ""))) in (last, Path(last).name)})
            base = in_last[0] if len(in_last) == 1 else None
        if base is None:
            out.append(f"\n\n({kind}: several adapters and no single baseline; pass --baseline ADAPTER for paired tests.)")
            continue
        for b in adapters:
            if b != base:
                out.append(f"\n\n#### {kind}\n\n" + report.compare_markdown(report.compare(ks, base, b)))
    return "".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(prog="haslambench", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--workdir", default="haslam-work", help="cache/tasks/results root (default ./haslam-work)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("doctor", help="check KiCad, pcbnew, Freerouting and the design pipeline's set-up")
    sp.add_argument("--pipeline", action="store_true",
                    help="the design pipeline's pieces (venvs, KiCad libraries, env.sh variables) must all be there")
    sp.set_defaults(fn=cmd_doctor)

    def board_filters(sp):
        sp.add_argument("-m", "--manifest", required=True)
        sp.add_argument("--only", help="comma-separated board ids, or @FILE with one id per line")
        sp.add_argument("--tiers", help="license tiers, e.g. permissive,weak-copyleft")
        sp.add_argument("--tags", help="keep boards with any of these tags")
        sp.add_argument("--limit", type=int)
        sp.add_argument("-j", "--jobs", type=int, default=4)
        sp.add_argument("--force", action="store_true")

    sp = sub.add_parser("fetch", help="download boards at their pinned commits")
    board_filters(sp)
    sp.set_defaults(fn=cmd_fetch)

    fixed_help = ("JSON {board id: {\"fix\": [refs], \"free\": [refs]}}: parts to fix or free in "
                  "place-fixed tasks on top of the classifier's choice")
    rules_help = ("design (default): the rules the design states or was drawn to, where the import or a missing project "
                  "left KiCad's defaults; original: the rules as imported")
    sp = sub.add_parser("prepare", help="convert, qualify and build route/place tasks")
    board_filters(sp)
    sp.add_argument("--rules", choices=prepare.RULES, default="design", help=rules_help)
    sp.add_argument("--board-facts", metavar="DIR", help="recorded facts per board, DIR/<id>/{design-rules,pintypes}.json "
                    "(default: the results store's boards, $HASLAM_RESULTS or ~/haslam-baselines)")
    sp.add_argument("--kinds", default=",".join(prepare.TASK_KINDS))
    sp.add_argument("--fixed-overrides", metavar="FILE", help=fixed_help)
    sp.add_argument("--keep-locked", action="store_true",
                    help="route tasks keep locked copper (place tasks always keep locked footprints)")
    sp.set_defaults(fn=cmd_prepare)

    sp = sub.add_parser("prepare-dir", help="build tasks from local board folders (e.g. PCBWorld output)")
    sp.add_argument("--dir", required=True, help="directory with one board per subfolder")
    sp.add_argument("--rules", choices=prepare.RULES, default="design", help=rules_help)
    sp.add_argument("--board-glob", default="*.kicad_pcb",
                    help="board file inside each folder, e.g. processed_v9_guide_v3.kicad_pcb")
    sp.add_argument("--only", help="comma-separated folder names, or @FILE")
    sp.add_argument("--kinds", default=",".join(prepare.TASK_KINDS))
    sp.add_argument("--fixed-overrides", metavar="FILE", help=fixed_help)
    sp.add_argument("--keep-locked", action="store_true")
    sp.add_argument("-j", "--jobs", type=int, default=4)
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(fn=cmd_prepare_dir)

    sp = sub.add_parser("run", help="run an adapter on prepared tasks and score it")
    sp.add_argument("--adapter", help="reference | noop | freerouting | <name> with --command")
    sp.add_argument("--arm", action="append", metavar="SPEC",
                    help="interleaved arm: name=LABEL,adapter=NAME[,probe=NAME][,freerouting=PATH]"
                         "[,passes=N]; repeat to compare built-in adapters board by board in one run")
    sp.add_argument("--command", help="external tool template: {input} {output} {workdir} {kind} {attempt} {timeout}")
    sp.add_argument("--kinds", default="route",
                    help="route, place, joint, place-fixed, joint-fixed (comma-separated)")
    sp.add_argument("-k", type=int, default=1, help="attempts per board (best-of-k)")
    sp.add_argument("--timeout", type=float, default=600, help="seconds per attempt")
    sp.add_argument("-j", "--jobs", type=int, default=1)
    sp.add_argument("--probe", help="router used to score placements, e.g. freerouting, or a name for --probe-command")
    sp.add_argument("--probe-command", metavar="TEMPLATE",
                    help="external router as the probe: a --command template ({input} {output} {workdir} "
                         "{attempt} {timeout}), run as a route method in the sandbox")
    sp.add_argument("--passes", type=int, help="freerouting: fixed -mp instead of the per-attempt schedule")
    sp.add_argument("--freerouting", metavar="PATH",
                    help="Freerouting binary or JAR for the freerouting adapters and the probe "
                         "(default: HASLAM_FREEROUTING or the installed release)")
    sp.add_argument("--label", help="name the adapter in results and reports (e.g. freerouting-fork)")
    sp.add_argument("--only")
    sp.add_argument("--splits", help="e.g. A,B")
    sp.add_argument("--all", action="store_true", help="include boards whose human layout is not clean")
    sp.add_argument("--name", help="run name (reuse to resume)")
    sp.add_argument("--keep-work", action="store_true")
    sp.add_argument("--min-movable", type=int, default=0, metavar="N",
                    help="skip place, joint, place-fixed and joint-fixed tasks with fewer than N "
                         "movable footprints (tasks "
                         "prepared before this field existed are kept)")
    sp.add_argument("--no-sandbox", action="store_true",
                    help="run --command methods unsandboxed (they can then read reference layouts; "
                         "results are marked unsandboxed)")
    sp.add_argument("--sandbox-net", action="store_true", help="give sandboxed methods network access")
    sp.add_argument("--sandbox-ro", action="append", metavar="PATH",
                    help="extra path a sandboxed method may read (repeatable)")
    sp.set_defaults(fn=cmd_run)

    sp = sub.add_parser("rescore", help="score a run's saved outputs again with the current scorer")
    sp.add_argument("run_dirs", nargs="+")
    sp.add_argument("-j", "--jobs", type=int, default=1)
    sp.add_argument("--force", action="store_true", help="rescore attempts already scored by this version")
    sp.set_defaults(fn=cmd_rescore)

    sp = sub.add_parser("tasks", help="qualification yield of prepared tasks")
    sp.add_argument("--write-suite", help="write qualified board ids to this file")
    sp.set_defaults(fn=cmd_tasks)

    sp = sub.add_parser("report", help="summarize one or more runs")
    sp.add_argument("run_dirs", nargs="+")
    sp.add_argument("--out")
    sp.add_argument("--baseline", help="adapter (as labelled in the table) the others are paired against; "
                    "default: the last run's adapter")
    sp.set_defaults(fn=cmd_report)

    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
