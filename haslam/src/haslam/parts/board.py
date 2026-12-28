# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the board physics (haslam.excite) learns about a part from the text on a board.

Two sources, both haslam.part/1 records:

    records/<class>/<MPN>.json   the full records, found by part number (`full`)
    board/<name>.json            board records (status "board record"): a part family named by a regular expression (`match`, tested
                                 against a part's value, footprint and part-number fields) with what one data sheet states for it.
                                 It may leave out any fact: the evaluator falls back on physics or a flagged prior

facts(record) turns a record into the evaluator's own numbers (SI units). A span is one number, [lo, hi], or [lo, typ, hi]
when the record gives a typical value and a limit:

    f_sw_Hz      clock_kHz with the clocks of the other modes; when a part on the board, a pin or a register sets the clock
                 (set_by of equations.clock_setting) clock_range_kHz instead, or nothing without it
    r_on_ohm     switch_mohm (a converter with one switch), else switch_high_side_mohm, else switch_low_side_mohm; a boost
                 the other way round, its high side being the rectifier; a MOSFET: rds_on_mohm and rds_on_10V_mohm, as the
                 gate drive is not known here
    f_bw_Hz      bandwidth_kHz of an amplifier; else what one conversion of a converter that averages its input passes, 0.443 /
                 conversion_time_us; else an op-amp's gain_bandwidth_MHz, about what its closed loop passes at a gain of 1 (a
                 gain of G: 1/G of it). Op-amp sheets give a typical value only: no spread
    f_bw_ohm_Hz  of an amplifier whose bandwidth falls as the board's load resistor rises (bandwidth_load_kohm: the resistors
                 its sheet gives bandwidth_kHz at): their product
    f_osc_Hz     power_oscillator_MHz of an isolator with a DC/DC converter inside
    V_cs_V       reference_V of a converter that regulates its sense voltage (the condition of the value names the sense pins)
    f_sample_Hz  sampling_kHz of a converter that averages: an input near a harmonic of it does not average out
    v_sw_max_V   sw_abs_max_V                                         the largest allowed voltage
    c_sw_F       coss_pF
    q_g_C        qg_nC and qg_10V_nC of a MOSFET, as the gate drive is not known here
    cj_F         cj_pF of a diode and its cj_vs_vr curve from 1 V up
    vf_V         a diode's forward drop (forward_V): [lowest, typical, highest] at the current asked for, else at the printed one
    I_out_max_A  iout_max_A                                           one number: typ, else max, else min
    I_sw_max_A   current_limit_A of a converter with its switch inside: a bound on the switch current, never an output current.
                                                                      One number: min, else typ, else max
    v_ds_max_V   vds_max_V of a MOSFET                                one number: max, else typ, else min
    I_d_max_A    id_A                                                 one number: typ, else max, else min
    I_f_max_A    if_avg_A                                             the same
    I_supply_A   supply_A, supply_min_A, supply_max_A                 [low, typ, high]. low: supply_min_A's typ (the typical current of
                                                                      the quietest state in use), or the assumed share of its max where
                                                                      the sheet prints that alone, when 0 < it <= typ; else typ/3. high:
                                                                      supply_max_A's max, or its typ (the typical current of the busiest
                                                                      state, as a radio's transmission), when not below typ; else 3 typ.
                                                                      supply_max_A typ = supply_A typ says that supply_A already is the
                                                                      busiest state: the high end is then not multiplied.
                                                                      supply_max_A is the part's own supply current whatever its size: a load's
                                                                      current that passes through the part is recorded as iout_max_A.
                                                                      A supply_A of `type` DESIGN_RANGE: [supply_min_A typ or min, max].
                                                                      A supply_A with a max and no typ (the sheet prints none): typ is
                                                                      TYP_OF_MAX max, assumed and said so in the source, high that max.
                                                                      A max of `type` CHIP_MAX is no running state: [low, high] without a
                                                                      typ, and nothing without a printed quiet state
    L_H, C_F     inductance_uH, capacitance_uF                       exact passive part numbers only
    DCR_ohm      dcr_mohm with a stated typical value. DCR_max_ohm keeps a maximum separate

