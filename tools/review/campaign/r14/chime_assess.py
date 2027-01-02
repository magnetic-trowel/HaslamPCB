# SPDX-License-Identifier: GPL-3.0-or-later
"""Check and compare the frozen R14 Chime supplements. Only CSV inputs are used."""

import argparse
import csv
import hashlib
import io
import json
import math
from collections import Counter
from pathlib import Path

# SHA-256 of the exact exported bytes (UTF-8, LF).
FILES = {
    'fv': ('fv', '3e8d99bc37a837fca45e071a4f448744671c8467d9ce29da7fd899ff4786dd06'),
    'fv-three': ('fv', 'c13e275bb6bfd745320f2e59b08c0ccad98fc64b5f78526602da6622d4357814'),
    'static': ('electric', 'ba93aca9759184e0e4ce94336f0fe32f9bb7153e995e906f5fd88cbd1ccfd7cb'),
    'fields': ('electric', 'c584f71f5e6f61a4c3957d59cb299438ae35b64be5a651f2be9150f400a2c9f3'),
    'charge': ('electric', 'a0006a50eda8f966678f986ae18310258eb3d4593a125be967c9f1731026f956'),
    'thermal': ('thermal', '06cae9afc4a57ccb8a4d91bc8643dcf4b67310f701810a1e650ac7ab11fbaf28'),
    'fields-sensitivity': ('electric', 'e42c46ba1a4e18994eb9a7b6457e8cde1ab0220246624e675ca6e8d5a6957ed4'),
    'fields-sensitivity-support': ('electric', '5e0ffc075582d749bd6e95128d9482a621f7f39761ceab7519a8241813b6d75a'),
}
SCHEDULE = 'a68c2545c138e16fd2dbf2c299f4ef29e7382fc556096547c8cf8b35a47821f8'
PITCHES = (0.272, 0.2429375)
HEAT = ('area_weighted', 'equal_supported')
PANELS = ('panel', 'coverage')
PAIRS = {12721: ('capacity2', 'hybrid'), 58309: ('retry', 'capacity|fit')}
AXES = ('loss_mW', 'drop_mV', 'sense_abs_uV', 'drive_nH', 'receiver_nH',
        'absolute_shared_mV', 'absolute_inductive_mV', 'area_rise_K', 'equal_supported_rise_K')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(root, key):
    folder, expected = FILES[key]
    path = root / ('chime-' + folder) / ('strict-' + key + '.csv')
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f'digest mismatch in {path.name}')
    reader = csv.DictReader(io.StringIO(data.decode('utf-8')))
    require(len(reader.fieldnames) == len(set(reader.fieldnames)), 'duplicate CSV column')
    return list(reader)


def index(rows, *keys):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        require(key not in result, f'duplicate {key}')
        result[key] = row
    return result


def num(row, key):
    value = float(row[key])
    require(math.isfinite(value), f'nonfinite {key}')
    return value


def close(a, b, label, tol=1e-10):
    require(math.isclose(a, b, rel_tol=tol, abs_tol=1e-28), f'inconsistent {label}')


def flag(row, key):
    require(row[key] in ('True', 'False'), f'bad flag {key}')
    return row[key] == 'True'


def comparison(left, right):
    """Two-sided envelopes, with no averaging of signs or missing observations."""
    if not left or not right:
        return {'direction': 'held'}
    require(all(math.isfinite(x) for x in left + right), 'nonfinite envelope')
    direction = ('higher' if min(left) > max(right) else
                 'lower' if max(left) < min(right) else 'overlap')
    return {'left': [min(left), max(left)], 'right': [min(right), max(right)],
            'direction': direction}


