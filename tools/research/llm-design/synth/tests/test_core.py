# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""IR and check behaviour that does not need KiCad (all parts use generated symbols)."""
import pytest

from haslamsynth import Design, DesignError, Isolation, PinDef, Ratings, VLimit
from haslamsynth.checks import Checker
from haslamsynth.ir import PartDef
from haslamsynth import sexpr


def two_pin(name, v_max=None, cat="resistor", p_max=None, value="1k"):
    return PartDef(mpn=name, value=value, category=cat, footprint="Resistor_SMD:R_0603_1608Metric",
                   pins=[PinDef(1, "A"), PinDef(2, "B")], ratings=Ratings(v_max=v_max, p_max=p_max))


def opto(grade="reinforced", v_iso=5000):
    return PartDef(mpn="OPTO", category="opto", footprint="Package_DIP:SMDIP-4_W9.53mm",
                   pins=[PinDef(1, "A", "passive"), PinDef(2, "K", "passive"), PinDef(3, "E", "passive"),
                         PinDef(4, "C", "passive")],
                   ratings=Ratings(isolation=[Isolation(("A", "K"), ("E", "C"), v_iso, grade=grade)]))


def run(d):
    return Checker(d).run()


def checks(findings, sev="error"):
    return sorted({f.check for f in findings if f.severity == sev and not f.waived_by})


def test_sexpr_round_trip():
    text = '(a "x y" (b 1 2.5) (c "q\\"uote") sym)'
    node = sexpr.loads(text)
    assert node[1] == "x y" and isinstance(node[-1], sexpr.Sym)
    assert sexpr.loads(sexpr.dumps(node)) == node


def stack(n=4, v=(10.5, 15.0)):
    """n batteries in series; each battery's domain floats on the previous positive."""
    d = Design("stack")
    d.net("GND", domain="B1", v=0, kind="ground")
    prev = "GND"
    for k in range(1, n + 1):
        if k > 1:
            d.domain(f"B{k}", ref=prev, kind="battery")
        else:
            d.domain("B1", ref="GND", kind="battery")
        d.net(f"T{k}", domain=f"B{k}", v=v, kind="power")
        prev = f"T{k}"
    return d


def test_stacked_domains_use_correlation():
    d = stack()
    ck = Checker(d.finalize())
    # adjacent taps: exactly one battery, not the loose interval difference
    assert ck.vdiff(d.nets["T3"], d.nets["T2"]) == (10.5, 15.0)
    assert ck.vdiff(d.nets["T4"], d.nets["GND"]) == (42.0, 60.0)
    assert ck.vdiff(d.nets["T4"], d.nets["T1"]) == (31.5, 45.0)


def test_voltage_rating_across_stack():
    d = stack()
    b = d.block("bal")
    r1 = b.add(two_pin("C16V", v_max=16, cat="capacitor_ceramic"))   # one battery: 94% of rating
    r2 = b.add(two_pin("R25V", v_max=25))       # across three batteries: 45 V > 25 V
    d.nets["T2"].connect(r1[1]); d.nets["T3"].connect(r1[2])
    d.nets["T1"].connect(r2[1]); d.nets["T4"].connect(r2[2])
    f = run(d)
    errs = [x for x in f if x.check == "rating.voltage" and x.severity == "error"]
    assert len(errs) == 1 and r2.ref in errs[0].objects
    warns = [x for x in f if x.check == "rating.voltage" and x.severity == "warning"]
    assert any(r1.ref in x.objects for x in warns)          # 15/16 = 94% > 80% capacitor derating


def isolated_design(part, grade="reinforced", v_test=3000):
    d = Design("iso")
    d.net("N", domain="MAINS", v=0, kind="mains")
    d.net("L", domain="MAINS", v=(-170, 170), kind="mains")
    d.net("GND", domain="SELV", v=0, kind="ground")
    d.net("IO", domain="SELV", v=(0, 3.3))
    d.domain("MAINS", ref="N", kind="mains")
    d.domain("SELV", ref="GND", kind="selv")
    d.barrier("MAINS", "SELV", grade=grade, v_work=170, creepage_mm=5.0, clearance_mm=3.0,
              standard="IEC 62368-1", v_test_rms=v_test)
    b = d.block("x")
    p = b.add(part)
    return d, b, p


def test_resistor_across_isolation_is_an_error():
    d, b, r = isolated_design(two_pin("R", v_max=1000))
    d.nets["L"].connect(r[1]); d.nets["IO"].connect(r[2])
    assert "domain.crossing" in checks(run(d))


def test_rated_optocoupler_crosses_barrier():
    d, b, u = isolated_design(opto())
    d.nets["L"].connect(u["A"]); d.nets["N"].connect(u["K"])
    d.nets["IO"].connect(u["C"]); d.nets["GND"].connect(u["E"])
    f = run(d)
    assert not {"domain.crossing", "barrier.grade", "barrier.withstand"} & set(checks(f))


def test_basic_optocoupler_fails_reinforced_barrier():
    d, b, u = isolated_design(opto(grade="basic", v_iso=2500))
    d.nets["L"].connect(u["A"]); d.nets["N"].connect(u["K"])
    d.nets["IO"].connect(u["C"]); d.nets["GND"].connect(u["E"])
    errs = checks(run(d))
    assert "barrier.grade" in errs and "barrier.withstand" in errs


def test_unconnected_and_single_pin():
    d = Design("conn")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    b = d.block("x")
    r = b.add(two_pin("R"))
    d.nets["GND"].connect(r[1])
    errs = checks(run(d))
    assert "conn.unconnected_pin" in errs and "conn.single_pin_net" in errs


def test_waiver_and_calc_limit():
    d = Design("calc")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    d.calc("Tj_Q1", 131.0, "C", expr="Ta + P*Rth", limit=125)
    f = run(d)
    assert "calc.limit" in checks(f)
    d2 = Design("calc2")
    d2.domain("D", ref="GND")
    d2.net("GND", domain="D", v=0, kind="ground")
    d2.calc("Tj_Q1", 131.0, "C", limit=125)
    d2.waive("calc.limit", "Tj_Q1", "short pulses only", by="reviewer")
    f2 = run(d2)
    assert "calc.limit" not in checks(f2) and any(x.waived_by for x in f2)