lookup(text, best, amps) answers for a board's text. A text that holds a full record's whole part number gets that record's facts. A
text that holds only the start of part numbers (`LMR51430`, made at 500 kHz and at 1.1 MHz) gets, for every fact, the range over
all records of the family, and its source names them: the board does not say which one is fitted. A board record whose own part
number is the text comes before the family; any other fills in what the full records do not state. At a current, a diode's drop comes from
the full records that hold a curve, whatever board record there is; a type number (SS14) can be any maker's part, not only the one
that has a record (_of_type). The typical value over a family is the mean of its members' own.
"""
from bisect import bisect_left,bisect_right
from functools import lru_cache
from math import exp, expm1, isclose, log, log1p, sqrt
from pathlib import Path
from statistics import median,quantiles
import re
import json

from . import library

ROOT = Path(__file__).resolve().parent/'board'
SWITCHING = ('controller','charger','mosfet','driver','load_switch')
CLOCKS = ('clock_kHz','clock_range_kHz','clock_buck_kHz','clock_boost_kHz','clock_buck_boost_kHz')
# fact -> (record names, factor, classes). A fact takes its first group of names that the record has, and all names of that group
SPANS = (('f_sw_Hz',(CLOCKS,),1e3,SWITCHING),
         ('L_H',(('inductance_uH',),),1e-6,('inductor',)),
         ('C_F',(('capacitance_uF',),),1e-6,('capacitor',)),
         ('r_on_ohm',(('switch_mohm',),('switch_high_side_mohm',),('switch_low_side_mohm',),('rds_on_mohm','rds_on_10V_mohm')),1e-3,SWITCHING),
         ('f_bw_Hz',(('bandwidth_kHz',),),1e3,('ic',)),('f_sample_Hz',(('sampling_kHz',),),1e3,('ic',)),
         ('f_osc_Hz',(('power_oscillator_MHz',),),1e6,('ic',)),('V_cs_V',(('reference_V',),),1,('controller',)),
         ('c_sw_F',(('coss_pF',),),1e-12,SWITCHING),('q_g_C',(('qg_nC','qg_10V_nC'),),1e-9,('mosfet',)),
         ('cj_F',(('cj_pF',),),1e-12,('diode',)))
RATINGS = (('v_sw_max_V','sw_abs_max_V',SWITCHING,('max','typ','min')),('I_out_max_A','iout_max_A',('controller','charger'),('typ','max','min')),
           ('I_sw_max_A','current_limit_A',('controller',),('min','typ','max')),
           ('v_ds_max_V','vds_max_V',('mosfet',),('max','typ','min')),
           ('I_d_max_A','id_A',('mosfet',),('typ','max','min')),('I_f_max_A','if_avg_A',('diode',),('typ','max','min')))
CONSUMERS = ('mcu','module','ic','driver','supervisor')
DESIGN_RANGE = 'range over designs'     # `type` of a supply_A that programmable logic gets: its least (or supply_min_A) and largest published figure, no nominal value
# typical over maximum supply current of one operating state, as printed: {group: (median, number of parts, lower and upper
# quartile)}. `python -m haslam.parts shares` prints it from the records; a test holds the medians to those of the records
# (`moved_shares`: within SHARE_TOLERANCE or half the quartile range), so records can be added until they really move a median
TYP_OF_MAX = {'other parts':(0.7,245,0.53,0.79),'amplifier':(0.72,171,0.6,0.8),'can':(0.69,51,0.64,0.71),'classic AVR':(0.61,34,0.47,0.67),
              'converter':(0.67,71,0.55,0.75),'driver':(0.6,10,0.5,0.68),'led':(0.65,30,0.54,0.71),'logic':(0.58,115,0.53,0.63),
              'mcu':(0.82,150,0.73,0.88),'memory':(0.6,99,0.5,0.71),'motor driver':(0.63,38,0.5,0.75),'port expander':(0.59,35,0.52,0.68),
              'rs485':(0.58,46,0.5,0.63),'rtc':(0.57,15,0.4,0.68),'sensor':(0.7,160,0.55,0.78),'usb or ethernet':(0.77,38,0.5,0.89)}
SHARE_TOLERANCE = 0.05
OTHER = 'other parts'           # all groups without a share of their own
PAIRS_MIN = 10                  # a group of fewer parts belongs to them
CHIP_MAX = 'greatest power of the chip'                 # `type` of a maximum for the supply design, not of running code
_CLASSIC_AVR = re.compile(r'AT(tiny|mega|90)',re.I)     # their sheets print maxima far above the typical value, unlike XMEGA and AVR Dx
FULL_CLASSES = ('controller','mosfet','diode','supervisor')          # full records with facts the evaluator reads
_SENSED = re.compile(r'\b(sense|CSN?|V?CSN|ISP)\b(?!.*(highest|DAC))',re.I)          # the condition of a reference that is a sense threshold; a peak set by a register is none
_SET = re.compile(r'\bR[A-Z]* ?=? ?[\d.]+ ?k[oOΩ]')    # a clock given at a stated setting resistor
# A number that several makers sell under the first maker's prefix: such a name alone does not say whose part is fitted, so the records of the others
# answer for it only together with one of the first maker
ORIGIN = {'MAX':('Maxim','Analog Devices')}
_IF = re.compile(r'\bI_?F *=? *([\d.]+) *(m?)A\b',re.I)    # the forward current a printed drop holds at
_AT_C = re.compile(r'vf_vs_if(?:_(\d+)C)?$')               # the measured curves from 25 C up; a maker's model has another name
VT_PER_K = 8.617333e-5                                  # V/K, k/q
_LIMITS = re.compile(r'(forward curves?|typical VF|vf_V).*(maximum|limits?)\b',re.I)      # a record's note on how its curve stands to the printed limits
_TYPE = re.compile(r'(\d?[A-Z]+)(\d+)')                 # a diode's type number in its plain part number: the letters of the series, a number
_PLACES = ('Jiangsu','Shenzhen','Shanghai','Guangdong','Zhejiang','Suzhou','Wuxi','Jilin','Yangzhou','Hangzhou','Shandong','Changzhou')     # that many makers' names start with
FAMILY_MIN = 5                                          # letters and digits of a text that may name a family by its start


# an average over a time T passes 1/sqrt(2) of a sinusoid at this over T: sin(pi x) / (pi x) = 1/sqrt(2)
AVERAGE_BW = 0.442946


def _si(x,scale):
    """x in SI units, without the last-digit noise of the unit factor."""
    return x if scale==1 else float(f'{x*scale:.12g}')


def _span(params,typical=True):
    """One number, [lo, hi] or [lo, typ, hi] over the published values; the first entry's typical value is the typical one."""
    v = [p[n] for p in params for n in ('min','typ','max') if n in p]
    lo,hi,typ = min(v),max(v),params[0].get('typ') if typical else None
    return lo if lo==hi else [lo,hi] if typ is None else [lo,typ,hi]


def _settable(record):
    """Does a part on the board, a pin or a register choose the clock? A full record says so (set_by); a board record in the text beside its clock."""
    by = record.get('equations',{}).get('clock_setting',{}).get('set_by')
    clock = record.get('params',{}).get('clock_kHz',{}).get('cond','')
    return by not in ('fixed','none') if by else bool(_SET.search(clock)) and 'range' not in clock


def _consumes(params):
    """Do the records' names give a supply current to work with? A CHIP_MAX alone does not."""
    a = params.get('supply_A',{})
    return bool(a.get('typ') or a.get('max') and (a.get('type')!=CHIP_MAX or params.get('supply_min_A',{}).get('typ')))


def _sources(record):
    """{fact: the record names it comes from}."""
    params,kind,out = record.get('params',{}),record.get('class'),{}
    for name,groups,_,kinds in SPANS:
        if name=='f_sw_Hz' and 'clock_range_kHz' not in params and _settable(record):
            continue                                    # known for the data sheet's test circuit only: no clock of a board
        if name=='V_cs_V' and not _SENSED.search(params.get('reference_V',{}).get('cond','')):
            continue                                    # the reference of a feedback pin
        if name=='r_on_ohm' and re.search(r'^\w* ?boost$',library.topology(record.get('summary',''))):
            groups = (groups[0],groups[2],groups[1],*groups[3:])      # a boost switches its low side; its high side is the rectifier
        if kind in kinds:
            hit = next(([k for k in g if k in params] for g in groups if g[0] in params),None)
            if hit:
                if 'clock_range_kHz' in hit:
                    hit = ['clock_range_kHz']           # clock_kHz then holds at the resistor of the data sheet's test only
                out[name] = hit
    for name,key,kinds,_ in RATINGS:
        if kind in kinds and any(params.get(key,{}).get(n,0)>0 for n in ('min','typ','max')):
            out[name] = [key]
    if 'I_sw_max_A' in out and library.topology(record.get('summary','')).endswith('controller'):
        del out['I_sw_max_A']                           # its switches are other parts
    if kind == 'ic' and 'f_bw_Hz' not in out:
        out.update({'f_bw_Hz':[k] for k in ('conversion_time_us','gain_bandwidth_MHz') if k in params})
    if 'bandwidth_load_kohm' in params:
        out['f_bw_ohm_Hz'] = ['bandwidth_kHz','bandwidth_load_kohm']
    if kind=='diode' and 'vf_V' in params:
        out['vf_V'] = ['vf_V']
    if kind in CONSUMERS and _consumes(params):
        out['I_supply_A'] = [k for k in ('supply_A','supply_min_A','supply_max_A') if k in params]
    if kind == 'inductor':
        winding = params.get('dcr_mohm', {})
        if winding.get('typ', 0) > 0:
            out['DCR_ohm'] = ['dcr_mohm']
        if winding.get('max', 0) > 0:
            out['DCR_max_ohm'] = ['dcr_mohm']
    return out


