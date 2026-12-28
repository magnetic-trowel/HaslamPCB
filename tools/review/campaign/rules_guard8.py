# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise project and custom-rule preconditions through the installed CLI.

Run with an absolute path to an offline venv Python, the kit's example
folder and a fresh output folder. Optional native checks need the R8
archive, trusted host script and trusted local KiCad 10 executable.

  python rules_guard8.py "$REVIEW" "$KIT/example" "$OUT"
  python rules_guard8.py "$REVIEW" "$KIT/example" "$OTHER_OUT" \
      --archive "$D/editorR8" --host "$KIT/tools/review/review_trials.py" \
      --cli "$HASLAM_KICAD_CLI"

On the pinned analog1-211 files the valid cap produced 41 native
track-width errors under both kits. Losing the final parenthesis let
0.5.7 select trial-01. Review 0.5.8 stopped before issuing a proposal.
The exit status is nonzero if any control fails. See summary.json.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

from fixtures8 import read,save,sha
from runtime8 import invoke


PRO = '{"board":{"design_settings":{"rules":{"min_track_width":0.2}}}}\n'
RULE = '(version 1)\n(rule "Width cap" (constraint track_width (max 10mm)))\n'
BAD_PRO = '{"board":{"design_settings":{"rules":{"min_track_width":1.0'
BAD_RULE = RULE[:-2]+"\n"  # Lose only the last closing parenthesis.


def files(pcb):
    return {p.name:sha(p) for p in pcb.parent.glob("board.kicad_*") if p.is_file()}


def fixture(folder, source, pro, dru):
    folder.mkdir()
    pcb = folder/"board.kicad_pcb"
    shutil.copyfile(source,pcb)
    for suffix,text in ((".kicad_pro",pro),(".kicad_dru",dru)):
        if text is not None:
            pcb.with_suffix(suffix).write_text(text,encoding="utf-8")
    return pcb


def blocked(data):
    return bool(data and data.get("schema")=="haslam.review.blocked/1"
                and data.get("section")=="rules" and data.get("reason") and data.get("step")
                and data.get("file_type") in (".kicad_pro",".kicad_dru")
                and not any(k in data for k in ("trial","variant","assist","files")))


def proposal(exe, pcb, loads, checks):
    folder = pcb.parent
    before = files(pcb)
    timing,report = invoke(exe,folder,"proposal",pcb,"--loads",loads,"--checks",checks,
                           "--pitch",".5","--refine","--assist")
    code = timing["exit"]
    log = (folder/"proposal.log").read_text(errors="replace")
    if "Traceback" in log or code not in (0,1,2):
        raise ValueError("reviewer crash in "+folder.name)
    card,ids = {},[]
    if report:
        saved = folder/"proposal.json"
        view,card = invoke(exe,folder,"next","--report",saved,"--next")
        if not card:
            raise ValueError("missing next step in "+folder.name)
        if blocked(report) and (view["exit"]!=1 or card!=report):
            raise ValueError("lost rule issue in saved next step")
        ids = [item["id"] for item in report.get("assist",{}).get("variants",[])]
    if files(pcb)!=before:
        raise ValueError("proposal changed the input")
    return dict(exit=code,version=(report or {}).get("solver_version"),
                blocked=card["file_type"] if blocked(card) else None,
                trial=card.get("trial",{}).get("id"),variants=len(ids),
                id=card.get("trial",{}).get("id") or next(iter(ids),None),
                diagnostic=card.get("step") if report else log.strip().splitlines()[-1:] or [])


def attempt(exe, pcb, saved, key, *, folder=None):
    folder = folder or pcb.parent
    before = files(pcb)
    dest = folder/"copy"
    timing,data = invoke(exe,folder,"stage",pcb,"--report",saved,"--variant",key,"--stage",dest)
    log = (folder/"stage.log").read_text(errors="replace")
    if files(pcb)!=before or "Traceback" in log or timing["exit"] not in (0,1,2):
        raise ValueError("invalid stage failure in "+folder.name)
    if timing["exit"]:
        if ((data and not blocked(data)) or (dest.exists() and any(dest.iterdir()))
                or not (blocked(data) or log.strip())):
            raise ValueError("stage failed ambiguously or left a partial edit")
        return False
    staged = dest/"board.kicad_pcb"
    actual = files(staged)
    others = {k:v for k,v in before.items() if k!=pcb.name}
    if (not data or data["variant"]!=key or data["parent_sha256"]!=before[pcb.name]
            or data["refilled"] or data["files"]!=actual or sha(staged)==sha(pcb)
            or actual!={**others,staged.name:sha(staged)}):
        raise ValueError("staged files or receipt mismatch")
    return True


