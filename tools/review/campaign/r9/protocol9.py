# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal kit identities, experimental inputs and neutral-start provenance.

No source geometry, model credentials or local paths in the public receipts.
The full solver runs separately and never exports scores to this driver.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

from experiment9 import PCB, batch, checked, files, read, save, sha


HERE = Path(__file__).resolve().parent
ROUTING = "Case and seed ordered, independent edits from the same input"
INSTALL = """from importlib.metadata import distribution
d = distribution("haslam-review")
print(d.version)
print(d.locate_file(""))
"""


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False).encode()).hexdigest()


def kit(offline, exe):
    """Check a trusted isolated installation against all archive payload files."""
    package = offline/"dist"
    wheel, = package.glob("haslam_review-*.whl")
    expected = wheel.with_suffix(".whl.sha256").read_text(encoding="ascii").strip()
    if expected != sha(wheel)+"  "+wheel.name:
        raise ValueError("wheel digest mismatch")
    version, system = subprocess.check_output([exe,"-I","-c",INSTALL],text=True).splitlines()
    if wheel.name != f"haslam_review-{version}-py3-none-any.whl":
        raise ValueError("installed version differs from wheel")
    with ZipFile(wheel) as archive:
        modules = {k for k in archive.namelist() if k.startswith("haslam_review/")}
        library = Path(system)
        actual = {p.relative_to(library).as_posix() for p in (library/"haslam_review").rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts}
        if not modules or actual != modules or any(
                (library/k).read_bytes()!=archive.read(k) for k in modules):
            raise ValueError("installed reviewer differs from frozen wheel")
    skill = offline/"plugins/haslam/skills/review-pcb"
    return dict(version=version,wheel_sha256=sha(wheel),host_sha256=sha(offline/"tools/review/review_trials.py"),
                skill_sha256=sha(skill/"SKILL.md"),
                references={p.name:sha(p) for p in sorted((skill/"references").glob("*.md"))})


def protocol(arms, cases, seeds, checks, launcher):
    from neutral_locks9 import provenance
    from inspect import getsourcefile
    inputs = {}
    for name, folder in arms.items():
        offline, exe = folder
        inputs[name] = kit(offline,exe)
    code = {p.name:sha(p) for p in sorted(HERE.glob("*.py")) if not p.name.startswith("test")}
    code.update({p.relative_to(HERE).as_posix():sha(p) for p in sorted((HERE/"fidelity").glob("*.py"))
                 if not p.name.startswith("test")})
    for name in ("apply8.py","cad.py","advice8.py","fixtures8.py"):
        code[name] = sha(HERE.parent/name)
    code["sessions.ps1"] = sha(launcher)
    code["neutral_locks9.py"] = sha(Path(getsourcefile(provenance)))
    return dict(schema="haslam.review.experiment/1",arms=inputs,case_names=cases,seeds=seeds,
                jobs_per_start=8, first_edit="shared", unaided_retry_attempts=3,
                trials_per_tool=3,pitch_mm=.5,policy=ROUTING,programs=code,
                audit={p.name:sha(p) for p in sorted(checks.glob("*.py"))})


def provenance_records(data, seeds):
    """Verify neutral-start reports without passing the reference to the model."""
    from neutral_locks9 import provenance
    rows = {}
    for folder in data:
        for s in seeds:
            target = folder/str(s)
            fields, _, _ = provenance(target)
            key = folder.name+"-"+str(s)
            if key in rows:
                raise ValueError("duplicate start")
            hashes = {p:sha(folder/(p+".json")) for p in (
                "brief","roles","checks","plan","loads","switching","observations","operating","fixed")}
            rows[key] = dict(authorization=fields["authorization_sha256"],counts=fields["counts"],
                             inputs=hashes, geometry_sha256=fields["geometry_sha256"],
                             reference=files(folder/"reference.kicad_pcb"))
    return rows


def seal(spec, data):
    if [p.name for p in data] != spec["case_names"]:
        raise ValueError("case membership changed")
    return dict(protocol_sha256=fingerprint(spec),starts=provenance_records(data,spec["seeds"]))


def require_same(previous,current):
    if previous!=current:
        raise ValueError("evidence differs from the sealed run")


def prepare(folder,spec,data,receipt):
    from neutral_locks9 import derive
    require_same(receipt,seal(spec,data))
    args = []
    for source in data:
        for s in spec["seeds"]:
            key = source.name+"-"+str(s)
            target = folder.parent/(folder.name+"-generated")/key
            derive(source/str(s),target,receipt["starts"][key]["authorization"])
            args.append(f"{source}:{s}:{target.absolute()/PCB}")
    batch(folder,args)
    save(folder/"protocol.json",spec)
    save(folder/"neutral.json",receipt)