def _law(v0,i0,n,celsius=25):
    """The drop of a junction through (i0 A, v0 V) at another current: V = n VT ln(1 + I/Is)."""
    nvt = n*VT_PER_K*(273.15+celsius)
    return lambda i: nvt*log1p(i/i0*expm1(v0/nvt))


def _below(points,celsius):
    """The law that carries a curve on below its first point. n fits its lowest factor of three in current and stays between 1 (diffusion in a
    PN junction, emission over a Schottky barrier) and 2 (recombination in the depletion layer): no conduction of a junction lies outside, so a
    steeper start is series resistance and a flatter one a reading error."""
    (i0,v0),end = points[0],min(3*points[0][0],points[-1][0])
    want = library.interpolate(dict(curves=dict(c=dict(points=points))),'c',end,logx=True)
    lo,hi = 1.,2.
    for _ in range(40):
        n = (lo+hi)/2
        lo,hi = (n,hi) if _law(v0,i0,n,celsius)(end)<want else (lo,n)
    return _law(v0,i0,(lo+hi)/2,celsius)


def _printed_A(record):
    """The current the printed drop holds at (A), or None."""
    at = _IF.search(record['params']['vf_V'].get('cond',''))
    return float(at[1])*(1e-3 if at[2] else 1) if at else None


def _slope(points,celsius):
    """V per e-fold of current by which a curve goes on above its end: that of its last factor of three, at least kT/q. A lower estimate: the junction
    adds the same for every e-fold, its series resistance ever more."""
    i,v = points[-1]
    start = max(points[0][0],i/3)
    if start>=i:
        return VT_PER_K*(273.15+celsius)
    return max(VT_PER_K*(273.15+celsius),(v-library.interpolate(dict(curves=dict(c=dict(points=points))),'c',start,logx=True))/log(i/start))


def _drop(record,name,i):
    """The drop of a curve at i: logarithmic in the current between its points, _below its first one, on at its last _slope above its end. A typical
    drop printed above the end of the typical curve is one more point."""
    pts,celsius,at = record['curves'][name]['points'],int((_AT_C.match(name) or [0,0])[1] or 25),_printed_A(record)
    if i<pts[0][0]:
        return _below(pts,celsius)(i)
    end,typ = pts[-1],record['params']['vf_V'].get('typ')
    if i<=end[0]:
        return library.interpolate(record,name,i,logx=True)
    if name=='vf_vs_if' and at and typ and at>end[0] and typ>end[1]:
        if i<=at:
            return end[1]+(typ-end[1])*log(i/end[0])/log(at/end[0])
        end = at,typ
    return end[1]+_slope(pts,celsius)*log(i/end[0])


def _curve(record):
    """The name of the curve the typical drop is read from, or None."""
    return next((k for k in ('vf_vs_if','vf_max_vs_if') if k in record.get('curves',{})),None)


def _excess(record):
    """(what the curve reads above the printed maximum at the printed current (V, 0 when it keeps it), that current)."""
    curve,at,top = _curve(record),_printed_A(record),record['params']['vf_V'].get('max')
    return (max(0.,_drop(record,curve,at)-top),at) if curve and at and top else (0.,at)


def _reading(record,name,v):
    """How far off a curve may be read (V), as its record states it: in mV, else in % of the value v; 0 where it does not."""
    said = record['curves'][name].get('uncertainty','')
    m = re.search(r'([\d.]+) (mV|%)',said)
    return float(m[1])*(1e-3 if m[2]=='mV' else v/100) if m else 0.


def _kept(v,i,excess,at,top):
    """(lowest, highest) drop at i of a part that keeps its printed maximum `top` at the current `at`, where its curve reads v at i and
    `excess` too much at `at`. A maker draws one curve for several voltage grades; the lower grade drops less by its junction (a lower barrier: a
    larger I_s, the same voltage less at every current) or by its resistance (a thinner layer: in proportion to the current), and the record does not
    say which. Above `at` it drops no less than the maximum there."""
    vt = VT_PER_K*298.15
    junction = vt*log1p(expm1(v/vt)*exp(-excess/vt))
    resistance = v-excess*i/at if i<at else max(v-excess*i/at,min(top,junction))
    return min(junction,resistance),max(junction,resistance)


def forward_V(record,amps=None):
    """A diode's forward drop [lowest, typical, highest], or one number, at a forward current (A; None: the one its printed drop holds at).

    typical   the typical curve at 25 C, else the curve of the maximum, else the printed typical drop, else the printed maximum
    lowest    the lowest of the curves from 25 C up: a warm junction drops less
    highest   the curve of the maximum, else the typical curve raised by what the printed maximum lies above it at the printed current

    The printed maximum is the maker's promise: a curve that reads more at its current is lowered to it (_kept), and the typical drop is the middle of
    what that leaves open. Without a curve, below the printed current: the printed drops fall as the junction law with n = 1, the least any junction
    falls and so an upper estimate, the lowest one with n = 2; above it they are held: too low."""
    printed,curves,at,curve = record['params']['vf_V'],record.get('curves',{}),_printed_A(record),_curve(record)
    i = amps or at
    warm = [_drop(record,k,i) for k in curves if _AT_C.match(k) and int(_AT_C.match(k)[1] or 25)>=25] if i else []
    typ = _drop(record,curve,i) if i and curve else None
    top,(excess,_) = printed.get('max',typ),_excess(record)
    if excess and typ is not None:
        lo,hi = _kept(typ,i,excess,at,top)
        warm = [_kept(v,i,excess,at,top)[0] for v in warm]
        return x if (x := (lo+hi)/2)==min([lo,*warm])==hi else [min([lo,*warm]),x,hi]
    if amps is None or typ is None:
        typ = printed.get('typ',typ or printed.get('max',printed.get('min')))
    top = printed.get('max',typ)
    most = next((k for k in ('vf_max_vs_if','vf_max_vs_if_25C') if k in curves),None)
    if amps and most:
        top = _drop(record,most,amps)
    elif amps and at and curve:
        top += _drop(record,curve,amps)-_drop(record,curve,at)
    elif amps and at and amps<at:
        warm.append(_law(typ,at,2)(amps))
        typ,top = _law(typ,at,1)(amps),_law(top,at,1)(amps)
    lo,hi = min([typ,*warm]),max([typ,top,*warm])
    return typ if lo==hi else [lo,typ,hi]


