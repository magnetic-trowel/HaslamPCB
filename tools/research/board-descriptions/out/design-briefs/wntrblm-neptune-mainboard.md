# Winterbloom Neptune: Eurorack diode-ladder filter module

Corpus id: `wntrblm-neptune-mainboard` · Source: https://github.com/wntrblm/Neptune @ `ff0493397da3` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
An analog voltage-controlled filter for Eurorack modular synthesizers, built around a diode ladder with an added
"salt" (drive/distortion) control [S/B]. Musicians patch audio into low-pass and high-pass inputs and modulate cutoff,
resonance and salt with control voltages [B/I]. Success: musical, low-noise filtering with stable cutoff tracking and
controllable resonance over the Eurorack signal range [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| LOW_PASS_IN, HIGH_PASS_IN, SALT_IN | in | audio | ±5 V (10 Vpp) Eurorack audio [I] | 3.5 mm jacks | [B] |
| Cutoff / FM CV, RESONANCE_CV, SALT_CV | in | control voltages | ±5 V to ±10 V [I] | 3.5 mm jacks | [B] |
| OUT | out | filtered audio | ±5 V [I] | 3.5 mm jack | [B] |
| Eurorack power | in | +12 V, −12 V | tens of mA per rail [A] | 2x5 shrouded keyed header | [B] |
| Pots, LEDs | in/out | front-panel controls, indicators | — | panel parts (18 LEDs) | [B] |

## 3. Power
- ±12 V from the Eurorack bus [B]; reverse-polarity protection by series diodes [I].
- ±8 V references (+8VREF, −8VREF) from a TL431 shunt reference and op-amp buffers for pots and CV offsets [B/I];
  a 2.5 V unbuffered node [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Filter type | diode ladder low-pass, with high-pass input | [S/B] |
| REQ-2 | Modulation | cutoff (FM), resonance and salt CV inputs | [B] |
| REQ-3 | Format | Eurorack module, 2x5 power header | [B] |

## 5. What we care about (in priority order)
1. Audio noise and crosstalk: the ladder core and op-amp (6× TL074) stages are high-impedance nodes; keep CV, LED
   drive and power lines away; solid ground return [I].
2. Exponential converter / cutoff accuracy: matched transistors and temperature-sensitive bias; keep them thermally
   coupled and away from warm parts [I].
3. Reference stability: ±8 V references decoupled and quiet [B/I].
4. Eurorack power entry: reverse protection and bulk decoupling at the header [I].
5. Panel mechanics: jacks, pots and LEDs at front-panel positions [I].

## 6. Constraints
- Eurorack 3U module: board height ~110 mm behind the panel; panel width in HP not stated [B/I].
- Power header keyed/shrouded per Eurorack convention [B].

## 7. Parts
- Required or named by the source: none beyond the diode ladder concept [S].
- Used by the reference board (free to change): 6× TL074, TL431A, 8 compact 3.5 mm jacks (WQP518MA), shrouded 2x5
  header, 33 diodes (ladder and protection), 4 transistors [B].

## 8. Open questions and assumptions
- Panel width and pot count [A].
- Cutoff range and V/oct tracking requirement [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 60.0 × 110.0 mm, 279 footprints, 152 nets; 148 resistors, 38 capacitors, 33 diodes, 18 LEDs; title
block "Neptune v3, Winterbloom" [B].