def check_fields(row):
    require(not flag(row, 'primary_credit') and row['board'] == 'chime', 'scope')
    def x(key):
        return num(row, key)

    require(x('current_A') == 0.3 and x('di_dt_A_per_s') == 3e7, 'excitation')
    close(x('shared_mV'), x('current_A') * x('shared_mohm'), 'signed resistive transfer')
    total = math.fsum(x(f'mutual_{term}_pH') for term in ('x', 'y', 'via'))
    close(x('mutual_pH'), total, 'signed magnetic sum')
    close(x('inductive_mV'), total * x('di_dt_A_per_s') * 1e-9, 'signed pickup')
    for key in ('shared_mV', 'inductive_mV'):
        close(x('absolute_' + key), abs(x(key)), key)
    close(x('sense_abs_uV'), abs(x('sense_uV')), 'ground sense')
    require(x('off_area_W') == 0 and x('off_center_W') >= 0, 'deposition support')
    require(flag(row, 'center_deposition_rejected') == (x('off_center_W') > 0), 'center hold')
    for name in ('area', 'equal_supported'):
        close(x(name + '_peak_C'), x(name + '_rise_K') + x('ambient_C'), 'temperature')


def check_static(row, field):
    for src, dst, scale in (
        ('loss_W', 'loss_mW', 1e3), ('max_drop_V', 'drop_mV', 1e3), ('sense_V', 'sense_uV', 1e6),
        ('drive_H', 'drive_nH', 1e9), ('receiver_H', 'receiver_nH', 1e9), ('mutual_H', 'mutual_pH', 1e12),
        ('shared_V', 'shared_mV', 1e3), ('inductive_V', 'inductive_mV', 1e3)
    ):
        close(num(row, src) * scale, num(field, dst), dst)
    for key in ('max_kcl_relative', 'max_work_energy_relative', 'magnetic_symmetry_relative'):
        require(0 <= num(row, key) <= 1e-8, key)
    require(int(row['physical_contacts']) == 88, 'terminal count')
    close(math.fsum(json.loads(row['loss_by_net_W']).values()), num(row, 'loss_W'), 'loss balance')
    close(max(json.loads(row['drop_by_net_V']).values()), num(row, 'max_drop_V'), 'drop')
    for unit in ('H', 'ohm'):
        bound = math.sqrt(num(row, 'drive_' + unit) * num(row, 'receiver_' + unit))
        value = num(row, 'mutual_H' if unit == 'H' else 'shared_ohm')
        require(abs(value) <= (1 + 1e-8) * bound, 'energy bound')
        require(abs(value - num(row, 'reciprocal_' + unit)) <= 1e-8 * bound, 'reciprocity')


def check_heat(row, field):
    area = row['hypothesis'] == HEAT[0]
    prefix = 'area' if area else 'equal_supported'
    expected = (('exposed_pad_area', 'incident_substrate_area') if area else
                ('equal_supported_cells', 'equal_supported_ends'))
    require((row['heater_model'], row['copper_model']) == expected, 'thermal hypothesis')
    for key in ('off_center_W', 'off_area_W', 'ambient_C', 'h_W_m2K', 'center_deposition_rejected'):
        require(row[key] == field[key], key)
    require((int(row['positive_fringe_cells']) > 0) == flag(row, 'center_deposition_rejected'), 'fringe')
    require(row['heaters_W'] == field['heaters_W'], 'heater inputs')
    close(num(row, 'part_W'), math.fsum(json.loads(row['heaters_W']).values()), 'part power')
    close(num(row, 'copper_W') * 1e3, num(field, 'loss_mW'), 'copper power')
    close(num(row, 'input_W'), num(row, 'copper_W') + num(row, 'part_W'), 'power budget')
    close(num(row, 'input_W'), num(row, 'released_W'), 'heat balance', 1e-7)
    for key in ('relative_residual', 'relative_energy'):
        require(0 <= num(row, key) <= 1e-7, key)
    for key in ('rise_K', 'peak_C'):
        close(num(row, key), num(field, prefix + '_' + key), key)


