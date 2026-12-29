# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The parts library: sourced records of electronic parts, one JSON file per part.

    records/<class>/<MPN>.json   full records: one orderable part each ('/' in an MPN becomes '_'), with every fact in
                                 REQUIRED[class] given or listed in `gaps` with a reason
    board/<name>.json            board records: a part family named by a regular expression, with what the board physics
                                 reads and nothing required (haslam.parts.board)

Records hold manufacturer facts with their conditions and locators, digitized or tabulated curves, loss-model fits and
references to vendor models. They never hold approval, pricing decisions or vendor model files.

A small install (tools/layout/build_wheel.py) leaves the full records out and carries `records.index.json` instead: names,
checksums and the commit they belong to. `paths` then lists the names, and `at_hand` fetches a record when a board has the part.

`python -m haslam.parts` checks every record; docs/topics/workflow/adding-parts.md says how to add one.
"""
from functools import lru_cache
from hashlib import sha256
from math import isfinite, log, exp
from pathlib import Path
import json
import os
import re
import sys
import urllib.parse
import urllib.request

SCHEMA = 'haslam.part/1'
ROOT = Path(__file__).resolve().parent/'records'
STATUS = ('research record','board record')
CLASSES = ('controller','regulator','inductor','capacitor','mosfet','bjt','protection','diode','zener','charger')
CLASSES += ('gate_driver',)
CLASSES += ('load_switch',)
CLASSES += ('reference',)
CLASSES += ('optocoupler',)
BOARD_CLASSES = CLASSES+('driver','mcu','module')    # classes a board record may have
UNITS = {'V','kV','mV','uV','A','mA','uA','nA','ohm','mohm','kohm','Mohm','H','mH','uH','nH',
         'F','uF','nF','pF','Hz','kHz','MHz','GHz','s','ms','us','ns','C','K','K_W','W','mW',
         'J','uJ','nJ','C_W','nC','uC','pC','mm','mm2','um','g','pct','fraction','ratio',
         'dB','S','mS','uS','A_V','V_V','V_s','V_us','A_us','ppm_C','pct_C','count','mV_V','mV_A','mV_K'}
UNITS |= {'V_ns'}            # slew rate and common-mode transient immunity; 1 V/ns = 1 kV/us
UNITS |= {'ppm_V','ppm_mA','deg'}  # line and load regulation of a reference, phase
STRINGS = {'cond','src','loc','note','type','method','uncertainty'}
NUMBERS = {'min','typ','max'}
METHODS = {'table','text','digitized','model','vendor-data','computed','fit'}
MODEL_KINDS = {'spice','ibis','s-parameter','thermal','loss-tool','simulation-tool','reference-design','other'}
SOURCE_KINDS = {'datasheet','model','web','characterization','application-note','errata','other'}
# Distributor listings: where the part can be bought or assembled, as seen on `retrieved`.
# JLCPCB 'basic' parts carry no feeder fee; 'preferred' are extended parts JLC flags as stocked.
DISTRIBUTORS = {'JLCPCB','LCSC','other'}
STOCK_LIBRARIES = {'basic','preferred','extended','none'}
TOP = {'schema','mpn','manufacturer','class','polarity','status','summary','family','variants','sources','package',
       'params','curves','loss_model','equations','models','gaps','ambiguities','notes','stock','topology','match','library'}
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
    # A linear charger for one lithium cell. Fast charge current = prog_gain_V/RPROG; precharge and termination currents are ratios of
    # it; recharge starts recharge_drop_V below vreg_V; tj_reg_C is where the charge current starts to fall to hold the temperature.
    'charger': ['vin_V','uvlo_rising_V','vreg_V','icharge_max_A','prog_gain_V','iprecharge_ratio','vprecharge_V','iterm_ratio','recharge_drop_V','rds_on_mohm',
                'quiescent_uA','battery_leakage_uA','tj_reg_C','tj_max_C','theta_ja_K_W','icharge_vs_tj','equations.charge_current'],
    # A Zener diode used as a reference or a clamp. vz_V and zz_ohm hold at vz_at_mA, zzk_ohm at zzk_at_mA, ir_uA at ir_at_V.
    'zener': ['vz_V','vz_at_mA','zz_ohm','zzk_ohm','zzk_at_mA','ir_uA','ir_at_V','tempco_mV_K','vf_V','vf_at_mA','cj_pF','pd_W',
              'theta_ja_K_W','tj_max_C','zz_vs_iz','vz_vs_iz','cj_vs_vr'],
    'diode': ['vrrm_V','if_avg_A','ifsm_A','vf_V','ir_uA','cj_pF','tj_max_C','theta_K_W',
              'vf_vs_if','ir_vs_vr','cj_vs_vr'],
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
                       'propagation_delay_off_ns','switching_load_ohm','dvdt_immunity_V_ns']}                                  # a pin VCC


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
    match contains (outside groups, classes and optional items, no | between them), so '.?' or 'TPS' names no part."""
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
    if len(re.findall(r"[A-Za-z0-9]", rest)) < MATCH_LITERALS:
        return f"fewer than {MATCH_LITERALS} letters or digits every match must contain"
    return None