def test_double_connection_rejected():
    d = Design("dbl")
    d.domain("D", ref="GND")
    a, g = d.net("A", domain="D", v=1), d.net("GND", domain="D", v=0)
    b = d.block("x")
    r = b.add(two_pin("R"))
    a.connect(r[1])
    with pytest.raises(DesignError):
        g.connect(r[1])


def test_refdes_assignment_is_stable():
    d = Design("refs")
    for name in ("a", "b"):
        blk = d.block(name)
        blk.add(two_pin("R")); blk.add(two_pin("R"))
    d.blocks[0].add(two_pin("R"), ref="R1")
    d.finalize()
    refs = [p.ref for p in d.all_parts()]
    assert refs == ["R101", "R102", "R1", "R201", "R202"]


def test_duplicate_fixed_refdes_rejected():
    d = Design("dup")
    for name in ("a", "b"):
        d.block(name).add(two_pin("R"), ref="R1")
    with pytest.raises(DesignError):
        d.finalize()


def test_dru_lint():
    from haslamsynth import dru
    good = "(version 1)\n(rule \"a\" (condition \"A.hasNetclass('X') && B.hasNetclass('Y')\")\n" \
           "  (constraint clearance (min 3mm)) (constraint creepage (min 5mm)))\n"
    assert dru.lint(good, {"X", "Y"}) == []
    bad = "(version 1)\n(rule \"a\" (condition \"A.hasNetclazz('X')\") (constraint creepage (min 5th))" \
          " (constraint bogus (min 1mm)) (constraint creepage (min 1mm)))\n"
    probs = " | ".join(dru.lint(bad, {"X"}))
    assert "hasNetclazz" in probs and "bogus" in probs and "twice" in probs and "'th'" in probs


def mains_with_outputs():
    """Line is the root; neutral and a switched output float on it (as on a relay board)."""
    d = Design("nest")
    d.net("L", domain="LINE", v=0, kind="mains")
    d.domain("LINE", ref="L", kind="mains")
    d.domain("NEUTRAL", ref="L", kind="mains")
    d.domain("OUT1", ref="L", kind="mains")
    d.net("N", domain="NEUTRAL", v=(-170, 170), kind="mains")
    d.net("L_SW1", domain="OUT1", v=(-170, 170), kind="mains")
    d.net("GND", domain="SELV", v=0, kind="ground")
    d.domain("SELV", ref="GND")
    d.barrier("LINE", "OUT1", grade="functional", v_work=170, creepage_mm=2.5, clearance_mm=1.5)
    d.barrier("NEUTRAL", "OUT1", grade="functional", v_work=340, creepage_mm=6.4, clearance_mm=3.2)
    d.barrier("SELV", "LINE", grade="reinforced", v_work=170, creepage_mm=8, clearance_mm=8)
    return d


def test_dru_nested_domains_direct_rules_win():
    from haslamsynth.emit.project import NetClasses, dru_text
    d = mains_with_outputs()
    b = d.block("x")
    for net in ("L", "N", "L_SW1", "GND"):
        r = b.add(two_pin("R", v_max=1000))
        d.nets[net].connect(r[1], r[2])
    d.finalize()
    text = dru_text(d, NetClasses(d).build())
    rules = [ln for ln in text.splitlines() if ln.startswith('(rule "')]
    # the LINE/OUT1 barrier inherited by NEUTRAL comes before the direct NEUTRAL/OUT1 rule
    assert rules.index('(rule "IR:barrier.LINE.OUT1.inherited"') < rules.index('(rule "IR:barrier.NEUTRAL.OUT1"')
    # the reinforced barrier reaches the floating domains (outputs, neutral) too
    inh = text.split('(rule "IR:barrier.SELV.LINE.inherited"')[1].split("(rule")[0]
    assert "hasNetclass('OUT1')" in inh and "hasNetclass('NEUTRAL')" in inh
    # a parent/child barrier never applies inside the child
    lo = text.split('(rule "IR:barrier.LINE.OUT1.inherited"')[1].split("(rule")[0]
    cond = lo.split("condition")[1].split("||")
    assert not any("A.hasNetclass('OUT1')" in c and "B.hasNetclass('OUT1')" in c for c in cond)


def test_relation_names_resolve():
    d = mains_with_outputs()
    d.place.separate("SELV", "LINE")
    d.place.custom("current_path", net="L_SW1", amps=15)
    d.place.custom("label", obj="board", text="DANGER")
    f = run(d)
    assert "place.unknown_object" not in checks(f, "warning") + checks(f)
    res = d.place.resolve()
    assert res[0]["a"] == "domain:SELV" and res[1]["net"] == "net:L_SW1"


def test_i_through_and_one_hop_protector():
    from haslamsynth.lib import D, Fuse
    d = Design("prot")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    vin = d.net("VIN", domain="D", v=(0, 5.5), kind="power", i_max=0.5, external=True,
                threats=("overvoltage", "overcurrent"))
    rail = d.net("RAIL", domain="D", v=(0, 5.5), kind="power", i_max=0.5)
    b = d.block("x")
    f = b.add(Fuse(0.75, 16, "Fuse:Fuse_1206_3216Metric", ptc=True, mpn="PTC"))
    tvs = b.add(D("SMAJ5.0A", "Diode_SMD:D_SMA", 5.0, 0.01, kind="D_TVS"), i_through=0.0)
    vin.connect(f[1]); rail.connect(f[2], tvs["K"]); d.nets["GND"].connect(tvs["A"])
    fl = run(d)
    assert "protect.threat" not in checks(fl)                      # TVS one PTC in, PTC on the wire
    assert not any(x.check == "rating.current" and tvs.ref in x.objects for x in fl)


