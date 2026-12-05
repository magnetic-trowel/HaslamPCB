# NoiseCard: solar-powered ambient noise level meter with LED bar display

Corpus id: `pcbcorpus-tcsullivan-noisecard-noisecard` · Source: https://github.com/tcsullivan/noisecard @ `656b892d94b5` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A very simple card that shows ambient noise level so people notice when their surroundings are loud enough to harm
hearing [S]. An ultra-low-power microcontroller samples a digital MEMS microphone periodically, computes a decibel
level and shows it by blinking LEDs [S]. It needs only a few milliwatts and runs directly from a small solar cell
with no battery, with large capacitors as a short reserve [S]. Success: plausible dB readings (A-weighted SPL,
±1-3 dB class with a calibrated I2S mic [I]) under indoor/outdoor light without a battery [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Solar cell | in | power | KXOB25 cell, ~1.5 V, a few mA in good light [I] | on-board cell | [S/B] |
| I2S microphone | in | MIC_BCLK, MIC_WS, MIC_DATA_OUT | 1.8 V; audio at ~32-48 kHz sample rate [I] | MEMS mic (ICS-43434 class [I]) | [B] |
| LED display | out | 10 LEDs (LED0-LED9) | a few mA, pulsed | LEDs | [S/B] |
| Switch | in | DPDT on/off or mode | — | slide switch | [B] |
| SWD | in | programming | 1.8 V | Tag-Connect TC2030 | [B] |

## 3. Power
- Solar cell (VDC) charges storage capacitors; LM3670 buck (2 MHz class, confirm) to +1V8 for MCU and microphone [B/I].
- Budget: a few mW total [S]; quiescent current of every part matters [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Power | direct solar, no battery; capacitor reserve | [S] |
| REQ-2 | Consumption | a few milliwatts | [S] |
| REQ-3 | Indication | blinking LEDs | [S] |
| REQ-4 | MCU | ultra-low-power (STM32G031 on the board) | [S/B] |

## 5. What we care about (in priority order)
1. Energy: harvesting from a small cell; low-leakage storage capacitors and an efficient buck at light load; LED
   current pulses dominate the budget [S/I].
2. Microphone placement and acoustics: sound port must face open air (port hole through or beside the board as the
   mic requires); keep mechanical noise away [I].
3. I2S clock (MHz-range BCLK) short and away from the buck switch node [I].
4. Card form factor fits a box/enclosure (Hammond drawing on the board) [B].

## 6. Constraints
- Card-shaped board fitting a Hammond enclosure (fabrication drawing on the board) [B].

## 7. Parts
- Used by the reference board (free to change): STM32G031F6P, LM3670MF, KXOB25-02X8F solar cell, CK JS202011 DPDT
  switch, Tag-Connect TC2030 footprint, 10 LEDs [B].

## 8. Open questions and assumptions
- The quoted product page describes a different, ESP32-based sound level meter; only the README matches this
  board [B/A].
- Microphone part not in the parts list [A].
- Title block states CERN-OHL-S while the repository is GPL-3.0 [B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 85.0 × 50.0 mm, 32 footprints, 29 nets; 4 resistors, 9 capacitors, 1 inductor, 10 LEDs; title block
"NoiseCard", bitgloo [B].