def _outside(record,amps):
    """What forward_V assumes where its record does not reach the current or contradicts itself, for the fact's source; '' where it assumes nothing."""
    if not amps:
        return ''
    (excess,at),curve,said = _excess(record),_curve(record),''
    if curve:
        first,last = (record['curves'][curve]['points'][k][0] for k in (0,-1))
        if excess>_reading(record,curve,excess+record['params']['vf_V'].get('max',0)):
            top = record['params']['vf_V']['max']
            said = f" ASSUMED: the curve reads {top+excess:.3g} V at {at:.3g} A, above the part's own maximum of {top:.3g} V; it is lowered to that, " + \
                "the lowest value by the same voltage at every current (a lower barrier), the highest in proportion to the current (less resistance)."
        if amps<first:
            said += f" ASSUMED: the curve starts at {first:.3g} A; the drop at {amps:.3g} A follows the junction's exponential law from there."
        elif amps/last-1<.01:
            pass
        elif at and at>last and 'typ' in record['params']['vf_V'] and amps<=at:
            said += f" ASSUMED: the curve ends at {last:.3g} A; the drop at {amps:.3g} A is read between its end and the one printed at {at:.3g} A." * (amps<at)
        else:
            said += f" ASSUMED: the curve ends at {last:.3g} A; the drop at {amps:.3g} A goes on at its last slope, a lower estimate: the series resistance steepens it."
        return said
    if at and abs(amps/at-1)<.01:
        return ''
    if at and amps<at:
        return f" ASSUMED: no curve; the drop at {amps:.3g} A follows the junction's exponential law from the one printed at {at:.3g} A, an upper estimate."
    return f" ASSUMED: no curve; the drop printed at {f'{at:.3g} A' if at else 'an unstated current'} is taken at {amps:.3g} A" + \
        (', which is too low.' if at else '.')


def _remarks(record):
    """What the record itself says of its forward curve against its printed limits, for the fact's source."""
    return ''.join(f' The record says: {n}' for n in record.get('notes',[]) if _LIMITS.search(n))


def facts(record,amps=None):
    """{name: number, [lo, hi] or [lo, typ, hi]} for the evaluator; {} when the record holds nothing it reads. amps: the forward current of a
    diode, for its drop."""
    params,out = record.get('params',{}),{}
    scale = {name:x for name,_,x,_ in SPANS}
    order = {name:o for name,_,_,o in RATINGS}
    for name,keys in _sources(record).items():
        if keys == ['conversion_time_us']:               # a converter that averages its input over the conversion
            v = _span([params[keys[0]]])
            v = [_si(AVERAGE_BW/x,1e6) for x in (reversed(v) if isinstance(v,list) else (v,))]
            out[name] = v if len(v)>1 else v[0]
        elif name == 'f_bw_ohm_Hz':                      # the widest at the smallest resistor, the narrowest at the largest
            f,r = (params[k] for k in keys)
            v = sorted({_si(f['max']*r['min'],1e6),_si(f['min']*r['max'],1e6)})
            out[name] = v if len(v)>1 else v[0]
        elif keys == ['gain_bandwidth_MHz']:             # an op-amp's closed loop at a gain of 1
            v = _span([params[keys[0]]])
            out[name] = [_si(x,1e6) for x in v] if isinstance(v,list) else _si(v,1e6)
        elif name in scale:
            v = _span([params[k] for k in keys],name!='f_sw_Hz' or len(keys)==1)      # no clock mode is the typical one
            if name=='cj_F':
                curve = [q[1] for q in (record.get('curves',{}).get('cj_vs_vr') or {}).get('points',[]) if q[0]>=1]
                v = _span([*[params[k] for k in keys],*[dict(typ=y) for y in curve]])
            out[name] = [_si(x,scale[name]) for x in v] if isinstance(v,list) else _si(v,scale[name])
        elif name == 'DCR_max_ohm':
            out[name] = _si(params['dcr_mohm']['max'], 1e-3)
        elif name == 'DCR_ohm':
            v = _span([params['dcr_mohm']])
            out[name] = [_si(x,1e-3) for x in v] if isinstance(v,list) else _si(v,1e-3)
        elif name in order:
            out[name] = next(params[keys[0]][n] for n in order[name] if params[keys[0]].get(n,0)>0)
        elif name=='vf_V':
            out[name] = forward_V(record,amps)
        elif params['supply_A'].get('type')==DESIGN_RANGE:
            out[name] = [params.get('supply_min_A',params['supply_A']).get('typ') or params['supply_A']['min'],params['supply_A']['max']]
        else:
            if params['supply_A'].get('type')==CHIP_MAX and not params['supply_A'].get('typ'):
                out[name] = [params['supply_min_A']['typ'],params['supply_A']['max']]
                continue
            printed,most = params['supply_A'].get('typ'),params['supply_A'].get('max')
            typ = printed or _si(most,share(record)[0])
            quiet,top = params.get('supply_min_A',{}),params.get('supply_max_A',{})
            low = quiet.get('typ') or _si(quiet.get('max',0),share(record)[0])
            limit,busiest = top.get('max'),top.get('typ')
            out[name] = [low if low and 0<low<=typ else typ/3,typ,
                         limit if limit and typ<=limit else busiest if busiest and typ<=busiest else
                         3*typ if printed else most]
    return out


def _group(record):
    """The parts whose sheets print typical and maximum alike: those of one function, else of one class."""
    if record.get('class')=='mcu' and _CLASSIC_AVR.match(record.get('mpn','')):
        return 'classic AVR'
    return record.get('function') or record.get('class')


def share(record):
    """(assumed typical over maximum supply current, the group it is the median of) for a record that prints a maximum alone."""
    g = _group(record)
    g = g if g in TYP_OF_MAX else OTHER
    return TYP_OF_MAX[g][0],g


# what a condition may say of a maximum without naming another state: a remark in brackets, uA/MHz x MHz, the temperature
_ASIDE = [re.compile(x) for x in (r'\([^()]*\)',r'[\d.]+ ?ua/mhz x [\d.]+ ?mhz',r'\bover [^,;:]*temperature( range)?',r'\bfull temperature range',
                                  r'(\b(ta|tj|tamb)\b *=? *|\bup to )?[-+]?\d+((\.\.| to )[-+]?\d+)? ?c\b',r'[\d.]+ [mun]?a (typ|max)\b( x \d+)?')]
_QUOTED = re.compile(r':? *\(?\b(?:typ|max)\b[^a-z]*[\d.]+ *[mun]?a\b')         # the state ends at its first quoted current


def _state(cond):
    """The words and numbers that name the operating state in a `cond`."""
    text = re.sub(r'(typ|max)(ical|imum)',r'\1',cond.lower())
    for x in _ASIDE:
        text = x.sub(' ',text)
    text = re.sub(r'\bv(cc|dd)\w*','vcc',re.sub(r'(?<=\d)(?=[a-z])',' ',_QUOTED.split(text)[0]))
    return {f'{float(x):g}' if x[0].isdigit() else x for x in re.findall(r'[a-z_]\w*|\d+(?:\.\d+)?',text)}-\
        {'typ','max','value','values','the','of','at','and','a'}


