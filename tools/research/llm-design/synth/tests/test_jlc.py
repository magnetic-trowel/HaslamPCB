# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamsynth.jlc: which JLC search results match a generic passive (no network)."""
from haslamsynth import jlc


def cand(desc, spec, model="M", kind="base", stock=1000):
    return dict(describe=desc, componentSpecificationEn=spec, componentModelEn=model, componentLibraryType=kind,
                stockCount=stock)


def test_resistor_value_package_tolerance():
    k = "R|4.99M|0603|1%"
    assert jlc.matches(k, cand("4.99MΩ ±1% 100mW Thick Film", "0603"))
    assert not jlc.matches(k, cand("4.99MΩ ±5% Thick Film", "0603"))       # worse tolerance
    assert not jlc.matches(k, cand("4.99MΩ ±1%", "0402"))                  # other package
    assert not jlc.matches(k, cand("4.7MΩ ±1%", "0603"))                   # other value


def test_capacitor_voltage_and_dielectric_floor():
    k = "C|100nF|0603|16V|X7R"
    assert jlc.matches(k, cand("50V 100nF X7R ±10% 0603", "0603"))         # higher voltage serves
    assert not jlc.matches(k, cand("10V 100nF X7R", "0603"))               # lower voltage does not
    assert not jlc.matches(k, cand("50V 100nF Y5V", "0603"))               # worse dielectric
    assert jlc.matches("C|10uF|1206|35V|X5R", cand("50V 10uF X7R", "1206"))  # X7R serves an X5R line
    assert not jlc.matches("C|22pF|0603|50V|C0G", cand("50V 22pF X7R", "0603"))


def test_e24_neighbours():
    assert jlc.e24_neighbours(31.6e3) == [30e3, 33e3]
    assert jlc.e24_neighbours(4.7e6) == [4.3e6, 5.1e6]           # an E24 value itself is excluded
    assert jlc.e24_neighbours(976e3) == [910e3, 1e6]


def test_basic_alternatives_for_extended_resistor(monkeypatch):
    """An extended 1 % resistor gets the nearest basic E24 values with their error (FRICTION #35)."""
    stock = {"30kΩ": ("C1", "base"), "33kΩ": ("C2", "expand")}       # 33k only extended: not suggested
    def fake_search(q, **kw):
        v = q.split()[0]
        if v not in stock:
            return []
        code, lib = stock[v]
        return [dict(componentCode=code, componentLibraryType=lib, stockCount=5000, componentSpecificationEn="0603",
                     describe=f"{v} ±1% 100mW", componentModelEn="X")]
    monkeypatch.setattr(jlc, "_search", fake_search)
    key = "R|31.6k|0603|1%"
    cache = {key: dict(lcsc="C9", basic=False)}
    log = []
    jlc._basic_alternatives(cache, [key], log.append)
    assert cache[key]["basic_alternatives"] == [dict(value="30k", lcsc="C1", err_pct=-5.06)]
    assert "nearest basic: 30k (-5.1 %, C1)" in log[0]
