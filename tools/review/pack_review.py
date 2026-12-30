# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package a trusted local wheel, the offline skill and an analytic example."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from posixpath import normpath
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import smoke_install as example


ROOT = Path(__file__).resolve().parents[2]
SKILL = Path("plugins/haslam/skills/review-pcb")
START = """# Haslam Review

Give your agent [the skill](plugins/haslam/skills/review-pcb/SKILL.md) with its
references folder. For example, ask it to review the saved board, confirm
your load cases and protected nets, and bring back one feasible alternative
with its most important trade-off. The review runs locally without KiCad.

## Install

Use a trusted package. Verify the wheel against an independently obtained
checksum before installation. Python 3.11+, NumPy, SciPy 1.12+ and Shapely
2.1+ are required. With those dependencies installed, run the following
from the extracted directory in your chosen Python environment.

    python -m pip install --no-index dist/{wheel}
    python -m pip check
    haslam-review --help

To fetch missing dependencies with permission, omit the --no-index option.
For a separate offline machine prepare the wheelhouse on a matching system.
See [the installation guide](tools/review/README.md). In a clean isolated
review environment you can test the installation with
`python -I tools/review/smoke_install.py`.

## Start with a designer or a reviewer

The [handoff guide](plugins/haslam/skills/review-pcb/references/handoff.md)
shows how to name actual contacts, keep a separate idea, request a focused
review and check effects on neighboring nets. These prompts stay on your
machine until you choose to share them.

    haslam-review example/blank.kicad_pcb --sketch example/peers.json --loads example/loads.json --handoff
    haslam-review example/input.kicad_pcb --loads example/loads.json --checks example/cooling.json --pitch 0.25 --refine --assist > heat.json
    haslam-review --report heat.json --handoff --priorities thermal,loss
    haslam-review example/input.kicad_pcb --report heat.json --spread fin > pour.json

Read the proposed edit and `exposure`. No copper has changed. The example
may add capacitance or alter the return. Stage only after checking the
intended role. Refill and remeasure a real copy before judging it.

## Draw a board from a blank

Use a model to propose placement and routes. This example moves U1 and
draws two connections to named pads. Its resistance check uses the new
8 mm edge-to-edge length. Choose an empty output directory.

    haslam-review example/blank.kicad_pcb --sketch example/fixed.json --loads example/loads.json
    haslam-review example/blank.kicad_pcb --draft example/drawing.json --checks example/cooling.json --loads example/loads.json --stage trial > draft-result.json
    haslam-review trial/board.kicad_pcb --receipt draft-result.json --loads example/loads.json --checks example/cooling.json --pitch 0.5 --refine --guide rails --actions

Check the saved receipt before reviewing. This example has no pours.
See the [drawing workflow](plugins/haslam/skills/review-pcb/references/blank.md)
for planes, access, sensitive routes and permitted corrections. Native
refill, DRC, assembly and operating limits remain open.

## Try two power paths

    python -I tools/review/review_source.py example/input.kicad_pcb example/circuit.net
    haslam-review example/input.kicad_pcb --loads example/loads.json --checks example/checks.json --refine --pitch 0.25 --edit example/idea.json --assist > run.json
    haslam-review --report run.json --next
    haslam-review --report run.json --variant all

A 1 A diagnostic load crosses 10 mm of 35 µm copper between equipotential
pads. The 0.2 mm feed has about 24.57 mΩ of resistance. Its 0.5 mm return
adds 9.83 mΩ. Doubling only the feed width should reduce total loss from
34.4 to about 22.11 mW. Compare the two complete saved files directly.

    haslam-review example/wider.kicad_pcb --before example/input.kicad_pcb --loads example/loads.json --checks example/checks.json --charge example/signals.json --pitch 0.25 --refine --tradeoffs
    haslam-review --portfolio example/portfolio.json --actions
    haslam-review --portfolio example/portfolio.json --tradeoffs --charge example/signals.json --refine
    haslam-review --portfolio example/portfolio.json > comparison.json
    haslam-review --report comparison.json --next
    haslam-review --report comparison.json --summary --limit 0
    haslam-review --portfolio example/portfolio.json --refine --next

These synthetic parser fixtures illustrate the math. They do not specify
a manufacturable board. Use your own currents, returns, switching nodes,
sensitive signals, connector constraints and real saved copper for a review.

Try the same rails with a 0 to 12 V switched feed driving a resistive
load. The 2 A step at 50% duty has a mean of 1 A. Even with the same mean
the loop now carries about 0.99 A of additional RMS ripple. Compare the
extra copper heating and the change in board charging loss together.

    haslam-review example/input.kicad_pcb --loads example/loads.json --checks example/pwm.json --pitch 0.25 --refine --assist > pwm.json
    haslam-review --report pwm.json --next
    haslam-review --portfolio example/switched.json --next

Use the [switching guide](plugins/haslam/skills/review-pcb/references/switching.md)
to replace this illustrative waveform and identify the correct loop.

The [optional driver](tools/review/review_trials.py) stages separate copies.
Use `--count 3` to include a smaller switch pour when offered. Read
`--report comparison.json --summary --limit 0` to compare every option,
including drive loop area and resistance where measured. Review any
`check_facing` and `check_neighbors` changes against the circuit and
return paths. A drive loop alone cannot establish feedback pickup.
Use `--candidate alternative/board.kicad_pcb` to include an existing route
with the same placement and identical project and custom rule files.
With an explicitly supplied KiCad 10 CLI it can also run native checks.
Before accepting edits, check the actual refill, connectivity, mechanical
fit, assembly, board rules, circuit function and unmeasured risks.

## Compare to the source

If you have a separate KiCad XML or .net export, compare it before
optimizing. Run `python -I tools/review/review_source.py board.kicad_pcb circuit.xml`.
The helper can also read an independent `haslam-review --netlist` JSON.
It prints differences and returns 1 for findings. Inspect changed labels,
connector footprints and missing or extra assignments. A netlist check
does not establish physical continuity.
"""


