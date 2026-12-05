# 2-input XNOR gate module: discrete-MOSFET CMOS logic gate for a hand-built 8-bit ALU

Corpus id: `pcbcorpus-tmarhguy-alu-gate-xnor-2in` · Source: https://github.com/tmarhguy/alu @ `5545c67f7027` (MIT) · Evidence: partial

## 1. Goal
One gate module of a student-built hybrid 8-bit ALU whose core logic gates are made from hand-soldered discrete CMOS
transistors, to learn computer systems from first principles [S]. This board implements a 2-input XNOR (inputs A, B,
output) from discrete MOSFETs [S/B]. Success: correct XNOR truth table at the ALU's logic levels, easy hand assembly [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| XNOR_IN_A, XNOR_IN_B | in | logic inputs | CMOS levels at VCC (5 V assumed, matches 74HC parts in the ALU) | pads/headers | [B/A] |
| XNOR_OUT | out | logic output | CMOS at VCC | pad/header | [B] |
| VCC, GND | in | supply | 5 V assumed | pads | [B/A] |

## 3. Power
External VCC; no regulator on the board [B]. Static CMOS draws only switching current [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | 2-input XNOR | [S/B] |
| REQ-2 | Technology | discrete CMOS MOSFETs (complementary pairs) | [S] |

## 5. What we care about (in priority order)
1. Correct complementary pull-up/pull-down networks; short gate connections; no floating gates [I].
2. Hand-solderable spacing for discrete transistors [S/I].

## 6. Constraints
- Module from a library of gate boards that compose the 270 × 270 mm ALU [S].

## 7. Parts
- Used by the reference board (free to change): 16 discrete MOSFETs [B].

## 8. Open questions and assumptions
- Supply voltage and transistor types (n/p MOSFET part numbers) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 77.5 × 43.0 mm, 19 footprints, 13 nets; 16 transistors [B].
