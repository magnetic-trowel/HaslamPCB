<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Adding parts to the parts library

Scope: the steps from a part number to a committed record in `haslam/src/haslam/parts/`. Not here: field definitions, units, required facts, commands -> [parts-library](../data/parts-library.md).
Keys: add a part, adding parts, new part record, part generator, partgen, datasheet to record, onboarding a part, gaps, declared rows, digitized curve, vendor SPICE model, corpus coverage, tools/parts, board record

## Which record

| Need | Record | Way |
|---|---|---|
| simulate a converter, regulator, charger, clamp or passive | full record | steps 1 to 7 |
| the board physics should know a chip's clock, on-resistance, ratings or supply current | [board record](../data/parts-library.md#board-records) | facts file in the datasheet library ([datasheet_prompt](../../../tools/research/physics/datasheet_prompt.md)), then `python tools/research/physics/build_part_table.py`; or a hand-written file without `library` |

A new or changed board record, and a new full record of a controller, MOSFET or diode, changes the results of boards that name the part ([part lookup](../data/parts-library.md#part-lookup)): say in the pull request which facts change; A/B a change of the lookup itself as any evaluator change.

## Rules

1. Every number comes from a document that was opened: datasheet, maker's characteristic data or maker's model. Never from memory, a distributor's table or a similar part.
2. A fact that is not published goes into `gaps` with the reason. A gap is a valid result; a guess is not.
3. `min`, `typ` and `max` stay as printed. `cond` states the test conditions, `loc` the page and table or figure.
4. The maker's SPICE model is used wherever it can be read. Values from it have `method` `model` and a `model_` name; where sheet and model disagree the sheet value stays under the plain name and an [ambiguity](../data/parts-library.md#ambiguities) gives both (written by `library.write`). Exception: a file whose header calls it licensed software ("UNPUBLISHED LICENSED SOFTWARE", "Commercial Use or Resale Restricted") gives no values, only a link. Run `python tools/parts/modelterms.py CACHE` after fetching models; it lists such files by hash.
5. Model files, datasheets and page images are never committed: only values, curves, links and the SHA-256 of the file.
6. A P-channel or PNP part stores magnitudes; `polarity` carries the sign.
7. Values computed from a curve (Qoss from Coss) have `method` `computed` and say how in `loc`.
8. Never settle a doubt silently. Two sheets, a figure and a table, or two versions of a part that disagree: put both in `ambiguities` with what was used and why. A family name whose versions differ gets the range.
9. A switch current limit is `current_limit_A`, never `iout_max_A`; the feedback reference is `reference_V`, never `vout_V`; a clock that a resistor, capacitor, pin or register sets (`set_by` of `clock_setting`) needs `clock_range_kHz` beside the test point. A boost's switch is `switch_low_side_mohm`, its rectifier `switch_high_side_mohm`. Every land in `lands_mm`, the exposed pad too, has its net in `package.pins`.
10. Hosts: one connection, 2 to 3 s between requests, `robots.txt` respected, every download cached, at most 2 retries, none against a host that refuses.

## Steps

1. **Choose.** `python tools/parts/corpus_coverage.py CENSUS.jsonl --class mosfet --missing --top 60` lists the parts boards name most that have no record. `python -m haslam.parts find NAME` (from `haslam/src`) shows whether one exists.
2. **Fetch** the datasheet, and the model if the maker offers one, into a cache folder outside the repository: `ti/<file>.pdf` and `ti/models/<number>.zip` for TI, `lcsc/<C code>.pdf` with a `.url` file beside it for sheets LCSC hosts, the maker's folder otherwise.
   Before using a sheet, search all its pages (`pdftotext FILE.pdf - | grep -inE 'confidential|proprietary|do not (distribute|copy)|under nda|internal use'`) and look at page images for a watermark, which the text does not always hold. A sheet that is marked "confidential", "do not distribute" or similar is not used, wherever it is found: no record, no value from it in another record or its texts, not even as a comparison. Look for an edition without the marking, or leave the part out.
3. **Read** the tables with `pdftotext -layout`, and look at the pages for pin-out, land pattern and figures (`pdftoppm`). `python tools/parts/figvec.py FILE.pdf PAGE` lists the curves of vector figures with calibrated axes.
4. **Describe** the part in the generator of its class ([table](#generators)): one line per fact, `name|page|min/typ/max|factor|condition`. The generator looks up each number on the page named and refuses the part if it is not printed there. Copy the entry of a similar part of the same maker.
5. **Generate**: `python partgen_X.py CACHE MPN` in `tools/parts`. It writes the record and compares figures with table values; read what it prints. A refusal names the fact to correct. Do not edit generated records by hand: change the entry and run again.
6. **Check** by eye: pins against the drawing, land pattern orientation, the ends of each curve against the figure, the order of magnitude of each value. `python tools/parts/check_columns.py <cache> <MPN>...` lists values that seem to be printed under another of MIN, TYP and MAX than the one stored; look at each in the page image.
7. **Finish**:

```bash
cd haslam/src
python -m haslam.parts                                              # 0 problems
python -m haslam.parts index > ../../docs/topics/data/parts-index.md
cd ../.. && pytest haslam/tests/test_parts_library.py
(cd tools/parts && python -m unittest discover -p 'test_*.py')      # NGSPICE=<ngspice> for the SPICE checks
python3 tools/docs/subjects.py
```

`index` prints the index page and writes `haslam/src/haslam/parts/lookup.json`, the table through which a board record is found; a test fails while it is out of date. It also writes `parts/tables/<class>.json`, what the [generic parts](../data/generic-parts.md#tables-of-the-rows) read from the full records of a class: a test fails while one is out of date, and the records are read instead, with a warning.

Commit generator entry, records, index, lookup table and class tables together.

## Generators

In `tools/parts`; each reads cached downloads only.

| Script | Records |
|---|---|
| `partgen_fet.py` | MOSFETs of several makers from data-sheet tables and vector figures |
| `partgen_onsemi_diode.py` | diodes of onsemi, Diodes Inc, Nexperia and other makers |
| `partgen_murata_inductor.py` | Murata inductors from SimSurfing data, netlist and reference sheet. Curves keep their peak and stay within 2 % of every served point (`figcurves.within`); a resonance needs points below 90 % of it on both sides (`figcurves.first_peak`); an AC resistance far above the DC limit that hardly rises with frequency is a gap |
| `partgen_coilcraft.py` | Coilcraft power inductors from the table, the vector L against current and frequency figures (`figpanels.py`) and the published SPICE table; axes and lands that are not text are declared in `partgen_coilcraft_series.py` |
| `partgen_bourns.py`, `partgen_bourns_series.py`, `partgen_chilisin.py` | Bourns SRP, SRN and SRR and Chilisin MHCC/MHCI inductors from their tables, L and temperature rise against current from the sheets' panels (`bourns_figures.py`), SRR1260 core loss from its flux figure and K-factor |
| `partgen_inductor_table.py` | inductors of many makers from declared data-sheet tables (`inductor_sheets.py`, one entry per series: columns, units, definitions, body and lands, sentences the sheet must contain); L and temperature rise against current from a panel per part (`sheetfigs.py`) or from one panel for a series (`seriesfig.py`); rows it does not take are printed |
| `partgen_yuden.py` | Taiyo Yuden NR / NRS / NRH / NRV inductors from the catalogue table |
| `partgen_regulator.py` | linear regulators from data-sheet tables, vector figures and the LDO models of TI |
| `partgen_bjt.py` | bipolar transistors of onsemi and JSCJ from data-sheet tables, vector figures and the maker's models |
| `partgen_bjt_makers.py`, `bjt_sheets.py` | bipolar transistors of many makers, each sheet declared in a compact table notation checked against the page, with its vector figures; a value under another heading than its column's fails unless the declaration explains it |
| `equalbjts.py` | marks the curves that several of those sheets draw alike (`same_as`), run after the generator |
| `partgen_protection.py` | ESD and surge protectors of Vishay, ST, TI, onsemi, Nexperia and ProTek from data-sheet tables and vector figures |
| `partgen_zener.py` | Zener diodes of onsemi and Diodes Incorporated from data-sheet tables and vector figures |
| `partgen_charger.py` | linear lithium chargers from declared data-sheet rows, each number checked against its page |
| `partgen_driver.py` | gate drivers from declared data-sheet rows |
| `partgen_board.py`, `partgen_board_mcu.py` | board records (supply currents) of processors, modules and programmable logic from declared data-sheet rows, each number checked against its page; `--census` lists the corpus texts that each pattern matches |
| `partgen_bridge.py` | bridge rectifiers of ten makers from declared data-sheet rows and vector figures |
| `partgen_igbt.py` | IGBTs with their diode and half-bridge modules from declared data-sheet rows and vector figures |
| `partgen_jfet.py` | junction FETs of both channel types from declared data-sheet rows and vector figures |
| `partgen_sense.py` | current-sense resistors from declared data-sheet rows |
| `partgen_fuse.py` | fuses and resettable fuses from declared data-sheet rows and vector figures |
| `partgen_ntc.py` | NTC thermistors for sensing, with the resistance table of the sheet, and inrush current limiters from declared data-sheet rows |
| `partgen_module.py` | board records of complete DC-DC and AC-DC modules (`module_sheets.py`, `module_sheets_more.py`, `module_sheets_named.py`: a template of the selection table's row, the numbers come from the page and their min, typ or max heading is checked there) and of programmable logic (`fpga_sheets.py`, `cpld_sheets.py`) |
| `partgen_logic.py` | board records of logic chips, level translators, I2C expanders and switches, Darlington arrays: rows declared in `partgen_logic_series.py`, each looked up under the column headings of its page (`coltable.py`); `--propose` drafts the rows of a new sheet |
| `partgen_driver_makers.py` | gate drivers of Microchip, ST, Fortior, EG Micro and other makers from declared data-sheet rows |
| `partgen_loadswitch.py` | load switches, USB power switches, eFuses, ideal diodes and power multiplexers from declared data-sheet rows |
| `partgen_battery.py` | battery protectors for one lithium cell from declared data-sheet rows |
| `partgen_led.py` | light-emitting diodes from one line of declared facts per chip, and their forward and derating figures |
| `partgen_crystal.py` | quartz crystals and ceramic resonators from declared data-sheet rows; the ESR of a part is that of its frequency band |
| `partgen_photo.py` | photodiodes and phototransistors from declared data-sheet rows, their capacitance, dark current and spectral figures |
| `partgen_switcher.py` | switching regulators of other makers than TI from declared data-sheet rows, each number checked against its page |
| `partgen_switcher_more.py` | more of them, with the rating of the switch pin and the net of the exposed pad in the entry |
| `partgen_picture_inductor.py` | inductors whose graphs are colour pictures (cjiang FXL, Abracon AOTA) |
| `partgen_ti_switcher.py` | TI switching converters from declared data-sheet rows and readable PSpice models |
| `partgen_nexfet.py` | TI NexFET MOSFETs from data-sheet tables, vector figures and models |
| `partgen_optimos.py` | Infineon OptiMOS and CoolMOS MOSFETs from data-sheet tables, vector figures and the maker's PSpice libraries |
| `partgen_onsemi.py` | onsemi and former Fairchild MOSFETs from data-sheet tables, vector figures and the maker's models |
| `partgen_digital.py` | onsemi transistors with built-in bias resistors from data-sheet tables and vector figures |
| `partgen_epc.py` | EPC GaN transistors from data-sheet tables and vector figures; every record states the low gate limit and the missing body diode |
| `partgen_wbg.py` | silicon carbide MOSFETs and cascodes of ROHM, onsemi and Wolfspeed and GaN cascodes of Renesas, from data-sheet tables and vector figures |
| `partgen_sic_diode.py` | silicon carbide Schottky diodes of ROHM, Wolfspeed and other makers; declares the sheets, `partgen_onsemi_diode.py` reads and writes them |
| `ruled.py` | reads tables whose cells are separated by printed rules |
| `figread.py`, `diode_order.py` | not generators: thinning of transistor curves within the reading accuracy of the figure, and which temperature a diode curve belongs to |
| `curvecheck.py` | not a generator: digitized curves of diodes, Zener diodes and protection parts that step onto a neighbour, turn back or have exchanged ends; `partgen_diode_series.py` refuses a record with such a curve unless its entry says under `drawn` why the figure is like that; the generators write that reason into the note of the curve ("As drawn: ..."), and a find explained there is listed with `--all` only |
| `equaldiodes.py` | run last for diodes and Zener diodes: marks curves and tables that several parts share (`same_as`, [equal curves](../data/parts-library.md#equal-curves)) |
| `equalfigures.py` | run last for regulators, load switches and chargers: marks the curves that several records take from one figure or table (`same_as`) |
| `onsemi_cases.py` | package bodies and land patterns of onsemi case outlines |
| `modelcheck.py` | compares curves run from a maker's model with the table of the sheet, at the table's own conditions; writes the outcome into the curve (`table_check`), and a difference beyond 25 % into the ambiguities (`--write`); a curve that contradicts the table, or could not be compared, is not used |
| `modelterms.py` | finds model files with a proprietary licence notice and lists their hashes; `--records` takes their values out |
| `partgen_vishay_diode.py` | Vishay diodes from data sheets and models |
| `partgen_windings.py` | coupled inductors, transformers and common-mode chokes of several makers; what is read from each sheet is declared in `partgen_windings_sheets.py` |
| `partgen_murata.py` | Murata ceramic capacitors from SimSurfing data |
| `partgen_murata_bead.py` | Murata chip ferrite beads from SimSurfing data, netlist and reference sheet |
| `partgen_tdk_bead.py` | TDK MPZ and MMZ chip beads from the type sheets, curves from their vector figures |
| `partgen_taiyo_bead.py` | Taiyo Yuden FBMJ and FBMH power beads from the catalogue section, curves from its vector figures |
| `partgen_sunlord_bead.py` | Sunlord UPZ power beads from the specification of the series, impedance and R from its figures |
| `partgen_samsung.py` | Samsung CL ceramic capacitors from the chart data of the product pages |
| `partgen_kemet.py`, `ksimplot.py`, `ksimind.py` | KEMET tantalum, polymer, electrolytic and ceramic capacitors and Yageo CC ceramics from the specification sheet of each part; `ksimplot.py` reads its curve pictures, `ksimind.py` the picture "Inductance" of tantalum parts, for the `esl_nH` that impedance and ESR do not determine |
| `equalcurves.py` | run last for ceramic capacitors: marks curves that several parts share (`same_as`, [equal curves](../data/parts-library.md#equal-curves)) |
| `equaltables.py` | run last for aluminium capacitors: marks ESR, impedance and ripple currents that repeat one figure of a ratings table (`same_as`, `shared_as`, [equal table values](../data/parts-library.md#equal-table-values)) |
| `partgen_avx.py` | KYOCERA AVX ceramic capacitors from the product records and chart data of SpiCat |
| `partgen_mlcc_catalogue.py` | TDK, Taiyo Yuden, Walsin and Fenghua ceramic capacitors from the tables of a catalogue; no curves |
| `partgen_elcap.py` | Bulk capacitors from the ratings table of a series sheet: Panasonic FK, FT, FN, FR, ZA, ZC, ZK, ZS, SVPF, SVPK, GX, JX; Nichicon UCD, UUD, UWT, PCX, GYA; Rubycon ZLH; KYOCERA AVX TAJ |
| `partgen_bulkcap.py`, `bulkcap_series.py` | Bulk capacitors of many makers from the ratings table of a series sheet (rows, or a matrix of voltage and capacitance or size); `bulkcap_series.py` holds one entry per series, `--rows` prints the table as read |
| `partgen_tantalum.py` | Tantalum, polymer tantalum and niobium oxide chips from the ratings table of a series sheet: KYOCERA AVX TPS, TPM, TRJ, TAC, TPC, TLC, TLJ, THJ, TCJ, TCM, TCQ, NOJ, NOS, NOM, F38, F91, F92, F93, F95, F97, F98; Panasonic POSCAP TPE, TPF, TPB, TPC, TPS, TPSF, TQC, TQS, TQT, TCE, TCF, TDC; Vishay TR3, 293D, T58; `--spread N` picks N parts far apart in capacitance, voltage, case and ESR |
| `partgen_film.py` | Film capacitors from the ratings table of a series sheet: KEMET C4AQ-M, C4AU, R76, R76H; Cornell Dubilier 940C, 942C, 943C, 944U, 945U, 947C, BLC, UNL; TDK B32774 to B32778, B32674 to B32678, B32671L, B32672L, B32620, B32621; Vishay MKP1848C; WIMA MKP 10, MKP 4, MKS 4, FKP 1, Snubber FKP, Snubber MKP, SMD-PET, SMD-PPS; Panasonic ECHU(X); `--spread N` as above |
| `partgen_ihlp.py` | Vishay IHLP inductors |
| `capesl.py`, `ratings.py` | not generators: `capesl.put` writes `esl_nH` of a capacitor from its curves, `ratings.define` the drop and rise criteria of an inductor's current ratings |

`rowgen.py` is shared by the generators of the classes added last (gate_driver on): declared rows whose numbers must stand together on the page named, curves chosen by a point they pass through, TI land patterns checked against their drawing. `--show` prints the line each row was found on.

`figvec.figures(..., ribbons=True)` reads curves drawn as filled outlines, `dashes=True` joins dashed grids. A part with no fitting generator: write the JSON by hand in the same format, starting from a record of the same class; `python -m haslam.parts` checks it alike.

## New class

1. Add the class to `CLASSES`, `REQUIRED` and `INDEX_COLUMNS` in `haslam/src/haslam/parts/library.py`: the required facts are those a simulation of the part consumes.
2. Add the module that computes with the records, and a test that runs it on every record of the class.
3. Add the class to the tables in [parts-library](../data/parts-library.md#required-facts-per-class).

## Common faults

| Fault | Seen as |
|---|---|
| milliamperes read as amperes on a figure axis | `library.check` refuses a regulator curve past 5 times the rated current |
| land pattern mirrored or written y up | pin numbers run counterclockwise in the top view (y down); where they do not, look at the top view of the pin-out and at the board layout and follow the drawing |
| maximum stored as `typ`, or any value under the wrong limit | the simulation is pessimistic without saying so; `check_columns.py` finds most of them |
| two parts of one family with different data (clock, pin order, package) sharing a record | one record per orderable part; `variants` only for codes with the same facts |
| too few points kept on a steep curve | wrong between the points: a reader that is linear in the axis and one that is linear in the logarithm must both stay within the reading accuracy of the digitised curve (`figcurves.dense`, `figread.fewer`) |
| labels of two diode curves swapped | at low current the forward voltage falls with temperature; `figread.misplaced` refuses the record |
| micro or ohm sign lost from the text layer | impossible conditions (threshold at 250 A, "A/ s", a gate resistance in W); `library.check` refuses them |
| a recovery charge that by the sheet's words includes the output charge (SiC, GaN) | counted twice in a loss sum; record `qrr_includes_qoss_ratio` (1), which `switches.recovery_charge` takes off |
| a recovery charge printed at a second current slope or junction temperature | the first row stays `qrr_nC`; each further one gets its own key, `qrr_4000A_us_nC` or `qrr_175C_nC`, with slope and temperature in its condition, which `switches.recovery_charge` reads |
| the battery or raw input of a driver with its own regulator under `supply_V` | that key feeds the output stage: the raw input is `regulator_input_V` |
| dual parts: rating of the package taken for one transistor | say `per transistor` or `package` in `cond` |
