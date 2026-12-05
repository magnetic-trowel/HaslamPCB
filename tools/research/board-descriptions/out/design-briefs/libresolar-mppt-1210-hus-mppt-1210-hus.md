# Libre Solar MPPT 1210 HUS: 12 V / 10 A MPPT solar charge controller with USB charging and load output

Corpus id: `libresolar-mppt-1210-hus-mppt-1210-hus` · Source: https://github.com/LibreSolar/mppt-1210-hus @ `a0c386ace7ce` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
Charge a 12 V battery from a solar panel with maximum-power-point tracking, power a switched DC load and charge USB
devices, for small off-grid solar systems [S]. It is an evaluation board for custom developments, not an end-user
product [B]. Success: up to 10 A charge current from panels up to 40 V, 10 A load output, protection against the
listed faults, low standby consumption [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Solar input SOLAR+/- | in | PV panel | up to 40 V open circuit (36-48-cell panels), up to ~10 A | screw terminal | [S/B] |
| Battery BAT+ | both | 12 V lead-acid/lithium battery | ~10-15 V, 10 A charge | screw terminal | [S/B] |
| Load LOAD+ | out | high-side switched DC load | battery voltage, 10 A | screw terminal | [S/B] |
| USB | out | device charging | 5 V, up to ~2-3 A total [A] | stacked double USB-A | [S/B] |
| 12 V aux | out | 12 V accessory | battery voltage | JST XH 2-pin | [B] |
| UEXT | both | I2C, UART, SPI, 3.3 V for display/Wi-Fi | 3.3 V | 2x5 box header | [S/B] |
| RJ25 6P6C | both | external communication / extension [A] | — | RJ25 | [B] |
| SWD | in | programming (ST Nucleo) | 3.3 V | 1x5 header | [B] |
| External temperature | in | battery temperature NTC | analog | — | [B] |
| Button, LEDs | in/out | user interface, 3 charlieplexed state LEDs | — | — | [B] |

## 3. Power
- MPPT stage: synchronous buck from solar (up to 40 V) to battery (12 V), 10 A, MOSFET half bridge driven by LM5109
  (HS_DRV/LS_DRV, PWM_HS/PWM_LS from the MCU), switching frequency set by firmware (~70 kHz class [A, confirm]) [S/B].
- Load: high-side MOSFET switch (LOAD_EN) with current measurement (I_LOAD) [S/B].
- Auxiliary: LMR33630 buck (3 A, ~400 kHz [I]) from battery to 5 V for USB, enabled per port; AP2210 LDO to 3.3 V for
  the MCU [B].
- Measurement: INA2181 dual current-sense amplifier for I_DCDC and I_LOAD; dividers for V_SOLAR, V_BAT [B].
- Protection: PV reverse polarity, PV short circuit, battery reverse polarity by fuse blow, over/undervoltage and
  overcurrent in firmware [S]; D1213A ESD arrays on USB and UEXT [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Battery voltage | 12 V | [S] |
| REQ-2 | Solar input | 40 V max | [S] |
| REQ-3 | Charge current | 10 A max | [S] |
| REQ-4 | Load current | 10 A max, high-side switching | [S] |
| REQ-5 | MCU | STM32L072 (low power) | [S] |
| REQ-6 | Expansion | UEXT (I2C, UART, SPI) | [S] |
| REQ-7 | USB charging | yes | [S] |
| REQ-8 | Protections | OV, UV, OC, PV short, PV reverse, battery reverse (fuse) | [S] |

## 5. What we care about (in priority order)
1. Power stage hot loop: input capacitors, high- and low-side MOSFETs at up to 40 V / 10 A; switching edges of tens of
   ns; SW_NODE copper small, inductor current path wide [I].
2. High-current paths: solar, battery and load terminals carry 10 A; on 2 layers this needs wide pours (I²R and
   temperature rise) [S/I].
3. Heat: MOSFETs, inductor and fuse dissipate a few watts; battery-temperature compensation uses an internal
   temperature sensor (TEMP_INT) that must not sit on a hot part [B/I].
4. Current-sense accuracy: shunts with Kelvin sense lines into INA2181 (low-mV signals), kept from the switch node [I].
5. Gate-drive loops LM5109 to MOSFETs short, bootstrap cap at the driver [I].
6. USB buck (LMR33630) hot loop and its own switch node [I].
7. MCU analog (VDDA, voltage dividers) away from power switching [I].

## 6. Constraints
- Screw terminals (Phoenix MKDS 5 mm) for solar, battery, load on a board edge [B/I].
- Two-layer board in the reference; cost-oriented [B/I].

## 7. Parts
- Required or named by the source: STM32L072 MCU [S].
- Used by the reference board (free to change): STM32L072CZT6, LM5109B half-bridge driver, LMR33630 buck, AP2210-3.3
  LDO, INA2181 current-sense amplifier, 2× D1213A ESD, Phoenix MKDS terminals, Würth stacked USB-A, RJ25 [B].

## 8. Open questions and assumptions
- Power-stage switching frequency, MOSFETs and inductor value [A].
- Function of the RJ25 port (likely external sensor or communication) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 90.0 × 85.0 mm, 135 footprints, 87 nets; 36 resistors, 42 capacitors, 3 inductors, 10 diodes,
9 transistors; silk "MPPT charge controller evaluation board for custom developments… Do not use in end-user
products", 07/2019 [B].
