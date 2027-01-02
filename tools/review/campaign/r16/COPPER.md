# R16 copper edits on newly routed placements

This supplementary test starts with the first `capacity` layout for each fresh circuit at seed 23017. The parent is the saved routed board, after placement and routing. Each edit is a separate copy of that board. No model selects an edit, changes the routing request or retries a failed parent. This test does not affect the primary placement grades.

## Replaying the workflow

Use the frozen `haslam_review-0.14.0-py3-none-any.whl` with SHA-256 `36fdf790f4b22897113c6eeef02b87cc4c4446fbb11513206070911595b953fd`. Preserve the board's project and rule sidecars, the run's actual `loads.json` and `checks.json` including heat and protected nets, and the matching circuit entry from [sources16.json](sources16.json) as `charge.json`. The relative output directories must be empty or new.

```sh
haslam-review board.kicad_pcb --assist --stage batch --pitch auto --refine \
  --loads loads.json --checks checks.json --charge charge.json
haslam-review board.kicad_pcb --report batch/report.json --variant all --stage replay
```

The first command saves the full assistance report, a shortlist in `batch/batch.json` and one independent staged copy and receipt per role. The second replays the same saved offers in another directory. For this test I used Python hash seeds 7 and 41 for those commands and checked board bytes, sidecars, receipts and manifests before invoking KiCad. Replay checks staging determinism. It does not repeat the placement search.

For each role in the manifest, set `dir` to its directory, for example `batch/width`. Use KiCad CLI 10.0.9 on the staged files, keeping the parent intact.

```sh
kicad-cli pcb drc --format json --severity-all --refill-zones --save-board \
  --output "$dir/refill.json" "$dir/board.kicad_pcb"
kicad-cli pcb drc --format json --severity-all \
  --output "$dir/drc.json" "$dir/board.kicad_pcb"
```

Check both exit codes and native reports. After confirming the editor saved the refill, record the exact child hashes and the original staged route inventory. An attestation is an external statement about a specific saved file. It cannot establish that a refill occurred by itself.

```sh
python - "$dir" <<'PY'
import json, sys
from pathlib import Path
from haslam_review.review import realization
from haslam_review.review.dc import Snapshot
from haslam_review.review.summary import digest

folder = Path(sys.argv[1])
receipt = json.loads((folder / "receipt.json").read_text())
copy = Snapshot(folder / "board.kicad_pcb")
realization.require(copy.board, receipt["routes"])
record = dict(producer="KiCad CLI 10.0.9 pcb drc --refill-zones --save-board",
              refilled=True, board_sha256=copy.saved.board_sha256,
              fill_inputs_sha256=digest(copy.saved.inputs), routes=receipt["routes"])
with (folder / "attest.json").open("x") as f:
    json.dump(record, f)
PY
```

After processing all roles, run the saved-copper check once for the whole batch.

```sh
haslam-review board.kicad_pcb --report batch/batch.json --tradeoffs --refine \
  --loads loads.json --checks checks.json --charge charge.json > result.json
```

A held batch returns exit code 1. Read `holds` for each blocked role and `results` for the underlying comparisons. Only screened roles can enter `lower_loss_and_drop`, which requires both the DC loss range and maximum drop range to lie below the matched parent's. Check other columns and physical constraints before choosing. Native DRC reports are external diagnostics and do not authenticate the editor or prove schematic parity.

## Saved-copper results

[The paired readings](copper.csv) cover all 11 shortlisted edits from 72 available trials. Replay reproduced all 11 dry boards, sidecars and receipts byte-for-byte. All 11 retained the routed parent's component placement and matched the staged route inventory after saving. KiCad reported zero errors or opens during refill and on readback. Warning counts by type matched the parents. The CLI printed an unavailable API schema diagnostic on startup but produced saved boards and readable DRC reports.

| Parent circuit | Independent parent gate | Edits screened | Lower loss and drop | Receiver change vs paired parent | Native warnings per file |
|---|---|---:|---:|---|---:|
| Tone | Passed | 3 | 3 | 1 higher, 2 overlap | 47 |
| Sampler | Passed | 2 | 0 | 1 lower, 1 overlap | 59 |
| Mixer | Parts hold | 3 | 3 | 3 overlap | 41 |
| Bipolar | Parts hold | 3 | 3 | 2 higher, 1 overlap | 48 |

The portable recheck returned `screen_only` for every edited copy. Among the five edits on strictly admitted parents, all five decreased modeled loss, and three also reduced maximum drop. The six edits on held parents remain diagnostic. These related copies of four placements are not independent placement attempts.

The intervals span numerical samples under the supplied loads, contact choices and heat inputs. They are descriptive ranges. Board temperature numbers are rises above ambient. Pickup and reference-sense comparisons use magnitudes and preserve signed readings in the CSV. The capacitance probe drives one source at 1 V and clamps the other conductors to zero. Its panel spacing is common within a pair and can differ between pairs. Compare the receiver to the parent in its own row. A lower receiver capacitance does not establish lower operating voltage or less magnetic pickup.

