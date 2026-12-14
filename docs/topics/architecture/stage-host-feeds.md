# Compare converter exits in a complete host

This experiment is for de novo layout only. Use a fresh private directory for
each comparison. The synthesis command replaces its work directory. The host
input builder strips existing routes, refuses locked routes, and preserves
project rules, intent, zones and fixed components. Review placement-dependent
pours before running. Keep all source and generated files private.

From a configured research checkout, include haslam/src and
tools/research/elastic on PYTHONPATH along with the ordinary synthesis
dependencies. Use the default work directory, a fresh synthesis and matching
source files throughout.

    python tools/research/elastic/stage_synth.py "$BOARD" "$OUT/stage.json" \
        --seed 0 --jobs 1 --variants 1 --trials 1 --feedback-steps 6 --host-pilots
    python tools/research/elastic/stage_host_feeds.py "$OUT/stage.json" \
        "$DRIVES" "$OUT/base" --seeds 0 1 2 --probe
    HASLAM_STAGE_FEEDS="$SCENARIO" python tools/research/elastic/stage_host_feeds.py \
        "$OUT/stage.json" "$DRIVES" "$OUT/other" --seeds 0 1 2 --probe \
        --feed-drills $CANDIDATE_DRILLS

The drives file is a JSON array. Supply the real cell ID, rail, from and to
pad identifiers (reference.pin) on each row. Use one row per input (vin,
also supply current_A in amperes), output (vout) and output return (gnd).
Repeat for each cell. Source and sink must each resolve to one physical
terminal on the designated net. Check the contact functions yourself.
Use a justified input scenario from a power balance or stated operating
envelope. For output and return the runner uses the declared typical output
current. These are independent stresses. They cannot be added as heat maps.

SCENARIO is a JSON object keyed by cell ID. Each value is either an input
current in amperes or an object with current_A and optional min_width_mm
and drill_mm. With HASLAM_STAGE_WIDTHS=1 this requests a trunk width on
the thinner outside layer, preserves higher targets and existing annuli,
and leaves fixed copper and the DC excitation alone. Reject shared inputs.
Use only process-supported dimensions. A larger drill can change placement,
routing and thermal spreading. Inspect the dimensions on the returned board.
No change to the default via policy is implied. HASLAM_STAGE_ASSEMBLY=1
loads pad restrictions even in the absence of explicit stage knobs.

The comparison enables physical pad bonds, assembly and sizing for every
arm. It tries release, the selected isolated set, and one substitution at a
time from the separately captured pre-feedback pilots. Preserve membership,
cell identities and boundary loads. Files are fingerprinted to detect stale
replay. A probe may skip an illegal trial placement. Run without --probe
to measure missed opportunities. The probe cannot prove infeasibility.

Inspect diagnostics.json and per-arm reports. Reject route failures, lost
stages, assembly errors, missing audit evidence and return cuts. The
next_feeds field proposes another independent run using existing sheet
width feedback and the smallest adequate diameter in CANDIDATE_DRILLS
(space-separated mm values). It assumes a single barrel for sizing.
Check actual current sharing and via utilization again after routing.
A missing suggestion can mean no suitable drill was offered. Review
overloaded_vias separately. An unchanged priority or null result is valid.

Repeated pad groups carry footprint and land UUIDs, position and layers.
Package tie evidence is unknown unless supplied independently. Never merge
a contact or infer current division from a label. The optional host_paths
adapter takes signed winding, port and local ripple maps from the cycle
solver plus explicit supply and load pairs (positive, return). It closes
each rail independently, checks conservation and preserves local ripple.
Resolve split contacts before applying it. A full-host solve must use
the entire board boundary, all packages and a fresh input power balance.

Priority is only for further construction. The CLI runs nominal package
heat, separate path screens and switching-loop quotes. It does not run
a waveform-balanced thermal solve. Even a clean candidate needs independent
full-load host heat, actual component data, a return review, manufacturing
approval, and resolved auxiliary currents. No result here is certified.

Run python -m pytest -q haslam/tests/test_stage_host*.py for local checks.

## Optional host trials

All of these switches default off. Compare with an otherwise identical
run. Record the time or work budget and the actual trace and via geometry.
A seed does not uniquely identify a result when the planner stops on time.