def test_stack_spacing_is_per_net_pair():
    from haslamsynth.emit.project import NetClasses, dru_text
    d = stack(n=16, v=(2.5, 4.2))
    b = d.block("mon")
    # a monitor IC touching every tap: adjacent pins are one cell apart
    afe = b.add(PartDef(mpn="AFE", category="ic", footprint="Package_SO:SSOP-28_5.3x10.2mm_P0.65mm",
                        pins=[PinDef(k, f"C{k}") for k in range(17)]))
    d.nets["GND"].connect(afe[0])
    for k in range(1, 17):
        d.nets[f"T{k}"].connect(afe[k])
    for k in range(1, 17):          # a second pin per tap so no net is single-pin
        r = b.add(two_pin("R", v_max=100))
        d.nets[f"T{k}"].connect(r[1]); (d.nets["GND"] if k == 1 else d.nets[f"T{k - 1}"]).connect(r[2])
    d.finalize()
    nc = NetClasses(d).build()
    assert max(c["clearance"] for c in nc.classes.values()) == 0.2      # no 0.6 mm on the AFE pins
    text = dru_text(d, nc)
    # far ends of the stack (60+ V) are spaced, as net pairs; adjacent taps (one cell) are not
    far = [ln for ln in text.splitlines() if ln.startswith("# functional spacing GND to") and "T16" in ln]
    assert far
    assert not any(ln.startswith("# functional spacing T15 to") and "T16" in ln.split(":")[0]
                   for ln in text.splitlines())
    assert "memberOfFootprint('U101')" in text                       # its own pads are exempt


def test_vlimit_recommended_and_directional():
    d = Design("vl")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    vdd = d.net("VDD", domain="D", v=(3.2, 3.4), kind="power")
    g = d.net("G", domain="D", v=(-10, 12))
    b = d.block("x")
    ic = b.add(PartDef(mpn="MCU", category="ic", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                       pins=[PinDef(1, "VDD", "power_in"), PinDef(2, "VSS", "power_in")],
                       ratings=Ratings(limits=[VLimit(("VDD",), ("VSS",), 4.0, v_rec=3.6)])))
    q = b.add(PartDef(mpn="FET", category="mosfet", footprint="Package_TO_SOT_SMD:SOT-23",
                      pins=[PinDef(1, "G"), PinDef(2, "S"), PinDef(3, "D")],
                      ratings=Ratings(limits=[VLimit(("G",), ("S",), 20, v_min=-8)])))
    vdd.connect(ic["VDD"]); d.nets["GND"].connect(ic["VSS"], q["S"], q["D"]); g.connect(q["G"])
    f = run(d)
    msgs = [x.message for x in f if x.check == "rating.voltage"]
    assert not any("MCU" in m for m in msgs)                       # 3.4 V within recommended 3.6 V
    assert any("FET" in m and "below its -8 V" in m for m in msgs)  # -10 V gate violates v_min


@pytest.mark.parametrize("lo,severity", [(-3, None), (-7.6, "warning"), (-9, "error")])
def test_a_directional_limit_is_derated_on_its_negative_side_too(lo, severity):
    """A gate rated -8..+20 V driven to -7.6 V (95 % of its negative rating) passed without a word."""
    d = Design("vl")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    g = d.net("G", domain="D", v=(lo, 5))
    q = d.block("x").add(PartDef(mpn="FET", category="mosfet", footprint="Package_TO_SOT_SMD:SOT-23",
                                 pins=[PinDef(1, "G"), PinDef(2, "S"), PinDef(3, "D")],
                                 ratings=Ratings(limits=[VLimit(("G",), ("S",), 20, v_min=-8)])))
    d.nets["GND"].connect(q["S"], q["D"]); g.connect(q["G"])
    assert [x.severity for x in run(d) if x.check == "rating.voltage"] == ([severity] if severity else [])


@pytest.mark.parametrize("lo,severity", [(0, None), (-0.5, "warning"), (-2, "error")])
def test_a_polarized_part_in_reverse_is_reported_from_the_first_volt(lo, severity):
    """Up to 1 V of steady reverse on a tantalum or electrolytic capacitor was not mentioned."""
    d = Design("pol")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    n = d.net("N", domain="D", v=(lo, 5))
    c = d.block("x").add(PartDef(mpn="TANT", category="capacitor", footprint="Capacitor_SMD:C_1206_3216Metric",
                                 pins=[PinDef(1, "+"), PinDef(2, "-")], ratings=Ratings(v_max=16, polarity=("1", "2"))))
    n.connect(c[1]); d.nets["GND"].connect(c[2])
    assert [x.severity for x in run(d) if x.check == "rating.polarity"] == ([severity] if severity else [])


def test_notes_are_not_object_names():
    d = mains_with_outputs()
    d.place.custom("label", obj="board", text="see B-5", note="B-5")
    assert "place.unknown_object" not in checks(run(d), "warning")


def test_inherited_barriers_strictest_wins():
    """Repro from the lead-acid encoding: barriers (B1,B4,1.5 mm) then (B1,B2,0.6 mm); a domain
    floating on B1 is covered by both inherited rules and must keep 1.5 mm to B4."""
    from haslamsynth.emit.project import NetClasses, dru_text
    d = stack(n=4)
    d.domain("X", ref="T1")
    d.net("XN", domain="X", v=(0, 5))
    d.barrier("B1", "B4", grade="functional", v_work=60, creepage_mm=1.5, clearance_mm=1.5)
    d.barrier("B1", "B2", grade="functional", v_work=15, creepage_mm=0.6, clearance_mm=0.6)
    b = d.block("x")
    for net in ("GND", "T1", "T2", "T3", "T4", "XN"):
        r = b.add(two_pin("R", v_max=100))
        d.nets[net].connect(r[1], r[2])
    d.finalize()
    text = dru_text(d, NetClasses(d).build())
    assert text.index('"IR:barrier.B1.B2.inherited"') < text.index('"IR:barrier.B1.B4.inherited"')


def test_functional_rule_not_skipped_by_netclass_clearance():
    """Repro from the Li-ion encoding: a looser inherited barrier must not beat IPC spacing
    just because a net class already had the IPC clearance."""
    from haslamsynth.emit.project import NetClasses, dru_text
    d = stack(n=4)                       # T4 - GND up to 60 V
    d.domain("SW", ref="T2")
    d.net("SWN", domain="SW", v=(-30, 30))
    d.barrier("B1", "B2", grade="functional", v_work=15, creepage_mm=0.2, clearance_mm=0.2)
    b = d.block("x")
    for net in ("GND", "T1", "T2", "T3", "T4", "SWN"):
        r = b.add(two_pin("R", v_max=100))
        d.nets[net].connect(r[1], r[2])
    d.finalize()
    text = dru_text(d, NetClasses(d).build())
    i_inh = text.index('"IR:barrier.B1.B2.inherited"')
    fn = [ln for ln in text.splitlines() if ln.startswith('(rule "IR:functional.') and "0.6mm" in ln]
    assert fn and text.index(fn[0]) > i_inh               # the 0.6 mm IPC rule comes after (wins)


