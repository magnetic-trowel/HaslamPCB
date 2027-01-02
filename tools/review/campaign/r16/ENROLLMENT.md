<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R16 independent panel

Two paired starts (23017 and 58757) per circuit. Smaller refers to the
number of movable packages. This is a deliberately chosen panel with
several sensitive analog inputs. It does not estimate population success.

| Case | Original SHA prefix | License | Fixed | Free | Terminals | Stimulus |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Mixer | 40206801 | MIT | 2 | 12 | 87 | Driver supply step and differential microphone pickup |
| Tone | 4631dd9b | CC0-1.0 | 3 | 13 | 48 | CMOS local bypass pulse and input shunt pickup |
| Bipolar | be37c909 | MIT | 11 | 18 | 98 | Loaded positive and negative linear rails and regulator feedback |
| Sampler | 062e3a32 | MIT | 12 | 28 | 136 | Radio supply pulse and left ADC input via jack and coupling components |

All are two-layer boards. R10 source acquisition tools and earlier
corpus screening had inspected their CAD files. Identity checks rejected
repeated pin groups, pinned graphs and topologies against 151 prior
layouts through R15 and within this panel. No earlier enrolled case
matched. No model output was consulted to select the boards. Training
data overlap is unknown. The two potentiometers on Tone and the antenna
module on Sampler retain their mechanical poses.

The [imposed loads](terminals16.json) and [charge probes](sources16.json)
are comparisons of copper and return paths under idealized stimuli.
Every drive and receiver closes at actual package pins. A single
positive current enters the load on each positive rail, and on the
negative rail the load current returns toward the regulator. On Sampler
the radio supply path begins at the output reservoir, avoiding an
arbitrary choice between two pads numbered 2 on the regulator. The
ADC supply path includes the switch and analog regulator. Tone's local
bypass transient is separate from its DC series-resistor current.
Heat values model imposed part dissipation and solved copper heating.
The tests do not validate the application, RF antenna, chip behavior,
packaging, loop stability, emitted spectrum or absolute temperatures.

## Replay

Use the [R15 environment](../r15/ENROLLMENT.md), R12 lead screen
and secondpool/screen, and R14 fresh/newA/screen as eligible inputs
to `ports10.py`. Supply `terminals16.json`, then seal public.json
with `sources12.py`. Use the R15 exclusion arguments plus the R15
enrollment data directory. Run `enroll16.py ENROLL NEW_CHECK_DIRECTORY
EARLIER_DIRS...` to rebuild the graph, signed probes, mechanical checks
and native checks. The original projects are not redistributed.

Use the R12 freeze command on the resulting enrollment and
`sources16.json`, pinning the enrollment SHA-256
`0129828742493926a986c75cec7f79c98c49fbb13b7cc081187be915aa710113`.
[grade16.py](grade16.py) registers the SHA-256 of fieldplan.json and
the digest of the canonical fieldplan payload separately. The same
independent R14 referee and exact footprint identity audit apply.
First run the human-only control on plan/humans.json.
Then run `grade16.py primary WORK EXPORT_DIR --digest R16_WHEEL_SHA`.
The R15 precompute helper optionally fills strict DC packets as
they become available, before topology-based pitch selection. Run
`grade16.py alternate WORK EXPORT_DIR` for the pre-indexed alternatives,
only after the corresponding primary exports. The alternate arms remain
separate. `grade16.py inventory WORK EXPORT_DIR --include-alternate`
verifies registration, receipts, submissions and exported evidence.

All four human boards pass as submitted. Only Sampler is unchanged under
refill. Bipolar and Mixer also have differences in their refilled parts
checks. Keep as-submitted human evidence distinct from strict qualification.

## Native results and controls

| Board | Scheduled | Submitted | Strict | With installed-layer identity |
| --- | ---: | ---: | ---: | ---: |
| Mixer | 12 | 12 | 0 | 10 |
| Tone | 12 | 10 | 9 | 9 |
| Bipolar | 12 | 10 | 0 | 10 |
| Sampler | 12 | 10 | 10 | 10 |

Each row contains all three arms and both attempts at each seed. Count
an identical board on two arms as two trial outcomes while sharing its
field calculation. For example, Sampler seed 58757's indexed alternative
is identical to the R15 first candidate. Six slots had no submitted PCB.
The independent mechanical check places U1 outside the Tone board on the
unaided revision of seed 58757 despite zero native errors and opens.
Two submitted Mixer boards retain a pad disconnection.