* Use --singles to retain one distinct module at a time. Other parts remain
  on the host. All drive, loop and heat requirements remain in force.
* HASLAM_STAGE_LAUNCH=1 checks buried lane ends with no ordinary mesh entry.
  Only consider the wall of directly overlapping same-net copper on that
  layer. Require clearance for a minimum-width path from the port to the
  wall. A visible wall is only a planning hint. Check actual widths and
  connectivity on refill.
* HASLAM_STAGE_MARGIN=project treats board Margin strokes plus edge clearance
  as obstacles for copper. During final relaxation, try rigid translations
  away from intersecting strokes using convex differences. Recheck placement
  after each trial. Inspect margin_trials from seeding and the final placement
  separately. The projection can move parts far from their electrical peers
  or miss feasible moves. It cannot resolve fixed bodies. Verify drawings,
  keepouts, outlines, pad reliefs and integrity in KiCad.
* With Stage 12 cycle_export and operating_cases installed, run
  `python tools/research/elastic/stage_host_screen.py "$BOARD" --hot`.
  This conditional continuous-conduction bound assumes the specified
  converter, device priors and passive film cooling. Evaluate independent
  cases separately. Do not add loads or call an unresolved cell feasible.
  Additional cooling means the assumed model already misses the goal
  before adding interconnect losses. Review assumptions before pruning.
* With the same adapter, --switches accepts a JSON file keyed by every
  driven cell ID. Each value has numeric input_A and output_A matching
  the drives and operating facts, feed and load maps (positive and return
  pin names, each with weight 1), and a nonempty splits list. Each split
  maps repeated pin names to physical land UUIDs and their fractions
  summing to one. Use [{}] for unique pins. Sweep uncertain splits.
  The signed mean switch screen runs on both sheet settings after refill.
  Inspect actual convergence. A failure on either vetoes ranking. Even
  successful cases still need auxiliary currents, winding ripple, signed
  RMS barrel current and a balanced thermal solve.
* With Stage 04 thermal_export installed, --planar-scales accepts scale
  factors of at least one. Failed output screens can return planar_trials
  containing zone arguments for critical_write.append_items on separate
  generated copies. Retest each against the unmodified candidate. A wider
  sheet cannot guarantee relief of series vias. Inspect displaced copper on
  all nets, return cuts, independent assembly, DRC, integrity and live
  stages.final_audit before repeating the electrical and thermal checks.
  Suggestions never change the original candidate or its score.

Use HASLAM_STAGE_FEEDS to try wider feeds and larger drills independently.
Choose manufacturable values from project rules, then repeat with the
declared load and separate sensitivity cases. Share one dc_screen interface
with the other stages, retaining max_via_util and the barrel veto. Never
grant assumed package ties or thermal sinks to improve the result.

## Optional connector pulse sensitivity

For a plain buck, add connector_pulses to the vin drive. This is a nonempty
JSON array of objects with mean_A (at least the original feed) and
ripple_pp_A (triangular winding ripple, peak to peak, in amperes). The
winding mean remains the specified output. Supply consistent operating
points independently. For example, use this on a synthetic 2 A output
with a 1 A feed and 0.4 A winding ripple.

    "connector_pulses": [{"mean_A": 1.0, "ripple_pp_A": 0.4}]

The original independent checks still run. At the full-connector endpoint
the local bypass supplies zero AC. The square of RMS current equals duty
times the winding second moment. Duty is mean feed divided by winding
mean. Use that RMS on the source-to-switch feed path only, at both grid
settings. The solver reports a resistive RMS voltage drop and a sheet
heating proxy. It cannot predict peak voltage, frequency-dependent losses
or actual pulse sharing. An unresolved or overloaded endpoint vetoes this
trial when explicitly required. The optional next_feeds suggestion uses
the RMS bound to request geometry and preserves the mean rating. Rebuild
and rescreen all rails. For intermediate splits use a physical multiload
model such as Stage 03 plated_feed with Stage 08 ContactStack. Do not scale
an entire feed uniformly when the bypass carries some pulse current.

The full-connector pulse excitation is one endpoint experiment. It is not
an upper bound on source current. Resonance between supply and bypass
branches can produce a larger RMS current even in a passive network. Use
an impedance-aware waveform model with explicit contact and material
evidence before reporting a limit. Recheck the particular routed topology.