def test_dc_barrier_needs_dc_working_rating():
    """Repro from the Prius encoding: a 600 Vrms-rated isolator passed an 820 V DC barrier."""
    def iso_part(**kw):
        return PartDef(mpn="ISO", category="ic", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                       pins=[PinDef(1, "A"), PinDef(2, "B")],
                       ratings=Ratings(isolation=[Isolation(("A",), ("B",), 5000, grade="reinforced", **kw)]))
    for kw, bad in (({"v_work_rms": 600}, True), ({"v_work_rms": 600, "v_work_dc": 850}, False)):
        d = Design("dcbar")
        d.net("HVN", domain="HV", v=0); d.net("HVP", domain="HV", v=(0, 820))
        d.net("GND", domain="LV", v=0)
        d.domain("HV", ref="HVN"); d.domain("LV", ref="GND")
        d.barrier("HV", "LV", grade="reinforced", v_work=820, creepage_mm=10, clearance_mm=8)
        u = d.block("x").add(iso_part(**kw))
        d.nets["HVP"].connect(u["A"]); d.nets["GND"].connect(u["B"])
        for net in ("HVP", "GND"):
            pass
        assert ("barrier.working_voltage" in checks(run(d))) is bad


def test_unused_waiver_reported():
    d = Design("uw")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    d.waive("rating.voltage", "NOTHING", "stale")
    ck = Checker(d)
    ck.run()
    ck.apply_waivers(final=True)
    assert any(f.check == "waiver.unused" for f in ck.findings)


def test_fuse_does_not_protect_loads_ahead_of_it():
    """Repro from the relay board: a supply fuse on the line input made the whole input look fused."""
    from haslamsynth.lib import Fuse
    d = Design("ahead")
    d.domain("M", ref="N")
    d.net("N", domain="M", v=0, kind="mains")
    lin = d.net("L_IN", domain="M", v=(-170, 170), kind="mains", i_max=10, external=True, threats=("overcurrent",))
    lps = d.net("L_PSU", domain="M", v=(-170, 170), kind="mains", i_max=0.2)
    b = d.block("x")
    f = b.add(Fuse(1, 250, "Fuse:Fuse_1206_3216Metric", mpn="F1A"))
    k = b.add(two_pin("CONTACT", v_max=400, cat="relay"))
    load = b.add(two_pin("PSU", v_max=400))
    lin.connect(f[1], k[1]); lps.connect(f[2], load[1]); d.nets["N"].connect(k[2], load[2])
    errs = [x for x in run(d) if x.check == "protect.threat" and x.severity == "error"]
    assert errs and k.ref in errs[0].message


def test_fixed_position_needs_source():
    d = Design("fx")
    with pytest.raises(DesignError):
        d.place.fixed("J1", 10, 10)


def test_dru_verdict_uses_haslam_dru_check():
    """haslam's static pass catches what haslamsynth's own lint does not (KiCad drops such a file)."""
    pytest.importorskip("haslam.board.dru_check")
    from haslamsynth.build import dru_verdict
    good = "(version 1)\n(rule a (constraint clearance (min 0.2mm)) (condition \"A.hasNetclass('X')\"))\n"
    bad = good.replace("A.hasNetclass('X')", "A.NetClas == 'X'")
    assert dru_verdict(good, None, {"X", "Default"}) == "ok (static checks only; KiCad's parser was not asked)"
    v = dru_verdict(bad, None, {"X", "Default"})
    assert v.startswith("FAIL: ") and "NetClas" in v


def test_dru_verdict_haslamsynth_lint_first():
    from haslamsynth.build import dru_verdict
    v = dru_verdict("(version 1)\n(rule a (constraint clearance (min 0.2um)))\n", None, {"Default"})
    assert v.startswith("FAIL: ") and "um" in v


def _current_design():
    """A 4 A ground net, a 3 A rail, a 20 mA zener node, a Schottky from a 0.9 A switch node to ground, a fuse
    and a FET in series with the rail, and a 2-contact connector carrying the rail and its return."""
    from haslamsynth.lib import D, Fuse, NMOS, Conn, PINMAP_SOT23_FET
    d = Design("cur")
    d.domain("D", ref="GND")
    gnd = d.net("GND", domain="D", v=0, kind="ground", i_max=4)
    raw = d.net("RAW", domain="D", v=(0, 14), kind="power", i_max=3)
    rail = d.net("RAIL", domain="D", v=(0, 14), kind="power", i_max=3)
    sw = d.net("SW", domain="D", v=(0, 14), kind="switching", i_max=0.9)
    zn = d.net("ZN", domain="D", v=(0, 5.6), kind="power")                  # no i_max: a bias node
    out = d.net("OUT", domain="D", v=(0, 14), kind="power", i_max=0.5)
    gate = d.net("G", domain="D", v=(0, 5), kind="signal")
    b = d.block("x")
    j = b.add(Conn(4, "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", i_max=2.0, mpn="J"))
    raw.connect(j[1], j[2]); gnd.connect(j[3], j[4])                         # 3 A over two contacts each
    f = b.add(Fuse(5, 32, "Fuse:Fuse_1206_3216Metric", mpn="F"))
    raw.connect(f[1]); rail.connect(f[2])
    z = b.add(D("Z", "Diode_SMD:D_SOD-123", 6.0, 0.08, kind="D_Zener"))
    zn.connect(z["K"]); gnd.connect(z["A"])
    s = b.add(D("S", "Diode_SMD:D_SMA", 40, 1.0, kind="D_Schottky"))
    sw.connect(s["K"]); gnd.connect(s["A"])
    q = b.add(NMOS("Q", "Package_TO_SOT_SMD:SOT-23", 30, 12, 1.0, pinmap=PINMAP_SOT23_FET))
    rail.connect(q["D"]); out.connect(q["S"]); gate.connect(q["G"])          # carries OUT's 0.5 A, not RAIL's 3 A
    return d, j, f, z, s, q


