# Blue Robotics Ping Development Kit: single-channel sonar transmit/receive experimentation board

Corpus id: `bluerobotics-ping-dev-kit-pingdevkit` · Source: https://github.com/bluerobotics/ping-dev-kit @ `a95dde0e7829` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A one-channel sonar front end for experimenting with underwater acoustic ranging: it drives an ultrasonic
transducer with high-voltage pulses, receives and amplifies the echo, digitises it and streams data to a computer
[S/I]. It is an early-development part of a larger software/firmware/hardware stack [S]. Users are sonar developers on
a bench [I]. Success: clean, programmable transmit bursts and a low-noise receive chain whose data reach a host over
Ethernet [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power in | in | main supply | voltage [A] (likely 12-24 V) | 3.96 mm 2-pin wire-to-board | [B] |
| Transducer (XDCR) | bidirectional | piezo transducer: HV transmit pulses, µV-mV echo | transmit tens to ~100 V [A]; tens of kHz to ~1 MHz [A] | JST PA 2-pin | [B/I] |
| TX+/TX-, RX/RX- test points | out/in | transmit and receive monitoring | — | 1×2 headers | [B] |
| Ethernet | bidirectional | 10/100 data/control via RMII PHY | 100 Ω pairs | magnetics/connector [A] | [B/I] |
| SYNC | in/out | synchronisation between units | logic [A] | JST GH 2-pin | [B] |
| Debug | bidirectional | SWD | 3.3 V | 2×3 header | [B/I] |

## 3. Power
- Input via the 2-pin power connector; LM27313 boost converter generates the transmit high voltage [B/I].
- TPS62237 buck for the 3.3 V logic; two TPL810 low-noise LDOs for the analog receive chain [B/I].
- MD0100 high-voltage protection (T/R switch) guards the receiver while transmitting [B/I].
- EPC23104 GaN half-bridge power stages (2×) drive the transducer [B]; LT1794 line-driver amplifier offers a linear
  transmit path [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | one sonar channel | [S] |
| REQ-2 | Transmit | programmable burst into a piezo transducer (GaN H-bridge, optional linear driver) | [B/I] |
| REQ-3 | Receive | low-noise amplifier chain with programmable gain/threshold (DAC53401 ×3) | [B/I] |
| REQ-4 | Processing | STM32H563 MCU with HyperRAM buffer | [B] |
| REQ-5 | Host link | Ethernet (DP83825 RMII PHY) | [B] |

## 5. What we care about (in priority order)
1. Transmit/receive isolation: tens of volts of fast GaN switching share the transducer node with a receiver that
   must resolve µV echoes milliseconds later; T/R switch (MD0100) and separation of the HV drive loop from the
   receive front end [I].
2. Receive noise: OPA1612 low-noise op-amps and INA296 sensing; low-noise LDO rails; analog ground return separate
   from GaN and boost currents [B/I].
3. GaN half-bridge hot loop: EPC23104 edges of a few ns; tight input decoupling, gate drive loops [I].
4. Boost converter for transmit HV: switch node and output ripple near the analog chain [I].
5. Digital: STM32H563 (BGA-class, 250 MHz) with HyperBus RAM at ~100-200 MHz and RMII at 50 MHz [B/I].
6. Ethernet pairs at 100 Ω to the connector [I].

## 6. Constraints
- None stated; underwater use implies the electronics live in a dry housing [I].

## 7. Parts
- Used by the reference board (free to change): STM32H563AII3Q, S27KL0642 HyperRAM, DP83825I PHY, EPC23104 ×2, LT1794,
  MD0100, OPA1612, INA296A4, DAC53401 ×3, TPL810 ×2, TPS62237, LM27313, 25 MHz crystal [B].

## 8. Open questions and assumptions
- Transducer frequency, transmit voltage and power [A]. Input supply range [A].
- Whether the Ethernet magnetics/RJ45 are on this board or external [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 98.0 × 133.0 mm, 452 footprints, 367 nets; 127 resistors, 144 capacitors, 5 inductors, 7 transistors;
silk "BOARD CHARACTERISTICS" table [B].
