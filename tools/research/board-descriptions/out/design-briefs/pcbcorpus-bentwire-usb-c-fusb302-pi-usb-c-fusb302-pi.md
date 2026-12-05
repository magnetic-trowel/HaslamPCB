# USB-C-FUSB302-PI: RP2040 development board with an FUSB302B USB-C Power Delivery controller

Corpus id: `pcbcorpus-bentwire-usb-c-fusb302-pi-usb-c-fusb302-pi` · Source: https://github.com/bentwire/USB-C-FUSB302-PI @ `7d95292262b4` (MIT) · Evidence: thin

## 1. Goal
A development board that pairs an RP2040 with an FUSB302B USB Type-C/PD controller, so firmware can negotiate PD
contracts (higher VBUS voltages) and experiment with Type-C [S/I]. A wide-input buck makes 3.3 V from whatever VBUS
is negotiated [B/I]. Pico-style pin rows expose GPIO, ADC and two I2C buses [B]. Success: stable operation across
5-20 V VBUS and working PD negotiation [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | VBUS (5-20 V via PD), CC to FUSB302B, USB 2.0 FS D+/D-, SBU | 12 Mbit/s, 90 Ω | USB-C 16-pin | [B/I] |
| Pin rows | bidirectional | GPIO, ADC0-3, I2C0/I2C1, VBUS, 3V3 | 3.3 V | 2 × 1×24 0.1" headers | [B] |
| SWD | in | debug | 3.3 V | 1×3 header | [B] |
| Buttons | in | BOOT, RUN | — | tactile | [B] |

## 3. Power
- VBUS up to 20 V → LMR36006 synchronous buck (60 V, 0.6 A, ~2.1 MHz class; confirm) → +3V3 [B/I].
- RP2040 internal core regulator [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2040 with W25Q128 flash, 12 MHz crystal | [S/B] |
| REQ-2 | PD controller | FUSB302B | [S] |

## 5. What we care about (in priority order)
1. Buck converter from up to 20 V: hot loop and switch node near the crystal and USB lines [I].
2. USB FS pair 90 Ω; CC lines to the FUSB302B [I].
3. QSPI flash next to the RP2040 [I].

## 6. Constraints
- Narrow stick form with two header rows [B/I].

## 7. Parts
- Required or named by the source: RP2040, FUSB302B [S].
- Used by the reference board (free to change): W25Q128JVP, LMR36006, GCT USB4105 [B].

## 8. Open questions and assumptions
- Whether VBUS is passed to the headers for powering loads [A]. Upstream text is one line.

## 9. Reference board (withhold for a description-only test)
4 copper layers, 66.75 × 22.0 mm, 64 footprints, 65 nets [B].
