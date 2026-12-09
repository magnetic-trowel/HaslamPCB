# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.library (PST11): frames, extraction, retrieval with leave-project-out, mapping and collisions, on
synthetic buck stages."""
import json

import pytest
from shapely.geometry import box

from haslam.board import transform
from haslam.board.model import Board, Footprint, Net, Pad, Rules, Stackup, Zone
from haslam.stage import library as LB


def fp(ref, lib, pads, x, y, rot=0.0, side='F', value='', fields=None):
    ps = []
    for n, net, lx, ly, w, h, fn in pads:
        bx, by = transform.to_board(lx, ly, x, y, rot, side)
        ps.append(Pad(number=str(n), net=net, kind='smd', shape='rect', size=(w, h), lx=lx, ly=ly, lrot=0.0, x=bx,
                      y=by, layers=['F.Cu' if side == 'F' else 'B.Cu'], pinfunction=fn))
    xs, ys = [p.lx for p in ps], [p.ly for p in ps]
    hw = max(p.size[0] for p in ps) / 2 + 0.25
    hh = max(p.size[1] for p in ps) / 2 + 0.25
    court = box(min(xs) - hw, min(ys) - hh, max(xs) + hw, max(ys) + hh)
    return Footprint(ref=ref, value=value, lib_id=lib, uuid=f'uuid-{ref}', x=x, y=y, rot=rot, side=side, locked=False,
                     attrs=['smd'], fields=dict({'Reference': ref, 'Value': value}, **(fields or {})), pads=ps,
                     courtyard=[court])


def buck(ax=30.0, ay=20.0, arot=0.0, aside='F', value='TPS5430DDAR', extra=(), names=None):
    """A buck on a 2-layer board: U1 (8 pins) at the anchor pose, C1 input cap, D1 rectifier, L1, C3 output cap,
    C2 bootstrap; the members at fixed offsets in U1's frame. `names`: net renames."""
    nm = dict(VIN='VIN', SW='SW', GND='GND', VOUT='VOUT', BOOT='BOOT', FB='FB')
    nm.update(names or {})
    u1 = fp('U1', 'Package_SO:SOIC-8', [(1, nm['BOOT'], -2.5, -1.9, 1.5, 0.6, 'BOOT'), (2, '', -2.5, -0.65, 1.5, 0.6, 'NC'),
                                         (3, '', -2.5, 0.65, 1.5, 0.6, 'NC'), (4, nm['FB'], -2.5, 1.9, 1.5, 0.6, 'VSENSE'),
                                         (5, '', 2.5, 1.9, 1.5, 0.6, 'EN'), (6, nm['GND'], 2.5, 0.65, 1.5, 0.6, 'GND'),
                                         (7, nm['VIN'], 2.5, -0.65, 1.5, 0.6, 'VIN'), (8, nm['SW'], 2.5, -1.9, 1.5, 0.6, 'PH')],
            ax, ay, arot, aside, value)

    def at(dx, dy, rr):
        x, y, rot, side = LB.abs_pose(ax, ay, arot, aside, dx, dy, rr, False)
        return x, y, rot, side
    two = lambda a, b, w=1.0, h=1.2, s=1.0: [(1, a, -s, 0, w, h, ''), (2, b, s, 0, w, h, '')]  # noqa: E731
    parts = [u1,
             fp('C1', 'Capacitor_SMD:C_0805', two(nm['GND'], nm['VIN']), *at(5.0, 0.0, 90.0), value='4.7uF'),
             fp('D1', 'Diode_SMD:D_SOD-323', two(nm['SW'], nm['GND']), *at(2.0, -4.0, 180.0), value='1N5819'),
             fp('L1', 'Inductor_SMD:L_6x6', two(nm['VOUT'], nm['SW'], 2.0, 2.5, 2.2), *at(-7.0, 0.0, 90.0), value='22uH'),
             fp('C3', 'Capacitor_SMD:C_1206', two(nm['GND'], nm['VOUT'], 1.1, 1.8, 1.5), *at(-3.5, 5.0, 180.0),
                value='47uF'),
             fp('C2', 'Capacitor_SMD:C_0402', two(nm['BOOT'], nm['SW'], 0.5, 0.55, 0.5), *at(-1.0, -4.0, 0.0),
                value='10nF')] + list(extra)
    nets = {}
    for f in parts:
        for p in f.pads:
            if p.net:
                nets.setdefault(p.net, Net(name=p.net)).pads.append((f.ref, p.number))
    outline = box(0, 0, 60, 40)
    b = Board(path='fixture.kicad_pcb', version=20250114, footprints=parts, nets=nets, outline=[outline],
              zones=[Zone(uuid='z0', name='', net=nm['GND'], layers=['B.Cu'], outline=outline)],
              stackup=Stackup(copper=['F.Cu', 'B.Cu'], cu_thickness=[0.035] * 2, gaps=[1.53], er=[4.5]),
              rules=Rules(clearance=0.2))
    cell = dict(id='cell:buck:U1', kind='commutation_cell', **{'class': 'buck'}, controller='uuid-U1',
                inductor='uuid-L1', caps=['uuid-C1'], output_caps=['uuid-C3'], input_caps=[],
                switches=dict(high='uuid-U1', low='uuid-D1', rectifier='uuid-D1'), vin=nm['VIN'], rail=nm['VIN'],
                sw=nm['SW'], gnd=nm['GND'], vout=nm['VOUT'], bootstrap_cap='uuid-C2', bootstrap_r=None, snubbers=[],
                integrated_switches=True, loop=[['uuid-C1', '2'], ['uuid-U1', ['7']], ['uuid-U1', ['8']],
                                                ['uuid-D1', '1'], ['uuid-D1', '2'], ['uuid-C1', '1']])
    return b, cell


