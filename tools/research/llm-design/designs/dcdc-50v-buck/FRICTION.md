<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# dcdc-50v-buck: friction log of a description-only brief-to-board test

Scope: every issue, gap and inefficiency met taking the Olimex DCDC-50-5-12 design brief (sections 1-8 only; the
reference board withheld) through README Part 1 stages 1-11 with `pipeline.py`, in the order met. Each entry: stage,
what happened, cost, suggested fix. Not here: the design itself -> DESIGN.md.
Keys: friction log, end-to-end test, brief to board, description-only, dcdc-50v-buck, 50 V buck, pipeline.py

Environment: cloud container (4 CPU, 15 GB) shared with one other design agent; native KiCad 10.0.8; no haslamq;
no Agent tool (stage 10 reviewed by the designer, F-REVIEW below).

## Summary (ranked by what it cost or would have cost)

(filled in at the end)

## Stage wall times

| Stage | Wall time | Result |
|---|---|---|
| 1-2 requirements, parts, design.py | ~10 min of tool time (datasheets, JLC), most of it reading | — |
| 3 build | 51 s first run (JLC lookups), 20 s after | PASS after 2 rounds |
| 4 board | 2 s | PASS after F11 |
| 5 preflight | 2 min 35 s | PASS 13/13 |

## Log

