# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The parts library: sourced records of electronic parts, one JSON file per part.

    records/<class>/<MPN>.json   full records: one orderable part each ('/' in an MPN becomes '_'), with every fact in
                                 REQUIRED[class] given or listed in `gaps` with a reason
    board/<name>.json            board records: a part family named by a regular expression, with what the board physics
                                 reads and nothing required (haslam.parts.board)

Records hold manufacturer facts with their conditions and locators, digitized or tabulated curves, loss-model fits and
references to vendor models. They never hold approval, pricing decisions or vendor model files.

`python -m haslam.parts` checks every record; docs/topics/workflow/adding-parts.md says how to add one.
"""
from functools import lru_cache
from math import isfinite, log, exp
from pathlib import Path
import json
import re
import sys

SCHEMA = 'haslam.part/1'
ROOT = Path(__file__).resolve().parent/'records'
STATUS = ('research record','board record')
CLASSES = ('controller','regulator','inductor','capacitor','mosfet','bjt','protection','diode','zener','charger')
CLASSES += ('gate_driver',)
CLASSES += ('load_switch',)
CLASSES += ('reference',)
CLASSES += ('optocoupler',)
CLASSES += ('ferrite_bead',)
WOUND = ('coupled_inductor','transformer','common_mode_choke')     # parts with several windings on one core: `windings`
CLASSES += WOUND
CLASSES += ('bridge',)
CLASSES += ('igbt',)
CLASSES += ('jfet',)
CLASSES += ('sense_resistor',)
CLASSES += ('fuse','resettable_fuse')
CLASSES += ('ntc','inrush_limiter')
CLASSES += ('supervisor',)
CLASSES += ('battery_protector',)
CLASSES += ('led',)
CLASSES += ('crystal','resonator')
CLASSES += ('photodiode','phototransistor')
# classes a board record may have; `ic` is any other integrated circuit that is only a load on its supply: memory, logic, op-amp,
# interface, sensor, codec, display driver
BOARD_CLASSES = CLASSES+('driver','mcu','module','ic')
UNITS = {'V','kV','mV','uV','A','mA','uA','nA','ohm','mohm','kohm','Mohm','H','mH','uH','nH',
         'F','uF','nF','pF','Hz','kHz','MHz','GHz','s','ms','us','ns','C','K','K_W','W','mW',
         'J','uJ','nJ','C_W','nC','uC','pC','mm','mm2','um','g','pct','fraction','ratio',
         'dB','S','mS','uS','A_V','V_V','V_s','V_us','A_us','ppm_C','pct_C','count','mV_V','mV_A','mV_K'}
UNITS |= {'V_ns'}            # slew rate and common-mode transient immunity; 1 V/ns = 1 kV/us
UNITS |= {'ppm_V','ppm_mA','deg'}  # line and load regulation of a reference, phase
UNITS |= {'A2s'}                   # melting or surge integral I2t
UNITS |= {'mJ'}                    # switching energy
UNITS |= {'nV_rtHz'}               # noise voltage density
UNITS |= {'uV_C'}                  # thermal voltage of a resistor against its terminals
UNITS |= {'mW_K'}                  # dissipation constant of a thermistor
SHARED = {'same_as','shared_as'}          # of a param: the other part that prints the same figure of a table
STRINGS = {'cond','src','loc','note','type','method','uncertainty'}|SHARED
UNITS |= {'nm','mcd','lm','mW_sr'}    # wavelength, luminous intensity and flux, radiant intensity
UNITS |= {'mW_cm2','lx'}             # irradiance and illuminance
UNITS |= {'fF','uW','ppm','ppm_C2'}  # motional capacitance, drive level, frequency tolerance and the parabola of a tuning fork
NUMBERS = {'min','typ','max'}
METHODS = {'table','text','digitized','model','vendor-data','computed','fit'}
MODEL_KINDS = {'spice','ibis','s-parameter','thermal','loss-tool','simulation-tool','reference-design','other'}
SOURCE_KINDS = {'datasheet','model','web','characterization','application-note','errata','other'}
# Distributor listings: where the part can be bought or assembled, as seen on `retrieved`.
# JLCPCB 'basic' parts carry no feeder fee; 'preferred' are extended parts JLC flags as stocked.
DISTRIBUTORS = {'JLCPCB','LCSC','other'}
STOCK_LIBRARIES = {'basic','preferred','extended','none'}
TOP = {'schema','mpn','manufacturer','class','polarity','status','summary','family','variants','sources','package',
       'params','curves','loss_model','equations','models','gaps','ambiguities','notes','stock','topology','match','library','function',
       'technology','control','windings','outputs','chips'}
# What an `ic` record's part does, where that is one of these: parts of one function share a typical-over-maximum supply current
# (haslam.parts.board.typ_of_max)
FUNCTIONS = ('amplifier','logic','can','rs485','motor driver','memory','rtc','sensor','converter','usb or ethernet','port expander','led')
# What switches the outputs of a `gate_driver` that has no logic input: the drain-to-source voltage of its own MOSFET (synchronous
# rectifier controllers) or an oscillator inside
CONTROLS = ('drain voltage','oscillator')
# What an entry of `ambiguities` is about: the maker's model against its data sheet, a figure against a table, two places of the
# documents, versions of the part that share a name, or a value that holds at another condition than the reader may expect
AMBIGUITIES = ('model','figure','document','variant','condition')
# MOSFET channel type, or N for an NPN and P for a PNP transistor. Every other number of these classes is a
# magnitude: a P-channel record stores VDS, VGS, ID, threshold and charge as positive values, a PNP record its
# VCE, VBE and IC, and `polarity` alone carries the sign.
POLARITIES = ('N','P')
MAGNITUDES = ('vds_max_','vgs_th_','rds_on_','qg_','qgs_','qgd_','qoss_','qrr_','body_diode_vf_','ciss_','coss_','crss_')
# What a protection record's `topology.elements` may hold, each [kind, pin, pin]:
#   avalanche      [cathode, anode]  clamps when the cathode is positive, conducts forward otherwise
#   bidirectional  [pin, pin]        clamps both ways
#   steering       [anode, cathode]  low-capacitance diode from ground to a line or from a line to the rail
ELEMENTS = ('avalanche','bidirectional','steering')
# Facts the converter and buck models consume. Each must be present or be named in
# a gap with a reason. Keys are param names, curve names, 'loss_model' or 'equations.<name>'.
REQUIRED = {
    'controller': ['vin_V','clock_kHz','reference_V','current_limit_A','on_time_min_ns',
                   'quiescent_uA','tj_max_C','theta_ja_K_W','equations.clock_setting',
                   'equations.output_setting'],
    # A linear regulator. dropout_mV holds at dropout_at_A, psrr_dB at psrr_at_Hz. Line and load regulation are
    # magnitudes per volt and per ampere, whatever way the sheet prints them. A part with a reference_V or
    # a set_current_uA is adjustable and also needs equations.output_setting (missing() asks for it).
    'regulator': ['vin_V','vout_V','iout_max_A','dropout_mV','quiescent_uA','current_limit_A',
                  'line_regulation_mV_V','load_regulation_mV_A','psrr_dB','cout_min_uF','cout_esr_mohm',
                  'tj_max_C','theta_ja_K_W','dropout_vs_current','ground_current_vs_current','psrr_vs_frequency'],
    'inductor': ['inductance_uH','dcr_mohm','isat_A','irms_A','srf_MHz','temperature_max_C',
                 'inductance_vs_current','loss_model'],
    'capacitor': ['capacitance_uF','rated_V','temperature_max_C','esl_nH',
                  'capacitance_vs_dc_bias','esr_vs_frequency','impedance_vs_frequency',
                  'capacitance_vs_temperature'],
    'mosfet': ['vds_max_V','vgs_max_V','vgs_th_V','rds_on_mohm','qg_nC','qgs_nC','qgd_nC',
               'qoss_nC','qrr_nC','rg_ohm','body_diode_vf_V','tj_max_C','theta_jc_K_W',
               'rds_on_vs_temperature','capacitance_vs_vds'],
    # A bipolar transistor. hfe_ratio holds at hfe_at_A, vce_sat_V at vce_sat_at_A with IC/IB = vce_sat_beta_ratio.
    'bjt': ['vceo_max_V','vebo_max_V','ic_max_A','pd_W','hfe_ratio','hfe_at_A','vce_sat_V','vce_sat_at_A','vce_sat_beta_ratio',
            'vbe_on_V','ft_MHz','cob_pF','cib_pF','storage_time_ns','fall_time_ns','tj_max_C','theta_ja_K_W',
            'hfe_vs_ic','vce_sat_vs_ic','vbe_on_vs_ic','cob_vs_vcb'],
    # An ESD or surge protector: TVS diode, diode array. vbr_V holds at vbr_at_mA and vclamp_V at vclamp_at_A, both between a
    # line and the reference pin named in the record's `topology`; the pulse shape is in cond.
    'protection': ['vrwm_V','vbr_V','vbr_at_mA','ir_uA','vclamp_V','vclamp_at_A','ipp_A','ppk_W','rdyn_ohm','cj_pF',
                   'esd_contact_kV','tj_max_C','vclamp_vs_ipp','cj_vs_vr'],
    # A battery charger; one with a switching converter has a clock_kHz besides, and gaps where a register sets a value. Linear: fast charge current = prog_gain_V/RPROG; precharge and termination currents are ratios of
    # it; recharge starts recharge_drop_V below vreg_V; tj_reg_C is where the charge current starts to fall to hold the temperature.
    'charger': ['vin_V','uvlo_rising_V','vreg_V','icharge_max_A','prog_gain_V','iprecharge_ratio','vprecharge_V','iterm_ratio','recharge_drop_V','rds_on_mohm',
                'quiescent_uA','battery_leakage_uA','tj_reg_C','tj_max_C','theta_ja_K_W','icharge_vs_tj','equations.charge_current'],
    # A Zener diode used as a reference or a clamp. vz_V and zz_ohm hold at vz_at_mA, zzk_ohm at zzk_at_mA, ir_uA at ir_at_V.
    'zener': ['vz_V','vz_at_mA','zz_ohm','zzk_ohm','zzk_at_mA','ir_uA','ir_at_V','tempco_mV_K','vf_V','vf_at_mA','cj_pF','pd_W',
              'theta_ja_K_W','tj_max_C','zz_vs_iz','vz_vs_iz','cj_vs_vr'],
    'diode': ['vrrm_V','if_avg_A','ifsm_A','vf_V','ir_uA','cj_pF','tj_max_C','theta_K_W',
              'vf_vs_if','ir_vs_vr','cj_vs_vr'],
    # A chip ferrite bead. Z = R + jX of the series equivalent at no bias; impedance_vs_dc_bias is |Z| at 100 MHz against the DC current
    # through the bead. haslam.parts.bead turns these into an equivalent circuit.
    'ferrite_bead': ['impedance_100MHz_ohm','dcr_mohm','rated_current_A','temperature_max_C','impedance_vs_frequency',
                     'resistance_vs_frequency','reactance_vs_frequency','impedance_vs_dc_bias'],
}
# A gate driver without power switches (a board record of one has the wider class `driver`). supply_V feeds the output stage;
# rise_time_ns, fall_time_ns and the delays hold at switching_load_nF and switching_supply_V. More facts are due by what the
# record has: DRIVER_ALSO.
REQUIRED['gate_driver'] = ['channels_count','supply_V','uvlo_rising_V','uvlo_falling_V','source_current_A','sink_current_A',
                           'rout_high_ohm','rout_low_ohm','propagation_delay_on_ns','propagation_delay_off_ns','rise_time_ns','fall_time_ns',
                           'switching_load_nF','switching_supply_V','quiescent_uA','tj_max_C','theta_ja_K_W']
DRIVER_ALSO = {'hs_max_V': ['boot_supply_V','boot_quiescent_uA','boot_leakage_uA','dead_time_ns','dvdt_immunity_V_ns'],   # a floating high side
               'isolation_kV': ['input_supply_V','dvdt_immunity_V_ns']}                                                  # an isolation barrier
# A switch between a supply and its load: load switches, USB power switches, eFuses, ideal diodes and power multiplexers, with the
# switch inside or as a controller. rds_on_mohm holds at vin_at_V; the resistance of a multiplexer is of one path. The pins say what
# else is due: SWITCH_SETTINGS.
REQUIRED['load_switch'] = ['channels_count','vin_V','vin_abs_max_V','iout_max_A','rds_on_mohm','quiescent_uA','shutdown_uA','current_limit_A',
                           'rise_time_us','discharge_ohm','reverse_leakage_uA','tj_max_C','theta_ja_K_W','rds_on_vs_vin','rds_on_vs_temperature']
SWITCH_SETTINGS = {'equations.current_limit_setting': r'I_?(LIM|LM|SET|LIMIT|REF)\d?|R_?(ILIM|SET)',      # a pin of this name sets it with a resistor
                   'equations.rise_time_setting': r'CT\d?|C?SS|SR|D[Vv]/?D[Tt]|CSLEW|CDLY'}               # and this one with a capacitor
# A voltage reference. reference_V and tolerance_pct (largest deviation from the nominal value) hold at 25 C; the spread over
# temperature is tempco_ppm_C or, as the sheet has it, reference_deviation_mV. The pins say which facts are due besides: REFERENCE_ALSO.
REQUIRED['reference'] = ['reference_V','tolerance_pct','load_capacitance_uF','tj_max_C','theta_ja_K_W','reference_vs_temperature']
REFERENCE_ALSO = {'shunt': ['cathode_min_mA','cathode_max_mA','dynamic_impedance_ohm','impedance_vs_frequency'],                              # a pin CATHODE, no supply pin
                  'adjustable': ['cathode_max_V','reference_input_uA','reference_vs_cathode_mV_V','gain_vs_frequency','phase_vs_frequency',
                                 'equations.output_setting'],                                                                                 # a shunt with a pin REF or FB
                  'series': ['vin_V','dropout_mV','quiescent_uA','iout_max_mA','line_regulation_ppm_V','load_regulation_ppm_mA','noise_uV']}
# An optocoupler of one or more equal channels. The input is a light-emitting diode; isolation_kV is the rms test voltage of one minute. What
# else is due depends on the output, by the pins: OPTO_ALSO. ctr_pct holds at ctr_at_mA and 25 C; ctr_vs_current and ctr_vs_temperature have
# an axis ctr_pct or, relative to the value at ctr_at_mA and 25 C, ctr_ratio.
REQUIRED['optocoupler'] = ['channels_count','input_vf_V','input_abs_max_mA','isolation_kV','isolation_capacitance_pF','creepage_mm','ambient_max_C']
OPTO_ALSO = {'transistor': ['ctr_pct','ctr_at_mA','vce_sat_V','vceo_V','collector_max_mA','dark_current_nA','rise_time_us','fall_time_us',
                            'switching_load_ohm','bandwidth_kHz','ctr_vs_current','ctr_vs_temperature'],                       # a pin COLLECTOR
             'logic': ['supply_V','input_threshold_mA','quiescent_uA','output_low_V','output_max_mA','propagation_delay_on_ns',
                       'propagation_delay_off_ns','switching_load_ohm','dvdt_immunity_V_ns'],                                  # a pin VCC
             'triac': ['input_threshold_mA','off_state_max_V','on_state_V','holding_uA','dvdt_off_state_V_us'],                # a pin MAIN...
             'mosfet': ['input_threshold_mA','off_state_max_V','iout_max_A','rds_on_ohm','off_leakage_uA','output_capacitance_pF',
                        'turn_on_us','turn_off_us']}                                                                          # a pin DRAIN...
# What a capacitor of another technology than ceramic needs in place of REQUIRED['capacitor']; the record's `technology` names it
# (absent: ceramic). These parts have no DC bias effect worth a curve but a leakage, a wear-out life and a rated ripple current, named
# ripple_current_<frequency>_<ambient>C_A after the conditions of the rating (rated_ripple reads them; the gap key is ripple_current_A).
# An aluminium electrolytic may give impedance_100kHz_mohm for esr_100kHz_mohm: many sheets rate only |Z|, which is not below the ESR.
POLAR = ['capacitance_uF','rated_V','temperature_max_C','dissipation_factor_fraction','esr_100kHz_mohm','ripple_current_A',
         'leakage_current_uA','endurance_s']
# A film capacitor has no polarity, no leakage worth a limit and no wear-out like an electrolyte; what limits it is the slew rate of the voltage
# (the current through the contacts), the alternating voltage and its own heat.
FILM = ['capacitance_uF','rated_V','temperature_max_C','dissipation_factor_fraction','dv_dt_V_us','esr_100kHz_mohm','ripple_current_A','esl_nH']
TECHNOLOGIES = {'aluminium electrolytic':POLAR,'aluminium polymer':POLAR,'aluminium hybrid':POLAR,'tantalum':POLAR,'tantalum polymer':POLAR,'niobium oxide':POLAR,
                'film polypropylene':FILM,'film polyester':FILM,'film PPS':FILM,'film PEN':FILM}
RIPPLE = re.compile(r'ripple_current_(\d+)(k|M|)Hz_(\d+)C_A')

# Parts with several windings on one core. `windings.rows` holds [name, start, finish, turns]: pins, and turns relative to each other as the
# sheet prints the ratio. The starts are the dotted ends: a current into every start magnetizes the core in the same direction. A tapped
# winding is two rows that share the tap. `windings.measured` names the windings, in series, across which the inductance and the leakage
# inductance (others shorted) were measured. `windings.parallel` lists groups of equal windings that the sheet connects in parallel: sections of
# one winding, whose inductance and leakage are those of the group. isat_A and irms_A say in `type` which windings carry the current.
#   coupled_inductor   inductance_uH and dcr_mohm are of each winding, isat_A at isat_drop_pct, irms_A at irms_rise_K
#   transformer        magnetizing_inductance_uH, never inductance_uH; dcr_<winding>_mohm, a tapped winding end to end under the name its halves
#                      share; saturation as isat_A of the measured winding or as volt_time_V_us
#   common_mode_choke  common_mode_inductance_uH or common_mode_impedance_100MHz_ohm; leakage_inductance_uH is what differential current sees
# isolation_kV is the test voltage between windings, its cond says Vrms or Vdc and the time; isolation_capacitance_pF is the capacitance between them.
REQUIRED['coupled_inductor'] = ['inductance_uH','dcr_mohm','isat_A','irms_A','srf_MHz','isolation_kV','temperature_max_C','inductance_vs_current','loss_model']
REQUIRED['transformer'] = ['magnetizing_inductance_uH','leakage_inductance_uH','isolation_kV','isolation_capacitance_pF','temperature_max_C']
REQUIRED['common_mode_choke'] = ['dcr_mohm','rated_current_A','rated_V','isolation_kV','leakage_inductance_uH','temperature_max_C',
                                 'common_mode_impedance_vs_frequency','differential_mode_impedance_vs_frequency']
WOUND_MAIN = {'coupled_inductor':'inductance_uH','transformer':'magnetizing_inductance_uH','common_mode_choke':'common_mode_inductance_uH'}
WOUND_EITHER = {'coupled_inductor':('leakage_inductance_uH','coupling_ratio'),'transformer':('volt_time_V_us','isat_A'),
                'common_mode_choke':('common_mode_impedance_100MHz_ohm','common_mode_inductance_uH')}       # one of the two is due
DOTS = ('printed','by function','not printed')       # by function: line and load sides of a choke, whose windings run side by side
CARRIED = ('sum of the windings','each winding','one winding','not stated')    # `type` of a saturation or heating current
# Keys of one class that would be misread in another: a single winding is an inductor or a bead, never a transformer or a choke
WOUND_REFUSED = {'coupled_inductor':('magnetizing_','common_mode_','impedance_'),'transformer':('inductance_','common_mode_','impedance_','dcr_mohm'),
                 'common_mode_choke':('inductance_','magnetizing_','impedance_','isat_')}
WOUND_ONLY = ('magnetizing_','leakage_inductance_','coupling_ratio','common_mode_i','volt_time_V_us')

# A bridge rectifier in one package: four diodes, six for three phases, silicon or Schottky. io_avg_A is the average current of the whole
# bridge at its output; each diode carries half of it (a third with three phases), so `if_avg_A`, the average current of one diode, is no
# key of this class and io_avg_A none of a diode. vf_V (at vf_at_A), ir_uA, cj_pF and their curves are of one diode, theta_K_W as its cond says.
REQUIRED['bridge'] = ['vrrm_V','io_avg_A','ifsm_A','i2t_A2s','vf_V','vf_at_A','ir_uA','cj_pF','tj_max_C','theta_K_W','vf_vs_if','ir_vs_vr','cj_vs_vr']
BRIDGE_PINS = ('AC1','AC2','PLUS','MINUS')          # and AC3 with three phases


def bridge_problems(record):
    """What would let a bridge be read as a single diode."""
    params,out = record.get('params') or {},[]
    if 'if_avg_A' in params:
        out.append('params.if_avg_A is the current of one diode: a bridge states io_avg_A, the output of the whole bridge')
    if any(not re.search(r'\bper diode\b',str((params.get(k) or {}).get('cond'))) for k in ('vf_V',) if k in params):
        out.append("params.vf_V: cond says `per diode`; two diodes conduct in series")
    pins = [str(x) for x in ((record.get('package') or {}).get('pins') or {}).values()]
    if sorted(p for p in pins if p!='AC3' and p!='NC')!=sorted(BRIDGE_PINS) or pins.count('AC3')>1:
        out.append('package.pins: AC1, AC2, PLUS and MINUS, one each (AC3 with three phases)')
    return out

# An IGBT, alone or with its diode, or a module of them. Numbers are of one switch, and of the diode across it under names that start with
# `diode_`; switches_count says how many there are. ic_max_A is the continuous rating at the higher case temperature of its cond, never the
# one at 25 C. vce_sat_V holds at vce_sat_at_A. eon_mJ and eoff_mJ are of one pulse at switching_at_A and switching_at_V with rg_test_ohm;
# eon_mJ holds the loss that the recovering diode causes in the
# switch; the loss in the diode itself is diode_erec_mJ at diode_vf_at_A, where a sheet gives it. if_max_A is the rating of the diode, as ic_max_A. A part without a diode says so in the gap of diode_vf_V.
REQUIRED['igbt'] = ['switches_count','vces_max_V','vge_max_V','vge_th_V','ic_max_A','icm_A','vce_sat_V','vce_sat_at_A','eon_mJ','eoff_mJ','switching_at_A',
                    'switching_at_V','rg_test_ohm','qg_nC','cies_pF','coes_pF','cres_pF','short_circuit_us','diode_vf_V','diode_vf_at_A','diode_qrr_nC',
                    'diode_trr_ns','tj_max_C','theta_jc_K_W','diode_theta_jc_K_W','vce_sat_vs_ic','eon_vs_ic','eoff_vs_ic','diode_vf_vs_if']
IGBT_NOT = {'vds_max_V':'vces_max_V','vgs_max_V':'vge_max_V','vgs_th_V':'vge_th_V','rds_on_mohm':'vce_sat_V','body_diode_vf_V':'diode_vf_V','qrr_nC':'diode_qrr_nC',
            'vceo_max_V':'vces_max_V','ciss_pF':'cies_pF','coss_pF':'coes_pF','crss_pF':'cres_pF','rds_on_10V_mohm':'vce_sat_V','rds_on_4V5_mohm':'vce_sat_V',
            'id_A':'ic_max_A','ic_A':'ic_max_A','idm_A':'icm_A','idss_uA':'no key for its leakage','igss_nA':'no key for its leakage','qgd_nC':'qg_nC and the switching energies',
            'eas_J':'escis_mJ','trr_ns':'diode_trr_ns','vf_V':'diode_vf_V','if_avg_A':'if_max_A'}       # names of the mosfet, bjt and diode classes: the igbt name


def transistor_names(record,named):
    """Params and curves that belong to the mosfet and bjt classes and not to the class of the record: the named ones, and every required one that it does not share."""
    kind,held = record['class'],{'params':record.get('params') or {},'curves':record.get('curves') or {}}
    other = {k for c in ('mosfet','bjt') for k in REQUIRED[c]}-set(REQUIRED[kind])-{'pd_W','tj_max_C','theta_ja_K_W','theta_jc_K_W'}
    return [f"{part}.{k}: {'an IGBT' if kind=='igbt' else 'a JFET'} states {named.get(k,'no such quantity')}" for part,keys in held.items() for k in keys if k in named or k in other]


def igbt_problems(record):
    """What would let an IGBT be read as a MOSFET or a bipolar transistor, or its cold rating as the usable one."""
    params = record.get('params') or {}
    out = transistor_names(record,IGBT_NOT)
    out += [f'curves.{k}: an IGBT has no such resistance' for k in record.get('curves') or {} if k.startswith('rds_on') and k not in REQUIRED['mosfet']]
    if re.search(r'\b25 C\b',str((params.get('ic_max_A') or {}).get('cond'))):
        out.append('params.ic_max_A: the rating at the higher case temperature; the one at 25 C is ic_25C_A')
    pins = {str(x) for x in ((record.get('package') or {}).get('pins') or {}).values()}
    if params.get('switches_count',{}).get('typ')==1 and not {'G','C','E'}<=pins:
        out.append('package.pins: G, C and E')
    return out

# A junction FET. It conducts without a gate voltage: idss_mA flows at VGS 0 and vgs_off_V, a reverse gate voltage, stops it. All values are
# magnitudes, and polarity is the channel type. vgd_max_V is the reverse voltage that the gate junctions stand; gfs_S and rds_on_ohm hold at VGS 0
# unless their cond says otherwise.
REQUIRED['jfet'] = ['vgd_max_V','ig_max_mA','vgs_off_V','idss_mA','igss_nA','gfs_S','rds_on_ohm','ciss_pF','crss_pF','noise_nV_rtHz','pd_W','tj_max_C',
                    'theta_ja_K_W','id_vs_vgs','id_vs_vds']
JFET_NOT = {'idss_uA':'idss_mA: IDSS is its drain current at VGS 0, no leakage','vgs_th_V':'vgs_off_V: it conducts at VGS 0','rds_on_mohm':'rds_on_ohm','rds_on_10V_mohm':'rds_on_ohm','rds_on_4V5_mohm':'rds_on_ohm','vds_max_V':'vgd_max_V','coss_pF':'crss_pF','qg_nC':'ciss_pF','id_A':'idss_mA','vgs_max_V':'vgd_max_V','body_diode_vf_V':'no body diode'}


def jfet_problems(record):
    """What would let a depletion device be read as a MOSFET that is off without a gate voltage, and signs."""
    params,curves = record.get('params') or {},record.get('curves') or {}
    out = transistor_names(record,JFET_NOT)
    out += [f'params.{k}: JFET values are magnitudes; polarity carries the sign' for k,p in params.items()
            if not k.startswith('tj_') and isinstance(p,dict) and any(number(p.get(n)) and p[n]<0 for n in NUMBERS)]
    out += [f'curves.{k}: JFET values are magnitudes' for k,c in curves.items() if isinstance(c,dict) and isinstance(c.get('points'),list)
            and not signless([v for q in c['points'] if isinstance(q,list) for v in q if number(v)])]
    pins = {str(x)[:1] for x in ((record.get('package') or {}).get('pins') or {}).values()}
    if not {'G','D','S'}<=pins:
        out.append('package.pins: G, D and S')
    return out

# A resistor that measures a current. pd_W holds up to power_at_C and falls to nothing at power_zero_C, both of the air or of the terminals,
# as the cond of power_at_C says: the two differ by the rise of the board. resistance_tolerance_pct and tempco_ppm_C are signed limits (min and
# max), because makers also give one-sided ones (0 to 150). esl_nH is the inductance in series, emf_uV_C the thermal voltage. With four
# terminals the pins are FORCE1, FORCE2, SENSE1 and SENSE2, with two 1 and 2.
REQUIRED['sense_resistor'] = ['resistance_mohm','resistance_tolerance_pct','tempco_ppm_C','esl_nH','emf_uV_C','pd_W','power_at_C','power_zero_C',
                              'temperature_min_C','temperature_max_C']


def sense_resistor_problems(record):
    """What would let a rating be used at the wrong place or a limit lose its sign."""
    params = record.get('params') or {}
    out = [f'params.{k}: a sense resistor states {name}' for k,name in {'dcr_mohm':'resistance_mohm','esr_mohm':'resistance_mohm','resistance_ohm':
           'resistance_mohm','tolerance_pct':'resistance_tolerance_pct','inductance_nH':'esl_nH','id_A':'no current, but pd_W'}.items() if k in params]
    for k in ('resistance_tolerance_pct','tempco_ppm_C'):
        p = params.get(k)
        if isinstance(p,dict) and not (number(p.get('min')) and number(p.get('max')) and p['min']<=0<=p['max']):
            out.append(f'params.{k}: signed limits, min and max')
    at,zero = (params.get(k,{}) for k in ('power_at_C','power_zero_C'))
    if at and not re.match(r'(ambient|terminal)\b',str(at.get('cond'))):
        out.append('params.power_at_C: cond starts with ambient or terminal')
    if at and zero and not at.get('max',0)<zero.get('max',0):
        out.append('params.power_zero_C: above power_at_C')
    pins = sorted(str(x) for x in ((record.get('package') or {}).get('pins') or {}).values())
    if pins not in (['1','2'],['FORCE1','FORCE2','SENSE1','SENSE2']):
        out.append('package.pins: 1 and 2, or FORCE1, FORCE2, SENSE1 and SENSE2')
    return out

# A fuse that opens once. resistance_mohm is cold, at a tenth of the rated current or less; drop_mV is at the rated current, when it is hot.
# i2t_A2s is the melting integral. At open_at_pct percent of the rated current it opens within open_s. Voltages and breaking current say AC or
# DC in cond. A resettable fuse (polymer PTC) never opens: it carries ihold_A, trips at itrip_A and then dissipates pd_W, whatever the voltage.
# resistance_mohm is that of a new part, r1_mohm the limit an hour after it tripped or was soldered. The two classes share no current rating.
REQUIRED['fuse'] = ['rated_current_A','rated_V','breaking_A','resistance_mohm','drop_mV','i2t_A2s','open_at_pct','open_s','temperature_min_C','temperature_max_C',
                    'time_vs_current']
REQUIRED['resettable_fuse'] = ['ihold_A','itrip_A','rated_V','fault_max_A','resistance_mohm','r1_mohm','trip_at_A','trip_s','pd_W','temperature_min_C','temperature_max_C',
                               'ihold_vs_temperature','time_vs_current']
FUSE_FOREIGN = {'fuse':{'ihold_A':'rated_current_A','itrip_A':'open_at_pct and open_s','fault_max_A':'breaking_A','r1_mohm':'resistance_mohm','trip_s':'open_s','trip_at_A':'open_at_pct'},
                'resettable_fuse':{'rated_current_A':'ihold_A','breaking_A':'fault_max_A','i2t_A2s':'no melting integral','open_s':'trip_s','open_at_pct':'trip_at_A','drop_mV':'resistance_mohm and r1_mohm'}}


def fuse_problems(record):
    """Names of the other kind of fuse, and the order of the limits."""
    kind,params = record['class'],record.get('params') or {}
    out = [f'params.{k}: a {kind} states {name}' for k,name in {**FUSE_FOREIGN[kind],'resistance_ohm':'resistance_mohm','dcr_mohm':'resistance_mohm'}.items() if k in params]
    hold,trip = (params.get(k,{}).get('typ',0) for k in ('ihold_A','itrip_A'))
    if trip and not hold<trip:
        out.append('params.itrip_A: above ihold_A')
    new,used = params.get('resistance_mohm',{}),params.get('r1_mohm',{})
    if used and not max(new.get('min',0),new.get('max',0))<=used.get('max',0):
        out.append('params.r1_mohm: a maximum, not below the resistance of a new part')
    if sorted(str(x) for x in ((record.get('package') or {}).get('pins') or {}).values())!=['1','2']:
        out.append('package.pins: 1 and 2')
    return out

# A thermistor that measures a temperature, and one that limits the inrush current by its cold resistance: both fall as they warm. B belongs to its two
# temperatures: b25_50_K is not b25_85_K, and b_tolerance_pct says in cond which one it holds for. Of an ntc nothing may warm it; an inrush limiter works
# hot, with r_hot_ohm at imax_A, and takes the charging energy of cload_max_uF at the mains voltage cload_at_V (r.m.s.).
REQUIRED['ntc'] = ['resistance_ohm','resistance_tolerance_pct','b25_50_K','b25_85_K','b_tolerance_pct','dissipation_mW_K','time_constant_s','pd_W','temperature_min_C',
                   'temperature_max_C','resistance_vs_temperature']
REQUIRED['inrush_limiter'] = ['resistance_ohm','resistance_tolerance_pct','imax_A','r_hot_ohm','cload_max_uF','cload_at_V','dissipation_mW_K','time_constant_s','temperature_min_C',
                              'temperature_max_C']
NTC_FOREIGN = {'ntc':{'imax_A':'an inrush limiter','r_hot_ohm':'an inrush limiter','cload_max_uF':'an inrush limiter','cload_at_V':'an inrush limiter','energy_J':'an inrush limiter'},
               'inrush_limiter':{'id_A':'imax_A','rated_current_A':'imax_A','ihold_A':'imax_A'}}


def ntc_problems(record):
    kind,params,curves = record['class'],record.get('params') or {},record.get('curves') or {}
    same = {'resistance_mohm':'resistance_ohm','resistance_kohm':'resistance_ohm','b_K':'b25_50_K or b25_85_K','tempco_ppm_C':'b25_50_K or b25_85_K'}
    out = [f'params.{k}: here {name}' for k,name in {**NTC_FOREIGN[kind],**same}.items() if k in params]
    cold = params.get('resistance_ohm',{}).get('typ')
    limits = params.get('resistance_tolerance_pct',{'min':0,'max':0})
    if not limits.get('min',1)<=0<=limits.get('max',-1):
        out.append('params.resistance_tolerance_pct: signed limits, min and max')
    if 'b_tolerance_pct' in params and params['b_tolerance_pct'].get('cond') not in [k for k in ('b25_50_K','b25_85_K') if k in params]:
        out.append('params.b_tolerance_pct: cond names the B value that it holds for')
    if cold and not params.get('r_hot_ohm',{}).get('typ',0)<cold:
        out.append('params.r_hot_ohm: below the cold resistance')
    if ('cload_max_uF' in params)!=('cload_at_V' in params):
        out.append('params.cload_max_uF and cload_at_V: one without the other says nothing')
    if 'temperature_min_C' in params and not params['temperature_min_C'].get('min',99)<25<params.get('temperature_max_C',{'max':99}).get('max',0):
        out.append('params.temperature_min_C and temperature_max_C: 25 C lies between them')
    if 'resistance_vs_temperature' in curves:
        points = curves['resistance_vs_temperature'].get('points') or []
        at25 = [r*1e3 for t,r in points if t==25]
        if not all(a[1]>b[1] for a,b in zip(points,points[1:])):
            out.append('curves.resistance_vs_temperature: falls as it warms')
        if at25 and cold and abs(at25[0]/cold-1)>1e-3:
            out.append('curves.resistance_vs_temperature: at 25 C it is resistance_ohm')
    if sorted(str(x) for x in ((record.get('package') or {}).get('pins') or {}).values())!=['1','2']:
        out.append('package.pins: 1 and 2')
    return out


# A supply-voltage supervisor or reset chip. threshold_V is the falling threshold over the ambient range that its cond names, up to threshold_to_C; a hotter range
# with wider limits is threshold_hot_V, limits printed at 25 C alone are threshold_25C_V. The output releases above the threshold and its hysteresis, after
# reset_timeout_ms (reset_timeout_hot_ms above reset_timeout_to_C). glitch_vs_overdrive: the shortest dip that resets, over the depth below the threshold; as single points glitch_us (a dip that gives no
# reset) and reset_pulse_us (a dip that resets), each with its depth. A longer dip than glitch_us may or may not reset. An adjustable part states threshold_V at its sense pin and equations.threshold_setting.
REQUIRED['supervisor'] = ['threshold_V','threshold_tolerance_pct','hysteresis_mV','reset_timeout_ms','valid_output_V','output_low_V','vin_V','vin_abs_max_V','supply_A',
                          'supply_max_A','trip_delay_us','ambient_max_C','tj_max_C','theta_ja_K_W','glitch_vs_overdrive']
SUPERVISOR_ALSO = {'MR': ['mr_low_V','mr_pulse_ns'],'WDI': ['watchdog_timeout_ms'],'CT': ['equations.timeout_setting'],'SENSE': ['sense_current_nA','sense_V']}     # by pin
SUPERVISOR_NOT = {'vth_V':'threshold_V','threshold_mV':'threshold_V','reset_threshold_V':'threshold_V','timeout_ms':'reset_timeout_ms','reset_timeout_us':'reset_timeout_ms',
                  'quiescent_uA':'supply_A','supply_uA':'supply_A','ground_current_uA':'supply_A','vcc_V':'vin_V','vdd_V':'vin_V','watchdog_timeout_s':'watchdog_timeout_ms',
                  'propagation_delay_ns':'trip_delay_us'}
STAGES = ('push-pull','open drain','open drain with pull-up','open emitter')             # open drain: also an open collector


def supervisor_problems(record):
    params = record.get('params') or {}
    pins = list(((record.get('package') or {}).get('pins') or {}).values())
    out = [f'params.{k}: here {name}' for k,name in SUPERVISOR_NOT.items() if k in params]
    rows = record.get('outputs')
    if not (isinstance(rows,list) and rows and all(isinstance(o,dict) and set(o)=={'pin','stage','active'} and o['stage'] in STAGES and o['active'] in ('low','high') and
                                                   o['pin'] in pins for o in rows)):
        out.append('outputs: a list of {pin, stage, active}, pin a name of package.pins, stage one of '+', '.join(STAGES)+', active low or high')
    normal,hot,room = (params.get(k) or {} for k in ('threshold_V','threshold_hot_V','threshold_25C_V'))
    if not normal and not room:
        out.append('params.threshold_V, or threshold_25C_V where the sheet prints no other')
    if hot and not ({'min','max'}<=set(normal) and {'min','max'}<=set(hot) and hot['min']<=normal['min'] and normal['max']<=hot['max']):
        out.append('params.threshold_hot_V: limits no tighter than those of threshold_V')
    if hot and 'threshold_to_C' not in params:
        out.append('params.threshold_to_C: the ambient where threshold_hot_V begins')
    if ('reset_timeout_hot_ms' in params)!=('reset_timeout_to_C' in params):
        out.append('params.reset_timeout_to_C: the ambient where reset_timeout_hot_ms begins, one never without the other')
    if normal.get('min',0)>room.get('min',9e9) or normal.get('max',9e9)<room.get('max',0):
        out.append('params.threshold_25C_V: limits no wider than those of threshold_V')
    for key in 'glitch','reset_pulse':
        if (key+'_us' in params)!=bool({key+'_at_mV',key+'_at_pct'} & set(params)):
            out.append(f'params.{key}_us needs its depth, {key}_at_mV or {key}_at_pct')
    c = (record.get('curves') or {}).get('glitch_vs_overdrive')
    if c and (c.get('x') not in ('overdrive_mV','overdrive_pct') or c.get('y')!='duration_us'):
        out.append('curves.glitch_vs_overdrive: duration_us over overdrive_mV or overdrive_pct')
    return out
# A protector of one lithium cell: opens a switch in the negative lead at too high and too low a cell voltage and at too large a current. With
# external MOSFETs (a gate pin, GATE_PINS) the currents are voltages across them between the ground and the sense pin, on a charge current
# negative as printed; with the switch inside they are amperes. A delay holds with its threshold; powerdown_uA is drawn after an overdischarge.
REQUIRED['battery_protector'] = ['supply_V','vbat_abs_max_V','overcharge_V','overcharge_release_V','overcharge_delay_ms','overdischarge_V',
                                 'overdischarge_release_V','overdischarge_delay_ms','discharge_overcurrent_delay_ms','short_circuit_delay_us',
                                 'charge_overcurrent_delay_ms','quiescent_uA','powerdown_uA','ambient_max_C']
GATE_PINS = {'OD','DO','DOUT'}
PROTECTOR_ALSO = {'external': ['discharge_overcurrent_V','short_circuit_V','charge_overcurrent_V'],
                  'internal': ['discharge_overcurrent_A','short_circuit_A','charge_overcurrent_A','rds_on_mohm','tj_max_C','theta_ja_K_W']}


def protector_switch(record):
    """'external' for a battery protector with a gate pin, else 'internal'."""
    return 'external' if GATE_PINS & set(record.get('package',{}).get('pins',{}).values()) else 'internal'


# A light-emitting diode, visible or infrared. `chips` names the colour of each chip with its anode and cathode pin; that is its polarity. vf_V holds
# at vf_at_mA. Chips of one colour are numbered, `red_1` and `red_2`. A pin that is the anode of one chip and the cathode of another, as in a two-pin
# bicolour part, names both: `A_RED/K_GREEN`. In a record of several chips a value without a colour holds for each chip alone, and `red_vf_V` for the red one. What is no rectifier's
# rating has another name: an LED carries if_max_mA, stands vr_max_V and has no vrrm_V, if_avg_A or ifsm_A. Light and colour are due in one of the forms of LED_FORMS.
REQUIRED['led'] = ['vf_V','vf_at_mA','if_max_mA','ifp_max_mA','vr_max_V','ir_uA','cj_pF','vf_tempco_mV_K','pd_W','tj_max_C','theta_ja_K_W','temperature_min_C','temperature_max_C',
                   'viewing_angle_deg','vf_vs_if','if_max_vs_temperature']
LED_FORMS = (('intensity_mcd','flux_lm','radiant_intensity_mW_sr','radiant_power_mW'),('wavelength_nm','wavelength_peak_nm','cct_K'))
COLOURS = ('red','orange','amber','yellow','yellow_green','green','cyan','blue','violet','ultraviolet','white','infrared')
LED_FOREIGN = {'vrrm_V':'vr_max_V','vrwm_V':'vr_max_V','if_avg_A':'if_max_mA','if_max_A':'if_max_mA','ifsm_A':'ifp_max_mA','theta_K_W':'theta_ja_K_W, theta_js_K_W or theta_jc_K_W',
               'tempco_mV_K':'vf_tempco_mV_K','input_vf_V':'vf_V','vz_V':'no such fact','zz_ohm':'the slope of vf_vs_if','io_avg_A':'if_max_mA','trr_ns':'no such fact'}


def led_key(key,colours):
    """(colour or None, name without the colour) of a param or curve name of an LED record."""
    colour = next((c for c in sorted(colours,key=len,reverse=True) if key.startswith(c+'_')),None)
    return colour,key[len(colour)+1:] if colour else key


def led_problems(record):
    chips,pins = record.get('chips'),(record.get('package') or {}).get('pins') or {}
    if not isinstance(chips,dict) or not chips or not all(re.sub(r'_[1-9]$','',c) in COLOURS and isinstance(v,list) and len(v)==2 and v[0]!=v[1] for c,v in chips.items()):
        return ['chips: {colour: [anode pin, cathode pin]}, chips of one colour numbered as in red_1, colour one of '+', '.join(COLOURS)]
    out = []
    for colour,(anode,cathode) in chips.items():
        if not all(any(name.startswith(start) for name in str(pins.get(pin)).split('/')) for pin,start in ((anode,'A'),(cathode,'K'))):
            out.append(f'chips.{colour}: [anode, cathode], pins whose names start with A and K')
    for part in ('params','curves'):
        for key,value in (record.get(part) or {}).items():
            colour,name = led_key(key,(*COLOURS,*chips))
            if colour and (colour not in chips or len(chips)<2):
                out.append(f'{part}.{key}: a colour in a name belongs to a record of several chips that has it')
            if name in LED_FOREIGN:
                out.append(f'{part}.{key}: an LED states {LED_FOREIGN[name]}')
            if name.startswith('vf_vs_if') and isinstance(value,dict):
                points = value.get('points') or []
                if (value.get('x'),value.get('y'))!=('if_A','vf_V') or not all(a[1]<=b[1] for a,b in zip(points,points[1:])):
                    out.append(f'{part}.{key}: vf_V over if_A, rising')
            if name=='vf_tempco_mV_K' and max(value.get(n,-1) for n in NUMBERS)>=0:
                out.append(f'{part}.{key}: the forward voltage of an LED falls as it warms')
    return out


def led_missing(record,have):
    """Required facts of an LED: given for the part, or for each of its chips."""
    chips = record.get('chips') or {}
    given = lambda k:k in have or bool(chips) and all(f'{c}_{k}' in have for c in chips)
    lit = lambda form:any(k in have for k in form) or bool(chips) and all(any(f'{c}_{k}' in have for k in form) for c in chips)      # each chip in a form of its own
    return [k for k in REQUIRED['led'] if not given(k)]+[form[0] for form in LED_FORMS if not lit(form)]


# A quartz crystal, and a ceramic resonator with its two load capacitors inside. esr_ohm is the largest motional resistance over the temperature range,
# shunt_capacitance_pF the C0 and motional_capacitance_fF the C1 of the equivalent circuit. load_capacitance_pF of a crystal is what the circuit has to offer
# between its two pins; of a resonator it is each built-in capacitor to ground. Tolerance (at 25 C) and stability (over temperature) are signed limits; a
# tuning fork has tempco_ppm_C2 about turnover_C instead of the stability: CRYSTAL_FORMS.
REQUIRED['crystal'] = ['frequency_Hz','load_capacitance_pF','esr_ohm','shunt_capacitance_pF','motional_capacitance_fF','drive_level_uW','frequency_tolerance_ppm',
                       'temperature_min_C','temperature_max_C']
CRYSTAL_FORMS = ('frequency_stability_ppm','tempco_ppm_C2')
REQUIRED['resonator'] = ['frequency_Hz','frequency_tolerance_pct','frequency_stability_pct','load_capacitance_pF','esr_ohm','shunt_capacitance_pF','temperature_min_C','temperature_max_C']
CRYSTAL_FOREIGN = {'frequency_kHz':'frequency_Hz','frequency_MHz':'frequency_Hz','clock_kHz':'frequency_Hz','esr_mohm':'esr_ohm','esr_kohm':'esr_ohm','capacitance_uF':'load_capacitance_pF',
                   'tolerance_pct':'the frequency tolerance','cj_pF':'shunt_capacitance_pF','tempco_ppm_C':'tempco_ppm_C2'}


def crystal_problems(record):
    kind,params = record['class'],record.get('params') or {}
    other = {'crystal':('frequency_tolerance_pct','frequency_stability_pct'),'resonator':('frequency_tolerance_ppm','frequency_stability_ppm')}[kind]
    out = [f'params.{k}: a {kind} states {name}' for k,name in CRYSTAL_FOREIGN.items() if k in params]
    out += [f"params.{k}: a {kind} states it in {'ppm' if kind=='crystal' else 'percent'}" for k in other if k in params]
    for k,p in params.items():
        if k.startswith(('frequency_tolerance','frequency_stability')) and not p.get('min',1)<=0<=p.get('max',-1):
            out.append(f'params.{k}: signed limits, min and max')
    if any(params.get('tempco_ppm_C2',{}).get(n,-1)>=0 for n in ('min','typ','max')):
        out.append('params.tempco_ppm_C2: negative, a tuning fork is fastest at turnover_C')
    if ('tempco_ppm_C2' in params)!=('turnover_C' in params):
        out.append('params.tempco_ppm_C2 and turnover_C: one without the other says nothing')
    if 'esr_ohm' in params and 'max' not in params['esr_ohm']:
        out.append('params.esr_ohm: a maximum')
    pins = sorted(str(x) for x in ((record.get('package') or {}).get('pins') or {}).values())
    if [p for p in pins if p.startswith('XTAL')]!=['XTAL1','XTAL2'] or set(pins)-{'XTAL1','XTAL2','GND','NC'} or kind=='resonator' and 'GND' not in pins:
        out.append('package.pins: XTAL1, XTAL2, and GND or NC for the others')
    return out


# A photodiode, reverse biased, and a phototransistor. photocurrent_uA holds at the irradiance photocurrent_at_mW_cm2 of the wavelength photocurrent_at_nm;
# photocurrent_visible_uA at the illuminance photocurrent_visible_at_lx of the lamp its condition names, mostly illuminant A, whose infrared share a silicon part
# sees too. One of the two is due: PHOTO_FORMS. half_angle_deg is counted from the axis, unlike viewing_angle_deg of an LED. cj_pF is the capacitance without bias.
REQUIRED['photodiode'] = ['dark_current_nA','vr_max_V','cj_pF','wavelength_peak_nm','half_angle_deg','rise_time_ns','pd_W','tj_max_C','theta_ja_K_W','temperature_min_C','temperature_max_C',
                          'cj_vs_vr','dark_current_vs_temperature','sensitivity_vs_wavelength']
REQUIRED['phototransistor'] = ['dark_current_nA','vceo_V','veco_V','collector_max_mA','vce_sat_V','cce_pF','wavelength_peak_nm','half_angle_deg','rise_time_us','pd_W','tj_max_C','theta_ja_K_W',
                               'temperature_min_C','temperature_max_C','dark_current_vs_temperature','sensitivity_vs_wavelength']
PHOTO_FORMS = {'photocurrent_uA':('photocurrent_at_mW_cm2','photocurrent_at_nm'),'photocurrent_visible_uA':('photocurrent_visible_at_lx',)}
PHOTO_PINS = {'photodiode':('A','K'),'phototransistor':('COLLECTOR','EMITTER')}
PHOTO_FOREIGN = {'vrrm_V':'vr_max_V','vrwm_V':'vr_max_V','ir_uA':'dark_current_nA','if_avg_A':'no such fact','ifsm_A':'no such fact','vz_V':'no such fact','viewing_angle_deg':'half_angle_deg',
                 'vceo_max_V':'vceo_V','ic_max_A':'collector_max_mA','hfe_ratio':'no such fact','ctr_pct':'no such fact'}


def photo_problems(record):
    kind,params = record['class'],record.get('params') or {}
    out = [f'params.{k}: a {kind} states {name}' for k,name in PHOTO_FOREIGN.items() if k in params]
    for form,at in PHOTO_FORMS.items():
        if form in params or any(k in params for k in at):
            out += [f'params.{k}: missing beside the other facts of {form}' for k in (form,*at) if k not in params and k not in gap_keys(record)]
    pins = {str(x) for x in ((record.get('package') or {}).get('pins') or {}).values()}
    if not set(PHOTO_PINS[kind])<=pins or pins-{*PHOTO_PINS[kind],'NC'}:
        out.append('package.pins: '+', '.join(PHOTO_PINS[kind])+', and NC for the others')
    return out


def filename(mpn):
    return mpn.replace('/','_')+'.json'


# Makers rate an inductor at 20, 30 or 50 % inductance drop and 20, 30 or 40 K rise: a record with the current also holds its criterion
CRITERIA = {'isat_A':'isat_drop_pct','isat_rated_A':'isat_rated_drop_pct','irms_A':'irms_rise_K','irms_rated_A':'irms_rated_rise_K'}
THOUSANDS = re.compile(r'_\d{4,}kHz')    # one frequency has one spelling in keys: kHz below 1 MHz, MHz from there


def unit_ok(name):
    """A quantity name ends in a unit token: 'dcr_mohm', 'theta_ja_K_W', 'inductance_uH'."""
    parts = name.split('_')
    return any('_'.join(parts[i:]) in UNITS for i in range(1,len(parts)))


def number(x):
    return type(x) in (int,float) and isfinite(x)


def signless(values):
    """No negative values beyond the 1 % read-off noise of a digitized zero."""
    return not values or min(values)>=-.01*max(map(abs,values))


POSITIVE = re.compile(r'_(m|k|M)?ohm$|_[pnum]?F$|^(rds_on|ctr)(_.*)?_ratio$')
UNDRAWN = 'stable_current_vs_load_'   # the curves whose reader (reference.stable) knows `undrawn`; the others read `points` straight on
SIGNED = re.compile(r'(^|_)(reactance|change)_')


def not_positive(key,curve):
    """(axis name, value) of the first point of a curve whose y no real part has: a resistance, impedance or capacitance, or a ratio
    of on-resistance or current transfer, of zero or below. A simulation that settles at a false point leaves such values. A
    reactance or a change has a sign, and the smallest ESR a regulator is stable with may be zero."""
    name = curve.get('y')
    if not isinstance(name,str) or not POSITIVE.search(name) or SIGNED.search(name) or SIGNED.search(key+'_'):
        return None
    for q in curve.get('points') or []:
        if isinstance(q,list) and len(q)==2 and number(q[1]) and (q[1]<0 or q[1]==0 and not key.startswith('esr_min')):
            return name,q[1]


# What the match of a board record may be: a model writes it from a datasheet (tools/research/physics/build_part_table.py), so it
# must name one part family, never every part, and match in bounded time. Every committed entry meets this
# (test_excite_part_table.py); the limits leave room above the widest of them (27 characters,
# 2 choice points, 6 letters or digits).
MATCH_MAX, MATCH_CHOICES, MATCH_LITERALS = 48, 4, 5
_OPTIONAL = re.compile(r"\((?:[^()]|\([^()]*\))*\)\??|\[[^\]]*\]\??|\\.\??|.\?")   # groups, classes, escapes, X?


def match_problem(pattern):
    """Why a match pattern is refused, else None. Allowed: a leading (?i); at most MATCH_MAX characters; no
    * + {} repetition and no inline flag, so no backtracking blow-up; at most MATCH_CHOICES choice points (? and |),
    so at most 2**MATCH_CHOICES paths from each start; and at least MATCH_LITERALS letters or digits that every
    match contains (outside groups, classes and optional items, no | between them), so '.?' or 'TPS' names no part.
    A whole name of two letters and two digits that no digit may follow, LM35(?![0-9]), names a part too."""
    p = re.sub(r"^\(\?i\)", "", pattern or "")
    bare = re.sub(r"\\.", "", p)
    if len(pattern or "") > MATCH_MAX:
        return f"longer than {MATCH_MAX} characters"
    if re.search(r"[*+{]|\(\?[A-Za-z#]", bare):
        return "repetition (* + {}) or an inline flag"
    if len(re.findall(r"(?<!\()[?|]", bare)) > MATCH_CHOICES:
        return f"more than {MATCH_CHOICES} choice points (? or |)"
    try:
        re.compile(p)
    except re.error as e:
        return f"not a regex ({e})"
    rest = _OPTIONAL.sub("", p)
    if re.search(r"[()\[\]|?\\]", rest):
        return "an alternative (|) or structure outside a group"
    if len(re.findall(r"[A-Za-z0-9]", rest)) < MATCH_LITERALS and not re.fullmatch(r"[A-Za-z]{2}[0-9]{2}\(\?!\[0-9\]\)", p):
        return f"fewer than {MATCH_LITERALS} letters or digits every match must contain"
    return None


GATE_DRIVE = re.compile(r'VGS\s*=?\s*\d|states no VGS|VGS not printed',re.I)
# A required fact and the keys that hold the same thing in another form: a gap has to name what the record does hold.
RELATED = {'theta_jc_K_W':('theta_jl_','theta_jf_','theta_js_','theta_jsp_'),'storage_time_ns':('t_off_ns',),'fall_time_ns':('t_off_ns',),
           'vbe_on_V':('vbe_on_',),'cob_pF':('cob_',),'cib_pF':('cib_',),'qoss_nC':('qoss_',),'qrr_nC':('qrr_',)}


def condition_problem(key,cond):
    """What no data sheet means in the test condition of a value, or None: the traces of a symbol font whose micro and omega got lost."""
    amps = re.search(r'\bI_?DS? ?=? ?([\d.]+) A\b',cond)
    if re.match(r'vgs_th|bvdss',key) and amps and float(amps[1])>=1:
        return f'{amps[0]}: a threshold or breakdown voltage is measured at microamperes or milliamperes'
    if re.search(r'\bA/ s\b|\bA/s\b(?!.*as printed)',cond):
        return 'a current slope in A/s: A/us, or say "as printed"'
    if re.search(r'\bR_?G(?:EN)?\b ?=? ?\d[\d.]*(?: ?W\b|\s*(?:[,;)]|$))',cond):
        return 'a gate resistance without its ohm'
    if re.match(r'idm',key) and re.search(r'(?<![\d.])[1-9][\d.]* s\b',cond):
        return 'a pulsed current of seconds: us or ms'
    return None


def gap_problem(gap,held):
    """Why a gap says less than the record knows, or None: it must name a related key the record holds."""
    near = [k for k in held if k.startswith(RELATED.get(gap.get('key'),())) and k!=gap['key'] and 'model' not in k]
    if near and not any(k in str(gap.get('reason')) for k in near):
        return f"gap {gap['key']}: the record holds {near[0]}; name it in the reason"
    return None


def winding_groups(record):
    """{name: rows}: every winding, and the halves of a tapped one (primary_a, primary_b) also together under the name they share."""
    out = {}
    for row in record['windings']['rows']:
        out.setdefault(row[0],[]).append(row)
        if re.search(r'_[a-d]$',row[0]):
            out.setdefault(row[0][:-2],[]).append(row)
    return out


def winding_problems(record):
    """What is wrong with the windings of a part, or would let a reader take it for a part with one."""
    kind,params = record.get('class'),record.get('params') or {}
    w,pins = record.get('windings'),(record.get('package') or {}).get('pins') or {}
    if not isinstance(w,dict) or not set(w)<={'rows','measured','parallel','dots','src','loc','note'} or not isinstance(w.get('rows'),list) or len(w['rows'])<2:
        return ['windings: {rows, measured, dots, src, loc}, at least two rows']
    rows = w['rows']
    if not all(isinstance(r,list) and len(r)==4 and isinstance(r[0],str) and re.fullmatch(r'[a-z][a-z0-9_]*',r[0]) and r[1] in pins and r[2] in pins and r[1]!=r[2]
               and number(r[3]) and r[3]>0 for r in rows) or len({r[0] for r in rows})<len(rows):
        return ['windings.rows: [name, start pin, finish pin, relative turns], names once each and pins of package.pins']
    out,names,groups = [],{r[0] for r in rows},winding_groups(record)
    if not isinstance(w.get('measured'),list) or not w['measured'] or not set(w['measured'])<=names:
        out.append('windings.measured: the windings, in series, across which the inductance was measured')
    beside,turns = w.get('parallel',[]),{r[0]:r[3] for r in rows}
    if not isinstance(beside,list) or not all(isinstance(g,list) and len(g)>1 and set(g)<=names and len({turns[n] for n in g})==1 for g in beside) or len({n for g in beside for n in g})<sum(map(len,beside)):
        out.append('windings.parallel: groups of two or more windings of equal turns, each winding in one group at most')
    if w.get('dots') not in DOTS or w.get('dots')=='by function' and kind!='common_mode_choke':
        out.append('windings.dots: one of '+', '.join(DOTS)+' (by function: chokes only)')
    if w.get('dots')=='not printed' and 'windings.dots' not in gap_keys(record):
        out.append('windings.dots: starts that the sheet does not mark need a gap windings.dots')
    if len({frozenset(r[1:3]) for r in rows})<len(rows):
        out.append('windings.rows: two windings between the same pins')
    for k,p in params.items():
        if k.startswith(WOUND_REFUSED[kind]):
            out.append(f'params.{k}: not a key of a {kind}, a reader would take the part for one with a single winding')
        if re.match(r'(isat|irms)_.*A$',k) and isinstance(p,dict) and p.get('type') not in CARRIED:
            out.append(f'params.{k}: type says which windings carry the current: '+', '.join(CARRIED))
        m = re.fullmatch(r'dcr_(\w+)_mohm',k)
        if m and kind=='transformer' and m[1] not in groups:
            out.append(f'params.{k}: no winding of that name')
        if k in ('inductance_uH','dcr_mohm') and 'each winding' not in str(p.get('cond') if isinstance(p,dict) else ''):
            out.append(f'params.{k}: cond says `each winding`')
        if k=='isolation_kV' and not re.search(r'V(rms|dc)\b',str(p.get('cond') if isinstance(p,dict) else '')):
            out.append('params.isolation_kV: cond says Vrms or Vdc')
    whole,leak = ([v for n in NUMBERS if number(v := (params.get(k) or {}).get(n))] for k in (WOUND_MAIN[kind],'leakage_inductance_uH'))
    if whole and leak and max(leak)>=min(whole):
        out.append(f'params.leakage_inductance_uH: below {WOUND_MAIN[kind]}, of which it is a part')
    if 'coupling_ratio' in params and any(params['coupling_ratio'].get(n,0)>1 for n in NUMBERS):
        out.append('params.coupling_ratio: at most 1')
    return out


def check(record,path=None):
    """Return a list of schema problems. Missing facts belong in record['gaps']."""
    bad = []
    def need(ok,why):
        if not ok:
            bad.append(why)
    need(isinstance(record,dict),'record is not an object')
    if bad:
        return bad
    need(record.get('schema')==SCHEMA,'schema must be '+SCHEMA)
    need(isinstance(record.get('mpn'),str) and record['mpn'].strip()==record['mpn']!='','mpn')
    need(isinstance(record.get('manufacturer'),str) and record['manufacturer'],'manufacturer')
    kind,board = record.get('class'),record.get('status')=='board record'
    need(record.get('status') in STATUS,'status must be one of '+', '.join(STATUS))
    need(kind in (BOARD_CLASSES if board else CLASSES),'class must be one of '+', '.join(BOARD_CLASSES if board else CLASSES))
    need(('match' in record)==board and ('library' not in record or board),'match (required) and library belong to board records')
    if board:
        why = match_problem(record.get('match'))
        need(why is None,f'match: {why}')
    if kind=='mosfet':
        need(board and 'polarity' not in record or record.get('polarity') in POLARITIES,'polarity: "N" or "P" (channel type)')
        for k,p in (record.get('params') or {}).items():
            need(not k.startswith(MAGNITUDES) or not isinstance(p,dict) or
                 all(not number(p.get(n)) or p[n]>=0 for n in NUMBERS),
                 f'params.{k}: MOSFET values are magnitudes; polarity carries the sign')
        for k,c in (record.get('curves') or {}).items():
            need(not k.startswith('rds_on_vs_temperature') or not isinstance(c,dict) or GATE_DRIVE.search(str(c.get('cond'))),
                 f'curves.{k}: cond must state VGS (and ID), or that the figure states no VGS')
            if isinstance(c,dict) and isinstance(c.get('points'),list):
                for axis,name in enumerate((c.get('x'),c.get('y'))):
                    need(name not in ('vds_V','vgs_V','id_A','vsd_V','coss_pF','ciss_pF','crss_pF','gate_charge_nC')
                         or signless([q[axis] for q in c['points'] if isinstance(q,list) and len(q)==2 and number(q[axis])]),
                         f'curves.{k}: {name} is a magnitude')
    elif kind=='bjt':
        need(record.get('polarity') in POLARITIES,'polarity: "N" (NPN) or "P" (PNP)')
        for k,p in (record.get('params') or {}).items():
            need(k.startswith('tj_') or not isinstance(p,dict) or all(not number(p.get(n)) or p[n]>=0 for n in NUMBERS),
                 f'params.{k}: transistor values are magnitudes; polarity carries the sign')
        for k,c in (record.get('curves') or {}).items():
            if isinstance(c,dict) and isinstance(c.get('points'),list):
                need(signless([v for q in c['points'] if isinstance(q,list) for v in q if number(v)]),f'curves.{k}: transistor values are magnitudes')
    elif kind=='regulator':
        need(record.get('polarity','N')=='N','polarity: "N" for a regulator below ground, absent for the others')
        if 'polarity' in record:
            for k,p in (record.get('params') or {}).items():
                need(k.startswith('tj_') or not isinstance(p,dict) or all(not number(p.get(n)) or p[n]>=0 for n in NUMBERS),
                     f'params.{k}: the values of a negative regulator are magnitudes; polarity carries the sign')
    elif kind=='jfet':
        need(record.get('polarity') in POLARITIES,'polarity: "N" or "P" (channel type)')
        bad += jfet_problems(record)
    else:
        need('polarity' not in record,'polarity belongs to the mosfet, jfet, bjt and regulator classes')
    if kind=='regulator':
        rated = [v for v in ((record.get('params') or {}).get('iout_max_A') or {}).values() if number(v)]
        for k,c in (record.get('curves') or {}).items():
            if rated and isinstance(c,dict) and c.get('x')=='iout_A' and isinstance(c.get('points'),list):
                x = [q[0] for q in c['points'] if isinstance(q,list) and q and number(q[0])]
                need(not x or max(x)<=5*max(rated),f'curves.{k}: iout_A reaches {max(x or [0]):g} A on a {max(rated):g} A part; milliamperes?')
    if kind=='protection':
        top = record.get('topology')
        pins = (record.get('package') or {}).get('pins') or {}
        good = isinstance(top,dict) and set(top)<={'elements','lines','reference','supply'}
        need(good,'topology: {elements, lines, reference, supply}')
        if good:
            rows = top.get('elements')
            need(isinstance(rows,list) and rows and all(isinstance(e,list) and len(e)==3 and e[0] in ELEMENTS and
                 e[1] in pins and e[2] in pins and e[1]!=e[2] for e in rows),
                 'topology.elements rows [kind, pin, pin], kind one of '+', '.join(ELEMENTS))
            need(isinstance(top.get('lines'),list) and top['lines'] and all(x in pins for x in top['lines']),'topology.lines: pins')
            need(top.get('reference') in pins and top.get('supply',top.get('reference')) in pins,'topology.reference and supply: pins')
            if isinstance(rows,list) and any(e[0]=='steering' for e in rows if isinstance(e,list) and e):
                need('supply' in top,'topology.supply: the pin the steering diodes conduct to')
    else:
        need('topology' not in record,'topology belongs to the protection class')
    if 'technology' in record:
        need(kind=='capacitor' and record['technology'] in TECHNOLOGIES,'technology: of a capacitor that is not ceramic, one of '+', '.join(TECHNOLOGIES))
        said = ' '.join(map(str,((record.get('package') or {}).get('pins') or {}).values()))
        need(TECHNOLOGIES.get(record['technology']) is FILM or 'anode' in said and 'cathode' in said,'package.pins must name the anode and the cathode')
    if kind in WOUND and not board:
        bad += winding_problems(record)
    else:
        need('windings' not in record,'windings belongs to the classes '+', '.join(WOUND))
        if kind in ('inductor','ferrite_bead'):
            for k in record.get('params') or {}:
                need(not k.startswith(WOUND_ONLY),f'params.{k}: a part with several windings is of the class '+', '.join(WOUND))
    if kind=='bridge' and not board:
        bad += bridge_problems(record)
    if kind=='sense_resistor' and not board:
        bad += sense_resistor_problems(record)
    if kind in FUSE_FOREIGN and not board:
        bad += fuse_problems(record)
    if kind in NTC_FOREIGN and not board:
        bad += ntc_problems(record)
    need('outputs' not in record or kind=='supervisor','outputs belongs to the supervisor class')
    if kind=='supervisor' and not board:
        bad += supervisor_problems(record)
    if kind=='igbt' and not board:
        bad += igbt_problems(record)
    need(kind!='diode' or 'io_avg_A' not in (record.get('params') or {}),'params.io_avg_A is the output of a bridge: a diode states if_avg_A')
    if kind=='led' and not board:
        bad += led_problems(record)
    if kind in ('crystal','resonator') and not board:
        bad += crystal_problems(record)
    if kind in PHOTO_PINS and not board:
        bad += photo_problems(record)
    need('chips' not in record or kind=='led' and not board,'chips belongs to the full records of LEDs')
    if path is not None and board:
        need(Path(path).parent.name=='board','file must be under board')
    elif path is not None and isinstance(record.get('mpn'),str):
        need(Path(path).name==filename(record['mpn']),'file name must be '+filename(record['mpn']))
        need(Path(path).parent.name==kind,'file must be under records/'+str(kind))
    sources = record.get('sources')
    need(isinstance(sources,list) and sources,'at least one source')
    ids = set()
    for s in sources if isinstance(sources,list) else []:
        need(not isinstance(s,dict) or s.get('sha256') not in marked_models(),
             f"source {s.get('id') if isinstance(s,dict) else s}: a model file with a proprietary licence notice; link it in models, take no value from it")
        sid = s.get('id') if isinstance(s,dict) else None
        need(isinstance(sid,str) and sid and sid not in ids,'source id missing or repeated')
        ids.add(sid)
        need(isinstance(s,dict) and str(s.get('url','')).startswith('https://'),f'source {sid}: https url')
        need(isinstance(s,dict) and s.get('kind') in SOURCE_KINDS,f'source {sid}: kind')
        need(isinstance(s,dict) and isinstance(s.get('revision'),str) and s['revision'],
             f'source {sid}: revision (document revision, version or page date)')
        need(isinstance(s,dict) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(s.get('retrieved',''))),
             f'source {sid}: retrieved YYYY-MM-DD')
        h = s.get('sha256') if isinstance(s,dict) else None
        need(h is None or (isinstance(h,str) and re.fullmatch(r'[0-9a-f]{64}',h)),f'source {sid}: sha256')
    def cited(where,x):
        need(x.get('src') in ids,f'{where}: src must name a source id')
        need(isinstance(x.get('loc'),str) and x['loc'],f'{where}: loc (table, figure, page or equation)')
    params = record.get('params',{})
    need(isinstance(params,dict),'params must be an object')
    if kind in ('inductor',*WOUND) and isinstance(params,dict):
        for k in params:
            need(not re.fullmatch(r'(\w*_)?inductance(_\w+)?_[nm]H',k),f'params.{k}: inductances are in uH')
    if kind in WOUND and isinstance(record.get('windings'),dict):
        cited('windings',record['windings'])
    if kind in ('inductor',*WOUND) and not board and isinstance(params,dict):
        for k,name in CRITERIA.items():
            p = params.get(name)
            need(k not in params or isinstance(p,dict) and number(p.get('typ')) and p['typ']>0,f'params.{name}: typ, the criterion {k} is rated at')
    for k,p in (params.items() if isinstance(params,dict) else []):
        w = 'params.'+k
        need(unit_ok(k),f'{w}: name must end in a unit token')
        need(not THOUSANDS.search(k),f'{w}: write a frequency of 1 MHz or more in MHz (_1MHz)')
        need(isinstance(p,dict),f'{w}: object')
        if not isinstance(p,dict):
            continue
        need(set(p)<=NUMBERS|STRINGS,f'{w}: unknown fields {sorted(set(p)-NUMBERS-STRINGS)}')
        vals = [p[n] for n in ('min','typ','max') if n in p]
        need(vals and all(number(v) for v in vals),f'{w}: needs finite min, typ or max')
        if vals and all(number(v) for v in vals):
            need(all(a<=b for a,b in zip(vals,vals[1:])),f'{w}: min <= typ <= max')
        need(isinstance(p.get('cond'),str),f'{w}: cond (conditions; "" if none stated)')
        why = condition_problem(k,str(p.get('cond')))
        need(why is None,f'{w}: {why}')
        need(all(isinstance(p.get(s,''),str) for s in STRINGS),f'{w}: text fields')
        need(p.get('method','table') in METHODS,f'{w}: method')
        need(not SHARED&set(p) or kind in ('capacitor','diode','zener','inductor','ferrite_bead') and all(p.get(s,'-') not in ('',record.get('mpn')) for s in SHARED),f'{w}: same_as and shared_as name another part')
        cited(w,p)
    curves = record.get('curves',{})
    need(isinstance(curves,dict),'curves must be an object')
    for k,c in (curves.items() if isinstance(curves,dict) else []):
        w = 'curves.'+k
        wrong = isinstance(c,dict) and not_positive(k,c)
        need(not wrong,f'{w}: {wrong and wrong[0]} {wrong and wrong[1]} is not possible, the value is always above zero')
        need(not THOUSANDS.search(k),f'{w}: write a frequency of 1 MHz or more in MHz (_1MHz)')
        need(isinstance(c,dict),f'{w}: object')
        if not isinstance(c,dict):
            continue
        need(isinstance(c.get('x'),str) and unit_ok(c['x']) and isinstance(c.get('y'),str) and unit_ok(c['y']),
             f'{w}: x and y name quantity_unit')
        pts = c.get('points')
        sound = isinstance(pts,list) and len(pts)>=2 and all(isinstance(q,list) and len(q)==2 and number(q[0]) and number(q[1]) for q in pts)
        need(sound,f'{w}: at least two finite [x, y] points')
        if isinstance(pts,list) and all(isinstance(q,list) and len(q)==2 for q in pts):
            xs = [q[0] for q in pts]
            need(all(number(a) and number(b) and a<b for a,b in zip(xs,xs[1:])),f'{w}: x strictly increasing')
        need(c.get('method') in METHODS,f'{w}: method one of '+', '.join(sorted(METHODS)))
        need(isinstance(c.get('cond'),str),f'{w}: cond')
        if c.get('method')=='digitized':
            need(isinstance(c.get('uncertainty'),str) and c['uncertainty'],f'{w}: digitized curves state uncertainty')
        t = c.get('table_check')                        # a model's curve against the sheet's table, written by tools/parts/modelcheck.py
        need(t is None or c.get('method')=='model' and isinstance(t,dict) and set(t)=={'result','rows'} and t['result'] in ('agrees','contradicts') and
             isinstance(t['rows'],list) and t['rows'] and all(isinstance(r,str) and r in params for r in t['rows']),
             f'{w}: table_check {{result: agrees or contradicts, rows: the params compared}}, of a model curve only')
        if 'undrawn' in c:
            ok = isinstance(c['undrawn'],list) and c['undrawn'] and all(isinstance(u,list) and len(u)==2 and number(u[0]) and number(u[1]) and u[0]<u[1] for u in c['undrawn'])
            need(k.startswith(UNDRAWN),f'{w}: undrawn is only for {UNDRAWN}*, the curves whose reader knows it')
            need(ok and (not sound or all(any([a[0],b[0]]==u for a,b in zip(pts,pts[1:])) for u in c['undrawn'])),f'{w}: undrawn lists [x, x] of two neighbouring points')
            need(isinstance(c.get('note'),str) and c['note'],f'{w}: note says what the figure does in the undrawn part')
        cited(w,c)
        need('same_as' not in c or isinstance(c['same_as'],str) and c['same_as'] not in ('',record.get('mpn')),f'{w}: same_as names the other part whose curve this is')
        need(kind!='capacitor' or not k.startswith('capacitance_vs_dc_bias') or c.get('y')=='capacitance_uF',f'{w}: y must be capacitance_uF')
    lm = record.get('loss_model')
    if lm is not None:
        need(isinstance(lm,dict) and isinstance(lm.get('expr'),str) and isinstance(lm.get('coefficients'),dict)
             and lm['coefficients'] and all(number(v) for v in lm['coefficients'].values()),
             'loss_model: expr and finite coefficients')
        if isinstance(lm,dict):
            need(isinstance(lm.get('valid'),str) and lm['valid'],'loss_model: valid range')
            need(lm.get('method') in METHODS,'loss_model: method')
            cited('loss_model',lm)
    eqs = record.get('equations',{})
    need(isinstance(eqs,dict),'equations must be an object')
    for k,e in (eqs.items() if isinstance(eqs,dict) else []):
        w = 'equations.'+k
        need(isinstance(e,dict) and isinstance(e.get('expr'),str) and e['expr'],f'{w}: expr')
        if isinstance(e,dict):
            need(isinstance(e.get('check'),str) and e['check'],f'{w}: check (one worked example, with result)')
            if k=='clock_setting' and record.get('class')=='controller':
                need(e.get('set_by') in CLOCK_SETTERS,f'{w}: set_by, one of {", ".join(CLOCK_SETTERS)}')
                need(e.get('set_by') in ('fixed','none') or 'clock_range_kHz' in record.get('params',{}) or 'clock_range_kHz' in gap_keys(record),
                     f"{w}: a clock set by a {e.get('set_by')} needs clock_range_kHz, or a gap for it")
            cited(w,e)
    pkg = record.get('package')
    need(board and pkg is None or isinstance(pkg,dict) and isinstance(pkg.get('name'),str) and pkg['name'],'package.name')
    if isinstance(pkg,dict):
        if 'body_mm' in pkg:
            need(isinstance(pkg['body_mm'],list) and len(pkg['body_mm'])==3 and
                 all(number(x) and x>0 for x in pkg['body_mm']) and pkg['body_mm'][0]>=pkg['body_mm'][1],'package.body_mm [L, W, H], L the longer side')
        if 'lands_mm' in pkg:
            need(isinstance(pkg['lands_mm'],list) and pkg['lands_mm'] and
                 all(isinstance(r,list) and len(r)==5 and isinstance(r[0],(int,str)) and
                     all(number(x) for x in r[1:]) and r[3]>0 and r[4]>0 for r in pkg['lands_mm']),
                 'package.lands_mm rows [pin, x, y, w, h]')
            unnamed = [i for i in {str(r[0]) for r in pkg['lands_mm'] if isinstance(r,list) and r} if not _named(i,pkg.get('pins'))]
            need(not unnamed,f"package.pins: no net for land {', '.join(sorted(unnamed))}")
            need(pkg.get('src') in ids and isinstance(pkg.get('loc'),str),'package: src and loc for lands')
            for a,b in ([] if bad else overlapping_lands(pkg)):
                need(False,f'package.lands_mm: lands {a} and {b} overlap and have different nets')
        if 'lands_are' in pkg or 'mask_margin_mm' in pkg:
            are,margin = pkg.get('lands_are'),pkg.get('mask_margin_mm')
            kinds = set(are.values()) if isinstance(are,dict) else {are}
            need(kinds and all(k in ('copper','mask_opening') for k in kinds),'package.lands_are: copper or mask_opening, or {land: one of them}')
            need('lands_mm' in pkg and (not isinstance(are,dict) or set(are)=={str(r[0]) for r in pkg['lands_mm']}),'package.lands_are: every land of lands_mm and no other')
            need(margin is None or number(margin) and margin>0 and 'mask_opening' in kinds,
                 'package.mask_margin_mm: a positive number, for lands that are mask openings')
        if 'pins' in pkg:
            need(isinstance(pkg['pins'],dict) and all(isinstance(v,str) for v in pkg['pins'].values()),
                 'package.pins {pin: function}')
    for m in record.get('models',[]):
        need(isinstance(m,dict) and m.get('kind') in MODEL_KINDS and str(m.get('url','')).startswith('https://'),
             'models: kind and https url')
        if isinstance(m,dict):
            need(isinstance(m.get('note'),str),'models: note (format, licence, what was extracted)')
    stock = record.get('stock',[])
    need(isinstance(stock,list),'stock must be a list')
    for s in stock if isinstance(stock,list) else []:
        w = 'stock '+str(s.get('part') if isinstance(s,dict) else s)
        need(isinstance(s,dict) and set(s)<={'distributor','part','library','url','retrieved','count','note'},
             f'{w}: fields distributor, part, library, url, retrieved, count, note')
        if not isinstance(s,dict):
            continue
        need(s.get('distributor') in DISTRIBUTORS,f'{w}: distributor one of '+', '.join(sorted(DISTRIBUTORS)))
        need(isinstance(s.get('part'),str) and s['part'],f'{w}: distributor part number')
        need(s.get('library') in STOCK_LIBRARIES,f'{w}: library one of '+', '.join(sorted(STOCK_LIBRARIES)))
        need(str(s.get('url','')).startswith('https://'),f'{w}: https url')
        need(re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(s.get('retrieved',''))),f'{w}: retrieved YYYY-MM-DD')
        need('count' not in s or (type(s['count']) is int and s['count']>=0),f'{w}: count is a stock quantity')
        need(isinstance(s.get('note',''),str),f'{w}: note is text')
    gaps = record.get('gaps',[])
    need(isinstance(gaps,list) and all(isinstance(g,dict) and isinstance(g.get('key'),str) and
         isinstance(g.get('reason'),str) and g['reason'] for g in gaps),'gaps: [{key, reason}]')
    held = {**(params if isinstance(params,dict) else {}),**(curves if isinstance(curves,dict) else {})}
    for g in gaps if isinstance(gaps,list) else []:
        why = gap_problem(g,held) if isinstance(g,dict) and isinstance(g.get('key'),str) else None
        need(why is None,why)
    doubts = record.get('ambiguities',[])
    need(isinstance(doubts,list) and doubts!=[] or 'ambiguities' not in record,'ambiguities: a list, absent when empty')
    for a in doubts if isinstance(doubts,list) else []:
        ok = isinstance(a,dict) and set(a)=={'kind','keys','says','used'}
        need(ok,'ambiguities: {kind, keys, says, used}')
        if ok:
            need(a['kind'] in AMBIGUITIES,'ambiguities: kind one of '+', '.join(AMBIGUITIES))
            need(all(isinstance(a[k],str) and a[k] for k in ('says','used')),'ambiguities: says (what each source gives) and used (what this record holds)')
            need(isinstance(a['keys'],list) and all(k in (params if isinstance(params,dict) else {}) or k in (curves if isinstance(curves,dict) else {})
                 or str(k).startswith('equations.') and k[10:] in eqs for k in a['keys']),f"ambiguities: keys {a['keys']} name params, curves or equations")
    said = {(k,m) for a in doubts if isinstance(a,dict) and a.get('kind')=='model' for k in a.get('keys',[]) for m in a['keys']}
    for k,m in ([] if bad else model_pairs(record)):
        need((k,m) in said or not differs(params[k],params[m]),f'params.{m} lies outside params.{k}: say so in ambiguities (library.annotate writes the entry)')
    need('function' not in record or kind in ('ic','driver') and record['function'] in FUNCTIONS,'function: one of '+', '.join(FUNCTIONS)+', of an ic or a driver only')
    need('control' not in record or kind=='gate_driver' and record['control'] in CONTROLS,'control: one of '+', '.join(CONTROLS)+', of a gate_driver without a logic input only')
    need(set(record)<=TOP,'unknown top-level fields '+str(sorted(set(record)-TOP)))
    return bad


def overlapping_lands(pkg):
    """[(land, land)]: pairs of lands of different nets that overlap by more than 5 um each way, such as an exposed pad turned by 90
    degrees that runs into the leads. A remark in brackets is no part of a net: `D (exposed drain pad)` is the net D."""
    pins = {str(k):v for k,v in pkg.get('pins',{}).items()}
    net = lambda pin:re.sub(r'\s*\([^()]*\)$','',pins.get(pin,pin)).strip().upper()
    rows = [(str(p),x,y,w,h) for p,x,y,w,h in pkg.get('lands_mm',[])]
    return [(a[0],b[0]) for i,a in enumerate(rows) for b in rows[i+1:]
            if (a[3]+b[3])/2-abs(a[1]-b[1])>.005 and (a[4]+b[4])/2-abs(a[2]-b[2])>.005 and net(a[0])!=net(b[0])]


def pads_outside(pkg):
    """[land]: exposed pads (in the centre of a package of more than four lands) that no way round fit under the body. Some makers do
    print such a pad: a reader compares it with the drawing."""
    rows,body = pkg.get('lands_mm',[]),sorted(pkg.get('body_mm',[])[:2])
    return [str(p) for p,x,y,w,h in rows if body and len(rows)>4 and (p=='EP' or x==y==0) and any(a>b+.01 for a,b in zip(sorted((w,h)),body))]


def model_pairs(record):
    """[(data-sheet param, model param)]: model_X or X with _model_ inside it, beside the X of the data sheet."""
    params = record.get('params',{})
    out = []
    for m in params:
        k = m[6:] if m.startswith('model_') else m.replace('_model_','_',1) if '_model_' in m else None
        if k in params:
            out.append((k,m))
    return out


def differs(sheet,model):
    """True when the model's value lies outside what the data sheet allows: 1 % beyond its limits, or 5 % from a lone value.
    A lone maximum or minimum bounds one side only."""
    v = [sheet[n] for n in ('min','typ','max') if n in sheet]
    w = [model[n] for n in ('min','typ','max') if n in model]
    lo,hi = min(v),max(v)
    tol = (.01 if len(v)>1 else .05)*max(abs(lo),abs(hi))
    return ('min' in sheet or 'typ' in sheet) and max(w)<lo-tol or ('max' in sheet or 'typ' in sheet) and min(w)>hi+tol


_DOUBT = re.compile(r'disagree|conflict|contradict|inconsisten|table vs|figure vs|vs\.? (?:the )?(?:table|datasheet|data sheet)|model against|differs? from the (?:SPICE )?(?:model|table)',re.I)
_NO_DOUBT = re.compile(r'^no disagreement|^compared with',re.I)
_USED = dict(model='the data sheet value, under its own name; the value of the maker\'s model is kept beside it. Check both when a simulation with the model differs.',
             figure='both, as printed: params hold the table, curves the figure. Neither is corrected.',
             document='as printed at the place each value names; nothing is corrected.')


def _published(p):
    return '/'.join(f'{n} {p[n]:g}' for n in ('min','typ','max') if n in p)


# What sets a converter's clock (`set_by` of equations.clock_setting); 'none' is a part without a clock (hysteretic, or a frequency that
# follows from the inductor and the load). Any but 'fixed' and 'none' means that the data sheet's clock_kHz holds for its
# test circuit or default only, and that clock_range_kHz (or a gap) must say what a board may choose.
CLOCK_SETTERS = ('fixed','resistor','capacitor','pin','register','none')


def clock_setter(record):
    """What the text of equations.clock_setting says sets the clock, or None when the text leaves it open."""
    e = record.get('equations',{}).get('clock_setting',{}).get('expr','')
    if re.match(r'no clock\b',e,re.I):
        return 'none'
    none = re.search(r'\bno (?:external )?(?:RT|frequency|clock|setting|resistor|pin|sync|adjust|oscillator|programming|f_?SW)|not (?:adjustable|settable|programmable)|\bfixed\b|t_?on = V_?OUT/',e,re.I)
    rest = re.sub(r'\bno (?:external )?(?:\w+[/ -])?(?:RT|resistor)[\w/ -]*','',e,flags=re.I)
    if re.search(r'\bR_?(?:T|RT|OSC|FREQ|FS|FSET|FADJ|FA|F|ON|TON|FSW|fSW|SET|CLK|RON|RC)(?:_k?ohm)?\b|\bRT\b|resistor',rest,re.I):
        return None if none else 'resistor'
    if re.search(r'\bC_?(?:T|OSC)\b|timing cap',rest,re.I):
        return None if none else 'capacitor'
    return 'fixed' if none else None


@lru_cache(maxsize=1)
def marked_models():
    """SHA-256 of model files that carry a proprietary licence notice (tools/parts/modelterms.py finds them)."""
    return frozenset(json.loads((ROOT.parent/'marked_models.json').read_text())['sha256'])


MARKED = 'The file is marked as proprietary licensed software: no value here is taken from it; get it from the maker.'
_OF_MODEL = re.compile(r"\bmodel|\bspice\b|\.lib\b|\bBV [\d.]+ V, below|\*_model|Do not run the card",re.I)


def without_marked(record):
    """Take out what comes from a model file with a proprietary notice (marked_models): its params, curves and source, and the texts
    that quote its numbers. The link in `models` stays. Returns the record."""
    ids = {s['id'] for s in record.get('sources',[]) if s.get('sha256') in marked_models()}
    if not ids:
        return record
    urls = {s['url'] for s in record['sources'] if s['id'] in ids}
    record['sources'] = [s for s in record['sources'] if s['id'] not in ids]
    gone = [k for part in ('params','curves') for k,v in record.get(part,{}).items() if v.get('src') in ids]
    for part in ('params','curves'):
        if part in record:
            record[part] = {k:v for k,v in record[part].items() if v.get('src') not in ids}
    for m in record.get('models',[]):
        if m['url'] in urls:
            m['note'] = MARKED
    of_file = lambda text: bool(_OF_MODEL.search(text)) or any(k in text for k in gone)
    for part,text in (('ambiguities',lambda a:a['says']),('notes',lambda n:n)):
        if part in record:
            record[part] = [x for x in record[part] if not of_file(text(x)) and not (part=='ambiguities' and x['kind']=='model')]
            if not record[part]:
                del record[part]
    if 'summary' in record:
        record['summary'] = re.sub(r",? *(?:and )?maker(?:'s)? SPICE model evaluated",'',record['summary'])
    return record


def annotate(record):
    """Write the `ambiguities` a record's own content shows: a model value outside the data sheet's range, and every note that
    reports a disagreement (a note of the record moves there; one on a param or curve is copied). Entries of the kinds
    variant and condition, and any other written by hand, stay. Also names
    what sets a converter's clock where its text is plain. Running it again changes nothing. Returns the record."""
    without_marked(record)
    params,curves = record.get('params',{}),record.get('curves',{})
    clock = record.get('equations',{}).get('clock_setting')
    if record.get('class')=='controller' and clock and 'set_by' not in clock and clock_setter(record):
        clock['set_by'] = clock_setter(record)
    new = []
    for k,m in model_pairs(record):
        if differs(params[k],params[m]):
            new.append(dict(kind='model',keys=[k,m],used=_USED['model'],
                            says=f"{k}: the data sheet gives {_published(params[k])} ({params[k]['cond'] or 'no condition stated'}; {params[k]['loc']}), "
                                 f"the maker's model {_published(params[m])} ({params[m]['cond'] or params[m]['loc']})."))
    def kind(text):
        return 'model' if re.search(r'\bmodel|spice|netlist',text,re.I) else 'figure' if re.search(r'figure|curve|graph|chart|\bfig',text,re.I) else 'document'
    def doubt(text):
        return bool(_DOUBT.search(text)) and not _NO_DOUBT.search(text)
    names = [*params,*curves]
    notes = record.get('notes',[])
    for text in notes:
        if doubt(text):
            new.append(dict(kind=kind(text),keys=[k for k in names if re.search(rf'\b{re.escape(k)}\b',text)],says=text,used=_USED[kind(text)]))
    for k,p in [*params.items(),*curves.items()]:
        if doubt(p.get('note','')):
            new.append(dict(kind=kind(p['note']),keys=[k],says=f"{k}: {p['note']}",used=_USED[kind(p['note'])]))
    auto = {(m,) for _,m in model_pairs(record)}
    kept = [a for a in record.get('ambiguities',[]) if not (a['kind']=='model' and len(a['keys'])==2 and (a['keys'][1],) in auto) and a not in new and
            not any(a['says']==n['says'] for n in new)]
    if notes:
        record['notes'] = [n for n in notes if not doubt(n)]
        if not record['notes']:
            del record['notes']
    record.pop('ambiguities',None)
    if kept+new:
        put,rest = dict(record),{}
        for late in ('notes','stock'):
            if late in put:
                rest[late] = put.pop(late)
        record.clear(); record.update(put,ambiguities=sorted(kept+new,key=lambda a:(AMBIGUITIES.index(a['kind']),a['says'])),**rest)
    return record


