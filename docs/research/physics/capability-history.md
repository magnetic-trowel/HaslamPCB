# Converter capability audit through M19m

The strongest evidence of regression is a change of entry point. A benchmark of
a new board family acquired its own proposal generator, physics and selection
loop. Passing that benchmark does not require the previous generator to run.
This happened more than once. M14b explicitly reconnected evolution after M14.
M16o.6 revisited continuous widening after host conditioning. M19i changed
the host and the route representation again.

## Evidence and limits

This audit follows the milestone requests in the conversation and the history
from d7d147be through 8d042f66, plus the M19m working tree. A path census
found 490 non-merge commits touching 1,172 distinct paths under
`tools/research/buck`, `tools/research/converter` and
`haslam/src/haslam/stage`. All 1,172 paths still existed at inspection.
There were 116 non-merge commits touching the two roadmaps below. These counts
overlap. Reproduce from the engine checkout with
`git log --no-merges --format=%h --name-only d7d147be^..8d042f66 -- tools/research/buck tools/research/converter haslam/src/haslam/stage`.
This is a history and source audit, including selected call-site checks,
not a line-by-line review of every diff or a fresh rerun of every study.
File survival does not prove behavior, compatibility or deployment.

Evidence anchors are [the buck roadmap](buck-engine.md) for M1–12 and M19,
[the synthesis studies](converter-synthesis.md) for M13–18 and
[M18g](converter-m18g.md), [M18h](converter-m18h.md), [M18i](converter-m18i.md).
In the tables, B means `tools/research/buck`, C means
`tools/research/converter`, S means `haslam/src/haslam/stage`. Python
suffixes are omitted. Active means called in the M19m solar search.
Partial means the same goal has a narrower or different implementation.
Separate means retained in another workflow. Missing means no matching
operation identified on this search path. Unverified means previous results
do not establish transfer. Studies with mixed outcomes are included to avoid
turning an experimental option into a mandatory default.

## Three different paths

* **Host design request** — C/host19 explicitly accepts M18h and M18i.
  S/converter binds a recipe. The stage menu and host integration own placement
  and external feeds. A new C/trial19 script does not update this interface.
* **General routing** — `route/power_copper.py` has policy-controlled
  `route/copper_opt.py` edits. Its `_arrays` considers existing track-fed
  vias and its plane-hole accounting prices side effects. The hot-loop return
  array in `route/critical_modules.py` has a different job. Finding either
  implementation gives no evidence that a solar candidate was offered one.
* **Solar comparison** — C/bench19m.run selects C/trial19m.solve for the M arm.
  Starts alternate with S/redistribute.descend. S/redistribute.negotiate uses
  S/gridhost and S/shoulder. S/boundary.evolve changes the copper envelope.
  C/loops19m.estimate supplies loop terms. C/trial19m.choose ranks a front
  and returns one index. Release and independent replay are separate from the
  timed search. An import in a helper shared with another trial is insufficient.

### Parallel vias, traced to concrete call sites

1. 30917744, M16o.10, C/copper16w.twin ranks solved barrel loss for loaded
   edits. The option required a positive power-refinement budget. On the
   [recorded boost replay](converter-m16o10-evidence.json), drill pairs alone
   reduced copper loss from 121.21 to 115.23 mW and increased internal pickup
   from 0.719 to 0.876 mV. Four pairs with shorter, wider paths, fills and a
   compact return achieved 37.58 mW and 0.511 mV. Attribution to pairs alone
   would be incorrect. Nine more drills in that arrangement saved 0.006 mW.
2. a16caab9 and 91888f49, S/spread.proposals checks shared capture on two
   layers. Callers include C/finish19e, trial19f, trial19g and trial19h.
   C/check19e has positive and empty-capture controls. Ground stitching also
   runs separately in C/families19g and evolve19h via repair19g.stitches.
3. 5701ce0d moved the study to four layers. C/core19i imports stitches
   without calling it. No S/spread.proposals or C/copper16w.twin call was
   identified in the subsequent solar solve. The two-layer intersection
   cannot simply be assumed valid through inner planes. Ordinary escape
   vias remain, so counting holes alone misses this regression.
4. M19m S/barrelbank and C/contacts19m test terminal banks separately from
   the frozen comparison. C/parallel19m tests parallel copper. These add a
   useful terminal case. Neither by itself restores loss-ranked pairing of
   arbitrary route vias or return-plane stitching during evolution.

## What survived and where it matters

