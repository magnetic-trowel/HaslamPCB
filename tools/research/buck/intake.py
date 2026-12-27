# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline request/response protocol for an LLM preparing a buck study."""
import hashlib
import json
import math

VERSION = "haslam.buck-intake/1"
BANK_REQUESTS = {'C1.impedance','C3.impedance','C6.impedance','capacitor_paths'}

# Keep the input contract available without the numerical dependencies.
M5_TABLES = {
    'channels': (('junction_C','current_A'),('high_ohm','low_ohm'),
                 'Use typical values at 5 V drive. Cover the full-load DC current.'),
    'L1.bias': (('temperature_C','current_A'),('incremental_H',),
                'One positive test frequency. Include zero through at least the expected peak current.'),
    'L1.loss': (('temperature_C','dc_A','ripple_App','Hz'),('dcr_ohm','ac_W','core_W'),
                'Cover 500 kHz and full-load current. Exclude DC winding loss from ac_W.'),
    'C1.bias': (('temperature_C','bias_V'),('effective_F',),
                'Cover input line voltages. One positive test frequency and AC amplitude per table.'),
    'C6.bias': (('temperature_C','bias_V'),('effective_F',),
                'Cover output voltage. One positive test frequency and AC amplitude per table.')
}


def read_json(stream):
    def unique(pairs):
        result = dict(pairs)
        if len(pairs)!=len(result):
            raise ValueError("duplicate JSON key")
        return result
    return json.load(stream,object_pairs_hook=unique)


