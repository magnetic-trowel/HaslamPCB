# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.circuit.resolve: the brief gives every needed value a number, lists what it assumed with the facts key that
states it, and a facts file answering those keys replaces the assumptions (a stated value always wins)."""
import pytest
from circuit_fixtures import board, buck_board, mcu_parts

from haslam.circuit.brief import build
from haslam.circuit.resolve import NEEDED, MissingValue, need
from haslam.intent import facts as F


def _cell(b):
    return next(s for s in b['structures'] if s['kind'] == 'commutation_cell')


def _unnamed_bus():
    """The buck board with its 12 V input renamed so that nothing on the board states its voltage."""
    parts = buck_board() + mcu_parts()
    for f in parts:
        for p in f.pads:
            if p.net == '+12V':
                p.net = 'VIN'
    return parts


def test_every_needed_value_is_resolved_and_marked():
    b = build(board(buck_board() + mcu_parts()), facts=False)
    for s in b['structures']:
        for f in NEEDED.get(s['kind'], ()):
            assert s['excite'][f] is not None, (s['id'], f)
    c = _cell(b)
    assert c['excite']['V'] == 12.0 and 'V' not in c['excite']['assumed']        # the rail's name states it
    assert {'I', 'f_sw_Hz', 't_sw_ns'} <= set(c['excite']['assumed'])         # the board states no operating point
    facts = {a['fact'].split(' ')[0] for a in b['assumptions']}
    assert f"cells.{c['id']}.I_A" in facts and f"cells.{c['id']}.t_i_s" in facts
    for a in b['assumptions']:
        lo, hi = a['interval']
        assert lo <= a['value'] <= hi and a['source'] in ('part_table', 'derived', 'prior') and a['basis']
        # a fixed default (a class value, a fixed share of a rating) says so, and comes before what parts gave
        assert a['fixed_default'] == (a['source'] == 'prior')
        assert a['basis'].startswith("FIXED DEFAULT") == a['fixed_default']
    fixed = [a['fixed_default'] for a in b['assumptions']]
    assert fixed == sorted(fixed, reverse=True)
    assert next(a for a in b['assumptions'] if a['what'] == 'I')['fixed_default']      # 0.6 x a rating: a default


def test_unknown_bus_is_assumed_from_the_parts_and_asked_once():
    b = build(board(_unnamed_bus()), facts=False)
    c = _cell(b)
    vin = b['nets']['VIN']
    assert vin['volts'] is not None and vin['volts_assumed']['fact'] == 'nets.VIN.V_V'
    assert c['excite']['V'] == abs(vin['volts'])                               # the cell runs at its bus's assumption
    rows = [a for a in b['assumptions'] if a['subject'] in ('VIN', c['id']) and a['what'] in ('volts', 'V')]
    assert [a['fact'] for a in rows] == ['nets.VIN.V_V']                       # one question, the net's


def _regulator_board(value, vout):
    """A linear regulator on a transformer-fed input that nothing names, beside a 5 V rail."""
    from circuit_fixtures import C, IC, fp
    return board([
        IC('U1', value, 'Package_TO_SOT_THT:TO-220-3_Vertical', [('1', 'GND', 'GND', 'power_in'), ('2', 'VI', 'Net-(D1-A)', 'power_in'),
                                                                 ('3', 'VO', vout, 'power_out')]),
        C('C1', '1000uF', 'Net-(D1-A)', 'GND'), C('C2', '100nF', vout, 'GND'), C('C3', '100nF', '+5V', 'GND'),
        fp('J1', 'Conn', 'Connector_JST:JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal', [('1', '+5V', '+', 'passive'), ('2', 'GND', '-', 'passive')])])


@pytest.mark.parametrize('value, vout, sign', [('LM7812', '+12V', 1), ('LM7912', '-12V', -1)])
def test_a_linear_regulators_input_is_above_its_output_and_on_its_side_of_ground(value, vout, sign):
    b = build(_regulator_board(value, vout), facts=False)
    d = b['nets']['Net-(D1-A)']
    assert d['volts_assumed'] and sign * d['volts'] >= 12.0
    a = next(a for a in b['assumptions'] if a['subject'] == 'Net-(D1-A)')
    assert a['interval'][0] <= a['value'] <= a['interval'][1] and 'U1 only steps it down' in a['basis']
    # stating the input's volts gives the regulator its loss, which no estimate of the input would
    f = {'schema': 'haslam.intent/1', 'facts': {'nets': {'Net-(D1-A)': {'V_V': sign * 18.0}}}}
    b = build(_regulator_board(value, vout), facts=f)
    h = next(s for s in b['structures'] if s['kind'] == 'heat_source')
    assert h['P_W'] == round((18.0 - 12.0) * 0.8, 3)


@pytest.mark.parametrize('value, vout, sign, record', [
    ('L7812CV', '+12V', 1, 'L7812CV'), ('LM7912', '-12V', -1, None)])
def test_a_regulators_input_never_collapses_onto_its_output(value, vout, sign, record):
    """The output is the board's highest stated rail: that rail bounds nothing above it, so the upper end is the part's
    input range where the library has the part, else the low-voltage range."""
    from haslam.circuit.resolve import VOLTS_SELV
    from haslam.parts import library
    hi = library.load(library.ROOT / 'regulator' / f'{record}.json')['params']['vin_V']['max'] if record else VOLTS_SELV
    b = build(_regulator_board(value, vout), facts=False)
    d = b['nets']['Net-(D1-A)']
    assert d['volts_assumed']['interval'] == [12.0, hi] and (record or 'low-voltage range') in d['volts_assumed']['basis']
    assert sign * d['volts'] == pytest.approx((12.0 * hi) ** 0.5, abs=1e-3)


@pytest.mark.parametrize('value, vin, vout, anode, cathode', [
    ('LM7805', '+12V', '+5V', '+12V', '+5V'), ('LM7905', '-12V', '-5V', '-5V', '-12V'),
    ('LM7805', 'Net-(D1-A)', '+5V', 'Net-(D1-A)', '+5V'), ('LM7905', 'Net-(D1-A)', '-5V', '-5V', 'Net-(D1-A)')])
def test_a_diode_from_a_regulators_input_to_its_output_changes_no_source(value, vin, vout, anode, cathode):
    """A diode that conducts input to output (a bypass) is left out as the protection diode is: the output keeps the
    regulator as its source, a rail behind the output keeps the output, and the input is fed from neither."""
    from circuit_fixtures import C, fp
    d = fp('D7', '1N4002', 'Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal', [('1', cathode, 'K', 'passive'), ('2', anode, 'A', 'passive')])
    behind = [fp('F1', '1A', 'Fuse:Fuse_1206_3216Metric', [('1', vout, '', 'passive'), ('2', 'VLOAD', '', 'passive')]),
              C('C8', '100nF', 'VLOAD', 'GND'), C('C9', '10uF', 'VLOAD', 'GND')]

    def nets(extra):
        parts = list(_regulator_board(value, vout).footprints) + behind + extra
        for f in parts:
            for p in f.pads:
                p.net = vin if p.net == 'Net-(D1-A)' else p.net
        return build(board(parts), facts=False)['nets']
    a, b = nets([d]), nets([])
    assert {n: x['volts'] for n, x in a.items() if x.get('volts')} == {n: x['volts'] for n, x in b.items() if x.get('volts')}
    for n in (vout, 'VLOAD'):
        assert a[n].get('source') == b[n].get('source'), n
    assert a[vout]['source']['kind'] == 'regulator' and (a[vin].get('source') or {}).get('kind') != 'derived'


@pytest.mark.parametrize('value, vout, anode, cathode', [('LM7812', '+12V', '+12V', 'Net-(D1-A)'), ('LM7912', '-12V', 'Net-(D1-A)', '-12V')])
def test_a_regulators_protection_diode_feeds_no_rail(value, vout, anode, cathode):
    from circuit_fixtures import fp
    parts = _regulator_board(value, vout)
    d = fp('D7', '1N4002', 'Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal', [('1', cathode, 'K', 'passive'), ('2', anode, 'A', 'passive')])
    b = build(board(list(parts.footprints) + [d]), facts=False)
    n = b['nets']['Net-(D1-A)']
    assert n['source']['kind'] != 'derived' and abs(n['volts']) >= 12.0         # was 11.6 V, from the output through D7


def test_facts_answer_the_assumptions_and_win():
    b0 = build(board(_unnamed_bus()), facts=False)
    c0 = _cell(b0)
    facts = {'nets': {'VIN': {'V_V': 9.0}},
             'cells': {c0['id']: {'I_A': 0.4, 'f_sw_Hz': 7e5, 't_i_s': 4e-9}}}
    b = build(board(_unnamed_bus()), facts=facts)
    c = _cell(b)
    assert b['nets']['VIN']['volts'] == 9.0 and 'volts_assumed' not in b['nets']['VIN']
    assert (c['excite']['V'], c['excite']['I'], c['excite']['f_sw_Hz']) == (9.0, 0.4, 7e5)
    assert c['excite']['t_sw_ns'] == pytest.approx(4.0)
    assert not c['excite'].get('assumed')
    asked = {a['fact'].split(' ')[0] for a in b['assumptions']}
    assert not asked & {'nets.VIN.V_V', f"cells.{c['id']}.I_A", f"parts.U1.f_sw_Hz", f"cells.{c['id']}.t_i_s"}
    # the stated operating point changes what the stages read: the cell's switched power and its priority
    assert c['priority'] != c0['priority']


def test_power_path_current_from_its_output_rail():
    brief = {'nets': {'IN': {'role': 'rail', 'volts': 5.0}, 'OUT': {'role': 'rail', 'volts': 5.0}}, 'parts': {},
             'structures': [{'id': 'path:Q1', 'kind': 'power_path', 'rail_in': 'IN', 'rail_out': 'OUT',
                             'excite': {'V': 5.0, 'I': 2.0, 'basis': ['I = 2 A, the switch rating']}}]}
    b = F.apply(brief, {'nets': {'OUT': {'I_A': [0.1, 0.3]}}})
    ex = b['structures'][0]['excite']
    assert ex['I'] == pytest.approx((0.1 * 0.3) ** 0.5) and ex['interval']['I'] == [0.1, 0.3]
    assert any(a['what'] == 'path:Q1.excite.I' for a in b['facts']['applied'])


def test_need_fails_loudly():
    with pytest.raises(MissingValue):
        need({'V': None}, 'V', 'cell:x')
    with pytest.raises(MissingValue):
        need({}, 'I')
    assert need({'I': 0.0}, 'I') == 0.0


# a stage reading a value the brief guarantees and supplying its own constant when it is absent: the pattern this
# design removes (an excite field, a rail's volts or the evaluator's rails, followed by `or <nonzero number>`)
FALLBACK = (r"""(\bex|excite"?\)?|\.get\("excite"\)[^)]*\))\.get\(["'](V|I|f_sw_Hz|t_sw_ns)["']\)(\s*or\s+[^#\n]*?)?\s*or\s*[1-9]|"""
            r"""(volts|rails\.get)\([^()]*\)\s*or\s*[1-9]""")
# not stages: the brief's own resolver and the pre-brief stand-in
ALLOWED = {"circuit/resolve.py", "physics/provisional_brief.py"}


def test_no_stage_keeps_a_fallback_for_a_brief_value():
    import pathlib
    import re
    src = pathlib.Path(__file__).resolve().parents[1] / "src" / "haslam"
    rx = re.compile(FALLBACK)
    bad = []
    for p in sorted(src.rglob("*.py")):
        rel = p.relative_to(src).as_posix()
        if rel in ALLOWED:
            continue
        for i, line in enumerate(p.read_text().splitlines(), 1):
            if rx.search(line) and f"{rel}: {line.strip()}" not in ALLOWED:
                bad.append(f"{rel}:{i}: {line.strip()}")
    assert not bad, "a stage keeps its own default for a value the brief resolves:\n" + "\n".join(bad)
