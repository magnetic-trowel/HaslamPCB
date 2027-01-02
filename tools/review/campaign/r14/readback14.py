# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a small independent readback example. Bind exact numerical reports only."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import os
from subprocess import run
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from options14 import stamp
from pick14 import PROGRAM

RELEASE = "a044b04c80bb5813fef14db1eb966eba33440307495640a47663a2515aef9ba9"
CURRENT = "3391e6d048703f1973a08b4a3eb00abb8439903e0f2aebb573f120ad78536ee3"
READER = {RELEASE: PROGRAM, CURRENT: "4ac0342eb6dc8e3fe949a9caf24d5df64c1c1bbca03a8b9208cf17e466beaea8"}
CASES = {
    "lights": ("58309", "c282a45e6a9d85d8c5f4f99bdb98802dcb4f0eb5fe9aa14451ff24e5c796b64b"),
    "rails": ("12721", "4d3eebce2dc13804095469f8fe29b5148b6f300c9de14b53731ed220d71449b9"),
}


def invoke(python, folder, name, flags, code):
    call = [str(python), "-I", "-S", "review-pcb/scripts/haslam-review.pyz", "--report",
            "readback/"+name+".json", *flags]
    result = run(call, cwd=folder, env={**os.environ, "PATH": ""}, capture_output=True, timeout=90)
    if result.returncode != code:
        raise ValueError("wrong status for offline example")
    return json.loads(result.stdout)


def assemble(owner, skill, python, out):
    checksum = stamp(skill)
    if checksum not in READER:
        raise ValueError("unexpected skill archive")
    sources = {"README.md": Path(__file__).with_name("EXAMPLES.md").read_bytes()}
    if checksum == CURRENT:
        sources["README.md"] = sources["README.md"].replace(
            b"Get the 0.12.7 review skill", b"Get the 0.12.8 review skill")
    for name, (seed, expected) in CASES.items():
        doc = (owner / f"{name}-{seed}-R14/run/screen.json").read_bytes()
        if sha256(doc).hexdigest() != expected:
            raise ValueError("unverified example")
        sources[name+".json"] = doc
    with TemporaryDirectory() as w:
        folder = Path(w)
        example = folder / "readback.zip"
        with ZipFile(example, "x") as archive:
            for key, data in sources.items():
                archive.writestr(ZipInfo("readback/"+key), data, compress_type=ZIP_DEFLATED)
        with ZipFile(skill) as archive:
            archive.extractall(folder)
        with ZipFile(example) as archive:
            archive.extractall(folder)
        if stamp(folder / "review-pcb/scripts/haslam-review.pyz") != READER[checksum]:
            raise ValueError("unexpected reader")
        for name, (seed, _) in CASES.items():
            recorded = json.loads((owner / f"{name}-{seed}-R14/handoff.json").read_bytes())
            actual = invoke(python, folder, name, ["--handoff"], 1 if name == "rails" else 0)
            if actual != recorded or actual.get("recommended") is not None:
                raise ValueError("different display")
        actual = invoke(python, folder, "lights", ["--variant","capacity2"], 0)
        lights = json.loads(sources["lights.json"])
        if (actual["order"] != ["capacity","capacity2"] or actual["board_sha256"] != lights["board_sha256"]
                or actual["measurements"]["dc_uW"] != lights["measurements"]["dc_uW"]):
            raise ValueError("unidentified layout")
        data = example.read_bytes()
        if out.exists():
            if out.read_bytes() != data:
                raise ValueError("different previous archive")
        else:
            with out.open("xb") as handle:
                handle.write(data)
    print(out.name, out.stat().st_size, stamp(out))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("owner","skill","python","out"):
        parser.add_argument(arg,type=Path)
    assemble(**vars(parser.parse_args()))