def questions(study):
    """Yield requests in dependency order. Human decisions and evidence are distinct."""
    def ask(key,owner,impact,prompt,columns,refs=()):
        return dict(id=key,owner=owner,affects=impact,question=prompt,
                    refs=list(refs),columns=columns.split())

    yield ask('regulation','user','output acceptance',
              'What voltage window and ripple limit apply at which pins and bandwidth?',
              'min_V max_V ripple_Vpp bandwidth_Hz probe_text')
    yield ask('loads','user','control and transient response',
              'Which load steps, startup and light-load cases must work?',
              'case_text from_A to_A slew_A_per_s settle_s allowed_excursion_V')
    yield ask('environment','user','thermal limits',
              'What ambient range, enclosure, airflow and cooling arrangements apply?',
              'min_C max_C cooling_text')
    yield ask('constraints','user','feasibility and Pareto objectives',
              'What outline, connectors, approved parts, cost limits and optimization priorities apply? Identify hard limits.',
              'constraint_text priority_text')
    yield ask('source','integration','input stress and stability',
              'Provide the source and harness impedance sweep at the input reference plane.',
              'Hz real_ohm imag_ohm plane_text')
    yield ask('observers','integration','coupling and EMI',
              'Identify sensitive port pairs, terminations, observation bands and allowed excursions.',
              'pins_text termination_text min_Hz max_Hz limit_text')
    yield ask('stack','fabricator','field extraction and fabrication',
              'Supply ordered stack layers, finished thickness, material properties, plating and fabrication rules.',
              'layer_text thickness_m material_text properties_text rules_text')
    yield ask('boundaries','integration','temperature prediction',
              'Supply surface heat transfer and mounting paths for each cooling case.',
              'surface_text ambient_C h_W_per_m2K contact_text')
    if (not isinstance(study.get('brief'),str) or not study['brief'].strip()
            or study.get('schema')!='haslam.buck-study/1'
            or study.get('required',{}).get('topology','single_nonisolated_synchronous_buck')
            !='single_nonisolated_synchronous_buck'):
        raise ValueError("expected a buck study and human brief")
    if not all(k in study.get('required',{}) for k in ('vin_V','vout_nominal_V','power_out_W')):
        yield ask('operating_point','user','basic converter definition',
                  'Extract the input range, target voltage and output power. Ask only for missing quantities.',
                  'min_V max_V output_V power_W')
    c = study.get('candidate')
    if not c:
        yield ask('circuit','research','model selection',
                  'Propose the controller and a pin-level circuit with unique references, parts and nominal values.',
                  'ref_text part_text pins_text value_text')
        return
    branches = c['branches']
    refs = {p['id'] for p in branches}
    if len(refs)!=len(branches) or 'U1' in refs:
        raise ValueError("duplicate circuit reference")
    refs.add('U1')
    proposed = study.get('intake',{}).get('proposals',{})
    if (set(proposed)-refs or 'U1' in proposed or
            any(not isinstance(p,str) or not p.strip() for p in proposed.values())):
        raise ValueError("unknown or conflicting proposed reference")
    yield ask('geometry','integration','electrical and thermal extraction',
              'Identify the board revision, stack, refill, component placements, terminals, vias and net geometry.',
              'board_text revision_text terminals_text')
    yield ask('channels','research','conduction loss and thermal feedback',
              'Provide high and low side on-resistances versus temperature, drive and current. Distinguish typical and limit values.',
              'junction_C drive_V current_A high_ohm low_ohm statistic_text',['U1'])
    yield ask('control','research','stability and operating modes',
              'Identify the control law, compensation, PWM modes, startup, current limits and supported operating envelope.',
              'mode_text min_Hz max_Hz limits_text model_text',['U1'])
    yield ask('switching','research','edge shape and power loss',
              'Find switching energy or charge models, dead time and reverse conduction versus operating point. State which losses are included.',
              'vin_V current_A junction_C dead_s model_text included_text',['U1'])
    yield ask('package','research','commutation loop and coupling',
              'Supply a pin-ordered package parasitic model and identify any board lands it includes.',
              'pins_text plane_text model_text',['U1'])
    groups = {}
    if study.get('intake',{}).get('model')=='buck-332-M5':
        yield ask('joint_contacts','research','per-device temperature feedback',
                  'Supply one internal-to-pad thermal resistance for each modeled device. '
                  'Use all modeled lands per device. Exclude board spreading and ambient resistance.',
                  'ref_text thermal_K_per_W',['U1','L1','C1','C2','C3','C6','C7'])
        yield ask('capacitor_paths','integration','resonance, sharing and mounting loss',
                  'Supply one series feed plus return path per capacitor, excluding copper already modeled. '
                  'Give one optional signed mutual per row with a different reference in the same bank. '
                  'For PCB extraction provide refilled KiCad copper with a stackup, J1/J2 bus pairs '
                  'and zero mount R, L and mutual in this table. '
                  'Use none and zero for no mutual. Supply terminal sweeps without lands.',
                  'ref_text part_text tolerance_fraction mount_ohm mount_H coupled_ref_text mutual_H',
                  ['C1','C2','C3','C6','C7'])
    for p in branches:
        ref = p['id']
        kinds = [k for k in ('F','H','ohm') if k in p]
        if len(kinds)!=1:
            raise ValueError("expected a capacitor, inductor or resistor")
        kind = kinds[0]
        number = proposed.get(ref)
        if not number:
            yield ask(ref+'.part','research','BOM and model selection',
                      'Propose a manufacturer part matching the nominal value, rating and footprint.',
                      'part_text footprint_text rating_text',[ref])
        groups.setdefault((kind,number or ref,p[kind]),[]).append(ref)
    for (kind,part,_),members in groups.items():
        key = members[0]+'.'
        if kind=='F':
            yield ask(key+'bias','research','effective capacitance and ripple',
                      'Provide effective capacitance versus DC bias and temperature. State the AC test stimulus.',
                      'bias_V temperature_C stimulus_Vrms Hz effective_F',members)
            yield ask(key+'impedance','research','resonance, sharing and ESR heating',
                      'Supply signed complex impedance for each bias and temperature. Identify the mounting plane and included lands.',
                      'bias_V temperature_C Hz real_ohm imag_ohm plane_text',members)
        elif kind=='H':
            yield ask(key+'bias','research','saturation and peak current',
                      'Provide incremental inductance versus DC current and temperature with test frequency.',
                      'current_A temperature_C Hz incremental_H',members)
            yield ask(key+'loss','research','winding and magnetic heating',
                      'Separate DCR, additional AC winding loss and core loss under triangular ripple.',
                      'dc_A ripple_App Hz temperature_C dcr_ohm ac_W core_W',members)
        else:
            yield ask(key+'drift','research','feedback accuracy',
                      'Provide divider resistance tolerance, temperature coefficient and reference temperature.',
                      'ohm tolerance_fraction ppm_per_K reference_C',members)
    for key,impact,prompt,cols in [
            ('ratings','derating and feasibility','Provide ratings, tolerances and required derating per reference.',
             'ref_text limits_text tolerance_text derating_text'),
            ('contacts','thermal mapping','Identify pad contact sets and package heat paths. Distinguish measured package paths from board-dependent metrics.',
             'ref_text pads_text path_text thermal_K_per_W')]:
        yield ask(key,'research',impact,prompt,cols,sorted(refs))


