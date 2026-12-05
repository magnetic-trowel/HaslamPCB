# OrbitESC V3: small three-phase brushless motor controller (inferred)

Corpus id: `brandonbraun653-orbitesc-orbitesc` · Source: https://github.com/brandonbraun653/OrbitESC @ `97e78086f9ae` (MIT) · Evidence: thin

## 1. Goal
The source gives only the name [S]. From parts and nets this is an electronic speed controller for a three-phase
brushless (BLDC/PMSM) motor: an STM32F446 runs field-oriented or six-step control, a DRV8300 drives three half-bridges,
phase currents and voltages are measured, and it talks CAN and USB with logging to SD and NOR flash [I/B]. Success:
smooth, efficient motor control at the rated current without overheating [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| VDC / GND | in | DC bus | unknown, ~12-48 V class [A] | 2.5 mm solder pads | [B] |
| Phase A/B/C (TermA-C) | out | motor phases | bus voltage, tens of A [A] | 2.5 mm solder pads | [B] |
| CANH/CANL | bidirectional | CAN (TLE9250) | up to 1 Mbit/s (FD-capable transceiver) | solder pads | [B] |
| USB | bidirectional | USB 2.0 FS | 90 Ω | not identified [A] | [B] |
| microSD | bidirectional | SDIO logging | ~25-50 MHz | Hirose DM3D | [B] |
| SWD | in | debug | 3.3 V | 2x5 1.27 mm | [B] |
| LEDs, DFU/Reset buttons | — | status | — | 5 LEDs | [B] |

## 3. Power
- DC bus VDC in [B]; AP62200 buck makes 5 V, AP2120 LDO 3.3 V, separate +3.3VADC for the analog front end [B];
  AP2171 switch on USB VBUS [B].
- DRV8300 gate driver with bootstrap high-side supply [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Motor stage | three half-bridges, gate driver DRV8300 | [B] |
| REQ-2 | Sensing | three phase currents, three phase voltages, temperature | [B] |
| REQ-3 | Comms | CAN, USB, serial | [B] |

## 5. What we care about (in priority order)
1. Power stage: half-bridge commutation loops (DC-link caps to high- and low-side FETs) as small as possible;
   phase-node copper wide for current; bus current unknown [I/A].
2. Gate drive: GDH/GDL to SH/GND as tight pairs, short; bootstrap caps close [I].
3. Current sense: low-side shunts with Kelvin lines (ISENSE) into TLV9051 amplifiers, ISenseVRef mid-rail; keep away
   from switching phase nodes; mV-level accuracy [B/I].
4. Heat: FETs and shunts dissipate; copper area and thermal vias; VTEMP sensor near the FETs [B/I].
5. Buck converter from VDC: hot loop compact, away from ADC [I].
6. Spacing for bus voltage between phase nodes and logic [I].

## 6. Constraints
- Very compact (small drone/robot ESC class) [I]; mounting not stated [A].

## 7. Parts
- Required or named by the source: none stated.
- Used by the reference board (free to change): STM32F446RE, DRV8300DRGE, 4× TLV9051, TLE9250X, AP62200, AP2120,
  AP2171, AT25SF128A, 24 MHz oscillator, 7 transistors (power FETs) [B].

## 8. Open questions and assumptions
- Bus voltage, continuous/peak phase current, PWM frequency [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 45.21 × 29.72 mm, 161 footprints, 124 nets; 60 resistors, 45 capacitors, 3 inductors, 9 diodes;
silk "FAULT|ARM|HB|CAN|USB" [B].
