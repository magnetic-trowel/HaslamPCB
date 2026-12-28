# R8 peer replay evidence

The 0.5.9 host received the same routed parents and the saved first model
submission wherever the editor produced a board and the public card allowed
editing. The [verifier](peer_check8.py) reads the resulting files after
selection. It never uses a reference score to choose a layout.

**All 98 checked copies matched the archived physical evidence.** The
host selected the first automatic trial 18 times and the supplied model
edit 10 times. One of the 29 starts remained blocked. No checked layout
needed a new independent grade because of a physical difference.

| Copy | Checked | Native rejection | Failed before copy |
|---|---:|---:|---:|
| Input | 28 | 0 | 0 |
| Two automatic proposals | 56 | 0 | 0 |
| Saved model submission | 14 | 10 | 3 |

All 108 refilled copies matched the reference native counts, contacts,
locks and rules. Of these, 107 matched on normalized text, routed objects
and saved fills. The exception was the **rejected** `motor-569` model
submission. Native regeneration changed 133 fill-edge entries with no
change to the track and via objects. Net-by-layer symmetric differences
totaled 3.92706 and 3.92726 mm² at the two tolerances. Both native reports
had two clearance errors. This board stayed outside the comparison.

## Which ordinary submissions qualify?

The original experiment produced 16 eligible ordinary edits on 29 starts.
Requiring the current host checks leaves 14. The original mean diagnostic
probe saving was 46.10%. Applying the public eligibility mask to the same
archived ordinary grades gives 40.13%, counting each unchanged parent at
zero. This is a retrospective control on the same proposals. Neither
percentage measures converter efficiency.

* `power0-347` had 48 missing zone layers. Its saved model edit had passed
  the earlier native checks. The public card required refill before the
  host could accept any trial.
* `down1-347` had no saved model output after an editor failure. The host
  ran the two automatic trials.
* All three `up1` submissions preserved the four individually locked
  routing objects. They widened other tracks on `Net-(D1-K)` on the back
  layer. The [host protection rule](../../../haslam/src/haslam/review/trade.py)
  reserves the entire net when a route is locked. It excluded the three
  submissions before copying. The edits changed three, four and two tracks
  for seeds 211, 347 and 569. Only seed 569 had passed the earlier checks.

## What the verifier checks

The public evidence binds each input to its board, project, custom rules,
declared loads and checks. The first and second staged IDs must follow the
issued card. The supplied candidate must match the saved model output.
The verifier checks the public comparison against the eligible board hashes,
the compact decision and the native reports. A rejected board must stay
outside the comparison. A preflight failure retains its explicit reason.

The physical comparison uses the corresponding input and two trial copies
from the [0.5.7 replay](driver8-results.md) and the independently checked
ordinary copy for the supplied candidate. It reads the following evidence.

* KiCad object counts by net and layer, including track endpoints, widths,
  arcs, via spans and drills, plus every saved polygon edge and hole.
* Footprints, locked poses and routes, board settings, custom rules and
  the project. The independent writer can drop the schematic registration
  list. Only that field may differ in the project.
* Native status, opens, errors and warnings by type, ignored checks and
  KiCad version. This compares counts and categories. It does not identify
  the location of each warning.

An exact match includes the full saved board text after removing UUID
lines and sorting top-level objects. For changed objects or text the
verifier additionally compares net surfaces on each layer with 1 µm and
0.1 µm curve tolerances. It flags changed checked copies for independent
grading even if both projections agree. On a byte-identical self-comparison
of the ordinary `down1-569` board, KiCad Boolean subtraction returned a
residual of 2.17586 × 10⁻⁷ mm² on back-layer ground at the finer tolerance.
Using exact objects and text first avoids mistaking that residual for a
layout change. No area threshold is applied.

## Reproduce the check

From the frozen R8 campaign directory, set `C` to this script directory.
Use the archived launch driver if the reporting code has since changed.

```sh
"$HASLAM_KICAD_PYTHON" -B "$C/peer_check8.py" host8-peer \
  --reference host8-rings --driver peer-pillars/driver8.py
python3 -B -m pytest -q -p no:cacheprovider "$C/test_peer_check8.py"
```

The complete run writes `host8-peer/peer-check.json`. Adding `--partial`
prints a progress summary without creating a final report. This check
uses no model calls, native refills, new DRC runs or electrical solves.
For the retrospective control, join `trials8/outcomes.csv` to the audit
by start key, keeping only `arm=ordinary`. Use its `saved_pct` when the
candidate status is `checked` and zero otherwise, over all 29 starts.

| Evidence | SHA-256 |
|---|---|
| 0.5.7 reference plan | `3deac9af1096dfe5af1015a6a67b6d2562f5d3f09bee205dff70f511b662d0c5` |
| 0.5.9 peer plan | `99177d37feef7e5df4ebdc919b5a6df30d7e3ae767cf93fe73f39f223995880a` |
| Complete peer audit | `95c8e77c2335bede10f60ee445a3bd57992d4196d8abded62791c33ca5bc0d85` |