@pytest.mark.parametrize("aside,mside", [("F", "F"), ("F", "B"), ("B", "B"), ("B", "F")])
@pytest.mark.parametrize("arot,mrot", [(0, 0), (90, 30), (180, 270), (45, 135)])
def test_rel_abs_pose_roundtrip(aside, mside, arot, mrot):
    a = Footprint(ref='U', value='', lib_id='', uuid='a', x=10.0, y=5.0, rot=arot, side=aside, locked=False)
    rel = LB.rel_pose(a, 13.0, 2.0, mrot, mside)
    x, y, rot, side = LB.abs_pose(a.x, a.y, a.rot, a.side, *rel)
    assert (round(x, 6), round(y, 6), side) == (13.0, 2.0, mside)
    assert transform.norm_deg(rot - mrot) == pytest.approx(0.0, abs=1e-6) or \
        transform.norm_deg(rot - mrot) == pytest.approx(360.0, abs=1e-6)


def test_part_key():
    f = lambda v, **kw: Footprint(ref='U1', value=v, lib_id='', uuid='u', x=0, y=0, rot=0, side='F',  # noqa: E731
                                  locked=False, fields=kw)
    assert LB.part_key(f('TPS5430DDAR')) == 'TPS5430'
    assert LB.part_key(f('AP63203WU-7')) == 'AP63203'
    assert LB.part_key(f('~', MPN='LMR33630ADDAR')) == 'LMR33630'
    assert LB.part_key(f('10uF')) is None


def test_extract_is_json_and_symbolic():
    b, cell = buck()
    t = LB.extract(b, cell, dict(board_id='b1', project='p1', drc_tier='board'))
    t2 = json.loads(json.dumps(t))
    assert t2['controller']['part'] == 'TPS5430'
    roles = [m['role'] for m in t2['members']]
    assert roles == ['hf_cap', 'rectifier', 'inductor', 'output_cap', 'bootstrap_cap']
    c1 = t2['members'][0]
    assert (c1['dx'], c1['dy'], c1['rot'], c1['flip']) == (5.0, 0.0, 90.0, False)
    # the input cap's VIN pad faces the VIN pin, its GND pad the GND pin
    faces = {p['role']: p['face']['pin'] for p in c1['pads']}
    assert faces == {'vin': '7', 'gnd': '6'}
    assert t2['stackup']['n_copper'] == 2
    assert 'gnd' in t2['pours']['L2'] and t2['under']['L1']['L2']['gnd'] > 0.9   # ground plane under the inductor
    assert t2['source']['fingerprint'] and t2['controller']['pinout']['roles']['sw'] == 1


