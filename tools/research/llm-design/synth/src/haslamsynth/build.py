# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build pipeline: load design.py → checks → schematic/project/intent/BOM → KiCad validation."""
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import dru
from .checks import Checker, Finding, summarize
from .emit import netlist as nl
from .emit.kicad_sch import SchematicWriter
from .emit.project import NetClasses, dru_text, write_project
from .emit.report import bom_csv, report_md
from .ir import Design
from .kicadlib import FootprintLibs, SymbolLibs, footprint_dir, symbol_dir

# ERC types that reflect this machine's library configuration, not the design
ENV_ERC = {"lib_symbol_issues", "lib_symbol_mismatch", "footprint_link_issues"}


def load_design(path):
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location(f"haslamsynth_design_{path.parent.name.replace('-', '_')}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(path.parent))
    if not hasattr(mod, "build"):
        raise SystemExit(f"{path}: define build() -> haslamsynth.Design")
    d = mod.build()
    if not isinstance(d, Design):
        raise SystemExit(f"{path}: build() returned {type(d).__name__}, not Design")
    return d


def kicad_cli():
    v = os.environ.get("HASLAM_KICAD_CLI")
    if v:
        return shlex.split(v)
    wrap = os.environ.get("HASLAM_KICAD_WRAP")
    if wrap:
        return [*shlex.split(wrap), "kicad-cli"]
    p = shutil.which("kicad-cli")
    return [p] if p else None


def _env():
    env = dict(os.environ)
    sd, fd = symbol_dir(), footprint_dir()
    if sd:
        env.setdefault("KICAD10_SYMBOL_DIR", str(sd))
    if fd:
        env.setdefault("KICAD10_FOOTPRINT_DIR", str(fd))
    return env


def run_kicad(design, outdir, netclasses):
    cli = kicad_cli()
    if not cli:
        return {"ran": False, "reason": "kicad-cli not found"}
    res = {"ran": True}
    ver = subprocess.run([*cli, "version"], capture_output=True, text=True)
    res["version"] = ver.stdout.strip()
    sch = outdir / f"{design.slug}.kicad_sch"
    erc_json = outdir / "erc.json"
    p = subprocess.run([*cli, "sch", "erc", "--format", "json", "--severity-all", "-o", str(erc_json), str(sch)],
                       capture_output=True, text=True, env=_env(), cwd=outdir)
    items = []
    if erc_json.exists():
        data = json.loads(erc_json.read_text())
        for sheet in data.get("sheets", []):
            for v in sheet.get("violations", []):
                items.append({"sheet": sheet.get("path"), "severity": v["severity"], "type": v["type"],
                              "description": v["description"],
                              "items": [i.get("description", "") for i in v.get("items", [])]})
        # stable output: drop the timestamp and absolute paths
        data.pop("date", None)
        data["source"] = sch.name
        erc_json.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    else:
        res["erc_error"] = p.stderr.strip() or p.stdout.strip()
    res["erc_items"] = items
    errs = [i for i in items if i["severity"] == "error" and i["type"] not in ENV_ERC]
    warns = [i for i in items if i["severity"] != "error" and i["type"] not in ENV_ERC]
    res["erc_summary"] = (f"{len(errs)} errors, {len(warns)} warnings" if erc_json.exists()
                          else f"failed: {res.get('erc_error', '')[:200]}")
    res["netlist_problems"] = parity(cli, sch, design, netclasses)
    res["dru"] = lint_dru(cli, outdir, design, netclasses)
    prl = outdir / f"{design.slug}.kicad_prl"
    if prl.exists():
        prl.unlink()          # per-user view state written by kicad-cli
    return res


def parity(cli, sch, design, netclasses, blocks=None):
    """Export KiCad's netlist for `sch` and compare it with the IR (empty list = identical)."""
    xml = sch.with_suffix(".net.xml")
    p = subprocess.run([*cli, "sch", "export", "netlist", "--format", "kicadxml", "-o", str(xml), str(sch)],
                       capture_output=True, text=True, env=_env(), cwd=sch.parent)
    if not xml.exists():
        return [f"netlist export failed: {p.stderr.strip()[:300]}"]
    probs = nl.compare(design, xml, blocks) + nl.netclass_mismatches(xml, netclasses)
    xml.unlink()              # derived and timestamped; netlist.json is the committed form
    prl = sch.with_suffix(".kicad_prl")
    if prl.exists():
        prl.unlink()
    return probs


def lint_dru(cli, outdir, design, netclasses):
    """Lint the emitted .kicad_dru: haslamsynth's own grammar and net-class check, then haslam's
    `dru_check` (docs/topics/kicad/kicad-cli.md). kicad-cli 10.0.7 drops the whole file on
    any parse error without a message and exits 0, so a DRC run proves nothing; dru_check's
    KiCad pass appends a sentinel rule and checks that its violation appears."""
    text = (outdir / f"{design.slug}.kicad_dru").read_text()
    return dru_verdict(text, cli, set(netclasses.classes) | {"Default"})


def dru_verdict(text, cli, classes, kicad=True):
    """'ok', 'ok (...)' when a pass was skipped, or 'FAIL: ...' (KiCad would drop the file)."""
    probs = dru.lint(text, classes)
    if probs:
        return "FAIL: " + "; ".join(probs[:5])
    try:
        from haslam.board import dru_check
    except ImportError:
        return "ok (haslamsynth lint only; haslam.board.dru_check not importable, so KiCad's parser was not asked)"
    errs = [i for i in dru_check.static_check(text) if i.severity == "error"]
    if errs:
        return "FAIL: " + "; ".join(str(i) for i in errs[:5])
    if not kicad or not cli:
        return "ok (static checks only; KiCad's parser was not asked)"
    try:
        res = dru_check.kicad_check(text, cli=cli)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        return f"FAIL: haslam dru-check could not run kicad-cli: {e}"
    if not res.accepted:
        who = ", ".join(f"{n} (line {ln})" for n, ln in res.culprits) or "a form outside the rules"
        return f"FAIL: KiCad {res.version} drops this file; rejected: {who}"
    return "ok"


MPN_HISTORY = "mpn_history.json"     # out/: every MPN an earlier build of this design used (stale_mentions)


def mpn_cores(mpn):
    """(short, long) family names of an MPN as notes write it: letters then digits (LTC3115EFE-1#PBF -> LTC3115),
    and with one more letter-digits group (STM32G071KBT6 -> STM32G071). None where under 5 characters."""
    m = re.match(r"([A-Za-z]{1,6}\d{2,})((?:[A-Za-z]\d+)?)", mpn or "")
    if not m:
        return None, None
    short, long_ = m.group(1), m.group(1) + m.group(2)
    return (short if len(short) >= 5 else None), (long_ if len(long_) >= 5 else None)


def stale_mentions(d, design_dir, outdir):
    """`part.stale_mention` warnings: an MPN that an earlier build of this design used, which no part uses now,
    still named in design.py or DESIGN.md (a swapped part whose notes, calcs, requirements or waivers were not
    re-reviewed: obd-solar FRICTION #43, #53). The history is out/mpn_history.json; parts.py is not searched
    (an unused card may stay there). Waive an intended mention (a design history paragraph) with d.waive."""
    hist_path = Path(outdir) / MPN_HISTORY
    try:
        hist = set(json.loads(hist_path.read_text()))
    except (OSError, ValueError):
        hist = set()
    now = {p.defn.mpn for p in d.all_parts() if p.defn.mpn}
    now_cores = {c for m in now for c in mpn_cores(m)} - {None}
    try:
        hist_path.write_text(json.dumps(sorted(hist | now), indent=1) + "\n")
    except OSError:
        pass
    gone = {}
    for m in sorted(hist - now):
        short, long_ = mpn_cores(m)
        core = short if short and short not in now_cores else long_ if long_ and long_ not in now_cores else None
        if core:
            gone[m] = core
    out = []
    for name in ("design.py", "DESIGN.md"):
        f = Path(design_dir) / name
        if not gone or not f.exists():
            continue
        for i, line in enumerate(f.read_text().splitlines(), 1):
            for m, core in gone.items():
                if re.search(rf"(?<![A-Za-z0-9]){re.escape(core)}", line):
                    out.append(Finding("part.stale_mention", "warning",
                                       f"{name}:{i} names {core}, which an earlier build used ({m}) and no part uses "
                                       f"now: re-review it after the part swap ({line.strip()[:80]})", [m]))
    return out


def build(design_path, outdir=None, use_kicad=True, date=None):
    d = load_design(design_path) if not isinstance(design_path, Design) else design_path
    outdir = Path(outdir) if outdir else Path(design_path).resolve().parent / "out"
    outdir.mkdir(parents=True, exist_ok=True)
    sd, fd = symbol_dir(), footprint_dir()
    symlibs = SymbolLibs([sd]) if sd else None
    local_fp = [Path(design_path).resolve().parent / "footprints"] if not isinstance(design_path, Design) else []
    fplibs = FootprintLibs(fd, local=local_fp) if fd else None
    d.libs = (symlibs, fplibs) if symlibs else None
    checker = Checker(d, symlibs, fplibs)
    findings = checker.run()
    fatal = [f for f in findings if f.check in ("lib.symbol_missing",) and not f.waived_by]
    # LCSC numbers of the generic passives from designs/<slug>/jlc.json (`haslamsynth jlc`; no network here)
    if not isinstance(design_path, Design):
        from . import jlc
        left = jlc.apply(d, Path(design_path).resolve().parent / "jlc.json")
        if left:
            findings.append(Finding("bom.no_lcsc", "warning",
                                    f"{len(left)} generic parts without an LCSC number (run `haslamsynth jlc`): "
                                    + ", ".join(r for r, _ in left[:12]) + (" ..." if len(left) > 12 else "")))
        # every other assembled part without one too: a generic LED card passed build and jlc and was found only in
        # the fab BOM, where JLC would have left it unplaced (the dcdc-50v-buck test, 2026-12-05)
        generic = {r for r, _ in left}
        by_card = {}
        for p in d.all_parts():
            if p.on_board and p.defn.in_bom and not p.dnp and p.ref and p.ref not in generic and not jlc.lcsc_of(p):
                by_card.setdefault(p.defn.mpn or p.value or p.defn.footprint or "?", []).append(p.ref)
        for card, refs in sorted(by_card.items()):
            findings.append(Finding("bom.no_lcsc", "warning",
                                    f"{', '.join(refs[:8])}{' ...' if len(refs) > 8 else ''} ({card}): in the BOM with no "
                                    f"LCSC number, so JLC assembly leaves it unplaced; put LCSC= on the part card "
                                    f"(`haslamsynth jlc --search`), mark it dnp=True, or waive it as hand-fitted",
                                    refs))
        # stock vs parts per board x quantity, and setup fees, from the same cache (FRICTION F6, F44)
        jlc.stock_findings(d, Path(design_path).resolve().parent / "jlc.json",
                           lambda chk, sev, msg, objs=(): findings.append(Finding(chk, sev, msg, list(objs))))
    # fab minimums from the finest pitch when the design leaves them unset (haslamsynth.layout)
    from . import layout as LY
    if d.board_spec is not None and fplibs:
        t, c, why = LY.board_minimums(d, fplibs)
        if not (d.board_spec.min_track_mm and d.board_spec.min_clearance_mm):
            d.board_spec.min_track_mm = d.board_spec.min_track_mm or t
            d.board_spec.min_clearance_mm = d.board_spec.min_clearance_mm or c
            findings.append(Finding("layout.fab_minimums", "info",
                                    f"board minimums track {t:g} mm, clearance {c:g} mm ({why})"))
    from . import fab as FAB
    for bs in d.boards.values():
        problem = FAB.for_board(bs)[1]
        if problem:
            findings.append(Finding("layout.fab_profile", "error", problem))
    prof = FAB.for_board(d.board_spec)[0]
    if prof:
        br = FAB.board_rules(prof)
        for attr, key in (("min_track_mm", "min_track_width"), ("min_clearance_mm", "min_clearance")):
            v = getattr(d.board_spec, attr)
            if v is not None and v < br.get(key, 0):
                findings.append(Finding("layout.fab_profile", "error",
                                        f"board {attr} {v:g} mm is below fab profile {prof['name']} {key} "
                                        f"{br[key]:g} mm ({prof['board'][key][1]})"))
        findings.append(Finding("layout.fab_profile", "info",
                                f"fab profile {prof['name']}: {len(br)} board-setup limits and "
                                f"{len(prof.get('dru', {}))} custom rules written ({prof.get('source', '')})"))
    from . import impedance
    hand = Path(design_path).resolve().parent / "board.json" if not isinstance(design_path, Design) else None
    pairs = impedance.Pairs(d, json.loads(hand.read_text()) if hand and hand.exists() else None, fplibs)
    netclasses = NetClasses(d, checker, pairs).build()
    pairs.findings(netclasses, lambda chk, sev, msg, objs=(): findings.append(Finding(chk, sev, msg, list(objs))))
    dru_info = {}
    dru_body = dru_text(d, netclasses, dru_info)
    if fplibs:
        LY.check(d, fplibs, netclasses, dru_info.get("pair_mm", {}), set(dru_info.get("bridging", [])),
                 lambda chk, sev, msg, objs=(): findings.append(Finding(chk, sev, msg, list(objs))),
                 pair_v=dru_info.get("pair_v"))
        checker.findings = findings
        checker.apply_waivers()
        findings = checker.findings
    kicad = {"ran": False, "reason": "not requested"}
    if symlibs and not fatal:
        writer = SchematicWriter(d, symlibs, title_date=date)
        writer.write(outdir)
        write_project(outdir, d, writer.st, netclasses, fplibs=fplibs)
        (outdir / f"{d.slug}.kicad_dru").write_text(dru_body)
        if use_kicad:
            kicad = run_kicad(d, outdir, netclasses)
            for item in kicad.get("erc_items", []):
                if item["type"] in ENV_ERC:
                    continue
                sev = "error" if item["severity"] == "error" else "warning"
                findings.append(Finding(f"kicad.erc.{item['type']}", sev, f"{item['description']}: {'; '.join(item['items'])}",
                                        [item.get("sheet") or ""]))
            for prob in kicad.get("netlist_problems", []):
                findings.append(Finding("kicad.netlist_roundtrip", "error", prob))
            if str(kicad.get("dru", "")).startswith("FAIL"):
                findings.append(Finding("kicad.dru_parse", "error", kicad["dru"]))
            checker.findings = findings
            checker.apply_waivers()
        boards = d.board_names()
        if len(boards) > 1:
            kicad["boards"] = {}
            for name in boards:
                blocks = [b for b in d.blocks if b.board_name == name]
                sub, slug = outdir / f"board-{name}", f"{d.slug}-{name}"
                w = SchematicWriter(d, symlibs, title_date=date, blocks=blocks, slug=slug, board=name)
                w.write(sub)
                write_project(sub, d, w.st, netclasses, slug=slug, parts=[p for b in blocks for p in b.parts],
                              fplibs=fplibs, board=name)
                (sub / f"{slug}.kicad_dru").write_text(dru_text(d, netclasses, board=name))
                if use_kicad and kicad.get("ran"):
                    probs = parity(kicad_cli(), sub / f"{slug}.kicad_sch", d, netclasses, blocks)
                    kicad["boards"][name] = probs
                    for prob in probs:
                        findings.append(Finding("kicad.netlist_roundtrip", "error", f"board {name}: {prob}"))
            checker.findings = findings
            checker.apply_waivers()
    elif not symlibs:
        kicad = {"ran": False, "reason": "KiCad symbol libraries not found; schematic not written"}
    else:
        kicad = {"ran": False, "reason": "missing symbols; schematic not written"}
    # board geometry, one source: d.board + d.place.fixed (merged with a hand board.json, which must agree) ->
    # out/board.json, what sch_to_board.py builds the board from (haslamsynth.boardgeom)
    from . import boardgeom
    add = lambda chk, sev, msg, objs=(): findings.append(Finding(chk, sev, msg, list(objs)))
    design_dir = Path(design_path).resolve().parent if not isinstance(design_path, Design) else None
    geometry = boardgeom.write(d, design_dir, outdir, add, fplibs)
    boardgeom.check_regions(d, geometry, add)
    boardgeom.check_ground_pour(d, geometry, add)
    from .boardcheck import check_measures
    check_measures(d, geometry, add)
    if fplibs:
        LY.check_footprint_holes(d, fplibs, add)
    if not d.haslam.empty():
        # the operating intent haslam reads beside the board (haslam.intent.facts): <slug>.haslam_intent.json
        from .haslam_intent import haslam_available
        rows = d.haslam.relations(geometry)[0]
        if fplibs:
            outline = geometry.get("outline") or ((d.board_spec.width_mm, d.board_spec.height_mm)
                                                  if d.board_spec and d.board_spec.width_mm else None)
            fixed = geometry.get("fixed")
            if fixed and outline:
                # edge-anchored entries ({"edge", "along", "inset"}) carry no x/y until resolved for an outline
                fixed = LY._board_spec().resolve(dict(geometry, outline=list(outline))).get("fixed")
            rows = LY.check_relations(d, fplibs, rows, add, fixed=fixed, outline=outline)
        doc, problems = d.haslam.document(relations=rows)
        (outdir / f"{d.slug}.haslam_intent.json").write_text(json.dumps(doc, indent=1) + "\n")
        for prob in problems:
            findings.append(Finding("haslam_intent.invalid", "error", prob))
        for chk, msg, objs in d.haslam.warnings():
            findings.append(Finding(chk, "warning", msg, list(objs)))
        unused = {}
        for r, why in d.haslam.relations(geometry)[1]:
            unused.setdefault((r["kind"], why), []).append(r)
        for (kind, why), rs in sorted(unused.items()):
            findings.append(Finding("haslam_intent.relation_unused", "warning",
                                    f"{len(rs)} d.place.{kind} relation(s) not written for haslam: {why}",
                                    [str(r.get("a") or r.get("obj") or r.get("block") or r.get("members") or "")
                                     for r in rs][:8]))
        if not haslam_available():
            findings.append(Finding("haslam_intent.unchecked", "warning", "haslam is not importable (put haslam/src on "
                                    "PYTHONPATH): the intent file was checked by haslamsynth only"))
    if not isinstance(design_path, Design):
        findings += stale_mentions(d, Path(design_path).resolve().parent, outdir)
    checker.findings = findings
    checker.apply_waivers(final=True)
    findings = checker.findings
    (outdir / "netlist.json").write_text(json.dumps(nl.ir_netlist(d), indent=1) + "\n")
    stale = outdir / "intent.yaml"          # retired (pcb-intent/0.2, read by nothing): relations are in the haslam intent
    if stale.exists():
        stale.unlink()
    (outdir / "bom.csv").write_text(bom_csv(d))
    s = summarize(findings)
    status = {"ok": s["error"] == 0, **s,
              "blocking_questions": [q.id for q in d.questions if q.blocking and not q.answer]}
    (outdir / "findings.json").write_text(json.dumps(
        {"status": status, "findings": [f.as_dict() for f in findings]}, indent=1) + "\n")
    (outdir / "report.md").write_text(report_md(d, findings, kicad, status))
    return d, findings, status, kicad
