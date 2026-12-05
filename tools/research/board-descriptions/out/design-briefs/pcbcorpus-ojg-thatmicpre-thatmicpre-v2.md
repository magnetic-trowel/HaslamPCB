# ThatMicPre v2 (rack): switched-gain microphone preamplifier with 48 V phantom power

Corpus id: `pcbcorpus-ojg-thatmicpre-thatmicpre-v2` · Source: https://github.com/ojg/thatmicpre @ `c9735275db93` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
A simple, high-quality DIY microphone preamplifier for acoustic measurement work, with a stepped gain switch so gain
settings are repeatable [S]. It is built around a THAT1510/1512 instrumentation preamp (SSM2019 and INA217 also fit),
uses common through-hole parts, and runs from one 48 V DC adapter that also provides phantom power [S]. This is the
rack-enclosure version with the gain switch on the front [S]. Success: the measured specifications below (THD+N, gain
accuracy, bandwidth, output level) are met at every gain step [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Mic input | in | balanced microphone signal, 48 V phantom switchable | 2.0 kΩ differential input impedance | Neutrik XLR female (NC3FBH2) | [S/B] |
| Line output | out | impedance-balanced output | 200 Ω, max +20 dBu | Neutrik XLR male (NC3MBH) and 6.35 mm jack | [S/B] |
| DC input | power in | 48 V DC | 30 mA max | barrel jack | [S/B] |
| Gain switch | in | 12 steps: 0, 10, 15 ... 60 dB | — | 12-position rotary switch | [S/B] |
| Phantom, phase switches | in | 48 V on/off, polarity invert | — | DPDT push switches | [S/B] |
| LED header | out | power indicator | — | pin header | [B] |

## 3. Power
- Single 48 V DC input, 30 mA max; lower input voltages work with reduced phantom voltage and output level [S].
- Discrete regulation and filtering with transistors, capacitors and zener diodes (no regulator ICs): V48P phantom
  supply, V35P amplifier supply and V18P mid-rail (virtual ground) for single-supply operation [S/B].
- Phantom feed through matched resistors to both input legs, with input protection per THAT application notes [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Gains | 0, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60 dB | [S] |
| REQ-2 | Gain accuracy | ±0.5 dB from nominal with standard-series resistors (source writes "R12-series", likely E12) | [S] |
| REQ-3 | Bandwidth | 0/-3 dB, 10 Hz to 100 kHz at all gains | [S] |
| REQ-4 | Input impedance | 2.0 kΩ differential at 1 kHz | [S] |
| REQ-5 | Output | impedance-balanced, 200 Ω at 1 kHz | [S] |
| REQ-6 | Max output | +20 dBu at 0.1 % THD, 1 kHz | [S] |
| REQ-7 | Distortion | THD+N < 0.005 % at 1 kHz, +18 dBu out, all gains, 20 Hz-20 kHz | [S] |
| REQ-8 | Supply | 48 V DC, 30 mA max | [S] |
| REQ-9 | Phantom | 48 V, switchable; phase invert switch | [S] |
| REQ-10 | Parts | through-hole, common parts; THAT1510/1512 (SSM2019, INA217 compatible) | [S] |
| REQ-11 | Enclosure | Hammond 1455K120x (shielded by copper-clad panels) | [S] |

## 5. What we care about (in priority order)
1. Input stage noise and symmetry: at 60 dB gain the input-referred noise is ~1 nV/√Hz class, so the mic input pair
   (XLR to protection to the THAT1512 inputs) must be short, symmetric and away from the supply regulators and the
   phantom switch; common-mode rejection depends on matched legs [S/I].
2. Gain-setting network: the rotary switch and its RG resistors sit in the low-impedance gain path (RG down to ~10 Ω at
   60 dB); trace resistance and pickup there add gain error and noise [S/I].
3. Grounding: single-point star between input ground, supply return and chassis (XLR pin 1 to chassis) to avoid hum
   loops [I].
4. Supply ripple rejection: discrete regulators and filters feeding V35P and V18P; their bulk capacitor return currents
   kept out of the signal ground [S/I].
5. Phantom 48 V and input protection: 48 V on the input legs, protection diodes and large coupling capacitors; spacing
   modest (48 V) [S/I].

## 6. Constraints
- Rack version: gain switch on the front, connectors at the rear of a Hammond 1455K120x enclosure [S].
- PCB 75 × 120 mm per the specification (the rack file is larger, see section 9) [S].
- Through-hole parts for DIY assembly [S].

## 7. Parts
- Required or named by the source: THAT1510 or THAT1512 (alternatives SSM2019, INA217) [S].
- Used by the reference board (free to change): THAT1512P08, Neutrik NC3FBH2 / NC3MBH / NMJ6HFD2, Lorlin-type
  12-position rotary switch, 2 DPDT push switches, 2 transistors, 14 diodes (zeners and protection), 2 inductors [B].

## 8. Open questions and assumptions
- The 6.35 mm jack's role (unbalanced output or insert) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 140.0 × 74.17 mm, 89 footprints, 57 nets; 29 resistors, 18 capacitors, 2 inductors, 14 diodes, 1 LED,
2 transistors; title block "THAT MicPre v2.0, OJG" [B].