GATE_DRIVE = re.compile(r'VGS\s*=?\s*\d|states no VGS|VGS not printed',re.I)
# A required fact and the keys that hold the same thing in another form: a gap has to name what the record does hold.
RELATED = {'theta_jc_K_W':('theta_jl_','theta_jf_','theta_js_','theta_jsp_'),'storage_time_ns':('t_off_ns',),'fall_time_ns':('t_off_ns',),
           'vbe_on_V':('vbe_on_',),'cob_pF':('cob_',),'cib_pF':('cib_',),'qoss_nC':('qoss_',),'qrr_nC':('qrr_',)}


def gap_problem(gap,held):
    """Why a gap says less than the record knows, or None: it must name a related key the record holds."""
    near = [k for k in held if k.startswith(RELATED.get(gap.get('key'),())) and k!=gap['key'] and 'model' not in k]
    if near and not any(k in str(gap.get('reason')) for k in near):
        return f"gap {gap['key']}: the record holds {near[0]}; name it in the reason"
    return None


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
    else:
        need('polarity' not in record,'polarity belongs to the mosfet, bjt and regulator classes')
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
    if kind=='inductor' and not board and isinstance(params,dict):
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
        need(all(isinstance(p.get(s,''),str) for s in STRINGS),f'{w}: text fields')
        need(p.get('method','table') in METHODS,f'{w}: method')
        cited(w,p)
    curves = record.get('curves',{})
    need(isinstance(curves,dict),'curves must be an object')
    for k,c in (curves.items() if isinstance(curves,dict) else []):
        w = 'curves.'+k
        need(not THOUSANDS.search(k),f'{w}: write a frequency of 1 MHz or more in MHz (_1MHz)')
        need(isinstance(c,dict),f'{w}: object')
        if not isinstance(c,dict):
            continue
        need(isinstance(c.get('x'),str) and unit_ok(c['x']) and isinstance(c.get('y'),str) and unit_ok(c['y']),
             f'{w}: x and y name quantity_unit')
        pts = c.get('points')
        need(isinstance(pts,list) and len(pts)>=2 and all(isinstance(q,list) and len(q)==2 and
             number(q[0]) and number(q[1]) for q in pts),f'{w}: at least two finite [x, y] points')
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
        cited(w,c)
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
                 all(number(x) and x>0 for x in pkg['body_mm']),'package.body_mm [L, W, H]')
        if 'lands_mm' in pkg:
            need(isinstance(pkg['lands_mm'],list) and pkg['lands_mm'] and
                 all(isinstance(r,list) and len(r)==5 and isinstance(r[0],(int,str)) and
                     all(number(x) for x in r[1:]) and r[3]>0 and r[4]>0 for r in pkg['lands_mm']),
                 'package.lands_mm rows [pin, x, y, w, h]')
            unnamed = [i for i in {str(r[0]) for r in pkg['lands_mm'] if isinstance(r,list) and r} if not _named(i,pkg.get('pins'))]
            need(not unnamed,f"package.pins: no net for land {', '.join(sorted(unnamed))}")
            need(pkg.get('src') in ids and isinstance(pkg.get('loc'),str),'package: src and loc for lands')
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
    need(set(record)<=TOP,'unknown top-level fields '+str(sorted(set(record)-TOP)))
    return bad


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


def missing(record):
    """Required facts that are neither present nor declared as gaps. A board record has none."""
    if record.get('status')=='board record':
        return []
    have = set(record.get('params',{}))|set(record.get('curves',{}))
    have |= {'equations.'+k for k in record.get('equations',{})}
    if record.get('loss_model'):
        have.add('loss_model')
    have |= {g['key'] for g in record.get('gaps',[]) if isinstance(g,dict)}
    need = list(REQUIRED.get(record.get('class'),[]))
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
        need += OPTO_ALSO['logic' if 'VCC' in pins else 'transistor']
    return [k for k in need if k not in have]


