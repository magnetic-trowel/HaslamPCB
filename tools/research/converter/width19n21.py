# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Standalone branch-width check of unique boards from the paired archive."""
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor


def main(archive, out, kpython, workers=2):
    out.mkdir(parents=True,exist_ok=True)
    refill=Path(__file__).resolve().parents[1]/"llm-design/synth/scripts/refill.py"
    jobs={}
    with ZipFile(archive) as z:
        for row in csv.DictReader(io.StringIO(z.read("deep/matched.csv").decode())):
            content=z.read("deep/"+row["layout"]+".kicad_pcb")
            key=hashlib.sha256(content).hexdigest()
            d=out/key
            if key not in jobs:
                d.mkdir(exist_ok=True)
                (d/"raw.kicad_pcb").write_bytes(content)
            jobs.setdefault(key,[]).append(row["layout"])

    def process(key):
        d=out/key
        with (d/"log").open("w") as log:
            def run(*args):
                return subprocess.run(args,cwd=d,stdout=log,stderr=subprocess.STDOUT).returncode
            if run(kpython,str(refill),"raw.kicad_pcb","board.kicad_pcb"):
                raise RuntimeError("refill failed for "+key)
            if run(sys.executable,"-m","haslam.physics.net_current","board.kicad_pcb","--json","currents.json"):
                raise RuntimeError("current inference failed for "+key)
            target=d/"width.json"
            target.unlink(missing_ok=True)
            # net_current emits a keyed report, not a synthesis netlist. Let
            # width_check construct its own estimated netlist from the board.
            rc=run(sys.executable,"-m","haslam.physics.width_check","board.kicad_pcb","--json","width.json")
            if not target.is_file() or rc not in (0,1):
                raise RuntimeError("width check failed for "+key)
            check=json.loads(target.read_text())
            evidence=json.loads((d/"currents.json").read_text())
            print(key[:8],jobs[key],check["fail"],flush=True)
            return dict(layouts=jobs[key],sha256=key,fail=check["fail"],warn=check["warn"],
                        currents=evidence["nets"],plan=evidence["source"],nets=check["nets"],
                        plan_error=check.get("plan_error"),unresolved_inputs=check.get("unresolved_inputs"))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results=list(pool.map(process,jobs))
    (out/"widths.json").write_text(json.dumps(results,indent=2))


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]).resolve(),*sys.argv[3:4],workers=int(sys.argv[4]))
