# FanPico 0804D: Raspberry Pi Pico based smart PWM fan controller, 8 fans and 4 motherboard inputs

Corpus id: `pcbcorpus-tjko-fanpico-fanpico-31b08e` · Source: https://github.com/tjko/fanpico @ `260934f58955` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A standalone controller for 4-pin PWM PC fans built on a Raspberry Pi Pico (or Pico W) [S]. It sits between the PC
motherboard's fan headers and the fans: it reads the motherboard's PWM demands, applies user-defined fan curves (also
from temperature sensors) and drives the fans, while reporting fake or real tachometer signals back to the
motherboard [S/B]. Also used on 3D printers and network racks [S]. Configured via USB serial console (SCPI), a desktop
app or a web interface over Wi-Fi [S]. Success: smooth independent speed control of 8 fans, accurate tach and
temperature readings, OS-independent operation [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Fan outputs 1-8 | out | 12 V power, PWM, tach in | PWM 25 kHz open-drain 5 V class; tach open-collector; ~1 A per fan class [I] | 4-pin PC fan headers | [S/B] |
| MB fan inputs 1-4 | in/out | read motherboard PWM, generate tach back to MB; 12 V from MB headers | 12 V, 25 kHz PWM | 4-pin fan headers | [S/B] |
| AUX 12 V | in | auxiliary fan power | 12 V, several amps [A] | power connector ("AUX POWER") | [B] |
| Temperature sensors 1-2 | in | NTC thermistors | analog, ADC with 3.0 V reference | JST XH 2-pin | [B] |
| 1-Wire | bidirectional | digital temperature sensors | 3.3 V | 3-pin terminal block | [B] |
| QWIIC | bidirectional | I2C sensors / display | 3.3 V | JST SH 4-pin | [B] |
| Serial | bidirectional | 3.3 V TTL console | — | header | [S] |
| USB | bidirectional | console via Pico's micro-USB | USB FS | on Pico | [S] |
| Status LEDs, button | out/in | per-fan LEDs, reset/user button | — | — | [B] |

## 3. Power
- 12 V fan power from the motherboard fan header(s) ("Main Power") or AUX 12 V input, selectable [B].
- Optional 5 V from 12 V via SPX1117-ADJ linear regulator (5V_REG_SEL) or from USB VBUS to the Pico VSYS [B/I].
  Linear drop 12 → 5 V at Pico load (~50-100 mA) dissipates ~0.5-0.7 W [I].
- 3.3 V from the Pico's on-module buck; LM4040 3.0 V shunt reference for the ADC (ADC_REF), separate AGND [B].
- Protection diodes on fan and tach lines (57 diodes) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | Raspberry Pi Pico / Pico W (RP2040) | [S] |
| REQ-2 | Fan outputs | 8 PWM fans | [B] |
| REQ-3 | Motherboard inputs | 4 | [B] |
| REQ-4 | Temperature inputs | 2 thermistor + 1-Wire | [B] |
| REQ-5 | Board size | 135 × 81.5 mm | [S] |
| REQ-6 | Interfaces | USB serial console, TTL serial, Wi-Fi web UI (Pico W), QWIIC | [S/B] |

## 5. What we care about (in priority order)
1. 12 V fan power distribution: summed fan current (up to ~8-10 A if all fans draw 1 A [A]) from MB headers/AUX to the
   fan headers; copper width on a 2-layer board [I].
2. Analog temperature measurement: thermistor dividers on the 3.0 V reference with AGND separated from fan return
   currents [B/I].
3. Signal conditioning: 25 kHz PWM outputs buffered to 5 V (74AHCT126), MB PWM inputs level-shifted (CD74HC4050), tach
   inputs multiplexed (74HC4051); open-collector levels and pull-ups [B/I].
4. Linear regulator heat (SPX1117 at 12 V in) [I].
5. Wi-Fi antenna of the Pico W at the module end must not be covered by copper [I].

## 6. Constraints
- 135 × 81.5 mm PCB [S]; DIY kit assembly (Pico on headers) [S].
- Fan headers are standard 4-pin PC fan connectors [B].

## 7. Parts
- Required or named by the source: Raspberry Pi Pico / Pico W [S].
- Used by the reference board (free to change): 2× SN74AHCT126, CD74HC4050, 74HC4051, SPX1117-ADJ, LM4040-3.0,
  fan headers, JST XH, JST SH, TE terminal block [B].

## 8. Open questions and assumptions
- Maximum current per fan header and on the AUX input [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 135.0 × 81.5 mm, 216 footprints, 131 nets; 59 resistors, 28 capacitors, 57 diodes, 17 LEDs,
4 transistors; silk "FanPico-0804D v1.3(b) 2024-08-29", "AUX POWER", "Main Power" [B].
