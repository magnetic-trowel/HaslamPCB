<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Review a switched power stage

Use Haslam Review 0.6 or later. A bypass can carry substantial pulse
current even if its mean current is zero. A thinner switch trace may
reduce capacitance and still waste more power overall. Measure both on
the actual saved copper. Keep feedback, drop and return costs separate.

## Get the excitation right

1. Identify the topology, commutating devices, bypass, output capacitor,
   bootstrap, fast nodes and sensitive pins from the schematic. Confirm
   the mode, load, input voltage and frequency. A burst rate alone is
   insufficient to reconstruct the switching current.
2. Draw the on and off paths. Subtract their branch currents. Trace that
   difference around the fast loop in order, including the return. In an
   integrated synchronous buck this often runs from the local input
   capacitor into VIN and from PGND back to that capacitor. In a boost,
   inspect the rectifier and output capacitor. Follow actual pad functions.
   The output inductor path can carry DC and see large voltage swings
   while carrying little of the fast current step.
3. Give the program the simultaneous **mean** currents in `loads.json`.
   Use positive amperes into copper. Include the DC return, including
   shared branches. Omit zero injections. Never substitute RMS or peak.
   Confirm the copper thickness, layer spacing and dielectric assumptions.
4. In [checks.json](checks.md), declare the loop, swing, full change in
   current, frequency and rise/fall **durations in seconds** for each
   condition. Duty runs between edge midpoints. Use full linear ramps.
   Record any conversion from measured 10–90% times as an assumption.
   `hard_edges` counts dissipative edges per cycle, either 1 or 2.
   Document the source of the values, including uncertain edge speeds.

The example below describes a hypothetical integrated buck. A 2 A step at
40% duty gives an ideal 0.8 A mean on the input in continuous conduction.
Supply the other mean currents separately. Replace every name and value.

```json
{
  "compact_nets":["SW"],
  "preserve_nets":["FB","BST"],
  "loops":{"bypass":{"drive":[["VIN","C1.1","U1.1"],["GND","U1.2","C1.2"]]}},
  "switching":{
    "schema":"haslam.review.switching/1",
    "loads":"mean","operating":"run","hard_edges":2,
    "nodes":{"SW":{
      "drive":"bypass",
      "source":"Illustrative PWM operating case",
      "assumptions":["Both edges hard","One local bypass","Linear 8 ns ramps"],
      "corners":[
        {"name":"run","frequency_Hz":500000,"swing_V":12,"current_A":2,
         "duty":0.4,"rise_s":8e-9,"fall_s":8e-9},
        {"name":"fast","frequency_Hz":500000,"swing_V":12,"current_A":2,
         "duty":0.4,"rise_s":4e-9,"fall_s":4e-9}
      ],
      "observations":{
        "victims":["FB"],"followers":["BST"],
        "source":"Schematic and bootstrap connection",
        "assumptions":["Check BST fixed and tracking SW","FB held at AC ground"]
      }
    }}
  }
}
```

`observations` is optional. Use actual nets, empty lists where appropriate
and a distinct name for each conductor. Victims are clamped for the
electric calculation. A follower moves by the same voltage as the switch in
one sensitivity case. Only list it if the circuit supports that hypothesis.
Add a separate `receiver` and `di_dt_A_per_s` to the loop for magnetic
pickup. Check shared impedance and the signed DC sense offset as applicable.

### Check alternative bypass paths

Version 0.6.1 reports possible commutation paths in the `--netlist`
handoff. Use the schematic to check device roles, pin numbers and diode
polarity. A named switch pin can also be a sense connection. For a bank
of parallel capacitors, `bank_to_confirm` includes the printed values and
both contacts. The short pad span is only a way to order questions.
Actual sharing depends on bypass and mounting impedance over frequency.

On a measured loop, `parallel_bypass` uses the identified two-terminal C
footprints on the same two nets. A static sheet screen transfers a fraction
`f` of the loop current at **both** pads. The resistance change in mΩ is
`slope_mohm*f + quadratic_mohm*f*f`. This is one possible substitution
at a time, at equal phase with the original. A missing result is unknown.
Static sensitivity can identify where the choice matters. It cannot
predict the AC split or establish a physically optimal fraction.

