# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M13a input declarations. Field names are stable across orderable parts."""
from copy import deepcopy

VERSION = 'haslam.converter-research/1'
FAMILIES = 'buck boost buck_boost inverting sepic cuk flyback forward bridge resonant switched_capacitor extension'.split()
ROLES = 'controller regulator driver switch diode clamp snubber capacitor inductor transformer resistor shunt auxiliary connector'.split()
OWNERS = 'human research fabricator integration measurement review engine'.split()
GRADES = 'recommended absolute guaranteed typical characterization'.split()
STATES = 'published measured digitized unavailable conflict not_applicable'.split()
# Groups form the union BEFORE any candidate is chosen. All multi-role cards
# inherit every relevant group. Names after @ are table columns with units.
FIELDS = {}


def group(roles, analysis, descriptions, owner='research'):
    for spec in descriptions.split():
        name,_,kind = spec.partition(':')
        if name in FIELDS:
            raise ValueError(name)
        table = kind.startswith('@')
        fields = dict(roles=roles.split(), affects=analysis, owner=owner,
                      type='table' if table else ('number' if kind else 'text'),
                      unit=None if table or not kind else kind, grades=GRADES)
        if table:
            fields.update(columns=kind[1:].split(','), interpolation='none until engineering review',
                          coverage='published domain including requested scenarios or report gap')
        FIELDS[name] = fields


group('*','assembly','pin_map pin_functions nc_dnc exposed_pads footprint land_pattern dimensions_mm height:m '
      'pin_one rotation:deg courtyard paste_mask assembly_restrictions packaging lifecycle')
group('*','sourcing','availability price_breaks supplier_codes quantity_basis assembly_fees')
group('*','verification','recommended_limits absolute_limits tolerances aging derating reference_data model_limits')
group('*','thermal','temperature_limits thermal_paths thermal_test_conditions')
group('controller regulator','feasibility','vin_min:V vin_max:V vout_min:V vout_max:V startup_range bias_rails '
      'output_envelope control_law mode_pins reference:V reference_drift feedback_bias:A '
      'iq:@vin_V,temperature_C,current_A shutdown_current:A efficiency:@vin_V,vout_V,load_A,temperature_C,ratio')
group('controller regulator','timing','frequency_min:Hz frequency_max:Hz frequency_setting synchronization '
      'spread_spectrum min_on:s min_off:s duty_limits dropout bootstrap_refresh mode_transitions')
group('controller regulator','stability','compensation_allowed plant_model loop_response:@frequency_Hz,gain_dB,phase_deg '
      'sense_method current_gain offset:V filtering slope_compensation blanking:s delay:s')
group('controller regulator','faults','limit_method trip_thresholds uvlo ovlo soft_start prebias enable tracking '
      'power_good short_circuit hiccup reverse_current shutdown_sequence')
group('switch regulator','switching','rds:@junction_C,drive_V,current_A,ohm '
      'gate_charge:@vds_V,current_A,drive_V,charge_C qgd:C qgs:C output_charge:@vds_V,charge_C '
      'capacitance:@vds_V,ciss_F,coss_F,crss_F output_energy:@vds_V,energy_J '
      'switching_energy:@bus_V,current_A,drive_V,gate_ohm,junction_C,on_J,off_J included_losses')
group('driver controller regulator','drive','gate_supply drive_source_sink dead_time:s edge_waveforms bootstrap_limits')
group('driver controller regulator switch diode','parasitics','package_rl reference_plane junction_to_pad:K/W')
group('switch regulator diode clamp','commutation','forward_drop:@junction_C,current_A,drop_V '
      'recovery:@junction_C,current_A,slew_A_per_s,charge_C leakage:A surge_limits')
group('diode clamp snubber','protection','clamp_curve junction_capacitance repetitive_energy:J pulse_conditions')
group('inductor transformer','magnetics','inductance:H incremental:@temperature_C,bias_A,frequency_Hz,inductance_H '
      'saturation_definition saturation:A rms_basis dcr:@temperature_C,ohm '
      'winding_core:@temperature_C,bias_A,ripple_App,frequency_Hz,ac_W,core_W waveform shielding resonance:Hz')
group('transformer','isolation','turns dots leakage_H magnetizing_H interwinding_F core winding insulation')
group('capacitor','impedance','nominal:F dielectric rated:V bias:@temperature_C,bias_V,frequency_Hz,ac_V,effective_F '
      'impedance:@temperature_C,bias_V,frequency_Hz,real_ohm,imag_ohm esr:ohm esl:H ripple_rating '
      'self_heating lifetime mounting_included')
group('resistor shunt snubber','passives','resistance:ohm available_values tempco:1/K power:W pulse_rating parasitics kelvin')
group('auxiliary connector','interfaces','interface_constraints power_states')
group('application','synthesis','functional_nets straps required_networks optional_networks bias_start '
      'programming_equations allowed_ranges component_pools state_connections kelvin_pairs commutation_paths '
      'sensitive_nodes thermal_contacts mandatory_geometry prohibited_connections reference_bom')
group('crossing multiphase bidirectional','transition','region_law bypass leg_timing synchronization_method '
      'phase_relationship current_sharing phase_shedding direction_changes fault_transitions')
group('isolated mains high_energy','isolation','barrier_domains feedback_isolation isolation_bias certifications '
      'surge_data installation_constraints safety_review')