def same_state(a,b):
    """True when the `cond` texts of a typical and a maximum current name one operating state: neither says something that the
    other contradicts, so the words of one are among those of the other. Temperature and the word maximum are no difference."""
    a,b = _state(a),_state(b)
    if 'same' in b:
        return b-{'same','condition','conditions','state','mode','row','line'}<=a
    return bool(a) and a==b or (a<b or b<a) and bool(min(a,b,key=len)-{'supply','current'})


def typ_of_max(records,own=None):
    """TYP_OF_MAX of these records: parts whose sheet prints a typical and a maximum supply current of the same operating state.
    `own`: the groups that have a share of their own, else those of at least PAIRS_MIN parts."""
    groups = {}
    for r in records:
        p = r['params']
        a = p.get('supply_A',{})
        top = a if 'max' in a else p.get('supply_max_A',{})
        if r['class'] in CONSUMERS and a.get('typ') and top.get('max') and 'computed' not in (a.get('method'),top.get('method')) \
                and top.get('type')!=CHIP_MAX and (top is a or same_state(a['cond'],top['cond'])):
            groups.setdefault(_group(r),[]).append(a['typ']/top['max'])
    if own is None:
        own = {g for g,v in groups.items() if len(v)>=PAIRS_MIN and g!='ic'}
    rest = [x for g,v in groups.items() if g not in own for x in v]
    out = {}
    for g,v in ({OTHER:rest}|{g:groups[g] for g in sorted(own) if g in groups}).items():
        if len(v)>1:
            q = quantiles(v,n=4,method='inclusive')
            out[g] = (round(q[1],2),len(v),round(q[0],2),round(q[2],2))
    return out


def moved_shares(records):
    """{group: (median in TYP_OF_MAX, median of these records)} where the two differ by more than SHARE_TOLERANCE and by more than
    half the group's quartile range: within that spread another choice of sheets gives the same answer."""
    now = typ_of_max(records,set(TYP_OF_MAX)-{OTHER})
    return {g:(x,now[g][0] if g in now else None) for g,(x,_,lo,hi) in TYP_OF_MAX.items()
            if g not in now or abs(now[g][0]-x)>max(SHARE_TOLERANCE,(hi-lo)/2)}


def doubts(record,keys):
    """The record's ambiguities about any of these record names, as one text ('' when there is none). Where only a curve of the
    maker's model contradicts the sheet, the sheet's value is not in doubt, and the text says so."""
    def left_out(a):
        curve = record.get('curves',{}).get(a['keys'][0],{})
        return a['kind']=='model' and curve.get('table_check',{}).get('result')=='contradicts'
    return ' '.join(f"The data sheet's value holds; model curve left out: {a['says']}" if left_out(a) else f"AMBIGUOUS ({a['kind']}): {a['says']} Used: {a['used']}"
                    for a in record.get('ambiguities',[]) if set(a['keys'])&set(keys))


def _basis(record):
    x,g = share(record)
    _,n,lo,hi = TYP_OF_MAX[g]
    return f"{x} of it, the median for {g} ({n} sheets that print both for one state, quartiles {lo} and {hi})"


def sources(record,amps=None):
    """{fact: one line naming the document, the place of the values, and what is ambiguous or assumed about them}. amps: as for facts."""
    out = {}
    for name,keys in _sources(record).items():
        p = record['params'][keys[0]]
        if name=='I_supply_A' and p.get('type')==DESIGN_RANGE:
            said = {k:record['params'][k] for k in keys}
            urls = dict.fromkeys(next(x['url'] for x in record['sources'] if x['id']==v['src']) for v in said.values())
            out[name] = (f"{record['manufacturer']} {record['mpn']} {' and '.join(urls)} ("+'; '.join(f"{k} {v['loc']}: {v['cond']}" for k,v in said.items())+
                         '). RANGE: the current depends on the design loaded into the part; no nominal value is published.'+
                         ' '*bool(d := doubts(record,keys))+d)
            continue
        s = next(x for x in record['sources'] if x['id']==p['src'])
        out[name] = (f"{record['manufacturer']} {record['mpn']} {s['kind']} {s['url']} (" +
                     '; '.join(f"{k} {record['params'][k]['loc']}" for k in keys)+')'+
                     ' AMBIGUOUS (setting): a part on the board sets the clock; this is the range it can be set to.'*(keys==['clock_range_kHz'])+
                     f' ASSUMED (typical): the sheet prints only a maximum; the nominal value is {_basis(record)}.'*(name=='I_supply_A' and not p.get('typ') and p.get('type')!=CHIP_MAX)+
                     ' The sheet prints no current of running code, only the greatest one of the chip: no nominal value is assumed.'*
                     (name=='I_supply_A' and not p.get('typ') and p.get('type')==CHIP_MAX)+
                     f' ASSUMED (quiet state): the sheet prints only a maximum; the low end is {_basis(record)}.'*
                     (name=='I_supply_A' and 'supply_min_A' in keys and not record['params']['supply_min_A'].get('typ'))+
                     ' '*bool(d := doubts(record,keys))+d+(_outside(record,amps)+_remarks(record) if name=='vf_V' else ''))
    return out


def records(root=ROOT):
    """{path: board record}: those without a `library` entry (written by hand) first, then by file name. The first of two
    equally good matches wins (haslam.excite.beliefs.best_match)."""
    recs = {p:library.load(p) for p in sorted(Path(root).glob('*.json'),key=lambda p:p.name)}
    return dict(sorted(recs.items(),key=lambda x:'library' in x[1]))


@lru_cache(maxsize=4)
def table(root=ROOT):
    """The board records as ({class, match, mpn, data, source, sources, record}, ...). Read once per process: do not change it.
    A record that gives the evaluator nothing stays in, with empty data: it still names its part, so that a broader pattern of a
    sister part does not answer for it."""
    return tuple({'class':r['class']}|dict(match=r['match'],mpn=r['mpn'],data=d,source='; '.join(dict.fromkeys(s.values())),sources=s,record=r)
                 for r in records(root).values() for d,s in ((facts(r),sources(r)),))


@lru_cache(maxsize=512)
def entry(name):
    """The entry of table() of one board record, by its file name: the record that lookuptable.candidates and its pattern chose."""
    r = library.load(ROOT/f'{name}.json')
    s = sources(r)
    return {'class':r['class']}|dict(match=r['match'],mpn=r['mpn'],data=facts(r),source='; '.join(dict.fromkeys(s.values())),sources=s,record=r)


@lru_cache(maxsize=2)
def sense_bandwidth(monitor=False):
    """(typ, lo, hi, n) of the input bandwidth (Hz) over the recorded current-sense amplifiers, or over the power monitors, which
    average over a conversion: the median of their typical values, the least and the largest. For such a part that no record
    names. An amplifier whose bandwidth the board's load resistor sets is no example of another's."""
    from haslam.intent.facts import interval
    key = 'conversion_time_us' if monitor else 'bandwidth_kHz'
    v = [interval(facts(r)['f_bw_Hz'],r['mpn']) for r in records().values()
         if r['class']=='ic' and key in r['params'] and 'bandwidth_load_kohm' not in r['params']]
    return median(x[0] for x in v),min(x[1] for x in v),max(x[2] for x in v),len(v)