@lru_cache(maxsize=1)
def _index():
    """{'base': address, 'files': {'class/MPN.json': sha256}} of an install without the records, else None."""
    path = ROOT.with_name('records.index.json')
    return None if ROOT.is_dir() or not path.exists() else json.loads(path.read_text(encoding='utf-8'))


def paths(*kinds):
    """Paths of the full records of these classes. In a small install a path may not exist yet: see at_hand."""
    if index := _index():
        return [_store()/name for name in index['files'] if name.split('/')[0] in kinds]
    return [p for kind in kinds for p in (ROOT/kind).glob('*.json')]


def _store():
    base = os.environ.get('XDG_CACHE_HOME') or Path.home()/'.cache'
    return Path(base)/'haslam'/'parts-records'


@lru_cache(maxsize=None)
def at_hand(path):
    """True when the record can be read. A small install fetches it once and keeps it if its checksum is right; the server then
    sees which part was asked for. HASLAM_PARTS=offline never fetches. Without the record the physics uses its class priors."""
    path,index = Path(path),_index()
    if index is None:
        return path.exists()
    name = path.relative_to(_store()).as_posix()
    good = lambda data:sha256(data).hexdigest()==index['files'][name]
    if path.exists() and good(path.read_bytes()):
        return True
    if os.environ.get('HASLAM_PARTS')=='offline':
        why = 'HASLAM_PARTS=offline'
    else:
        try:
            with urllib.request.urlopen(index['base']+urllib.parse.quote(name),timeout=20) as r:
                data = r.read()
            if good(data):
                path.parent.mkdir(parents=True,exist_ok=True)
                part = path.with_name(f'{path.name}.{os.getpid()}')
                part.write_bytes(data)
                part.replace(path)
                return True
            why = 'wrong checksum'
        except OSError as e:
            why = str(e)
    print(f'parts library: no record of {path.stem} ({why}); its class priors are used',file=sys.stderr)
    return False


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
    """Linear (or log) interpolation inside a curve. Never extrapolates."""
    pts = record['curves'][name]['points']
    xs,ys = [p[0] for p in pts],[p[1] for p in pts]
    if not xs[0]<=x<=xs[-1]:
        raise ValueError(f'{name}: {x} outside [{xs[0]}, {xs[-1]}]')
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
    'inductor': [('L µH','inductance_uH'),('DCR mΩ','dcr_mohm'),('Isat A','isat_A'),('Irms A','irms_A'),
                 ('SRF MHz','srf_MHz')],
    'capacitor': [('C µF','capacitance_uF'),('rated V','rated_V'),('C(5 V) µF','capacitance_bias_5V_smallsignal_uF'),
                  ('C(12 V) µF','capacitance_bias_12V_smallsignal_uF'),
                  ('ESR 500 kHz mΩ','esr_500kHz_mohm'),('ESL nH','esl_nH')],
    'mosfet': [('ch','polarity'),('VDS V','vds_max_V'),('Rds mΩ','rds_on_mohm'),('Rds 10 V mΩ','rds_on_10V_mohm'),
               ('Qg nC','qg_nC'),('Qgd nC','qgd_nC'),('Qoss nC','qoss_nC'),('Qrr nC','qrr_nC')],
    'bjt': [('type','polarity'),('VCEO V','vceo_max_V'),('IC A','ic_max_A'),('hFE','hfe_ratio'),('at A','hfe_at_A'),
            ('VCE(sat) V','vce_sat_V'),('at A','vce_sat_at_A'),('fT MHz','ft_MHz'),('Cob pF','cob_pF')],
    'protection': [('VRWM V','vrwm_V'),('VBR V','vbr_V'),('VCL V','vclamp_V'),('at A','vclamp_at_A'),('IPP A','ipp_A'),
                   ('PPK W','ppk_W'),('C pF','cj_pF'),('ESD kV','esd_contact_kV')],
    'charger': [('VIN V','vin_V'),('VREG V','vreg_V'),('ICHG,max A','icharge_max_A'),('I·RPROG V','prog_gain_V'),('Iterm/I','iterm_ratio'),('Rds mΩ','rds_on_mohm'),('θJA K/W','theta_ja_K_W')],
    'zener': [('VZ V','vz_V'),('at mA','vz_at_mA'),('ZZ Ω','zz_ohm'),('ZZK Ω','zzk_ohm'),('IR µA','ir_uA'),('TC mV/K','tempco_mV_K'),('C pF','cj_pF'),('PD W','pd_W')],
    'diode': [('VRRM V','vrrm_V'),('IF A','if_avg_A'),('VF V','vf_V'),('IR µA','ir_uA'),('IFSM A','ifsm_A')],
}
INDEX_COLUMNS['gate_driver'] = [('ch','channels_count'),('VDD V','supply_V'),('UVLO V','uvlo_rising_V'),('source A','source_current_A'),('sink A','sink_current_A'),
                                ('tPLH ns','propagation_delay_on_ns'),('tr ns','rise_time_ns'),('at nF','switching_load_nF'),('HS V','hs_max_V'),('isolation kV','isolation_kV')]
