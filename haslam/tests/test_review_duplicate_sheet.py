# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.review.stage import _source_edits


def test_replace_only_requested_zone_and_strip_cached_fill():
    def zone(name):
        return f'(zone (net "r")(layer "In2.Cu")(uuid "{name}")(filled_polygon (layer "In2.Cu")))'
    raw='(kicad_pcb (version 20260101)'+zone("other")+zone("target")+')'
    edits,_,_=_source_edits(raw,{},replace_zone="target")
    for a,b,v in sorted(edits,reverse=True):
        raw=raw[:a]+v+raw[b:]
    assert '"other"' in raw and "target" not in raw and "filled_polygon" not in raw
    with pytest.raises(ValueError):
        _source_edits(raw,{},replace_zone="target")


def test_duplicate_zone_or_lock_is_not_permission():
    z='(zone (net "g")(layer "In2.Cu")(uuid "target"))'
    for body in [z+z,z[:-1]+'(locked yes))']:
        with pytest.raises(ValueError):
            _source_edits('(kicad_pcb (version 20260101)'+body+')',{},replace_zone="target")
