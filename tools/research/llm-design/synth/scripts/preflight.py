# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-flight of a board before any layout job is queued (docs/topics/workflow/brief-to-board.md, G2).

Run where the jobs will run, in the haslam venv (PYTHONPATH=<repo>/haslam/src), with the job's environment:

    python preflight.py BOARD.kicad_pcb [--probe] [--json OUT]

Checks, each PASS / FAIL / WARN with the fix:
- env.kicad_cli, env.pcbnew: kicad-cli and KiCad's Python reachable (HASLAM_KICAD_WRAP or HASLAM_KICAD_CLI /
  HASLAM_KICAD_PYTHON); the board's folder visible inside the container (APPTAINER_BIND)
- env.freerouting: the Freerouting build the router uses (HASLAM_BRIDGE_FREEROUTING, else the haslambench pin file)
- board.project: .kicad_pro and .kicad_dru beside the board; `haslam dru-check` passes (KiCad drops a bad
  .kicad_dru silently)
- board.parity: KiCad's schematic parity is 0 (when the schematic is beside the board)
- board.fixed: no DRC error between locked parts or between a locked part and the board edge
- board.footprint: no DRC error among one footprint's own pads (footprint_only: e.g. a mounting hole's annular ring
  under the fab's minimum): no placement, route or outline changes it, so size_search.py stops on it
- board.fab: the project carries a fab profile (FAB_PROFILE) and every board-setup limit, custom fab rule and
  board-file limit is at least the profile's (haslamsynth/fab/*.json)
- board.stackup: the board file has a stackup matching its copper layers (WARN otherwise: haslam's field solver
  and capacitances then assume KiCad's default 1.6 mm FR-4, not the fab's board)
- intent.facts: the board's intent file loads, its facts match the board (brief["facts"]["unmatched"] empty),
  and every commutation cell has V, I and f_sw (WARN when one rests on a class default)
- intent.priors: the parts whose supply draw is a class prior, not a fact (`python -m haslam.intent priors BOARD`;
  SKIP when this haslam has no such command)
- probe (--probe): `haslam place` for 60 s (its "relations: N of M met" line) and `haslam.route.cli route` for
  120 s on a copy, so a rule that blocks routing shows up as `blocked:` lines in minutes, not after a campaign;
  probe.route prints how many connections the probe routed and names each blocked one (pads, net, why);
  probe.place names each unmet relation by origin (requested, design, auto) and WARNs when a requested or design
  relation is unmet; "conflicts" are relations haslam proved cannot all hold, or traded for physics terms
