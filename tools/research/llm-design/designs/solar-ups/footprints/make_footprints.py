# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Derive solar-ups' two edited KiCad footprints from the installed KiCad library (run once; output is committed).

1. VSON-8_3.3x3.3mm_P0.65mm_NexFET_G0.15: KiCad's CSD18543Q3A land pattern with pad 4 (gate) 0.49 mm tall instead of
   0.5, moved 5 um away from pad 3, so the S-G gap is 0.15 mm (JLC's SMD pad-to-pad figure; KiCad's is 0.14 mm and
   fails DRC under the jlc-2layer-1oz board minimum). FRICTION.md F12/F20.
2. HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.5mm_ThermalVias_A0.18: KiCad's LM5175PWP ThermalVias footprint with its
   thermal vias' pads 0.66 mm (0.3 mm drill: 0.18 mm annular ring, the profile's `FAB:pth_annular_width`; KiCad's
   0.6 mm pads give 0.15 mm). FRICTION.md F20.

    python3 make_footprints.py [KICAD_FOOTPRINT_DIR]   # default /usr/share/kicad/footprints
"""
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "/usr/share/kicad/footprints")
OUT = Path(__file__).with_name("custom.pretty")


def derive(lib, name, new, edit):
    text = (SRC / f"{lib}.pretty" / f"{name}.kicad_mod").read_text()
    text = text.replace(f'(footprint "{name}"', f'(footprint "{new}"', 1)
    text = edit(text)
    OUT.mkdir(exist_ok=True)
    (OUT / f"{new}.kicad_mod").write_text(text)
    print("wrote", OUT / f"{new}.kicad_mod")


def vson_gate(text):
    old = '(pad "4" smd roundrect\n\t\t(at -1.44 0.97)\n\t\t(size 0.63 0.5)'
    assert old in text, "VSON pad 4 geometry changed in this KiCad version"
    return text.replace(old, '(pad "4" smd roundrect\n\t\t(at -1.44 0.975)\n\t\t(size 0.63 0.49)')


def via_ring(text):
    n = len(re.findall(r'thru_hole circle\n\t\t\(at [^)]*\)\n\t\t\(size 0\.6 0\.6\)\n\t\t\(drill 0\.3\)', text))
    assert n == 18, f"expected 18 thermal vias, found {n}"
    return re.sub(r'(thru_hole circle\n\t\t\(at [^)]*\)\n\t\t)\(size 0\.6 0\.6\)(\n\t\t\(drill 0\.3\))',
                  r'\1(size 0.66 0.66)\2', text)


derive("Package_SON", "VSON-8_3.3x3.3mm_P0.65mm_NexFET", "VSON-8_3.3x3.3mm_P0.65mm_NexFET_G0.15", vson_gate)
derive("Package_SO", "HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.5mm_ThermalVias",
       "HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.5mm_ThermalVias_A0.18", via_ring)