def _cur_errors(fl, part):
    return [x for x in fl if x.check == "rating.current" and part.ref in x.objects and x.severity == "error"]



def _fuse_at(i):
    from haslamsynth.lib import Fuse
    d = Design("fz")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground", i_max=i)
    raw = d.net("RAW", domain="D", v=(0, 5), kind="power", i_max=i)
    rail = d.net("RAIL", domain="D", v=(0, 5), kind="power", i_max=i)
    f = d.block("x").add(Fuse(3.3, 32, "Fuse:Fuse_1206_3216Metric", mpn="F").with_(
        symbol=None, pins=[PinDef(1, "1"), PinDef(2, "2")]))
    raw.connect(f[1]); rail.connect(f[2])
    return sorted({x.severity for x in run(d) if x.check == "rating.current" and f.ref in x.objects})


def test_a_stress_exactly_at_the_derating_limit_is_not_over_it():
    """2.475 A through a 3.3 A fuse is its 75 % derating exactly (the ratio reads 0.7500000000000001): no warning."""
    assert _fuse_at(2.475) == []
    assert _fuse_at(2.48) == ["warning"]
    assert _fuse_at(3.3) == ["warning"] and _fuse_at(3.31) == ["error"]

def test_current_ground_net_total_is_not_charged_to_branches():
    d, j, f, z, s, q = _current_design()
    fl = run(d)
    assert not _cur_errors(fl, z)                 # 20 mA zener on the 4 A ground: not 4 A
    assert not _cur_errors(fl, s)                 # Schottky carries SW's 0.9 A (< 1 A), not GND's 4 A
    assert not _cur_errors(fl, q)                 # FET path RAIL -> OUT: 0.5 A, not 3 A
    assert not _cur_errors(fl, j)                 # 3 A over two 2 A contacts, return likewise


def test_current_real_overloads_still_caught():
    from haslamsynth.lib import D, Conn
    d, j, f, z, s, q = _current_design()
    b = d.blocks["x"] if isinstance(d.blocks, dict) else d.blocks[0]
    weak = b.add(D("W", "Diode_SMD:D_SMA", 40, 0.5, kind="D_Schottky"))      # 0.5 A diode on the 0.9 A node
    d.nets["SW"].connect(weak["K"]); d.nets["GND"].connect(weak["A"])
    one = b.add(Conn(2, "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", i_max=2.0, mpn="J1"))
    d.nets["RAW"].connect(one[1]); d.nets["GND"].connect(one[2])             # 3 A through single 2 A contacts
    fl = run(d)
    assert _cur_errors(fl, weak)
    errs = _cur_errors(fl, one)
    assert len(errs) == 2                          # the RAW contact and its return
    assert all(e.objects for e in errs)


def test_current_connector_return_capped_by_ground_net():
    from haslamsynth.lib import Conn
    d = Design("taps")
    d.domain("D", ref="T0")
    t0 = d.net("T0", domain="D", v=0, kind="ground", i_max=6)
    taps = [d.net(f"T{k}", domain="D", v=(0, 13 * k), kind="power", i_max=6) for k in (1, 2, 3)]
    b = d.block("x")
    j = b.add(Conn(4, "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", i_max=8.0, mpn="J"))
    t0.connect(j[1])
    for k, n in enumerate(taps, start=2):
        n.connect(j[k])
    assert not _cur_errors(run(d), j)              # not 18 A on T0's one contact: capped at T0's 6 A


def test_netclass_width_from_real_current_not_bucket():
    from haslamsynth.emit.project import NetClasses, ipc2221_width_mm
    d = Design("w")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    a = d.net("A", domain="D", v=(0, 14), kind="power", i_max=3.3)      # bucket 5 A
    b = d.block("x")
    r = b.add(two_pin("R", v_max=50, cat="resistor"))
    a.connect(r[1]); d.nets["GND"].connect(r[2])
    d.board(width_mm=50, height_mm=40, trace_rise_c=20)
    nc = NetClasses(d).build()
    cls = nc.classes[nc.assign["A"]]
    assert cls["name"].endswith("_5A")                                    # the bucket still names the class
    assert cls["track_width"] == ipc2221_width_mm(3.3, rise_c=20)         # sized for 3.3 A at 20 C, not 5 A at 10 C
    assert cls["track_width"] < ipc2221_width_mm(5, rise_c=10)


def test_fab_profile_rules():
    from haslamsynth import fab
    p = fab.load(fab.DEFAULT)
    rules = fab.board_rules(p)
    kicad_keys = {"min_clearance", "min_copper_edge_clearance", "min_hole_clearance", "min_hole_to_hole",
                  "min_silk_clearance", "min_text_height", "min_text_thickness", "min_through_hole_diameter",
                  "min_track_width", "min_via_annular_width", "min_via_diameter"}      # KiCad 10 .kicad_pro keys
    assert set(rules) <= kicad_keys and rules["min_track_width"] >= 0.1 and rules["min_copper_edge_clearance"] >= 0.2
    assert all(v[1] for v in p["board"].values())                      # every limit says where it comes from
    text = fab.dru_rules(p)
    assert text.count("(rule ") == 3 and "annular_width (min 0.18mm)" in text
    with pytest.raises(ValueError):
        fab.load("no-such-fab")


def test_fab_profile_reaches_project_and_dru(tmp_path):
    from haslamsynth.emit.project import NetClasses, dru_text
    d = Design("f")
    d.domain("D", ref="GND")
    d.net("GND", domain="D", v=0, kind="ground")
    a = d.net("A", domain="D", v=(0, 5), kind="power")
    b = d.block("x")
    r = b.add(two_pin("R", v_max=50))
    a.connect(r[1]); d.nets["GND"].connect(r[2])
    d.board(width_mm=30, height_mm=20)
    text = dru_text(d, NetClasses(d).build())
    assert text.index('"FAB:pth_annular_width"') < len(text)          # fab rules emitted (first, design rules win)


def gate_divider(frac=None, abs_v=None, v=(-9.0, 0.0)):
    """obd-solar FRICTION #71: a PMOS gate divider PV_G = 0.636 x PV_IN, and a battery VBAT, both in one root."""
    d = Design("gate")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("PV_IN", domain="LV", v=(0, 25), kind="power")
    d.net("VBAT", domain="LV", v=(0, 24), kind="power")
    d.domain("QG", ref="PV_IN")
    d.net("PV_G", domain="QG", v=v, frac=frac, abs_v=abs_v)
    b = d.block("x")
    for net in ("GND", "PV_IN", "VBAT", "PV_G"):
        r = b.add(two_pin("R", v_max=100))
        d.nets[net].connect(r[1], r[2])
    return d.finalize()


