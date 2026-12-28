# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Derive terminal currents and hot-loop drives from a fresh, verified netlist."""
from dataclasses import dataclass
from hashlib import sha256
import json
import math

BRIEFS_REV = "31f8fa61825a261a1619ba87ca6af490e801c141"
SEEDS = (9031, 9173)


@dataclass(frozen=True)
class Brief:
    slug: str
    prompt_blob: str
    title: str
    split: str
    part: str
    vendor_sheet: str
    topology: str
    v_in: tuple
    v_out: float
    i_out: float
    eta: float
    source: tuple
    load: tuple
    sense: tuple
    limitations: tuple
    assumption: str
    alternate_outputs: tuple = ()
    rectifier: tuple = ()


CASES = {
    "r9aa": Brief(
        "usb-c-aa-cell-stand-in", "fef16b88088c9d2e0e535a9ea5cc9c90cade35e0",
        "USB to AA power insert", "pilot", "AP61100Z6-7",
        "https://www.diodes.com/datasheet/download/AP61100.pdf",
        "buck", (4.5,5.0,5.25), 3.0, 1.0, 0.9, ("J1.1","J1.2"), ("J2.1","J3.1"),
        ("FB","SEL","EN"),
        ("Voltage selector is an external solder bridge, open for 1.5 V, closed for the 3 V comparison.",
         "Sleeve, end-contact hardware, reverse-cell backfeed protection and AM reception are outside the benchmark.",
         "Generic passive ratings are selection targets. Effective capacitance, inductor saturation, height and heat need qualification."),
        "AP61100 constant on-time in forced PWM via half-VIN EN. Clock limits specified at 1.8 V output are used as a sensitivity range at 3 V.",
        (("single_cell",1.5),)),
    "r9coach": Brief(
        "coach-stay-alive-5v-module", "735690d2a457632b4941d533786c234a389c17d1",
        "Railway lamp and audio supply", "holdout", "TPS54302DDCR",
        "https://www.ti.com/lit/ds/symlink/tps54302.pdf",
        "buck", (7.,14.,21.),5.,0.15,0.88, ("J1.1","J2.1"), ("J3.1","J4.1"), ("FB","BOOT"),
        ("Working rail range 8 to 22 V. The 27 V transient, reservoir and charger, DCC integrity, inrush, hold-up and thermal behavior are unverified.",
         "One polarity DC probe. In reverse, the opposite pair conducts. Rerun with reversed source for that condition.",
         "47 uH inductance targets continuous load current at 150 mA. Exact magnetic, bias, transient and stability qualification is open."),
        "Assume a 1 V conducting bridge pair from 8,15,22 V track. TPS54302 nominal clock for active cycles. Light-load skipping and spread spectrum are excluded.",
        rectifier=("D1.2","D1.1","D4.2","D4.1")),
    "r9cap": Brief(
        "supercap-dregs-five-volt", "67a109af587624cb3e03bf1fec11321e37b2fc56",
        "Hand-crank supercapacitor to 5 V", "holdout", "TPS61022RWUR",
        "https://www.ti.com/lit/ds/symlink/tps61022.pdf",
        "boost", (0.9,2.,2.7),5.,0.25,0.85, ("C3.1","C3.2"), ("J2.1","J2.4"), ("FB","RUN"),
        ("Precharged 100 F can, crank disconnected during the probe. Verify actual can, allowable inrush and ripple before using it.",
         "The external RUN input needs an independently powered hysteretic latch. End-of-discharge cutoff, short protection and restart were not evaluated.",
         "Generic capacitance and magnetics require specific parts and temperature-dependent saturation and bias data."),
        "TPS61022 in forced PWM. The low input corner is a running state after startup above 1.8 V, with 600 kHz below 1 V per the datasheet."),
    "r9desk": Brief(
        "desk-loop-supply-24v-from-usb", "b60b5bcc3d0ece15194ef7d2dbd3fba3a0a52e20",
        "Desk loop supply", "holdout", "TPS61170DRVR",
        "https://www.ti.com/lit/ds/symlink/tps61170.pdf",
        "boost", (4.5,5.,5.25),24.,0.05,0.85, ("J1.1","J1.2"), ("J2.1","J3.1"), ("FB","COMP","RC"),
        ("This step-up stage assumes a protected input harness. USB-C negotiation, current limiting and output disconnect, fault handling and indicators are outside the fixture.",
         "Exposed pad grounded. Only pin 3 is probed for return current as no bond-wire or thermal-pad sharing data was supplied.",
         "Nominal compensator, output ripple and polarity protection require further review. Do not use as a standalone source."),
        "TPS61170 PWM, external rectifier. Clock limits specified at 3.6 V input are treated as sensitivity corners at 5 V. Forward drop omitted from swing."),
    "r9stamp": Brief(
        "stamp-3v3-edge-pad-regulator", "16cee76d4fbe584d2187b2eda97695bc73545466",
        "Castellated 3.3 V supply", "replication", "AP63203WU-7",
        "https://www.diodes.com/datasheet/download/AP63200-AP63201-AP63203-AP63205.pdf",
        "buck", (5.,12.,15.),3.3,2.,0.9, ("J1.1","J2.1"), ("J5.1","J4.1"), ("EN","BST"),
        ("One row of 0.6 mm finished plated half-holes, 2.54 mm pitch. Host ties both returns through external circuitry.",
         "Host heat spreading, panelization, height tolerance, EMI, idle draw and plug-in overshoot remain unverified.",
         "Generic capacitor and magnetic ratings are selection targets. Qualify bias, height, saturation and temperature before use."),
        "AP63203 with internal pullup. Nominal clock and ideal CCM duty. Spread spectrum is represented by frequency sensitivity endpoints only."),
}


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=1, allow_nan=False) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def observations(netlist, case):
    """Declare only roles justified by a pin and an attached divider or bootstrap."""
    controller, = [p for p in netlist["parts"] if p["ref"] == "U1" and p["mpn"] == case.part]
    pins = {p["name"]:p["net"] for p in controller["pins"].values()}
    links = {}
    for p in netlist["parts"]:
        if len(p["pins"]) != 2 or p["dnp"]:
            continue
        between = frozenset(end["net"] for end in p["pins"].values())
        links.setdefault((p["category"],between),[]).append(p["ref"])

    def bridge(kind,a,b):
        return sorted(links.get((kind,frozenset((a,b))),[]))

    victims, followers = [], []
    assumptions = ["Schematic proximity review only. No measured pickup, phase delay or transfer function."]
    proof = [case.part,case.vendor_sheet]
    fb = pins["FB"]
    if fb == "VOUT":
        assumptions.append("The fixed-output sense pin shares the driven output. No separate divider node.")
    else:
        high, low = bridge("resistor","VOUT",fb), bridge("resistor",fb,pins["GND"])
        if not high or not low:
            raise ValueError("feedback declaration requires two verified divider legs")
        victims.append(fb)
        proof.append(f"U1 FB divider {'/'.join(high)} and {'/'.join(low)}")
        assumptions.append("The feedback divider tap is sensitive to injected current. Divider and capacitor impedance vary with frequency.")
    for label in ("BST","BOOT","BS"):
        if label not in pins:
            continue
        net = pins[label]
        capacitor = bridge("capacitor_ceramic",net,pins["SW"])
        if not capacitor or net == pins["SW"]:
            raise ValueError("bootstrap declaration requires a dedicated capacitor to SW")
        followers.append(net)
        proof.append(f"U1 {label} referenced to SW through {'/'.join(capacitor)}")
        assumptions.append("Bootstrap voltage rides on the switch transition. Ripple, driver current and skew remain unmodeled.")
    return dict(victims=victims,followers=followers,source=" ".join(proof),assumptions=assumptions)