Exit status 0 when nothing FAILs (SKIP and WARN do not fail).
"""
from __future__ import annotations

import argparse
import json
import re
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RESULTS = []



def _guessed_cell_facts(basis):
    """The basis lines of a cell's V, I and f_sw that no intent fact overrides: haslam's own guesses (class
    defaults, part-number rules such as "f_sw = 1 MHz for LMR\\d{5}", name parsing). t_sw stays a class value."""
    keys = {"V": ("V ",), "I": ("I ",), "f_sw": ("f_sw ", "f_sw_Hz ")}
    out = []
    for k, prefixes in keys.items():
        lines = [b for b in basis if b.startswith(prefixes)]
        if lines and not any("from the intent file" in b for b in lines):
            out.extend(b for b in lines if "unknown" not in b)
    return out

def rec(check, status, msg, fix=""):
    RESULTS.append(dict(check=check, status=status, message=msg, fix=fix))
    print(f"{status:4s} {check}: {msg}" + (f"\n     fix: {fix}" if fix and status != "PASS" else ""), flush=True)


def wrap():
    w = os.environ.get("HASLAM_KICAD_WRAP")
    return shlex.split(w) if w else []


def run(cmd, timeout=600, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)


def check_env(board):
    w = wrap()
    cli = [os.environ["HASLAM_KICAD_CLI"]] if os.environ.get("HASLAM_KICAD_CLI") else w + ["kicad-cli"]
    try:
        r = run(cli + ["version"], timeout=120)
        ok = r.returncode == 0
        rec("env.kicad_cli", "PASS" if ok else "FAIL", (r.stdout or r.stderr).strip()[:80] or "no output",
            "source the KiCad environment (HASLAM_KICAD_WRAP) in the job script")
    except Exception as e:  # noqa: BLE001 - reported
        rec("env.kicad_cli", "FAIL", f"{type(e).__name__}: {e}", "source the KiCad environment (HASLAM_KICAD_WRAP)")
    py = shlex.split(os.environ["HASLAM_KICAD_PYTHON"]) if os.environ.get("HASLAM_KICAD_PYTHON") else w + ["python3"]
    probe = f"import pcbnew, os; print(pcbnew.Version(), os.path.isdir({str(board.parent)!r}))"
    try:
        r = run(py + ["-c", probe], timeout=180)
        out = r.stdout.strip().split()
        if r.returncode != 0:
            rec("env.pcbnew", "FAIL", (r.stderr.strip().splitlines() or ["no output"])[-1][:120],
                "set HASLAM_KICAD_WRAP or HASLAM_KICAD_PYTHON")
        elif out[-1:] != ["True"]:
            rec("env.pcbnew", "FAIL", f"KiCad {out[0]} cannot see {board.parent}",
                f"export APPTAINER_BIND to include {board.parent}")
        else:
            rec("env.pcbnew", "PASS", f"KiCad {out[0]}, board folder visible")
    except Exception as e:  # noqa: BLE001
        rec("env.pcbnew", "FAIL", f"{type(e).__name__}: {e}", "set HASLAM_KICAD_WRAP or HASLAM_KICAD_PYTHON")
    fr = os.environ.get("HASLAM_BRIDGE_FREEROUTING")
    pin = Path(os.environ.get("HASLAM_HOME", Path.home() / ".cache" / "haslambench")) / "haslam-freerouting.pin"
    if not fr and pin.exists():
        fr = pin.read_text().strip()
    if fr and Path(fr).exists() and os.access(fr, os.X_OK):
        rec("env.freerouting", "PASS", fr)
    else:
        rec("env.freerouting", "FAIL", f"no runnable Freerouting ({fr or 'unset'})",
            "set HASLAM_BRIDGE_FREEROUTING to the pinned fork build")


def check_project(board):
    pro, dru = board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru")
    if not pro.exists():
        rec("board.project", "FAIL", f"no {pro.name} beside the board", "copy the project file with the board")
        return
    if not dru.exists():
        rec("board.project", "PASS", f"{pro.name}; no .kicad_dru")
        return
    r = run([sys.executable, "-m", "haslam.cli", "dru-check", str(dru)], timeout=900)
    rec("board.project", "PASS" if r.returncode == 0 else "FAIL",
        f"{dru.name}: haslam dru-check rc {r.returncode}" + ("" if r.returncode == 0 else ": " + r.stdout.strip()[-200:]),
        "fix the rule file: KiCad drops a bad .kicad_dru silently")


# DRC error types judged on pads alone. A pad is also the only item of errors about where it stands
# (items_not_allowed in another part's keepout, copper_edge_clearance), which another placement or outline can change.
PAD_TYPES = ("annular_width", "clearance", "drill_out_of_range", "hole_clearance", "hole_to_hole", "holes_co_located",
             "microvia_drill_out_of_range", "padstack", "padstack_invalid", "shorting_items", "solder_mask_bridge")
_PAD_OF = re.compile(r"\bpad\b.* of (\S+?)(?: on .+)?$", re.I)


def footprint_only(v):
    """The reference of the footprint whose own pads alone break the rule of DRC violation v ('PTH pad [<no net>] of
    J2', 'Pad 1 [VIN] of U1 on F.Cu'), else None."""
    ms = [_PAD_OF.search(it.get("description", "").strip()) for it in v.get("items") or []]
    refs = {m and m.group(1) for m in ms}
    ref = refs.pop() if len(refs) == 1 else None
    own_keepout = v.get("type") == "items_not_allowed" and f"(keepout area of {ref})" in v.get("description", "")
    return ref if v.get("type") in PAD_TYPES or own_keepout else None


def check_drc(board):
    w = wrap()
    cli = [os.environ["HASLAM_KICAD_CLI"]] if os.environ.get("HASLAM_KICAD_CLI") else w + ["kicad-cli"]
    with tempfile.TemporaryDirectory(dir=board.parent) as td:
        out = Path(td) / "drc.json"
        sch = board.with_suffix(".kicad_sch").exists()
        cmd = cli + ["pcb", "drc", "--format", "json", "-o", str(out)] + (["--schematic-parity"] if sch else [])
        try:
            run(cmd + [str(board)], timeout=1800)
            rep = json.loads(out.read_text())
        except Exception as e:  # noqa: BLE001
            rec("board.drc", "FAIL", f"DRC did not run: {type(e).__name__}: {e}", "see env.kicad_cli")
            return
    if sch:
        n = len(rep.get("schematic_parity") or [])
        rec("board.parity", "PASS" if n == 0 else "FAIL", f"{n} schematic parity issues",
            "rebuild the board from the schematic (sch_to_board.py)")
    from haslam.board.kicad_file import load
    b = load(board)
    locked = {fp.ref for fp in b.footprints if getattr(fp, "locked", False)}
    bad, own = [], []
    text = lambda v: f"{v['type']}: {'; '.join(it.get('description', '')[:60] for it in v['items'])}"
    for v in rep.get("violations") or []:
        if v.get("severity") != "error":
            continue
        if footprint_only(v):
            own.append(text(v))
            continue
        refs = set()
        for it in v.get("items") or []:
            d = it.get("description", "")
            refs |= {r for r in locked if f" of {r}" in d or f"Footprint {r}" in d or d.endswith(f" {r}")}
        others = [it for it in v.get("items") or [] if not any(r in it.get("description", "") for r in locked)]
        edge = any("Edge.Cuts" in it.get("description", "") for it in others)
        if refs and (not others or edge):
            bad.append(text(v))
    rec("board.footprint", "PASS" if not own else "FAIL",
        f"{len(own)} DRC errors within one footprint" + (": " + " | ".join(own[:4]) if own else ""),
        "give the part a footprint that meets the board's rules, or the fab profile that allows this one")
    rec("board.fixed", "PASS" if not bad else "FAIL",
        f"{len(bad)} DRC errors among locked parts and the edge" + (": " + " | ".join(bad[:4]) if bad else ""),
        "move the fixed parts in board.json (edge clearance, courtyards, keepouts)")


def check_stackup(board):
    from haslam.board.kicad_file import load
    b = load(board)
    st = b.stackup
    desc = (f"{st.source}: {' / '.join(f'{c} {t * 1000:g} um' for c, t in zip(st.copper, st.cu_thickness))}, "
            f"gaps {[round(g, 3) for g in st.gaps]} mm, er {[round(e, 2) for e in st.er]}, total {st.thickness:g} mm")
    rec("board.stackup", "PASS" if st.source == "file" else "WARN", desc,
        "" if st.source == "file" else "write the fab's stackup into the board (sch_to_board.py does: board.json 'stackup')")


FAB_DIR = Path(__file__).resolve().parents[1] / "src" / "haslamsynth" / "fab"


def check_fab(board):
    """The board's limits against its fab profile: without one, DRC checks KiCad's defaults, not the fab's."""
    pro = board.with_suffix(".kicad_pro")
    try:
        p = json.loads(pro.read_text())
    except (OSError, ValueError):
        rec("board.fab", "FAIL", f"cannot read {pro.name}", "copy the project file with the board")
        return
    name = p.get("text_variables", {}).get("FAB_PROFILE")
    if not name or not (FAB_DIR / f"{name}.json").exists():
        rec("board.fab", "FAIL", "no fab profile (FAB_PROFILE) in the project: DRC would check KiCad's defaults",
            "set d.board(fab=...) and rebuild (haslamsynth/fab/*.json)")
        return
    prof = json.loads((FAB_DIR / f"{name}.json").read_text())
    rules = p.get("board", {}).get("design_settings", {}).get("rules", {})
    bad = [f"{k} {rules.get(k)} < {v[0]}" for k, v in prof.get("board", {}).items()
           if rules.get(k) is None or rules[k] + 1e-9 < v[0]]
    dru = board.with_suffix(".kicad_dru")
    text = dru.read_text() if dru.exists() else ""
    missing = [k for k in prof.get("dru", {}) if f'"FAB:{k}"' not in text]
    m = re.search(r"\(solder_mask_min_width ([0-9.]+)\)", board.read_text())
    want = prof.get("board_file", {}).get("solder_mask_min_width", [None])[0]
    if want is not None and (not m or float(m.group(1)) + 1e-9 < want):
        bad.append(f"solder_mask_min_width {m.group(1) if m else None} < {want}")
    rec("board.fab", "PASS" if not bad and not missing else "FAIL",
        f"{name}: {len(prof.get('board', {}))} setup limits, {len(prof.get('dru', {}))} rules"
        + (f"; below profile: {', '.join(bad)}" if bad else "") + (f"; missing rules: {', '.join(missing)}" if missing else ""),
        "rebuild with haslamsynth and re-run sch_to_board.py")


def check_intent(board):
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.intent import facts as F
    try:
        doc, path = F.for_board(board)
    except Exception as e:  # noqa: BLE001
        rec("intent.facts", "FAIL", f"the intent file does not load: {e}", "fix it (haslamsynth reports the same)")
        return
    br = B.build(load(board))
    if doc is None:
        rec("intent.facts", "WARN", "no intent file beside the board: the physics runs on class defaults",
            "write <slug>.haslam_intent.json (haslamsynth d.haslam...)")
    else:
        un = (br.get("facts") or {}).get("unmatched") or []
        rec("intent.facts", "PASS" if not un else "FAIL",
            f"{path.name}: {len((br.get('facts') or {}).get('applied') or [])} values applied, {len(un)} unmatched"
            + (": " + "; ".join(un[:4]) if un else ""), "rename to the board's nets, parts and cells")
    weak = []
    for s in br.get("structures") or []:
        if s.get("kind") != "commutation_cell":
            continue
        ex = s.get("excite") or {}
        miss = [k for k in ("V", "I", "f_sw_Hz") if not ex.get(k)]
        guessed = _guessed_cell_facts(ex.get("basis") or [])
        if miss or guessed:
            weak.append(f"{s['id']}: {'missing ' + ','.join(miss) if miss else ''} {'; '.join(guessed)}".strip())
    rec("intent.cells", "PASS" if not weak else "WARN",
        f"{len([s for s in br.get('structures') or [] if s.get('kind') == 'commutation_cell'])} cells"
        + (": " + " | ".join(weak) if weak else ", all with V, I and f_sw"),
        "state them as cell or part facts")


def open_connections(board):
    """KiCad's unconnected-item count of `board` after a zone refill (its project files beside it); None when the
    DRC does not run."""
    w = wrap()
    cli = [os.environ["HASLAM_KICAD_CLI"]] if os.environ.get("HASLAM_KICAD_CLI") else w + ["kicad-cli"]
    out = board.with_name(board.stem + "-drc.json")
    try:
        run(cli + ["pcb", "drc", "--format", "json", "--severity-all", "--refill-zones", "-o", str(out), str(board)],
            timeout=1800)
        return len(json.loads(out.read_text()).get("unconnected_items") or [])
    except Exception:  # noqa: BLE001 - reported as unknown
        return None


def probe(board):
    wd = Path(tempfile.mkdtemp(prefix="preflight-probe-", dir=board.parent))
    try:
        # every stage's board keeps the input's name in its own folder, with the project files beside it: haslam
        # and KiCad find .kicad_pro/.kicad_dru/.haslam_intent.json by stem (a placed.kicad_pcb ran on defaults)
        src, placed, routed = (wd / d / board.name for d in ("in", "placed", "routed"))
        for b in (src, placed, routed):
            b.parent.mkdir()
            for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
                if board.with_suffix(ext).exists():
                    shutil.copy2(board.with_suffix(ext), b.with_suffix(ext))
            if (board.parent / "fp-lib-table").exists():
                shutil.copy2(board.parent / "fp-lib-table", b.parent / "fp-lib-table")
        shutil.copy2(board, src)
        env = dict(os.environ, HASLAM_WORKERS="1", OMP_NUM_THREADS="1")     # a probe, not a job: one core
        started = time.monotonic()
        r = run([sys.executable, "-m", "haslam.cli", "place", str(src), str(placed), "--time", "60"], timeout=900, env=env)
        elapsed = time.monotonic() - started
        if r.returncode != 0 or not placed.exists():
            rec("probe.place", "FAIL", (r.stdout + r.stderr).strip().splitlines()[-1][:160] if r.stdout + r.stderr
                else "no output", "read the placer's report")
            return
        rel = next((ln.split("relations:", 1)[1].strip() for ln in (r.stdout + r.stderr).splitlines()
                    if "relations:" in ln), None)
        side = _load(Path(str(placed) + ".haslam.json"))
        status, msg = relations_verdict(rel, _load(board.with_suffix(".haslam_intent.json")), side)
        rec("probe.place", status, f"placed in {elapsed:.1f} s (60 s requested)" + (f"; {msg}" if msg else ""),
            "a relation that restates a requirement and stays unmet in a 60 s probe needs room or a different "
            "relation: read the conflicts above, then `haslam place` for longer (S6b smoke) before the campaign")
        total = open_connections(placed)
        t0 = time.monotonic()
        r = run([sys.executable, "-m", "haslam.route.cli", "route", str(placed), str(routed), "--time", "120"],
                timeout=1800, env=env)
        secs = time.monotonic() - t0
        if r.returncode or not routed.is_file():
            reason = (r.stderr or r.stdout).strip().splitlines()
            rec("probe.route", "FAIL",
                f"router exited {r.returncode} in {secs:.1f} s: " +
                (reason[-1][:180] if reason else "no routed board"),
                "inspect the router report and environment")
            return
        lines = [ln for ln in (r.stdout + r.stderr).splitlines() if "blocked:" in ln]
        rules = [ln for ln in lines if "congestion" not in ln and "connections the rules block" not in ln]
        summ = next((ln for ln in lines if "connections the rules block" in ln), None)
        left = open_connections(routed) if routed.exists() else None
        rec("probe.route", "WARN" if rules or total is None or left is None else "PASS",
            probe_line(total, left, secs, summ.split("blocked:", 1)[-1].strip()[:160] if summ else None,
                       blocked_names(lines))
            + ("".join("\n     " + ln.split("blocked:", 1)[-1].strip()[:180] for ln in rules[:8])),
            "a rule-blocked connection is a rule to fix before the campaign")
    finally:
        shutil.rmtree(wd, ignore_errors=True)


def check_priors(board):
    """intent.priors: parts whose supply draw or heat is a class prior, not a stated fact (FRICTION F36: a 2 uA
    I2C switch scored as a 10 mA core became the board's hottest part). Runs `python -m haslam.intent priors
    BOARD --json` (a list of {ref, kind, subtype, items: [{what, basis, fix}]}; [] when every part is stated);
    skipped, not failed, while that command does not exist in the haslam checkout."""
    r = run([sys.executable, "-m", "haslam.intent", "priors", str(board), "--json"], timeout=900)
    err = r.stderr.strip()
    if r.returncode != 0 and ("invalid choice" in err or "No module named" in err):
        rec("intent.priors", "SKIP", "haslam.intent has no 'priors' command in this checkout")
        return
    if r.returncode != 0:
        rec("intent.priors", "WARN", f"haslam.intent priors exit {r.returncode}: "
            + ((err.splitlines() or ["no output"])[-1][:160]), "run it by hand: python -m haslam.intent priors BOARD")
        return
    try:
        doc = json.loads(r.stdout)
        items = doc.get("parts", doc) if isinstance(doc, dict) else doc
        lines = []
        for x in items:
            if isinstance(x, str):
                lines.append(x)
                continue
            what = "; ".join(f"{i.get('what', '')} ({i.get('basis', 'class prior')})"[:70] for i in x.get("items") or [])
            fix = sorted({i.get("fix") for i in x.get("items") or [] if i.get("fix")})
            lines.append(f"{x.get('ref')}: {what}" + (f" -> state {', '.join(fix)}" if fix else ""))
    except ValueError:      # an older CLI without --json: its own lines, less the closing count
        lines = [ln.strip() for ln in r.stdout.splitlines()
                 if ln.strip() and not re.match(r"^\d+ part\(s\) on class priors", ln.strip())]
    rec("intent.priors", "PASS" if not lines else "WARN",
        "every part's draw is stated" if not lines else f"{len(lines)} parts on class priors:"
        + "".join("\n     " + ln[:160] for ln in lines[:12]) + ("\n     ..." if len(lines) > 12 else ""),
        "state their supply current (part-card haslam=, or d.haslam.part(REF, I_A=...)) so physics prices facts")


def probe_line(total, left, secs, blocked, names=None):
    """'routed N/M connections in T s; blocked: ...: <pads> <net> (rule), ...' (FRICTION.md #25: the old line printed
    the diagnosis's own seconds, which read like the probe's time, and no routed count; the dcdc-50v-buck test: it named no
    blocked connection). M is KiCad's unconnected count of the placed board, N what routing removed from it."""
    if total is None or left is None:
        head = f"route ran {secs:.0f} s (connection counts unavailable: DRC did not run or no routed board)"
    else:
        head = f"routed {max(total - left, 0)}/{total} connections in {secs:.0f} s"
    shown = ", ".join(names[:6]) + (f", +{len(names) - 6} more" if len(names) > 6 else "") if names else ""
    return (head + f"; blocked: {blocked or 'nothing (no connection left open, or no diagnosis line)'}"
            + (f": {shown}" if shown else ""))


def blocked_names(lines):
    """'<pads> <net> (rule|congestion|...)' of each per-connection line of haslam.route.blocked ('blocked: U1.2
    /BUCK/EN: clearance to pad ...'), in order; the count line is skipped."""
    out = []
    for ln in lines:
        body = ln.split("blocked:", 1)[-1].strip()
        if "connections the rules block" in body or body.startswith("diagnosis failed") or ": " not in body:
            continue
        who, what = body.split(": ", 1)
        kind = ("congestion" if what.startswith("congestion") else "fixed copper" if "input's own copper" in what
                else "geometry" if what.startswith("no path") else "rule")
        out.append(f"{who} ({kind})")
    return out


def _load(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return None


CONFLICTS = ("conflicts = relations haslam proved cannot all hold on this board (before placing: e.g. more parts "
             "asked `tight` to one pin than fit around it) or traded away for the physics place terms "
             "(relations_vs_physics)")


def relations_verdict(rel, intent, report=None):
    """(PASS|WARN, message) of the probe placement's relations line ('4 of 5 met; unmet [...]; conflicts [...]').
    Each unmet relation is named with where it came from in the intent: requested (restates a requirement), design
    (the designer's), auto (the build's decoupling nears). WARN when a requested or design relation is unmet
    (2026-12-05 tests: PASS with 0 of 5 met). Conflicts are explained, with haslam's reason from the placement
    report's relation_conflict hazards when it wrote one."""
    if not rel:
        return "PASS", ""
    unmet = _ids(rel, "unmet")
    conflicts = _ids(rel, "conflicts")
    by = {r.get("id"): r for r in (intent or {}).get("relations") or [] if isinstance(r, dict)}

    def origin(i):
        r = by.get(i) or {}
        return "requested" if r.get("requested") else (r.get("source") or "unknown")
    groups = {}
    for i in unmet:
        groups.setdefault(origin(i), []).append(i)
    head = rel.split(";", 1)[0].strip()
    msg = f"relations: {head}" + "".join(f"; unmet {k} {v}" for k, v in sorted(groups.items()))
    if conflicts:
        why = {}
        for h in (report or {}).get("hazards") or []:
            if h.get("code") == "relation_conflict":
                m = re.match(r"relation (\S+) \([^)]*\) conflicts: (.*)", h.get("message", ""))
                if m:
                    why[m.group(1)] = m.group(2)
        msg += f"; conflicts {conflicts} ({CONFLICTS})" + "".join(
            f"\n     {i}: {why[i][:200]}" for i in conflicts if i in why)
    bad = [i for i in unmet if origin(i) in ("requested", "design")]
    return ("WARN" if bad else "PASS"), msg


def _ids(line, key):
    m = re.search(key + r" \[([^\]]*)\]", line)
    return re.findall(r"'([^']+)'", m.group(1)) if m else []


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--probe", action="store_true", help="a 3-minute place and route probe")
    ap.add_argument("--json", help="write the results here")
    a = ap.parse_args(argv)
    board = Path(a.board).resolve()
    check_env(board)
    check_project(board)
    check_drc(board)
    check_stackup(board)
    check_fab(board)
    check_intent(board)
    check_priors(board)
    if a.probe:
        probe(board)
    fails = [r for r in RESULTS if r["status"] == "FAIL"]
    print(f"preflight: {len(fails)} FAIL, {len([r for r in RESULTS if r['status'] == 'WARN'])} WARN, "
          f"{len([r for r in RESULTS if r['status'] == 'PASS'])} PASS")
    if a.json:
        Path(a.json).write_text(json.dumps(RESULTS, indent=1))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