def write(path,record):
    """Store a record with its ambiguities written out (annotate)."""
    Path(path).write_text(json.dumps(annotate(record),indent=1,ensure_ascii=False)+'\n',encoding='utf-8')


def rated_ripple(record):
    """[(frequency in Hz, ambient in C, A rms)]: the rated ripple currents of an electrolytic, polymer or tantalum capacitor."""
    return [(int(m[1])*{'':1,'k':1000,'M':1000000}[m[2]],int(m[3]),p['max']) for k,p in record.get('params',{}).items()
            for m in [RIPPLE.fullmatch(k)] if m]


def required(record):
    """The required facts of a record: those of its class, for a capacitor those of its technology."""
    return TECHNOLOGIES.get(record.get('technology')) or REQUIRED.get(record.get('class'),[])


def missing(record):
    """Required facts that are neither present nor declared as gaps. A board record has none."""
    if record.get('status')=='board record':
        return []
    have = set(record.get('params',{}))|set(record.get('curves',{}))
    have |= {'equations.'+k for k in record.get('equations',{})}
    if record.get('loss_model'):
        have.add('loss_model')
    have |= {g['key'] for g in record.get('gaps',[]) if isinstance(g,dict)}
    need = list(required(record))
    if 'technology' in record:
        have |= {'ripple_current_A'} if rated_ripple(record) else set()
        have |= {'esr_100kHz_mohm'} if record['technology']=='aluminium electrolytic' and 'impedance_100kHz_mohm' in have else set()
    if record.get('class')=='regulator':
        need += ['equations.output_setting']*bool({'reference_V','set_current_uA'} & have)
        need += [at for k,at in (('dropout_mV','dropout_at_A'),('psrr_dB','psrr_at_Hz')) if k in record.get('params',{})]
    if record.get('class')=='gate_driver':
        need += [k for has,also in DRIVER_ALSO.items() if has in have for k in also]
        need += ['delay_matching_ns']*(record.get('params',{}).get('channels_count',{}).get('typ',1)>1)
    if record.get('class')=='load_switch':
        need += ['vin_at_V']*('rds_on_mohm' in record.get('params',{}))
        pins = record.get('package',{}).get('pins',{}).values()
        need += [k for k,name in SWITCH_SETTINGS.items() if any(re.fullmatch(name,p) for p in pins)]
    if record.get('class')=='reference':
        pins = set(record.get('package',{}).get('pins',{}).values())
        need += [] if 'reference_deviation_mV' in have else ['tempco_ppm_C']
        need += REFERENCE_ALSO['shunt' if 'CATHODE' in pins else 'series']
        need += REFERENCE_ALSO['adjustable']*('CATHODE' in pins and bool(pins & {'REF','FB'}))
    if record.get('class')=='optocoupler':
        pins = set(record.get('package',{}).get('pins',{}).values())
        need += OPTO_ALSO['logic' if 'VCC' in pins else 'triac' if any(p.startswith('MAIN') for p in pins) else
                          'mosfet' if any(p.startswith('DRAIN') for p in pins) else 'transistor']
    if record.get('class') in WOUND:
        either = WOUND_EITHER[record['class']]
        need += [] if have & set(either) else [either[0]]
        need += [f'dcr_{n}_mohm' for n in dict.fromkeys(re.sub(r'_[a-d]$','',r[0]) for r in record['windings']['rows'])
                 if record['class']=='transformer' and not any(k in have for k in (f'dcr_{n}_mohm',f'dcr_{n}_a_mohm'))]
    if record.get('class')=='supervisor':
        need += [k for pin,also in SUPERVISOR_ALSO.items() if pin in record.get('package',{}).get('pins',{}).values() for k in also]
        need += ['open_drain_leakage_uA']*any(o['stage']=='open drain' for o in record.get('outputs',[]))
        other = {'hysteresis_mV':'hysteresis_pct','mr_low_V':'mr_low_ratio'}                  # printed as a share of the threshold or of the supply
        need = [k for k in need if other.get(k) not in have]
    if record.get('class')=='battery_protector':
        need += PROTECTOR_ALSO[protector_switch(record)]
    if record.get('class')=='led':
        return led_missing(record,have)
    if record.get('class')=='crystal' and not have & set(CRYSTAL_FORMS):
        need += CRYSTAL_FORMS[:1]
    if record.get('class') in PHOTO_PINS and not have & set(PHOTO_FORMS):
        need += tuple(PHOTO_FORMS)[:1]
    return [k for k in need if k not in have]


