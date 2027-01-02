# R20 copper comparisons

**Two guarded edits made the R20 menu larger than R19. Both came from Astra’s literal retry.** On both Indicators starts the R20 revision and its two edits duplicated the matching R19 layouts. Elsewhere neither numerical revision supplied an eligible drawing.

## What changed

Across 22 distinct parent–edit pairs, 21 edits lowered simulated loss and the checks disagreed on the remaining pair. All 10 combined edits lowered loss. Seven also increased clamped receiver capacitance. Nine of 10 balanced edits lowered loss. Receiver ranges overlapped in nine balanced cases and fell in one. Each pair counts once per start. These alternatives come from four of the five circuits.

| Lowest R20 loss compared with | Lower | Higher | Overlap | Same physical set | Incomplete | No pair |
|---|---|---|---|---|---|---|
| R19 menu | 1 | 0 | 1 | 5 | 0 | 3 |
| Literal Astra retry | 6 | 0 | 0 | 0 | 0 | 4 |
| Astra retry with the same edit access | 0 | 0 | 2 | 4 | 0 | 4 |
| Human original | 3 | 2 | 0 | 0 | 2 | 3 |

The R20 menu includes the entire Astra family. It had no confirmed loss advantage when both sides could edit copper. In all six starts with a clear generated loss winner, the design came from Astra’s retry. Five used combined editing and one used guarded editing. On both Indicators starts the full menu improved the best receiver capacitance, copper mutual inductance magnitude and thermal intervals over the equally edited retry. Different layouts can supply these bounds. Balancer 81533 is the only confirmed loss improvement over the R19 menu. The other new guarded proposal, Radio 37217, left the combined edit in front. Both Attenuator starts favored the Astra retry with combined editing.

Across five circuits with two starts each, 13 of 40 parent slots qualified. The editor staged 50 proposals and replayed every dry board and receipt byte for byte. The fixed comparison admitted 12 combined, 12 balanced and two guarded edits. After merging six duplicate labels within their own start, 11 distinct parents and 22 edits remained. Seven starts have eligible choices across four circuits. Balancer 37217 and both Modem starts have none. Modem’s part identity hold stands.

The R19 editor reproduced all 24 available combined and balanced route payloads on the same inputs. Both editor versions held the two requests on the Radio 81533 fit because the loaded rails were locked. The remaining 54 control checks lacked eligible parents.

All five human controls qualified as saved. Both starts on each circuit share the same original. Every original changed fill upon KiCad refill. The registered finite-volume check on the Indicators original was incomplete. That holds the original’s primary DC, current-density, magnetic and thermal comparisons. Clamped receiver capacitance and the separate thermal sensitivity remain available. The separate active-cell audit in `data/fv-audit.csv` has no effect on these labels.

### Guarded versus combined on the same route

Both guarded examples lowered clamped receiver capacitance compared with the combined edit. Each case also had a cost. The intervals below show PEEC and the panel model. Confirmed directions include the other required methods. Only Balancer lowered receiver capacitance compared with the unedited route.

| Case | Combined | Guarded |
|---|---|---|
| Balancer 81533, copper loss | 1.696–1.927 mW | 1.388–1.414 mW |
| Balancer 81533, SW to ISET | 2.035–2.056 fF | 0.948–0.967 fF |
| Balancer 81533, drive inductance | 1.491–1.936 nH | 2.146–2.158 nH |
| Radio 37217, copper loss | 11.071–11.304 µW | 21.398–21.455 µW |
| Radio 37217, +3V3 to SPI_CLK | 2.274–2.633 fF | 1.159–1.330 fF |
| Radio 37217, drive inductance | 19.300–19.444 nH | 23.230–23.321 nH |

On **Balancer**, guarded growth left SW and ISET unchanged. Most new metal went to the path from the inductor to J4 pin 3, including 128.21 mm² added on B.Cu and 63.32 mm² on F.Cu. Across DC methods it lowered loss by 16.62–27.95% relative to combined, and also lowered drop. Source capacitance and drive inductance increased. It beat the original human loss, with much larger copper mutual inductance magnitude at 257–277 pH versus 11.9–15.7 pH.

On **Radio**, the guarded proposal added 10.96 mm² on GND only. Combined added the same ground area and 52.11 mm² on +3V3. Guarded cut loss by 0.35–0.98% from its unedited route, but its receiver range overlapped that route’s 1.160–1.333 fF. The human design’s loss was lower still at 7.274–7.372 µW, with 92.28–92.64 fF of clamped receiver capacitance. The separate area sensitivity overlaps for the three routed choices. It supplies no primary heat result.