Width resizes existing traces. Combined adds metal and can include parallel tracks, pours and via arrays. Quiet is a proposal chosen for lower estimated exposure. Each role still needs native refill and measurement. Land-balance flags concern possible unequal heating during assembly, separate from electrical DRC errors.

## Strictly admitted parents

### Tone

The width-only edit reduced loss from 39.80–40.14 to 26.35–26.59 nW and maximum drop from 37.67–38.02 to 29.83–30.10 µV. Magnetic pickup and receiver capacitance each overlapped their matched parent ranges.

The combined edit added ten vias and five pours. Loss fell to 10.55–10.62 nW and drop to 12.53–12.60 µV. The absolute saving is about 29 nW on this stimulus. Magnetic pickup increased from 4.93–9.55 to 17.60–28.87 µV. Modeled receiver capacitance rose from 0.322–0.350 to 0.542–0.553 fF. The quiet trial kept overlapping receiver capacitance, but its magnetic pickup still rose to 10.56–24.89 µV.

### Sampler

No separate quiet trial was available. The source had no independently priced width or pour control. Width and combined both left the maximum drop range at 1.81–1.85 mV. Combined reduced loss from 306–312 to 273–279 µW, reference-sense magnitude from 28.24–28.97 to 13.04–13.25 µV and magnetic pickup from 168–174 to 151–155 µV. Its receiver estimate fell from 0.322–0.385 to 0.253–0.310 fF. The six existing land-balance warnings remained on both edits.

## Diagnostic parents

The independent parent check flagged changes to part records in Mixer and Bipolar before and after refill. The separately checked differences involved omitted pad entries for uninstalled inner layers. The strict holds stand. These rows receive no primary placement credit.

### Mixer

The combined edit reduced loss from 201–203 to 86.5–87.8 µW and pickup magnitude from 2.80–2.81 to 1.25 mV. The quiet edit reached 117–118 µW with pickup of 0.982–0.987 mV. Its reference-sense magnitude fell from 137–139 to 55.4–56.0 µV. All three capacitance ranges overlapped their matched parents. Each edit added three assembly land-balance warnings.

### Bipolar

The combined edit cut modeled loss from 617–622 to 107–110 µW and maximum drop from 5.31–5.32 to 0.54–0.55 mV. Receiver capacitance increased from 87.48–87.95 to 150.78–152.23 fF. The quiet trial used 14 vias and 16 pours. Its loss was 148–151 µW and its receiver range overlapped the paired parent. Magnetic pickup fell from 367–426 to 260–314 µV. The width, combined and quiet edits introduced seven, eight and six land-balance warnings respectively.

## Recheck scope

The frozen package used its automatic initial pitch and requested half and quarter spacing on recheck. The thermal model retained two board grids because the third request did not increase resolution. Every charge check included a shifted fine-grid sample. All comparisons use the original loads, checks and charge request. The CSV records the initial pitch, requested levels and measured ranges. Blank cells are unavailable observations.

The four single-worker assistance and staging runs took 22–31 seconds each. Replaying the saved reports took 1.5–3.2 seconds. Paired screening took 99–153 seconds per batch, below 711 MiB peak resident memory. These timings exclude native editing and independent grading.

## Independent check of the saved edits

The four routed parents and 11 edits were registered together before the independent solves. The private registration has SHA-256 `4a8ba6483d704340725220f606fa36a49419faed03399dfaf833e8320e8fcf26`. Reconstructing it from the archived staging runs reproduced that digest. The field pipeline checked the same KiCad files, project sidecars and original circuit cases. No new placement, model request or route search entered this comparison.

[The field ledger](copper-fields.csv) compares each edit with its own parent on their common grids. A lower or higher result requires separated ranges in the same direction under every required method. Mixed means the methods differ, including when just one separates. Missing methods or unmatched grids leave the comparison unavailable. The ledger keeps the single method shown in the figures separate from this decision.

* Loss, maximum drop and sense voltage require the partial element equivalent circuit (PEEC) result and four finite-volume contact and overlay variants. The pictures show the PEEC ranges. Current density is the loss-weighted root mean square.
* Receiver capacitance requires the panel and coverage calculations, each using both source directions at both pitches. The figures show the panel range. Clamped source and reference quantities describe charge redistribution under that test.
* Magnetic transfer compares absolute copper-only mutual inductance. Signed values remain in the ledger. The portable pickup voltage includes ideal pad and component paths, which can change its direction of improvement. Inspect the component paths on Tone and Sampler.
* The separate heat sensitivity varies treatment of material area and heater contacts. It cannot replace a missing steady estimate. Contact limits merit inspection on Bipolar.

Each figure uses the referee's actual top view with identical scale for the parent and edited copies. The screen and field columns use the units in `unit`. Multiply the raw field readings by `field_scale` to obtain those units. The `shown_` columns already include that conversion. `extra_fv` is a separate finite-volume sensitivity for Sampler. Its bounds pool the four methods, while `wall_` identifies the single method drawn. Decisions compare corresponding methods before rounding.

