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

Commit generator entry, records and index together.

## Generators

In `tools/parts`; each reads cached downloads only.

| Script | Records |
|---|---|
| `partgen_fet.py` | MOSFETs of several makers from data-sheet tables and vector figures |
| `partgen_onsemi_diode.py` | diodes of onsemi, Diodes Inc, Nexperia and other makers |
| `partgen_murata_inductor.py` | Murata inductors from SimSurfing data, netlist and reference sheet. Curves keep their peak and stay within 2 % of every served point (`figcurves.within`); a resonance needs points below 90 % of it on both sides (`figcurves.first_peak`); an AC resistance far above the DC limit that hardly rises with frequency is a gap |
| `partgen_coilcraft.py` | Coilcraft power inductors from the table, the vector L against current and frequency figures (`figpanels.py`) and the published SPICE table; axes and lands that are not text are declared in `partgen_coilcraft_series.py` |
| `partgen_bourns.py`, `partgen_bourns_series.py`, `partgen_chilisin.py` | Bourns SRP, SRN and SRR and Chilisin MHCC/MHCI inductors from their tables, L and temperature rise against current from the sheets' panels (`bourns_figures.py`), SRR1260 core loss from its flux figure and K-factor |
| `partgen_yuden.py` | Taiyo Yuden NR / NRS / NRH / NRV inductors from the catalogue table |
| `partgen_regulator.py` | linear regulators from data-sheet tables, vector figures and the LDO models of TI |
| `partgen_bjt.py` | bipolar transistors of onsemi, JSCJ and Diodes Incorporated from data-sheet tables, vector figures and the maker's models |
| `partgen_protection.py` | ESD and surge protectors of Vishay, ST, TI, onsemi, Nexperia and ProTek from data-sheet tables and vector figures |
| `partgen_zener.py` | Zener diodes of onsemi and Diodes Incorporated from data-sheet tables and vector figures |
| `partgen_charger.py` | linear lithium chargers from declared data-sheet rows, each number checked against its page |
| `partgen_driver.py` | gate drivers from declared data-sheet rows |
| `partgen_loadswitch.py` | load switches, USB power switches, eFuses, ideal diodes and power multiplexers from declared data-sheet rows |
| `partgen_switcher.py` | switching regulators of other makers than TI from declared data-sheet rows, each number checked against its page |
| `partgen_picture_inductor.py` | inductors whose graphs are colour pictures (cjiang FXL, Abracon AOTA) |
| `partgen_ti_switcher.py` | TI switching converters from declared data-sheet rows and readable PSpice models |
| `partgen_nexfet.py` | TI NexFET MOSFETs from data-sheet tables, vector figures and models |
| `modelcheck.py` | compares curves run from a maker's model with the table of the sheet, at the table's own conditions; writes the outcome into the curve (`table_check`), and a difference beyond 25 % into the ambiguities (`--write`); a curve that contradicts the table, or could not be compared, is not used |
| `modelterms.py` | finds model files with a proprietary licence notice and lists their hashes; `--records` takes their values out |
| `partgen_vishay_diode.py` | Vishay diodes from data sheets and models |
| `partgen_murata.py` | Murata ceramic capacitors from SimSurfing data |
| `partgen_ihlp.py` | Vishay IHLP inductors |
| `partgen_kemet_mpx.py` | KEMET MPX inductors from the maker's one-page sheet per part number |
| `partgen_sumida.py` | Sumida CDRH8D43 and CDRH104R inductors from the type data sheets |
| `partgen_sunlord_swrb.py` | Sunlord SWRB1204S / 1205S / 1207S inductors from the catalogue pages |
| `partgen_opto.py` | optocouplers: phototransistor, darlington and logic outputs, from declared data-sheet rows |
| `partgen_reference.py` | shunt and series voltage references from declared data-sheet rows |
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
| dual parts: rating of the package taken for one transistor | say `per transistor` or `package` in `cond` |