def test_correlation_undeclared_is_the_interval_sum():
    d = gate_divider()
    ck = Checker(d)
    assert ck.vdiff(d.nets["PV_G"], d.nets["VBAT"]) == (-33.0, 25.0)      # conservative, as before
    assert ck.vdiff(d.nets["PV_G"], d.nets["PV_IN"]) == (-9.0, 0.0)


def test_correlation_frac_tracks_the_reference():
    d = gate_divider(frac=8.2 / 12.9, v=(-0.2, 0.2))
    ck = Checker(d)
    lo, hi = ck.vdiff(d.nets["PV_G"], d.nets["VBAT"])
    assert lo == pytest.approx(-24.2) and hi == pytest.approx(25 * 8.2 / 12.9 + 0.2)
    lo, hi = ck.vdiff(d.nets["PV_G"], d.nets["PV_IN"])         # Vgs: -0.364 x PV_IN, still -9.1 V at 25 V
    assert lo == pytest.approx(-25 * 4.7 / 12.9 - 0.2) and hi == pytest.approx(0.2)
    assert checks(run(d)) == ["circuit.shorted_part"]       # this fixture ties both ends of its resistors to one net


def test_correlation_abs_envelope_bounds_differences():
    d = gate_divider(abs_v=(0, 16))
    ck = Checker(d)
    assert ck.vdiff(d.nets["PV_G"], d.nets["VBAT"]) == (-24.0, 16.0)
    assert ck.vdiff(d.nets["PV_G"], d.nets["PV_IN"]) == (-9.0, 0.0)       # the tighter of the two bounds
    # an envelope the net's own ranges cannot meet is an error
    bad = gate_divider(abs_v=(30, 40))
    assert "net.correlation" in checks(run(bad))


def test_correlation_frac_on_root_domain_is_an_error():
    d = Design("x")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("A", domain="LV", v=(0, 5), frac=0.5)
    b = d.block("x")
    for net in ("GND", "A"):
        r = b.add(two_pin("R", v_max=100))
        d.nets[net].connect(r[1], r[2])
    assert "net.correlation" in checks(run(d.finalize()))


def boot_pair(tracks):
    """Two bootstraps on two switch nodes of one buck-boost (obd-solar FRICTION #43)."""
    d = Design("bb")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("SW1", domain="LV", v=(-0.3, 24.3), kind="switching")
    d.net("SW2", domain="LV", v=(-0.3, 12.4), kind="switching")
    d.domain("BST1", ref="SW1")
    d.domain("BST2", ref="SW2")
    d.net("BOOT1", domain="BST1", v=(0, 5.0))
    d.net("BOOT2", domain="BST2", v=(-0.3, 0.3) if tracks else (0, 5.0), tracks="BOOT1" if tracks else None)
    b = d.block("x")
    for net in ("GND", "SW1", "SW2", "BOOT1", "BOOT2"):
        r = b.add(two_pin("R", v_max=100))
        d.nets[net].connect(r[1], r[2])
    return d.finalize()


def test_correlation_tracks_cancels_shared_bootstrap():
    loose, tight = boot_pair(False), boot_pair(True)
    lo, hi = Checker(loose).vdiff(loose.nets["BOOT1"], loose.nets["BOOT2"])
    assert hi == pytest.approx(29.6)
    lo, hi = Checker(tight).vdiff(tight.nets["BOOT1"], tight.nets["BOOT2"])
    assert hi == pytest.approx(24.9) and lo == pytest.approx(-13.0)
    # BOOT2 against its own switch node is still the tracked bootstrap (0..5 V) plus the mismatch
    lo, hi = Checker(tight).vdiff(tight.nets["BOOT2"], tight.nets["SW2"])
    assert (lo, hi) == pytest.approx((-0.3, 5.3))
    assert checks(run(tight)) == ["circuit.shorted_part"]       # this fixture ties both ends of its resistors to one net


def test_correlation_tightens_generated_rules():
    """The over-strict 0.6 mm functional rule (FRICTION #71) goes once PV_G is declared as a fraction of PV_IN."""
    from haslamsynth.emit.project import NetClasses, dru_text

    def rules(d):
        return [ln for ln in dru_text(d, NetClasses(d).build()).splitlines() if ln.startswith('(rule "IR:functional.')]
    assert any("PV_G" in ln and "0.6mm" in ln for ln in rules(gate_divider()))
    assert not any("PV_G" in ln for ln in rules(gate_divider(frac=8.2 / 12.9, v=(-0.2, 0.2))))


def zener_design(**kw):
    """obd-solar FRICTION #20: a 27 V zener clamping a 0..30 V rail."""
    from haslamsynth.lib import Zener
    z = Zener("BZT52C27", "Diode_SMD:D_SOD-123", vz=(25.65, 27, 28.35), p_max=0.5)
    z = z.with_(symbol=None, pins=[PinDef(1, "K"), PinDef(2, "A")])      # generated symbol: no KiCad needed
    d = Design("z")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("RAIL", domain="LV", v=(0, 30), kind="power")
    b = d.block("x")
    part = b.add(z, "D1", **kw)
    d.nets["RAIL"].connect(part["K"])
    d.nets["GND"].connect(part["A"])
    r = b.add(two_pin("R", v_max=100))
    d.nets["RAIL"].connect(r[1]); d.nets["GND"].connect(r[2])
    return d.finalize()