def plain(name):
    """A part number as compared: capital letters and digits only."""
    return re.sub(r'[^A-Z0-9]','',name.upper())


def _words(text):
    """The words of a board's text that may be part numbers, in its order: of two names of one length the first counts, in every run."""
    return [w for t in re.split(r'[\s:,;()]+',text or '') for w in map(plain,(t,*t.split('_'))) if w]


@lru_cache(maxsize=8)
def _files(kind):
    return {plain(p.stem):p for p in (library.ROOT/kind).glob('*.json')}


def _fits(text,kinds):
    """The paths of the full records that a board's text may name, the best first: [those of one whole part number], then for each word that
    may be a part number, the longest first, [those whose part number it starts]."""
    at = {n:p for k in kinds for n,p in _files(k).items()}
    words = sorted(dict.fromkeys(_words(text)),key=len,reverse=True)
    yield from ([at[w]] for w in words if w in at)
    for w in words:
        if len(w)>=FAMILY_MIN and re.search(r'[A-Z]',w) and re.search(r'\d',w):
            hits = [p for n,p in at.items() if n.startswith(w) and not (len(n)>len(w) and w[-1].isdigit() and n[len(w)].isdigit())]
            if hits:
                yield hits


@lru_cache(maxsize=512)
def record(text,kinds,same=None):
    """The full record (haslam.part/1, any class of `kinds`) whose whole part number a board's text holds, else the only one whose
    part number it starts; None when none or several fit. same: a function of a record; when it gives one and the same answer for
    every record that fits (the packages of one part), the first of them is the record."""
    hits = next(_fits(text,kinds),())
    one = len(hits)==1 or len(hits)>1 and same and (a := same(library.load(hits[0]))) is not None and all(same(library.load(p))==a for p in hits[1:])
    return library.load(hits[0]) if one else None


@lru_cache(maxsize=512)
def alike(text,kinds,use):
    """The full records that a board's text may name and that `use` can answer for: the one with the whole part number, else all whose part
    number the text starts (its packages, reels and makers); () when there is none. A record without the fact asked for does not hide its
    relatives' answer."""
    return next((tuple(r) for hits in _fits(text,kinds) if (r := [x for x in map(library.load,hits) if use(x)])),())


def before_comma(paths):
    """{plain part number: path} of the numbers that end in an ordering code behind a comma (BSH103,215 on a reel; TCR2EF25,LM(CT), by what stands
    before it: a board names the part so. Not where that is a record's own number (2N7002), or that of two."""
    own,at = {plain(p.stem) for p in paths},{}
    for p in paths:
        if ',' in p.stem:
            at.setdefault(plain(p.stem.split(',')[0]),[]).append(p)
    return {n:ps[0] for n,ps in at.items() if len(ps)==1 and n not in own}


@lru_cache(maxsize=1)
def _names():
    """(sorted plain part numbers, {plain part number: path}) of the full records the evaluator can use, in the second also the numbers without their
    ordering code (before_comma). File names only: no record is opened."""
    paths = [p for kind in FULL_CLASSES for p in (library.ROOT/kind).glob('*.json')]
    at = {plain(p.stem):p for p in paths}
    return sorted(at),at|before_comma(paths)


@lru_cache(maxsize=1)
def _passive_names():
    # Unlike controller families, a passive prefix says nothing about
    # its value. Preserve punctuation and reject ambiguous identities.
    paths = {}
    for kind in ('inductor', 'capacitor'):
        for path in (library.ROOT / kind).glob('*.json'):
            key = path.stem.upper()
            paths[key] = None if key in paths else path
    return paths


def _digit_numbers(groups):
    """The numbers that neighbouring groups of digits can be together, of the length of an order number ('744 393 465 100 0805')."""
    d = re.findall(r'\d+',groups)
    return [n for i in range(len(d)) for j in range(i+1,min(len(d),i+6)+1) if len(n := ''.join(d[i:j]))>=8]


def spelled_numbers(text):
    """The order numbers of digits only that a text can hold: they have no punctuation to preserve (Wurth prints 744 393 465 100, boards write
    WE-744393465100 and WE_744393465100)."""
    return [n for w in re.findall(r'(?<![0-9.])\d+(?:[ .\-]\d+)*(?![0-9.])', text or '') for n in _digit_numbers(w)]


@lru_cache(maxsize=4096)
def passive_path(text):
    names = _passive_names()
    words = re.split(r'[\s:,;()]+', (text or '').upper())
    words += spelled_numbers(text)
    matches = {names[w] for w in words if w in names}
    return matches.pop() if len(matches) == 1 else None


@lru_cache(maxsize=4096)
def full(text,slash=True):
    """(paths of the full records a text names, True when it holds the whole part number of one, the word that names them). The longest name in the text
    wins, the first of equally long ones; a text that only starts part numbers must cover FAMILY_MIN characters and not stop inside a number
    (TPS6213 does not name TPS62130). Where no word names one, part numbers on both sides of a slash are alternatives (`slash`): the paths of all."""
    passive = passive_path(text)
    if passive:
        return (passive,), True, plain(passive.stem)
    tokens = re.split(r'[\s:,;()]+',text or '')
    tokens += [t for t in (text or '').split() if ',' in t and plain(t) in _names()[1]]           # with its ordering code: 2N7002,215 is one maker's
    found = _named(tokens,'_')
    if found[0] or not slash:
        return found
    for t in tokens:                        # '1N5819/SS14': either may be fitted
        if '/' in t and plain(t) not in _names()[1]:
            hits = {h[2]:h for h in (_named([p]) for p in t.split('/')) if h[0]}
            if len({p for h in hits.values() for p in h[0]})>max((len(h[0]) for h in hits.values()),default=0) and \
                    len({p.parent.name for h in hits.values() for p in h[0]})==1:
                return tuple(dict.fromkeys(p for h in hits.values() for p in h[0])),False,'/'.join(hits)
    return _named(tokens)


def _named(tokens,within='[_/]'):
    names,at = _names()
    words = [w for t in tokens for w in map(plain,(t,*re.split(within,t))) if w]
    words += [w[:-1]+'R' for w in words if len(w)>=8 and w[-1]=='T' and w not in at]      # TI: the small reel (T) of the same part (R)
    words = list(dict.fromkeys(words))      # in the order of the text: of two names of one length the first counts, in every run
    exact = max((w for w in words if w in at),key=len,default=None)
    if exact:
        return (at[exact],),True,exact
    for w in sorted(words,key=len,reverse=True):
        if len(w)<FAMILY_MIN or not re.search(r'[A-Z]',w) or not re.search(r'\d',w):
            continue
        hits = []
        for n in names[bisect_left(names,w):]:
            if not n.startswith(w):
                break
            if not (w[-1].isdigit() and n[len(w)].isdigit()):
                hits.append(at[n])
        if hits and len({p.parent.name for p in hits})==1:
            return tuple(hits),False,w
    return (),False,''


