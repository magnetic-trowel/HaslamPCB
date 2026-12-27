# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace

import pytest
from shapely import affinity, box

from haslam.board.model import Zone
from haslam.stage.dispatch import _zone_ownership

CELL = "cell:buck_boost_4switch:U7"
NAME = f"haslam-pst:{CELL}:gnd"
BODY = box(1, 2, 8, 5).difference(box(3, 3, 4, 4))


def check(zones, name=NAME, legacy=False, repeat=1):
    t = dict(net="GND", layer="B.Cu", outline=list(BODY.exterior.coords),
             holes=[list(r.coords) for r in BODY.interiors], name=name)
    module = dict(copper=[dict(t, net="gnd")] * repeat)
    if not legacy:
        module["source"] = dict(engine="M19m", cell=CELL)
    return _zone_ownership(SimpleNamespace(zones=zones), module, [t] * repeat, 1e-5)


def zone(name=NAME, outline=BODY):
    return Zone("q", name, "GND", ["B.Cu"], outline)


@ pytest.mark.parametrize("name", ["GND_B", "module", "", NAME + ":soft", NAME + ":plane",
                                  "haslam-pst:cell:buck:U8:gnd"])
def test_host_or_neighbor_cannot_claim_missing_zone_even_at_same_outline(name):
    assert not check([zone(name)])["matched"]
    assert not check([zone(name, box(-100, -100, 100, 100))])["matched"]


def test_modelled_zone_requires_a_valid_role_and_matching_cutouts():
    assert not check([zone("GND_B")], name="GND_B")["matched"]
    assert not check([zone("")], name="")["matched"]
    assert not check([zone(outline=BODY.envelope)])["matched"]
    assert not check([zone(outline=BODY.buffer(.2))])["matched"]
    assert not check([zone(outline=BODY.buffer(-.2))])["matched"]
    shifted = zone(outline=affinity.translate(BODY, .000001, -.000001))
    result = check([zone("GND_B", box(-100, -100, 100, 100)), shifted])
    assert result["policy"] == "owned" and result["matched"] == 1
    assert result["zones"][0]["uuid"] == "q"
    assert check([zone(NAME + ":plane")], name=NAME + ":plane")["matched"] == 1


def test_duplicate_or_ambiguous_zone_evidence_fails_closed():
    assert check([zone()], repeat=2)["matched"] == 1
    assert not check([zone(), zone()])["matched"]
    for key, value in (("net", "VBUS"), ("layers", ["F.Cu"])):
        wrong = zone()
        setattr(wrong, key, value)
        assert not check([wrong])["matched"]


def test_legacy_default_requires_unique_congruent_geometry():
    for name in ("", "module"):
        result = check([zone(name)], name="", legacy=True)
        assert result["policy"] == "legacy_exact" and result["matched"] == 1
    assert not check([zone("GND_B")], name="", legacy=True)["matched"]
    assert not check([zone("", BODY.buffer(.1))], name="", legacy=True)["matched"]
    assert not check([zone(""), zone("module")], name="", legacy=True)["matched"]
