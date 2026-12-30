# R12 matched routed edits

This development campaign starts with one immutable, already-routed board per case. The primary experiment measures an editor's next move. It makes no claim about placement, the probability of reaching a closed route from scratch, or whether the human original is superior.

Every arm retains the untouched routed input. Two active opportunities are available per arm. An invalid proposal consumes its opportunity. Identical opportunities reuse the exact same saved result and response receipt across arms.

| Arm | First opportunity | Second opportunity |
| --- | --- | --- |
| Control | Initial proposal | Fresh plain reviewer, given the first proposal and native observations |
| Deterministic | Independent saved reviewer candidate | Width change on one connected run, chosen from section losses |
| Hybrid | The same initial proposal | A staged proposal retaining its safe projection when available |
| Guided | The same initial proposal | Fresh reviewer with the same evidence as control plus one focused physics report |

The second proposals apply directly to the original geometry. A projection can drop infeasible operations. Its recorded relation distinguishes preservation of the projection from preservation of the initial idea. Do not count a fallback as a preserved idea.

## Offline sequence

Use a private Linux folder with an installed reviewer and a separate research installation for the local acceptance harness. Only the harness needs KiCad. Set the usual `HASLAM_KICAD_CLI` and `HASLAM_KICAD_PYTHON` paths and include this directory, the campaign directory and its `r9` directory on `PYTHONPATH`. Use one BLAS thread per process.

`parents.json` maps anonymized lowercase keys to records with `board`, integer `seed`, absolute board path `file`, `files` digests indexed by extension, absolute fixture directory `data` and optional ordered `priorities`. The fixture contains `reference.kicad_pcb` with matching project sidecars, `loads.json`, `roles.json`, `checks.json`, and any declared heat or switching files. Only delegated editable nets may change. Keep the original layout, board family identity, ranking truth and evaluation receipts out of the review prompt.

1. Run `python routed12.py parents.json WORK`. The runner prepares blinded prompts and binds the parent, fixtures, settings and track aliases.
2. Run `python replay12.py WORK check` for independent readback, fill, connectivity and native DRC. Stop the effort for any case that fails this input gate. Retain the failed record in the eligibility denominator.
3. Run `python replay12.py WORK input --review /path/to/haslam-review`. Keep the full report and timings.
4. Obtain the separately authorized origin receipts under `WORK/origin/queue`. This repository code has no generation service. Expect the existing R9 receipt convention with submitted prompt bytes in `.1.in`, response and usage in `.1.json`.
5. Run `python replay12.py WORK export --arm origin` and then `python replay12.py WORK cad --arm origin`. The first parses and archives the numeric request. The second applies it to an isolated copy.
6. Run `python replay12.py WORK mixed --review /path/to/haslam-review` and `python replay12.py WORK deterministic`. Run `python replay12.py WORK spools` once to generate both fresh reviewer briefs.
7. Repeat the separate receipt, export and CAD steps for `plain` and `critic`. Preserve the original prompts, responses, usage and failures.
8. Run `python replay12.py WORK measure` and `python replay12.py WORK freeze`. Send the hashed `freeze/rows.json` to the independent judge. Keep `ledger.json` for opportunity counts, cost, native status, warnings and unresolved axes. Use disjoint `--key` jobs to parallelize local work, and a single process for spooling and freezing.

## Interpretation

The saved-copper screen uses 0.50 mm and 0.25 mm nominal mesh pitches. The separately run acceptance solver determines independent intervals. Native saved-versus-refilled zone identities, per-layer shapes, empty layers, same-net union, pad connectivity and sidecar digests remain inspectable. An empty or overlapping region is never interpreted as a second independent path. An unresolved polarity or missing preferred measurement cannot nominate an improvement. The provisional selection uses declared priorities. With none, the campaign asks about loss and routing, labels the default and keeps all other trade-offs.

`augment12.augment` supports additional development-only branches after a successful first or revised edit. Count every extra attempt and its overhead separately. Compare the same revised geometry before and after the extra operation and retain both, together with the initial input. Do not combine these trials into the original two-opportunity score.

