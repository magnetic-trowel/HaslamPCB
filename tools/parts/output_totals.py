# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The rated current of all outputs together (`iout_total_A`) of a converter with several: `iout_max_A` is one output's.

    python output_totals.py        writes it into the records of TOTALS

The currents are those that the sheet rates each output, as `iout_max_A` and its condition give them; partgen_switcher_more.py and
partgen_ti_switcher_more.py call `add` before they write a record."""
import re
import sys

import _haslam  # noqa: F401
from haslam.parts import library

# part number (a pattern) -> the rated current of each output, A
TOTALS = {r'ISL8022IRZ':(2,1.7),r'ISL8088IRZ':(.8,.8),r'ISL8203MIRZ':(3,3),r'ISL85033IRTZ':(3,3),r'LM26400YMH.*':(2,2),r'LM26420[XY](MH|SQ).*':(2,2),
          r'TPS5438[36]PWPR':(3,3),r'TPS54394(PWPR|RSAR)':(3,3),r'TPS6240[0-4]DRCR':(.4,.6),r'TPS62410DRCR':(.8,.8),r'TPS62420DRCR':(.6,1),
          r'TPS652(51RHA|61(-1)?RHB|63RHB)R':(3,2,2),r'TPS65262RHBR':(3,1,1),r'TPS65265RHBR':(5,3,2),r'TPS65270(PWPR|RGER)':(2,3),
          r'TPSM64404RCHR':(2,2),r'TPSM64406RCHR':(3,3)}


def add(rec):
    """The record with its `iout_total_A` after `iout_max_A`; as it is where TOTALS does not name it."""
    each = next((v for k,v in TOTALS.items() if re.fullmatch(k,rec['mpn'])),None)
    if each is None:
        return rec
    one = rec['params']['iout_max_A']
    if one.get('max')!=max(each):
        raise ValueError(f"{rec['mpn']}: the record rates an output {one.get('max')} A, not {max(each)} A")
    total = dict(max=round(float(sum(each)),6),cond='all outputs together: '+' + '.join(f'{x:g}' for x in each),src=one['src'],loc=one['loc'],method='computed')
    params = {}
    for k,v in rec['params'].items():
        if k!='iout_total_A':
            params[k] = v
        if k=='iout_max_A':
            params['iout_total_A'] = total
    return {**rec,'params':params}


def main():
    n = 0
    for path in sorted((library.ROOT/'controller').glob('*.json')):
        rec = library.load(path)
        new = add(rec)
        if new is not rec:
            library.write(path,new)
            n += 1
    print(n,'records')
    return n==0


if __name__=='__main__':
    sys.exit(main())
