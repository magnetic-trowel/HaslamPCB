# Choosing moves with uncertain contact currents

This opt-in Stage 03 experiment compares poses over a continuous set of
contact allocations. It never assigns the actual package split, edits a
board, or certifies a layout. Preserve the existing geometry, fabrication,
exit, intrusion, refill, DC, temperature and assembly checks.

## Scope of the model

A corner is a complete physical allocation of one fixed demand. A single
nonnegative vector of weights summing to one mixes the corner currents.
Use a common frequency and phase reference, port order, load and passive
source loops. Shares apply to the full waveform, including its DC part.
If independent groups can vary, include all combinations that are possible.
If sharing can change with frequency, temperature or time, this fixed-share
model may exclude real states. Keep such designs unresolved. Refit on
each new geometry. Never interpolate poses or combine separate worst loads
as simultaneous watts.

For explicit harmonics, share_moves.response takes one row per corner of
the DC drives, pulse and imposed phasors. Remote and local sources repartition
by port_moves.solve at every harmonic. Each solution depends linearly on
the forcing. Consequently the real Gram matrix of the complex responses
gives the loss for every mixture. The split minimizing the largest via
current can be interior even if every corner overloads a different via.

For Stage 12 periodic operation, supply two matched matrices and one map
per corner. A row current in winding, remote, local order multiplies the map
on the right. The local minus remote rows must remain invariant. This keeps
the circulating RLC dynamics fixed while the forcing changes. Evaluate
corners and pair midpoints with cycle_energy.partition and polarize the
quadratic observables. Independent state factorizations can differ by an
orthogonal transformation. Mixing their rows directly corrupts the phase
information.

With keep_moments=True, family.moment(weights) returns the full second
moment in the extracted physical drive basis, including DC exactly once.
Storage scales as the square of both corner count and port count. Use it
with Stage 08 contact_envelope.heat on the same ordered signed sample
factors. Keep interface, lead, foil and barrel ownership distinct. Replace
any duplicate heat sources first. A loss or current witness need not be
the most severe thermal case.

## Matched supply and return

Use split_pairs to build a compact pulse-only probe. Provide unique pad
UUIDs. Order sources as remote then bypasses. Align supply and ground load
IDs explicitly. This probe omits winding-path copper. Use periodic with a
full basis for that path.

```python
from haslam.stage import refill_ports, share_moves

pairs = share_moves.split_pairs(sources, loads)
back = share_moves.split_pairs(return_sources, return_loads, reverse=True)
rail = refill_ports.extract(board, fills, supply_net, pairs, pitch=h,
                            exact_pitch=True, retry=True)
ground = refill_ports.extract(board, fills, ground_net, back, pitch=h,
                              exact_pitch=True, retry=True)
family = share_moves.pulse_family(rail, ground, case, buck=True,
                                  omitted_cell_caps=omissions)
```

The compact basis uses one column per source to a common sink plus one
transfer to each additional sink. With M sources and K sinks this needs
M + K − 1 unit solves per conductor when native voltages are available.
Measure runtime separately. Port count alone does not determine mesh cost.

Use Stage 07 exact_pitch with Stage 12 terminal_model. A missing pitch hook
fails explicitly. An optional retry handles small native reciprocity errors
only. It requires the original per-port energy checks, identical span keys
and node counts, consistent signed currents under both sum and difference
excitations, agreement of both polarizations with both native values, and
a positive semidefinite result. Inspect Ports.extraction and diagnostics.
There is no automatic pitch relaxation or recovery of missing terminals.

## Decisions and witnesses

* Use rank on matched pose and scenario dictionaries. Each entry is a
  Family. Sections carry physical net and oriented span identities. Only
  compare equivalent drive definitions, extraction scope and demand.
  Conditional or forced stress is retained. Restoring current margin can
  increase loss. Such a proposal is a stress tradeoff. Keep the incumbent.
