# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamsynth.jlc: the part JLC sells under an LCSC code is the part on the card, a resistor is bought at the rating
its card asks, and a failed lookup is a failure (audit 2026-12-24, 09-synth-and-parts findings 4 and 6). Records are
real JLC answers; no network."""
import json
import sys
import textwrap
import types
from pathlib import Path

import pytest

from haslamsynth import cli, jlc
from haslamsynth.build import load_design

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pipeline  # noqa: E402

LDO = dict(lcsc="C51118", model="AP2112K-3.3TRG1", brand="Diodes Incorporated", spec="SOT-25-5", basic=False, stock=9000,
           at="2026-12-24", describe="600mA Fixed 3.3V Positive electrode 6V SOT-25-5 LDO")
R10K = dict(lcsc="C25804", model="0603WAF1002T5E", brand="UNI-ROYAL(Uniroyal Elec)", spec="0603", basic=True, stock=9e6,
            at="2026-12-24", describe="100mW Thick Film Resistors 75V ±100ppm/℃ ±1% 10kΩ 0603 Chip Resistor")


def design(tmp_path, code="C51118", r='R("10k", "0603")', cache=None):
    (tmp_path / "design.py").write_text(textwrap.dedent(f'''
        from haslamsynth import Design
        from haslamsynth.lib import IC, PinDef, R


        def build():
            d = Design("ident")
            d.net("GND", v=0, kind="ground")
            d.domain("LV", ref="GND")
            d.net("A", domain="LV", v=(0, 3.3))
            b = d.block("b")
            u = b.add(IC("AP2112K-3.3TRG1", [PinDef("1", "A"), PinDef("2", "GND")], "Package_TO_SOT_SMD:SOT-23-5",
                         fields={{"LCSC": "{code}"}}), ref="U1")
            r = b.add({r}, ref="R1")
            d.nets["A"].connect(u["A"], r[1]); d.nets["GND"].connect(u["GND"], r[2])
            return d
    '''))
    if cache is not None:
        (tmp_path / "jlc.json").write_text(json.dumps(cache))
    return tmp_path / "design.py"


def findings(path):
    d = load_design(path).finalize()
    jlc.apply(d, path.with_name("jlc.json"))
    out = []
    jlc.stock_findings(d, path.with_name("jlc.json"), lambda c, s, m, o=(): out.append((c, s, m)))
    return [x for x in out if x[0].startswith("bom.part_")]


def test_the_right_part_is_clean(tmp_path):
    assert findings(design(tmp_path, cache={"LCSC|C51118": LDO, "R|10k|0603|1%": R10K})) == []


def test_a_code_of_another_part_is_an_error(tmp_path):
    f = findings(design(tmp_path, code="C25804", cache={"LCSC|C25804": R10K, "R|10k|0603|1%": R10K}))
    assert [x[:2] for x in f] == [("bom.part_identity", "error")]
    assert "0603WAF1002T5E" in f[0][2] and "AP2112K-3.3TRG1" in f[0][2] and "package 0603" in f[0][2]


def test_same_mpn_in_another_package_is_an_error(tmp_path):
    f = findings(design(tmp_path, cache={"LCSC|C51118": dict(LDO, spec="SOT-89-3"), "R|10k|0603|1%": R10K}))
    assert [x[:2] for x in f] == [("bom.part_identity", "error")] and "SOT-89-3" in f[0][2]


def test_unknown_and_unlisted_codes_say_so(tmp_path):
    f = findings(design(tmp_path, cache={"R|10k|0603|1%": R10K}))
    assert [x[:2] for x in f] == [("bom.part_unverified", "warning")] and "C51118 (U1)" in f[0][2]
    f = findings(design(tmp_path, cache={"LCSC|C51118": dict(lcsc="C51118", missing=True, stock=0, at="2026-12-24"),
                                         "R|10k|0603|1%": R10K}))
    assert [x[:2] for x in f] == [("bom.part_identity", "error")] and "no such part" in f[0][2]


def test_hand_picked_passive_is_compared_by_value(tmp_path):
    f = findings(design(tmp_path, r='R("1k", "0603", fields={"LCSC": "C25804"})',
                        cache={"LCSC|C51118": LDO, "LCSC|C25804": R10K}))
    assert [x[:2] for x in f] == [("bom.part_identity", "error")] and "value 10k, not 1k" in f[0][2]


@pytest.mark.parametrize("card,model,want", [
    ("LTC3130EMSE#PBF", "LTC3130EMSE#TRPBF", "same"), ("BSS138,215", "BSS138", "same"), ("TPS62933DRLR", "TPS62933", "suffix"),
    ("AP3012", "AP301", "other"), ("2N7002", "BSS84", "other"), ("SMAJ15A", "SMAJ15CA", "other"),
    ("TPS7A2033PDBVR", "TPS7A2018PDBVR", "other")])
def test_mpn_relation(card, model, want):
    assert jlc.mpn_relation(card, model) == want == jlc.mpn_relation(model, card)


@pytest.mark.parametrize("fp,spec,want", [
    ("Package_TO_SOT_SMD:SOT-23", "SOT-23-3L", False), ("Package_TO_SOT_SMD:SOT-23-5", "SOT-25", False),
    ("Package_TO_SOT_SMD:SOT-23-5", "SOT-23-6", True), ("Package_TO_SOT_SMD:SOT-353_SC-70-5", "SOT-23-5", True),
    ("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOP-8", False), ("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "MSOP-8", True),
    ("Package_DFN_QFN:WQFN-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm", "WQFN-16(3x3)", False),
    ("Package_DFN_QFN:WQFN-16-1EP_3x3mm_P0.5mm_EP1.6x1.6mm", "QFN-16-EP(4x4)", True),
    ("Package_SON:WSON-10-1EP_2.5x2.5mm_P0.5mm", "WSON-10-EP(2.5x2.5)", False),
    ("Diode_SMD:D_SMA", "DO-214AC(SMA)", False), ("Diode_SMD:D_SMA", "SMB", True),
    ("Package_TO_SOT_SMD:SOT-223-3_TabPin2", "SOT-223-4", False), ("Package_TO_SOT_SMD:SOT-23-6", "TSOP-6", False),
    ("Package_TO_SOT_SMD:SOT-23-5", "TSOP-6", True), ("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOIC-8-208mil", True),
    ("Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOIC-8_150mil", False),
    ("Resistor_SMD:R_0603_1608Metric", "0402", True), ("Connector_JST:JST_PH_B2B-PH-K_1x02", "Plugin,P=2mm", None)])
def test_package_conflict(fp, spec, want):
    assert jlc.package_conflict(fp, spec)[0] is want


def _r(desc, code, spec="0603"):
    return dict(componentCode=code, describe=desc, componentSpecificationEn=spec, componentModelEn=code,
                componentBrandEn="X", componentLibraryType="base", stockCount=5000)


def test_a_stated_rating_is_bought(tmp_path, monkeypatch):
    """p_max=0.5 on an 0603 got a 0.1 W part, and the power warning went away with it."""
    rows = [_r("100mW 75V ±1% 10kΩ 0603", "C1"), _r("500mW 75V ±1% 10kΩ 0603", "C2")]
    monkeypatch.setattr(jlc, "_search", lambda q, **k: rows)
    monkeypatch.setattr(jlc, "lookup", lambda c: dict(LDO, lcsc=c))
    for r, code in (('R("10k", "0603", p_max=0.5)', "C2"), ('R("10k", "0603")', "C1")):
        (tmp_path / "jlc.json").unlink(missing_ok=True)
        d = load_design(design(tmp_path, r=r)).finalize()
        jlc.resolve(d, tmp_path / "jlc.json", log=lambda *a: None, suggest_basic=False)
        jlc.apply(d, tmp_path / "jlc.json")
        assert {p.ref: jlc.lcsc_of(p) for p in d.all_parts()}["R1"] == code
    rows.pop()
    (tmp_path / "jlc.json").unlink()
    d = load_design(design(tmp_path, r='R("10k", "0603", p_max=0.5)')).finalize()
    jlc.resolve(d, tmp_path / "jlc.json", log=lambda *a: None, suggest_basic=False)
    assert jlc.apply(d, tmp_path / "jlc.json"), "no 0.5 W part: left open, not bought at 0.1 W"


@pytest.mark.parametrize("text,watt", [("1/10W", 0.1), ("1/4 W", 0.25), ("100mW", 0.1), ("0.5W", 0.5), ("62.5mW", 0.0625)])
def test_stated_power_is_read(text, watt):
    """1/10W was read as 10 W, so it served a 0.5 W card."""
    c = _r(f"{text} 75V ±1% 10kΩ 0603", "C1")
    assert jlc.matches(f"R|10k|0603|1%|{watt:g}W", c)
    assert "rated" in jlc.mismatch(f"R|10k|0603|1%|{watt * 1.01:g}W", c)


def test_a_cached_choice_is_asked_again(tmp_path, monkeypatch):
    rows = [_r("100mW 75V ±1% 10kΩ 0603", "C1"), _r("100mW 75V ±1% 10kΩ 0603", "C2")]
    asked = []
    monkeypatch.setattr(jlc, "_search", lambda q, **k: rows[1:])
    monkeypatch.setattr(jlc, "lookup", lambda c: asked.append(c) or (dict(LDO, lcsc=c) if c != "C1" else None))
    old = {"R|10k|0603|1%": dict(R10K, lcsc="C1", at="2026-01-01"), "LCSC|C51118": LDO}
    d = load_design(design(tmp_path, cache=old)).finalize()
    cache = jlc.resolve(d, tmp_path / "jlc.json", log=lambda *a: None, suggest_basic=False)
    assert "C1" in asked and cache["R|10k|0603|1%"]["lcsc"] == "C2"


def test_failed_lookup_fails_the_command_and_the_stage(tmp_path, monkeypatch, capsys):
    """An offline `haslamsynth jlc` returned 0, and the build stage overwrote its exit code anyway."""
    def offline(*a, **k):
        raise OSError("no route to host")
    monkeypatch.setattr(jlc, "_search", offline)
    monkeypatch.setattr(jlc, "lookup", offline)
    path = design(tmp_path)
    assert cli.main(["jlc", str(path)]) == 1
    assert "FAILED: no answer from JLC for 2 parts" in capsys.readouterr().out
    got = {}
    monkeypatch.setattr(pipeline, "sh", lambda cmd, log, **k: (1, "x\njlc: FAILED: no answer") if "jlc" in cmd else (0, "0 errors"))
    c = types.SimpleNamespace(dd=tmp_path, out=tmp_path, work=tmp_path, power=tmp_path / "power.json",
                              record=lambda s, ok, detail, **k: got.update(ok=ok, detail=detail))
    pipeline.st_build(c, None)
    assert got["ok"] is False and "0 errors" in got["detail"] and "no answer" in got["detail"]