See `balancer-81533-retry-growth.svg` and `radio-37217-retry-growth.svg` in the copper gallery. Areas sum the union of pads, tracks and fill on each net and layer, excluding barrel walls.

## Protocol

The two seeds are 37217 and 81533. Each start kept all four assignment slots, even when no proposal qualified.

| Parent | Origin |
|---|---|
| `fit` | R19 fitter on the shared initial suggestion |
| `retry` | Literal Astra retry using that exact fit and native diagnostics |
| `hybrid` | R19 evolution from the fit |
| `capacity2` | R20 evolution from the fit |

Astra saw the actual route and native diagnostics, including the five fits with a disconnected pad. Those five lacked the measured loss needed for either numerical revision. Each eligible parent received the same requests, keeping placement fixed on separate copies.

* **Combined** widens tracks and adds another copper operation.
* **Balanced** uses segment loss density and receiver distance to allocate widening.
* **Guarded** excludes receivers and limits widening near them. It requires lower projected loss without raising the projected worst drop beyond numerical tolerance. The charge check requires direct and reciprocal responses on two grids. A sign failure holds the estimate. Ranking first avoids separated increases where possible, then minimizes the worst upper-bound growth and finally the loss. Coupling can still increase.

Direct staging and report replay used Python hash seeds 7 and 41. Median wall times were 70.34 seconds for 13 direct commands and 6.09 seconds for 12 replays, with concurrent local studies. The independent checks used saved and refilled copper. Plate comparisons retain unavailable assignments and never substitute a different edit. To try the workflow on a routed board, declare the source, receiver and reference in the charge request and choose a new destination.

```sh
python -m haslam_review.review board.kicad_pcb --assist --stage trials \
  --pitch auto --refine --loads loads.json --checks checks.json --charge charge.json
```

Inspect `trials/report.json` and the receipts. An entirely held menu can emit just the refusal. Save and refill each selected copy in KiCad, run connectivity and DRC, and follow the batch’s actual-copper recheck command.

## Evidence

| File | Contents |
|---|---|
| `copper-trials.csv` | 160 automatic assignments plus ten human slots, including holds, aliases, warnings, timings and projections |
| `copper-checks.csv` | Independent reports at submission, refill and resave with warning categories, exclusions and disabled checks |
| `copper-area.csv` | Planar changes by net and layer, including unchanged source and receiver controls |
| `copper-parity.csv` | Combined and balanced route comparison with 0.17.3 |
| `copper-fields.csv` | 52 ordered tests per start on 15 metrics. Read after relative to before. |
| `copper-matched.csv` | All six family pairs on the original and each matching edit. Read left relative to right. |
| `copper-leaders.csv` | 14 groups. A leader must beat every distinct rival on every required method. Sole options and fixed examples earn no win. |
| `copper-menus.csv` | 33 group comparisons per start and metric. Read left relative to right. Different layouts can provide different methods’ best bounds. |

Use `copper-checks.csv` for matched warnings. The two local readers in the trials table handle exclusions differently. Balancer 81533’s retry and all three edits had 185 active warnings and eight excluded silkscreen warnings. The local total of 193 includes the exclusions. Attenuator retained ten copper edge clearance warnings. Radio disables that check. No pass certifies fabrication readiness.

A confirmed direction requires nonoverlapping intervals across every required check. Mixed includes partial agreement. Missing support holds the comparison. Equal physical identities earn no win. Loss, maximum drop and sense require PEEC and four finite-volume variants. Percentages span within-method relative bounds. Receiver capacitance uses both electrostatic discretizations and both excitation directions. Sense and copper mutual inductance use magnitudes. The area or area-and-split thermal sensitivity stays separate from primary heat.

`Astra` is the literal retry. Its `retry` family includes its three edits. The R19 menu includes fit, retry and R19 revision plus combined and balanced edits. R20 adds the R20 revision family and guarded edits for every parent. `R19_guarded` adds only guarded choices to R19. `R20_prior_edits` adds only the new revision family with prior edits. Larger nested menus have a built-in advantage in retrospective comparisons. The prospective inspection queue is evaluated separately.

## Separate return-width sensitivity

