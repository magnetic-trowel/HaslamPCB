# R21 post-route checks

The unit of comparison is a saved drawing for one circuit and one start. The same human file appears at both starts. Each of three revision slots has four requested edits. Every edited drawing starts from its own revision. The original placement, board rules and existing traces are checked again after editing.

| Slot | Origin | Requested additions |
|---|---|---|
| `retry` | Literal Astra revision of the common draft | Combined, balanced, guarded, local supply |
| `capacity2` | Literal Astra revision of the same draft with the R21 physical review | The same four |
| `hybrid` | Deterministic R20 revision | The same four for matched comparisons. The prior-release comparison excludes local supply. |

A failed revision consumes its slot. An edit cannot repair or replace a failed parent. A native pass alone cannot authorize a displaced mounting point. Excluded designs retain their identity and reason. The copper stage does no editing, native refill, or portable analysis on them. An empty register has no automated drawings, and its comparison still includes the two original human records.

## What was frozen

The release, operating loads, sources, assigned roles, seeds and study hashes are checked by `copper21.py`. The active R21 copper wheel and the separately built R21 coach wheel have different hashes. Both are pinned in the script. The three prior operations use the R20 wheel on the same parent and project. `copper_parity21.py` checks equal proposed operations. `copper_control21.py` tests the two unrefilled drawings, allows only fresh, unique and unreferenced object IDs, and checks actual prior-release copper on a separate native refill. A different older edit would invalidate reuse of the new drawing as an old control.

The local option requires explicit permission for the through stack, editable supply, local rail and any displaced fills. Two contacts are chosen near opposite current injections. On eligible internal layers, a wide and a narrow corridor compete on displaced area per unit of new supply area. The lower ratio wins. Ties favor more new supply area, then stack order. One connected fill must reach both conductive lands. The preview and the saved-file check preserve each modeled fill component and its existing landings. Each permitted yielding layer has a 25% area limit. The candidate corridor must cover no more than a quarter of the available board area. These tests check geometry. The return path can still become longer or more resistive.

The native referee owns the registered edit study, additional FV contact tests and all independent grades. Cross-checking geometry during staging never certifies a field measurement. No alternative mesh or sensitivity replaces a primary hold.

## Reproducing the checks

The standard-library reader works on the distributed copper directory. Use Python 3.11 or newer with the companion files in this directory. It checks table identities, every paired comparison, numerical intervals, matched starting routes, screen identities and supplemental rail arithmetic. It does not authenticate private solver packets.

```sh
python3 copper_readback21.py "$OUT"
python3 copper_rail_readback21.py "$OUT"
python3 copper_refined_readback21.py "$OUT"
python3 copper_targeted21.py "$OUT" --contacts "$GALLERY/data/contact-intervals.csv"
```

The last command also uses the public contact intervals from the parent study export. Set `GALLERY` to that export directory. The default is the parent of `OUT`.

A full replay needs the original sealed enrollment and registration tree, the exact input boards with sidecars and KiCad 10.0.9, the pinned wheels, and the signed reference archive. It also needs the campaign's R14 reference environment with the R14 and R21 helper directories on the Python import path. `ROOT` is the R21 study root, `OUT` is a new output folder, and `GALLERY` holds the referee exports including the `edit-*` folders.

1. Index independently gated primary receipts with `copper_gates21.py "$ROOT"`. Verify the contemporaneous anchor witnesses in the clean study. For an excluded assignment use `copper_exclusions21.py "$ROOT" "$BOARD" "$SEED" "$ARM"` to write only missing-slot metadata. For each eligible revision use `copper21.py "$ROOT" stage "$BOARD" "$SEED" "$ARM" --cad "$KICAD"`, then `copper_parity21.py "$ROOT" "$BOARD" "$SEED" "$ARM"`. The stage replays proposal receipts on the exact file. It runs saved and refilled checks on copies.
2. Use `copper21.py "$ROOT" register "$BOARD"` after both starts. Give the original and registered edit candidates to the independent referee. Wait for locked native receipts. For a wholly empty register, `copper_exclusions21.py "$ROOT" "$BOARD"` records the empty inventory with no solver call.
3. For an admitted case, `portfolio21.py "$ROOT" "$BOARD" "$SEED"` verifies original and refill records. It deduplicates exact physical aliases before a portable choice. Run `schedule21.py "$ROOT/copper" "$BOARD-$SEED" "$MENU"` independently for `joint`, `retry`, `capacity2`, `hybrid` and `prior`. Keep every hold. `copper_lock21.py "$ROOT/copper"` records the decisions before any numerical grade is read. The supplied lock describes the recorded run and includes timings indirectly through receipt hashes. A separate rerun has its own lock. Preserve the original.
4. Join the archived decisions to the independent measurements only after the lock. Use the exact recorded workspace for the following commands. All script names below are relative to this directory.

