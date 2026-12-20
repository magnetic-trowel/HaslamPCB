<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Choose power routing for a new board

Start with [design.py](design.py). Put operating facts in the circuit and save routing choices in a separate JSON file beside it. Pick the objective from the brief. Decide fabrication permissions independently.

| Copy one policy | Objective | Via-in-pad |
|---|---|---|
| [power-policy.json](power-policy.json) | `cheapest` minimizes modeled cost among passing candidates | Board-wide veto. Use this starting point when the process is unknown. |
| [power-efficiency.json](power-efficiency.json) | `efficiency` minimizes resistive loss among passing candidates | Only GND may use an array. Assumes fabricator approval for filled, capped and planarized holes. |
| [Converter AC/DC example](../../../../routing/converter/policy.json) | `efficiency` with 400 Hz input and DC output | Board-wide veto. Use this combination for efficiency on standard fabrication. |
| [Thermal and harmonic example](../../../../routing/converter/hot-policy.json) | `efficiency` at 50 °C ambient with adaptive meshing, a fundamental and third harmonic | Board-wide veto. Replace the assumed spectrum with measured or specified RMS fractions. See [model limits](../../../../routing/converter/BATCH.md). |

To minimize loss without changing fabrication, **change only `objective` to `"efficiency"` in power-policy.json**. Permission lets the optimizer try an array where geometry allows. It may select zero vias.

## Adapt the example

1. Replace the `nets` keys with exact rail and ground names from the board brief. Check `out/netlist.json` for pad numbers. Include each return. The USB example models a 10 mA LED load, neglecting regulator ground and control currents. This illustrates one operating point. Check worst-case loads separately.
2. Set `amps` to RMS current and `hz` to 0 for DC or the AC frequency for that case. Use signed relative `injections` for current entering (+) and leaving (−) copper. Weights must balance. On VBUS, J1.1 feeds F101.1. On GND, Q201.2 feeds J1.2. Specify multi-load splits explicitly. For a frequency range, run separate cases including the return at each frequency.
3. Derive `drop_mv` per conductor from the round-trip voltage budget. Set `rise_c` from thermal headroom, `max_width_mm` from available space and `detour_mm` for bypasses. The example allows 15 mV per net and 10 °C rise. `budget` bounds the search to 1–32 candidates per net plus the original, default 6.
4. Set `max_parallel_vias` per net from 1–16, default 4. An existing barrel counts toward a row. One disables row growth. For plane links the cap applies per terminal. `plane_stitching` defaults to true and can be overridden per net. It needs overlapping filled copper. The USB policies only enable it on GND.
5. Keep board `via_in_pad` false for a hard veto. Omit that board key to allow only explicitly enabled nets. Board true allows every net unless disabled per net. Default is false. Check pad dimensions, drill pitch and vendor capabilities before opting in.
6. Replace illustrative rates with consistent marginal prices for copper area (`price_per_mm2`), length (`price_per_mm`), extra barrels (`price_per_via`) and the additional in-pad surcharge (`price_per_via_in_pad`). The surcharge is inactive under the veto. Once any rate is present, omitted rates are zero. Omit all rates for the track-area proxy. Compare any fixed process setup fees separately.

At nonzero frequency the solver includes same-net barrel mutual inductance automatically. No switch is needed. `via_partial_nh` already includes the signed `via_mutual_nh`. These values exclude the rest of the current loop. DC skips inductance. See [solver limits and geometry checks](../../../../routing/converter/README.md).

## Apply and verify

From the repository root with the haslam environment active, replace `my-board` with the design slug. Copy once, then edit the copy before routing.

```bash
D="$PWD/tools/research/llm-design/designs/my-board"
cp -n tools/research/llm-design/synth/examples/usb-led/power-policy.json "$D/power-policy.json"
```

For Elastic, pass the policy before placement and routing. Use the actual input board path.

```bash
python -m haslam.elastic input.kicad_pcb routed.kicad_pcb \
  --optimization "$D/power-policy.json" --report elastic.json
```

Check `power_plan`, `power.checked` and `power.accepted`. Require a `pass` for each requested net under `power.nets`. Review `selected` loss, drop, rise, density and barrel currents alongside `trials` and `via_sites`. Check KiCad DRC and connectivity separately.

For the staged pipeline, run after the preceding gates. Apply the same setting to every layout seed in a fresh run. The policy affects the post-route copper pass here.

```bash
export HASLAM_LAYOUT_SET="power_copper.optimization=$D/power-policy.json"
python tools/research/llm-design/synth/scripts/pipeline.py "$D" layout --seed 1
```

Check each seed's `eval/layout_set.json` and `eval/power_copper.json` under `planned.optimization`. Investigate missing results, failures or rollbacks in `eval/power_copper.log`. A file beside design.py alone does not activate the policy.
