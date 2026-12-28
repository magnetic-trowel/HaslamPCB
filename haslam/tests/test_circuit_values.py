# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Value, net-name and package parsers of haslam.circuit.values."""
import pytest

from haslam.circuit import capacitors, values as V


@pytest.mark.parametrize('text,farads', [
    ('100nF', 100e-9), ('0.1uF/16V', 0.1e-6), ('4u7', 4.7e-6), ('22p', 22e-12), ('1µF', 1e-6), ('0.1', 0.1e-6),
    ('10uF 25V X5R', 10e-6), ('CC0402_100NF_50V_10%_X7R', 100e-9), ('470µF', 470e-6), ('', None), ('100', 100e-12),
    ('.1uF', 0.1e-6), ('.01u', 0.01e-6), ('.1uF/50V', 0.1e-6), ('1.5uF', 1.5e-6),
    ('0U1', 0.1e-6), ('4N7', 4.7e-9), ('10U', 10e-6),      # upper-case RKM codes: 0U1 read 0 F (listofoptions)
])
def test_capacitance(text, farads):
    got = V.capacitance(text)
    assert (got is None and farads is None) or got == pytest.approx(farads)


@pytest.mark.parametrize('text,ohms', [
    ('10k', 10e3), ('4K7', 4.7e3), ('0R05', 0.05), ('R050', 0.05), ('50m', 0.05), ('2.2 kOhm', 2.2e3), ('0', 0.0),
    ('1M', 1e6), ('120R', 120.0), ('10k/R0402', 10e3), ('R0402', None), ('5.1K 1%', 5.1e3),
    ('.5', 0.5), ('.47R', 0.47), ('.25W', None),
])
def test_resistance_ignores_package_codes(text, ohms):
    """'R0402' is a package code, not 0.0402 ohm (suite run failure mode)."""
    got = V.resistance(text)
    assert (got is None and ohms is None) or got == pytest.approx(ohms)


@pytest.mark.parametrize('text,henries', [
    ('10uH', 10e-6), ('4.7 uH', 4.7e-6), ('2u2', 2.2e-6), ('33n', 33e-9), ('IND_2.2UH_20%_BOURNS', 2.2e-6), ('10uH 3A', 10e-6),
    ('.33uH', 0.33e-6), ('.1u', 0.1e-6),
])
def test_inductance(text, henries):
    assert V.inductance(text) == pytest.approx(henries)


@pytest.mark.parametrize('text,hz', [('8MHz', 8e6), ('32.768kHz', 32768.0), ('32768Hz', 32768.0), ('32k768', 32768.0), ('12M', 12e6),
                                         ('.5MHz', 0.5e6)])      # was read as 5 MHz
def test_frequency(text, hz):
    assert V.frequency(text) == pytest.approx(hz)


@pytest.mark.parametrize('text,volts', [('10uF 25V', 25.0), ('6V3', 6.3), ('.1uF 16V', 16.0), ('.5V', 0.5)])
def test_rated_voltage(text, volts):
    assert V.rated_voltage(text) == pytest.approx(volts)


@pytest.mark.parametrize('name,volts', [
    ('+3V3', 3.3), ('3.3V', 3.3), ('/Power/+1V8', 1.8), ('VCC_12V', 12.0), ('12V0', 12.0), ('P3V3', 3.3), ('-12V', -12.0),
    ('+5VA', 5.0), ('VDD3V3', 3.3), ('12P0V', 12.0), ('VCC', None), ('VBUS', None), ('GPIO2V', None), ('SDA', None),
    # bare signed numbers (Altium/Eagle imports) and Altium port-named nets
    ('+12', 12.0), ('-5', -5.0), ('+3.3', 3.3), ('+12_ISO', 12.0), ('Net3V3_1', 3.3), ('Net4V5_1', 4.5), ('+1', None),
    ('NetC136_1', None), ('+', None),
])
def test_net_voltage(name, volts):
    got = V.net_voltage(name)
    assert (got is None and volts is None) or got[0] == pytest.approx(volts)


def test_clean_net_names():
    n = V.clean_net('/Sheet A/~{RESET}')
    assert n.short == 'RESET' and n.active_low
    assert V.clean_net('Net-(U1-Pad2)').auto
    assert V.clean_net('unconnected-(U3-NC-Pad4)').unconnected
    assert V.clean_net('/SDC0_D1{slash}JTAG_TMS').short == 'SDC0_D1/JTAG_TMS'


def test_package():
    assert V.package('Capacitor_SMD:C_0402_1005Metric').size == '0402'
    assert V.package('Capacitors SMD:CAPC1608X90N').size == '0603'
    assert capacitors.of('', 'Capacitor_THT:CP_Radial_D5.0mm_P2.00mm').polarized
    assert capacitors.of('', 'Capacitor_SMD:CP_Elec_6.3x5.4').polarized
    assert not capacitors.of('', 'Capacitor_SMD:C_0805_2012Metric').polarized