group('extension','model','unmapped_behaviour unsupported_states additional_dependencies')

CONTEXT = {
    'human': 'load_profile startup shutdown prebias transient_limits ripple_bandwidth measurement_points '
             'environment mandatory_checks market dimensions isolation direction objectives quantity currency region',
    'fabricator': 'stack_options fabrication_rules process_tolerances assembly_permissions',
    'integration': 'source_impedance connectors keepouts thermal_boundaries return_references',
    'measurement': 'bench_evidence model_uncertainty',
    'review': 'model_approval footprint_qualification safety_applicability',
}
# Every external input to the fixed-point replay passes through this boundary.
INPUTS = {
    'request': 'topology vin_V vout_nominal_V power_out_W current_out_A controller',
    'intent': 'requirements scenarios ports',
    'fixture': 'choice parts stack seed width_mm half_mm',
    'library': 'fixtures domain builds line_V stackups model_revision kicad_header',
}
INPUTS.update(
    choice='stage clock choke inputs outputs scale series shunt sense',
    component='value mpn package pins lands functions H dcr_ohm tolerance F rating_V ohm',
    stack='foil core',
    build='process cases',
    process='foil etch dx dy plating core er conductivity',
    case='kind parameters',
    parameters='label corner clock switch esr mismatch comp series shunt caps',
    corner='fs l_scale c_in c_out tempco esl input_esl dead plateau qrr ac_excess core rds qg dcr nominal_uH iq')
INPUTS = {k:v.split() for k,v in INPUTS.items()}


def applicable(roles):
    return {k:v for k,v in FIELDS.items() if set(roles).intersection(v['roles'])}


def template(roles):
    return {k:dict(state='unavailable',gap=None) for k in applicable(roles)}


FEATURES = 'crossing multiphase bidirectional isolated mains high_energy extension'.split()
RECORDS = dict(
    source='publisher document revision url retrieved',
    gap='subject field owner reason searched',
    request='schema id brief requirements ports scenarios preferences assumptions questions search_scope',
    port='direction polarity return_ref',
    scenario='input output vin_V vout_V',
    part='manufacturer mpn package roles facts',
    application='controller family companions features facts',
    fact='state source locator grade conditions',
    review='subject digest outcome limitations')
RECORDS = {k:v.split() for k,v in RECORDS.items()}
UNITS = dict(vin_V='V',vout_nominal_V='V',power_out_W='W',current_out_A='A',
             ripple_V='V',max_C='degC',loss_W='W')
RULES = [
    'The immutable library is approved for checked buck research only, never for production.',
    'Use keyed objects for requirements, ports, scenarios, parts, applications, sources and gaps.',
    'Context null denotes unknown. Preserve project context. This version supports inline tables only.',
    'Each requirement key maps to {value, quote} with the exact brief substring. Use canonical units. Cite the number with unit, exact MPN or explicit topology wording. '
    'vin_V is [low,high]. topology and controller are strings. Preserve additional hard clauses in other.',
    'Each port needs direction input/output, polarity positive/negative and return_ref. '
    'Scenarios use named port IDs for input/output, signed vin_V, vout_V and current_A or power_W.',
    'Preferences, assumptions and questions are lists of strings. Include search_scope as text.',
    'Every part inherits * plus every role. Applications inherit application plus features. '
    'buck_boost requires crossing. flyback, forward and isolated designs require isolated. '
    'Unrecognized architectures require extension. regulator includes internal switches.',
    'For shared evidence reuse source IDs and part IDs. One card can serve many applications.',
    'Use a keyed gap for unavailable or conflict facts. Refer to it by gap ID. '
    'not_applicable needs a reason. Missing evidence does not grant clearance.',
    'Text facts carry a nonempty value. Numeric facts use value and unit. Tables use all columns '
    'in order, named in the manifest, with finite numeric rows, method and uncertainty. '
    'Use the same part ID in companions, gap subjects and controller references.',
    'Fixture references copy exact objects from example.json. For new proposals submit facts, '
    'never approval. Include no extra top-level fields. Review records are engine-owned.'
]


def manifest():
    return deepcopy(dict(
        model=dict(name='M14 single synchronous buck',ambient_C=25,mode='steady CCM',
                   inputs='Supply vin_V endpoints, vout_nominal_V and power_out_W or current_out_A. '
                          'Include correlated scenarios. Line endpoints and midpoint at rated load are added.',
                   limits='Reviewed cards only. Integrated input through 30 V, discrete through 15 V, '
                          'output bias data through 10 V. Current, duty, CCM and startup checked per application.',
                   unresolved=['transient regulation','stability of internally compensated devices','production DFM'],
                   coverage=['loss','filtered ripple','thermal','current headroom','external compensation margins'],
                   external_tools=['KiCad CLI for DRC and refill'],assumptions='M12 process and thermal sensitivities, fixed 45 mOhm and 5 nH source',
                   geometry_units='mm for imported lands, stack dimensions and process offsets',
                   scenario_units='SI except nominal_uH, clock in choice is kHz, shunt in choice is pF'),
        schema=VERSION,features=FEATURES,records=RECORDS,units=UNITS,rules=RULES,fields=FIELDS,roles=ROLES,families=FAMILIES,
                         owners=OWNERS,states=STATES,grades=GRADES,inputs=INPUTS,
                         context={k:v.split() for k,v in CONTEXT.items()}))
