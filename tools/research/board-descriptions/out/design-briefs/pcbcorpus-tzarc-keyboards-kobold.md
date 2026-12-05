# Kobold R1: 4x4 Choc macropad with STM32G431, RGB and power monitoring

Corpus id: `pcbcorpus-tzarc-keyboards-kobold` · Source: https://github.com/tzarc/keyboards @ `21dd586153f7` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A 16-key ortholinear macropad running QMK, a modern drop-in replacement for the bm16s (same form factor, non-standard
Choc spacing) [S]. It has north-facing per-key RGB, SPI NOR flash, USB voltage and current measurement, and a direct-pin
key matrix [S]. Success: USB-C connection, all keys and LEDs work, the RGB supply can be switched and fault-monitored,
bootloader entry by holding the top four keys [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / in | host link and 5 V | USB 2.0 FS, 90 Ω diff; ≤ 500 mA-1.5 A [I] | HRO Type-C receptacle | [S/B] |
| 16 keys | in | direct pins kA-kP | 3.3 V | Choc v1 hot-swap sockets | [S/B] |
| RGB LEDs | out | 16 north-facing addressable LEDs, 5 V data via level shifter | 5 V | per key | [S/B] |
| Debug | in | SWD + SWO | — | Tag-Connect TC2030 | [B] |
| Buttons | in | DFU, BOOT0, nRST | — | small SMD switches | [B] |

## 3. Power
- VBUS from USB-C (VBUS_IN, with protection H5VU25U) [B]; XC6206 3.3 V LDO for the MCU and flash [B].
- RGB power switched by an AP2552 current-limited load switch (~RGB_EN, ~RGB_FAULT) [B].
- INA180 current-sense amplifier and a voltage divider into the MCU ADCs measure USB voltage and current [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | bm16s-compatible, 4x4, non-standard Choc spacing | [S] |
| REQ-2 | MCU | STM32G431 | [S] |
| REQ-3 | RGB | north-facing per-key | [S] |
| REQ-4 | Flash | SPI NOR | [S] |
| REQ-5 | Monitoring | voltage and current measurement | [S] |
| REQ-6 | Matrix | direct pin per key | [S] |

## 5. What we care about (in priority order)
1. Key and LED positions: fixed by the bm16s plate/case pitch; LEDs on the north side of each switch [S/I].
2. Current-measurement accuracy: shunt Kelvin sense into INA180 (gain 200 for A4) away from the RGB supply switching edges [B/I].
3. RGB supply: switched 5 V to 16 LEDs (up to ~1 A at full white) with load-switch current limit; LED data
   level-shifted to 5 V [B/I].
4. USB D+/D- 90 Ω with ESD/TVS at the connector [B/I].

## 6. Constraints
- Must fit bm16s cases and plates [S].

## 7. Parts
- Required or named by the source: STM32G431, SPI NOR flash [S].
- Used by the reference board (free to change): STM32G431CBU6, W25Q128JV, XC6206, AP2552, INA180A4, H5VU25U, 7 × 74LVC1G14,
  3 × 74AHC1G08, HRO USB-C [B].

## 8. Open questions and assumptions
- Shunt value and measured current range [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 76.0 × 75.11 mm, 104 footprints, 84 nets; 13 resistors, 27 capacitors, 16 LEDs [B].