def check_charge(row):
    """Preserve the local pair gate independently of unrelated full-column failures."""
    require(row['status'] == 'evaluated', 'incomplete electrostatic field')
    def x(key):
        return num(row, key)

    a, b = x('mutual_F'), x('reverse_F')
    close(a, -x('induced_C_per_V'), 'forward sign')
    close(b, -x('reverse_C_per_V'), 'reverse sign')
    close(abs(a - b), x('reciprocity_F'), 'charge reciprocity')
    for side, pair_value in (('source', a), ('receiver', b)):
        require(x(side + '_F') > 0 and 0 <= x(side + '_relative_residual') <= 1e-6, side)
        positive = x(side + '_positive_offdiag_F')
        ok = positive == 0 and x(side + '_world_F') >= 0
        require(positive >= max(0, -pair_value), side + ' missing positive charge')
        require(flag(row, side + '_column_ok') == ok, side + ' column sign')
    bound = math.sqrt(x('source_F') * x('receiver_F'))
    eligible = 0 <= a <= bound and 0 <= b <= bound
    require(eligible == flag(row, 'physical_pair'), 'pair gate')
    return eligible


def validate_base(tables):
    fields = index(tables['fields'], 'job', 'pitch_mm')
    labels = {(int(r['seed']), r['arms']): r['job'] for r in fields.values()}
    expected = {(seed, arm) for seed, both in PAIRS.items() for arm in both} | {(38867, 'capacity|fit')}
    require(set(labels) == expected and len(set(labels.values())) == 5, 'strict cohort')
    require(set(fields) == {(j, str(p)) for j in labels.values() for p in PITCHES}, 'mesh coverage')
    require(len({r['mesh_sha256'] for r in fields.values()}) == 10, 'mesh identity')
    for field in fields.values():
        check_fields(field)
    for key, tag, variants, check in (('static', None, (None,), check_static),
                                     ('thermal', 'hypothesis', HEAT, check_heat),
                                     ('charge', 'panel_model', PANELS, None)):
        rows = tables[key]
        require(len(rows) == 10 * len(variants), key + ' rows')
        index(rows, 'job', 'pitch_mm', *([tag] if tag else []))
        for row in rows:
            target = fields[row['job'], row['pitch_mm']]
            require(row['layers'] == '4' and row['scope'] == 'postfreeze_strict_' + key, key)
            require(row['board_sha256'] == target['artifact_sha256'], 'artifact')
            require(all(row[k] == target[k] for k in ('seed', 'arms', 'mesh_sha256')), 'join')
            require(not tag or row[tag] in variants, 'unknown model')
            if check:
                check(row, target)
            else:
                check_charge(row)
    fv = {}
    for key, pitches in [('fv', [0.261, 0.225]), ('fv-three', [0.261, 0.2429375, 0.225])]:
        fv[key] = index(tables[key], 'job')
        require(set(fv[key]) == {(j,) for j in labels.values()}, 'FV coverage')
        for row in tables[key]:
            require(json.loads(row['pitches_mm']) == pitches, 'FV pitches')
            require(labels[int(row['seed']), row['arms']] == row['job'], 'FV join')
            old = fv['fv'][(row['job'],)]
            for axis, unit in [('loss', 'W'), ('drop', 'V'), ('sense', 'V')]:
                low, high = (f'{axis}_{k}_{unit}' for k in ('low', 'high'))
                require(0 <= num(row, low) <= num(old, low) <= num(old, high) <= num(row, high), 'FV hull')
    return fields, labels, fv


def schedule():
    # Exact 1/32000 mm ticks. Midpoint first, then central half, then fallback.
    mid = 8239
    ticks = [mid]
    for step in (16, 8):
        block = [k for k in range(7775, 8704)
                 if k % (2 * step) == step and 4 * abs(k - mid) <= 930]
        ticks.extend(sorted(block, key=lambda k: (abs(k - mid), k)))
    return [k / 32000 for k in ticks] + [0.271]