def test_zener_rated_by_power_not_its_own_voltage():
    from haslamsynth.lib import Zener
    z = Zener("BZT52C27", "Diode_SMD:D_SOD-123", vz=(25.65, 27, 28.35), p_max=0.5)
    assert z.ratings.v_max is None and z.ratings.vz == (25.65, 27.0, 28.35)
    assert z.ratings.i_max == pytest.approx(0.5 / 28.35)                 # i_zm from P / Vz max
    with pytest.raises(ValueError):
        Zener("X", "fp", vz=(5, 4, 6), p_max=0.5)
    # 11 mA: 0.31 W of 0.5 W (62 %, inside the 80 % diode derating): no voltage finding, no power finding
    f = run(zener_design(i_through=0.011))
    assert not [x for x in f if x.check.startswith("rating.") and not x.waived_by]
    # 15 mA: 0.425 W > 80 % of 0.5 W (and 85 % of i_zm): power and current warnings, never a voltage finding
    f = run(zener_design(i_through=0.015))
    assert {x.check for x in f if x.check.startswith("rating.") and x.severity == "warning"} == \
        {"rating.power", "rating.current"}
    assert "rating.voltage" not in checks(f)
    f = run(zener_design(i_through=0.02))                               # 0.57 W: over the rating
    assert "rating.power" in checks(f)
    # nothing declared but the rail can exceed Vz: say that it conducts and ask for its current
    f = run(zener_design())
    assert any(x.check == "rating.zener" for x in f) and "rating.voltage" not in checks(f)


def test_mlcc_bias_model_matches_vendor_points():
    """component-priors.md#mlcc-dc-bias-and-esr: the model's table (typical vendor points within +/-0.15)."""
    from haslamsynth.checks import mlcc_bias_factor
    assert mlcc_bias_factor(10e-6, 3.3, "0805") == pytest.approx(0.69, abs=0.01)
    assert mlcc_bias_factor(10e-6, 5, "0402") == pytest.approx(0.20, abs=0.01)
    assert mlcc_bias_factor(100e-9, 5, "0603") == pytest.approx(0.93, abs=0.01)
    assert mlcc_bias_factor(10e-6, 3.3, "0603", "C0G") == 1.0
    assert mlcc_bias_factor(10e-6, 3.3, "0603", "Y5V") < mlcc_bias_factor(10e-6, 3.3, "0603", "X5R")
    assert mlcc_bias_factor(10e-6, 3.3, "9999") is None


def mlcc_design(value="10uF", v_rating=25, pkg="1206", rail=(0, 24), fields=None, part_fields=None):
    from haslamsynth.lib import C
    c = C(value, v_rating, pkg=pkg, dielectric="X5R", fields=fields or {})
    c = c.with_(symbol=None, pins=[PinDef(1, "1"), PinDef(2, "2")])
    d = Design("mlcc")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("RAIL", domain="LV", v=rail, kind="power")
    b = d.block("x")
    part = b.add(c, "C1", fields=part_fields)
    d.nets["RAIL"].connect(part[1])
    d.nets["GND"].connect(part[2])
    r = b.add(two_pin("R", v_max=100))
    d.nets["RAIL"].connect(r[1]); d.nets["GND"].connect(r[2])
    return d.finalize()


def test_dc_bias_reports_an_estimate():
    """FRICTION #22: the build estimates Ceff instead of asking for a vendor curve the designer cannot fetch."""
    f = [x for x in run(mlcc_design()) if x.check == "rating.dc_bias"]
    assert len(f) == 1 and f[0].severity == "warning"
    assert "estimated Ceff ~2.42 uF (24% of nominal" in f[0].message
    # a light bias: the estimate is info only
    f = [x for x in run(mlcc_design(value="1uF", rail=(0, 14))) if x.check == "rating.dc_bias"]
    assert len(f) == 1 and f[0].severity == "info" and "estimated Ceff" in f[0].message
    # a vendor figure overrides
    assert not [x for x in run(mlcc_design(fields={"Ceff": "4.1 uF at 24 V (vendor curve)"})) if x.check == "rating.dc_bias"]



def test_dc_bias_of_a_capacitor_under_1_uF():
    """Capacitors under 1 uF were skipped, also a 470 nF 0402 that keeps a third of its value; a 100 nF 0603 is not named."""
    f = [x for x in run(mlcc_design(value="470nF", v_rating=25, pkg="0402", rail=(0, 14))) if x.check == "rating.dc_bias"]
    assert len(f) == 1 and f[0].severity == "warning"
    assert not [x for x in run(mlcc_design(value="100nF", v_rating=6.3, pkg="0603", rail=(0, 5))) if x.check == "rating.dc_bias"]


def test_dc_bias_reads_the_instances_dielectric():
    """An instance field Dielectric=C0G (a part placed from an X5R definition) has no DC-bias loss: the dielectric was
    read from the definition only, while Ceff was read from both."""
    assert not [x for x in run(mlcc_design(part_fields={"Dielectric": "C0G"})) if x.check == "rating.dc_bias"]
    assert [x for x in run(mlcc_design(part_fields={"Dielectric": "X5R"})) if x.check == "rating.dc_bias"]

def standby_design(limit=15, u_off=(3e-6, 10e-6)):
    """FRICTION #13: a battery with two 10M/1M dividers, a sense divider into an IC input, a regulator fed through a
    series resistor (not a divider), and an IC whose off-state current is declared or not."""
    d = Design("standby")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.net("VBAT", domain="LV", v=(0, 24), v_typ=(11.5, 12.6, 14.8), kind="power")
    b = d.block("x")
    ic = PartDef(mpn="CONV", category="ic", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                 pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "SNS", "input"),
                       PinDef(4, "LDO", "power_in")])
    u = b.add(ic, "U1", ref="U1", i_off=u_off)
    d.nets["VBAT"].connect(u["VIN"]); d.nets["GND"].connect(u["GND"])
    mid, sns, ldo = b.net("MID", v=(0, 3)), b.net("SNS", v=(0, 3)), b.net("LDO_IN", v=(0, 24))
    for ref, ohm, a, z in (("R1", "10M", d.nets["VBAT"], mid), ("R2", "1M", mid, d.nets["GND"]),
                           ("R3", "10M", d.nets["VBAT"], sns), ("R4", "1M", sns, d.nets["GND"]),
                           ("R5", "1k", d.nets["VBAT"], ldo)):
        r = b.add(two_pin(ref, v_max=100, value=ohm), ref=ref)
        a.connect(r[1]); z.connect(r[2])
    c = b.add(two_pin("C", v_max=50, cat="capacitor_ceramic", value="10n"), ref="C1")
    mid.connect(c[1]); d.nets["GND"].connect(c[2])
    sns.connect(u["SNS"]); ldo.connect(u["LDO"])
    tvs = b.add(PartDef(mpn="TVS", category="tvs", footprint="Diode_SMD:D_SMA", pins=[PinDef(1, "K"), PinDef(2, "A")]),
                "D1", ref="D1")
    d.nets["VBAT"].connect(tvs["K"]); d.nets["GND"].connect(tvs["A"])
    d.standby_budget(limit, nets=["VBAT"], req="REQ-5")
    return d.finalize()


