# Micro-Pico: small all-analog monosynth with two VCOs, two envelopes, an LFO and a plug-in VCF

Corpus id: `pcbcorpus-jordanaceto-micro-pico-micro-pico` · Source: https://github.com/JordanAceto/micro-pico @ `db0dd1ef577c` (CC-BY-4.0) · Evidence: rich

## 1. Goal
A compact desktop analog monophonic synthesizer with an all-analog signal path: two SSI2130 VCOs, two Minimoog-style
envelope generators, a modulation LFO, a swappable plug-in VCF board and a linear SSI2162 VCA, with patch points for
experimentation [S]. Users are synth hobbyists and players who want a small, simple jam instrument [S]. Powered from
a 9 V guitar-pedal adapter [S]. Success: in-tune, stable VCOs (1 V/oct), clean low-noise audio, and correct
modulation ranges [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 9 V DC | in | power | 9 V center-negative, ~220 mA + ~100 mA for the VCF board | 2.1 mm barrel jack (CUI PJ-011A) | [S/B] |
| Audio out | out | VCA output | line/modular level [A] | 3.5 mm jack (PJ301M-12) | [B] |
| V/oct in | in | pitch CV | 1 V/oct | 3.5 mm jack | [B] |
| Gate / trigger in | in | envelope gate | 0-5/10 V | 3.5 mm jack | [B] |
| Mod CV in | in | LFO depth (mod wheel) | CV | 3.5 mm jack | [S/B] |
| External audio in | in | into the filter | audio | 3.5 mm jack | [B] |
| Sync in (hard/soft) | in | VCO sync | pulse | jacks | [S/B] |
| Aux patch points | in/out | VCO FM, PWM, VCF cutoff (±5 V), VCA amplitude (0-5 V), white noise out (±5 V) | as stated | Keystone test points | [S/B] |
| VCF plug-in port | bidirectional | signal in/out, CV, envelope, power to filter board | ±12 V, audio, CV | plug-in header | [S/B] |
| Panel controls | in | pots, mini toggles, 2 rotary switches | — | panel-mount | [B] |

## 3. Power
- 9 V DC (RAW_9VDC) with reverse-polarity protection [S/B/I].
- LT3467A boost/inverting converter generates the ±12 V bipolar rails from 9 V (1.3 MHz class, confirm from
  datasheet) [B/I].
- L78L05 regulator for +5 V (TLC555, logic) [B].
- References: LM4040 2.5 V (LOCAL_2V5_REF) and -5 V reference (−5V_REF) for VCO and envelope accuracy [B].
- Total ~220 mA at 9 V without VCF, plus ~100 mA with a VCF board; supply ≥ 500 mA [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | VCOs | 2× SSI2130, sine/triangle/saw/pulse, hard and soft sync B→A, shared PW control | [S] |
| REQ-2 | Envelopes | 2 ADSR-type (shared D/R pot) | [S] |
| REQ-3 | LFO | triangle, square, S&H; routable to FM, PWM, VCF | [S] |
| REQ-4 | VCF | swappable plug-in board (required to complete the synth) | [S] |
| REQ-5 | VCA | linear, SSI2162 | [S] |
| REQ-6 | Aux CV ranges | FM, PWM, VCF ±5 V; VCA 0-5 V; noise out ±5 V | [S] |
| REQ-7 | Power | 9 V DC center-negative, ≥500 mA adapter | [S] |
| REQ-8 | Enclosure idea | small Hammond 1590-class box (silk note) | [B] |

## 5. What we care about (in priority order)
1. VCO pitch accuracy: the SSI2130 exponential converters are temperature- and reference-sensitive; 1 V/oct scaling
   resistors and references (2.5 V, −5 V) must be stable and quiet; keep VCO cores away from heat sources (the
   switching converter, 78L05) [I].
2. Switching converter noise: LT3467A ±12 V generation from 9 V at ~MHz switches next to audio paths; filter its
   outputs and keep its hot loop and switch node away from VCO, VCA and audio jacks [I].
3. Audio signal path noise and crosstalk: TL072 mixers, VCA and filter port; separate analog return from LED and 555
   switching currents [I].
4. S&H and noise: LF398 sample-and-hold and white-noise source (high-gain) sensitive to coupling [B/I].
5. Panel mechanics: jacks, pots, toggles and rotary switches set by the front panel [I].

## 6. Constraints
- Panel-mount controls and jacks on the main board; small enclosure in mind [S/B].
- Uses one external VCF plug-in board via a defined port [S].

## 7. Parts
- Required or named by the source: 2× SSI2130, SSI2162 [S].
- Used by the reference board (free to change): 8× TL072, 2× TLC555, 2× LM4040C-2.5, 2× SSI2162, 2× CD4052B, CD4053,
  LT3467A, L78L05, LF398, PJ301M-12 jacks, CUI PJ-011A, SR1712F rotary switches, mini toggles [B].

## 8. Open questions and assumptions
- Output level and whether the output drives headphones [A].
- Exact pot count and layout of the front panel [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 134.62 × 113.03 mm, 333 footprints, 211 nets; 146 resistors, 80 capacitors, 1 inductor, 13 diodes,
1 LED, 3 transistors; title "Micro-Pico Tiny Monosynth" rev 1.0 [B].