def guide():
    """Keep the offline instructions and omit checkout-only research links."""
    text=(ROOT/"tools/review/README.md").read_text(encoding="utf-8")
    installation=text[text.index("For a target machine"):text.index("## Verify an installation")]
    return ("# Install and use the local wheel\n\n"
            "Start at [START.md](../../START.md) for an example and the exact filename. "
            "Use the [skill](../../plugins/haslam/skills/review-pcb/SKILL.md) with its references.\n\n"
            +installation).rstrip()+"\n"


def verify_wheel(wheel):
    if not re.fullmatch(r"haslam_review-[0-9.]+-py3-none-any\.whl", wheel.name):
        raise ValueError("expected the trusted Haslam Review build output")
    data=wheel.read_bytes()
    checksum=sha256(data).hexdigest()
    line=checksum+"  "+wheel.name
    if wheel.with_suffix(".whl.sha256").read_text().strip()!=line:
        raise ValueError("changed wheel or digest")
    with ZipFile(wheel) as archive:
        if archive.testzip() is not None or "haslam_review/review/__main__.py" not in archive.namelist():
            raise ValueError("invalid review package")
    return data, line


def portable(wheel, data):
    """Keep the pure Python source and resource tables inside one zipapp."""
    root = "review-pcb/"
    skill=ROOT/SKILL
    bundle = {root+path.relative_to(skill).as_posix(): path.read_bytes()
              for path in [skill/"SKILL.md", *sorted((skill/"references").glob("*.md"))]}
    for license_file in ("LICENSE", "LICENSES/CC-BY-4.0.txt"):
        bundle[root+license_file] = (ROOT/license_file).read_bytes()
    with ZipFile(BytesIO(data)) as archive:
        names=archive.namelist()
        if (len(set(names)) != len(names)
                or not any(name.startswith("haslam_review/board/dru_vocab/") for name in names)
                or any(normpath(name)!=name or "\\" in name or not (
                    name.startswith("haslam_review/") or
                    name.startswith(wheel.name.split("-py3")[0]+".dist-info/"))
                       for name in names)):
            raise ValueError("expected the pure Python reviewer with its rule tables")
        app = {name:archive.read(name) for name in names}
    app["__main__.py"]=(ROOT/"tools/review/portable_entry.py").read_bytes()
    stream=BytesIO()
    with ZipFile(stream,"w") as z:
        write_members(z,app)
    bundle[root+"scripts/haslam-review.pyz"]=stream.getvalue()
    return bundle