def sensitivity(tables, fields, labels):
    trace = tables['fields-sensitivity-support']
    observations = tables['fields-sensitivity']
    entries = index(trace, 'order', 'job')
    jobs = set(labels.values())
    target = {labels[12721, arm] for arm in PAIRS[12721]}
    attempts = len(entries) // 5
    pitches = schedule()
    require(len(entries) == 5 * attempts and 0 < attempts <= len(pitches), 'trace size')
    pair_pitch = full_pitch = None
    chosen = set()
    states = Counter()
    for n, pitch in enumerate(pitches[:attempts], 1):
        require(full_pitch is None and (n < len(pitches) or pair_pitch is None), 'search overrun')
        accepted = set()
        for job in jobs:
            row = entries[str(n), job]
            baseline = fields[job, str(PITCHES[0])]
            require(row['schedule_sha256'] == SCHEDULE and num(row, 'pitch_mm') == pitch, 'schedule')
            require(flag(row, 'target') == (job in target), 'target membership')
            require(row['artifact_sha256'] == baseline['artifact_sha256'], 'trace identity')
            previous = sum(flag(fields[job, str(p)], 'center_deposition_rejected') for p in PITCHES)
            require(int(row['prior_center_rejections']) == previous, 'missing center hold')
            require(not flag(row, 'primary_credit'), 'geometry scope')
            state = row['geometry_status']
            require(state in ('screen_only', 'certified_unselected', 'selected', 'skipped_after_target_hold',
                              'stock_support_hold', 'topology_hold'), 'unknown geometry status')
            states[state] += 1
            require(bool(json.loads(row['topology_counts'])) == (state == 'topology_hold'), 'topology')
            if state in ('certified_unselected', 'selected'):
                accepted.add(job)
            if flag(row, 'chosen_pitch'):
                chosen.add(pitch)
        if target <= accepted and pair_pitch is None:
            pair_pitch = pitch
        if jobs == accepted:
            full_pitch = pitch
    require(full_pitch or attempts >= len(pitches) - 1, 'premature mesh selection')
    selected = full_pitch or pair_pitch
    require(selected is not None and chosen == {selected}, 'unexpected selection')
    proof = {r['job']: r for r in trace if r['geometry_status'] == 'selected'}
    require(len(proof) == states['selected'] == len(index(observations, 'job')), 'proof count')
    require(target <= proof.keys(), 'target coverage')
    for row in observations:
        job = row['job']
        old = fields[job, str(PITCHES[0])]
        require(row['scope'] == 'postfreeze_intermediate_sensitivity', 'sensitivity scope')
        require(num(row, 'pitch_mm') == selected == num(proof[job], 'pitch_mm'), 'extra pitch')
        require(row['mesh_sha256'] == proof[job]['mesh_sha256'], 'uncertified mesh')
        require(all(row['mesh_sha256'] != fields[job, str(p)]['mesh_sha256'] for p in PITCHES), 'repeat mesh')
        for key in ('seed', 'arms', 'artifact_sha256', 'heaters_W', 'ambient_C', 'h_W_m2K',
                    'dc_terminal_injection_A', 'drive_net_from_to', 'receiver_net_from_to',
                    'sense_positive', 'sense_negative'):
            require(row[key] == old[key], f'changed sensitivity input {key}')
        check_fields(row)
    return {'pitch_mm': selected, 'attempts': attempts, 'states': dict(states),
            'supported_jobs': sorted(proof), 'omitted_jobs': sorted(jobs - proof.keys()),
            'center_holds': sum(flag(r, 'center_deposition_rejected') for r in observations)}


def pickup(row):
    keys = ('mutual_x_pH', 'mutual_y_pH', 'mutual_via_pH', 'mutual_pH', 'inductive_mV',
            'shared_mV', 'drive_nH', 'receiver_nH', 'loss_mW', 'drop_mV', 'sense_abs_uV',
            'area_rise_K', 'equal_supported_rise_K')
    return {k: num(row, k) for k in keys}


