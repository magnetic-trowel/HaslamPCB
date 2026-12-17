# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from test_stage_exploration import run


def test_archive_has_no_rejected_or_mutable_entries():
    entries = []
    winner, history = run(promotions=entries)
    assert [(n.step, n.pair[1]) for n in entries] == [(2, 2)]
    winner[0].clear()
    assert entries[0].pair[0]["copper"] == [0, 1]
    rejected = []
    assert run(host_check=lambda *a: "failed", promotions=rejected)[0][1] == 0
    assert not rejected


