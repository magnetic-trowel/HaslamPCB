# SPDX-License-Identifier: GPL-3.0-or-later
"""Changing the projection cannot add missing axes or replace electrical samples."""
import pytest

from exposure_front8 import AXES, substituted


def test_surface_replay_changes_only_present_axes():
    old = dict(raw={"id": "source"}, sample={"probe_W": [2, 3], **{k: [99] for k in AXES}})
    pool = {"a": old}
    geometry = {"a": {"native": {"s": dict.fromkeys(AXES, 1), "z": dict.fromkeys(AXES, 2)}}}
    result = substituted(pool, geometry, "native")["a"]
    assert result["raw"] == old["raw"]
    assert result["sample"]["probe_W"] == [2, 3]
    for axis in AXES:
        assert result["sample"][axis] == [3]
        assert old["sample"][axis] == [99]
    with pytest.raises(ValueError, match="scope"):
        substituted(pool, {"a": {"native": {}}}, "native")
    with pytest.raises(ValueError, match="scope"):
        substituted({"a": dict(sample={})}, geometry, "native")
    geometry["a"]["native"]["z"]["overlap_mm2"] = float("nan")
    with pytest.raises(ValueError, match="invalid"):
        substituted(pool, geometry, "native")
