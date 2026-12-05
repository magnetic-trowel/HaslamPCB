# Olimex VGA2HDMI rev C: USB-powered VGA to HDMI video converter

Corpus id: `olimex-vga2hdmi-vga2hdmi-rev-c` · Source: https://github.com/OLIMEX/VGA2HDMI @ `ec9b53a3b0db` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small adapter that takes analog VGA video from a legacy computer or device and outputs it as HDMI to a modern
monitor [S]. It is powered from USB-C and shows power, VGA-signal and HDMI-signal status on three LEDs [S]. Success:
clean, noise-free picture at common VGA resolutions, reliable HDMI link, and a 51 × 33 mm board with two mounting
holes [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| VGA in | in | RGB analog (0.7 V p-p, 75 Ω), HSync, VSync, DDC (SCL/SDA) | pixel clocks up to ~165 MHz | VGA connector (DE-15 or cable) | [S/B/I] |
| HDMI out | out | 3 TMDS data pairs + clock, DDC, HPD, 5 V | up to ~1.65 Gbit/s per pair, 100 Ω differential | HDMI type A | [S/B/I] |
| USB-C | in | power only | 5 V, a few hundred mA | USB-C | [S] |
| Status LEDs | out | power, VGA signal, HDMI signal | — | 3 LEDs | [S] |

## 3. Power
- USB-C 5 V input (+5V_USB) [S/B].
- 3.3 V and 1.8 V rails (+3.3V, +1.8V) with separately filtered analog rails AV33 and AV18 for the converter's ADC/PLL
  [B]; regulator type not identified (2 inductors on board suggest bucks) [B/I].
- HDMI_5V supplied to the sink with current limit / back-drive protection [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | VGA input to HDMI output | [S] |
| REQ-2 | Power | USB-C | [S] |
| REQ-3 | Indicators | power, VGA signal, HDMI signal LEDs | [S] |
| REQ-4 | Size | 51 × 33 mm, 2 mounting holes | [S] |

## 5. What we care about (in priority order)
1. Analog RGB inputs: 75 Ω terminated video into the converter's ADCs; keep them short, shielded by ground and away
   from TMDS and switching supplies; noise shows as picture artefacts [I].
2. TMDS output pairs: 100 Ω differential, intra-pair skew within a few ps, pair-to-pair matching, ESD at the connector [I].
3. Analog supply isolation: AV33/AV18 filtered from digital rails (ferrite + caps) for the ADC and PLL [B/I].
4. 24.576 MHz crystal for the converter: short, guarded [B/I].
5. DDC passthrough/EDID lines at 5 V vs 3.3 V levels [I].

## 6. Constraints
- Board size 51 × 33 mm with 2 mount holes [S].
- VGA and HDMI on opposite edges, USB-C on an edge [I].

## 7. Parts
- Required or named by the source: none beyond the connectors [S].
- Used by the reference board (free to change): CV8986 VGA-to-HDMI converter (QFN56), 24.576 MHz crystal [B].

## 8. Open questions and assumptions
- Maximum input resolution and refresh rate [A].
- Stated size 51 × 33 mm differs from the measured 55 × 31 mm outline (likely includes connector overhang or rounding) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 31.0 × 55.0 mm, 99 footprints, 72 nets; 29 resistors, 26 capacitors, 2 inductors, 1 diode [B].
