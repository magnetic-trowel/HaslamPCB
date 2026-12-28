# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a JFET record (class `jfet`): its operating point with a source resistor, over the spread of the type.

    python -m haslam.parts.jfet MPN --rs 470 [--rd 2200 --vdd 12]

    bias(record, rs_ohm)     # {'min'|'typ'|'max': dict(id_mA, vgs_V, gm_S, measured)}

The gate is at ground and the source on a resistor to ground. The current follows ID = IDSS (1 - VGS/VGS(off))^2, the square law of a junction
FET in saturation, with both numbers from the table: their low ends together, their typical values and their high ends, because a part with a
higher cut-off voltage also has a higher IDSS. An end that the sheet leaves out is left out here. The law is an estimate: a real part departs
from it (the drawn curve of a BF545B by up to a quarter), most of all near cut-off, and VGS(off) is measured at a small current, not at zero. The
current rises with both numbers, so the two ends bound it. The transconductance is gfs_S sqrt(ID / IDSS) where the sheet gives gfs_S of that end
at VGS 0 (`measured`), else that of the square law. Voltages are magnitudes for both channel types.
"""
import argparse
import sys
from math import sqrt

from . import library as partlib
from . import refuse


def point(idss_A,voff_V,rs_ohm):
    """(A, V, S): the current, the gate voltage and the transconductance of the square law with a source resistor."""
    # x = 1 - VGS/VGS(off) is the root in 0..1 of a x^2 + x - 1 = 0, a = IDSS RS / VGS(off)
    a = idss_A*rs_ohm/voff_V
    x = 2/(1+sqrt(1+4*a))
    return idss_A*x*x,voff_V*(1-x),2*idss_A/voff_V*x


def bias(record,rs_ohm):
    if rs_ohm<0:
        raise ValueError('a source resistor not below 0 ohm')
    idss,voff,gfs = (record['params'].get(k,{}) for k in ('idss_mA','vgs_off_V','gfs_S'))
    if 'VGS 0' not in gfs.get('cond',''):
        gfs = {}
    out = {}
    for end in 'min','typ','max':
        if end in idss and end in voff:
            i,v,g = point(idss[end]/1e3,voff[end],rs_ohm)
            if end in gfs:
                g = gfs[end]*sqrt(i*1e3/idss[end])
            out[end] = dict(id_mA=i*1e3,vgs_V=v,gm_S=g,measured=end in gfs)
    if not out:
        raise ValueError(f"{record['mpn']}: the record gives no IDSS and cut-off voltage of the same end")
    return out


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--rs',type=float,required=True,help='source resistor, ohm')
    ap.add_argument('--rd',type=float,help='drain resistor, ohm')
    ap.add_argument('--vdd',type=float,help='supply, V')
    a = ap.parse_args(argv)
    if (a.rd is None)!=(a.vdd is None) or (a.rd or 0)<0:
        raise ValueError('--rd and --vdd belong together, not below 0')
    r = partlib.load(partlib.ROOT/'jfet'/partlib.filename(a.mpn))
    if a.vdd is not None:
        refuse.within(r,'a supply',a.vdd,'vgd_max_V','V')
    for end,x in bias(r,a.rs).items():
        line = f"{end}: ID {x['id_mA']:.3g} mA, VGS {'-' if r['polarity']=='N' else '+'}{x['vgs_V']:.3g} V, gm {x['gm_S']*1e3:.3g} mS{' from gfs' if x['measured'] else ''}"
        if a.vdd is not None:
            left = a.vdd-x['id_mA']/1e3*(a.rd+a.rs)
            need = r['params']['vgs_off_V'][end]-x['vgs_V']
            if left<need:
                line += f'; not in saturation: {max(left,0):.3g} V across it, {need:.3g} V needed'
            else:
                line += f"; VDS {left:.3g} V, gain {x['gm_S']*a.rd:.3g} with the source bypassed, {x['gm_S']*a.rd/(1+x['gm_S']*a.rs):.3g} without"
        print(line)
    print('square law from IDSS and VGS(off) of the table: an estimate')


if __name__=='__main__':
    sys.exit(main())