@pytest.mark.parametrize("arot,aside", [(0.0, 'F'), (90.0, 'F'), (180.0, 'B'), (270.0, 'B')])
def test_apply_reproduces_layout_on_any_anchor_pose(arot, aside):
    src, cell = buck()
    t = json.loads(json.dumps(LB.extract(src, cell, dict(board_id='b1', project='p1', drc_tier='board'))))
    # the same circuit, other net names, anchor elsewhere, members scattered
    dst, cell2 = buck(ax=30.0, ay=20.0, arot=arot, aside=aside, names=dict(VIN='+12V', SW='Net-(D1-K)'))
    want = {f.uuid: (f.x, f.y, f.rot, f.side) for f in dst.footprints}
    for f in dst.footprints:
        if f.ref != 'U1':
            f.x, f.y = 5.0, 5.0
    a = LB.apply(t, dst, cell2)
    assert set(a) == {'uuid-C1', 'uuid-D1', 'uuid-L1', 'uuid-C3', 'uuid-C2'}
    for u, (x, y, rot, side) in a.items():
        wx, wy, wrot, wside = want[u]
        assert (x, y) == pytest.approx((wx, wy), abs=1e-3) and side == wside
        assert min(abs(transform.norm_deg(rot - wrot)), 360 - abs(transform.norm_deg(rot - wrot))) < 1e-6
    assert a.report['n_collisions'] == 0 and all(m['fit_rms_mm'] < 1e-3 for m in a.report['mapped'])
    assert a.copper['margin'] is not None


def test_apply_reports_collision_and_shifts():
    src, cell = buck()
    t = LB.extract(src, cell, dict(board_id='b1', project='p1', drc_tier='board'))
    # an unrelated part sitting where the template puts the output cap
    x, y, _r, _s = LB.abs_pose(30, 20, 0, 'F', -3.5, 6.6, 0, False)
    obstacle = fp('R9', 'Resistor_SMD:R_0402', [(1, 'X', -0.5, 0, 0.5, 0.5, ''), (2, 'Y', 0.5, 0, 0.5, 0.5, '')], x, y)
    dst, cell2 = buck(extra=[obstacle])
    a = LB.apply(t, dst, cell2)
    col = [c for c in a.report['collisions'] if c['ref'] == 'C3']
    assert col and 'R9' in col[0]['collides_with']
    assert col[0]['resolved'] == 'skipped' or 'shift_mm' in col[0]['resolved']
    a2 = LB.apply(t, dst, cell2, legalize=False)
    assert 'uuid-C3' in a2 and any(c['resolved'] is None for c in a2.report['collisions'])


def _write_lib(tmp_path, templates):
    d = tmp_path / 'lib'
    d.mkdir()
    for t in templates:
        with open(d / f"{LB.template_key(t)}.jsonl", 'a') as fh:
            fh.write(json.dumps(t) + '\n')
    return d


def test_match_part_then_pinout_with_leave_project_out(tmp_path):
    b1, c1 = buck()
    b2, c2 = buck(value='MYSTERY123')     # same pinout, unknown part
    t1 = LB.extract(b1, c1, dict(board_id='b1', project='github.com/a/x', drc_tier='board', fingerprint=[1] * 64))
    t2 = LB.extract(b2, c2, dict(board_id='b2', project='github.com/b/y', drc_tier='stage', fingerprint=[2] * 64))
    lib = _write_lib(tmp_path, [t1, t2])
    q, qc = buck(value='TPS5430DDA', names=dict(VIN='+24V'))
    qc_fp = LB.minhash(LB.board_features(q))
    assert qc_fp      # the library's fingerprints above are dummies: no near-duplicate exclusion
    got = LB.match(q, qc, lib)
    assert [g['source']['board_id'] for g in got] == ['b1', 'b2']
    assert got[0]['_match']['by'] == 'part' and got[1]['_match']['by'] == 'pinout'
    got = LB.match(q, qc, lib, exclude_projects=['github.com/a/x'])
    assert [g['source']['board_id'] for g in got] == ['b2']
    assert LB.match(q, qc, lib, tiers=('board',), exclude_projects=['github.com/a/x']) == []
    # an unknown query part matches by pinout class only
    q2, qc2 = buck(value='OTHER999')
    assert {g['_match']['by'] for g in LB.match(q2, qc2, lib)} == {'pinout'}


def test_match_drops_near_duplicate_boards(tmp_path):
    b1, c1 = buck()
    t1 = LB.extract(b1, c1, dict(board_id='b1', project='p1', drc_tier='board'))    # real fingerprint of b1
    lib = _write_lib(tmp_path, [t1])
    q, qc = buck()                       # the same board under another project name
    assert LB.match(q, qc, lib) == []
    assert len(LB.match(q, qc, lib, near_dup=None)) == 1