def test_standby_budget_sums_dividers_and_declared_currents():
    f = run(standby_design())
    info = [x for x in f if x.check == "standby.budget" and x.severity == "info"]
    assert len(info) == 1
    msg = info[0].message
    assert "R1/R2 1.15 uA" in msg and "R3/R4 1.15 uA" in msg       # 12.6 V / 11 MOhm each, from the netlist
    assert "R5" not in msg                                         # series feed of a load: counted at the load
    assert "5.29 uA typical, 12.3 uA max" in msg
    # the max sum is over 10 uA: a warning; the typical sum over the limit: an error
    assert any(x.check == "standby.budget" and x.severity == "warning" for x in run(standby_design(limit=10)))
    assert "standby.budget" in checks(run(standby_design(limit=5)))
    # a TVS on the always-on net with no i_off is listed
    assert [x.objects for x in f if x.check == "standby.undeclared"] == [["D1"]]


def test_standby_undeclared_ic():
    f = run(standby_design(u_off=None))
    assert sorted(x.objects[0] for x in f if x.check == "standby.undeclared") == ["D1", "U1"]


def test_stale_mention_after_part_swap(tmp_path):
    """FRICTION #43/#53: after TPS552892 -> LTC3115-1, notes and calcs that still name the old part are listed."""
    import json as _json
    from haslamsynth.build import MPN_HISTORY, stale_mentions
    d = Design("swap")
    b = d.block("x")
    b.add(PartDef(mpn="LTC3115EFE-1#PBF", category="ic", footprint="fp", pins=[PinDef(1, "A")]), "U1")
    (tmp_path / "design.py").write_text('c("u_loss", 1.2, "W", "TPS552892 at 27 W")\nc("ok", 1, "", "LTC3115-1 DS p.35")\n')
    (tmp_path / "DESIGN.md").write_text("The first revision used a TPS552892.\n")
    out = tmp_path / "out"
    out.mkdir()
    assert stale_mentions(d, tmp_path, out) == []                        # no history yet: nothing to compare
    assert "LTC3115EFE-1#PBF" in _json.loads((out / MPN_HISTORY).read_text())
    (out / MPN_HISTORY).write_text(_json.dumps(["TPS552892RYQR", "LTC3115EFE-1#PBF"]))
    f = stale_mentions(d, tmp_path, out)
    assert sorted(x.message.split(" names")[0] for x in f) == ["DESIGN.md:1", "design.py:1"]
    assert all(x.check == "part.stale_mention" and x.severity == "warning" for x in f)



def test_custom_footprint_needs_a_cited_drawing():
    """A custom land pattern with no cited drawing is a warning (obd-solar FRICTION.md #15)."""
    class Sym:                                  # stand-ins for the KiCad libraries: the parts use generated symbols
        def has(self, name): return True
    class FP:
        def has(self, name): return True
        def pads(self, name): return {"1", "2"}
    d = Design("fpcite")
    d.domain("D", ref="GND")
    gnd = d.net("GND", domain="D", v=0, kind="ground")
    a = d.net("A", domain="D", v=1)
    b = d.block("x")
    for src in (None, {"footprint": "DS p.12 Fig. 30"}):
        r = b.add(PartDef(mpn=f"X{bool(src)}", category="resistor", footprint="custom:X", value="1k",
                          pins=[PinDef(1, "A"), PinDef(2, "B")], source=src))
        a.connect(r[1]); gnd.connect(r[2])
    ck = Checker(d.finalize(), symlibs=Sym(), fplibs=FP())
    ck.check_library()
    assert [f.message.split(" ")[0] for f in ck.findings if f.check == "lib.footprint_uncited"] == ["R101"]   # the uncited one only


def test_zone_connect_writes_a_checked_dru_rule(tmp_path):
    """d.zone_connect: a pad served by a track (no spokes) becomes a zone_connection rule (obd-solar FRICTION.md #46)."""
    from haslamsynth.emit.project import dru_text
    d = Design("zc")
    d.domain("D", ref="GND")
    gnd = d.net("GND", domain="D", v=0, kind="ground")
    a = d.net("A", domain="D", v=1)
    r = d.block("x").add(two_pin("R"), ref="U9")
    a.connect(r[1]); gnd.connect(r[2])
    d.zone_connect("U9", [2], "none", why="DS Fig. 17: Kelvin trace to ground")
    with pytest.raises(DesignError):
        d.zone_connect("U9", [2], "spokes", why="x")
    from haslamsynth.checks import Checker
    from haslamsynth.emit.project import NetClasses
    d.finalize()
    text = dru_text(d, NetClasses(d, Checker(d)).build())
    assert "(constraint zone_connection none)" in text and "A.memberOfFootprint('U9') && (A.Pad_Number == '2')" in text
    f = tmp_path / "zc.kicad_dru"
    f.write_text(text)
    dc = pytest.importorskip("haslam.board.dru_check")
    assert dc.main([str(f)]) == 0                       # haslam dru-check accepts the file


def test_a_value_with_a_space_before_its_unit_is_not_the_bare_number():
    """'10 uF' read as 10 (farads) and '4.7 k' as 4.7 (ohms): the power check then saw 5.3 W in a 5 mW resistor."""
    from haslamsynth.units import parse_value as pv
    import pytest
    for text, want in (("10 uF", 1e-5), ("4.7 k", 4700.0), ("2.2 nF", 2.2e-9), ("1 M", 1e6), ("100 Ohm", 100.0),
                       ("100Ω", 100.0), ("1μF", 1e-6), ("1µF", 1e-6),
                       ("100n 50V", 1e-7), ("470R 1%", 470.0), ("4k7", 4700.0), ("0R1", 0.1), ("10 X7R", 10.0)):
        assert pv(text) == pytest.approx(want), text
    assert pv("4.7k5") is None and pv("10 5%") == 10.0
