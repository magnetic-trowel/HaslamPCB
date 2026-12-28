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
  exposed pads, tabs and sense pins from the pinout. A negative
  `slope_mohm` means a small transfer to that other pin would reduce
  the leg's DC resistance cost. It is a local derivative per unit
  fraction at zero. A whole-pin switch or a different AC drive
  requires a new solve. Exclude sense-only pins. Check physical current
  sharing and parallel capacitors before locking in the excitation.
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
induced currents on other declared mean rails. It does not infer how
parallel capacitors or package impedances divide the current.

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
