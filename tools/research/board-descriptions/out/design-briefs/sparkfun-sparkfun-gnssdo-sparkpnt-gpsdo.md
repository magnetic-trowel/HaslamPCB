# SparkPNT SXT GNSSDO: GNSS-disciplined 10 MHz timing reference with Ethernet, PoE and ESP32 control

Corpus id: `sparkfun-sparkfun-gnssdo-sparkpnt-gpsdo` · Source: https://github.com/sparkfun/SparkFun_GNSSDO @ `ae355fce6102` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
A high-precision timing instrument: a multi-band GNSS timing receiver (Septentrio mosaic-T) disciplines a
digitally controlled 10 MHz oscillator, and the unit provides 10 MHz and PPS outputs to lab and network equipment [S].
An ESP32 runs the disciplining loop and an OLED display; the receiver is reachable over Ethernet (with PoE), USB-C
and UARTs [S]. Success: 10 MHz output locked to GNSS time with low phase noise, ns-level PPS, powered from USB-C, PoE
or 9-36 V DC [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| GNSS antenna | RF in | L1/L2/L5 bands, active antenna bias VANT | 1.1-1.6 GHz, 50 Ω; ~3-5 V bias [I] | SMA edge | [S/B] |
| 10 MHz out | out | disciplined reference | CMOS/sine, 50 Ω line [I] | SMA edge | [S/B] |
| 10 MHz in / REF_IN | in | external reference | 50 Ω | SMA edge | [B] |
| PPS / event timers | out/in | MPPS, MEventA/B | 1.8 V at the module, level-shifted to 3.3 V | SMA / screw terminals | [B] |
| Ethernet + PoE | bidirectional | 10/100 (KSZ8041 PHY, RMII) and PoE PD (Ag9905M) | 100 Ω MDI pairs; PoE 37-57 V in, isolated | MagJack RJ45 | [S/B] |
| USB-C ×2 | bidirectional | mosaic-T USB (Ethernet over USB), ESP32 via CH340 | USB 2.0, 90 Ω; 5 V power | USB-C | [S/B] |
| DC input | in | 9-36 V | screw cage | 10-way 3.5 mm screw cage (also UART/IO) | [S/B] |
| microSD | bidirectional | logging | 3.3 V | microSD | [B] |
| Qwiic I2C | bidirectional | sensors/display | 3.3 V | JST 1 mm 4-pin | [B] |
| Buttons, switches, LEDs | in/out | log button, slide switches, status LEDs | — | — | [B] |

## 3. Power
- Inputs: USB-C 5 V, PoE (Ag9905M isolated module to 5 V), 9-36 V DC via REC15E-2405SZ isolated DC-DC to 5 V;
  OR-ed to 5 V [S/B].
- 3.3 V by two AP7361C LDOs (1 A each), one for the receiver/oscillator side and one for ESP32 [B/I]; 1.8 V and 2.8 V
  rails for module I/O and oscillator [B].
- GND-ISO: isolated PoE/DC input return; insulation barrier between isolated and secondary sides [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | GNSS timing module | Septentrio mosaic-T | [S] |
| REQ-2 | Disciplined oscillator | 10 MHz DCTCXO (SiT5358) on SXT | [S/B] |
| REQ-3 | Controller | ESP32-WROVER (16 MB flash, 8 MB PSRAM) | [S] |
| REQ-4 | Network | Ethernet with PoE | [S] |
| REQ-5 | Power options | USB-C, PoE, 9-36 V DC | [S] |
| REQ-6 | Display | OLED (I2C) | [S] |

## 5. What we care about (in priority order)
1. 10 MHz reference purity: the oscillator output and its distribution to the mosaic-T, comparator (LMV7219) and
   SMA must stay clear of digital clocks, switching converters and Ethernet; 50 Ω controlled lines (board notes
   controlled impedance on JLC7628 stackup) [B/I].
2. GNSS RF input: 50 Ω line from SMA to the mosaic-T with antenna bias feed; ground via fencing; keep the ESP32
   2.4 GHz and its harmonics away [S/I].
3. Isolation: PoE and DC inputs are isolated (GND-ISO); creepage/clearance across the barrier per the modules'
   isolation ratings (typ. 1.5 kV), no copper crossing it [B/I].
4. Timing pulses: PPS and event inputs need clean edges and known delay; level shifters (74LVC2T45) add fixed delay [B/I].
5. Ethernet: 100 Ω MDI pairs PHY to MagJack, RMII 50 MHz clock (ETH_CLK) short [B/I].
6. USB 2.0 pairs at 90 Ω to the two USB-C ports [B/I].
7. Thermal stability of the oscillator: keep it away from LDOs and DC-DC heat sources (TCXO frequency follows
   temperature) [I].

## 6. Constraints
- Enclosed product; SMA connectors on an edge and other connectors on panel edges [B/I].
- Controlled impedance stackup (JLC7628), ENIG finish, no-clean process (stated on silk) [B].

## 7. Parts
- Required or named by the source: Septentrio mosaic-T, ESP32-WROVER, disciplined 10 MHz DCTCXO [S].
- Used by the reference board (free to change): SiT5358 DCTCXO, KSZ8041NL PHY, Ag9905M PoE module, REC15E-2405SZ
  DC-DC, 2× AP7361C, CH340C, PCA9306, 7× 74LVC2T45, LMV7219 comparator, MagJack, 4 edge SMAs, 2 USB-C, screw cage [B].

## 8. Open questions and assumptions
- Phase-noise and holdover targets [A]. The board is marked partially routed in the corpus [B].
- SXT-D (OCXO) variant may use a different board; this file is the GPSDO/SXT [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 151.9 × 101.6 mm, 438 footprints, 247 nets; 58 resistors, 75 capacitors, 4 inductors, 16 diodes;
silk "Controlled Impedance: JLC7628 / Finish: ENIG / No Clean Process" [B].
