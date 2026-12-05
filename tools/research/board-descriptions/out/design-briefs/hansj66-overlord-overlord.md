# Overlord: Raspberry Pi CM5 carrier for robot actuator control (CAN Cybergear motors, Dynamixel servos, IMU)

Corpus id: `hansj66-overlord-overlord` · Source: https://github.com/hansj66/overlord @ `18e2549cd0a8` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A carrier board for the Raspberry Pi Compute Module 5 aimed at legged or balancing robots: it drives Xiaomi Cybergear
motors over CAN and half-duplex Dynamixel servos (AX-12A, MX-12W), and carries a 9-axis IMU with on-chip sensor
fusion [S]. It runs from a battery between 5 and 36 V [S]. Apart from the IMU there is no sensing or GPIO access;
other boards connect over Ethernet [S]. Success: reliable CAN and Dynamixel communication, stable IMU data at 100 Hz,
and clean CM5 power across the input range [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Battery | in | main power +BATT | 5-36 V | power connector [A] | [S/B] |
| CAN | bidirectional | Cybergear motors | CAN 1 Mbit/s, 120 Ω diff [I] | JST SH 4-pin [B/A] | [S/B] |
| Dynamixel | bidirectional | half-duplex TTL servo bus and servo power (+BATT_DYNAMIXEL) | 5 V TTL, 1 Mbit/s [I]; servo current several A [I] | 3 × Molex 22-03-5035 3-pin | [S/B] |
| Ethernet | bidirectional | 1 GbE from CM5 | 1000BASE-T, 4 pairs 100 Ω | RJ45 with integrated magnetics (JXK0-0190NL) | [S/B] |
| USB | bidirectional | USB 2.0 (DP/DN) | 90 Ω diff | USB connector (1-1734775-1, micro-USB) [A] | [B] |
| Fan | out | CM5 cooling fan PWM and tacho | 5 V | header [A] | [B] |
| CM5 | — | compute module | — | 2 × 100-pin Hirose board-to-board (CM5 module footprint) | [S/B] |

## 3. Power
- Input 5-36 V battery [S]; LM64460 synchronous buck (automotive, 6 A class, 2.1 MHz class [I, confirm]) makes +5V for
  the CM5 (CM5 needs 5 V up to ~5 A) [B/I]. +3.3V from the CM5 [I].
- Dynamixel servos powered directly from battery (+BATT_DYNAMIXEL) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Compute | Raspberry Pi CM5 | [S] |
| REQ-2 | Input range | 5-36 V | [S] |
| REQ-3 | CAN | on-board controller + transceiver (MCP2515 + TJA1051) | [S/B] |
| REQ-4 | Dynamixel | half-duplex line driver for AX-12A / MX-12W | [S] |
| REQ-5 | IMU | 9-axis, 100 Hz fusion (BNO055) | [S/B] |
| REQ-6 | Ethernet | Auto MDI-X direct connection to another board | [S] |

## 5. What we care about (in priority order)
1. Buck converter: up to 36 V in to 5 V at several amps; input caps and switch node hot loop compact, inductor and
   output caps sized for the CM5 load steps; main EMI source [I].
2. CM5 high-speed signals: Ethernet MDI pairs (100 Ω), USB pair (90 Ω), from the module connectors to the jacks; board
   tags suggest PCIe/HDMI/MIPI lanes exist on the module connector even if unused [B/I].
3. Servo power: battery current to Dynamixel connectors (several A peaks) with wide copper and away from IMU [I].
4. IMU: BNO055 needs a quiet supply, a 32.768 kHz crystal, and stays away from heat and magnetic fields (servo
   current loops, inductor) [B/I].
5. CAN and Dynamixel lines: CAN pair 120 Ω diff with termination; Dynamixel direction-switched TTL via NC7WZ241 [B/I].

## 6. Constraints
- CM5 carrier: module connector positions and mounting holes fixed by the CM5 [I].

## 7. Parts
- Required or named by the source: Raspberry Pi CM5, CAN controller and transceiver, 9-axis IMU [S].
- Used by the reference board (free to change): CM5 module footprint, MCP2515, TJA1051, BNO055, TXB0106, NC7WZ241,
  LM64460, JXK0-0190NL RJ45, Molex 22-03-5035, 3× Molex 39531-5002 two-way connectors (likely battery and power
  terminals [A]) [B].

## 8. Open questions and assumptions
- Maximum servo and motor-bus current [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 98.1 × 57.28 mm, 58 footprints, 213 nets; silk "Time Expander CM5 Cybergear and Dynamixel Thingy
(with IMU)", 2025 [B].
