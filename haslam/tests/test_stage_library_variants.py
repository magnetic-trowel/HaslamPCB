# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.library origins and variants: synthesized templates, lineage-aware leave-project-out, layout merging,
spread retrieval over operating points and data-derived regimes, on the synthetic buck of test_stage_library."""
import json

from haslam.stage import library as LB
from test_stage_library import buck

KNOBS = dict(margin=0.9, n_vias=7, sw_scale=1.4, bias=0.0, rule_no_gnd_under_ind=0, rule_sw_band_mm=0.5,
             ind_dir=2, layout="knobs", _via_in_pad="warn")
COPPER_KEYS = ("margin", "sw_scale", "n_vias", "bias", "rule_no_gnd_under_ind", "rule_sw_band_mm")


def facts(I, V=12.0):
    return {"cells": {"cell:buck:U1": dict(I_out_A=I, V_in_V=V, V_out_V=5.0, f_sw_Hz=5e5, V_V=V)}}


def synth(I, V=12.0, board_id='s1', project='github.com/s/one', seeded_from=None, knobs=KNOBS, b=None, c=None):
    if b is None:
        b, c = buck()
    return LB.synthesized(b, c, source=dict(board_id=board_id, project=project, fingerprint=[3] * 64),
                          knobs=knobs, copper_keys=COPPER_KEYS, facts=facts(I, V), facts_doc=facts(I, V),
                          judged=dict(cost_W=I * 1e-3), seeded_from=seeded_from,
                          run=dict(point=f"I={I},V={V}", trial=0))


def write(tmp_path, human=(), synthesized=()):
    d = tmp_path / 'lib'
    (d / LB.SYNTH_DIR).mkdir(parents=True, exist_ok=True)
    for sub, ts in (('', human), (LB.SYNTH_DIR, synthesized)):
        for t in ts:
            with open(d / sub / f"{LB.template_key(t)}.jsonl", 'a') as fh:
                fh.write(json.dumps(t) + '\n')
    return d


def test_synthesized_record():
    b, c = buck()
    h = LB.extract(b, c, dict(board_id='h1', project='github.com/h/one', drc_tier='board', fingerprint=[4] * 64))
    t = synth(2.0, seeded_from=h)
    json.dumps(t)
    assert t['origin'] == 'synthesized' and LB.origin(h) == 'human'
    assert '_via_in_pad' not in t['knobs'] and t['knobs']['ind_dir'] == 2
    # the search's copper knobs, not a measurement of the board, are what a seed carries
    assert t['copper']['n_vias'] == 7 and t['copper']['sw_scale'] == 1.4 and t['copper']['rule_sw_band_mm'] == 0.5
    assert t['context']['facts'] == facts(2.0)
    assert t['context']['operating']['I'] == 2.0     # the operating point the search was given
    assert [x['project'] for x in LB.lineage(t)] == ['github.com/s/one', 'github.com/h/one']
    assert t['variant']['won_at'][0]['point'] == 'I=2.0,V=12.0'
    # lineage is inherited through a chain of seeds
    t2 = synth(1.0, board_id='s2', project='github.com/s/two', seeded_from=t)
    assert [x['project'] for x in LB.lineage(t2)] == ['github.com/s/two', 'github.com/s/one', 'github.com/h/one']
    # apply() hands the knob-named copper parameters to the caller
    assert LB.apply(t, b, c, legalize=False).copper['sw_scale'] == 1.4


def test_match_origins_and_lineage_leave_project_out(tmp_path):
    b, c = buck()
    h = LB.extract(b, c, dict(board_id='h1', project='github.com/h/one', drc_tier='board', fingerprint=[4] * 64))
    s = synth(2.0, seeded_from=h)
    lib = write(tmp_path, [h], [s])
    q, qc = buck(names=dict(VIN='+12V'))
    ids = lambda got: sorted(LB.origin(g) for g in got)   # noqa: E731
    assert ids(LB.match(q, qc, lib, near_dup=None)) == ['human']                 # default: human only
    both = LB.match(q, qc, lib, near_dup=None, origins=LB.ORIGINS)
    assert ids(both) == ['human', 'synthesized']
    assert {g['_match']['origin'] for g in both} == {'human', 'synthesized'}
    # the synthesized template's tier ('search') is not a human DRC tier: tiers filter human templates only
    assert ids(LB.match(q, qc, lib, near_dup=None, origins=LB.ORIGINS, tiers=('stage',))) == ['synthesized']
    # a target in the seed's project gets neither the human template nor the synthesized one derived from it
    assert LB.match(q, qc, lib, ['github.com/h/one'], near_dup=None, origins=LB.ORIGINS) == []
    # a target in the searched board's project loses only the synthesized one
    assert ids(LB.match(q, qc, lib, ['github.com/s/one'], near_dup=None, origins=LB.ORIGINS)) == ['human']
    assert ids(LB.match(q, qc, lib, exclude_boards=['h1'], near_dup=None, origins=LB.ORIGINS)) == []


def test_match_near_duplicate_through_lineage(tmp_path):
    b, c = buck()
    h = LB.extract(b, c, dict(board_id='h1', project='p1', drc_tier='board'))      # real fingerprint of the buck
    s = synth(2.0, seeded_from=h)                                                  # its own fingerprint a dummy
    lib = write(tmp_path, [], [s])
    q, qc = buck()                       # a near-duplicate of the seed's board under another project
    assert LB.match(q, qc, lib, origins=LB.ORIGINS) == []
    assert len(LB.match(q, qc, lib, origins=LB.ORIGINS, near_dup=None)) == 1


def test_merge_and_variants():
    a1, a2 = synth(0.5), synth(1.0)                     # the same layout won at two currents
    other = synth(2.0, knobs=dict(KNOBS, n_vias=3))     # another copper setting: another layout
    assert LB.layout_key(a1) == LB.layout_key(a2) != LB.layout_key(other)
    m = LB.merge([a1, a2, other])
    assert len(m) == 2 and [w['point'] for w in m[0]['variant']['won_at']] == ['I=0.5,V=12.0', 'I=1.0,V=12.0']
    assert a1['variant']['won_at'] == [a1['variant']['won_at'][0]]          # inputs are not modified
    v = LB.variants([a1, a2, other])
    (chip, vs), = v.items()
    assert chip == 'TPS5430' and len(vs) == 2 and [len(x['points']) for x in vs] == [2, 1]
    assert [p['operating']['I'] for p in vs[0]['points']] == [0.5, 1.0]
    assert LB.points(m[0]) == [(w['operating'], w['stackup']) for w in m[0]['variant']['won_at']]


def test_operating_key_is_equality_at_three_figures():
    st = dict(n_copper=2, h_ref_mm=1.53)
    assert LB.operating_key(dict(V=11.6, I=1.2), st) == LB.operating_key(dict(V=11.6000001, I=1.2), st)
    assert LB.operating_key(dict(V=11.6, I=1.2), st) != LB.operating_key(dict(V=11.6, I=1.25), st)
    assert LB.operating_key(dict(V=11.6, I=1.2), st) != LB.operating_key(dict(V=11.6, I=1.2), dict(st, n_copper=4))


def _fake(name, ops, n=2, layout=None):
    st = dict(n_copper=n, h_ref_mm=1.5)
    t = dict(name=name, controller=dict(part='X1'), members=[dict(role='inductor', dx=layout or name, dy=0, rot=0,
                                                                  flip=False)], copper={}, vias=[])
    if len(ops) == 1:
        t['context'] = dict(operating=ops[0], stackup=st)
    else:
        t['origin'] = 'synthesized'
        t['variant'] = dict(won_at=[dict(operating=o, stackup=st) for o in ops])
    return t


def test_spread_round_robin_over_points():
    p12, p24, p5 = dict(V=12, I=1.2), dict(V=24, I=1.2), dict(V=5, I=2)
    ts = [_fake('h1', [p12]), _fake('h2', [p12]), _fake('h3', [p12]), _fake('h4', [p24]),
          _fake('s1', [p12, p5]), _fake('s2', [p5]), _fake('dup', [p24], layout='h4')]
    got = [t['name'] for t in LB.spread(ts)]
    # one per point first (12 V, 24 V, 5 V), then the next of each; s1 stands for two points but is listed once;
    # 'dup' repeats h4's layout and is dropped
    assert got == ['h1', 'h4', 's1', 'h2', 's2', 'h3']
    assert [t['name'] for t in LB.spread(ts)[:3]] == ['h1', 'h4', 's1']


def test_retrieve_spreads_match(tmp_path):
    b, c = buck()
    hs = [LB.extract(b, c, dict(board_id=f'h{i}', project=f'p{i}', drc_tier='board', fingerprint=[i] * 64))
          for i in range(3)]
    ss = [synth(2.0, V=5.0), synth(0.5, knobs=dict(KNOBS, n_vias=2))]
    lib = write(tmp_path, hs, ss)
    q, qc = buck()
    got = LB.retrieve(q, qc, lib, near_dup=None, origins=LB.ORIGINS, limit=3)
    # the human templates share one point (the fixture's ledger point): one of them, then each synthesized point
    assert [LB.origin(g) for g in got] == ['human', 'synthesized', 'synthesized']
    assert len(LB.retrieve(q, qc, lib, near_dup=None, origins=LB.ORIGINS)) == 3   # identical human layouts: one


def test_regimes_from_cross_judgement():
    cross = [dict(layout='A', point='I=0.5', cost_W=1.0), dict(layout='B', point='I=0.5', cost_W=1.2),
             dict(layout='A', point='I=2', cost_W=3.0), dict(layout='B', point='I=2', cost_W=2.5),
             dict(layout='A', point='V=32', cost_W=1.0, feasible=False), dict(layout='B', point='V=32', cost_W=None)]
    winner, regions = LB.regimes(cross)
    assert winner == {'I=0.5': 'A', 'I=2': 'B', 'V=32': None}
    assert regions == {'A': ['I=0.5'], 'B': ['I=2']}
