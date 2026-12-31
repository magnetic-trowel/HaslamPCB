# SPDX-License-Identifier: GPL-3.0-or-later
"""In-memory geometry and field checks for the portable charge mesh."""
import inspect
import json
from statistics import median

import numpy as np
import scipy
import shapely as sh
from shapely.affinity import rotate, translate

from haslam.review import charge, electric

ANGLES = (0, 17, 37, 73, 90)
GAPS = (.025, .1, .4)
O = np.array([96., 80.])
PATCHED = "receivers" in inspect.signature(charge._common).parameters


def orient(g, degrees):
    return translate(rotate(g, degrees, origin=(0, 0)), *O)


def strips(clearance):
    return [(1, sh.box(-6, -.5-clearance/2, 6, -clearance/2)),
            (-1, sh.box(-6, clearance/2, 6, .5+clearance/2))]


def frames():
    source = sh.box(-6, -1.6, -.4, 1.6) - sh.box(-5.3, -1, -1.1, 1)
    guard = sh.box(-.2, -1.75, 6, 1.75) - sh.box(0, -1.25, 5.75, 1.25)
    return [(1, source), (-1, sh.box(.2, -.18, 5.55, .18)), (-2, guard)]


def plane(degrees):
    # Every occupied tile is completely filled. Changing the separate
    # receiver flag at fixed pitch must leave this plane unchanged.
    target, probe = [orient(g, degrees) for _, g in strips(GAPS[0])]
    full = sh.box(88, 72, 104, 88)
    args = (0, 1.5, full, target, O, 16., .5, 4096)
    before = electric._panels(*args)
    after = electric._panels(*args, **({"probe": probe} if PATCHED else {}))
    assert before is not None and after is not None
    np.testing.assert_array_equal(before, after)
    assert np.min(after[:, 3]) >= .5**2
    return len(after)


def check(sample, degrees):
    faces = [(k, 0., orient(g, degrees)) for k, g in sample]
    grids = charge._common([faces], True, **({"receivers": 1} if PATCHED else {}))
    errors, charges = [], []
    for _, origin, (panels,) in grids:
        span = 2*max(abs(b-origin[j % 2]) for _, _, g in faces for j, b in enumerate(g.bounds))
        for code, _, g in faces:
            a = panels[panels[:, 4] == code]
            area = a[:, 3]
            c = np.array(g.centroid.coords[0])
            d_a = abs(area.sum()-g.area)
            d_m = abs(a[:, :2].T @ area-g.area*c).max()
            centered = abs((a[:, :2]-c).T @ area).max()
            errors.append((d_a, d_a/g.area, d_m, centered/(span*g.area)))
        record = charge._column(panels, 1.5, 1., ["S"], ["G"] if len(faces)==3 else [])
        assert not record["invalid_sign"], (degrees, record["invalid_sign"])
        charges.extend(1000*q for q in record["values"]["victim_pF/S"])
    err = np.asarray(errors)
    assert np.max(err[:, [1, 3]]) < 1e-10
    return err, median(charges)


def run():
    p = sh.box(0, 0, 1, 1)
    sh.prepare(p)
    points = sh.points([[.5, .5], [2., 1.], [2., 1.], [3., 1.]])
    np.testing.assert_array_equal(sh.dwithin(p, points, np.array([0., 1., .99, 2.])),
                                  [True, True, False, True])
    counts, frame, coplanar, ff = [], [], [], []
    for deg in ANGLES:
        counts.append(plane(deg))
        frame.append(check(frames(), deg)[0])
        trial = [check(strips(gap), deg) for gap in GAPS]
        coplanar.extend(item[0] for item in trial)
        row = [item[1] for item in trial]
        assert row[0] > row[1] > row[2] > 0
        ff.append(row)
    output = dict(patched=PATCHED, shapely=sh.__version__, geos=sh.geos_version_string,
                  numpy=np.__version__, scipy=scipy.__version__, angles_deg=ANGLES,
                  gaps_mm=GAPS, full_plane_panels=counts, strip_mutual_fF=ff)
    for name, arrays in (("frames", frame), ("strips", coplanar)):
        err = np.vstack(arrays)
        output[name] = dict(face_grids=len(err), max_area_mm2=err[:, 0].max(),
                            max_relative_area=err[:, 1].max(), max_moment_mm3=err[:, 2].max(),
                            max_normalized_centered_moment=err[:, 3].max())
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    run()
