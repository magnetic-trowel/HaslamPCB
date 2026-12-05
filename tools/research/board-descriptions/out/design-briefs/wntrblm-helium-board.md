# Winterbloom Helium: precision buffered multiple and adder, Eurorack module

Corpus id: `wntrblm-helium-board` · Source: https://github.com/wntrblm/Helium @ `1cecf97abaad` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A Eurorack synthesizer module that copies control voltages to several outputs without loading the source
(buffered multiple) and can sum inputs (adder), with precision good enough for 1 V/octave pitch CV [S/I]. Success:
outputs track inputs within a few mV (sub-cent pitch error) with low noise [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| IN A, IN B, IN C | in | CV/audio | ±10 V Eurorack, DC-audio | 3.5 mm jacks | [B] |
| OUT A1-A3, B1-B3, C1 | out | buffered copies / sums | ±10 V, low impedance | 3.5 mm jacks | [B] |
| Power | in | ±12 V | Eurorack bus | 2x5 or 2x8 power header [I] | [B] |

## 3. Power
±12 V from the Eurorack bus with reverse-protection diodes (2 diodes) [B/I]; four OPA4991 quad op-amps (~0.5 mA per
channel) [B/I]. Output LEDs show signal [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | precision buffered multiple and precision adder | [S] |
| REQ-2 | Format | Eurorack, ±12 V | [S/I] |

## 5. What we care about (in priority order)
1. Precision: unity-gain buffers and summing amplifier with matched precision resistors; offset and gain error at
   mV level; keep high-impedance inputs and summing nodes away from LED drive currents [I].
2. Noise and crosstalk between channels; op-amp supply decoupling on both rails [I].
3. Ground: shared jack sleeve ground and power ground, avoid LED current in signal ground [I].

## 6. Constraints
- Eurorack panel width; board 20 mm wide (fits ~4 HP), 108 mm tall [B/I]; jacks through the front panel [I].
- 2 layers, 1.6 mm, 0.2 mm track/space, pink mask (stated on silk) [B].

## 7. Parts
- Used by the reference board (free to change): 4× OPA4991, 10 Thonkiconn-style WQP518MA jacks, 8 LEDs [B].

## 8. Open questions and assumptions
- How the adder and normalling are wired between jacks (from jack switches) [A]. Target accuracy [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 20.0 × 108.0 mm, 67 footprints, 55 nets; 20 resistors, 11 capacitors, 2 diodes, 8 LEDs; title
"Helium" v3 [B].
