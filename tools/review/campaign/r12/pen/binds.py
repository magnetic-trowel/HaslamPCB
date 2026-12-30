# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze the current blank drawing cohort without disclosing reference geometry."""
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import json
import os
import subprocess


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def cohort(folder):
    """Relocate an authorized sources12 inventory, preserving fingerprints."""
    panel = read(folder / "public.json")
    pins = read(folder / "pins.json")
    seen = set()
    if len(panel) != 7:
        raise ValueError("expected seven distinct fixture names")
    for row in panel:
        name = row["name"]
        if not name.isalnum() or name in seen or row["seeds"] != [8087, 25229]:
            raise ValueError("duplicate or invalid fixture name or seeds")
        seen.add(name)
        d = folder / "data" / name
        row["data"] = str(d)
        checks = pins[name]["inputs"]
        if not {"start.kicad_pcb", "human.kicad_pcb", "fixed.json", "loads.json",
                "checks.json", "roles.json", "plan.json"} <= checks.keys():
            raise ValueError("fixture lacks required inputs")
        for rel, expected in checks.items():
            p = (d / rel).resolve()
            if not p.is_relative_to(d.resolve()) or digest(p) != expected:
                raise ValueError("fixture seal mismatch")
        for p in d.iterdir():
            if (p.is_file() and p.suffix in {".kicad_pcb",".kicad_pro",".kicad_dru",".json"}
                    and p.name not in checks):
                raise ValueError("unsealed fixture input")
    return panel


def installation(python, wheel):
    """Compare installed reviewer sources to the named wheel before use."""
    cmd = "import haslam_review as r; print(r.__file__)"
    entry = subprocess.check_output([python,"-I","-B","-c",cmd], text=True).strip()
    package = Path(entry).parent
    with ZipFile(wheel) as z:
        expected = {n:sha256(z.read(n)).hexdigest() for n in z.namelist()
                    if n.startswith("haslam_review/") and n.endswith(".py")}
    actual = {str(p.relative_to(package.parent)):digest(p) for p in package.rglob("*.py")}
    if not expected or actual != expected:
        raise ValueError("isolated reviewer and wheel disagree")
    return actual


def bind():
    folder = Path(os.environ["T"])
    root = Path(os.environ["PEN_REPO"])
    campaign = root / "tools/review/campaign"
    wheel = Path(os.environ["PEN_WHEEL"])
    python = os.environ["V"]
    jobs = Path("first/inputs.json")
    prompts = Path("firstspool/digests.json")
    panel = cohort(folder)
    expected = {f'{row["name"]}-{seed}' for row in panel for seed in row["seeds"]}
    if set(read(jobs)) != expected or set(read(prompts)) != expected:
        raise ValueError("wrong job roster")
    for k,h in read(prompts).items():
        base = Path("firstspool/queue") / (k + ".1.prompt")
        p = base if base.exists() else base.with_suffix(".in")
        if digest(p) != h or digest(Path("first/jobs") / k / "problem.json") != read(jobs)[k]["identity"]:
            raise ValueError("prompt changed")
    sources = {}
    for key, d in [("campaign", campaign), ("host", root / "haslam/src/haslam"),
                   ("pen", Path(__file__).resolve().parent)]:
        for p in sorted(d.rglob("*.py")):
            sources[f"{key}/{p.relative_to(d)}"] = digest(p)
    return dict(schema="haslam.R12.pen.replay.1", subjects=7, draws=4,
                controls="DRAW10 with ink10 and onepass10, two workers, no automatic completion",
                native=digest(Path(os.environ["HASLAM_KICAD_CLI"])),
                identity=dict(pins=digest(folder/"pins.json"),inventory=digest(folder/"public.json"),
                              first_jobs=digest(jobs),first_prompts=digest(prompts),wheel=digest(wheel)),
                installed=installation(python,wheel),program=sources,
                launcher=digest(Path(__file__).with_name("run12.sh")),
                policy=digest(campaign/"r10/DRAW10.md"))


if __name__ == "__main__":
    from draw10 import build
    panel = cohort(Path(os.environ["T"]))
    build(panel, Path("first"), Path("firstspool"))
    p = Path("protocol.json")
    with p.open("x") as handle:
        json.dump(bind(),handle,indent=2,sort_keys=True)
    print("PEN_SEAL=" + digest(p))
    print("firstspool/digests.json", digest(Path("firstspool/digests.json")))