def load(path):
    text = Path(path).read_text(encoding='utf-8')
    def strict(pairs):
        keys = [k for k,_ in pairs]
        if len(keys)!=len(set(keys)):
            raise ValueError(f'{path}: duplicate key')
        return dict(pairs)
    def constant(c):
        raise ValueError(f'{path}: {c} is not a JSON number')
    return json.loads(text,object_pairs_hook=strict,parse_constant=constant)


def records(root=ROOT):
    return {p:load(p) for p in sorted(Path(root).glob('*/*.json'))}


def interpolate(record,name,x,*,logx=False,logy=False):
    """Linear (or log) interpolation inside a curve. Never extrapolates, nor reads where the figure shows no line (`undrawn`)."""
    pts = record['curves'][name]['points']
    xs,ys = [p[0] for p in pts],[p[1] for p in pts]
    if not xs[0]<=x<=xs[-1]:
        raise ValueError(f'{name}: {x} outside [{xs[0]}, {xs[-1]}]')
    for a,b in record['curves'][name].get('undrawn',[]):
        if a<x<b:
            raise ValueError(f"{name}: {x} is where the figure shows no line, {record['curves'][name]['note']}")
    fx = log if logx else (lambda v: v)
    for (a,b),(c,d) in zip(pts,pts[1:]):
        if x<=c:
            t = (fx(x)-fx(a))/(fx(c)-fx(a))
            return exp(log(b)+t*(log(d)-log(b))) if logy else b+t*(d-b)
    return ys[-1]