| # | Stage | Issue | Cost | Suggested fix |
|---|---|---|---|---|
| F1 | 1 brief | The brief names the reference's TX4138 (abs max VIN 62 V, DS p.2) and asks for 8-50 V with "automotive transients up to ~60 V" (s.5). No TVS that stays off at 50 V (VRWM >= 50 V) clamps below 62 V (SMBJ51A VC 82 V). The brief does not say which transient standard or level applies (s.8 "load-dump level [A]"). Chose the LMR38020 (85 V abs max) and assumed ISO 16750-2 suppressed load dump (A-1). | ~15 min of part search and reading | a brief section "input transients: standard, test, level, source impedance" (the review checklist §A asks for exactly this) |
| F2 | 1 datasheets | `haslamsynth ds LMR38020` fetched LCSC's copy, which is TI's **Chinese** edition (ZHCSOE3C): tables in English, but equations garbled by pdftotext (`RT k Ω = 30970 × f SW kHz -1.027` split over 3 lines) and section titles in Chinese in the index. No sign it tried ti.com first, though synth README says `datasheet` tries the maker's URL pattern (TI) | 5 min checking each equation against the rendered page | `ds` should try the maker URL (TI symlink) before LCSC, and say which language/revision it got |
| F3 | 1 datasheets | `haslamsynth ds C16853` (Sunlord SWPA8040S150MT inductor) cached and printed **LCSC's ISO-27001 certificate** as the datasheet: 4 pages of certificates, no part data, no warning ("no line matches"). Rendered with `datasheet --pdf`: an ISO-9001 certificate. Inductor facts then rest on the LCSC listing [S] | 5 min; Isat definition unverified | detect a PDF whose text never names the MPN (or names "Certificate of Registration") and report "not a datasheet" |
| F4 | 1 datasheets | `ds` and `datasheet` disagree on the same URL: for C720557 (DC jack) and C16853, `datasheet` reported "not a PDF (text/html ... landing page)" for the LCSC URL from which `ds` had just cached a PDF. Worked around with `datasheet --pdf <ds cache file>` | 2 retries, confusion | one fetch path for both commands (the README says they share `fetch.py`) |
| F5 | 1 parts | Brief s.2 asks for an input **jack** on a 8-50 V, -40..85 C module. Every stocked JLC barrel jack is rated <= 30 V and -20/-30 C (DC-005 family, PJ-063AH, PJ-102AH: 24-30 V). A real conflict the brief could not know; recorded Q-2/HZ-4 and a `rating.voltage` waiver | 10 min | — (a brief gap: it states the connector, not its rating) |
| F6 | 1 parts | `haslamsynth fp-fetch` needs `easyeda2kicad`, which `setup.sh --all` does not install ("parts" extra); installed it by hand into the shared synth venv | 1 min, but edits a shared venv | `setup.sh --all` installs `.[parts]`, or doctor reports the extra missing |
| F7 | 1 parts | The DC jack's land pattern (EasyEDA) numbers its pads 1-3; the maker's drawing numbers pins 2, 3, 4 with a schematic "4 = pin, 2/3 = sleeve/switch". Mapping pads to functions meant rendering the drawing at 220 dpi and matching pad spacings by hand. `fp-fetch --check-part` only checks pad numbers exist | 10 min | fp-fetch could print the maker drawing's pin numbering beside the EasyEDA pads (or the EasyEDA symbol's pin names, which carry the function) |
| F8 | 2 design.py | Connector entry direction: haslam has no `orient(facing=)` spelling (`haslam_intent.py`: "a facing direction has no haslam spelling yet"), so the four connectors are `d.place.fixed` with rotations I derived from each footprint's Fab drawing (terminal wire entry = local +y) and KiCad's rotation sense. Easy to get 180 degrees wrong; nothing checks it | 10 min; a wrong guess would face a terminal inwards | `d.place.fixed(..., facing="west")` that reads the footprint's entry side, or a build check that a fixed connector's body front lies on the outline |
| F9 | 2 docs | Conflicting guidance on hot loops: layout-intent-from-datasheets (mandatory) says give the cell, not `near(Cin, U.VIN)`; synth README's `d.converter` example passes `hot_loops=` and `near=[(L, "tight", ...)]`, which write requested tight nears (the converter docstring). Left both out; the build then added auto decap nears C2/C3/C4 -> U1.3 anyway | 5 min deciding | make the README example follow the guide (or say when `hot_loops=` is still right) |
| F10 | 3 build | Series parts on reversible input nets need correlations: F1 "110 V vs 63 V" and D1 "110 V vs 100 V" from the interval sum of VIN_RAW/VIN_F (-50..60 V each). `d.v_rel` fixed both in one line each; the README's `ReversePMOS` helper has no Schottky equivalent | 1 rebuild | a `SeriesDiode`/fuse helper, or a note in the README's correlated-nets section |
| F11 | 3 build | `haslamsynth jlc` is documented to print the nearest basic E24 values for each extended resistor; for 24.9 k and 64.9 k it printed none (only `bom.setup_fees`). Found 120 k/30 k and 68 k (basic) with 4 manual `--search --basic` calls | 5 min | print the suggestions (or say why not: cache?) |
| F12 | 4 board | `pipeline.py board` crashed with a Python traceback (`FileNotFoundError: designs/<slug>/board.json`): the build writes `out/board.json` only when the design uses cuts/slots/zones/areas/seed_area or `board_json=True` (synth README), and holes plus `d.place.fixed` do not count. A board with fixed connectors needs `board_json=True` | 1 rebuild, a confusing traceback | write out/board.json whenever `d.place.fixed` or holes exist; pipeline should print "no board.json: set d.board(board_json=True)" |
| F13 | 5 preflight | Preflight PASS 13/13 while its probe reported `relations: 0 of 5 met; unmet [near-R4-U1.5, near-R5-U1.5, near-C2/C3/C4-U1.3]; conflicts ['near-C4-U1.3']`: the probe line is PASS whatever the relations do, and three of the five are the build's auto decap nears | had to run the S6b smoke by hand | probe.place WARN when requested/auto relations are unmet after the probe; explain "conflicts" |
| F14 | S6b smoke | `haslam.cli place --time 180` (53 s wall): `relations: 3 of 5 met; unmet [near-C3-U1.3, near-C4-U1.3]; conflicts [near-C4-U1.3]`. Both unmet are the build's **auto** decap nears (three caps all `tight` to one VIN pin, which cannot all fit); my two FB relations were met. No doc says whether an unmet auto relation matters or what "conflicts" means | 5 min reading | auto decap nears for several caps on one pin: one `tight`, the rest `close`; define "conflicts" in the log line |
| F15 | 6 size | **The size stage cannot keep a required outline.** REQ-4 fixes 50 x 35 mm (46 % courtyard density); `size_search.py` starts at 25 % density (~68 x 48 mm), shrinks by 0.85 in area and stops at `--max-density 0.45`, so it can never try 50 x 35, and `pipeline.py size` passes none of its options. It also moves outlines while my `d.place.fixed` connectors are absolute coordinates (east-edge J3/J4 would sit inside a larger board: board_spec.py edge anchoring is not reachable from `d.place.fixed`). Worked around by running `size_search.py ... --start-density 0.45545 --max-density 0.46 --max-attempts 1` into the pipeline's `size/` folder (0.4554 rounds H up to 36 mm), so the stage's state holds one attempt at 50 x 35 | 15 min reading size_search.py | `d.board(..., outline_fixed=True)` (or a brief requirement) that makes `size` a single attempt at that outline; pass `--start-density/--max-density` through pipeline.py; edge-anchored `d.place.fixed(..., edge="east")` |
| F16 | 3 build | The intent file's `parts.U1.why` says "U1 junction to board: ..." for `v_sw_max_V` too: `d.converter(theta_jb_C_W=)` overwrote the part card's `why` (the 85 V source) with its own | cosmetic; a reviewer reading `why` gets the wrong source | keep one `why` per value (or join them) |
