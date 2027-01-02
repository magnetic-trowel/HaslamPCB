<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Rails and Register, retrospective human-reference coverage

Only the submitted human geometry and original two R14 campaign
opportunities for each arm and seed are included. No repaired copper,
new placements, extra author responses or changes to benchmark
eligibility. Arms raw/retry are unaided, fit/hybrid R13 and
capacity/capacity2 R14. Every design used below already passed
independent strict checks. Unsubmitted and native-held slots remain
in the denominator in slots.csv. Each human board is one reference
reused across seeds. No primary result or solver decision changes.

## Support policy and interpretation

Rails already had PEEC fields at 0.175 and 0.1875 mm for all strict
candidates. The human finite-volume (FV) wall electrode on Net-(D2-K)
failed at 0.329231 mm and phase (0.786,0.181), suppressing even
the field axes in the as-saved summary. The pre-existing auxiliary
near-grid human study was incomplete too. The finer 0.15/0.125 mm
FV study succeeded for the human. A serial attempt to extend it to
all 16 strict generated layouts hit a SuperLU memory failure on the
first board. All 16 were refused, but later holds in that process
may reflect retained allocations and should not be counted as
independent memory estimates.

A separate fixed sensitivity uses the registered fine Rails FV
pitch (0.214 mm) and a nominal field pitch (0.200 mm) as the two FV
pitches for **all** strict boards and the human. Both were fixed
before reading these supplemental values. The independent solver
and two layer-aware via contact models, both translations, any
applicable nanometre overlay, passivity, reciprocity, cell and
energy checks remain those of grade_fv_active. Only the requested
spacings change. Each board runs alone with a fresh process.
The pitches are close. Even a separated interval is a sensitivity
result, not a general convergence certificate.

Register has complete original FV at 0.284615 and 0.185 mm. Only
0.15 mm passed the all-board matched topology screen, leaving no
standard pair. Use stored fields only, supplemented when requested
by the independent referee's separately sealed human 0.15 mm
diagnostic and its bound cut-cell heat result. Support is the first
two available common topology-approved pitches in order 0.3, 0.2,
0.15 mm. Other strict designs receive explicitly FV-only comparisons
for copper loss, maximum drop and sensing. Missing field outcomes
remain missing. Never compare mismatched pitches. The ordinary
steady model and the area-aware cut-cell heat model are distinct
rows. A cut-cell interval spans both contact choices and its middle
is the median of area-weighted values, matching balance12.

Each slot compares directly with the same human. A portfolio row
takes a separate lower envelope per axis and method over every
strict layout for that seed and method, requiring the whole group
to share grids. This is an upper limit on the choices offered,
not one achievable design and not an award. Lower and higher are
directions of the physical magnitude. Voltage sensing and mutual
terms use absolute values. A smaller self or reference capacitance
need not benefit the application. Electric rows are electrostatic
proxies, not emissions. Thermal rise is modelled, not measured.
Neither full-column symmetry nor two pitches certify RF behavior.

A direction requires strictly separated envelopes in the same
direction for every available required method. Mixed means
disagreement among the method labels (including overlap). For
FV-only records no PEEC result is implied. Counts in values.csv are
solver observations, not independent boards. An overlay method may
reuse its base result when quantization is immaterial. No statistical
win rate, scalarization or Pareto promotion follows.

## Findings

* Rails has 16 strict authored layouts in 18 slots. Both unaided
  58309 attempts failed mechanical checks despite zero DRC errors
  and opens. All 16 eligible layouts have lower steady rise, loop
  inductance, copper loss, concentration, peak drop, sensing magnitude
  and 12VAC to +5V mutual capacitance against this human baseline.
  All 16 also have greater shared resistance magnitude than the
  human's effectively zero value. Twelve have greater mutual
  inductance magnitude and six have larger loop area. Across these
  boards PEEC loss interval midpoints are 1.777–2.754 mW vs 6.998
  mW on the published layout. The sampled thermal rises have
  midpoints 24.3–29.6 K vs 64.7 K. These are layout comparisons
  under the common host, including automatically added copper. They
  do not establish an effect attributable to the skill.
* Register has 13 strict labels in 18 slots but only seven distinct
  boards. The first placements were identical across arms for
  each seed and the initial copper was reused from raw. The 38867
  R13 and R14 second boards have three opens and one open
  respectively. Two unaided retries failed placement DRC and the
  remaining 58309 retry failed at DRC without a bound submission.
  One distinct author board matches the original 0.3 and 0.2 mm
  human fields. Three more match 0.3 and the supplemental 0.15 mm.
  The four distinct fully paired layouts have lower loss (PEEC
  midpoints 61.1–85.7 µW vs about 356 µW), peak drop, reference
  magnitude, concentration, loop inductance, shared and mutual
  magnitudes and both thermal estimates. One has higher loop area.
  One has higher CLOCK to RESET mutual capacitance and that layout
  is shared across all three first arms. The three remaining
  distinct layouts have only the lower FV loss, drop and reference
  comparisons. Their loop, electrostatic and thermal directions
  against this human board are unknown.
* All 390 common FV scalar checks (per-net loss, drop and sense)
  on 0.214 mm reproduce the original same-settings values exactly.
  The largest relative KCL and energy errors in the intermediate
  runs were 1.14e−9 and 1.03e−9. This is a consistency check only.
  Those 17 FV studies used 2128.5 CPU seconds and peak 596164 KiB.
  The 16 fine-grid holds used 138.8 CPU seconds and peak 969904 KiB.
  The separate referee supplied the sealed Register 0.15 mm packet
  and heat record. That field solve used 253.6 CPU seconds and
  1619848 KiB peak outside the local FV budget.

The file_sha and owner columns identify the original submission
and physical route owner. For portfolios these columns are ordered
like members. Human references are held fixed across all pairings.
In sweeps.csv, a reused design has one solver row per study and
its arm can be the first alias encountered during enumeration.
The grid_mm on each sweep is that attempt's FV pair. The slots
and comparison tables list matched field and FV pairs. Time and
memory entries left blank were not independently recorded here.

## Reproduction

Use the R14 archived referee environment. Set campaign to the
R14 source directory containing compare14.py and grade_fv_active.py,
and Z to the archived workspace containing grade. Work in a fresh
private folder with the three scripts and test file. Retain original
fieldplan, input and script versions. The optional supplemental pair
must already exist as grade/human-register-015/{single,heat}.json.
The human and generated probe and FV source hashes are checked
against original bindings. Cache files stay outside the release.

```sh
source "$Z/grade/config.sh"
export G
export PYTHONPATH="$PYTHONPATH:$D/k/usr/lib/python3/dist-packages:$campaign"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export PYTHONDONTWRITEBYTECODE=1
ulimit -v 1468006
renice 17 -p $$ >/dev/null
taskset -pc "$(python -c 'import os; print(min(os.sched_getaffinity(0)))')" $$ >/dev/null
python -u human_fv.py
set -o pipefail
for j in 55d8fc9c7251d31b9ef6952cd0c49801f9378e099d46d82ed04283659e205b17 cache/*.json; do
 t=${j##*/}; JOB=${t%.json} python -u mid.py
done
python check_human.py --supplement
python -m unittest test_human
```

Omit --supplement to inspect pre-existing Register support only.
Outputs are slots.csv, sweeps.csv, decisions.csv, and values.csv.
The active-grid memory holds depend on machine and allocator.
Peak RSS refers to process high-water marks. CPU times measure
new FV work, excluding native preparation, old simulations and
referee supplemental field generation.
