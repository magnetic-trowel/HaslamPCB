# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every model reads copper's resistivity and eps0 from haslam.materials: one copper, one vacuum."""
import re
from pathlib import Path

import pytest

import haslam
from haslam import materials as MAT

SRC = Path(haslam.__file__).parent
# a copper resistivity (1.72e-5 ohm mm, 1.72e-8 ohm m, 1.724...) or an eps0 (8.85e-3 pF/mm, 8.854e-12 F/m, 8.854e-15 F/mm)
PRIVATE = re.compile(r"\b(1\.7[12]\d*e-0?[58]|8\.85\d*e-0?(3|12|15))\b", re.I)


def test_resistivity_and_conductivity_are_the_same_copper():
    assert MAT.RHO_CU_OHM_MM * MAT.SIGMA_CU == pytest.approx(1e3, rel=1e-12)      # IEC 60028: 1/58 ohm mm^2/m
    assert MAT.EPS0_PF_MM == pytest.approx(MAT.EPS0_F_M * 1e9, rel=1e-12)


def test_no_module_assigns_its_own():
    own = [f"{p.relative_to(SRC)}:{k}: {ln.strip()}" for p in sorted(SRC.rglob("*.py")) if p.name != "materials.py"
           for k, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
           if PRIVATE.search(ln.split("#")[0]) and re.search(r"=|return", ln) and '": ' not in ln]
    assert not own, "\n".join(own)