INDEX_COLUMNS = {
    'controller': [('VIN V','vin_V'),('clock kHz','clock_kHz'),('limit A','current_limit_A'),
                   ('VREF V','reference_V'),('ton,min ns','on_time_min_ns')],
    'regulator': [('VIN V','vin_V'),('VOUT V','vout_V'),('IOUT A','iout_max_A'),('dropout mV','dropout_mV'),
                  ('at A','dropout_at_A'),('IQ µA','quiescent_uA'),('θJA K/W','theta_ja_K_W')],
    'inductor': [('L µH','inductance_uH'),('DCR mΩ','dcr_mohm'),('Isat A','isat_A'),('Isat rated A','isat_rated_A'),
                 ('Irms A','irms_A'),('Irms rated A','irms_rated_A'),
                 ('SRF MHz','srf_MHz')],
    'capacitor': [('type','technology'),('C µF','capacitance_uF'),('rated V','rated_V'),('C(5 V) µF','capacitance_bias_5V_smallsignal_uF'),
                  ('C(12 V) µF','capacitance_bias_12V_smallsignal_uF'),
                  ('ESR 100 kHz mΩ','esr_100kHz_mohm'),('ESR 500 kHz mΩ','esr_500kHz_mohm'),('ESL nH','esl_nH')],
    'mosfet': [('ch','polarity'),('VDS V','vds_max_V'),('Rds mΩ','rds_on_mohm'),('Rds 10 V mΩ','rds_on_10V_mohm'),
               ('Qg nC','qg_nC'),('Qgd nC','qgd_nC'),('Qoss nC','qoss_nC'),('Qrr nC','qrr_nC')],
    'bjt': [('type','polarity'),('VCEO V','vceo_max_V'),('IC A','ic_max_A'),('hFE','hfe_ratio'),('at A','hfe_at_A'),
            ('VCE(sat) V','vce_sat_V'),('at A','vce_sat_at_A'),('fT MHz','ft_MHz'),('Cob pF','cob_pF')],
    'protection': [('VRWM V','vrwm_V'),('VBR V','vbr_V'),('VCL V','vclamp_V'),('at A','vclamp_at_A'),('IPP A','ipp_A'),
                   ('PPK W','ppk_W'),('C pF','cj_pF'),('ESD kV','esd_contact_kV')],
    'charger': [('VIN V','vin_V'),('VREG V','vreg_V'),('ICHG,max A','icharge_max_A'),('I·RPROG V','prog_gain_V'),('Iterm/I','iterm_ratio'),('Rds mΩ','rds_on_mohm'),('θJA K/W','theta_ja_K_W')],
    'zener': [('VZ V','vz_V'),('at mA','vz_at_mA'),('ZZ Ω','zz_ohm'),('ZZK Ω','zzk_ohm'),('IR µA','ir_uA'),('TC mV/K','tempco_mV_K'),('C pF','cj_pF'),('PD W','pd_W')],
    'diode': [('VRRM V','vrrm_V'),('IF A','if_avg_A'),('VF V','vf_V'),('IR µA','ir_uA'),('IFSM A','ifsm_A')],
    'ferrite_bead': [('Z(100 MHz) Ω','impedance_100MHz_ohm'),('DCR mΩ','dcr_mohm'),('I A','rated_current_A'),('Z(0.5 A) Ω','impedance_100MHz_0p5A_ohm'),('Z(1 A) Ω','impedance_100MHz_1A_ohm')],
}
INDEX_COLUMNS['gate_driver'] = [('ch','channels_count'),('VDD V','supply_V'),('UVLO V','uvlo_rising_V'),('source A','source_current_A'),('sink A','sink_current_A'),
                                ('tPLH ns','propagation_delay_on_ns'),('tr ns','rise_time_ns'),('at nF','switching_load_nF'),('HS V','hs_max_V'),('isolation kV','isolation_kV')]