@pytest.mark.parametrize("fn,text,want", [
    (V.capacitance, "4,7uF", 4.7e-6), (V.capacitance, "0,1uF", 0.1e-6), (V.capacitance, "10uF,25V", 10e-6),
    (V.capacitance, "C1,10uF", 10e-6), (V.resistance, "1,5k", 1500.0), (V.resistance, "0603,10k", 10e3),
    (V.inductance, "2,2uH", 2.2e-6), (V.rated_voltage, "10uF 6,3V", 6.3),
])
def test_decimal_comma_is_a_decimal_point_before_a_unit(fn, text, want):
    """'4,7uF' is 4.7 uF (it read as 7 uF: the comma was a separator); a comma between fields still separates."""
    assert fn(text) == pytest.approx(want)


@pytest.mark.parametrize("text", ["1% 4.7k", "4.7k 1%", "±1% 4.7k", "4.7k/0.1 %"])
def test_resistance_skips_the_tolerance(text):
    assert V.resistance(text) == pytest.approx(4700.0)


@pytest.mark.parametrize("fn,text,want", [
    (V.frequency, "32,768kHz", 32768.0), (V.frequency, "32.768kHz", 32768.0), (V.frequency, "32,768Hz", 32768.0),
    (V.frequency, "32.768 Hz", 32768.0), (V.frequency, "4,096MHz", 4.096e6), (V.frequency, "11,059MHz", 11.059e6),
    (V.frequency, "25,000MHz", 25e6), (V.frequency, "3,5795MHz", 3.5795e6),
    (V.capacitance, "0,001uF", 1e-9), (V.capacitance, "1,000,000pF", 1e-6), (V.capacitance, "1.000.000pF", 1e-6),
    (V.resistance, "1,234.5", 1234.5), (V.resistance, "1.234,5", 1234.5), (V.resistance, "10k 0,1%", 10e3),
    (V.capacitance, "100nF 1,000V", 100e-9),
])
def test_digit_groups_the_text_or_the_part_settles(fn, text, want):
    """Both notations (decimal point with thousands comma, decimal comma with thousands point) read alike where
    only one reading is possible: a standard crystal frequency, a zero before the separator, two separators,
    repeated groups, a group that belongs to another field."""
    assert fn(text) == pytest.approx(want)
    assert V.ambiguity(text, fn.__name__) is None


@pytest.mark.parametrize("kind,text,taken,other", [
    ("capacitance", "1,000pF", 1e-9, 1e-12), ("capacitance", "4,700 pF", 4.7e-9, 4.7e-12),
    ("resistance", "4,990", 4990.0, 4.99), ("inductance", "1,000uH", 1e-3, 1e-6),
    ("rated_voltage", "100nF 1,000V", 1000.0, 1.0), ("frequency", "2,400 kHz", 2.4e6, 2400.0),
    ("capacitance", "4.700nF", 4.7e-9, 4.7e-6), ("resistance", "4.990k", 4990.0, 4.99e6),
])
def test_a_group_that_reads_two_ways_is_guessed_and_reported(kind, text, taken, other):
    """One separator and exactly three digits is a decimal in one notation and thousands in the other, 1000 times
    apart. A comma is read as thousands, a point as a decimal point; both are reported with the other reading."""
    a = V.ambiguity(text, kind)
    assert a["what"] == "notation" and a["other"] == pytest.approx(other)
    assert getattr(V, kind)(text) == pytest.approx(taken) and a["taken"] == pytest.approx(taken)


@pytest.mark.parametrize("kind,text,taken,other", [
    ("capacitance", "100", 100e-12, 100e-6), ("capacitance", "10", 10e-12, 10e-6), ("capacitance", "4.7", 4.7e-6, 4.7e-12),
    ("capacitance", "104", 100e-9, 104e-12), ("capacitance", "473", 47e-9, 473e-12),
    ("inductance", "10", 10e-6, 10e-9), ("inductance", "101", 100e-6, 101e-6),
    ("resistance", "103", 10e3, 103.0), ("resistance", "4992", 49.9e3, 4992.0),
    ("frequency", "13", 13e6, 13e3),
])
def test_a_bare_number_is_read_by_the_parts_convention_and_reported(kind, text, taken, other):
    """A value with no unit: whole numbers on a capacitor are pF and decimals uF, an inductor's are uH, a crystal's
    MHz below 1000; a marking code where the plain number is no preferred value ('104' 100 nF, '103' 10 k)."""
    a = V.ambiguity(text, kind)
    assert a["what"] == "unit" and a["other"] == pytest.approx(other)
    assert getattr(V, kind)(text) == pytest.approx(taken) and a["taken"] == pytest.approx(taken)


@pytest.mark.parametrize("kind,text,want", [
    ("capacitance", "0.1", 0.1e-6), ("resistance", "100", 100.0), ("resistance", "4990", 4990.0),
    ("resistance", "250", 250.0), ("resistance", "0", 0.0), ("frequency", "12", 12e6), ("frequency", "32.768", 32768.0),
    ("frequency", "32768", 32768.0), ("frequency", "12.000", 12e6), ("capacitance", "DNP", None),
    ("capacitance", "GRM155R71C104KA88D", None),
])
def test_a_bare_number_the_part_settles_is_not_reported(kind, text, want):
    got = getattr(V, kind)(text)
    assert (got is None and want is None) or got == pytest.approx(want)
    assert V.ambiguity(text, kind) is None