def pair_summary(seed, labels, fields, fv, tables):
    left, right = PAIRS[seed]
    jobs = [labels[seed, arm] for arm in (left, right)]
    sides = [[fields[j, str(p)] for p in PITCHES] for j in jobs]

    def ranges(samples):
        result = {k: comparison(*[[num(r, k) for r in side] for side in samples]) for k in AXES}
        heat_keys = ('area_rise_K', 'equal_supported_rise_K')
        pooled = [[num(r, k) for r in side for k in heat_keys] for side in samples]
        result['joint_heat_K'] = comparison(*pooled)
        return result

    two = ranges(sides)
    cut = {}
    for name, source in fv.items():
        cut[name] = {}
        for key, unit, axis, scale in [('loss', 'W', 'loss_mW', 1e3), ('drop', 'V', 'drop_mV', 1e3),
                                       ('sense', 'V', 'sense_abs_uV', 1e6)]:
            span = [[num(source[(j,)], f'{key}_{edge}_{unit}') * scale for edge in ('low', 'high')]
                    for j in jobs]
            cut[name][axis] = comparison(*span)

    def charge_values(job, models):
        rows = [r for r in tables['charge'] if r['job'] == job and r['panel_model'] in models]
        if len(rows) != 2 * len(models) or not all(flag(r, 'physical_pair') for r in rows):
            return []
        return [num(r, key) * 1e15 for r in rows for key in ('mutual_F', 'reverse_F')]

    charge = {model: comparison(*(charge_values(j, (model,)) for j in jobs)) for model in PANELS}
    charge['pooled'] = comparison(*(charge_values(j, PANELS) for j in jobs))
    added = {r['job']: r for r in tables['fields-sensitivity']}
    sensitivity_only = None
    if set(jobs) <= added.keys():
        sensitivity_only = ranges([side + [added[j]] for j, side in zip(jobs, sides)])
    signed = []
    for pitch in (PITCHES[0], None, PITCHES[1]):
        if pitch is None:
            if not set(jobs) <= added.keys():
                continue
            a, b = (added[j] for j in jobs)
        else:
            a, b = (fields[j, str(pitch)] for j in jobs)
        signed.append({'pitch_mm': num(a, 'pitch_mm'), 'extra': pitch is None,
                       'left': pickup(a), 'right': pickup(b),
                       'absolute_pickup_delta_mV': num(a, 'absolute_inductive_mV') -
                                                   num(b, 'absolute_inductive_mV')})
    return {'seed': seed, 'left': left, 'right': right, 'two_field_grids': two, 'cut_face': cut,
            'sensitivity_with_extra_mesh': sensitivity_only,
            'mutual_fF': charge, 'paired_signed_probes': signed}


def assess(root):
    tables = {key: read(root, key) for key in FILES}
    fields, labels, fv = validate_base(tables)
    extra = sensitivity(tables, fields, labels)
    charges = tables['charge']
    holds = {key: sum(not flag(r, key) for r in charges)
             for key in ('physical_pair', 'source_column_ok', 'receiver_column_ok')}
    return {
        'scope': 'postfreeze_strict_chime_supplement', 'primary_credit': False,
        'unique_drawings': len(labels), 'field_meshes': len(fields),
        'center_holds': sum(flag(r, 'center_deposition_rejected') for r in fields.values()),
        'max_off_center_W': max(num(r, 'off_center_W') for r in fields.values()),
        'charge_observations': len(charges), 'charge_holds': holds,
        'extra_geometry': extra,
        'comparisons': [pair_summary(seed, labels, fields, fv, tables) for seed in PAIRS],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path, help='directory containing the chime-* folders')
    args = parser.parse_args()
    try:
        result = assess(args.data)
    except (OSError, ValueError, KeyError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
