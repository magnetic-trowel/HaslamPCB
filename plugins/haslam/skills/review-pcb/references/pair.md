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
