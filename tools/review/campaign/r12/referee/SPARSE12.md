<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Direct finite-volume solver sensitivity

One archived human transceiver board exhausted the shared memory budget
during its original finite-volume (FV) calculation. The primary report leaves
that FV entry unavailable. It retains the saved geometry, zero open nets,
a separate mechanical feasibility hold and all available field measurements.
The resource event changes no nomination or eligibility.

The original worker consumed 14,799.75 CPU seconds in 14,819.72 elapsed
seconds and reached 10,887,252 KiB peak resident memory (10.38 GiB). Available
memory across the host had fallen to 3,516 MiB, below the 4 GiB reserve for
the other jobs. The runner stopped only this incomplete job. Its resident
growth was consistent with sparse factorization fill. No intermediate
factorization receipt exists to establish the cause.

## Secondary direct solve

The conductance Laplacian is symmetric positive definite once the reference
node is grounded on the driven connected component. The supplemental run
keeps the reference geometry, electrode models, grid origins and injections.
It uses SuperLU with the same MMD_AT_PLUS_A permutation strategy, symmetric
mode and zero diagonal pivot threshold. It checks symmetry, equal row and
column permutations, positive pivots, finite voltages, the relative residual
and the original KCL, energy and reciprocity conditions. It does not change
the production reviewer or approve a board for manufacture.

Three controls exercised both direct solvers on copies of each identical
matrix and current vector. The script verifies the untouched sparse matrix
and load hashes. It checks the solved voltages directly and checks losses,
drops and normalized port voltages against the archived full run. All
136 paired systems passed at the reference consistency tolerance of
`1e-7`. The largest normalized direct voltage difference was `2.18e-10`.
The largest relative or drop-normalized change from archived output was
`3.91e-10`. The worst KCL, relative energy and relative residual values
were `8.39e-9`, `8.11e-9` and `4.38e-9`.

| Human reference | Systems | Largest system | CPU seconds | Peak KiB |
| --- | ---: | ---: | ---: | ---: |
| Filter | 24 | 1,963 | 3.9 | 151,752 |
| Bridge | 36 | 57,381 | 30.1 | 226,948 |
| Pump | 76 | 239,496 | 144.4 | 509,984 |
| Transceiver | 40 | 213,173 | 1,829.4 | 403,508 |

Control timings include both solves. The transceiver sensitivity ran the
symmetric route alone, with a 2,432,000 KiB virtual-memory ceiling, for
1,833.4 seconds elapsed. Its worst KCL error was `5.42e-11`, relative energy
error `3.69e-11`, relative residual `2.61e-11` and reciprocity error
`4.43e-12`. The interrupted primary cannot supply a speed ratio or a
same-board original factorization comparison.

| Transceiver, as submitted | Pitch in mm | DC loss in µW | Maximum drop in µV |
| --- | --- | ---: | ---: |
| Additional FV sweep | 0.121538 and 0.079 | 10.764–10.819 | 199.97–200.54 |
| Existing field-only samples | 0.30 and 0.20 | 11.417–11.697 | 213.75–228.47 |

The FV intervals enclose origin shifts, ideal land and via-wall contacts
and the applicable copper overlay. The field-only samples use their own
conductor discretization. The two ranges do not overlap on either metric.
Small residuals certify the linear equations on a given grid. They do not
resolve this physical-model and discretization discrepancy. The board
remains a diagnostic with no extra comparison credit.

## Reproduction

Follow the [independent runner](README.md). The private early-reference
cohort is `originals`, its bound plan is `plan`, and `out` is a new private
diagnostic folder. Use the same frozen environment and check out the same
source identities used by the reference receipts.

```sh
for board in filter bridge pump transceiver; do
  (ulimit -v 2432000 && python -B "$ref/symdirect12.py" \
    "$originals" "$plan" "$out" "$board") || exit 1
done
```

The transceiver invocation requires all three verified control records.
The output lives outside the primary run. None of these measurements become
primary FV data.

`resource_hold12.py` records only a documented, already interrupted original
with no FV result and repeats the submitted geometric checks. Use this
exceptional path only with the original board and job hashes and an actual
resource incident. It refuses to overwrite a receipt. For this study a
private JSON incident recorded `board`, `job`, `status` set to
`resource hold`, `elapsed_s`, `cpu_s`, `peak_kib`, `available_kib` and
the reason. Run it against the already native-checked final enrollment
before importing original FV receipts. The resulting human entry keeps the
attempted solver fingerprints and identifies the hold writer separately.
It has no `dc` field and never grants primary credit.

```sh
python -B "$ref/resource_hold12.py" "$final" "$plan" "$incident"
```
