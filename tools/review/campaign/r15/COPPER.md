# R15 copper after routing

This supplementary check starts from archived, fully routed R14 drafts. It asks whether a fresh copper review can propose repeatable physical edits, preserve existing routing constraints, and compare the saved children with the exact routed parent. The routed drafts remain fixed. The follow-up adds only the staged copper edits and native refills. These results carry no campaign credit.

## Inputs

I selected the archived second-round capacity2 arm, seed 12721, on Lights, Clip and Rails before examining the proposed edits. Each parent board and project file matched the R14 job manifest. I retained that run's loads, checks including heat and protected nets, and the corresponding charge request from the R14 study's `sources.json`. The frozen `haslam_review-0.13.0-py3-none-any.whl` had SHA-256 `5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0`. The assist, follow-up, stage and pair modules matched the source after the wheel's standard import rewrite.

## Replay

Run assistance twice on the saved routed file in separate Python processes with `PYTHONHASHSEED=7` and `41`. Keep every entry under `assist.followup.trials` from the first run. Set `id` to the chosen entry's ID and `pitch` to `pitch_plan.first_mm` from that report. Stage each ID in a separate empty directory, with the same parent each time.

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json \
  --charge charge.json --pitch auto --refine --assist > report.json
haslam-review board.kicad_pcb --report report.json --variant "$id" --stage child > receipt.json
kicad-cli pcb drc --format json --severity-all --refill-zones --save-board \
  --output refill.json child/board.kicad_pcb
kicad-cli pcb drc --format json --severity-all --output saved.json child/board.kicad_pcb
```

Check the two DRC reports and the editor's save result. Only after successful refill and save, record what the editor actually wrote. The commands below assume the KiCad CLI version used for this test. A receipt records provenance. It cannot authenticate the editor or demonstrate electrical safety.

```sh
python - <<'PY' > attest.json
import json
from pathlib import Path
from haslam_review.review.dc import Snapshot
from haslam_review.review.summary import digest

saved = Snapshot(Path("child/board.kicad_pcb")).saved
receipt = json.loads(Path("receipt.json").read_text())
print(json.dumps(dict(producer="KiCad CLI 10.0.9 pcb drc --refill-zones --save-board",
                      refilled=True, board_sha256=saved.board_sha256,
                      fill_inputs_sha256=digest(saved.inputs), routes=receipt["routes"])))
PY
haslam-review child/board.kicad_pcb --before board.kicad_pcb --tradeoffs \
  --receipt receipt.json --refill-record attest.json --loads loads.json --checks checks.json \
  --charge charge.json --pitch "$pitch" --refine > pair.json