def package(wheel, target, *, skill=False):
    data,line = verify_wheel(wheel)
    entries=portable(wheel,data) if skill else workshop(wheel,data,line)
    write_checked(target,entries, prefix="review-pcb/" if skill else "")
    print(wheel.name,sha256(data).hexdigest())
    print(target.name,target.stat().st_size,sha256(target.read_bytes()).hexdigest())


def workshop(wheel,data,line):
    entries={"dist/"+wheel.name:data, "dist/"+wheel.name+".sha256":(line+"\n").encode(),
             "tools/review/README.md":guide().encode(),
             "START.md":START.format(wheel=wheel.name).encode()}
    for rel in [SKILL/"SKILL.md", *sorted((ROOT/SKILL/"references").glob("*.md")),
                Path("tools/review/smoke_install.py"),
                Path("tools/review/review_source.py"),Path("tools/review/test_review_source.py"),
                Path("tools/review/review_trials.py"),Path("tools/review/test_review_trials.py"),
                Path("LICENSE"),Path("LICENSES/CC-BY-4.0.txt")]:
        path=(ROOT/rel).resolve()
        entries[path.relative_to(ROOT).as_posix()]=path.read_text(encoding="utf-8").encode()
    parent=example.BOARD.format(tracks=example.TRACKS)
    entries["example/input.kicad_pcb"]=parent.encode()
    entries["example/blank.kicad_pcb"]=example.BOARD.format(tracks="").encode()
    entries["example/circuit.net"]=b"""(export
 (components
  (comp (ref J1)(value Supply)(footprint Terminal))
  (comp (ref U1)(value Load)(footprint Terminal)))
 (nets (net (name VIN)(node(ref J1)(pin 1))(node(ref U1)(pin 1)))
       (net (name GND)(node(ref J1)(pin 2))(node(ref U1)(pin 2)))))
"""
    entries["example/wider.kicad_pcb"]=parent.replace("(width 0.2)","(width 0.4)").encode()
    for name,value in {
        "checks":example.CHECKS,"loads":example.LOADS,"idea":{"tracks":{example.VIN_ID:.4}},
        "peers":{"fixed":["J1"],"service":{"suggest":True}},
        "fixed":{"fixed":["J1"]},"drawing":example.DRAFT,"cooling":example.COOLING,
        "pwm":example.PWM,"signals":dict(sources=[dict(net="VIN",victims=["GND"])]),
        "switched":dict(baseline="input",loads=example.LOADS,checks=example.PWM,pitch_mm=.25,
                        boards=dict(input="input.kicad_pcb",wider="wider.kicad_pcb")),
        "portfolio":dict(baseline="input",loads=example.LOADS,checks=example.CHECKS,pitch_mm=.25,
                         boards=dict(input="input.kicad_pcb",wider="wider.kicad_pcb"))
    }.items():
        entries["example/"+name+".json"]=(json.dumps(value,indent=2)+"\n").encode()
    return entries


def write_members(archive, entries):
    for name,raw in sorted(entries.items()):
        entry=ZipInfo(name,date_time=(2026,1,1,0,0,0))
        entry.create_system=3
        entry.external_attr=0o100644<<16
        archive.writestr(entry,raw,compress_type=ZIP_DEFLATED)


def write_checked(target,entries,*,prefix):
    for name,raw in entries.items():
        if name.endswith(".md"):
            for href in re.findall(r"\]\(([^)]+)\)",raw.decode()):
                if normpath((Path(name).parent/href).as_posix()) not in entries:
                    raise ValueError(f"missing offline reference in {name}: {href}")
    entries[prefix+"SHA256SUMS"]="".join(f"{sha256(v).hexdigest()}  {k.removeprefix(prefix)}\n" for k,v in sorted(entries.items())).encode()
    with ZipFile(target,"x") as archive:
        write_members(archive,entries)
    with ZipFile(target) as archive:
        if archive.testzip() or any(archive.read(k)!=v for k,v in entries.items()):
            raise ValueError("package contents changed")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel",type=Path)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--skill",action="store_true",help="one portable review-pcb skill folder with an offline zipapp")
    args=parser.parse_args()
    package(args.wheel,args.destination,skill=args.skill)
