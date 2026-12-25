# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.circuit.resolve: the brief gives every needed value a number, lists what it assumed with the facts key that
states it, and a facts file answering those keys replaces the assumptions (a stated value always wins)."""
import pytest
from circuit_fixtures import board, buck_board, fp, mcu_parts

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


def _heat(b, ref='U1'):
    return next((s['P_W'] for s in b['structures'] if s['kind'] == 'heat_source' and s['part'] == f'uuid-{ref}'), 0.0)


def test_a_converters_loss_is_its_loads_not_its_ratings():
    """hwcorso: a buck feeding one microcontroller was a heat source at 0.6 x its rating (0.9 W in a SOT-23-6) while the
    DC plan and the evaluator ran it at 0.1 x. One load for both; what its copper is sized for (excite.I) stays."""
    on = build(board(buck_board() + mcu_parts()), facts=False)
    ex = _cell(on)['excite']
    assert ex['I'] == pytest.approx(1.2) and ex['load']['I'] == pytest.approx(0.2) and ex['load']['role'] == 'onboard'
    p = on['parts']['uuid-U1']['P_W']
    assert p == pytest.approx(3.3 * 0.2 * (1 / 0.88 - 1), abs=2e-3) and _heat(on) == 0.0        # under 0.1 W: no source
    # the same stage with its output on a power connector delivers it: 0.6 x the rating, as before
    jack = fp('J2', 'Screw_Terminal_01x02', 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2_1x02_P5.00mm_Horizontal',
              [('1', '+3V3', '', 'passive'), ('2', 'GND', '', 'passive')])
    out = build(board(buck_board() + mcu_parts() + [jack]), facts=False)
    assert _cell(out)['excite']['load']['role'] == 'power' and _heat(out) == pytest.approx(6 * p, rel=0.02)


def test_a_stated_current_is_the_load():
    b = build(board(buck_board() + mcu_parts()), facts={'cells': {_cell(build(board(buck_board() + mcu_parts()), facts=False))['id']: {'I_out_A': 1.5}}})
    assert _cell(b)['excite']['I'] == pytest.approx(1.5) and 'load' not in _cell(b)['excite']
    assert _heat(b) == pytest.approx(3.3 * 1.5 * (1 / 0.88 - 1), rel=0.02)