INDEX_COLUMNS['load_switch'] = [('ch','channels_count'),('VIN V','vin_V'),('IOUT A','iout_max_A'),('Rds mΩ','rds_on_mohm'),('at V','vin_at_V'),('limit A','current_limit_A'),
                                ('IQ µA','quiescent_uA'),('ISD µA','shutdown_uA'),('tr µs','rise_time_us'),('Rdis Ω','discharge_ohm'),('θJA K/W','theta_ja_K_W')]
INDEX_COLUMNS['reference'] = [('VREF V','reference_V'),('tol %','tolerance_pct'),('TC ppm/K','tempco_ppm_C'),('dev mV','reference_deviation_mV'),('IK min mA','cathode_min_mA'),
                              ('IK max mA','cathode_max_mA'),('Z Ω','dynamic_impedance_ohm'),('VK max V','cathode_max_V'),('VIN V','vin_V'),('IQ µA','quiescent_uA'),('IOUT mA','iout_max_mA')]
INDEX_COLUMNS['optocoupler'] = [('CTR %','ctr_pct'),('at mA','ctr_at_mA'),('VCEO V','vceo_V'),('IF on mA','input_threshold_mA'),('VCC V','supply_V'),('fc kHz','bandwidth_kHz'),('Viso kV','isolation_kV')]
INDEX_COLUMNS['bridge'] = [('VRRM V','vrrm_V'),('IO A','io_avg_A'),('VF V','vf_V'),('at A','vf_at_A'),('IR µA','ir_uA'),('IFSM A','ifsm_A'),('I²t A²s','i2t_A2s'),('C pF','cj_pF')]
INDEX_COLUMNS['igbt'] = [('VCES V','vces_max_V'),('IC A','ic_max_A'),('VCE(sat) V','vce_sat_V'),('at A','vce_sat_at_A'),('Eon mJ','eon_mJ'),('Eoff mJ','eoff_mJ'),('at A','switching_at_A'),('at V','switching_at_V'),
                         ('Qg nC','qg_nC'),('diode VF V','diode_vf_V'),('tsc µs','short_circuit_us'),('RthJC K/W','theta_jc_K_W')]
