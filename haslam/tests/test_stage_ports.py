# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math

from shapely.geometry import Polygon, box

from haslam.stage import ports as P


def test_price_grows_with_distance_and_forbidden_is_inf():
    region = box(0, 0, 10, 10)
    cur = P.price_curve(region, [(0.0, 5.0)], current_A=2.0, width_mm=1.0, forbidden=box(-1, 4, 1, 6))
    near = [w for s, x, y, w in cur if abs(x - 0) < 1e-6 and 2 < y < 3]
    far = [w for s, x, y, w in cur if abs(x - 10) < 1e-6]
    assert near and far and min(far) > max(near)
    assert any(math.isinf(w) for s, x, y, w in cur if abs(x) < 1e-6 and 4.2 < y < 5.8)


def test_negotiate_trades_internal_for_external():
    curves = {"vout": [(0.0, 0.0, 0.0, 0.0), (1.0, 10.0, 0.0, 0.5)]}
    # the load is at x = 10: external price falls toward it
    ext = {"vout": lambda x, y: 0.1 * abs(10 - x)}
    ch = P.negotiate(curves, ext, history={})
    assert ch["vout"][1] == 10.0          # 0.5 internal + 0 external beats 0 internal + 1.0 external
    assert P.converged(ch, P.negotiate(curves, ext, history={}))
