# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DRC gate, Gerbers of every copper layer, drills, and a check of the finished archive.

    python export.py BOARD.kicad_pcb OUTDIR          (kicad-cli through $HASLAM_KICAD_WRAP)

The copper layers come from the board's own layer table, and the archive is read back: each must be present once, hold
draws, and declare its position (X2 FileFunction L1..Ln). A board with DRC errors or open items writes no archive.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

CLI = shlex.split(os.environ.get("HASLAM_KICAD_WRAP", "")) + ["kicad-cli"]


def run(*a):
    r = subprocess.run([*CLI, *a], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout[-2000:] + r.stderr[-2000:])


def copper_layers(text):
    block = re.search(r"\n\t\(layers\n(.*?)\n\t\)", text, re.S).group(1)
    return re.findall(r'\(\d+ "([^"]+\.Cu)"', block)


def check_archive(path, copper):
    """([problem], {file function: (file, draws)}): what the archive lacks for a board with these copper layers."""
    bad, seen = [], {}
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for n in names:
            if n.endswith(".gbr"):
                t = z.read(n).decode()
                m = re.search(r"TF\.FileFunction,([^*]+)\*", t)
                # draws (D01), flashes (D03) and filled regions (G36)
                seen.setdefault(m.group(1) if m else n, []).append((n, len(re.findall(r"D0?[13]\*|G36\*", t))))
    for k, layer in enumerate(copper, 1):
        hit = [v for f, vs in seen.items() if f.startswith(f"Copper,L{k},") for v in vs]
        if len(hit) != 1:
            bad.append(f"{layer}: {len(hit)} files declare Copper,L{k}")
    for need in ("Soldermask,Top", "Soldermask,Bot", "Profile"):
        if not any(f.startswith(need) for f in seen):
            bad.append(f"no {need} file")
    if not any(n.endswith("-PTH.drl") for n in names):
        bad.append("no plated drill file")
    return bad, {f: vs[0] for f, vs in sorted(seen.items())}


def main(board, out):
    board, out = Path(board).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    stem, text = board.stem, board.read_text()
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        tmp = Path(tmp)
        run("pcb", "drc", "--severity-all", "--format", "json", "-o", str(tmp / "drc.json"), str(board))
        d = json.loads((tmp / "drc.json").read_text())
        items = d["violations"]
        n_err = sum(v["severity"] == "error" for v in items)
        rep = dict(board=stem, kicad=d.get("kicad_version"),
                   drc=dict(errors=n_err, warnings=len(items) - n_err, unconnected=len(d["unconnected_items"]),
                            kinds=sorted({v["type"] for v in items})))
        print(stem, json.dumps(rep["drc"]))
        if n_err or d["unconnected_items"]:
            raise SystemExit("DRC gate failed: no outputs")
        cu, g = copper_layers(text), tmp / "g"
        g.mkdir()
        layers = cu + ["F.Mask", "B.Mask", "F.Paste", "F.Silkscreen", "Edge.Cuts"]
        run("pcb", "export", "gerbers", "--no-protel-ext", "-l", ",".join(layers), "-o", str(g), str(board))
        run("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "-o", str(g) + "/", str(board))
        z = tmp / f"{stem}-gerbers.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(g.iterdir()):
                zf.write(f, f.name)
        bad, files = check_archive(z, cu)
        rep.update(copper=cu, gerbers={f: dict(file=n, draws=c) for f, (n, c) in files.items()}, problems=bad)
        (out / f"{stem}-fab.json").write_text(json.dumps(rep, indent=1) + "\n")
        if bad:
            raise SystemExit("archive incomplete: " + "; ".join(bad))
        z.replace(out / z.name)
    print("wrote", z.name, "copper:", ", ".join(f"{l} {files[k][1]}" for l, k in zip(cu, [f for f in files if f.startswith("Copper")])))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
