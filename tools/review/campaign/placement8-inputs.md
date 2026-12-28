# What the R8 electrical comparisons measure

**Use the reported losses to compare paths under the same probes.** A circuit designer still has to supply the operating cases. No current in this panel came from a measured load.

## Input audit

[The frozen briefs](briefs.py) specify terminal pairs and diagnostic currents by hand. Each current enters copper at the first terminal and leaves at the second. Contributions on the same rail add at each pad. The probes balance separately by net. Summing their losses does not establish a simultaneous converter state.

[The R8 fixtures](fixtures8.py) resolve six compact switching nets from declared pin roles. The ordinary checks specify an ordered bypass contour with ideal straight links through components. Each leg carries a 1 A test current. No feedback receiver, edge rate or external loop model was declared in these starting checks. The later [receiver experiment](placement8-feedback-results.md) added explicit terminals.

| Verified inputs | Main | Fresh joint |
|---|---:|---:|
| Starts matching the frozen request and receipt | 29 | 21 |
| Portfolios with the same checks and currents | 28 | 21 |
| Independent DC net current vectors matching at both pitches, counting each pitch | 188 | 138 |
| Independent bypass contours available at both pitches | 19 | 15 |
| Contours using the portable mounting-face assumption only | 10 | 6 |
| Switching current estimates explicitly recorded as priors | 16 | 12 |

Five fresh starts matched the main board bytes, leaving **45 distinct parent files on 11 circuits**. The power0 request stopped at unavailable ground fill before trial generation. One motor trial input changed bytes during native teardrop handling and retained the terminal inventory. The [portable check](editor8.py) used the footprint side for through-hole contacts on down1, linear, motor and up1. The [independent checker](cold8.py) withheld those contours as ambiguous. It also ran a separate field model with inferred excitations. Both pitches agreed on the recorded current priors.

## Schematic and footprint evidence

Across all eleven human boards, **218 component references and instance IDs matched** the corresponding schematic exports. The same electrical inventory survived all 50 starts. Of 585 schematic terminals, 581 were present on the boards. Among those 581, peer connections and supplied pin functions agreed, allowing KiCad’s pin-number suffix. All 99 distinct terminals used by the diagnostic currents and bypasses were present. This checks identity and connectivity, leaving assembly and operation to separate validation.

* **buck6** has four missing ground pins. The schematic assigns J2.5, J2.6, J3.7 and J3.8 to ground. Both footprints instead have two unconnected lands numbered MP. Confirm the specified connector, mounting-tab function and footprint mapping. The probes use J3.1/2 for supply and J3.5/6 for return. No current was assigned to the absent pins.
* **buck5** has different J3 and J4 footprint identifiers. The schematic selects a Phoenix P5.00mm part. Each connector on the human board measures **5.08 mm** center to center on a bornier footprint. Check mechanical fit against the intended parts.
* **down1** maps a two-terminal trim symbol to a three-land footprint with land 3 unassigned. Confirm the wiper mapping. Eight generated net names on analog2 and up3 changed without changing peers. The up3 inductor value differs only in spacing.
* Nineteen additional physical lands repeat an existing connected terminal number. The audit groups those by contact ID. It counts eight unnumbered non-plated holes and five paste-only openings separately from schematic terminals. Another 14 board-only footprints have either no pads or a single non-plated hole.

## Example operating handoff

On **buck5** the contour runs C1.2 → U1.7 VIN, U1.8 PH → D1.1 cathode, D1.2 anode → C1.1. The diode closure represents an on-minus-off difference current. It would give the wrong sign for a forward-conducting diode. The tests inject 100 mA from J1.1 to U1.7 and 620 mA separately on D1.1 → L1.2, L1.1 → J2.4 and J2.1 → D1.2. The field model independently assumed 621 mA from 60% of its estimated limiting capacity.

The ESP-01 socket uses a generic connector symbol tying pins 4, 6 and 8 to the output. The schematic cannot establish which contact actually draws 620 mA. A real author should identify the supply pin and load split, specify J3/J4 switched LED currents, include the associated returns, and declare switch states, edge waveforms, duty, package contacts and sensitive receiver polarity. Replace the fixture injections in the load file and ordered paths in the check file before ranking for that use.

## Reproduction

Run [placement8_inputs.py](placement8_inputs.py) using the commands in its header. The private KiCad 10.0.9 XML exports came from single-sheet sources identified by matching instance IDs. The script checks request, receipt, portfolio, saved PCB and independent verification evidence. Output contains the per-circuit net contracts and panel counts. Keep source designs and derived contracts private.

### Optional source preflight

Using the installed 0.5.11 interpreter, run [review_source.py](../review_source.py) with `BOARD SHEET.xml --limit 0`. Exit 1 reports a finding, including advisory differences. The tested script’s SHA-256 was `a6465f792b2d119c77a58316d26760f50bf7c11a0aa11d8687eed77629fcd414`.

| Reference | Comparisons | Same board bytes | Matching pin groups | Matching groups and names | No findings |
|---|---:|---:|---:|---:|---:|
| Independent schematic XML | 61 | — | 54 | 43 | 18 |
| Saved PCB JSON, original pairing | 61 | 31 | 61 | 61 | 7 |
| Saved PCB JSON, distinct hashes required | 59 | 0 | 59 | 59 | 14 |

All **61 XML results** agreed with the independently extracted contracts for the 11 humans and all 50 starts. We checked contact groups, pin counts, renamed nets, missing pins, unassigned land counts, changed footprint IDs, values and board-only references. Treating board-only mechanical duplicates as advisories removed 23 initial false mismatches.

For the original JSON pairing, use each main start’s own `MAIN/installed/KEY/netlist.json` and the first sorted main key of that circuit for humans and fresh starts. All 29 saved exports matched their parent hashes. The tool identified all 31 self-comparisons, including fresh analog1-211 and up3-211. The other 30 used a different board. The reports retained 104 source warnings on 47 comparisons and nine multisets of repeated, pinless references.

For the distinct-hash replay, use the first sorted main export of that circuit whose origin differs from the board under test. This covered all humans, 27 main and all 21 fresh starts. Motor and power0 each had only one main board. The 59 checks represent **54 unique board/reference pairs** after byte-level deduplication. Both JSON rows reuse designs. They cannot expose a shared schematic mistake such as buck6’s absent ground contacts or recover the source footprint choices. The padless HS1 heatsink on down1 appears as board-only because the compact JSON omits it.