@lru_cache(maxsize=128)
def _record(path):
    return library.load(path)


def capacitor(text):
    """Exact capacitor record for bias curves, or None. Treat the result as read-only."""
    path = passive_path(text)
    if path and path.parent.name == 'capacitor':
        return _record(path)


@lru_cache(maxsize=512)
def _read(path,amps=None):
    r = _record(path)
    return r['mpn'],facts(r,amps),sources(r,amps),r.get('manufacturer','')


def diode_kind(record):
    """What a diode record's part is: 'Schottky', 'PN', or 'SiC Schottky' of silicon carbide, which drops over a volt. It is what the first statement of the
    summary calls the part: the rest compares it with others (an ultrafast rectifier 'above the Schottky voltage range')."""
    if re.search(r'\bSiC\b|silicon carbide',f"{record['summary']} {record.get('family')}",re.I):
        return 'SiC Schottky'
    return 'Schottky' if re.search(r'schottky|barrier|\bsbr',re.split(r'[;.] ',record['summary'])[0],re.I) else 'PN'


@lru_cache(maxsize=1)
def _diodes():
    """One dict per full diode record: kind (diode_kind), A and V (its average current and
    reverse voltage ratings, or None), maker (by), name and type (without the ordering code behind a comma: BAT85,133), packages, path."""
    out = []
    for path in sorted((library.ROOT/'diode').glob('*.json')):
        r = _record(path)
        rated = lambda k: (p := r['params'].get(k,{})).get('max',p.get('typ',p.get('min')))
        names = re.split(r'[\s(),]+',r.get('package',{}).get('name',''))
        out.append(dict(kind=diode_kind(r),A=rated('if_avg_A'),V=rated('vrrm_V'),by=r['manufacturer'],name=plain(r['mpn']),type=plain(r['mpn'].split(',')[0]),
                        packages={plain(n) for k,n in enumerate(names) if k==0 or re.search(r'\d',n)},path=path))
    return out


def stated(text):
    """The {V, A, packages} that a text states of a diode ('60V 1A Schottky, SMA'): its first voltage and current, and its words (SOD-123-hand: also
    SOD-123)."""
    one = lambda unit: next((float(x)*(1e-3 if m else 1) for x,m in re.findall(rf'(?<![\w.])(\d+(?:\.\d+)?) ?(m?){unit}\b',text or '')),None)
    words = re.split(r'[\s:_,;()/]+',text or '')
    return dict(V=one('V'),A=one('A'),packages=frozenset(map(plain,words+[w.rsplit('-',1)[0] for w in words])))


@lru_cache(maxsize=512)
def kind_V(kind,amps=None,V=None,A=None,packages=frozenset()):
    """(typical, lowest, highest forward drop, number of records, what they share) of a diode known by its kind only, Schottky or PN, at the current
    it carries: over the records with the stated ratings and package (each kept to where any record has it), rated for that current (the largest
    ones where none is). The typical one is the median of the different typical drops. The catalogue's ratings come in steps and the drop of the
    part chosen does not: between two of them the values go over, in the logarithm of the current, from the records of the lower to those of the upper."""
    rows,shared = [d for d in _diodes() if d['kind']==kind and d['A']],[]
    for says,fits in ((f'{V:g} V' if V else '',lambda d: d['V']==V),(f'{A:g} A' if A else '',lambda d: d['A']==A),('the package',lambda d: d['packages']&packages)):
        if says and (hit := [d for d in rows if fits(d)]):
            rows,shared = hit,shared+[says]
    steps = sorted({d['A'] for d in rows})
    k = min(max(bisect_right(steps,amps or 0)-1,0),len(steps)-1)
    def over(rating):
        v = [x if isinstance(x,list) else [x]*3 for x in (forward_V(_record(d['path']),amps) for d in rows if d['A']>=rating)]
        return median(sorted({x[1] for x in v})),min(x[0] for x in v),max(x[2] for x in v)
    out = over(steps[k])
    if amps and k+1<len(steps) and amps>steps[k]:
        t = log(amps/steps[k])/log(steps[k+1]/steps[k])
        out = tuple(a+t*(b-a) for a,b in zip(out,over(steps[k+1])))
    return (*out,sum(d['A']>=steps[k] for d in rows),', '.join(shared))


@lru_cache(maxsize=512)
def moved_V(kind,share):
    """(typical, low, high, number of records) of a diode's forward drop at `share` of its rated current over the one at that current: the median and the
    middle 90 % of what the measured curves of the records of that kind give. (1, 1, 1, 0) at the rated current; None without a curve."""
    if share==1:
        return 1.,1.,1.,0
    typ = lambda r,i: x[1] if isinstance(x := forward_V(r,i),list) else x
    v = [typ(r,share*d['A'])/typ(r,d['A']) for d in _diodes() if d['kind']==kind and d['A'] and _curve(r := _record(d['path']))]
    if len(v)<2:
        return None
    q = quantiles(v,n=20,method='inclusive')
    return median(v),q[0],q[-1],len(v)


def _called(maker):
    """The names a maker goes by, plain: what stands before the brackets, and each name in them ('MDD (Microdiode Semiconductor)', 'Jiangsu
    Changjiang Electronics Technology (JCET / CJ)'). A place in front of a name is not the name."""
    parts = [re.sub(r'^\W*(?:(?:'+'|'.join(_PLACES)+r')\b\W*)+','',p,flags=re.I) for p in re.split(r'[()/,]',maker or '')]
    return [p.strip() for p in parts if plain(p)]


def _by(maker,record_maker):
    """Do two texts name one maker? Some name of the first starts with the first word of a name of the second; an abbreviation (CJ, MDD) must be a whole word."""
    firsts = {plain(n.split()[0]) for n in _called(record_maker)}
    return any(plain(n).startswith(f) if len(f)>3 else plain(re.split(r'[\W_]+',n)[0])==f for n in _called(maker) for f in firsts if f)


