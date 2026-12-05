# ASP-DAC 2021 benchmark bm1: Arduino Mega 2560-style microcontroller board

Corpus id: `aspdac21-bm1-routed` · Source: https://github.com/aspdac-submission-pcb-layout/PCBBenchmarks @ `4fc65cdbcfc8` (CC-BY-SA-3.0) · Evidence: thin

## 1. Goal
A board from a KiCad layout benchmark set prepared for automated-layout research; the upstream text says nothing about
its function [S]. Its outline (Arduino Mega size), port nets (PA-PL, ADC0-15, RXD1-3/TXD1-3, AREF) and a second
USB-serial link (M8RXD/M8TXD, DTR) mark it as an Arduino Mega 2560-compatible board: an ATmega2560 with a USB-to-serial
bridge, USB-B and barrel-jack power [B/I]. Success: Arduino Mega pinout and shield compatibility, USB upload, auto
power-source selection [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | USB-serial for upload/console, 5 V power (USBVCC) | USB 2.0 full speed, 90 Ω diff | USB-B (PN61729) | [B/I] |
| DC jack | in | VIN | 7-12 V [I] | 2.1 mm barrel jack | [B] |
| Mega headers | bidirectional | digital ports, 16 analog inputs, 4 UARTs, I2C, power | 5 V logic | 1x8 and 2x8 headers | [B] |

## 3. Power
- VIN from barrel jack through a reverse-protection diode to a 5 V SOT-223 linear regulator; a 3.3 V SOT-223 regulator;
  comparator (CMP) and P-FET gate (GATE_CMD) switch USB 5 V off when VIN is present [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Arduino Mega pinout and outline | 101.6 × 53.3 mm class | [I] |

## 5. What we care about (in priority order)
1. Header and connector positions fixed by the Mega shield standard [I].
2. Linear regulator dissipation: (VIN - 5 V) × load current; up to ~1-2 W at 12 V in [I].
3. MCU crystal (HC-49, 16 MHz [I]) close to the MCU; USB pair to the bridge [I].

## 6. Constraints
- Arduino Mega form factor [I].

## 7. Parts
- Used by the reference board (free to change): SOT-223 regulators (2), SMC diodes (2), HC-49 crystal, PN61729 USB-B,
  DC-21MM jack; MCU and USB bridge footprints are not named in the packet [B].

## 8. Open questions and assumptions
- Function inferred from nets and outline [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 101.55 × 53.34 mm, 57 footprints, 99 nets [B].