def evidence(case, record, netlist, geometry):
    """Bind probes by terminal, not by assumptions about KiCad net naming."""
    mpn = case.part
    if record["mpn"] != mpn or netlist["design"] not in CASES:
        raise ValueError("inconsistent controller or design")
    by_pin = {f"{ref}.{pad}": net["name"] for net in netlist["nets"] for ref, pad in net["nodes"]}
    pins = next(p["pins"] for p in netlist["parts"] if p["ref"] == "U1" and p["mpn"] == mpn)
    pin = {value["name"]: "U1." + key for key, value in pins.items()}
    vi, vo, sw, gnd = "VIN", "VOUT", "SW", "GND"

    def leg(net, src, dst):
        if src == dst or by_pin[src] != net or by_pin[dst] != net:
            raise ValueError(("invalid terminal pair", net, src, dst, by_pin[src], by_pin[dst]))
        return [net, src, dst]

    source, load = case.source, case.load
    flows = {}

    def inject(net, a, b, amps):
        leg(net, a, b)
        f = flows.setdefault(net, {})
        f[a] = f.get(a, 0.) + amps
        f[b] = f.get(b, 0.) - amps

    low, vin, high = case.v_in
    vo_nom, io = case.v_out, case.i_out
    ii = vo_nom * io / (case.eta * vin)
    buck = case.topology == "buck"
    if case.rectifier:
        rail_p, feed, ret, rail_n = case.rectifier
        inject(by_pin[rail_p], source[0], rail_p, ii)
        inject(by_pin[rail_n], rail_n, source[1], ii)
    else:
        feed, ret = source
    if buck:
        drive = [leg(vi, "C1.1", pin["VIN"]), leg(gnd, pin["GND"], "C1.2")]
        inject(vi, feed, pin["VIN"], ii)
        inject(sw, pin["SW"], "L1.1", io)
        inject(vo, "L1.2", load[0], io)
    elif case.topology == "boost":
        out = pin.get("VOUT", "D1.1")
        drive = [] if "VOUT" in pin else [leg(sw, pin["SW"], "D1.2")]
        drive.extend((leg(vo, out, "C2.1"), leg(gnd, "C2.2", pin["GND"])))
        inject(vi, feed, "L1.1", ii)
        inject(sw, "L1.2", pin["SW"], ii)
        if "VOUT" not in pin:
            inject(sw, pin["SW"], "D1.2", io)
        inject(vo, out, load[0], io)
    else:
        raise ValueError(case.topology)
    # Signed terminal injection, including simultaneous return through U1.
    inject(gnd, load[1], pin["GND"], io)
    inject(gnd, pin["GND"], ret, ii)
    for name, loads in flows.items():
        if not math.isclose(math.fsum(loads.values()), 0, abs_tol=1e-12):
            raise ValueError(("net is unbalanced", name, loads))

    clock = record["params"]["clock_kHz"]
    src = next(s for s in record["sources"] if s["id"] == "ds")
    provenance = f"{mpn}, {src['revision']}, {clock['loc']}. {case.vendor_sheet}"
    assumptions = [
        case.assumption,
        "One hard charge and discharge per active cycle. Equal rise and fall durations of 5 ns nominal, 2 ns fast and 10 ns slow are sensitivity assumptions. No measured edge rates.",
        f"Ideal CCM duty. Input DC current uses {case.eta:.0%} assumed efficiency for matched probes. Divider and bias currents excluded.",
        "Layout sensitivity only. No measured silicon switching loss, product efficiency or EMI compliance claim.",
    ]

    rails = {}

    def corner(name, v, u, rate, edge):
        rails[name] = dict(V_in_V=v, V_out_V=u)
        frequency = clock.get(rate,clock["typ"])
        if rate not in clock and "spread_spectrum_pct" in record["params"]:
            jitter = record["params"]["spread_spectrum_pct"]["typ"]/100
            frequency *= 1 + {"min":-jitter,"max":jitter}[rate]
        if v <= 1.0 and "clock_vin1V_kHz" in record["params"]:
            frequency = record["params"]["clock_vin1V_kHz"]["typ"]
        return dict(name=name, frequency_Hz=1e3*frequency,
                    swing_V=v if buck else u, rise_s=edge, fall_s=edge,
                    duty=u/v if buck else 1-v/u, current_A=io if buck else u*io/(v*case.eta))

    corners = [corner("nominal", vin, vo_nom, "typ", 5e-9),
               corner("low_input_slow", low, vo_nom, "min", 1e-8),
               corner("high_input_fast", high, vo_nom, "max", 2e-9)]
    corners.extend(corner(n, vin, v, "typ", 5e-9) for n, v in case.alternate_outputs)
    extra = {}
    if case.split != "pilot":
        extra["probe_notes"] = case.limitations
    if not buck:
        extra.update(rails=rails, duty_convention="low-side energy storage fraction, 1 - Vin/Vout")
        assumptions.append("Duty is the low-side energy storage fraction 1 - Vin/Vout. Node high time is complementary.")
    categories = {p["ref"]:p["category"] for p in netlist["parts"]}
    fixed = {ref: ("connector" if categories[ref] == "connector" else "user") for ref in geometry["fixed"]}
    return dict(
        fixed=fixed, loads=flows, checks=dict(loops=dict(bypass=dict(drive=drive))), plan=dict(drive=drive),
        roles=dict(compact=[sw], preserve_nets=list(case.sense)),
        observations=observations(netlist,case),
        switching={"schema":"haslam.review.switching/1", "nodes":{sw:dict(
            drive="bypass", corners=corners, source=provenance, assumptions=assumptions)}},
        operating=dict(controller="U1", part=mpn, topology=case.topology, vin=vi, vout=vo,
                       V_in_V=vin, V_out_V=vo_nom, I_out_A=io, I_in_A=ii, pins=pin, **extra),
        brief=dict(title=case.title, seeds=SEEDS, human=False, split=case.split, limitations=case.limitations),
        provenance=dict(path=f"tools/research/board-briefs/briefs/{case.slug}.md",
                        revision=BRIEFS_REV, prompt_blob=case.prompt_blob, human=False,
                        component_record=f"tools/research/converter/parts/controller/{mpn}.json",
                        manufacturer_source=provenance, limitations=case.limitations,
                        netlist_sha256=sha256(json.dumps(netlist,sort_keys=True).encode()).hexdigest()))


def contracts(name, root, source, dest):
    case = CASES[name]
    record = read(root / "tools/research/converter/parts/controller" / (case.part + ".json"))
    outputs = evidence(case, record, read(source / "netlist.json"), read(source / "board.json"))
    for key, body in outputs.items():
        save(dest / (key + ".json"), body)
