# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a small wheel of haslam for `python -m haslam.layout`: all code, no full part records.

    python tools/layout/build_wheel.py DEST

The records (80 MB) are replaced by an index with their checksums, bound to the last commit that changed them; an installed
copy fetches the record of a part when a board has it (haslam.parts.library.at_hand). That commit must be on GitHub.
The wheel is the distribution `haslam` itself, so pip replaces a full install instead of mixing with it.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("haslam/src/haslam")
RECORDS = SOURCE / "parts/records"
RAW = "https://raw.githubusercontent.com/magnetic-trowel/HaslamPCB/{commit}/{records}/"


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True).stdout


def stage(dest):
    for name in git("ls-files", "-co", "--exclude-standard", str(SOURCE)).splitlines():
        path = Path(name)
        if RECORDS in path.parents:
            continue
        target = dest / "src/haslam" / path.relative_to(SOURCE)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
    if git("status", "--porcelain", str(RECORDS)):
        raise SystemExit("part records have uncommitted changes: their checksums would match no commit")
    commit = git("log", "-1", "--format=%H", "--", str(RECORDS)).strip()
    files = {p.relative_to(ROOT / RECORDS).as_posix(): sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / RECORDS).glob("*/*.json"))}
    index = dict(base=RAW.format(commit=commit, records=RECORDS.as_posix()), files=files)
    (dest / "src/haslam/parts/records.index.json").write_text(json.dumps(index, indent=0), encoding="utf-8")
    text = (ROOT / "haslam/pyproject.toml").read_text(encoding="utf-8")
    layout = re.search(r'(?m)^layout = \[(.*?)\]', text)[1]
    text = text.replace('    "ortools",\n', "".join(f"    {d.strip()},\n" for d in layout.split(",")))       # ortools: only the full placer
    text = re.sub(r'(?m)^version = "(.*)"', r'version = "\1+layout"', text)
    text = text.replace('"parts/records/*/*.json"', '"parts/records.index.json"')
    (dest / "pyproject.toml").write_text(text, encoding="utf-8")
    for name in ("README.md", "LICENSE"):
        source = next(p for p in (ROOT / "haslam" / name, ROOT / name) if p.exists())
        shutil.copyfile(source, dest / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("destination", type=Path)
    out = parser.parse_args().destination.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as directory:
        tmp = Path(directory)
        stage(tmp)
        subprocess.run([sys.executable, "-c", "from setuptools.build_meta import build_wheel; build_wheel('dist')"], cwd=tmp, check=True,
                       stdout=subprocess.DEVNULL)
        wheel, = (tmp / "dist").glob("*.whl")
        shutil.copyfile(wheel, out / wheel.name)
        print(out / wheel.name, wheel.stat().st_size, sha256(wheel.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
