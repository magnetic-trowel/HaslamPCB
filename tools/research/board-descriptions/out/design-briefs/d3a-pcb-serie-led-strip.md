# Series LED strip: narrow strip board of ten LEDs

Corpus id: `d3a-pcb-serie-led-strip` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A long, narrow light bar carrying ten LEDs, from the PCBench routing dataset, which gives no description [S/B]. The
name suggests the LEDs are wired as a series string driven by an external constant-current or voltage source [I].
Success: all ten LEDs light evenly from one supply [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Supply | in | string anode/cathode | string voltage ~10 × V_f (≈20-35 V for a series string), current per LED rating | pads or wires | [I/A] |

## 3. Power
External; no regulator or resistor on board [B]. Series string needs a supply above the summed forward voltages [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | LED count | 10 | [B] |

## 5. What we care about (in priority order)
1. LED spacing along the strip is the visible requirement (even light) [I].
2. String voltage: tens of volts between the ends; modest spacing only [I].
3. LED heat spread into copper if driven near rated current [I].

## 6. Constraints
- Strip shape [B]; no other stated constraints.

## 7. Parts
- Used by the reference board (free to change): 10 LEDs [B].

## 8. Open questions and assumptions
- Whether the strip is series or series-parallel, LED current and colour [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 91.0 × 10.0 mm, 12 footprints, 11 nets; 10 LEDs; silk "Jan Mrázek 2016" [B].
