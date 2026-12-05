# KiCad multichannel mixer demo: five-channel line/instrument audio mixer from repeated channel sheets

Corpus id: `kicad-demos-multichannel-multichannel-mixer` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
An audio mixer whose identical input channels are drawn once and repeated, used by KiCad as the demo for its
multichannel (repeated-channel) layout tool [S]. Each 6.35 mm input feeds a TL072-based channel stage and the channels
sum into one output [B/I]. Success: low-noise, low-crosstalk mixing of five inputs from a single 12 V supply, with the
channels laid out as identical copies [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CH1-CH5 | in (one may be the output [A]) | audio | line level, 20 Hz-20 kHz [I] | 5× 6.35 mm jack (Neutrik NMJ6HCD2) | [B] |
| OUT | out | mixed audio | line level [I] | 6.35 mm jack [A] | [B] |
| Power | in | +12 V DC | tens of mA [I] | DC jack (Cliff FC68148) | [B] |

## 3. Power
Single +12 V supply; a resistor divider with decoupling makes the mid-rail bias (vbias, ~6 V) for the op-amps [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | repeated identical channel circuit | [S] |
| REQ-2 | Supply | +12 V single rail | [B] |
| REQ-3 | Op-amps | TL072, one per channel | [B] |

## 5. What we care about (in priority order)
1. Audio noise and crosstalk: high-impedance op-amp inputs near other channels and the summing node; clean vbias
   reference with good decoupling [I].
2. Channel repeatability: each channel's parts and routing identical so the multichannel tool can replicate them [S].
3. Ground return from the jacks to the power input without loops through channel areas [I].

## 6. Constraints
- Jacks are panel-facing parts on one edge [I].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): 5× TL072CD, 5× Neutrik NMJ6HCD2 jacks, Cliff FC68148 DC jack,
  63 resistors, 40 capacitors [B].

## 8. Open questions and assumptions
- Which jack is the output and whether channels have volume pots (no pots in the parts list) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 110.0 × 111.0 mm, 114 footprints, 80 nets; silk "KiCad Multichannel Tool Demo Board TW 2024" [B].