def _of_type(word,paths,maker='',text=''):
    """(paths, what they share, why they are several or '') of the records a diode's type number can mean, or None where the text names one maker's part: an
    ordering code of a record (a second number after the type: SS34-E3/57T, or behind a comma: PMEG4030ER,115), or a board that names the maker of
    the record. Any maker can sell a type number (SS14, 1N4007, LL4148), and the library knows only whose records it holds: the answer is over the
    records of that type where they are from several makers, else over those of its kind and ratings."""
    m = _TYPE.match(word)
    if not m:
        return None
    code = next((c for t in re.split(r'[\s:;()]+',text or '') for t,_,c in [t.partition(',')] if plain(t)==word and re.fullmatch(r'\d{3}',c)),'')
    mine = [d for d in _diodes() if d['path'] in paths]
    coded = any(d['type']!=d['name']==word for d in mine)       # the whole number, its code included (BAT85,133)
    if (code or re.search(r'\d',word[m.end():])) and any(d['name'].startswith(word+code) for d in mine) or coded or maker and any(_by(maker,d['by']) for d in mine):
        return None
    same = [d for d in _diodes() if (t := _TYPE.match(d['type'])) and t[0]==m[0]]
    if maker and (his := [d for d in same if _by(maker,d['by'])]):
        return tuple(d['path'] for d in his),f'that type by {maker}, whom the board names',''
    makers = []
    for d in same:
        if not any(_by(d['by'],k) for k in makers):
            makers.append(d['by'])
    board = (f'the ordering code {word},{code} is of none of them' if code else f'the board names {maker}, who is not among them' if maker else
             'the board names no maker')
    if len(makers)>1:
        return tuple(d['path'] for d in same),'that type',f"{word} is a type number of which the library has records of {len(makers)} makers ({', '.join(makers)}), and {board}"
    rated = {(d['kind'],d['V'],d['A']) for d in mine}
    return (tuple(d['path'] for d in _diodes() if (d['kind'],d['V'],d['A']) in rated),
            'its ratings ('+', '.join(f'{v:g} V {a:g} A' for _,v,a in sorted(rated,key=str) if v and a)+')',
            f"{word} is a type number of which the library has records of one maker only ({makers[0]}); it does not know whether others sell it, and {board}")


@lru_cache(maxsize=512)
def _curved(path):
    """Does the full record hold a diode's measured forward curve?"""
    return bool({'vf_vs_if','vf_max_vs_if'}&set(_record(path).get('curves',{})))


def _join(values):
    """The range over several records' values of one fact. Its typical value is the geometric mean of the records' own typical values (a record
    without one counts with the middle of its range): the middle of the joint range can lie outside all of them."""
    middle = lambda x: sqrt(x[0]*x[-1]) if x[0]>0 else (x[0]+x[-1])/2
    three = [(v[0],v[1] if len(v)==3 else middle(v),v[-1]) if isinstance(v,(list,tuple)) else (v,v,v) for v in values]
    lo,hi,typ = min(v[0] for v in three),max(v[2] for v in three),sorted({v[1] for v in three})
    if lo==hi:
        return lo
    if len(typ)==1:
        return [lo,typ[0],hi]
    mean = exp(sum(log(v[1]) for v in three)/len(three)) if typ[0]>0 else sum(v[1] for v in three)/len(three)
    return [lo,hi] if isclose(mean,middle((lo,hi)),rel_tol=1e-9) else [lo,mean,hi]


def _spread(have):
    """'part value, ...' of several records' values, and the source of the first with what the others assume."""
    show = lambda x: [round(v,4) for v in x] if isinstance(x,list) else x
    return ', '.join(f'{m} {show(x)}' for m,x,_ in have)+'. '+have[0][2]+''.join(f' {m}: {s[s.index("ASSUMED"):]}' for m,_,s in have[1:] if 'ASSUMED' in s)


@lru_cache(maxsize=1)
def supplements():
    """Sourced scalar estimates pending full library review. Never override a library fact."""
    return json.loads(ROOT.with_name("converter_supplements.json").read_text())


def lookup(text,best,amps=None,maker='',*,supplement=None):
    """{fact: (value, source)} for a board's text; `best` is the entry of table() that names the text best, or None. amps: the forward current of
    a diode, for its drop (a board record has the printed one only). maker: whom the board names as the part's maker."""
    if amps and best and 'vf_V' in best['data']:
        best = dict(best,data=facts(best['record'],amps),sources=sources(best['record'],amps))
    paths,exact,word = full(text,not best)             # a board record that matches is no guess between alternatives
    out = {}
    if exact:
        _,data,src,_ = _read(paths[0],amps)
        out = {k:(v,src[k]) for k,v in data.items()}
    elif paths:
        family = [_read(p,amps) for p in paths]
        first = next((makers for start,makers in ORIGIN.items() if word.startswith(start)),None)
        if first and not any(maker.startswith(first) for *_,maker in family):
            family = []
        family = [x[:3] for x in family]
        whole = best and plain(best['mpn'])==word       # the board record is of the very part the text names: it comes first
        if whole:
            out = {k:(v,best['sources'][k]) for k,v in best['data'].items()}
            if amps and any(_curved(p) for p in paths):
                out.pop('vf_V',None)                    # its one printed drop says nothing of another current; a full record's curve does
        # else it is one more member of the family, unless the text says more than its pattern does (LMR16006X)
        wide = best and re.fullmatch(best['match'].replace('(?i)','').rstrip('$'),word,re.I)
        rows = family+([('board record '+best['match'],best['data'],best['sources'])] if wide else [])
        for k in dict.fromkeys(k for _,d,_ in family for k in d):
            if k in out:
                continue
            have = [(m,d[k],s[k]) for m,d,s in (family if k=='vf_V' and amps and any(_curved(p) for p in paths) else rows) if k in d]
            # one part counts once: its full record stands for its board record
            if wide and any(plain(m)==plain(best['mpn']) for m,_,_ in have[:len(family)]):
                have = [h for h in have if not h[0].startswith('board record ')]
            if all(x==have[0][1] for _,x,_ in have):
                out[k] = (have[0][1],have[0][2]+f' The board text says only {word}.')
            else:
                out[k] = (_join([x for _,x,_ in have]),'AMBIGUOUS (variant): the board text names '+('alternatives' if '/' in word else 'a family')+', not one part; range over '+
                          _spread(have))
    if 'vf_V' in out and paths and paths[0].parent.name=='diode':
        each = [(ps,_of_type(w,ps,maker,text)) for w in word.split('/') for ps in [tuple(p for p in paths if plain(p.stem).startswith(w))]]       # (alternatives: each a type of its own)
        if any(of for _,of in each):
            of = [of for _,of in each if of]
            why,all_ = '; '.join(dict.fromkeys(o[2] for o in of if o[2])),dict.fromkeys(p for ps,o in each for p in (o[0] if o else ps))
            have = [(m,d['vf_V'],s['vf_V']) for m,d,s,_ in (_read(p,amps) for p in sorted(all_,key=lambda p:p not in paths)) if 'vf_V' in d]
            out['vf_V'] = (_join([x for _,x,_ in have]),f'AMBIGUOUS (maker): {why}; range over '*bool(why)+f"the record{'s'*(len(have)>1)} of {' and '.join(dict.fromkeys(o[1] for o in of))}: "+_spread(have))
    for k,v in (best['data'] if best else {}).items():
        out.setdefault(k,(v,best['sources'][k]))
    if supplement:
        for key,value in supplement["data"].items():
            out.setdefault(key,(value,supplement["source"]))
    if 'I_out_max_A' in out:
        out.pop('I_sw_max_A',None)                      # the output rating is the tighter, published answer
    return out
