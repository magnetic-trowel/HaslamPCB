# EnvOpenPico RP2040: Raspberry Pi Pico clone with USB-C, reset button and linear regulator

Corpus id: `pcbcorpus-envious-data-envopenpico-envopenpico-rp2040` · Source: https://github.com/Envious-Data/EnvOpenPico @ `a88e551b4009` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A mostly drop-in replacement for the Raspberry Pi Pico built on the RP2040 [S]. Changes from the Pico: USB-C instead
of micro-USB, an added reset button, and a linear 3.3 V regulator instead of the buck-boost to avoid switching noise
(useful for audio) [S]. GPIO23 drives an optional default-on LED; GPIO29 has no VSYS sense FET [S]. USB and BOOTSEL
test pads stay where the Pico has them [S]. Success: pin- and footprint-compatible with Pico projects [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | 5 V power and USB 2.0 FS | 12 Mbit/s, 90 Ω | USB-C (USB 2.0) | [S] |
| Pico pin rows | bidirectional | GPIO0-28, ADC, VSYS, VBUS, 3V3, 3V3_EN, RUN, ADC_VREF, AGND | 3.3 V | 2 × 1×20 0.1" (Pico pinout, castellated per Pico [A]) | [S/B] |
| SWD | in | debug | 3.3 V | 1×3 header | [B] |
| Buttons | in | BOOTSEL, RESET | — | tactile | [S/B] |
| Test pads | — | USB D+/D-, BOOTSEL at Pico positions | — | pads | [S] |

## 3. Power
- VBUS → diode → VSYS → 3.3 V LDO (500 mA, SOT-23-5, 5.5 V max input) with enable (3V3_EN) [S/B].
- LDO dissipation at 5 V in, 3.3 V out: 1.7 V × load (≈0.2-0.5 W at 100-300 mA) [I].
- RP2040 internal 1.1 V core regulator [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Compatibility | Raspberry Pi Pico pinout and outline | [S] |
| REQ-2 | Connector | USB-C | [S] |
| REQ-3 | Regulator | linear 3.3 V, low noise | [S] |
| REQ-4 | Reset | reset button | [S] |
| REQ-5 | Test pads | USB and BOOTSEL pads at Pico positions | [S] |

## 5. What we care about (in priority order)
1. Pico compatibility: pin positions, outline and test pads fixed by the Pico [S].
2. Low supply noise for audio users: linear regulator, separate AGND/ADC_VREF filtering [S/B].
3. QSPI flash and 12 MHz crystal close to the RP2040 [I].
4. USB FS pair, 90 Ω [I].

## 6. Constraints
- Raspberry Pi Pico form factor (21 × 51 mm, standard hole positions) [S/I].
- Two-layer board [B].

## 7. Parts
- Required or named by the source: RP2040, linear regulator, USB-C [S].
- Used by the reference board (free to change): W25Q16JVUXIQ 16 Mbit QSPI flash (USON-8), SOT-23-5 3.3 V 500 mA LDO,
  12 MHz 3225 crystal, HRO TYPE-C-31-M-12, Alps SKRK buttons [B].

## 8. Open questions and assumptions
- Whether the edge pads are castellated like the Pico [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 21.0 × 51.0 mm, 58 footprints, 67 nets [B].
