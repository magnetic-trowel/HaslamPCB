<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Is the saved revision better?

Use one call on two complete drawings with the same electrical design.
Keep the original on disk. Run this from the directory containing the
files. Keep the correct project and rules beside each drawing. Paths can
point to different project directories.

```sh
haslam-review trial.kicad_pcb --before original.kicad_pcb --loads loads.json --checks checks.json --charge sources.json --tradeoffs --pitch auto --refine
```

The portable equivalent is `python -I "<skill>/scripts/haslam-review.pyz"`
followed by the same arguments. The output is the comparison. Read it
directly. A plain `--before` report without `--tradeoffs` is a different
report and cannot later regenerate these ranges.

* Supply [actual balanced currents](checks.md). Repeat the call for each
  simultaneous state. If unknown, measure resistance with `--two-pad`
  separately. Avoid inferring load from trace width.
* Optional `--checks` can include the [loop, sense paths](switching.md),
  [heat conditions](heat.md) and protected nets. If thermal inputs are
  supplied separately, put their object under the `heat` key of the
  same checks object. Optional `--charge`
  takes [the driven net and sensitive nets](charge.md). Use both when
  supported. Omitted measurements are unknown.
* For a staged alternative include `--receipt trial.json` with the
  original staging response and reproduce its operating inputs. Read
  `staged` for the matched context and whether its parent was this
  baseline. A staged result still needs a native refill and DRC.
* If an editor verified the exact fill inputs and output, include
  `--refill-record trial-refill.json`. Never generate evidence from the
  file hash alone. An edited layer with copied islands may need native
  refill even if its resistance looks attractive.
* Use a common numeric `--pitch` in mm when replaying a previous test or
  using a partial outline. The paired check requests two resolutions.
  `--refine` adds a third and shifts the finer electrostatic grid.
  Check reported repeats and closure sensitivity. A third request may
  encounter the same numerical limit. It cannot guarantee convergence.

## Read only the short reply first

1. Check `status`, `holds`, `flags` and `terminal_changes`. Exit 1 means
   some evidence was withheld. A local `screen_only` comparison still
   requires native refill, connectivity, DRC, schematic and access checks.
2. Use `order` for the measurement columns, first before and then after.
   `vs_input` gives changes separated across the numerical samples.
   Inspect the actual intervals and `signed` for cancellation. A smaller
   loop or lower DC loss can coincide with a hotter device or more
   shared-return pickup.
3. Check `charge.sources` independently. Coupling in pF is charge per
   volt into a clamped receiver. Multiply by 1,000 for fC/V. A higher
   value may matter even if the receiver draws almost no average current.
   Its effect depends on edge rate, impedance and margin.
4. Compare `land_warnings` by component, even when the totals match.
   Inspect changes in pour connections and assembly balance with the
   editor. Flag any assumption whose failure could change the choice.
5. Preserve both candidates on a tradeoff. Say which one to use under a
   specific priority, what evidence would change that decision, and
   which checks are still missing. A numeric threshold comes from the
   design brief. There is no overall score.

For multiple placements, blank-board trials, full harmonics, exact samples
or independent simulation receipts, use the [portfolio](measurement.md).
For charge reciprocity, grid details and residuals, repeat the
[charge-only command](charge.md).

## Inspect saved alternatives without another solve

Save the charged portfolio output, including any hold. Read the short
handoff first. For a particular alternative, replace `ID` with its exact
identifier from the report.

```sh
haslam-review --portfolio portfolio.json --tradeoffs --charge sources.json --refine > menu.json
haslam-review --report menu.json --handoff
haslam-review --report menu.json --variant ID
```

* `inspect` lists separated minima on the displayed axes. `higher` and
  `higher_charge` show costs relative to the baseline. In a blank study
  the baseline can be just the first candidate. `also_retained` lists
  options without a minimum, including their separated improvements
  and costs. An empty object means no separated change is listed.
  Preserve `retained`. Use `polarity_changed` to find sign changes by
  the same names as the displayed values. A smaller magnitude alone
  does not establish a better receiver response.
* Read `unresolved`, `inspect_flags`, `not_shown` and the original
  report for gaps, signs, closer alternatives and remaining harmonics.
  A hold returns the complete `pending_review` list instead of minima.
  No measurement is inferred from a missing record. `not_shown` counts
  omitted measurement axes. It does not count designs or imply full
  physics coverage. The ranges span tested models and grids. Numerical
  agreement can still miss a different contact or grid assumption.
  Rerun the first command for old files lacking `charge.diagnostic_only`.
* `--variant ID` returns values in the indicated order, including signed
  measurements and separate charge ranges for each source. An older
  report may omit the build and individual net costs. Check the current
  drawing hashes against the saved ones. Recompute after any change.
* Check `net_loss_uW/NET` and `net_drop_uV/NET` even when the total loss
  drops. Less ground copper can increase a reference error. Read `build`
  for assumed materials and `heat_coverage` for simulated layouts.
  Single-net rise omits other nets and devices. Empty lists mean no
  corresponding thermal result. A saved screen never clears native gates.

## Keep both proposals

Give the deterministic tool and the designer separate copies of the same
parent. Check that both changed the intended copper. Never count an
unchanged parent twice. If one fails, report the failure and retain the
other. Put the inputs in a [portfolio file](measurement.md) with named
boards, a baseline, balanced loads and the same checks for all. For example,
adapt the terminal names and loads in this minimal file.

```json
{"baseline":"input","boards":{"input":"board.kicad_pcb","designer":"manual.kicad_pcb","automatic":"auto.kicad_pcb"},"loads":{"VIN":{"J1.1":1,"U1.1":-1},"GND":{"U1.2":1,"J1.2":-1}},"pitch_mm":0.25}
```

```sh
haslam-review --portfolio portfolio.json --tradeoffs --charge sources.json --refine
```

Read ordinary measurements in `order`, then charge ranges in
`charge.order`. Each source uses the same grids for all comparable
copies. Compare named victims separately. `retained` keeps a copy when
a lower-loss rival could worsen pickup, exterior field or drive charge.
A separated minimum on one axis is only a reason to inspect a layout.
No overall choice is issued. A hold suspends elimination. Revisit every
withheld copy, check the per-board land warnings and compare edits
individually for changes to terminals or reliefs. One-volt charge assumes
clamped conductors. Use the actual receiver and edge for final validation.
Keep native DRC and independent signoff separate from this screen.
