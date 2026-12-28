# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the name of a package or footprint says of the body: its outline, however a library spells it, and dimensions it states.

    names('TO-252-2')                     TO2522, TO252
    names('SOT23-WIDE')                   SOT23WIDE, SOT23
    names('SOT-23-5')                     SOT235: another body than SOT-23, the one of SOT-23-6
    body('TDSON-8-1_5.9x5.15mm_P1.27mm')  (5.9, 5.15)

A library adds to the outline the number of leads (TO-252-2 and TO-252-3 are one body, with the middle lead cut off or drawn), the order of a
transistor's leads (SOT23GDS), the maker (PG-TO252-3) or how it is soldered (SOT23-WIDE). Where the number names the body (TO-252, SOT-223, DO-41), leads
drop out. SOT-23 with 5 or 6 leads is a wider body than with 3, and of SON, DFN, SO and QFN packages the number of leads belongs to the body.
"""
import re

from .board import plain

# length and width (mm) of a chip by its imperial code (EIA, IEC 60115-8)
CHIP_LW = {"01005": (0.4, 0.2), "0201": (0.6, 0.3), "0402": (1.0, 0.5), "0603": (1.6, 0.8), "0805": (2.0, 1.25),
           "1206": (3.2, 1.6), "1210": (3.2, 2.5), "1812": (4.5, 3.2), "2220": (5.7, 5.0)}
# one body, two names: JEDEC DO-214, TO-236, MO-178 and MO-203, JEITA SC, and makers' own
ALSO = {'DO214AC':'SMA','DO214AA':'SMB','DO214AB':'SMC','DPACK':'DPAK','TO252':'DPAK','DPAK':'TO252','TO263':'D2PAK','D2PAK':'TO263','SOT404':'D2PAK',
        'SOT428':'DPAK','TO236':'SOT23','SUPERSOT3':'SOT23','SSOT3':'SOT23','SC703':'SOT323','SC70':'SOT323','SC706':'SOT363','SC88':'SOT363',
        'SC705':'SOT363','SC88A':'SOT363','SOT353':'SOT363','SC89':'SOT523','SOT236':'SOT26','SOT26':'SOT236','SOT23':'SOT233','SOT457':'TSOP6',
        'TSOT23':'TSOT236','SOT235':'SOT236','SOD882':'DFN10062','SOT669':'LFPAK56','POWERDI3333':'POWERDI33338','SOIC8':'SO8','SO08':'SO8',
        'TDSON8':'PGTDSON8','TSDSON8':'PGTSDSON8'}
# IPC-7351 names a small-outline part by pitch, lead span (0.01 mm) and leads: SOT95P240X110-3N
IPC = ((r'SOT(?:9\d|10[0-3])P2[2-5]\dX\d+-3','SOT23'),(r'SOT95P2[6-9]\dX\d+-6','SOT236'),(r'SOT65P2[0-3]\dX\d+-3','SOT323'),
       (r'SOT65P2[0-3]\dX\d+-[56]','SOT363'),(r'SOI?C?127P60\dX\d+-8','SO8'))
OUTLINE = r'(?:TO|SOT|SC|SOD|DO)\d+[A-Z]*|D2?PAK'         # the number is the body's
LEADS = re.compile(r'(\d{1,2})(?:L|LEADS?|PINS?)?$',re.I)
ORDER = re.compile(r'(?<=[A-Z0-9])(?:GDS|GSD|DGS|DSG|SGD|SDG|DIODE)$')

BODY = (re.compile(r'(?:(?<![a-z\d.])|(?<=[^a-z\d.]L)|(?<=^L))(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(?:x\d+(?:\.\d+)?)?(?=mm|_H)',re.I),    # KiCad: L_12x12mm_H6mm, L_6.3x6.3_H3, L2X1.6X1MM; not Pad1.15x1.40mm, EP3x3mm
        re.compile(r'(?<=_)L(\d+(?:\.\d+)?)-W(\d+(?:\.\d+)?)(?=-)'))                               # EasyEDA: SOT-23-3_L2.9-W1.6-P1.90
METRIC = re.compile(r'_(\d\d)(\d\d)Metric',re.I)                                                   # KiCad: L_1210_3225Metric (0.1 mm)
CODE = re.compile(r'(?:DFN|SON|DSN)(\d\d)(\d\d)(?=-\d)',re.I)                                      # DFN2015-3 (0.1 mm)
CHIP = re.compile(r'(?:[LCRD]|SMD?|IND(?:UCTOR)?|CHIPLED|LED|RES|BEAD|EIA)?[-_]?(\d{4,5})(?![\d.x])',re.I)          # L_0603, 0805


def footprint(text):
    """The name in a KiCad identifier, without its library's, which names a project."""
    return (text or '').split(':')[-1]


def _drops(run,rest):
    """Whether the parts of a name behind an outline leave its body as it is."""
    name = plain('-'.join(run))
    for part in rest:
        if re.fullmatch(r'\d*[A-Z]*',part,re.I) and not re.search(r'\d',part) or re.fullmatch(r'\d+EP',part,re.I):
            continue
        n = LEADS.fullmatch(part)
        if not n:
            return False
        if re.fullmatch(OUTLINE,name):
            if name in ('SOT23','TSOT23') and n[1]!='3':
                return False
        elif not re.fullmatch(r'\d+',run[-1]) or len(run)<2:          # TDSON-8-1 has its leads already, SOIC-8 has them here
            return False
    return True


def names(text):
    """The outlines a text can mean, in capitals and digits, the most literal first."""
    out = []
    for word in re.split(r'[\s:_,;()/]+',text or ''):
        for rx,name in IPC:
            if re.match(rx,word,re.I):
                out.append(name)
        parts = [p for p in word.split('-') if p]
        runs = sorted(((i,j) for i in range(len(parts)) for j in range(i+1,len(parts)+1)),key=lambda r:r[0]-r[1])
        for i,j in runs:
            if any(re.search(r'\d',p) for p in parts[:i]) or not _drops(parts[i:j],parts[j:]):
                continue
            name = plain('-'.join(parts[i:j]))
            short = plain('-'.join([*parts[i:j-1],LEADS.sub(r'\1',parts[j-1])])) if j-i>1 else name
            for n in (name,short,ORDER.sub('',name)):
                if re.search('[A-Z]',n) and (len(parts)==1 or not re.fullmatch(r'Q\d',n)):       # DPAKGDS-Q2 is the board's Q2, not TI's Q2 package
                    out.append(n)
    return list(dict.fromkeys(out))


def called(name):
    """A name and its second names (SOT404: D2PAK, TO263)."""
    out = [name]
    while (name := ALSO.get(name)) and name not in out:
        out.append(name)
    return out


def outline(name):
    """A TO outline without its variant and leads (TO252AA, TO2523: TO252); None for any other name."""
    m = re.fullmatch(r'(TO(?:92|\d{3})(?:F|FP)?)(?:A[A-E])?\d?',name)
    return m and m[1]


def body(text):
    """(length, width) in mm of the body a name states, by its dimensions or its chip code; None where it states none."""
    name = footprint(text)
    for rx,unit in ((BODY[0],1.),(BODY[1],1.),(METRIC,.1),(CODE,.1)):
        if m := rx.search(name):
            return float(m[1])*unit,float(m[2])*unit
    m = CHIP.match(name)
    return CHIP_LW.get(m[1]) if m else None