* Stage 08 contact_envelope.minimum bounds the smallest saving over all
  shares, including off-diagonal terms. A positive lower bound indicates
  a modeled improvement. A negative witness gives a reproducible reversal.
  Check compare at multiple exact pitches. Observed drift is empirical.
* For each section, the Euclidean norm of its signed waveform is convex,
  so its maximum occurs at a corner. To reject every split, minimax uses
  supporting projections of these norms. Each LP proposes a common split.
  Nonnegative dual weights summing to at most one combine the projections.
  Their minimum over corners lower bounds every split. Only this recomputed
  bound can reject. The achieved peak upper bounds the optimum. Keep the
  residual gap and the witness. Combine separate scenarios in one minimax
  call only if the split must be common across them.
* Recalculate the two-net loss and RMS after a Stage 07 proposal. Use
  bridge_trial with a separate host_cuts.screen certificate from the same
  refill on signed **unit** patterns matching the ordered port pairs.
  Pass the actual stack depths, original drill inventory and rise budget.
  Keep the planner's full-demand screen separately. Every edited section
  must be a singleton graph bridge with matching signed transfers. The
  current per unit pattern is then fixed by charge conservation. Changing
  its series resistance by Δr adds Δr times the outer product of that
  transfer to the port matrix. Source partition still needs a new solve.
* bridge_band only applies to one edited physical span, unchanged ideal
  lands, fixed external excitation, fixed temperature and passive linear
  impedances. At each frequency its current magnitude is proportional to
  1 / |Z + r| with Re Z ≥ 0, or fixed by a current source. Lower resistance
  cannot lower its RMS. Divide the old RMS by the largest allowed capacity
  to obtain a lower bound over the whole range. cannot_cover_all means at
  least one required corner fails. cannot_cover_any means one required
  case excludes every split. Neither flag authorizes a drill, a change to
  a package, or a change of demand. Geometry, inductance, conductivity,
  control or topology changes invalidate this shortcut.

## Reproduction

Use the Stage 03 branch with J108-64fa and J112-energy or J104-4c9c available.
Keep Stage 01 feedback hooks and Stage 07 exact pitch in combined runs.
The probe compares a fast contact bank to finer independent reassembly.
The 1 A illustrative ceiling is a numerical stress test. Run both commands
also without --vary at start 0 for the fixed terminal control.

```sh
python -m pytest -q haslam/tests/test_stage_share_moves.py
python tools/research/elastic/stage_share_probe.py --vary --start 64 --count 64
python tools/research/elastic/stage_share_probe.py --vary --start 64 --count 64 --pitch .16 --direct
```

Compare first with gated on the finer run for the same seed. Both have the
same all-corner section filter when a qualifying alternative exists.
Gated uses only the first source case and first sink for its loss ranking.
Report initial overloads separately. If every alternative overloads at some
corner, keep the case unresolved. No result from this probe clears a host.

## Replaying tied repairs

Use price_tiers with a finite, prevalidated offer catalog and an evaluator
that rebuilds both electrical and thermal geometry for every option. Supply
every required case in each response. Include more expensive combinations
explicitly if lower-cost edits can fail after redistribution. A catalog
that removes supersets cannot search those combinations. The function
finishes all equal-cost choices before returning a shortlist. It continues
to the next cost only if no current offer is within every specified model.
A missing check, unknown state or failed check cannot qualify an offer.
Always re-evaluate in the complete host.

The Stage 04 fixed_drive callback can test a prescribed moment. Use a
compatible signed stack revision. J104-aef2 and the exact J112-sharing
temperature adapter were tested here with J108-64fa. With J108-5058
the two half-barrel resistances need their own updates when temperatures
change. Keep the terminal-work check active. Re-evaluate sharing and all
relevant source cases after any material or geometry change.

For native half resistance support on J108-5058, use J104-5007 with
J112-sharing followed by J112-halves. Preserve the Stage 04 opportunity
ordering when combining the Stage 01 feedback hooks. Keep the reference
stack cold and account for each dissipative sample once. The frozen
bridge interval is inapplicable to simultaneous temperature changes.