The untouched Indicators fits changed projected receiver sign with grid spacing. At seed 37217 the result shifted from −0.048671 pF at 1.486 mm to +0.004586 pF at 0.743 mm. At seed 81533 it shifted from −0.002222 pF at 1.438 mm to +0.006047 pF at 0.719 mm. The aggregate of other clamped conductors failed the sign check at both levels, suppressing even positive world and reference outputs. In `portable-signs.csv`, copy zero is the fit and copies 1–3 are overlays. Across 16 observations the maximum direct versus reciprocal discrepancy was 6.41 × 10⁻¹⁶ pF, with residuals below 3.4 × 10⁻¹⁴ V. Neither mesh gives a trustworthy prediction.

Version 0.18.4 separately retried only explicit sign holds. It can widen tracks on a loaded, editable reference common to every probe. Sources, receivers, compact and protected nets stay excluded. It retains internal geometry and DC screening and withholds predictions. Both Attenuator attempts stayed held because only the source was editable.

On Indicators all eight return proposals passed native checks. These were six distinct pairs after counting shared R19 and R20 layouts once. Each proposal widened two GND tracks. The modeled area difference outside GND was zero after refill.

**No return proposal established lower loss or receiver capacitance against its parent.** Four loss comparisons overlapped and two were mixed, with relative bounds spanning zero in every case. For example, on fit 81533 PEEC alone favored the change, but the full loss range was −1.52% to +1.12%. Three distinct pairs had lower drive inductance. Copper mutual inductance magnitude fell in one pair and rose in another. Against the combined edit on the same route, every return edit had lower receiver capacitance and higher loss. Against balanced growth, each had higher loss and overlapping receiver capacitance.

`return-trials.csv` records all 40 slots and the change outside the permitted nets. `return-checks.csv` includes the unchanged controls. `return-fields.csv` compares new proposals against their parent, combined and balanced alternatives on the separate study’s matched grids. The figure rounds percentage bounds outward. Mixed or overlapping results earn no directional credit. These choices remain outside the original portfolio.

## Verification

Run from this directory. `EVIDENCE` names the exported copper directory. Set `RETURN_EVIDENCE` to the separate return-width directory. The readback scripts use only the standard library and adjacent campaign sources. The optional last command exercises the assessment and gallery controls.

```sh
python -I copper_readback20.py "$EVIDENCE" --matched matched-check.csv
cmp matched-check.csv "$EVIDENCE/copper-matched.csv"
python -I copper_return_readback20.py "$EVIDENCE" "$RETURN_EVIDENCE"
python test_copper20.py
```

Reproducing the native and numerical evidence requires the private archive. `copper20.py`, `copper_gates20.py`, `copper_parity20.py` and `portfolio20.py` bind the primary inputs. `copper_return20.py` registers the separate return study. With new output directories and the archived environment, run the following from this directory.

```sh
python copper_results20.py "$ROOT" "$OUTPUT"
python copper_changes20.py "$ROOT" "$OUTPUT"
python -I copper_readback20.py "$OUTPUT" --matched "$OUTPUT/copper-matched.csv"
python copper_visual20.py "$EXPORTS" "$OUTPUT"
mkdir "$RETURN_OUTPUT"
python copper_return_signs20.py "$ROOT" "$RETURN_OUTPUT/portable-signs.csv"
python copper_return_results20.py "$ROOT" "$RETURN_OUTPUT"
python -I copper_return_readback20.py "$OUTPUT" "$RETURN_OUTPUT"
```

| Binding | SHA-256 |
|---|---|
| R19 planner and legacy editor 0.17.3 | `e41e5e70f340e168388e292bc1d7a077fec3657e00d9961788e2e626a19b494c` |
| R20 frozen copper editor 0.18.0 | `9c1c740ad6f531654e42a20d8c3a7c934cf6fa691f3a16cb8511d67c54cec927` |
| R20 revision planner 0.18.0 | `01db8ae60a8bc4ded8adceebc2c746b645476137d5cb002ccd4da01a602fc300` |
| Field plan | `8186a0b1e9f9cf6a6af3122690f36d6efa90b7e27334c6e2212b943be4fe49c4` |
| Assignment registrations | `2b5e1a7df112edaa98e44ac8d0b90d8b00a0203160a76de84f3ff4597452637a` |
| Prepared inputs | `b93b5526d9f2ed8730ee907253556915e40be7750319a699f3649b27c2e2c6bd` |
| Return sensitivity 0.18.4 | `1a54740ca94be6c16642ee2e39f01982f351a152cd52ccc9e8fef04fe37f01df` |
| Return sensitivity registration | `c0962bcbc6b4c9a83e3b162e4366639c40c148a02caef7532b3797e39d2376a2` |
| Portable sign diagnostic CSV | `76a66a6135310dbffc7d97e4b462c326e405d943b05889c3a8cf499f3ecae529` |
