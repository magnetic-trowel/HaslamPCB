# Winterbloom Big Honking Button: programmable Eurorack module with one large button, gate/CV in and audio out

Corpus id: `wntrblm-big-honking-button-board` · Source: https://github.com/wntrblm/Big_Honking_Button @ `7fcb5bfe5999` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
An open-source Eurorack synthesizer module [S]: a large push button plus gate and CV inputs trigger sounds that a
SAMD21 microcontroller (CircuitPython-style, firmware on external flash) plays out as audio and gates [B/I]. Users are
modular-synth musicians who reprogram it over USB [I]. Success: clean audio at modular levels, reliable gate
detection, safe operation on a ±12 V Eurorack bus [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Eurorack power | in | +12 V, -12 V, GND | tens of mA [A] | 2x5 / 2x8 shrouded header | [B] |
| GATE_IN | in | trigger/gate | 0-10 V class Eurorack gate | 3.5 mm jack (panel) [A] | [B] |
| CV_IN | in | control voltage | ±5 V or 0-10 V class [A] | 3.5 mm jack | [B] |
| AUDIO_OUT | out | audio from MCU DAC, scaled by op-amp | ~±5 V (10 Vpp) Eurorack audio [I] | 3.5 mm jack | [B] |
| GATE_OUT | out | gate | 0-5 V via buffer (74AHCT1G125) | 3.5 mm jack | [B] |
| Button | in | big panel button | — | on main board or panel board [A] | [S/I] |
| USB | bidirectional | programming / storage | USB 2.0 FS, 90 Ω | micro-USB right-angle | [B] |
| SWD | bidirectional | debug | 3.3 V | pads | [B] |

## 3. Power
- Eurorack ±12 V; LM7805 linear regulator 12 V → 5 V, AP2112K 5 V → 3.3 V for the MCU [B].
- LM4040 shunt reference provides -10 V (VREF_-10) for offsetting the audio/CV op-amp stage [B].
- TL072 dual op-amp on ±12 V for the output stage; MCP6001 on 3.3 V for input conditioning [B/I].
- Reverse-polarity protection on the Eurorack header (diodes) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Format | Eurorack module | [S] |
| REQ-2 | MCU | ATSAMD21G18 with 8 MB SPI flash (GD25Q64) | [B] |
| REQ-3 | I/O | gate in, CV in, gate out, audio out, button, USB | [B] |

## 5. What we care about (in priority order)
1. Audio output noise: DAC output scaled and offset by the TL072 on ±12 V; keep digital return currents and USB
   away from the analog path and the -10 V reference [I].
2. Input protection: gate and CV inputs see arbitrary ±12 V; clamp before the 3.3 V ADC [I].
3. Linear regulator heat: LM7805 drops 7 V at the module current [I].
4. Eurorack power header polarity keyed and protected [I].

## 6. Constraints
- Eurorack: board width set by the HP panel, height under 128.5 mm (3U), depth behind the panel shallow [I].
- Jacks and button align to the front-panel holes [I].

## 7. Parts
- Required or named by the source: none beyond Eurorack [S].
- Used by the reference board (free to change): ATSAMD21G18A, GD25Q64C, TL072, MCP6001, LM7805, AP2112K-3.3,
  LM4040-10, 74AHCT1G125, micro-USB, Eurorack power header [B].

## 8. Open questions and assumptions
- Panel width (HP) and whether jacks/button are on this board or a separate panel board [A].
- CV input range [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 40.1 × 49.28 mm, 54 footprints, 63 nets; title "Big Honking Button" [B].
