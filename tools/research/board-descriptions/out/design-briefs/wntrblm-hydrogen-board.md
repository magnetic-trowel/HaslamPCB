# Winterbloom Hydrogen: 1U Eurorack precision buffered multiple

Corpus id: `wntrblm-hydrogen-board` · Source: https://github.com/wntrblm/Hydrogen @ `116763d35b46` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A buffered multiple for 1U-tile Eurorack modular synthesizers: two inputs (A, B) are each copied to four outputs
through precision op-amp buffers, so control voltages (e.g. 1 V/oct pitch) can be split without loading or error [S/B].
Success: outputs track the input with millivolt-level accuracy, no crosstalk, and input B normalled to A when unpatched
[I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| IN A, IN B | in | CV/audio signals | ±10 V class [I] | 3.5 mm jacks | [B] |
| OUT A1-A4, OUT B1-B4 | out | buffered copies | ±10 V, low output impedance | 3.5 mm jacks | [B] |
| Eurorack power | in | ±12 V | tens of mA | Eurorack power header [A] | [B] |
| LEDs | out | 4 LEDs (signal/activity) | — | — | [B] |

## 3. Power
- ±12 V Eurorack bus; diodes for reverse-polarity protection [B/I]. No converters [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Format | 1U Eurorack | [S] |
| REQ-2 | Function | precision buffered multiple, 2 × 1-to-4 | [S/B] |

## 5. What we care about (in priority order)
1. Precision: OPA4991 buffers with low offset; DC error from ground drops and leakage must stay at the mV level for
   1 V/oct use [I].
2. Supply decoupling at the op-amps and protection diodes on the ±12 V input [I].
3. Jack mechanics: positions fixed by the 1U front panel [I].

## 6. Constraints
- 1U Eurorack tile form factor; jacks on the panel side [S/I].

## 7. Parts
- Used by the reference board (free to change): OPA4991 (2), LM358 (LED driver, likely), WQP518MA jacks (10) [B].

## 8. Open questions and assumptions
- Normalling of input B to A and LED function are assumed [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 70.1 × 22.5 mm, 41 footprints, 37 nets; corpus marks it partially routed [B].