def validate(q,answer):
    if not isinstance(answer,dict):
        raise ValueError(q['id'])
    def text(x):
        return isinstance(x,str) and bool(x.strip())
    if answer.get('kind')=='unknown':
        if set(answer)!={'kind','reason'} or not text(answer['reason']):
            raise ValueError("explain missing evidence")
        return
    keys = {'kind','source','revision','conditions','uncertainty','rows'}
    if (set(answer)!=keys or not all(text(answer[k]) for k in keys-{'rows'})
            or answer['kind'] not in ('user','vendor','measured','assumed')
            or not isinstance(answer['rows'],list) or not answer['rows']):
        raise ValueError("invalid evidence for "+q['id'])
    if q['owner']=='user' and answer['kind'] not in ('user','assumed'):
        raise ValueError("design intent requires user evidence")
    for row in answer['rows']:
        if not isinstance(row,dict) or set(row)!=set(q['columns']):
            raise ValueError("missing or unexpected columns for "+q['id'])
        for k,v in row.items():
            if k.endswith('_text'):
                if not text(v) or (k=='ref_text' and q['refs'] and v not in q['refs']):
                    raise ValueError(k)
            elif type(v) not in (int,float) or not math.isfinite(v):
                raise ValueError(k)
            elif k in ('min_Hz','max_Hz','Hz','bandwidth_Hz','effective_F','incremental_H',
                        'thickness_m','ohm','thermal_K_per_W') and v<=0:
                raise ValueError(k)
            elif k not in ('imag_ohm','ppm_per_K','mutual_H') and not k.endswith('_C') and v<0:
                raise ValueError(k)
        for unit in ('V','C','Hz'):
            if 'min_'+unit in row and row['min_'+unit]>row['max_'+unit]:
                raise ValueError("reversed range")
        if row.get('tolerance_fraction',0)>=1:
            raise ValueError("invalid tolerance")
    if 'ref_text' in q['columns'] and q['refs']:
        if {r['ref_text'] for r in answer['rows']}!=set(q['refs']):
            raise ValueError("incomplete reference coverage")


def intake(study,reply=None):
    config = study.get('intake',{})
    if config.get('schema',VERSION)!=VERSION:
        raise ValueError("unsupported intake")
    digest = hashlib.sha256(json.dumps(study,sort_keys=True,allow_nan=False).encode()).hexdigest()
    template = dict(schema=VERSION,study_sha256=digest,answers={})
    if reply is None:
        reply = template
    if (not isinstance(reply,dict) or set(reply)!=set(template) or reply['schema']!=VERSION
            or reply['study_sha256']!=digest or not isinstance(reply['answers'],dict)):
        raise ValueError("reply must match this study")
    requests = list(questions(study))
    answers = reply['answers']
    ids = {q['id'] for q in requests}
    if len(ids)!=len(requests) or set(answers)-ids:
        raise ValueError("duplicate or unknown request")
    pending,review = [],[]
    for q in requests:
        k = q['id']
        if k in BANK_REQUESTS and study.get('intake',{}).get('model')=='buck-332-M5':
            q['switching_bank'] = dict(required_together=sorted(BANK_REQUESTS),
                conditions='Use terminal plane and identical Hz grids spanning resonance, 500 kHz through 1 GHz. '
                'Include low frequencies below resonance. Cover all input lines or output voltage and the thermal iteration range. '
                'Do not apply separate bias curves to biased sweeps.')
        if k in M5_TABLES and study.get('intake',{}).get('model')=='buck-332-M5':
            axes,values,note = M5_TABLES[k]
            q['review_table'] = dict(axes=list(axes),values=list(values),conditions=note,
                grid='Supply every combination once. Cover cold and hot iterations starting at 25 and 120 C. Report gaps rather than extrapolating.')
        if k in answers:
            validate(q,answers[k])
            if answers[k]['kind'] not in ('unknown','assumed'):
                review.append(k)
                continue
        pending.append(q)
    return dict(schema=VERSION,study=study,
                instructions=[
                    'Use existing evidence first. Ask the human only for unresolved intent or constraints.',
                    'Research the exact part and revision. Report assumptions and unknowns explicitly. Never invent measurements.',
                    'Return the reply template with cumulative answers keyed by request ID. Use one row per operating point.',
                    'Use the exact column names and units. Fields ending in _text are strings. Other fields are finite numbers.',
                    'Identify the document, page or figure, test conditions and uncertainty. Separate different mounting planes.',
                    'Shared component rows describe one part per listed reference. Update the study before changing part identities.'],
                answer_format=dict(kind='user | vendor | measured | assumed',source='citation or record',
                                   revision='revision or date',conditions='applicability',uncertainty='bounds or unknown',
                                   rows=['object with the requested columns']),
                unknown_format=dict(kind='unknown',reason='missing information'),
                reply_template=reply,requests=pending,awaiting_review=review,
                user_questions=[q['id'] for q in pending if q['owner']=='user'],
                solver_inputs_applied=False,
                status='exploration_only',hardware_validated=False)