INDEX_COLUMNS['jfet'] = [('ch','polarity'),('VGD V','vgd_max_V'),('VGS(off) V','vgs_off_V'),('IDSS mA','idss_mA'),('gfs S','gfs_S'),('rDS(on) Ω','rds_on_ohm'),('Ciss pF','ciss_pF'),
                         ('Crss pF','crss_pF'),('en nV/√Hz','noise_nV_rtHz'),('IGSS nA','igss_nA')]
INDEX_COLUMNS['sense_resistor'] = [('R mΩ','resistance_mohm'),('tol %','resistance_tolerance_pct'),('TC ppm/K','tempco_ppm_C'),('P W','pd_W'),('up to C','power_at_C'),
                                   ('0 W at C','power_zero_C'),('L nH','esl_nH'),('EMF µV/K','emf_uV_C')]
INDEX_COLUMNS['fuse'] = [('I A','rated_current_A'),('V','rated_V'),('breaks A','breaking_A'),('cold mΩ','resistance_mohm'),('drop mV','drop_mV'),('I²t A²s','i2t_A2s'),
                         ('at %','open_at_pct'),('opens s','open_s')]
INDEX_COLUMNS['resettable_fuse'] = [('hold A','ihold_A'),('trip A','itrip_A'),('V','rated_V'),('fault A','fault_max_A'),('new mΩ','resistance_mohm'),('R1 mΩ','r1_mohm'),
                                    ('at A','trip_at_A'),('trips s','trip_s'),('tripped W','pd_W')]
