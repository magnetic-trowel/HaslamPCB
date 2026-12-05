# CM5 MINIMA Rev2: palm-sized carrier board for the Raspberry Pi Compute Module 5

Corpus id: `cabrilloroboticsclub-lazersharkcm5carrier-cm5-minima-2` · Source: https://github.com/CabrilloRoboticsClub/LazerSharkCM5Carrier @ `25d412bfd4ae` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A compact carrier that turns a Raspberry Pi CM5 into a small embedded computer for robotics, IoT, home automation and
media use [S]. Users are hobbyists, students and engineers (made by a college robotics club) [S/I]. It must bring out
power via USB-C PD, USB, Gigabit Ethernet, HDMI, an M.2 2230 SSD, a camera/display port, sensor and SPI/I2C
connectors and a fan header, in 5.4 × 5.7 cm [S]. Success: the CM5 boots from the SSD, all interfaces work at speed,
and it stays cool and powered from one USB-C supply [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CM5 module | bidirectional | SoM | 2× 100-pin board-to-board: GPIO connector and high-speed (HSS) connector | Hirose DF40 pair (module footprint) | [S/B] |
| USB-C PD (power) | in | power negotiation, 5 V (CM5 needs ~5 V 5 A) | CC1/CC2 | USB-C | [S/B] |
| USB-C data / USB 2.0 | bidirectional | peripherals; USB3 pairs on CM5 also routed | USB 2.0 HS 90 Ω; USB 3 5 Gb/s 90 Ω [B] | USB-C receptacles (×2) | [S/B] |
| Gigabit Ethernet | bidirectional | from CM5 PHY | 4 × 100 Ω MDI pairs | low-profile cutout magjack | [S/B] |
| HDMI | out | video | TMDS 100 Ω, up to 4K (~6 Gb/s/lane class on CM5 HDMI 2.0) [I] | HDMI type A (cutout) | [S/B] |
| M.2 M-key | bidirectional | PCIe Gen2/3 ×1 SSD, 2230 | 85 Ω diff, AC-coupled TX, 100 MHz ref clock | M.2 M-key socket | [S/B] |
| CSI/DSI | in/out | camera or display, 4-lane MIPI D-PHY (DPHY0 or DPHY1) | ~1.5 Gb/s/lane, 100 Ω | 22-pin 0.5 mm FPC | [S/B] |
| I2C | bidirectional | sensors, 3.3 V only | 100-400 kHz | JST SH 4-pin | [S/B] |
| SPI | bidirectional | peripherals + GPIO | 3.3 V | JST SUR 10-pin | [S/B] |
| Fan | out | PWM + tach | 5 V | header | [S/B] |
| Buttons, LEDs | in/out | power button, boot button; power/activity LEDs | — | SMD | [S/B] |

## 3. Power
- USB-C PD input; 5 V rail feeds the CM5 directly [S/B].
- AP3441 synchronous buck (~2 A, ~1.5 MHz class) generates 3.3 V for the M.2 SSD (M2_3V3) [B/I].
- AP22653 and STMPS2151 current-limited switches for USB VBUS and HDMI +5 V [B].
- CM5 provides +3V3_PI and +1V8 to carrier peripherals [B].
- ESD: 2× TPD4EUSB30 on USB lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | Raspberry Pi CM5 | [S] |
| REQ-2 | Size | 5.4 × 5.7 cm | [S] |
| REQ-3 | Power | USB-C PD | [S] |
| REQ-4 | Interfaces | USB 2.0, GbE magjack, HDMI, M.2 M-key 2230, CSI/DSI, I2C (3.3 V), SPI, fan | [S] |
| REQ-5 | Sensor | Sensirion SHTC3 temperature/humidity | [S] |
| REQ-6 | Stackup | 6 layers: SIG/PWR, GND, SIG-PWR, PWR, GND, SIG/PWR | [S] |
| REQ-7 | Status LEDs | power and activity | [S] |

## 5. What we care about (in priority order)
1. High-speed differential pairs from the CM5 connectors: PCIe (85 Ω, ref clock, AC caps on TX), USB 3 (90 Ω), HDMI
   TMDS (100 Ω), MIPI D-PHY (100 Ω), Ethernet MDI (100 Ω); intra-pair matching and reference to the GND layers of the
   stated stackup [S/I].
2. Power delivery: 5 V at up to ~5 A into the CM5 with low drop from the USB-C connector [I].
3. Buck converter for the SSD 3.3 V: switch node noise next to the PCIe and MIPI lanes [I].
4. Thermal: CM5 and SSD dissipate several watts in a small area; fan header optional; SHTC3 reads ambient, so it must
   not be heated by the SoM or regulator [S/I].
5. ESD at external connectors [B].

## 6. Constraints
- Board size 5.4 × 5.7 cm [S]; Ethernet magjack and HDMI are low-profile cutout parts at the board edge [S].
- 6-layer stackup as stated [S].
- CM5 footprint and mounting holes fixed by the module [I].

## 7. Parts
- Required or named by the source: Raspberry Pi CM5, SHTC3, cutout magjack, M.2 M-key socket [S].
- Used by the reference board (free to change): CM5 GPIO and high-speed board-to-board connectors, AP3441 buck, AP22653, STMPS2151, 2× TPD4EUSB30, SN74LVC1G14,
  32.768 kHz oscillator, 2× USB-C (TYPEC-305), GT-HD001B HDMI, Hirose FH12-22 FPC, JST SH/SUR connectors [B].

## 8. Open questions and assumptions
- PD contract voltage: is 5 V 5 A required or does the board accept higher PD voltages with a buck [A]?
- SSD power budget (~2-3 W for 2230 NVMe) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 54.55 × 57.14 mm, 102 footprints, 210 nets; 20 resistors, 19 capacitors, 1 inductor, 6 diodes,
3 LEDs, 1 transistor [B].
