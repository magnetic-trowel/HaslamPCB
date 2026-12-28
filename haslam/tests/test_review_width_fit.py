# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The offline width fit preserves topology and unclipped operations."""
from copy import deepcopy

from haslam.review.summary import digest
from test_review_r9screen import UID, scene, old, screen, track, via


def test_local_fit_is_separate_rechecked_proposal():
    before = scene()
    old(before)
    change = dict(tracks={UID[:8]:.8}, geometry=dict(
        tracks=[track("Q",4.8),track("Q",7.7,.45)],
        vias=[via("Q",7.7)]))
    original = deepcopy(change)
    result = screen(before,edit=change,fit=True,limit=0)
    assert result["conflict_count"]==1 and original==change
    choice = result["width_fit"]
    assert choice["change_count"]==2
    after = choice["edit"]
    assert digest(after)==choice["edit_sha256"]
    assert after["geometry"]["tracks"][1]==original["geometry"]["tracks"][1]
    assert after["geometry"]["vias"]==original["geometry"]["vias"]
    assert .2<=after["tracks"][UID[:8]]<.8
    assert screen(before,edit=after)["conflict_count"]==0
    assert not screen(before,edit=after,fit=True).get("width_fit")


def test_compact_or_drilled_branch_stays_fixed():
    s = scene()
    old(s)
    change = dict(tracks={UID:.8},geometry=dict(tracks=[track("Q",4.8)]))
    fit = screen(s,edit=change,compact=["P"],fit=True,limit=0)["width_fit"]
    assert fit["edit"]["tracks"]==change["tracks"]
    assert len(fit["changes"])==1
    assert "width_fit" not in screen(s,edit=change,compact=["P","Q"],fit=True)
    proposal = dict(tracks=[track("P",4.,.65)],vias=[via("Q",4.7)])
    fit = screen(scene(),geometry=proposal,fit=True,limit=0)["width_fit"]["edit"]
    assert fit["geometry"]["vias"]==proposal["vias"]


def test_never_change_uninvolved_tracks_or_hide_remaining_limits():
    s = scene()
    requests = [track("P",2.),track("Q",2.8),track("P",3.6),track("Q",4.4)]
    q = dict(tracks=requests)
    truncated = screen(s,geometry=q,fit=True,limit=1)
    assert truncated["conflict_count"]==3 and len(truncated["conflicts"])==1
    assert "edit" not in truncated["width_fit"]
    total = screen(s,geometry=q,fit=True,limit=0)["width_fit"]
    assert total["edit_sha256"]==truncated["width_fit"]["edit_sha256"]
    assert len(total["edit"]["geometry"]["tracks"])==4
    assert screen(s,edit=total["edit"])["conflict_count"]==0
    # A second independent failure makes the entire operation unresolved.
    q["tracks"].append(track("P",7.,.05))
    assert "width_fit" not in screen(s,geometry=q,fit=True,limit=1)
    q["tracks"][-1] = track("P",2.8)
    assert "width_fit" not in screen(s,geometry=q,fit=True)


def test_no_implicit_narrowing_or_omission():
    s = scene()
    old(s)
    # Another requested path crosses the original's existing envelope.
    q = dict(tracks=[track("Q",4.25,.35)])
    assert "width_fit" not in screen(s,edit=dict(tracks={UID:.4}),geometry=q,fit=True)
    assert "width_fit" not in screen(s,edit=dict(tracks={UID:.8}),protected=["P"],fit=True)
    old(s,net="Q",y=4.55,uid="bb345678-0000-0000-1111-0123456789ab")
    fit = screen(s,edit=dict(width={"P":.8}),fit=True,limit=0)["width_fit"]
    assert fit["edit"]["width"]=={"P":.8}
    assert .2<=fit["edit"]["tracks"][UID]<.61