* `width` can touch only existing width handles that were unchanged by the author.
* `spread` uses finite plated links on already accessible copper at both outer faces. Predictions ignore the new void, annulus and electrical redistribution.
* `fin` extends the hottest supported terminal into clearance-screened unoccupied copper on the warm side of the film-weighted mean temperature. Integration of the squared temperature gradient ranks support for spreading. Native verification, refilling and fresh electrical and thermal fields are still required.

A cooler source may heat a different part or redistribute a return. Check other contacts, arm and sense voltages, shared and magnetic coupling, neighboring fields, compact area, clearance and reflow. Projection distances and adjacent-face areas cannot establish clock integrity, radiation, air clearance, creepage, insulation performance or coating compliance. Treat nominal model temperatures as board and contact estimates only. Report all unresolved or unmodeled quantities.

## Releasing in batches

Use a fresh, absent directory per release. The first command fixes the immutable per-board keys and input identities. Retain each resulting `batch.json` SHA-256 in the campaign register **before** exchanging any prompts. Do not make a second run with the same board, even with a new seed.

```sh
python routed12.py parents-A.json WORK-A
sha256sum WORK-A/batch.json
python replay12.py WORK-A check
python replay12.py WORK-A input --review "$REVIEW"
```

Complete steps 4 through 8 above independently for each batch. For example, after receipt of the three corresponding response sets at their respective steps, use the following sequence.

```sh
python replay12.py WORK-A export --arm origin
python replay12.py WORK-A cad --arm origin
python replay12.py WORK-A mixed --review "$REVIEW"
python replay12.py WORK-A deterministic
python replay12.py WORK-A spools
# Only after receipt of both second-pass response sets
python replay12.py WORK-A export --arm plain
python replay12.py WORK-A cad --arm plain
python replay12.py WORK-A export --arm critic
python replay12.py WORK-A cad --arm critic
python replay12.py WORK-A measure
python replay12.py WORK-A freeze
```

Join one or more full releases with their **previously recorded** digests. Use a new destination. Supply `--batch` once for a single release. The printed digest binds the joined index. Give the referee `JOINED/rows.json` and its own digest in `JOINED/digests.json`.

```sh
python handoff12.py JOINED --batch WORK-A "$SHA_A" --batch WORK-B "$SHA_B"
sha256sum JOINED/rows.json
```

The join replays provenance, request, eligibility and candidate ranking checks locally, without drawing or inference. A changed recorded batch, stale submission, changed saved edit, missing required cost, duplicate board or reused prompt ID stops the handoff. Do not substitute a different geometry or unpaired control. A ranked omission for a failed physical trial remains in the ledger. A missing receipt is an incomplete batch.

`costs.json` reports per-arm model tokens and remote duration, local proposal times, then local fast verification times. Prompt cache tokens and reasoning tokens are subsets of the corresponding totals. Optional unreported fields stay null. The shared first turn and validation are attributed in full to each method that needs them. Do not sum these across methods as actual billing. Proposal costs include the appropriate review subprocess and native application, refill and DRC. Validation includes the extra readback and physics check for the retained parent and each eligible child. Python dispatch, serialization, human coordination, independent referee work and additional post-revision experiments are outside these columns. Preserve original timing receipts for overlaps and memory. Neither token counts nor wall duration establish an equal-compute comparison.

For separately counted thermal supplements, call `fin12.py` on the additional frozen folders produced by `pair12.publish`. Each arm must include the unchanged input, the parent if different from input, and one thermal attempt. When the patch cannot be offered or does not verify, the authoritative `after_id` remains null.

```sh
python fin12.py pairs.json REVISED-FIN ORIGINAL-FIN
```

The pair file records board, seed, arm, original and resulting IDs, file hashes and source manifest digest. For supplemental edits the ordinary request still applies to the original routed board. The pair file names the revised parent for attribution.

For portable CAD handoff, the saved numeric request is passed by filename with its SHA-256 digest. This avoids process argument limits on large contour polygons. The bridge checks the bytes once, then uses the local CAD editor’s existing duplicate-key rejection and application function. Never retry a rejected CAD application. The only migration in the held campaign applied the existing request after an operating-system refusal before the editor launched. Keep that launch record alongside the file-transport receipt.