def native(exe, archive, host, cli, out):
    """One closing parenthesis must never turn a 41-error input into an approved trial."""
    base = archive/"starts/analog1-211/board.kicad_pcb"
    loads = archive/"data/analog1/loads.json"
    checks = archive/"installed/analog1-211/checks.json"
    project = base.with_suffix(".kicad_pro").read_text(encoding="utf-8")
    rows = {}
    for key,rule in (("native_cap",RULE),("native_broken",BAD_RULE)):
        folder = out/key
        pcb = fixture(folder,base,project,rule.replace("10mm","0.01mm"))
        row = rows[key] = proposal(exe,pcb,loads,checks)
        if not row["trial"]:
            continue
        before = files(pcb)
        env = dict(os.environ, HOME=str(folder), XDG_CONFIG_HOME=str(folder),
                   XDG_CACHE_HOME=str(folder), OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        cmd = [str(exe),"-I",str(host),str(pcb),"--report",str(folder/"proposal.json"),
               "--loads",str(loads),"--checks",str(checks),"--out",str(folder/"trials"),
               "--count","1","--kicad-cli",str(cli)]
        with (folder/"host.json").open("xb") as stream,(folder/"host.log").open("xb") as err:
            status = subprocess.run(cmd,cwd=folder,env=env,stdin=subprocess.DEVNULL,
                                    stdout=stream,stderr=err,timeout=300,check=False)
        if files(pcb)!=before or status.returncode not in (0,1):
            raise ValueError("native control failed")
        result = read(folder/"trials/result.json")
        row.update(selected=result["selected"],errors=result["rows"]["input"]["native"]["errors"])
    return rows


def run(exe, example, out, *, archive=None, host=None, cli=None):
    out.mkdir(parents=True)
    source = example/"input.kicad_pcb"
    loads,checks = example/"loads.json",example/"checks.json"
    before = [sha(p) for p in (source,loads,checks)]
    rows,failed = {},[]
    for key,pro,dru,allow in (("valid",PRO,RULE,True), ("absent",None,None,True),
                              ("bad_project",BAD_PRO,RULE,False), ("bad_rules",PRO,BAD_RULE,False)):
        pcb = fixture(out/key,source,pro,dru)
        row = rows[key] = proposal(exe,pcb,loads,checks)
        if row["id"]:
            row["staged"] = attempt(exe,pcb,pcb.parent/"proposal.json",row["id"])
        if allow:
            if row["exit"] or not row["trial"] or not row.get("staged"):
                failed.append(key)
        elif (row["trial"] or row.get("staged") or row["exit"]!=1 or
              row["blocked"]!=(".kicad_pro" if key=="bad_project" else ".kicad_dru")):
            failed.append(key)
    saved = out/"valid/proposal.json"
    key = rows["valid"]["trial"]
    if key:
        # Touch only the generated controls. Reuse the exact path and
        # original proposal, changing one sidecar at a time after issue.
        pcb = out/"valid/board.kicad_pcb"
        project,rules = pcb.with_suffix(".kicad_pro"),pcb.with_suffix(".kicad_dru")
        before_change = files(pcb)
        for label,pro,dru in (("changed_project",PRO.replace("0.2","0.3"),RULE),
                              ("changed_rules",PRO,RULE.replace("10mm","1mm")),
                              ("broken_project_after_issue",BAD_PRO,RULE),
                              ("broken_after_issue",PRO,BAD_RULE),("removed_rules",PRO,None)):
            folder = out/label
            folder.mkdir()
            try:
                project.write_text(pro,encoding="utf-8")
                if dru is None:
                    rules.rename(folder/"withheld.kicad_dru")
                else:
                    rules.write_text(dru,encoding="utf-8")
                rows[label] = dict(staged=attempt(exe,pcb,saved,key,folder=folder))
            finally:
                project.write_text(PRO,encoding="utf-8")
                rules.write_text(RULE,encoding="utf-8")
            if files(pcb)!=before_change:
                raise ValueError("sidecar control changed")
            if rows[label]["staged"]:
                failed.append(label)
    if archive:
        rows.update(native(exe,archive,host,cli,out))
        cap,broken = rows["native_cap"],rows["native_broken"]
        if cap.get("selected") or not cap.get("errors",{}).get("track_width"):
            failed.append("native_cap")
        if broken["trial"] or broken.get("selected") or broken["blocked"]!=".kicad_dru":
            failed.append("native_broken")
    if before!=[sha(p) for p in (source,loads,checks)]:
        raise ValueError("example changed")
    result = dict(rows=rows,failed=failed)
    save(out/"summary.json",result)
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe",type=Path,help="absolute offline venv Python path")
    parser.add_argument("example",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--host",type=Path)
    parser.add_argument("--cli",type=Path)
    a = parser.parse_args()
    if not a.exe.is_absolute() or not a.exe.is_file():
        parser.error("use an absolute installed Python path")
    if any((a.archive,a.host,a.cli)) and not (a.archive and a.host and a.cli
            and all(p.is_absolute() and p.is_file() for p in (a.host,a.cli))):
        parser.error("provide archive, absolute trusted host and absolute trusted CLI together")
    result = run(a.exe,a.example.resolve(),a.out.resolve(),archive=a.archive.resolve() if a.archive else None,
                 host=a.host,cli=a.cli)
    print(json.dumps(result,indent=1))
    raise SystemExit(int(bool(result["failed"])))
