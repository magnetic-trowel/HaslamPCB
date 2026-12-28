# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of Murata BLM and BLE chip beads whose reference sheets partgen_murata_bead.py does not describe (automotive grades SH1, SZ1,
TH1, TZ1, the 150 °C grades BH1, JH1 and BN1, and the BLM15H series).

    python partgen_murata_bead_more.py CACHE_DIR PART [PART ...] [--out records/ferrite_bead]

Same data and same record as partgen_murata_bead.py, which does the work: this file adds the sheets, reads their other rating columns
(an ESD rank at the end, one rated current, or the currents at 125 and 150 °C) and puts right what that program says of a 125 °C sheet.
"""
import argparse
import re
import sys
import urllib.error
from pathlib import Path

import partgen_murata_bead as base
from haslam.parts import library as partlib
from partgen_murata import Cache
from partgen_murata_bead import sig

S08,S06,S05 = (.8,.15),(.6,.15),(.5,.15)
SMALL,MID,LARGE = (.4,1.2,.5),(.7,2.0,.7),(1.2,2.4,1.25)        # reflow lands of the sizes 1005, 1608 and 2012
SHEETS = {                                                      # as in partgen_murata_bead.py, read off the drawings and land tables
    'ENFA0024':((1.0,.05),(.5,.05),{'S':(.5,.05)},SMALL,()),
    'ENFA0110':((3.2,.2),(2.5,.2),{'B':(2.0,.2)},(2.2,4.4,2.05),('',)),
    'QNFA9101':((1.6,.15),(.8,.15),{'S':S08,'T':S06},MID,('P','S','K')),
    'QNFA9103':((1.0,.05),(.5,.05),{'S':(.5,.05)},SMALL,('P',)),
    'QNFA9107':((1.6,.15),(.8,.15),{'S':S08,'T':S05},MID,()),
    'QNFA9114':((2.0,.2),(1.25,.2),{'S':(.85,.2)},LARGE,('PG','S')),
    'QNFA9115':((3.2,.2),(1.6,.2),{'S':(1.1,.2)},(2.0,4.3,1.8),('PG','SN')),
    'QNFA9118':((1.0,.05),(.5,.05),{'S':(.5,.05)},SMALL,('P','AX')),
    'QNFA9122':((1.6,.15),(.8,.15),{'S':S08,'T':S06,'SG T':S05},MID,('P','S','K')),
    'QNFA9124':((1.6,.15),(.8,.15),{'S':S08,'T':S05},MID,()),
    'QNFA9129':((1.6,.15),(.8,.15),{'B':S08,'J':S06},MID,('',)),
    'QNFA9131':((2.0,.2),(1.25,.2),{'B':(.85,.2)},LARGE,('PG','SP')),
    'QNFA9136':((1.0,.05),(.5,.05),{'S':(.5,.05)},SMALL,()),
    'QNFA9148':((3.2,.2),(1.6,.2),{'S':(1.6,.2)},(2.0,4.3,1.8),('',)),
    'QNFA9149':((3.2,.2),(1.6,.2),{'S':(1.6,.2)},(2.0,4.3,1.8),('',)),
    'QNFA9175':((3.2,.2),(2.5,.2),{'B':(2.0,.2)},(2.2,4.4,2.05),('',)),
}
# the current columns between the impedance and the two DC resistances: C at 85 °C, H at 125 °C, V at 150 °C, D one value with the
# derating diagram of the EG series, F one value without any derating
COLUMNS = {'ENFA0024':'F','ENFA0110':'HV','QNFA9107':'D','QNFA9124':'D','QNFA9129':'HV','QNFA9131':'CHV','QNFA9175':'HV'}
HOT = {'ENFA0110','QNFA9129','QNFA9131','QNFA9175'}             # -55 to +150 °C
RANK = set(SHEETS)-{'ENFA0024','ENFA0110'}                      # an ESD rank closes the row
AMPS = {'ENFA0110','QNFA9175'}                                  # rated in A and mohm, the others in mA and ohm
plain = base.sheet_row


def cells(part,code,pages):
    """(page, limits of |Z|, {column: A}, ohm, ohm after the tests, ESD rank or None) from the row of the part."""
    for page,text in enumerate(pages,1):
        m = re.search(rf'^ *{re.escape(part)}[A-Z] +(.*)$',text,re.M)
        if not m or not re.search(r'[±]|min|to',m[1]):
            continue
        rest = m[1].replace(',','')
        s = re.match(r'([\d.]+)±([\d.]+)(%?)|([\d.]+) ?min\.|([\d.]+) to ([\d.]+)',rest)
        if s[1]:
            d = float(s[1])*float(s[2])/100 if s[3] else float(s[2])
            z = dict(typ=float(s[1]),min=sig(float(s[1])-d),max=sig(float(s[1])+d))
        else:
            z = dict(min=float(s[4])) if s[4] else dict(min=float(s[5]),max=float(s[6]))
        toks = re.sub(r'\bFor\b.*?(?=\s\w+$|$)',' ',rest[s.end():]).split()
        rank = toks.pop() if code in RANK else None
        toks = [t for t in toks if re.fullmatch(r'-|[\d.]+',t)]
        cols = COLUMNS.get(code,'CH')
        unit = 1. if code in AMPS else 1e-3
        amps = {c:None if t=='-' else sig(float(t)*unit) for c,t in zip(cols,toks[-2-len(cols):-2],strict=True)}
        r0,r1 = (float(t)*(1e-3 if code in AMPS else 1.) for t in toks[-2:])
        return page,z,amps,r0,r1,rank
    raise ValueError(f'no ratings row for {part} on {code}')


def sheet_row(part,code,pages,row):
    if code not in SHEETS:
        return plain(part,code,pages,row)
    page,z,amps,r0,r1,_ = cells(part,code,pages)
    z.setdefault('typ',float(row['Z100']))
    if z['typ']!=float(row['Z100']):
        raise ValueError(f"impedance: list {row['Z100']}, sheet {z['typ']}")
    if 'D' in amps:
        cool,hot = base.DERATED[amps['D']*1e3]
    else:
        cool,hot = amps.get('C',amps.get('F')),amps.get('H')
    return page,z,cool,hot,r0,r1


class Sheets(Cache):
    """The cache; a 150 °C sheet reads as a 125 °C one and chapter 11.1 as 12.1, which is what the base program looks for (record puts both right)."""

    def text(self,name):
        pages = list(super().text(name))
        if name.split('_')[0] in SHEETS:
            pages[0] = pages[0].replace('+150°C','+125°C')
            pages = [re.sub(r'11\.1(\s+Land dimensions)',r'12.1\1',p) for p in pages]
        return pages


def record(part,cache):
    rec,fit = base.record(part,cache)
    ds = next(s for s in rec['sources'] if s['id']=='ds')
    name = ds['url'].split('/')[-1]
    code = name.split('_')[0]
    if code not in SHEETS:
        return rec,fit
    _,z,amps,_,_,rank = cells(part,code,Cache.text(cache,name+'.pdf'))
    P = rec['params']
    dcr = P['dcr_mohm']
    if dcr.get('typ',0)>dcr['max']:
        rec['notes'].insert(0,f"The list gives {dcr['typ']/1e3:g} ohm as the typical DC resistance, above the sheet's maximum of {dcr['max']:g} mohm; the list value is left out (its unit looks wrong).")
        del dcr['typ']
        dcr['loc'] = dcr['loc'].split(';')[0]
    if 'typ' not in z:
        P['impedance_100MHz_ohm']['cond'] += '; typical value from the list'
    if code in HOT:
        P['temperature_max_C']['max'] = 150.
        P['rated_current_150C_A'] = dict(P['rated_current_125C_A'],max=amps['V'],cond='DC, ambient temperature 150 °C')
        if amps.get('C') is None:
            P['rated_current_A']['cond'] = 'DC, ambient temperature up to 125 °C; the sheet derates it above'
    if 'F' in amps:
        P['rated_current_A']['cond'] = 'DC; the sheet states no ambient temperature and no derating'
    if rank:
        rec['notes'].insert(0,f'ESD rank {rank} on the sheet.')
    if code.startswith('Q'):
        rec['package']['loc'] = rec['package']['loc'].replace('section 12.1','section 11.1')
        use = {'H':'automotive, also for safety functions','Z':'automotive, infotainment and comfort only'}[part[-2]]
        s = rec['summary']
        rec['summary'] = f'{s[:-1]}; {use})' if s.endswith(')') and not s.endswith('metric)') else f'{s} ({use})'
    rec['notes'][-1] = 'Generated by partgen_murata_bead_more.py.'
    return rec,fit


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    base.SHEETS.update(SHEETS)
    base.sheet_row = sheet_row
    cache,failed = Sheets(a.cache),0
    for part in a.parts:
        try:
            rec,fit = record(part,cache)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,LookupError,StopIteration,urllib.error.URLError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        print(f"{part}: {rec['summary']}; {len(rec['curves'])} curves, circuit error "+', '.join(f'{x:g} A {100*e:.0f} %' for x,e in fit))
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