| Milestone and example revision | Capability and source anchors | Solar status and disposition |
|---|---|---|
| M1–2 aabf0877, 807feab2 | Geometry-native magnetic and charge references, adaptive assembly and independent FEM, B/magnetic, electric, field2, fem2 | Separate. Retain oblique, slotted-plane, via and coupled coupons as qualification controls. Solar sheet and loop checks cover only part of this. |
| M3–4.6 4b8882d5, 60c6744d, 51ac2fe3, a4dd5ba4 | Switched periodic circuit, passive reduction, through-thickness diffusion, accelerated solves, spatial heat, B/buck3, passive4, diffusion, depth_reference, cycle45, network46 | Partial. Harmonic loop and heat estimates cannot inherit the original transient, diffusion or SPICE accuracy. Qualify a matching four-switch circuit first. |
| M5 0044035d, 1bf681ee, 1c25be59 | Bias, saturation, temperature feedback, individual capacitor branches, resonance, unequal sharing, extracted mounting and common returns, B/parts5, banks5, mount5, joint5, joint_heat5 | Partial. Bank currents and common paths matter here. Nominal capacitors and projected heating leave device-specific operating points and hot copper unverified. |
| M6–7 9bddd8a5, 77daa8bf, b139bb14 | Exhaustive small-population controls, uncertainty intervals, adaptive finalist meshes, periodic sensitivity and board reopening, B/optimize6, adaptive65, adjoint7, release7 | Partial. Keep reopened controls. A paired comparison of selected layouts cannot establish recall over discarded children. Restore small exhaustive controls and uncertainty ranking. |
| M8a–b.3 fd055799, 0883c86f, b6ba7a2b, 7fa4fc0d, 24f4226e | Measurement coupons, laminate and openEMS checks, edge, corner and contact references, local field updates, B/coupons8, routes8, loss8, edge8, bridge83 | Separate. Preserve as regression fixtures. Physical calibration remains open. Do not transfer an RF or AC accuracy claim to the solar board. |
| M8b.4–c 9ca3b54f, 71fda0cb, 14d6816c, 6fb949c3 | Unrestricted placement families, oblique geometry, redundant paths and pours, adaptive thermal fields and component evidence, B/layout84, layout85, current86, evidence8c | Partial. Pours survive. Arbitrary-angle trace generation and thermal mesh qualification need separate coverage. |
| M9–10 2c630a63, 9f6d66ae, b3d7e833, cd0bcc8a | Discrete and integrated synthesis, fine-pitch escape, continuous returns, terminal-derived corridors and stitching, adaptive contact/current mesh, B/search9b, fanout10, return10, loops10, amr10 | Partial. The solar fixture supplies its own parts, rail currents and banks. Preserve generic terminal inference and corridor tests when moving beyond this fixture. |
| M11 1773ea5a, c2e47e45, 59c15221 | Joint fabrication, component and operating variation, adaptive adverse-case searches and independent sampling, B/fab11, coupled11, sample11, explore11 | Missing from solar ranking. Reuse a tolerance replay for new clearances, plated contacts, component variation and thermal margin. |
| M12–13 899f1f12, 4147492d, 5dd753ae, 603676a2 | Intent, one recommendation plus alternatives, evidence coverage, fresh evolution and direct checks, reviewed supplier and fab data, B/brief12, run12, evolve12, C/schema13, validate13, library13, partlib | Separate. Preserve the low-choice interface. A generated research fixture does not qualify its BOM, component models or supplier availability. |
| M14–15c ae841810, 948977d3, 9977f3f9, 05316a2a | Variable specifications, buck, boost and four-switch synthesis, actual packages, startup, compensation, route reuse and reinforcement, C/search14, search15, pipeline15b, route15c, reinforce15c | Separate synthesis, active path reuse by different code. A fixed MPPT host is not a qualification of closed-loop control, startup or arbitrary converter choice. |
| M15d–g a9e4e401, 7b21466f, 5d0797c2, f466d95a | Density-guided distribution, connected heat spreaders, modal energy guards, adaptive AC refinement and caching, C/spread15e, mesh15g, refine15g, B/energy15f | Partial. Loss-driven growth and caches survive. Require mode checks when using reduction. Verify spreading and narrow contacts under the actual mesh. |
| M16a–c 95ba795d, 2a0e1dfa, e326b0dd | Joint circuit and geometry search, Kelvin routing, load cases, regulation and thermal corrections, C/joint16, kelvin16b, review_checks | Partial. Sense protection survives. Compare electrical error at sense terminals after each edit. Check [earlier model review](converter-synthesis-audit.md) before reusing historical numbers. |
| M16d–h 8332dc6e, 29624da4, 15245ff5, 50054dc2 | 22.5° rotations, pin-neighborhood evolution, supply taps, displacement, clearance reservations and coordinated crossover, C/evolve16d, relax16f2, variants16f2, stream16h | Partial. S/orient rotates eligible parts. S/gridhost search directions are a distinct constraint. Test displaced vias and blockers, multiple components and alternate escape topologies together. |
| M16i–k 3e6dac98, f49b620e, bbbea125 | Feedback susceptibility and control response, movable centerlines, one-sided expansion, variable widths and tapers, C/noise16i, interference16j, shift16j, offset16j, paths16k, tapers16k | Partial. Asymmetric copper and magnetic pickup survive via different methods. Check electric coupling and control response separately. Preserve intentional impedance steps. |
| M16l–n 2548643c, 11a42b91, 74900fbd | Directional sensitivities, repeated multi-part and via motion, network descent, independent populations, C/guide16l, edits16m, extend16m, network16n, islands16n | Partial. Solar descent and fresh starts remain. Missing evidence for sustained network moves or migration. Check directional success over resolved proposals. |
| M16o.1–5 0dc6ca8e, f0128431, 0806b59d, 7b8254b8 | Paired controls, hybrid scheduling, reusable boundary responses and host-conditioned regeneration, C/scheduler16o, hybrid16p, module16q, feedback16r | Separate. Keep matched controls and module reuse. Adaptive allocation had mixed results and is outside the requested quality-first comparison. |
| M16o.6–9 820aba84, bbea514e, a18d16c7, 1f8b33af | Continuous width edits, shared evaluations and archives, coverage-oriented host libraries, C/unified16s, fusion16u, portfolio16v | Partial. Caches and widening survive. A single fixture and one selected layout per checkpoint do not cover the library or alternative-host use case. |
| M16o.10–14 30917744, 979cb0a5, 0c59215f, 7c601779, 332d8cc9 | Loaded segment and barrel attribution, reversible copper edits, paired drills, resource pricing, frontier gaps, shared candidates, C/copper16w, loss16w, flow16x, material16z, shared16aa | Partial. Restore attribution before edits, preserve the parent, and evaluate alternatives inside the same search. Earlier studies retained competing policies for different objectives. |
| M17–17c b01e94db, 5a8f1f48, cbed8c6d | Frozen acceptance, time-weighted energy from the start, part-specific light-load behavior, C/freeze17, profile17b, light17c | Separate. Carry operating distributions through the interface. The buck 95/5 duty cycle is not an MPPT operating distribution. Earlier acceptance included unresolved holds. |
| M18a–f 77c82122, 0a2ad5ec, 36c40d3f, e58ec2ad, 7a07ab54, 8feb75d1 | Isolation domains, flyback magnetics, sourcing, competition, uncertainty and battery discharge models, C/flyback18, magnet18d, review18e, model18f | Separate. Isolation is inapplicable to this fixture. Retain sourcing, controller selection and evidence quality for synthesis. |
| M18g–19b e7fb1f42, 814ca628, ba2f5dd2, b1537c1e | Fine-pitch routes, verified incremental field reuse, recipe binding, switch-pin and tangent checks, C/escape18g, project18h, reuse18i, host19, S/converter | Separate host adapter. Solar caching uses another implementation. Exercise the public request path before claiming wider deployment. |
| M19c–e 4a431cc6, 72f20d35, a16caab9 | Host counteroffers on pose, ports, cooling and planes, multi-module competition, switched-load groups, C/offer19c, planes19c, thermal19c, trial19d, move19e | Separate. A single solar fixture does not exercise resource negotiation. Retain multi-module acceptance cases. |
| M19f–h 91888f49, 5bdf6f59, 30c5e103 | Incremental corridors, cold routing, distribution, via proposals, ground recovery, field-guided group movement, S/spread, adjoint, C/repair19g, evolve19h | Partial. Cold starts and reuse survive. Earlier via proposals, return stitching and group adjoints do not automatically follow the new host. |
| M19i–m 5701ce0d, bac17f92, d11837a7, 8d042f66 and working tree | Solar fixture, current-bearing trunks, Kelvin protection, rotations, negotiation, free boundaries, persistent fields and signed loop comparison, S/trunks, orient, redistribute, boundary, loopfields | Active in the solar family with stage-dependent paths. Verify actual proposal coverage separately for each release. Array and parallel copper trials were additional to the frozen budgets. |

## What should fail a future integration check

1. **Operator missing on a known opportunity.** Seed an ordinary loaded via,
   terminal bank, severed return, one-sided neck, movable blocker, rotated
   pair and a Kelvin trap. Run through the actual entry point. Record eligible,
   proposed, geometrically legal, electrically evaluated, rejected with reason,
   selected and still present after export. Require an evaluated alternative
   on the positive fixture and safe rejection on the negative one. A zero
   count without an explanation is a failure. A losing alternative is valid.
2. **Physics or frontier silently narrowed.** Retain distinct loss, pickup,
   sense error, temperature and resource axes. Reopen, refill, check net ties
   and compare with direct solves including some rejected children. Exercise
   a small exhausted population for recall. Record model, mesh, loads and
   uncertainties so a new proxy cannot inherit older qualification.
3. **Coverage disappears at a handoff.** Run representative standalone,
   public host, multi-module and solar cases. Compare the requested capability
   manifest against the observed trace at each boundary. Distinguish outside
   scope, unsupported, superseded with a parity test, and absent by mistake.
   Keep experimental speed policies opt-in until quality is established.
