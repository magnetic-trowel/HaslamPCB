<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R17 · Author placement, routed feedback and copper alternatives

[Protocol and costs](runner.md) · [Skill instructions](../../../../plugins/haslam/skills/review-pcb/references/first.md)

## Four changes

1. Keep the author's placement on a single-sketch request. Check it against
   the same geometry used to stage the drawing. For a conflicting sketch
   try legalization and undo incidental moves, starting with the largest
   displacement. This is a greedy restoration pass. If that fails,
   disclose the seed failure and try the general constructor. An author
   trial never certifies placement or DRC.
2. Allocate width using the routed loss map, trace volume, nearby
   sensitive conductors and two-land contacts. Retain existing asymmetric
   growth, return copper, pours, via and parallel proposals as alternatives.
   Stage and replay on a copy. The new named proposal is a width allocation
   experiment. Only actual saved copper earns credit. Availability of a
   strategy does not imply that a board used it.
3. For a routed draft, normalize each net's squared-current pad spans to
   its total baseline span and weight by that net's measured loss. Use
   the relative estimate only to order legal local trials. The search
   can translate within one component span per step and rotate to
   right angles or quarter turns relative to an authored pose. Rank
   changed endpoints, look ahead with provisional paths and keep the
   original. At most two new proposals per round are checked. A search
   round can change only one part, including revisiting a previous move.
   A fixed reference cannot be a search endpoint. No route length or
   projected loss is a hard user acceptance limit.
4. Compare drive copper partial self-inductance with PEEC drive self,
   and copper transfer with PEEC copper transfer. The archived R16
   portable-selector analysis paired transfer with self and closed
   transfer with partial transfer. Its magnetic selector conclusions
   are superseded. The primary full-solver comparisons did not use
   that selector. Keep closed response visible separately. Flag a
   reversal only when separated intervals give opposing directions.
   Cancellations still depend on the assumed package links. Refinement
   includes every drawing on either magnetic port.

## Frozen versus distributed

The benchmark uses 0.15.0 throughout. Version 0.15.1 deferred NumPy
until placement search so a standard-library process can read a saved
report. Version 0.15.2 distinguishes a normal load measurement from an
unresolved diagnostic when reading a report without an edit guide.
The campaign reads the measured net losses from a native-clean parent
directly. The release includes both fixes. In the portable workflow
respect holds. The CLI cannot authenticate a supplied hash without
the source board. Check it and the corresponding pose map.

## How to read the experiments

Three placement attempts per start use a single shared first model call.
Three separate revisions start from the R16 fit, irrespective of the
outcome of the first attempts. A revision can be missing. The author
gets no human coordinates. Both model revisions see the shared drawing
and native outcomes. The R16 model also receives review guidance. R17
uses no second model call. Copper-only trials use the same fit. They are
separate from placement yield. Pooling the best two drawings per label
is a descriptive menu comparison only. It is not a sequence of two
independent attempts by each method. The primary paired counters for
each experiment are in separate.csv.

Use the previous campaign's isolated referee environment and put
r17, r16, r15 and r14 on the campaign Python path. Never expose the
independent judgments to an author. Run the registration and candidate
checks before merging field results. Compare each exact artifact with
matching loads and mesh support. A missing metric, different pitch or
mixed sign cannot win. Verify every separated interval directly against
the underlying models and counts. Shared artifact hashes get shared
credit. The unit of generalization is the circuit, not the seed.

```sh
python results17.py "$root" "$out" primary
python results17.py "$root" "$out" gallery
python replay17.py "$root/runner/runs" "$app" "$out/replay.csv"
python cross17.py "$root/grade" "$out/cross.csv"
python local17.py "$root" "$work" --evidence
python local17.py "$root" "$work"
python local17.py "$root" "$work" --grade "$out/selector.csv"
```

Use the pinned referee reader for --evidence and set R17_CLI to the
frozen pyz for local comparisons. replay17 uses the distributed pyz.
These offline stages can operate without a CAD application. Native
refill, independent DRC and the reference field grading require the
external test environment. The thermal and electromagnetic simulations
use imposed scenarios, not component qualification or measured emissions.
