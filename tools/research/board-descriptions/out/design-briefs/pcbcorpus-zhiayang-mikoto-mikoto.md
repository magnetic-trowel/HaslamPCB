# mikoto: nRF52840 Bluetooth controller in a Pro Micro footprint with Li-ion charging

Corpus id: `pcbcorpus-zhiayang-mikoto-mikoto` · Source: https://github.com/zhiayang/mikoto @ `86318f6c6949` (Apache-2.0) · Evidence: rich

## 1. Goal
A drop-in Pro Micro-footprint controller based on the nRF52840 for wireless (split) mechanical keyboards running ZMK,
in the spirit of the nice!nano and nRFMicro [S]. It runs from USB or a single Li-ion cell, charges the cell at a
software-selected current, reports battery state, and protects USB [S/B]. Success: good BLE range through its on-board
antenna, long battery life, both split halves chargeable from one USB cable via EXT_5V, and pin compatibility with Pro
Micro keyboards [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / power in | nRF52840 native USB, 5 V VBUS | USB 2.0 full speed; 500 mA fused | USB-C receptacle (USB 2.0) | [S/B] |
| Pro Micro pins | bidirectional | GPIO (P0.xx, P1.xx), switched peripheral 3.3 V (PPH_VCC), RESET, EXT_5V | 3.3 V logic | castellated/through-hole edge pins in Pro Micro positions | [S/B] |
| EXT_5V | in/out | power input normally; outputs VBUS minus a Schottky drop when USB is present | ~5 V, 500 mA fused | edge pin | [S] |
| Battery | power in/out | single Li-ion cell, 3.7 V nominal | charge off / ~100 / ~250 / ~350 mA | B+ / B- through-holes | [S] |
| BLE / 2.4 GHz | RF | Bluetooth LE | 2.4 GHz | chip antenna on board, GCPW feed | [S/B] |
| SWD | in | debug | 1.8-3.3 V | pads (SWC, SWD, SWO) | [B] |
| LEDs | out | charge / user (blue) | — | 2 LEDs | [B] |

## 3. Power
- Power path: BQ24075 linear charger with power-path output feeding the nRF52840's VDDH input (high-voltage mode, on-chip
  regulators make VDD) [S/B]. Charge current set by two GPIOs (P0.26, P1.15): both floating = off, otherwise ~100,
  ~250 or ~350 mA [S].
- VBUS and EXT_5V each have a 500 mA fuse; a Schottky diode lets VBUS feed EXT_5V [S].
- MAX17048 fuel gauge on I2C reads the cell [B].
- XC6220 3.3 V LDO with an enable (PPH_VCC_CTRL) for switchable peripheral power [B/I].
- ESD protection on USB lines [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | nRF52840 | [S] |
| REQ-2 | Footprint | Pro Micro | [S] |
| REQ-3 | Power path | 5 V USB and/or 3.7 V Li-ion on VDDH | [S] |
| REQ-4 | Charge current | software-selectable: off, ~100, ~250, ~350 mA | [S] |
| REQ-5 | Protection | USB ESD; 500 mA fuses on VBUS and EXT_5V | [S] |
| REQ-6 | EXT_5V | bidirectional: input, or VBUS output when USB is connected | [S] |
| REQ-7 | Antenna feed | grounded coplanar waveguide, matched to the fab's stackup (JLC 1.6 mm 4-layer 7628) | [S] |
| REQ-8 | Assembly | parts 0402 or larger; ENIG finish; 100 µm stencil | [S] |
| REQ-9 | Firmware | ZMK and Adafruit nRF52 bootloader supported | [S] |

## 5. What we care about (in priority order)
1. RF: 50 Ω grounded-coplanar feed from the nRF52840 matching network to the chip antenna, designed for the exact
   stackup; antenna at the board end with copper keep-out on all layers [S/I].
2. nRF52840 supply and crystals: DC/DC inductor loops for REG0/REG1, 32 MHz crystal close and symmetric, 32.768 kHz
   crystal; decoupling at the aQFN balls [B/I].
3. Power path currents: up to ~500 mA from USB and ~350 mA charge current; charger thermal dissipation (linear: (5 V -
   V_bat) × I ≈ 0.5-0.8 W) [S/I].
4. USB full-speed pair (90 Ω nominal) with ESD at the connector [S/I].
5. Fuel-gauge sense at the battery terminals [I].

## 6. Constraints
- Pro Micro outline and pin positions (about 18 × 33 mm) [S/I].
- Stackup-specific: changing board thickness, fab or stackup requires redesigning the antenna feed [S].
- No component silkscreen apart from nRF alignment marks [S].

## 7. Parts
- Required or named by the source: nRF52840; software-controlled charger [S].
- Used by the reference board (free to change): BQ24075 charger, MAX17048 fuel gauge, XC6220B331 LDO, ESDR0502N ESD,
  32 MHz and 32.768 kHz crystals, chip antenna, USB-C receptacle [B].

## 8. Open questions and assumptions
- Antenna part and matching component values [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 18.04 × 33.3 mm, 67 footprints, 93 nets; 9 resistors, 26 capacitors, 4 inductors, 1 diode, 2 LEDs;
silk note: 0.4983 mm trace with 0.125 mm gap for the JLC04161H-7628 stackup [B].
