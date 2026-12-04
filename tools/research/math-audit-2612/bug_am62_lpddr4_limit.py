# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""bus.limits.for_bus: an AM62x controller with LPDDR4 gets the DDR4 2 ps (0.3 mm) byte-skew limit; SPRAD06C's LPDDR4
table (docs/topics/rules/interfaces/ddr.md 'LPDDR4 TI AM62x rules') allows DQS-to-BYTE 150 ps (per-bit deskew) = 22 mm."""
from types import SimpleNamespace as NS
from haslam.bus import limits as L
def part(value, cls):
    return dict(fp=NS(value=value, fields={}, lib_id=''), cls=cls)
for dram in ('MT53E256M32D2 LPDDR4', 'MT40A512M16 DDR4', 'MT41K256M16 DDR3'):
    parts = {'U1': part('AM6254ATCGGAALW', 'ic'), 'U2': part(dram, 'dram')}
    lim = L.for_bus(dict(kind='ddr_byte', a='U1', b='U2'), parts)
    print(dram, '->', L.dram_generation(dram), lim.skew_mm, 'mm', '|', lim.source, '| keyed', lim.keyed)
print('generation default lpddr4:', L._GEN_DEFAULT['lpddr4'].skew_mm, 'mm; 150 ps /', L.PS_PER_MM, '=', 150 / L.PS_PER_MM)
