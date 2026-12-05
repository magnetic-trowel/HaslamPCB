# 2-input XOR gate module from discrete transistors (part of a hand-built 8-bit ALU)

Corpus id: `pcbcorpus-tmarhguy-alu-gate-xor-2in` · Source: https://github.com/tmarhguy/alu @ `5545c67f7027` (MIT) · Evidence: partial

## 1. Goal
One gate module of a hybrid 8-bit ALU built from discrete CMOS transistors and 74HC logic, made to learn digital
logic from first principles [S]. This board implements a 2-input XOR from discrete transistors (16 on the board) [B].
Success: correct XOR truth table with clean logic levels at the system's VCC [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| XOR_IN_A, XOR_IN_B | in | logic inputs | CMOS levels at VCC (5 V class [A]) | pads/headers [A] | [B] |
| XOR_OUT | out | logic output | same | pad/header | [B] |
| VCC, GND | in | supply | mA | same | [B] |

## 3. Power
- Single VCC rail from the ALU system [B]; static CMOS draws only leakage and switching current [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | 2-input XOR | [S/B] |
| REQ-2 | Implementation | discrete CMOS transistors | [S] |

## 5. What we care about (in priority order)
1. Correct transistor-level connectivity (pull-up and pull-down networks) [I].
2. Hand assembly: parts spaced for hand soldering [S/I].
3. Decoupling at VCC entry [I].

## 6. Constraints
- Module board to be wired into the larger ALU [S/I].

## 7. Parts
- Used by the reference board (free to change): 16 discrete transistors [B].

## 8. Open questions and assumptions
- Supply voltage and transistor types (N/P MOSFET split) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 72.0 × 42.5 mm, 19 footprints, 12 nets; silk "XOR_OUT" [B].
