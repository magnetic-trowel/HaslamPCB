<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 fresh-circuit panel

The unit is one circuit. Seeds 12721, 38867 and 58309 supply paired
starts for each circuit. The eight circuit examples are a purposive sample,
not an estimate of the population of manufactured boards.

| Case | PCB SHA-256 prefix | License | Layers | Held | Movable | Terminals | Comparison |
|---|---|---|---:|---:|---:|---:|---|
| sockets | 434c5f84 | MIT | 2 | 5 | 4 | 76 | Dual-port feed and neighboring signals |
| lights | a885f021 | Apache-2.0 | 2 | 4 | 8 | 30 | Four LED loads and incoming data |
| scan | 57d8b39b | CC0-1.0 | 2 | 3 | 9 | 118 | Fine-pitch sensor transmitter and clock |
| gain | 16b45143 | CC0-1.0 | 2 | 2 | 11 | 41 | LM386 gain stages and AC input |
| register | 7066d48f | MIT | 2 | 8 | 28 | 195 | Register bus, clock and reset |
| rails | 4291cd13 | MIT | 2 | 6 | 41 | 88 | Rectifier, regulators and output return |
| clip | c28af014 | CC0-1.0 | 2 | 4 | 48 | 121 | Diode clipping network and sensitive input |
| chime | d95e0433 | MIT | 4 | 11 | 48 | 171 | TLV62568 switching loop and feedback alongside radio and audio |

[Current and thermal declarations](terminals14.json) and [electrical
sources](sources14.json) specify imposed tests. The chime uses
distinct input and output current paths with idealized component
closures. The selected pins and numerical loads are assumptions. These
tests exclude RF, acoustic, high-voltage safety, firmware and product
function. Free indicators have no mandated viewing pattern. Potentiometers,
the chime antenna module, microphone, panel indicators and controls
keep the mechanical constraints specified in the declarations.

## Source and exclusions

The R10 library acquisition and native eligibility tools ran against
pinned permissively licensed GitHub entries from the local wide
manifest. No source project or schematic is bundled here. Two batches
requested 41 distinct PCB hashes, 34 had complete pinned files.
The schematic XML and physical board disagreed on 12, three failed
neutral placement reset and two failed the blank or single-ground
requirement. Seventeen passed. Original eligibility requires native
zero errors and zero opens, and schematic terminal agreement. We
selected eight with usable current and pickup probes, including
different sizes, functions and stackups. This favors human sources
with clean original routing.

Before releasing the enrollment to authors, the R12 seal checked pin
groups, pinned graphs and topology against 139 historical entries
through R13 and within the selected set. No prior layout experiment
or development response on these boards entered selection. Unseen
refers to these campaigns. Model pretraining is unknown. Human copper
and locations of free components remain outside the drawing prompts.

[The held-assembly check](enroll14.py) removes all and only movable
parts from a neutral copy with native CAD, preserves project sidecars,
then runs native DRC. It separately checks unresolved held courtyard
pairs and unsupported fixed artwork. All eight final assemblies had
zero native errors, zero unresolved pairs and no fixed copper artwork.
Ratsnests on incomplete boards are expected. These checks establish
neither free-part routability nor 3-D clearance.

## Reproduction

Using the R10 research acquisition and screen directories, frozen
end17 ports tool and R12 seal, with R9 corpus and briefs on PYTHONPATH:

```sh
python "$r10/ports10.py" "$r14/terminals14.json" newA/screen newB/screen --out build1
python "$r12/sources12.py" build1/public.json "$r14/terminals14.json" enroll "$r9/corpus/history9.json" \
  --earlier "$public01" "$public02" "$public17" "$r11data" "$r9corpusdata" \
  "$r9briefdata" "$r12data" "$r12drawing" "$r13data"
PYTHONPATH="$current_haslam_src:$PYTHONPATH" python "$r14/enroll14.py" check1 enroll/data/*
python "$r14/enroll14_audit.py" enroll check1
```

The [registration audit](enroll14_audit.py) binds the pinned fixture
files and both declaration hashes, reconstructs terminal walks, checks
receiver names, verifies the native checks, and reads no new placement.
The sealed pins SHA-256 is
`f65ec62c892b20b5c7cdf9a911d54584ca4d23d7fa28203fe47f280a3da6d1fe`.
Keep historical CAD versions and byte serialization for exact matching.
