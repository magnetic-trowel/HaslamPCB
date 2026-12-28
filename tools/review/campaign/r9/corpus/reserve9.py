# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional reserve. Build an unplaced, unrouted LMR33630ADDA fixture in isolation.

The hardware and its license stay local. The input directory must hold the pinned
KiCad project, schematic, board, README and original license. No ranking, placement,
field or DRC command is run. Never point --out at an active cohort.
"""
import argparse
from collections import Counter
from pathlib import Path

from haslam.board.kicad_file import load
import declarations9
import observations9
from replay9 import digest as stable, read, require
from identity9 import compare, distinct, verify_history
from integrity9 import physical, body
from source9 import INPUTS, previous, reserve, preflight
from start9 import digest, reset, save


NAME = "m44"
LOCATOR = "e172a4ac97424ef0905ca41fead59165db1b8bfc8a670e031b0b5b94a494b220"
REVISION = "a23e0cc35bbd80f3945edf04c48882faacb7fa63"
PINS = {
    "original.kicad_pcb":"ec0697e758368edfe10a606dffab797884d51ac6ac69e94b187a81fdb7c25d7f",
    "original.kicad_pro":"4fd8856faee741c2532532692943593316002e7f7b0947d13f4e5e8ab3f88fba",
    "original.kicad_sch":"0fc07549e39afe14044a4888991f8f900983114301694f68b8d76ff3828a66bc",
    "license.txt":"582ca02be9cf66c9499468481b70f7e092d35729b77c607c66b62a5a67d52754",
    "readme.txt":"426f872bed29ef8390c573854d7831fbcff0341b1c2e382ce87dab693a25758f",
}
SENSE = ("U1.5 Rfbt1.2 Rfbb1.1", "U1.7 Cboot1.1 Cboot1.2 U1.8")


def operating():
    # The 50k trimmer has common pins 1+2. R23 adds in series with Rfbb1.
    vin = 12.
    wiper = 15_000.
    vout = 1.+100_000./(10_000.+wiper)
    load, frequency, henry = 2.5,400_000.,8e-6
    duty = vout/vin
    ripple = (vin-vout)*duty/(henry*frequency)
    require(load-ripple/2>0,"proposed pulse does not give continuous current")
    return dict(
        title="LMR33630ADDA adjustable synchronous buck",topology="buck",
        controller="U1",part="LMR33630ADDA",V_in_V=vin,V_out_V=vout,I_out_A=load,
        frequency_Hz=frequency,swing_V=vin,duty=duty,current_A=load,edges_ns=[5,2,12],
        pins=dict(vin="U1.2",vout="L1.2",ground="U1.1",switch="U1.8",feedback="U1.5"),
        move="Chf1 U1 L1 Cboot1",loop="Chf1.1 U1.2 U1.1 Chf1.2",
        probes=[(load*duty,"J1.1","U1.2"),(load,"U1.8","L1.1"),(load,"L1.2","J3.1"),
                (load*duty,"J4.1","J2.1"),(load*(1-duty),"J4.1","U1.1")],
        source="https://www.ti.com/lit/ds/symlink/lmr33630.pdf",
        setting=dict(trimmer="RV1",between=["2","3"],effective_ohm=wiper,
                     wiper_strapped_to="1",ripple_pp_A=ripple),
        assumptions=[
            "Assume the lower input endpoint 12 V and the source's unvalidated 2.5 A design target. "
            "Nominal 400 kHz PWM comes from the ADDA ordering code. No switching or hardware measurements.",
            "RV1 50 kΩ is adjusted to 15 kΩ from its strapped pins 1/2 to pin 3. With Rfbb1 10 kΩ, "
            "Rfbt1 100 kΩ and the nominal 1 V reference this gives 5 V. Wiper resistance omitted.",
            "Ideal buck duty 5/12. L1 8 µH nominal yields 0.911 A peak-to-peak inductor ripple, "
            "consistent with CCM. Use a rectangular 2.5 A commutation probe ignoring ripple and dead time.",
            "Nominal 5 ns, fast 2 ns and slow 12 ns assume equal rise and fall times for sensitivity.",
            "U1 pin 1 PGND carries the power return. Pin 9 is the exposed analog ground pad and its "
            "thermal features. Retain those features without assigning separate power injections.",
            "J1/J2 are the input pair, J3/J4 the output pair. Probe the 220 nF Chf1 high-frequency "
            "bypass loop. Actual sharing with the parallel 10 µF Ci1 and source impedance is unknown.",
            "Assume top-side screwdriver access to RV1 anywhere clear of other bodies."
        ])


def eligibility(args):
    idx = read(args.source/"index.json")
    loc = read(args.locator)[LOCATOR]
    require(stable(loc)==LOCATOR and idx["repo"]==loc["repo"] and idx["commit"]==REVISION,
            "incorrect project locator or revision")
    require(idx["license"]=="CERN-OHL-S-2.0","license changed")
    require(all(digest(args.source/k)==v for k,v in PINS.items()),"source file changed")
    require(not (args.source/"original.kicad_dru").exists() and
            not any(f["path"].endswith(".kicad_dru") for f in idx["files"]),"unfrozen custom rules")
    history = verify_history(read(Path(__file__).with_name("history9.json")),previous(args.repo)[0])
    # Reuse the project and SHA guards used for the main split without staging it again.
    require(NAME not in INPUTS,"reserve must be distinct from primary")
    INPUTS[NAME] = dict(files=PINS,commit=REVISION,locator_sha256=LOCATOR)
    try:
        reserve(args.repo,history,dict(read(args.primary_locators),**{LOCATOR:loc}))
    finally:
        del INPUTS[NAME]
    source = args.source/"original.kicad_pcb"
    current = preflight(source)
    require(all(digest(args.source/k)==v for k,v in PINS.items()),"project drift during netlist export")
    primary,briefs = read(args.primary),read(args.briefs)
    require(set(primary)==set(INPUTS) and briefs,"missing comparison histories")
    distinct(current,history)
    for prior in (primary,briefs):
        distinct(current,{token:dict(row,name=token) for token,row in prior.items()})
    require(set(map(tuple,current["repeated_contacts"]))=={("U1","9")},"unexpected repeated land")
    return dict(revision=REVISION,locator_sha256=LOCATOR,files=PINS,license=idx["license"],
                identity=current,identity_checks=dict(prior=len(history),corpus=len(primary),
                  briefs=len(briefs),primary_sha256=digest(args.primary),briefs_sha256=digest(args.briefs)),
                status="unplaced reserve, no layout scoring or independent DRC",
                evidence="See README sections 2 and 6 for design targets and author-reported DRC. "
                         "Keep the original license with the source materials.")


def build(args):
    require(not args.out.exists(),"choose a new private reserve directory")
    receipt = eligibility(args)
    data = args.out/"data"/NAME
    source = args.source/"original.kicad_pcb"
    reset(source,data)
    original = load(source)
    start = load(data/"start.kicad_pcb")
    anchors = set(read(data/"fixed.json"))
    require(anchors=={"J1","J2","J3","J4"},"unexpected anchor set")
    def positions(b):
        return {f.ref:(f.x,f.y,f.side,f.rot%360) for f in b.footprints if f.ref in anchors}
    require(positions(original)==positions(start),"interface pose changed")
    require(physical(original)==physical(start),"outline or stack changed")
    require(body(original)==body(start),"package changed")
    require(compare(args.source/"sheet.xml",start)==receipt["identity"],"terminal groups changed")
    require(all(digest(data/(name+".kicad_pro"))==PINS["original.kicad_pro"]
                for name in ("human","reference","start")),"project rules changed")
    require(NAME not in declarations9.CASES and NAME not in observations9.OBSERVATIONS,
            "reserve key already registered")
    declarations9.CASES[NAME] = operating
    observations9.OBSERVATIONS[NAME] = SENSE
    try:
        declarations9.emit(data,[9031,9173])
        observations9.observe(data)
    finally:
        del declarations9.CASES[NAME]
        del observations9.OBSERVATIONS[NAME]
    count = Counter(f"{f.ref}.{pad.number}" for f in start.footprints for pad in f.pads)
    driven = {k for group in read(data/"loads.json").values() for k in group}
    driven.update(k for _,a,b in read(data/"plan.json")["drive"] for k in (a,b))
    require(all(count[k]==1 for k in driven),"nonunique driven contact")
    receipt.update(fixed=sorted(anchors),driven=sorted(driven),start_sha256=digest(data/"start.kicad_pcb"))
    save(args.out/"provenance.json",receipt)
    print("unplaced reserve",NAME,"unique driven terminals",len(driven))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for option in ("repo","source","locator","primary-locators","primary","briefs","out"):
        p.add_argument("--"+option,type=Path,required=True)
    build(p.parse_args())