```

## Reading the results

All three full reports repeated byte-for-byte across the two hash seeds, including the order and IDs of all 55 trials. The nine shortlisted edits staged independently. KiCad CLI 10.0.9 reported zero errors and zero unconnected items on reopening all nine saved copies. Warning counts by type matched their archived parents, with 31 warnings on Lights, 69 on Clip and 276 on Rails. These include library and silkscreen warnings. KiCad also printed a startup diagnostic about a missing API schema. The CLI saved the boards and produced readable DRC reports. This check did not exercise the API or verify schematic parity.

Each paired comparison uses the child read back from disk, including filled polygons. Tables count resized segments, added segments, new vias and new pour outlines, in that order. A pour can clip or split during refill. Board rise is modeled above ambient with the supplied heat inputs. Land flags indicate possible heating imbalance during assembly. An omitted metric is unknown.

Ranges span numerical samples only. Charge uses a 1 V source with the other conductors clamped to zero, including a shifted fine-grid check. It does not predict the victim's operating voltage. Panel spacing can differ between pairs, so each receiver result carries its own matched parent. A lower DC loss alone does not establish an improved circuit.

## Lights

Both full reports were byte-identical. The 19 automatic trials yielded these three independent follow-up copies of parent `3ab41dc1dab5`. The DC grid requests began at 0.30614 mm.

| Trial | ID | Widths / tracks / vias / pours | DC loss (µW) | Max drop (mV) | Sense magnitude (µV) | VCC → /SIG_IN (fF), paired parent → child | Land flags |
|---|---|---|---:|---:|---:|---|---:|
| Parent | — | — | 310.4–315.4 | 3.130–3.173 | 19.08–19.93 | See each matched pair | 0 |
| Width | `9d571f7dc45433c8` | 22 / 0 / 0 / 0 | 137.9–139.9 | 1.266–1.283 | 19.30–19.35 | 32.26–33.29 → 33.56–34.36 | 2 |
| Combined | `cbfa58e9d996432e` | 22 / 2 / 1 / 5 | 53.57–54.41 | 0.470–0.478 | 44.81–45.02 | 32.44–33.42 → 65.74–67.18 | 1 |
| Quiet | `315dc873d375d42c` | 22 / 4 / 13 / 4 | 255.3–258.8 | 2.476–2.507 | 17.35–17.36 | 31.99–33.38 → 29.57–31.06 | 2 |

The combined edit had the lowest loss and drop. Sense error more than doubled and receiver capacitance roughly doubled on this probe. Quiet lowered those two quantities and reduced modeled magnetic pickup from 67.53–72.32 to 49.67–54.34 µV, while adding 13 drills. All three created land-balance warnings. These are separate review candidates, each carrying a different cost.

## Clip

The two reports were byte-identical with 17 variants. Three shortlisted edits used parent `2a2a8a9fa4a8` and a first requested DC pitch of 0.62589 mm.

| Trial | ID | Widths / tracks / vias / pours | DC loss (µW) | Max drop (µV) | Board rise (K) | vcc → in (fF), paired parent → child |
|---|---|---|---:|---:|---:|---|
| Parent | — | — | 4.166–4.195 | 239.96–240.49 | 3.970–3.996 | See each matched pair |
| Width | `fc78cb756a656017` | 6 / 0 / 0 / 0 | 1.925–1.945 | 78.44–78.73 | 3.856–3.879 | 2.25–3.32 → 2.45–3.51 |
| Combined | `2d0aa0926d4d40b9` | 11 / 2 / 3 / 15 | 0.747–0.768 | 63.02–64.21 | 3.299–3.314 | 2.63–3.89 → 11.80–13.23 |
| Quiet | `10137764419dc6a1` | 11 / 1 / 0 / 1 | 2.332–2.364 | 174.31–174.80 | 3.952–3.977 | 2.25–3.32 → 2.21–3.24 |

The combined edit reduced loss, drop and modeled temperature rise, with a clear increase in receiver capacitance. Width alone cut loss by more than half. Both width and quiet had overlapping receiver ranges with their respective parents. All three reference-sense and magnetic-pickup ranges overlapped the parent. The quiet label describes a design intent.

## Rails

Both full reports repeated byte-for-byte with 19 variants on parent `1949aedd1205`. The first requested DC pitch was 1.07872 mm. Two of the three paired checks returned a hold. Their independent readings below receive no comparative credit.

| Trial | ID | Widths / tracks / vias / pours | DC loss (µW) | Max drop (mV) | Board rise (K) | Signed reference sense (µV) | Paired result |
|---|---|---|---:|---:|---:|---|---|
| Parent | — | — | 1756.7–1773.2 | 10.347–10.454 | 28.905–29.220 | −3.451 to −3.021 | Baseline |
| Width | `ffa8be49956a028a` | 34 / 0 / 0 / 0 | 904.4–912.5 | 4.086–4.114 | 26.897–27.184 | −3.451 to −3.021 | Held |
| Combined | `6d917aabf3798305` | 42 / 2 / 15 / 31 | 151.4–152.9 | 2.699–2.708 | 17.649–17.871 | +10.094 to +10.465 | Screen only |
| Quiet | `7e92c9ed1b5edd76` | 42 / 1 / 14 / 30 | 177.8–179.1 | 2.699–2.704 | 17.651–17.873 | Withheld | Held |

- **Width** returned unresolved charge signs for the reference and exterior terms on the 12VAC probe.
- **Combined** reduced loss and drop while increasing reference-sense error and reversing its sign. The small modeled 12VAC → +5V coupling fell from 0.0678–0.0754 to 0.0254–0.0287 fF. The charge and conduction checks address different effects.
- **Quiet** had a transient coupling polarity reversal between numerical samples. Its independent readings remain visible. The solver withheld the paired pickup and sense measurements.

The combined and quiet pairs used the frozen solver's geometry-based larger panel budget. The width pair used the ordinary budget. No mesh was selected after inspecting a measured sign.

## Limits

These are nine related edits on three archived drafts. They cannot measure how often a fresh placement or routing search succeeds. All nine checks matched the parent, staged route inventory, loads, checks and charge request. Seven returned `screen_only`. The two Rails holds returned exit code 1. None is an automatic recommendation.

Refinement requested the initial spacing, half and quarter spacing for the paired solve. The board heat comparison retained two thermal grids where the third could not increase resolution. The held Rails quiet child has independent readings only. Every paired run used one numerical worker, took 23–93 seconds and peaked below 761 MiB RSS in this environment. Runtime excludes staging and native editing.
