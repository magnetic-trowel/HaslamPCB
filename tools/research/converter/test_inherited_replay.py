# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An equal count or rule name must never establish an inherited error."""
from inherited_replay import compare


def test_static_findings_need_two_references_and_exact_objects_and_measurement():
    items = [dict(uuid=k, pos=dict(x=n, y=1), description="object") for n, k in enumerate(("A", "B"))]
    base = dict(severity="error", type="copper_edge_clearance", description="actual 0.40 mm", items=items)

    def report(*findings):
        return dict(violations=list(findings), unconnected_items=[])

    src = report(base)
    assert len(compare(src, src, report(dict(base, items=items[::-1])))["inherited"]) == 1
    assert compare(src, report(), src)["other"] == [base]
    assert compare(report(), src, src)["other"] == [base]
    assert compare(src, src, report(base, base))["other"] == [base]
    for changed in [dict(base, description="actual 0.39 mm"),
                    dict(base, items=[items[0], dict(items[1], uuid="C")]),
                    dict(base, items=[items[0], dict(items[1], pos=dict(x=2, y=1))])]:
        assert compare(src, src, report(changed))["other"] == [changed]
    for bad in [dict(base, type="shorting_items"), dict(base, items=[dict(items[0], uuid="")])]:
        assert compare(report(bad), report(bad), report(bad))["other"] == [bad]
