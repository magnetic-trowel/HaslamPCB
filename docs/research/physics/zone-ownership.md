# Checking specialist zone ownership on the delivered host

The v7 solar run exposed a false positive in `stage.dispatch.measure`. The
host's broad GND zones covered the expected module outlines. A containment
test that considered every same-net zone on a layer could credit those
planes for missing specialist pours. It could also credit a different
offer with a larger outline. The effect matters when two offers have
identical component poses, traces and vias.

## Evidence required

For engine-generated offers the module's zone name must encode its cell
and net role as `haslam-pst:<cell>:<role>`, optionally ending in `:plane`.
The delivered zone must match the full label, resolved net and layer.
The transformed and delivered polygons must cover each other within the
existing 0.00001 mm coordinate tolerance, including cutouts. Each matched
zone on a layer can be used once. Missing or ambiguous matches fail.
Priority changes are allowed so a host-first thermal refill can retain
the original module geometry.

Older modules without an engine marker use the explicit `legacy_exact`
policy. A supplied name must match. Unnamed outlines can match only an
unnamed zone or the historical writer's default `module` name. Uniqueness
and two-way geometry checks still apply. This is weaker provenance than
an owner label. The `zone_ownership` field records the policy, each matched
zone UUID when available, and reasons for missing or ambiguous evidence.

This check concerns outline retention. Electrical use of the area also
depends on KiCad refill, contacts and competing copper. Those checks
remain separate.

## Solar witness replay

Each row compares a module transformed at the actual controller on a
saved intermediate board. The alternative expands partial same-net land
coverage using the host's thermal zone clearance. The procedure leaves
the board untouched.

| Saved board | Candidate tested | Previous matches | Owned matches |
| --- | --- | ---: | ---: |
| v5 routed | U201 original | 3/3 | 3/3 |
| v6 replay haloC | U201 expanded | 3/3 | 3/3 |
| v6 replay haloC | U201 original | 3/3 | 2/3 |
| v6 replay haloC | U301 expanded | 10/10 | 10/10 |
| v6 replay haloC | U301 original | 10/10 | 9/10 |
| v6 replay haloD | U201 original | 3/3 | 3/3 |
| v6 replay haloD | U301 expanded | 10/10 | 10/10 |
| v7 before legality | U201 original | 3/3 | 3/3 |
| v7 before legality | U201 expanded | 3/3 | 2/3 |
| v7 before legality | U301 original | 10/10 | 10/10 |
| v7 before legality | U301 expanded | 10/10 | 9/10 |
| v7 after removal | U301 either offer | 4/10 | 0/10 |

The initial v7 placer logged the expanded macros. Joint selection later
wrote the originals. U201 passed as moved. U301 added two starved ground
thermals at C101 and C312 and was removed before the retry timed out.
The v6 replays used the captured v6 poses. They verify an alternative
hold, without establishing the outcome of routing a full host.

The dispatch audit on v6 haloD found the correct pair with 62 tracks,
4 vias and 3 zones for U201, and 174 tracks, 14 vias and 10 zones for
U301. Deliberately switching the two selections to the other outline of
each module failed both retention checks even though pad identity and all
track and via counts still matched.

## Reproduction

The local snapshots are under `$HASLAM_HOME`. For v5 and v7 use
`automatic/s1/eval/modules.json` for the original offer directory and
`witness/routed_s0.kicad_pcb` (v5), `witness/stage_replaced.kicad_pcb`
or `witness/stage_held.kicad_pcb` (v7). For v6 use
`replay/fresh1/report.json` and `replay/{haloC,haloD}/stage_held.kicad_pcb`.
The isolated comparison script is `$HASLAM_HOME/zone-ownership/verify.py`
and takes `$HASLAM_HOME` as its argument. These snapshots are local research
outputs. The regression suite uses synthetic boards and needs no snapshots.

```bash
cd haslam
python -m pytest -q tests/test_stage_{zone_ownership,dispatch,relief,halo_offer}.py
```

The combined run passed 32 tests, including the plane-removal, cutout,
role, name, duplicate, layer, net, rounding, and legacy controls.

## Solar panel hold replays after v8b

The initial placement log listed the U201 trial 3 macro. Comparing every
offer to the first held board identified trial 2 with expanded copper
instead. On retry the trial 2 **original** matched exactly. Both variants
had 57 tracks, 4 vias and 5 zones. The other outline matched only 4 of
those 5 zones. U301 retained the trial 6 alternative throughout the hold,
including after U201 was removed, with 173 tracks, 14 vias and 11 zones.

Comparing KiCad's refilled bare and held boards by pad identity showed the
same new fault on both attempts. Ground pad U201.2 lay completely inside
the specialist outline but only 0.036 mm from its edge. The minimum copper
feature was 0.2 mm. Reversing local ground priority resolved that pad but
introduced a new starved thermal on C203.2. Rejecting that change was correct.

The optional solid pour now extends around an already covered land when
its clearance margin extends beyond the outline. Obstacles, pairwise
clearances and cutouts still constrain growth. This added 0.7622 mm² around
U201.2. Holding U301 unchanged and applying the revised U201 outline alone
eliminated the new violation on the first placement. An earlier, separate
change added an owned landing along the direct ground trace from C312.2
to its via. That trace lies too close to a foreign power trace to rely on
the host thermal pattern alone.

The local `panel21v8b/replay52` scripts `both.py` and `second.py` use the
captured boards beginning `1798161663197452933` and `1798161786461437627`
under `witness`. For each capture, remove just the two stages' owned copper,
regenerate both alternatives from the base offers, reapply them and assert
all footprint poses are unchanged. Run fresh KiCad refill and DRC against
each stage's bare control, then check both modules with `dispatch.measure`.
Both host placements passed with no new errors or additional opens. Both
stages retained every track, via and zone. Repeating this check with the
older v6 and v7 placements and their own trial 3 and trial 6 offers also
passed without a priority change. See `panel21v{6,7}/replay52/both`.
These are isolated hold checks.
They do not establish a clean fully routed host or a performance improvement.

The same four test files listed above passed 36 tests after adding the
landing and edge-margin regressions.
