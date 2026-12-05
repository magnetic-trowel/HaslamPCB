# Sangaboard v0.4: stepper-motor controller for the OpenFlexure microscope

Corpus id: `bath-open-instrumentation-group-sangaboard-sangaboard-v0-4` · Source: https://gitlab.com/bath_open_instrumentation_group/sangaboard.git @ `f6f854e32cd2` (CERN-OHL-1.2) · Evidence: thin

## 1. Goal
The motor controller of the OpenFlexure open-source microscope [S]: it drives the small stepper motors of the
microscope's XYZ stage under command from a host (typically a Raspberry Pi) over USB [I]. Users are scientists and
makers building low-cost microscopes [I]. Success: smooth, reliable stepping of three motors from a 5 V supply [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | serial command link, likely power | USB 2.0 FS | USB connector | [B/I] |
| Motor outputs ×3 | out | unipolar steppers (28BYJ-48 class) [A] | 5 V, ~100-250 mA per motor [A] | 5-pin headers [A] | [I] |
| Host header | bidirectional | Raspberry Pi connection [A] | 3.3/5 V | header [A] | [A] |

## 3. Power
5 V from USB or an external 5 V input [A]; Darlington or MOSFET drivers for the motor coils with flyback clamps [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | motor controller for OpenFlexure | [S] |
| REQ-2 | Host link | USB | [B] |

## 5. What we care about (in priority order)
1. Motor coil drive currents and their return path away from the MCU [I].
2. USB full-speed pair (90 Ω) [I].

## 6. Constraints
- Must fit the OpenFlexure microscope body / electronics mount [I].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): not listed in the packet [B].

## 8. Open questions and assumptions
- MCU (earlier Sangaboards use an ATmega32U4, Arduino-compatible) and motor driver parts [A].
- Number of motors and connector types [A].
- Packet holds only a one-line description and no parts or nets.

## 9. Reference board (withhold for a description-only test)
2 copper layers, 65.0 × 56.5 mm, 96 footprints, 96 nets [B].
