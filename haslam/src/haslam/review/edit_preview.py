# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview the same precise edit for the author and the local reviewer."""
import shapely as sh


def preview(snapshot, request, editable, *, policy, report=None, declarations=None):
    """Issue advisories. Never repair an invalid request or change the proposal."""
    from haslam.route.land_balance import reuse_entries
    from . import copper_reflow, edit_exposure
    from .assist import lands
    from .copper_overlay import build

    from .summary import digest

    if report is not None:
        if (report.get("board_sha256") != snapshot.saved.board_sha256 or
                report.get("fill_inputs_sha256") != digest(snapshot.saved.inputs)):
            return unavailable("Different or unverified parent board and fill inputs")
        if policy.get("checks_sha256") != report.get("checks_sha256", digest({})):
            return unavailable("Different or unverified check requests")
    try:
        view, exposed = build(snapshot, request, set(editable))
    except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
        return unavailable(str(exc))
    with reuse_entries():
        before = report.get("lands") if report is not None else None
        if before is None:
            before = lands(snapshot)
        thermal = copper_reflow.projected(view, exposed, before)
    try:
        fields = edit_exposure.forecast(snapshot, view, request, exposed, policy=policy,
                                        report=report, declarations=declarations)
    except (ValueError, ArithmeticError, sh.errors.GEOSException) as exc:
        fields = dict(available=False,reason=str(exc),scope="geometric exposure")
    return dict(estimated_reflow=thermal, edit_exposure=fields)


def unavailable(reason):
    return {k:dict(available=False,reason=reason) for k in ("estimated_reflow","edit_exposure")}