INDEX_COLUMNS['ntc'] = [('R25 Ω','resistance_ohm'),('tol %','resistance_tolerance_pct'),('B25/50 K','b25_50_K'),('B25/85 K','b25_85_K'),('tol B %','b_tolerance_pct'),
                        ('mW/K','dissipation_mW_K'),('τ s','time_constant_s'),('max C','temperature_max_C')]
INDEX_COLUMNS['supervisor'] = [('falls below V','threshold_V'),('at 25 C V','threshold_25C_V'),('hysteresis mV','hysteresis_mV'),('time-out ms','reset_timeout_ms'),
                               ('valid from V','valid_output_V'),('supply V','vin_V'),('I A','supply_A'),('max A','supply_max_A'),('dip µs','glitch_us')]
INDEX_COLUMNS['inrush_limiter'] = [('R25 Ω','resistance_ohm'),('I A','imax_A'),('hot Ω','r_hot_ohm'),('C µF','cload_max_uF'),('at V','cload_at_V'),('mW/K','dissipation_mW_K'),
                                   ('τ s','time_constant_s')]

INDEX_COLUMNS['coupled_inductor'] = [('L µH','inductance_uH'),('DCR mΩ','dcr_mohm'),('Isat A','isat_A'),('Irms A','irms_A'),('k','coupling_ratio'),('Lleak µH','leakage_inductance_uH'),
                                     ('SRF MHz','srf_MHz'),('isolation kV','isolation_kV')]