INDEX_COLUMNS['load_switch'] = [('ch','channels_count'),('VIN V','vin_V'),('IOUT A','iout_max_A'),('Rds mΩ','rds_on_mohm'),('at V','vin_at_V'),('limit A','current_limit_A'),
                                ('IQ µA','quiescent_uA'),('ISD µA','shutdown_uA'),('tr µs','rise_time_us'),('Rdis Ω','discharge_ohm'),('θJA K/W','theta_ja_K_W')]
INDEX_COLUMNS['reference'] = [('VREF V','reference_V'),('tol %','tolerance_pct'),('TC ppm/K','tempco_ppm_C'),('dev mV','reference_deviation_mV'),('IK min mA','cathode_min_mA'),
                              ('IK max mA','cathode_max_mA'),('Z Ω','dynamic_impedance_ohm'),('VK max V','cathode_max_V'),('VIN V','vin_V'),('IQ µA','quiescent_uA'),('IOUT mA','iout_max_mA')]
INDEX_COLUMNS['optocoupler'] = [('CTR %','ctr_pct'),('at mA','ctr_at_mA'),('VCEO V','vceo_V'),('IF on mA','input_threshold_mA'),('VCC V','supply_V'),('fc kHz','bandwidth_kHz'),('Viso kV','isolation_kV')]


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


def topology(summary):
    """Converter type read from a record summary: 'sync buck', 'async boost/SEPIC', 'sync buck controller'.

    Four-switch parts are 'sync buck-boost'. Otherwise the named topologies (buck or step-down,
    boost or step-up, SEPIC, inverting) are joined in the order the summary names them. 'controller'
    is added only when the summary does not mention an integrated, internal or on-chip switch."""
    head = summary.lower()[:200]
    if re.search(r'four-switch|4-switch|buck-boost',head):
        kind = 'buck-boost'
    else:
        pats = (('buck',r'\bbuck\b|step-down'),('boost',r'\bboost\b|step-up'),('SEPIC',r'\bsepic\b'),
                ('inverting',r'\binverting\b'))
        kind = '/'.join(n for _,n in sorted((m.start(),n) for n,pat in pats for m in [re.search(pat,head)] if m)) or '?'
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
Keys: parts index, part list, JLCPCB basic parts, JLC extended parts, JLC preferred, LCSC part code, buck regulator list, boost regulator list, buck-boost list, linear regulator list, LDO list, power inductor list, MLCC list, polymer capacitor list, MOSFET list, bipolar transistor list, NPN list, PNP list, TVS diode list, ESD protection list, Schottky diode list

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
        out += [f"### {dict(mosfet='MOSFET',bjt='Bipolar transistor',protection='ESD and surge protector').get(kind,kind.capitalize().replace('_',' '))}s ({len(rows)})",'',
                '| MPN | Maker | Package | '+('type | ' if kind=='controller' else '')+' | '.join(c for c,_ in cols)+
                ' | JLC | req | models |',
                '|'+'---|'*(len(cols)+6+(kind=='controller'))]
        for r in rows:
            declared = {g['key'] for g in r.get('gaps',[])}
            req = REQUIRED[kind]
            jlc = next((s for s in r.get('stock',[]) if s.get('distributor')=='JLCPCB'),None)
            tier = '' if jlc is None else ('none' if jlc['library']=='none' else f"{jlc['library']} {jlc['part']}")
            pkg = re.split(r' \(|,',str((r.get('package') or {}).get('name','')))[0][:28]
            vals = [r['polarity']+('PN' if r['polarity']=='N' else 'NP')*(kind=='bjt') if k=='polarity' else cell(r.get('params',{}).get(k)) for _,k in cols]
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
            req = REQUIRED[rec['class']]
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
