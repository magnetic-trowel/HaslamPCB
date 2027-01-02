<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Check the shared return under different discretizations

A fresh placement test and a retrospective diagnostic answer different
questions. Keep the registered outcomes. The new probes below cannot
erase a reversal or create a winner.

## Trigger

Both clients showed less common impedance for the input layout on
Scan 58309, with a larger magnitude after either of two generated edits.
The registered PEEC pair in the independent assay had the opposite
ordering. The standard PEEC grids were 0.125 and 0.1625 mm in this case.
The full grid envelopes were separated by only 0.0062 µΩ.

The [single-case check](common_return14.py) exchanges source and
receiver. The sheet model's transfer resistance between these ports
rises by about 0.15 µΩ on both edits. Six distinct meshes
from 0.5 to 0.08125 mm have this sign. A request at 0.0625 mm repeats
the last actual mesh, so this is six observations per layout, not seven.
Largest absolute discrepancy after exchanging ports was 5.6e−6 µΩ.
Changing from drill-wall to land contacts and moving the grid by half
a pitch did not change the direction in a separate development check.

A second, cut-face finite-volume check on the registered grid pair gives
an increase at both grid origins and both contact choices, about 0.15 µΩ
for a conducting annulus, and 0.09 µΩ for an ideal equipotential land.
The maximum reciprocal discrepancy is below 4.0e−9 µΩ. The first, finer
FV attempt at nominal 0.1 and 0.065 mm hit the 1,200 MiB virtual limit.
It produced no completed study. A 4 mA excitation converts 0.15 µΩ
to 0.6 nV. This is a diagnostic of sign reliability, not evidence for a
new system limit. Multiple edits and two client versions here expose
the same underlying discrepancy.

[Translated PEEC meshes](phase/notes.md) preserve the decrease on
both edits across 20 accepted grids, including 0.08 and 0.0625 mm.
Three 0.10 mm runs fail the connectivity test. Opposing currents at two
nearby vias make the measured transfer sensitive to the model. The
choice of resistivity and the radius of an ideal via contact alone do
not explain the disagreement. This remains unsettled.

## Broader post hoc diagnostic

Run one independent FV port study per distinct qualifying board and
excitation across each combined group and each shared edit group. Use
the originals only where they clear the same strict gate. Menu aliases
and repeating a human layout across three seeds must not multiply the
solve count. Keep the same terminal pairs in both directions. Disjoint
ranges over the two grids must agree for each phase and contact convention.
Do not treat a missing return, a disconnected grid or a failed resource
check as a low transfer.

Use nominal pitches 0.1625 and 0.125 mm, retaining the independent
solver's immutable outline guard, both registrations, both available
contact conventions and its fill quantization check. These are the
same pitches as the original discrepancy. Different grids from other
PEEC experiments add sensitivity, not a same-grid reference. Disclose
when the pair differs. The primary nominal and paired PEEC assessments
stay unchanged. Compare both methods on the same drawing and seed
before interpreting the client directions. Test arm pairs per drawing
once and report counts by circuit. Retain overlap, cross-model conflicts
and missing results. Repeated contrasts on a circuit are dependent.

## Independent results

The [finite-volume check](common_fv14.py) used two pitches, both grid
registrations and each modeled contact on each accepted file.
The nominal 0.125 and 0.1625 mm pair applied to 156 accepted files.
The immutable outline guard gave 0.214 and 0.2782 mm on 33 others
and 0.185 and 0.2405 mm on 26. Of those 215 completed files, 128
tested land and wall variants, 87 land only. Swapping drive and
receiver gave a maximum reciprocal discrepancy of 7.65 × 10⁻⁷ µΩ
rounded upward across 2,060 samples. Peak current and energy
residuals were below 1.27 × 10⁻⁹ and 9.29 × 10⁻¹⁰ respectively.

| Circuit | Strict file identities | Both grids passed |
|---|---:|---:|
| Chime | 32 | 0 |
| Clip | 35 | 35 |
| Gain | 36 | 36 |
| Lights | 42 | 42 |
| Rails | 47 | 33 |
| Register | 26 | 26 |
| Scan | 13 | 13 |
| Sockets | 30 | 30 |
| Total | 261 | 215 |

Forty files had a first memory refusal. [Rechecking](common_recheck14.py)
in a process with bounded allocator arenas and the same 1,200 MiB
virtual limit recovered 23. The finished collection leaves 32 Chime
and eight Rails files with unresolved contacts, plus six Rails memory
refusals. Seven interrupted first attempts had no usable result and
ran anew. Timed receipts, including memory rechecks, total 24,275 s,
excluding those aborted processes. Peak recorded per-process resident
memory was 824 MiB. These costs belong to a separate sensitivity
study. They are never part of the lightweight reviewer timing.

[Check the receipts](common_audit14.py) for the exact board, source,
electrodes, software and declared operating case. For the file-level
audit there are 166 comparisons on blanks and 830 on drafts. A shared
edit with different serialization still represents one physical choice.
[Collapse these aliases](common_unique14.py) using the same copper
study as [the marginal test](marginal14.py) and require identical
decisions after correcting pair order. This removes 51 self comparisons
and 288 duplicate contrasts from the draft test.

| Start | Unique pairs | Same direction | Opposite | FV only | PEEC only | Neither | Mixed | Missing |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Blank | 166 | 98 | 0 | 1 | 0 | 0 | 5 | 62 |
| Draft | 491 | 131 | 2 | 26 | 0 | 18 | 6 | 308 |

Both opposing pairs came from the same Scan 58309 parent. The only
three pairs with equal pitches in both references are those two
contrasts and one overlap on the same draft. The other pairs test
sensitivity to both method and grid. Of 657 contrasts, 370 lack
common support. The counts reflect comparisons among related layouts.
They cannot estimate a population error rate. In particular the zero
oppositions for blanks does not certify shared-return predictions
on every board.

Local measurements on that parent agree with FV and oppose PEEC in
both releases. There were no separated local reversals against FV on
any available portfolio, including the initial placement screen.
Mixed and missing comparisons remain separate. The result does not
justify choosing a favorable solver or ranking that particular return.

```sh
python common_fv14.py "$GRADE" "$RAW"
python common_recheck14.py "$GRADE" "$RAW" "$RETRY"
python common_audit14.py "$GRADE" "$RAW" "$RETRY" "$DATA/client" "$DATA/common"
python common_unique14.py "$DATA"
```

Use the original reference environment and memory limits. The final
command reads `edits/repeats.csv` under the same data directory.
The supplement keeps the original reference scores intact.