def check_selections(folder,spec,selection):
    root = folder/selection
    require_same(read(folder/"protocol.json"),spec)
    for name,value in read(root/"frozen.json").items():
        require_same(sha(root/name),value)
    require_same(read(folder/"neutral.json")["protocol_sha256"],fingerprint(spec))
    starts = read(folder/"inputs.json")
    require_same(set(starts),set(read(folder/"neutral.json")["starts"]))
    for key,entry in starts.items():
        sealed = read(folder/"neutral.json")["starts"][key]
        for name,value in entry["inputs"].items():
            require_same(value,sealed["inputs"][name])
        if entry["native"]["clear"]:
            require_same(set(entry["settings"]),{"loads","r8","r9","drc"})
    expected = {k for k,r in read(folder/"inputs.json").items() if r["native"]["clear"]}
    require_same(expected,set(read(folder/"first"/"manifest.json")))
    arms = {"ordinary","retry",*spec["arms"]}
    declared = {(k,a) for k in expected for a in arms}
    seen = set()
    choices = {}
    for r in read(root/"choices.json"):
        ident = r["key"],r["arm"]
        if ident in choices:
            raise ValueError("duplicate decision")
        choices[ident] = r["choice"]
    require_same(declared,set(choices))
    for row in read(root/"audit.json"):
        require_same(files(Path(row["file"])),row["files"])
        if row["chosen"]:
            ident = row["board"]+"-"+str(row["seed"]),row["arm"]
            if ident in seen or choices[ident]!=row["id"]:
                raise ValueError("unmatched decision")
            seen.add(ident)
    require_same(declared,seen)
    for job,meta in read(root/"private.json").items():
        key,arm = meta["key"],meta["arm"]
        require_same(meta["sha256"],sha(root/"queue"/(job+".1.in")))
        base, info = checked(folder,key)
        if arm in spec["arms"]:
            tag = folder/meta["tag"]
            row = read(tag/key/"receipt.json")
            guide = spec["arms"][arm]
            require_same(row["host_sha256"],guide["host_sha256"])
            require_same(sha(tag/"SKILL.md"),guide["skill_sha256"])
            require_same(row["count"],spec["trials_per_tool"])
            require_same(row["pitch"],spec["pitch_mm"])
            require_same(row["request_sha256"],sha(base/(arm+".json")))
            require_same(row["mode"],arm)
            if row.get("version"):
                require_same(row["version"],guide["version"])
        if info["files"]!=files(base/PCB):
            raise ValueError("parent changed")
    print(len(seen),"verified decisions,",len(expected),"eligible starts")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("plan","seal","prepare","verify"))
    p.add_argument("name",type=Path)
    p.add_argument("data",nargs="+",type=Path)
    p.add_argument("--r8",nargs=2,type=Path,required=True,metavar=("OFFLINE","PYTHON"))
    p.add_argument("--r9",nargs=2,type=Path,required=True,metavar=("OFFLINE","PYTHON"))
    p.add_argument("--audit",type=Path,required=True)
    p.add_argument("--launcher",type=Path,required=True)
    p.add_argument("--selection",default="select")
    a = p.parse_args()
    cases = [s.name for s in a.data]
    if (not all(re.fullmatch("[a-z0-9-]+",s) for s in cases) or
            not a.audit.is_dir() or not (a.audit/"audit9.py").is_file()):
        p.error("require anonymous board aliases and the independent verifier")
    spec = protocol(dict(r8=a.r8,r9=a.r9),cases,[9031,9173],a.audit,a.launcher)
    config = a.name.with_suffix(".protocol.json")
    evidence = a.name.with_suffix(".neutral.json")
    if a.mode=="plan":
        save(config,spec)
        print("protocol",fingerprint(spec))
        return
    require_same(read(config),spec)
    receipt = seal(spec,a.data)
    if a.mode=="seal":
        save(evidence,receipt)
        print("neutral",fingerprint(receipt))
        return
    require_same(read(evidence),receipt)
    if a.mode=="prepare":
        prepare(a.name.resolve(),spec,a.data,receipt)
    else:
        require_same(read(a.name/"neutral.json"),receipt)
        check_selections(a.name.resolve(),spec,a.selection)


if __name__=="__main__":
    main()