INDEX_COLUMNS['transformer'] = [('Lmag µH','magnetizing_inductance_uH'),('Lleak µH','leakage_inductance_uH'),('Isat A','isat_A'),('V·t Vµs','volt_time_V_us'),
                                ('Rpri mΩ','dcr_primary_mohm'),('isolation kV','isolation_kV'),('Ciso pF','isolation_capacitance_pF')]
INDEX_COLUMNS['common_mode_choke'] = [('ZCM 100 MHz Ω','common_mode_impedance_100MHz_ohm'),('LCM µH','common_mode_inductance_uH'),('Lleak µH','leakage_inductance_uH'),('DCR mΩ','dcr_mohm'),
                                      ('I A','rated_current_A'),('rated V','rated_V'),('isolation kV','isolation_kV')]
INDEX_COLUMNS['battery_protector'] = [('OV V','overcharge_V'),('release V','overcharge_release_V'),('UV V','overdischarge_V'),('release V','overdischarge_release_V'),
                                      ('OC V','discharge_overcurrent_V'),('SC V','short_circuit_V'),('OC A','discharge_overcurrent_A'),('OC ms','discharge_overcurrent_delay_ms'),
                                      ('SC µs','short_circuit_delay_us'),('IQ µA','quiescent_uA'),('off µA','powerdown_uA')]

INDEX_COLUMNS['led'] = [('colour','chips'),('VF V','vf_V'),('at mA','vf_at_mA'),('IF max mA','if_max_mA'),('VR V','vr_max_V'),('Iv mcd','intensity_mcd'),('flux lm','flux_lm'),
                        ('Ie mW/sr','radiant_intensity_mW_sr'),('λ nm','wavelength_nm'),('λ peak nm','wavelength_peak_nm'),('PD W','pd_W')]
INDEX_COLUMNS['crystal'] = [('f Hz','frequency_Hz'),('CL pF','load_capacitance_pF'),('ESR Ω','esr_ohm'),('C0 pF','shunt_capacitance_pF'),('C1 fF','motional_capacitance_fF'),
                            ('drive µW','drive_level_uW'),('tol ppm','frequency_tolerance_ppm'),('stab ppm','frequency_stability_ppm')]
INDEX_COLUMNS['resonator'] = [('f Hz','frequency_Hz'),('C built in pF','load_capacitance_pF'),('Z Ω','esr_ohm'),('tol %','frequency_tolerance_pct'),('stab %','frequency_stability_pct')]
INDEX_COLUMNS['photodiode'] = [('IP µA','photocurrent_uA'),('at mW/cm²','photocurrent_at_mW_cm2'),('nm','photocurrent_at_nm'),('IP µA','photocurrent_visible_uA'),('at lx','photocurrent_visible_at_lx'),
                               ('dark nA','dark_current_nA'),('VR V','vr_max_V'),('C pF','cj_pF'),('λ peak nm','wavelength_peak_nm'),('tr ns','rise_time_ns')]
INDEX_COLUMNS['phototransistor'] = INDEX_COLUMNS['photodiode'][:6]+[('VCEO V','vceo_V'),('IC mA','collector_max_mA'),('VCE(sat) V','vce_sat_V'),('λ peak nm','wavelength_peak_nm')]


def _named(land,pins):
    """Does the pin map name the net of a land? Its id is a pin, or '1-3' for pins 1 to 3 that share one land and one net."""
    if not isinstance(pins,dict) or land in pins:
        return True
    first,_,last = land.partition('-')
    span = [pins.get(str(i)) for i in range(int(first),int(last)+1)] if first.isdigit() and last.isdigit() else []
    return bool(span) and None not in span and len(set(span))==1


def gap_keys(record):
    """Names of the facts a record lists as not published."""
    gaps = record.get('gaps',[])
    return {g.get('key') for g in gaps if isinstance(g,dict)} if isinstance(gaps,list) else set(gaps)


TOPOLOGY_WORDS = (('buck-boost',r'buck-boost|four-switch|4-switch'),('buck',r'\bbuck\b|step-?down'),('boost',r'\bboost\b|step-?up'),
                  ('SEPIC',r'\bsepic\b'),('inverting',r'\binverting\b'))


def topologies(summary):
    """The converter topologies a record summary names in its first 200 characters, in its order; a four-switch part is
    'buck-boost' alone. What a charger makes of its battery ("5 V boost out of the battery") is not how it charges it, and is left out."""
    head = ','.join(c for c in summary.lower().split(',') if 'out of the battery' not in c)[:200]
    at = {n:m.start() for n,pat in TOPOLOGY_WORDS for m in [re.search(pat,head)] if m}
    return ('buck-boost',) if 'buck-boost' in at else tuple(sorted(at,key=at.get))


def topology(summary):
    """Converter type read from a record summary: 'sync buck', 'async boost/SEPIC', 'sync buck controller'.

    Four-switch parts are 'sync buck-boost'. Otherwise the named topologies (buck or step-down,
    boost or step-up, SEPIC, inverting) are joined in the order the summary names them. 'controller'
    is added only when the summary does not mention an integrated, internal or on-chip switch."""
    head = summary.lower()[:200]
    kind = '/'.join(topologies(summary)) or '?'
    if re.search(r'non-synchronous|asynchronous|\basync\b|external schottky|darlington|bipolar|\bnpn\b',head):
        sync = 'async '
    elif kind=='buck-boost' or re.search(r'synchronous|\bsync\b',head):
        sync = 'sync '
    else:
        sync = ''
    ctl = ' controller' if 'controller' in head and not re.search(r'integrated|internal|on-chip',head) else ''
    return sync+kind+ctl


INDEX_HEAD = """<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
<!-- Generated by `python -m haslam.parts index` in haslam/src. Do not edit by hand. -->
# Parts index: every full record of the parts library with its key ratings and JLCPCB tier

Scope: one row per record in `haslam/src/haslam/parts/records/`: identity, package, key ratings, JLCPCB library tier and part code, required-fact coverage and model count. Not here: schema and checks -> [parts-library](parts-library.md); board records -> [parts-library](parts-library.md#board-records); conditions, curves and sources -> the record JSON.
Keys: parts index, part list, JLCPCB basic parts, JLC extended parts, JLC preferred, LCSC part code, buck regulator list, boost regulator list, buck-boost list, linear regulator list, LDO list, power inductor list, MLCC list, polymer capacitor list, MOSFET list, bipolar transistor list, NPN list, PNP list, TVS diode list, ESD protection list, Schottky diode list, ferrite bead list, electrolytic capacitor list, coupled inductor list, transformer list, common-mode choke list, bridge rectifier list, IGBT list, LED list, crystal list, resonator list, photodiode list, phototransistor list

- Regenerate from `haslam/src`: `python -m haslam.parts index > ../../docs/topics/data/parts-index.md`.
- Cells: the one published value where only one is given (≤ a maximum, ≥ a minimum), else min/typ/max with – for a missing limit. Conditions differ by maker (Isat drop %, Irms temperature rise, Rds(on) gate drive, ESR frequency and bias): read the record's `cond` before comparing rows. Blank: not in the record (see its `gaps`).
- JLC: JLCPCB assembly library tier on the retrieval date and the LCSC part code: `basic`, `preferred` (extended with JLC's preferred flag), `extended`; `none` = not listed. `req`: required facts present / required for the class ([required facts](parts-library.md#required-facts-per-class)). `models`: vendor models recorded.
- Controller `type` is derived from the record summary by `haslam.parts.library.topology`. MOSFET `Rds` is `rds_on_mohm` at the gate drive in its `cond` (the solvers assume 4.5 V); `Rds 10 V` is `rds_on_10V_mohm`. Regulator `dropout` holds at the current in the next column. Capacitor C(5 V) and C(12 V) are small-signal capacitance at that DC bias, 25 °C.
"""


def index(recs):
    """Markdown tables of the records by class: identity, key params, JLC tier, coverage.

    A value cell is the one published value (≤ for a max, ≥ for a min) when only one is given,
    else min/typ/max with – for a missing limit. Conditions, types (peak, valley, average) and curves are in the records."""
    def cell(p):
        v = [p.get(a) for a in ('min','typ','max')] if p else [None]*3
        given = [i for i,x in enumerate(v) if x is not None]
        if len(given)<=1:
            return ''.join(('≥','','≤')[i]+f'{v[i]:g}' for i in given)
        return '/'.join('–' if x is None else f'{x:g}' for x in v)
    out = []
    for kind in CLASSES:
        rows = sorted((r for r in recs if r.get('class')==kind),key=lambda r:(r['manufacturer'].lower(),r['mpn']))
        if not rows:
            continue
        cols = INDEX_COLUMNS[kind]
        out += [f"### {dict(mosfet='MOSFET',bjt='Bipolar transistor',protection='ESD and surge protector',ferrite_bead='Ferrite bead',common_mode_choke='Common-mode choke',bridge='Bridge rectifier',igbt='IGBT',jfet='JFET',led='LED').get(kind,kind.capitalize().replace('_',' '))}s ({len(rows)})",'',
                '| MPN | Maker | Package | '+('type | ' if kind=='controller' else '')+' | '.join(c for c,_ in cols)+
                ' | JLC | req | models |',
                '|'+'---|'*(len(cols)+6+(kind=='controller'))]
        for r in rows:
            declared = {g['key'] for g in r.get('gaps',[])}
            req = required(r)
            jlc = next((s for s in r.get('stock',[]) if s.get('distributor')=='JLCPCB'),None)
            tier = '' if jlc is None else ('none' if jlc['library']=='none' else f"{jlc['library']} {jlc['part']}")
            pkg = re.split(r' \(|,',str((r.get('package') or {}).get('name','')))[0][:28]
            vals = [', '.join(r['chips']) if k=='chips' else r['polarity']+('PN' if r['polarity']=='N' else 'NP')*(kind=='bjt') if k=='polarity' else r.get('technology','ceramic') if k=='technology' else cell(r.get('params',{}).get(k)) for _,k in cols]
            typ = topology(r.get('summary',''))+' | ' if kind=='controller' else ''
            out.append('| `'+r['mpn']+'` | '+r['manufacturer'].split(' (')[0]+' | '+pkg.replace('|','/')+' | '+typ+
                       ' | '.join(vals)+f" | {tier} | {sum(k not in declared for k in req)}/{len(req)} | "+
                       f"{len(r.get('models',[]))} |")
        out.append('')
    return '\n'.join(out)


def main(argv):
    if len(argv)>1 and argv[1]=='--index':
        print(INDEX_HEAD+'\n'+index(list(records(Path(argv[2]) if len(argv)>2 else ROOT).values())).rstrip('\n'))
        return 0
    root = Path(argv[1]) if len(argv)>1 else ROOT
    errors = 0
    rows = []
    for path,rec in records(root).items():
        bad = check(rec,path)
        gap = missing(rec) if not bad else []
        errors += len(bad)+len(gap)
        for b in bad:
            print(f'ERROR {path.relative_to(root)}: {b}')
        for g in gap:
            print(f'ERROR {path.relative_to(root)}: required {g} is neither given nor listed in gaps')
        if not bad:
            req = required(rec)
            declared = {g['key'] for g in rec.get('gaps',[])}
            jlc = next((s['library'] for s in rec.get('stock',[]) if s.get('distributor')=='JLCPCB'),'-')
            rows.append((rec['class'],rec['mpn'],len(rec.get('params',{})),len(rec.get('curves',{})),
                         sum(k not in declared for k in req),len(req),len(rec.get('models',[])),jlc))
    print(f"{'class':<11}{'mpn':<28}{'params':>7}{'curves':>7}{'required':>10}{'models':>7}  jlc")
    for k,m,p,c,h,n,mo,j in rows:
        print(f'{k:<11}{m:<28}{p:>7}{c:>7}{h:>6}/{n:<3}{mo:>7}  {j}')
    print(f'{len(rows)} records, {errors} problems')
    return 1 if errors else 0


if __name__=='__main__':
    sys.exit(main(sys.argv))