### How the independent estimates changed

The table compares each edit with its own saved parent. Transfer means copper-only mutual inductance. Receiver means clamped capacitance. Main thermal estimates and sensitivity checks have separate columns.

| Circuit | Edit | Loss | Maximum drop | Sense magnitude | Transfer | Receiver | Board rise | Rise sensitivity |
|---|---|---|---|---|---|---|---|---|
| Tone | Width | Lower | Lower | Overlap | Overlap | Higher | Missing | Overlap |
| Tone | Combined | Lower | Lower | Lower | Lower | Higher | Missing | Overlap |
| Tone | Quiet | Lower | Lower | Lower | Overlap | Lower | Missing | Overlap |
| Sampler | Width | Missing | Missing | Missing | Lower | Overlap | Overlap | Overlap |
| Sampler | Combined | Missing | Missing | Missing | Higher | Lower | Overlap | Overlap |
| Mixer † | Width | Mixed | Lower | Overlap | Overlap | Overlap | Overlap | Overlap |
| Mixer † | Combined | Lower | Lower | Lower | Lower | Higher | Lower | Overlap |
| Mixer † | Quiet | Lower | Lower | Lower | Lower | Overlap | Overlap | Overlap |
| Bipolar † | Width | Lower | Lower | Overlap | Overlap | Higher | Lower | Lower |
| Bipolar † | Combined | Lower | Lower | Lower | Lower | Higher | Lower | Lower |
| Bipolar † | Quiet | Lower | Lower | Lower | Lower | Lower | Lower | Lower |

† The original gate held all four files on each of these circuits. The independent installed-layer check used the same saved files and confirmed that the only differences in part identity came from uninstalled inner-layer records. These diagnostic rows receive no primary credit.

**Tone.** All three edits reduced matched loss and drop. In the panel calculation the receiver moved from 0.359–0.360 fF to 0.396 fF with width, 0.565–0.570 fF with combined and 0.338–0.341 fF with quiet. The portable screen resolved only the combined increase. Even quiet raised modeled pickup with ideal component paths. One grid placed heat outside the laminate, so the main heat comparison remains unavailable.

**Sampler.** The original 0.253846 mm finite-volume grid could not resolve a ground contact, invalidating its pair with 0.165 mm. At the separately fixed 0.15 and 0.125 mm the four contact variants all showed lower loss and sense magnitude on both edits. Maximum drop was unchanged. Combined reduced the pooled loss range from 306.45–315.15 to 277.90–281.44 µW. PEEC also resolved lower loss on both edits and a lower sense magnitude on combined only. The separate finite-volume check cannot replace the held comparison.

Combined lowered panel receiver capacitance from 0.414–0.432 to 0.315–0.329 fF but raised copper-only magnetic transfer from 61.91–62.46 to 62.81–63.15 pH. The portable estimate of pickup with ideal component paths moved in the other direction.

**Mixer.** The PEEC loss ranges overlapped for width, while the finite-volume comparisons separated. Combined reduced PEEC loss from 206.86–223.06 to 89.23–93.23 µW. Its receiver capacitance increased under both charge models. Quiet reduced mutual inductance from 679–714 to 228–241 pH with overlapping receiver capacitance. The small separated reduction in the combined board-rise estimate disappeared under contact sensitivity.

**Bipolar.** Combined reduced PEEC loss from 639.55–640.85 to 111.86–112.16 µW and increased panel receiver capacitance from 96.85–98.54 to 171.03–172.52 fF. Quiet reached 155.83–156.67 µW and 94.64–96.30 fF. The field test resolved a receiver decrease for quiet where the portable screen showed overlap. Quiet also added six assembly warnings.

### Reproducing the comparison

Run from this directory with the retained private study and existing R16 exports. The archive needs the runner inputs, `copper` staging and replay directories, both grade roots and the original bound native, field and heat packets. The installed-layer check also reads the independently produced `identity.csv` files under `$EXPORTS/installed/edit-*`. The private files contain local paths and board designs. The public CSVs and comparison sheets omit those paths.

```sh
python test_copper_results.py
python copper_results.py "$ROOT" --verify
python copper_results.py "$ROOT" --register "$NEW_SLATES"
python copper_results.py "$ROOT" --exports "$EXPORTS" --out "$NEW_CSV"
python copper_sheets.py "$EXPORTS" "$NEW_CSV" "$NEW_PLATES"
```

Use new output paths. The registration replay writes one private roster per circuit in the original `grade_copper.py` format. Its hash depends on the absolute paths, so preserve the original registration after relocation. The comparison reader checks those recorded identities and the original screening CSV, then reads the independent result packets without rerunning the solvers. It also checks analysis-time hashes of the full saved portable reports for the extra axes. Rendering uses the campaign's system Cairo and librsvg libraries.
