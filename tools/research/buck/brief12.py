# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check explicit English statements against the agent's extraction before searching."""
from decimal import Decimal
import re

NUMBER = r'(?<![\d.,+\u00b1])[+-]?(?:\d+(?:\.\d+)?|\.\d+)'
SEP = r'\s*(?:is\s+|of\s+|from\s+|to\s+|[:=]\s*)?'
RANGE = rf'({NUMBER})\s*(m?V)?\s*(?:[-–—]|to)\s*({NUMBER})\s*(m?[VAW])\b'
VALUE = rf'({NUMBER})\s*(m?[VAW])\b'
LIMIT = r'(?:<=|≤|at most|no more than|must not exceed)'


def conflicts(brief,required):
    """Return only suspect fields. Never construct a requirement from prose."""
    issues = set()
    brief = brief.replace('\u2212','-')
    if re.search(r'\u00b1|\d,\d{3}\b|\d\s*M[VAW]\b',brief):
        issues.add('other')

    def check(field,number,unit,expected,index=None):
        value = required.get(field)
        if index is not None:
            value = value[index]
        if (unit[-1].upper()!=expected or value is None or
                Decimal(number).scaleb(-3 if unit.startswith('m') else 0)!=Decimal(str(value))):
            issues.add(field)

    for pattern in (rf'\b(?:vin|input(?: voltage)?|accepting){SEP}{RANGE}',
                    rf'(?<![\w.]){RANGE}\s+(?:in|input)\b'):
        for lo,u,hi,v in re.findall(pattern,brief,re.I):
            check('vin_V',lo,u or v,'V',0)
            check('vin_V',hi,v,'V',1)
    for field,label,suffix,unit in (
        ('vout_nominal_V',r'vout|output voltage|output(?!\s+power)|delivering',r'out|output','V'),
        ('power_out_W',r'pout|output power',r'output power','W'),
        ('ripple_V',rf'(?:maximum|max) ripple|ripple\s*{LIMIT}',rf'(?:max|maximum) ripple','V'),
        ('loss_W',rf'(?:maximum|max) loss|loss\s*{LIMIT}',rf'(?:max|maximum) loss','W')):
        for pattern in (rf'\b(?:{label}){SEP}{VALUE}',rf'(?<![\w.]){VALUE}\s+(?:{suffix})\b'):
            for match in re.finditer(pattern,brief,re.I):
                number,u = match.groups()
                # An unlabeled output may specify power instead of voltage.
                if field=='vout_nominal_V' and u[-1].upper()=='W' and not re.match(
                        r'vout|output voltage',match.group(),re.I):
                    check('power_out_W',number,u,'W')
                else:
                    check(field,number,u,unit)
    for number,u in re.findall(rf'(?:\bout|\boutput|V)\s+at\s+({NUMBER})\s*(m?A)\b',brief,re.I):
        check('current_out_A',number,u,'A')
    for number,u in re.findall(rf'(?:\bout|\boutput|V)\s+at\s+({NUMBER})\s*(m?W)\b',brief,re.I):
        check('power_out_W',number,u,'W')
    if required.get('topology','single_nonisolated_synchronous_buck')=='single_nonisolated_synchronous_buck' and re.search(
            r'\b(?:asynchronous|non[- ]?sync(?:hronous)?) buck\b|\bbuck[- ]?boost\b|'
            r'(?<!non-)(?<!non )(?<!not )\bisolated (?:synchronous )?buck\b',brief,re.I):
        issues.add('topology')
    for part in re.findall(r'\bmust use (?:controller )?([a-z]+\d[\w/-]+)',brief,re.I):
        if required.get('controller','').casefold()!=part.casefold():
            issues.add('controller')
    if re.search(r'\b(?:must (?:fit|pass|comply)|shall (?:fit|pass|comply))\b',brief,re.I):
        issues.add('other')
    return sorted(issues)