To test a complete change of pulse path, add another entry to `loops`
using the indicated `drive` and verified contact layers. For example,
with a second capacitor in the opposite orientation, add
`"other":{"drive":[["VIN","C2.2","U1.1"],["GND","U1.2","C2.1"]]}`.
Add `"alternate_drives":["other"]` to the switching node. Repeat the same
receiver and slew settings if applicable. The program solves the new AC
distribution at the same operating points. Each drive is a separate
scenario. The original remains the default. A single switched node adds
`alternate_layout_W/SW/other` to the frontier using the same mean load
and voltage edges. Never sum scenarios or average their losses to infer
shared current. If the ranking depends on the chosen capacitor, report
that dependence and request impedance data or a circuit solution.

### Solve a parallel bank

When reliable models are available, keep the named loops above. They
must traverse the same rails in the same order, changing **both** pins
of one populated two-terminal component. Verify contact layers, polarities
and assembly options. Replace the one-bypass assumption in the waveform.
Add a `bank` property to the node in `switching.nodes`. The following
illustration uses one series RLC and one table. The sparse table demonstrates
units only. Use measured or qualified data spaced closely across resonances.

```json
{
  "source":"Illustration only, replace with data and revision",
  "assumptions":["Effective values under bias at the operating temperature",
                 "No board mounting impedance in these component models"],
  "max_Hz":10000000,
  "branches":{
    "bypass":{"C_F":1e-7,"ESR_ohm":0.03,"ESL_H":8e-10},
    "other":{"Z_ohm":[[500000,0.08,-0.03],[2000000,0.07,0],[10000000,0.09,0.15]]}
  }
}
```

- Include exactly the main drive and all alternate drive names. Each
  `Z_ohm` row is [frequency in Hz, real Ω, imaginary Ω] with positive
  imaginary inductive. Supply increasing frequencies spanning all carriers
  through `max_Hz`. Interpolation uses log frequency and linear real and
  imaginary parts. Magnitude alone is insufficient. Keep the declared
  model conditions valid for every corner or run separate cases.
- The solver shares the specified total step between ports at each
  harmonic. It includes geometry, shared returns, lateral redistribution
  and mutual impedance. Look at `branch_rms_A`, `check_path` and
  `peak_transfer` under `bank`. A branch can carry more than the total at
  a resonant harmonic. Check the excitation there, model sensitivity,
  ripple rating and heating. Inspect all branches, including the return.
  Width and via suggestions use the RMS current patterns from this model.
- Compare the finite-band subtotal `bank_layout_band_W` for a single node.
  Set `prefer` to that name in a portfolio, or use
  `review_trials.py --prefer bank_layout_band_W` with the optional host.
  It includes mean DC, bank copper through `through_Hz` and hard-edge PCB
  charging. Component ESR heating is a separate axis. The default
  `layout_W`, contact sensitivities and pickup still describe the imposed
  loop. Never add the imposed and shared estimates.
- The model stops at the last covered harmonic, at most 4096. Omitted
  current variance is **not a loss bound**. Investigate truncation and
  any peak near the band edge before selecting. The solve assumes ideal
  electrodes and DC barrels. It leaves out other terminations and chip
  paths. With unknown impedances, use the separate drives and state what
  remains uncertain.

## Decide what to try

```sh
haslam-review board.kicad_pcb --loads loads.json --checks checks.json --pitch 0.5 --refine --assist > run.json
haslam-review --report run.json --next
haslam-review --report run.json --variant all
```

- Check the most expensive pulse leg and both of its contacts. If the
  capacitor is far from its pins, try a placement change and reroute.
  Otherwise reinforce the constriction and its return together. Inspect
  where a proposed pour would displace another rail.
- In version 0.6.1, read `contact_sensitivity` when present. Confirm
  exposed pads, tabs and sense pins from the pinout. A passive sheet
  normally gives a nonpositive initial slope for another same-net pad.
  It provides no evidence that the pad can substitute electrically.
  Exclude sense-only pins. For a physically confirmed fraction `f`
  transferred from the assumed pin to one other power pin, the change
  in the isolated leg's DC resistance on this mesh is
  `slope_mohm*f + quadratic_mohm*f*f` in mΩ. A missing term is unknown.
  Never add these individual responses across multiple transfers.
  Check simultaneous loads, pulse excitation and package constraints
  separately. Confirm the split across parallel capacitors as well.
- Inspect `via_sections` at the indicated mesh. Each section starts at
  the reported layer. Mean current is signed toward the next deeper
  layer. Pulse RMS covers only the retained harmonics. An unloaded
  conductor can still carry induced currents. A missing mean is unknown.
  Treat these as investigation locations. Mesh and package assumptions
  can materially change local sharing even when net power is similar.