### Why release a separate identity comparison?

The Mixer and Bipolar originals embed inactive inner copper layer names
in through-hole pad lists. KiCad 10 omits those names on the two-layer
boards. Exact raw part contracts therefore disagree even though all 28
affected Mixer pads and 53 affected Bipolar pads have the same installed
copper membership. The original mechanical, routing and refill checks
stay active. The secondary run changes only the contract comparison,
on a copy, for an isolated parts mismatch on F.Cu/B.Cu stacks. The mesh
and native checks always read the actual submitted files.

For that run create a separate sibling WORK named `installed`. Use
`grade_installed.py ORIGINAL_NATIVE10 NEW_DIRECTORY/native10.py`, then
copy the remaining frozen R14 lines2 Python modules there unchanged.
Place that directory first on PYTHONPATH. Run the same freeze as above
in this new WORK, with its own ref12 copy. The fieldplan bytes change
because the program identities change. Verify the new registration with
`grade_installed_run.py WORK OUT/installed --digest R16_WHEEL_SHA`.
Repeat with `--alternate` once the costs and manifests are sealed.
Use the original environment with `grade_diagnostic.py ORIGINAL_WORK
OUT KIND BOARD`, where KIND is both, independent or edit. Each
identity.csv checks the two immutable manifests and receipts against
the pre-existing R12 installed-layer proof. A change of status requires
that proof and otherwise unchanged physical checks.

### Sampler supplemental DC study

The original FV test can fail on a coarse plated-wall contact even for
a cleanly routed reference. `grade_diagnostic.py ORIGINAL_WORK OUT KIND
sampler` uses the R14 active-cell study at 0.15 and 0.125 mm, both phases,
both contact models and the original conservation checks. Each
fv-active.csv is separate from primary intervals and does not replace a
missing verdict. The two common field pitches for Sampler are 0.15 and
0.1375 mm. Those pitches differ from the supplemental DC pair.

The human Sampler measurement has an empty primary axis table. Its
sealed probes still contain both terminal networks. Run
`grade_terminals.py ORIGINAL_WORK OUT` for terminal-diagnostic.csv on
the matched Sampler slates. The diagnostic rechecks the packet, grid,
window, stackup and excitations and reproduces every overlapping signed
or unsigned axis. It reports whether each was present in the original
table. The as-submitted human layout has a 96.99 nH median loop
inductance and a 45.55 K median steady temperature rise. The separate
area-contact model gives a 50.39 K median rise. Keep those models
separate and use the same model on each side of a comparison.

## Paired numerical coverage

| Campaign | Distinct eligible generated designs | Primary complete | Supplementary area heat | Matched field pitches in mm |
| --- | ---: | ---: | ---: | --- |
| Tone | 6 | 0 | 6 | 0.30, 0.20 |
| Sampler | 10 | 0 | 10 | 0.15, 0.1375 |
| Mixer, installed layers | 6 | 6 | 6 | 0.1125, 0.10 |
| Bipolar, installed layers | 7 | 7 | 7 | 0.125, 0.1875 |

None of the 19 strict trial labels had every primary measurement.
Tone lacked primary thermal support. Sampler lacked coarse FV support.
These gaps are distinct from the component identity holds. Under the
separate installed-layer identity comparison all 20 recovered labels
on Mixer and Bipolar obtained complete measurements. The auxiliary
coverage carries no primary credit. All figures are simulation
estimates under the specified loads.

For the [copper checks](COPPER.md), `grade_copper.py WORK OUT BOARD`
binds each arm to its registered seed-23017 saved parent before the
same independent replay. Use both original and installed workspaces
for Mixer and Bipolar and only the original for Tone and Sampler.
The original remains native-only where the part contract failed.

### Cost and reproducibility

The optional `grade_support.py WORK BOARD` precomputes alternative
native, DC and geometry-only support stages after primary DC. The
referee rechecks sealed jobs, windows, meshes, source files and program
bindings before reusing individual packets. Matching contact, stimulus
and mesh identities are required independently of method label.
Areas and secondary heat can be evaluated while other sealed meshes
are still solving. The ordinary heat pass verifies those packets again.
Individual elapsed stage times exclude precomputation. Concurrent stage
times and duplicate physical submissions must not be added as if each
were a fresh end-to-end design.
