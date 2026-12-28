# SPDX-License-Identifier: GPL-3.0-or-later
"""Recreate blind rerouting inputs from pinned, public project files.

The evaluator needs the full HaslamPCB environment and KiCad. The editor does
not import this module. Never put the source cache or generated boards in Git.
"""
import argparse
import ast
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import urlopen

from haslam.board.kicad_file import load
from declarations9 import emit
from identity9 import compare, distinct, historical, verify_history
from observations9 import observe
from start9 import digest, prepare, reset, save


INPUTS = json.loads(Path(__file__).with_name("sources9.json").read_text())
EXTRA = {"0a5a1aedc", "fb1b4d90e"}  # boost7 and usb2
# Additional historic RF inputs are keyed by native file hash via historical().


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def previous(repo):
    directory = repo/"tools/research/converter"
    rows = read(directory/"boards19n4.json")
    # Read immutable source receipts without running old experiment code.
    assigns = {stmt.targets[0].id:ast.literal_eval(stmt.value)
               for stmt in ast.parse((directory/"accept19n27.py").read_text()).body
               if isinstance(stmt,ast.Assign) and isinstance(stmt.targets[0],ast.Name)
               and stmt.targets[0].id in ("PANEL","FOLLOWUP","SCHEMATICS")}
    panels = assigns["PANEL"] | assigns["FOLLOWUP"]
    sch = set(assigns["SCHEMATICS"].values()) | {v["schematic_sha256"] for v in rows.values()}
    # The previously reserved down2 raw source is no longer available.
    # Its manifest identity and full PCB hash remain excluded.
    required = (set(rows) | set(panels) | {"boost7","usb2"}) - {"down2"}
    return required, {v["id"] for v in rows.values()}, set(panels.values()), sch


def reserve(repo, history, locators=None):
    manifest = repo/"bench/manifests/wide.jsonl"
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf8").splitlines()]
    _, ids, hashes, sch = previous(repo)
    prior = [r for r in rows if r["id"] in ids or r["pcb_sha256"] in hashes or
             r["pcb_sha256"] in history or r["pcb_sha256"][:9] in EXTRA
             or r["id"] in {h["name"] for h in history.values()}]
    if ids-{r["id"] for r in prior} or hashes-{r["pcb_sha256"] for r in prior}:
        raise ValueError("missing prior manifest identity")
    origins = {r["repo"].casefold() for r in prior}
    reserved = {}
    for name,source in INPUTS.items():
        key = source["files"]["original.kicad_pcb"]
        schematic = source["files"]["original.kicad_sch"]
        if "locator_sha256" in source:
            code = source["locator_sha256"]
            location = (locators or {}).get(code,{})
            encoded = json.dumps(location,sort_keys=True,separators=(",", ":")).encode()
            if sha256(encoded).hexdigest() != code:
                raise ValueError("missing or changed private source locator for "+name)
            row = dict(source, **location)
            row["repo"] = "https://github.com/" + location["repo"]
            if any(m["pcb_sha256"]==key for m in rows):
                raise ValueError("extra source already in corpus")
        else:
            row, = [r for r in rows if r["pcb_sha256"]==key]
        project = row["repo"].casefold()
        if project in origins or key in hashes or key in history or schematic in sch:
            raise ValueError("previous source or project "+name)
        if row["commit"] != source["commit"] or not re.fullmatch("[0-9a-f]{40}",row["commit"]):
            raise ValueError("unpinned revision "+name)
        origins.add(project)
        hashes.add(key)
        sch.add(schematic)
        reserved[name] = row
    return reserved


def raw_files(repo, directory, name, row, fetch):
    sys.path.insert(0,str(repo/"bench/src"))
    try:
        bench = importlib.import_module("haslambench.fetch")
    finally:
        sys.path.pop(0)
    if set(bench.NO_FETCH_TAGS) & set(row.get("tags",())):
        raise ValueError("restricted origin")
    paths = {"original.kicad_pcb":row["pcb_path"], "original.kicad_sch":row["sch_path"],
             "license.txt":row.get("license_path")}
    directory.mkdir(parents=True, exist_ok=True)
    pins = INPUTS[name]["files"]
    for f,h in pins.items():
        target = directory/f
        path = paths.get(f) or str(Path(row["pcb_path"]).with_suffix(".kicad_pro")
                                   if f=="original.kicad_pro" else Path(row["sch_path"]).with_name(f))
        if not target.is_file() and fetch:
            url = bench._raw_url(row["repo"],row["commit"],path)
            if not url or not url.startswith("https://raw.githubusercontent.com/"):
                raise ValueError("unsupported origin")
            with urlopen(url,timeout=40) as response:
                body = response.read()
            if sha256(body).hexdigest()!=h:
                raise ValueError("source changed "+name+" "+f)
            with target.open("xb") as stream:
                stream.write(body)
        if digest(target)!=h:
            raise ValueError("source changed "+name+" "+f)
    for f in directory.glob("*.kicad_*"):
        if f.suffix in (".kicad_pro",".kicad_dru",".kicad_sch") and f.name not in pins:
            raise ValueError("unexpected local project file "+f.name)
    return directory/"original.kicad_pcb"


def preflight(path):
    xml = path.parent/"sheet.xml"
    subprocess.run([os.environ["HASLAM_KICAD_CLI"], "sch", "export", "netlist", "--format", "kicadxml",
                    "--output", xml,path.with_suffix(".kicad_sch")],check=True)
    return compare(xml,load(path))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--history", type=Path, default=Path(__file__).with_name("history9.json"),
                   help="Prior hashed signatures or a prior cache directory")
    p.add_argument("--fetch", action="store_true", help="Download missing pinned sources")
    p.add_argument("--locators", type=Path, help="Private checkout of extra public source locators")
    p.add_argument("--stage", nargs="+", choices=sorted(INPUTS), default=[])
    p.add_argument("--seeds", type=int, nargs="+", default=[9031,9173])
    opts = p.parse_args()
    required = previous(opts.repo)[0]
    history = verify_history(historical(opts.history,required) if opts.history.is_dir()
                             else read(opts.history),required)
    opts.work.mkdir(parents=True,exist_ok=True)
    save(opts.work/"prior.json",history)
    rows = reserve(opts.repo,history,read(opts.locators) if opts.locators else {})
    receipts = {}
    paths = {}
    for name, row in rows.items():
        target = opts.work/"raw"/INPUTS[name]["files"]["original.kicad_pcb"][:9]
        paths[name] = path = raw_files(opts.repo,target,name,row,opts.fetch)
        receipt = preflight(path)
        distinct(receipt,history)
        receipts[name] = dict(name=name,**receipt)
        history[digest(path)] = receipts[name]
    save(opts.work/"identity.json",receipts)
    for name in opts.stage:
        data = opts.work/"output/data"/name
        reset(paths[name], data)
        emit(data,opts.seeds)
        observe(data)
        for seed in opts.seeds:
            prepare(data,seed)


if __name__ == "__main__":
    main()