```sh
python3 copper_results21.py "$ROOT" "$OUT"
python3 copper_control21.py "$ROOT" --out "$OUT/copper-controls.csv"
python3 assess21.py "$ROOT/copper" "$OUT"
python3 copper_changes21.py "$ROOT" "$OUT"
python3 copper_rails21.py "$ROOT" "$OUT"
python3 copper_refined21.py "$ROOT" "$OUT"
cp copper-lock21.json "$OUT/"
python3 copper_readback21.py "$OUT" --matched "$OUT/copper-matched.csv" \
  --local "$OUT/copper-local.csv" --witnesses "$OUT/copper-witnesses.csv" \
  --diagnostics "$OUT/diagnostics.csv"
python3 copper_rail_readback21.py "$OUT"
python3 copper_refined_readback21.py "$OUT" --contacts "$GALLERY/data/contact-intervals.csv"
python3 copper_targeted21.py "$OUT" --contacts "$GALLERY/data/contact-intervals.csv" --write
python3 copper_visual21.py "$GALLERY" "$OUT"
```

The control reader above assumes all old native replays have already been made. On the original private work copies, `copper_control21.py "$ROOT" --cad "$KICAD"` performs those replays before export. Each result is keyed to its original parent, trial and both release hashes.

## Interpreting the data

- A favorable individual result requires nonoverlapping ranges on every applicable model, with comparable support. Different mesh supports or a single grid cannot decide a pair. Both saved drawings must match their registered identities.
- A menu minimum can come from different drawings on different methods. The witness table separately tests whether one drawing clears every opposing drawing and method. Neither minimum reports an advance selection.
- A held portable check makes no choice. A suggested DC inspection is recorded separately from a portable choice. The portable preview and independent loss envelopes answer different questions.
- The rail summary uses per-net DC power on paired grids and phases. A matched difference is calculated at each support. Direction still requires separation of the full intervals. The ground offset is the additional ground loss divided by supply savings on matching samples. It is withheld when a method cannot resolve supply savings.
- Standard FV and contact-refined FV remain separate. The latter replaces the coarse pitch and reuses the same fine samples. Its overlay rounds coordinates to one nanometre. Land and finished-wall checks can coincide when a net has no via. These repeated measurements are sensitivity tests.
- The `copper-refined-*` tables record a second comparison with the original PEEC points and the independently exported finer FV support. They include all missing records and keep primary outcomes visible. If the paired field support is unavailable, a declared common automatic-only mesh can compare automated layouts. No human comparison crosses support scopes. The illustrated supplemental plates identify this restriction.
- The `copper-contact-only-*` comparisons use just the four refined FV variants on identical grids, phases and loads. The PEEC requirement is absent from these diagnostics, so no FV-only result receives credit in a field comparison. They expose DC behavior on retained drawings with no common field grid.
- `copper-targeted.csv` joins the referee's contact table by study, role, seed, submitted SHA, native job, physical eligibility and contact packet. It compares complete method intervals within a group and keeps each primary verdict. Empty entries indicate unavailable comparisons. All ranges use the unit on that row. The plots convert receiver coupling from pF to fF where labelled.
- Three scopes apply in the supplemental table. Video compares generated drawings only at 0.1875 and 0.1125 mm. Socket uses refined FV alone for DC loss, peak drop and sense across its complete menu. Two smaller Socket studies separately compare the human original, the indicated revisions and their combined edits. Start 79357 covers the unaided Astra revision on 0.25 and 0.225 mm. Start 41843 covers the aided Astra and R20 revisions on 0.25 and 0.2125 mm. The additional thermal row requires identical contact assumptions. No result is extrapolated to another start, another role or the full choice set.
