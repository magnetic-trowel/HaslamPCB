# FogDrive ATtiny45 slim: battery-powered heater/firing controller with one button

Corpus id: `d3a-fogdrive-attiny45-slim` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
The source text describes only the PCBench routing dataset, not this board [S]. From the name and nets (+BATT, BUTTON,
FIRE, LED) this is a tiny controller that, when the user presses a button, switches battery current through a load
(the "fire" output, e.g. a heater coil in a vaporiser) with a MOSFET, under ATtiny45 control, with an LED indicator
[B/I]. Success: the load fires only while commanded, at a controlled duty cycle, from a single cell [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery | power in | single Li-ion cell [A] | ~3.0-4.2 V, several amps to the load [A] | Batt+/Batt- pads | [B/I] |
| Button | in | fire / user button | logic | pad | [B] |
| Fire output | out | load drive via MOSFET | battery voltage, PWM, amps [A] | pad | [B/I] |
| LED | out | indicator | — | pad | [B] |

## 3. Power
- Runs directly from the battery; AREF filtered for battery-voltage measurement [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | ATtiny45 (DIP-8) | [B] |
| REQ-2 | Load switch | one MOSFET low-side switch [I] | [B/I] |

## 5. What we care about (in priority order)
1. Load current path: battery through MOSFET to the fire output; wide copper, low resistance [I].
2. MCU supply decoupling against load-switching dips [I].

## 6. Constraints
- Very small ("slim") board [B/I].

## 7. Parts
- Used by the reference board: ATtiny45-P, 1 transistor, 2 resistors, 2 capacitors [B].

## 8. Open questions and assumptions
- Load type and current; battery chemistry [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 16.51 × 19.05 mm, 9 footprints, 9 nets; silk "Batt +" / "Batt −" [B].
