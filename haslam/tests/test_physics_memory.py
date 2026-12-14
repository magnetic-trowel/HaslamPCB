# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
import shapely as sh

from haslam.physics import copper_sheet, memory


def test_fit_keeps_the_pitch_unless_memory_cannot_hold_it():
    est = lambda p: 1e6 / p**2
    assert memory.fit(.1, est, available=1e9) == (.1, None)
    p, note = memory.fit(.01, est, available=1e9)
    assert est(p) <= 1e9 < est(p / 2**.25) and note["requested_mm"] == .01 and "GB" in note["reason"]


def test_sheet_grid_has_no_fixed_cell_cap(monkeypatch):
    copper_sheet._triangles.cache_clear()
    poly = sh.box(0, 0, 40, 20)
    # 0.05 mm: 320000 cells, past the old 120000-cell refusal and 12000-cell envelope
    monkeypatch.setattr(memory, "plan_bytes", lambda: 1e12)
    tri, note = copper_sheet._triangles(poly, .05, exact_pitch=True)
    assert note is None and len(tri) == 2 * 800 * 400
    copper_sheet._triangles.cache_clear()
    monkeypatch.setattr(memory, "plan_bytes", lambda: 1e6)
    with pytest.raises(copper_sheet.Unsupported, match="GB"):
        copper_sheet._triangles(poly, .05, exact_pitch=True)
    tri, note = copper_sheet._triangles(poly, .05)
    assert note["pitch_mm"] > .05 and len(tri) < 2 * 800 * 400
    copper_sheet._triangles.cache_clear()


def test_section_projection_bounded_by_memory_not_a_count(monkeypatch):
    from haslam.physics import barrel
    monkeypatch.setattr(memory, "plan_bytes", lambda: 1e3)
    with pytest.raises(ValueError, match="200 coupled via sections"):
        barrel.projection(None, None, [(0, 1, 1., 1., 0., 0., "F.Cu")] * 200, {})