- With permission, add `"explore_width":true` inside the selected node for
  trials that widen a loaded switch branch. Add `"explore_path":true`
  for a replacement path on a supported two-terminal branch.
  `"explore_vias":true` allows parallel through-vias with local access
  tracks at loaded switch transitions. Check the actual currents at each
  barrel after refill. A nearby idle via may do little. Via and path
  trials need explicit `observations`. Keep deliberate necks, RF, controlled
  impedance, reference and sensitive copper in `preserve_nets`. Naming an
  observation alone does not protect a net from other edit types.
- In 0.6.1, inspect `branch-flare` when a wide pad feeds a narrow neck.
  One candidate grows within the existing switch-node hull. A separate
  width proposal can balance sheet loss against area-related charging.
  For other editable rails, `transition_array` identifies added barrels
  at loaded crossings. Compare a network that reserves via positions
  before pouring with one that fits vias around existing copper.
  Verify drill spacing, tenting and paste clearance in the editor.
- Read `costs_uW` as a screen. Proposed changes use resistance and area
  ratios before refill. Include the unchanged board, a compact alternative
  and a contrasting branch treatment when available. Follow the
  [edit workflow](improve.md) to stage, refill and compare each independent
  copy under the original rules. Inspect the real terminal and copper
  geometry whenever an alternative is blocked.
- Run `haslam-review --report comparison.json --next`. On one switching
  node the default `layout_W` adds simultaneous mean DC, extra loop pulse
  loss and hard-edge board charging with other conductors fixed. `probe_W`
  and `total_uW` remain mean DC. In `switching.paired`, positive values
  are savings from input at matched refinement levels. Mesh ranges describe
  numerical sensitivity. Overlap leaves direction unresolved. Read
  `switching.alternatives` for the cost of protecting another axis and
  `--summary --limit 0` for all choices. Keep unresolved options.
- In a comparison, `switching.focus` gives the smaller set of alternatives
  worth comparing on the layout subtotal and each fixed-potential victim.
  With the bank subtotal it includes component ESR. Touching mesh ranges
  survive. Other goals such as magnetic pickup, area and thermal limits can
  favor a different layout. The recommendation and full table stay intact.
- A `discarded_electric_mesh` records a failed coarse coupling estimate.
  With `--refine` the reviewer requires two consecutive positive estimates
  at increasing panel densities before using that result. Check their
  spread. An unresolved or missing victim is never evidence of isolation.
- The 0.6.1 nominal AC solve uses current imposed at ideal pad contacts.
  `linked_layout_W` replaces its pulse term with a separate source field
  including direct pin-to-pin paths and idealized pad spreading.
  `straight_links_pulse_uW` and `straight_links_rms_A` show that case on
  the chosen copy. Never sum these scenarios. A ranking reversal calls
  for actual package paths or a check with the complete circuit. Neither
  assumption bounds the result. The separate magnetic pickup screen
  still needs a closed loop and uses the declared links.
- Check `clamped_uA` and the closest or facing copper in `witness`. The
  largest displacement is a location to investigate. Actual disturbance
  depends on impedance, timing, magnetic coupling and the return. Try an
  offset or shorter aggressor away from the sensitive route. Reload the
  indicated saved choice, verify its `board_sha256` and rebuild the track
  index before editing. A UUID can change after a refill. Review signed
  `magnetic_mV` and `shared_mV` where available and compare
  `corner_switching_uW` separately from total loss. State what
  was traded for lower loss. Apply only requirements supplied by the user.

## Scope

Each node uses an ordered, centered trapezoid. The reviewer integrates
the mean-removed variance and estimates lateral redistribution and skin
effect over 4,096 harmonics. Check `unmodeled_variance_fraction` for
fast edges. The approximation uses one-sided slab impedance, DC barrels,
ideal component contacts and a reduced lateral field solve. It models
induced currents on other declared mean rails. Only the optional bank
calculation divides current between explicitly modeled capacitor ports.

Charging uses ½ C ΔV² times the number of hard edges and frequency.
The planar panel calculation approximates the dielectric as a uniform
slab. It omits component and vertical-wall capacitance. The tracking case
changes the excited conductors together. A third refinement of the current
keeps the second electric mesh. Additional corners show switching
sensitivity only. Recalculate each full load state with matching means.
Multiple switch nodes retain separate axes and default to DC ranking.
A coupled phased drive, burst packet or soft-switching transition needs
a suitable circuit model. Report missing evidence if unavailable.

These values cover layout contributions only. Do not infer converter
efficiency, device loss, stability, EMI compliance or a temperature limit.
Inductance stores energy which the circuit can recover. Do not add an
assumed inductive loss to this subtotal.
