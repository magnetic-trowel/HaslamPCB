# Checking the portable charge mesh

Run these commands from the repository root in a Python environment with the portable dependencies. The scripts use in-memory conducting sheets in millimetres and need no board files, CAD or network.

```sh
export PYTHONPATH=haslam/src
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python tools/review/campaign/r14/charge_geometry_checks.py
python tools/review/campaign/r14/charge_analytic_checks.py --full
```

We used Python 3.12, NumPy 2.5.5, SciPy 1.18.1, Shapely 2.2.0 and GEOS 3.14.1. The package already requires Shapely ≥2.1 and uses `dwithin`. The prepared-geometry and distance-vector test passed on 2.2.0. We did not run 2.1. To compare the original mesher, point PYTHONPATH at the pre-change source. The scripts detect receiver refinement from the mesh API.

## Copper geometry

Each case uses centred coarse, centred fine and half-step shifted fine grids. We measured every metal face separately at 0°, 17°, 37°, 73° and 90° about a translated origin of (96, 80) mm.

| Maximum difference | Hollow source and guard | Coplanar strips |
|---|---:|---:|
| Face and grid combinations checked | 45 | 90 |
| Area in mm² | 4.64e−13 | 5.79e−13 |
| Relative area | 4.87e−14 | 9.65e−14 |
| First moment in mm³ | 4.38e−11 | 5.93e−11 |
| Normalized centred first moment | 5.35e−15 | 4.50e−15 |

The last row uses the largest absolute coordinate moment about the polygon centroid divided by area times grid span. Both normalized checks must stay below 1e−10. Coupling fell at every angle as clearance between 12 × 0.5 mm strips increased through 0.025, 0.1 and 0.4 mm.

A solid 16 × 16 mm plane at fixed 0.5 mm pitch gave identical panel arrays with and without the receiver probe. Counts were 346, 343, 367, 343 and 346. Only clipped cells can take two additional subdivisions. The budget can still change the nominal pitch between comparisons.

## Electrical controls

| Outcome across three grids | Original | Local refinement |
|---|---:|---:|
| Physical integrated signs | 127 | 148 |
| Wrong sign | 16 | 0 |
| No distinct finer grid | 10 | 5 |

All 16 sign failures came from the 48 aperture cases. The other 105 controls include 21 coplanar pairs at lengths of 24, 64 and 128 widths. For each length we used gaps of 0.025, 0.05, 0.1, 0.2, 0.5, 1 and 2 widths. The odd-mode estimate is (source + positive mutual)/(2 × length). The infinite-strip limit is ε₀ K(1−k²)/K(k²), with k = gap/(gap + 2 × width) and SciPy's parameter convention for K. Median absolute discrepancy fell from 10.50% to 6.15% and maximum from 27.59% to 17.40%. Finite ends contribute to the difference.

A 1 mm radius disk gave 70.287 fF versus 8 ε₀ R = 70.834 fF. Two 0.5 mm radius disks 48 mm apart gave 0.2323 fF versus the leading far-field value 0.2349 fF.

For 8, 16 and 32 mm square shields midway between disks separated by 0.4 mm, independent grids gave medians of 0.471, 0.450 and 0.543 fF. Shared grids gave 0.567, 0.546 and 0.543 fF. All ranges overlapped. Compare alternatives on shared grids and treat ranges as registration sensitivity.

## Optional historical comparison

[Aggregate table](charge_historical_summary.csv) covers 45 archived R12–R13 layouts. Optional private inputs were `manifest.json`, `judgments.json`, `sources.json`, `refill.kicad_pcb` and `probe-*.json`. The synthetic commands do not read them. The table reports the median and 90th percentile of |grid median / archive median − 1| × 100 over the 42 jointly signed layouts and their 66 receivers. The archive contains 194 panel and coverage estimates. Counts and mesh-plus-solve CPU times cover all 45 layouts. Across all 71 receivers, the largest discrepancy with local refinement was 144.8% on two grids and 48.7% on three. A physical sign alone does not establish accuracy.
