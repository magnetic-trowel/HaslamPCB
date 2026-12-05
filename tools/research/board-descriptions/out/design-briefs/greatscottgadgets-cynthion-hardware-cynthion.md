# Cynthion: FPGA-based USB analysis and development instrument

Corpus id: `greatscottgadgets-cynthion-hardware-cynthion` · Source: https://github.com/greatscottgadgets/cynthion-hardware @ `13aa71c2fb0b` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
An open hardware tool for building, testing and monitoring USB devices: it sits between a host and a target device
(passive High-Speed USB analyser) or acts as a programmable USB device or host, using the LUNA gateware library on an
FPGA [S/I]. Users are USB developers and security researchers on a bench. Success: transparent pass-through and
capture of USB 2.0 up to High Speed (480 Mbit/s) on the target port, plus control over VBUS and Type-C signalling [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CONTROL port | bidirectional | host connection to the instrument (MCU and FPGA PHY) | USB 2.0 HS, 90 Ω diff | USB-C | [B/I] |
| AUX port | bidirectional | second USB port for FPGA designs | USB 2.0 HS | USB-C | [B] |
| TARGET ports | bidirectional | device under test (pass-through) | USB 2.0 HS; VBUS pass-through / switched | USB-C and USB-A | [B/I] |
| PMOD A / B | bidirectional | FPGA expansion | 3.3 V | 2 × 2x6 sockets | [B] |
| Mezzanine | bidirectional | FPGA expansion board | 3.3 V I/O | Amphenol mezzanine connector | [B] |
| Spring contacts | — | case / add-on contacts | — | 6 landing pads on back | [B] |
| Debug | in | MCU SWD, Tag-Connect | — | SWD connectors | [B] |
| Buttons, LEDs | in/out | reset, program, user; status | — | 3 angled tactile switches, 11 LEDs | [B] |

## 3. Power
- Source: VBUS from the USB-C ports (5 V) [B/I], selected through power switches (VBUS_IN_EN for CONTROL/AUX) [B].
- Rails: +5V, +3V3, +2V5, +1V8 (VDD18), +1V1 (ECP5 core) from regulators named 3V3REG/2V5REG/1V8REG/1V15REG [B].
- VBUS to the target is switched and can be clamped and discharged; DPO2036 load switches, PAC1954 power monitor
  measures VBUS current/voltage on ports [B/I].
- Protection: VBUS overvoltage clamp (VBUS_CLAMPED), ESD diodes on data lines [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | USB test, monitoring and development instrument for LUNA gateware | [S] |
| REQ-2 | USB speed | High Speed 480 Mbit/s on all ports via ULPI PHYs | [I] |
| REQ-3 | Type-C | CC/SBU control (FUSB302) on target and aux ports | [B] |
| REQ-4 | Front-side component height | ≤ 2.5 mm (LEDs ≤ 0.6 mm), ≥ 1.5 mm from board edge, ≥ 3 mm from mounting-hole centres | [B] |
| REQ-5 | Mezzanine clearance | 7.0 mm above PCB in mezzanine area | [B] |
| REQ-6 | Mounting | 4 × M2 holes (ø2.2 mm) | [B] |

## 5. What we care about (in priority order)
1. USB 2.0 HS differential pairs (CONTROL, AUX, TARGET, monitor tap): 90 Ω differential, matched, with as few stubs as
   possible since the target pair is shared between pass-through and the PHY tap [B/I].
2. ULPI buses: three USB3343 PHYs each with an 8-bit data bus, DIR/NXT/STP and a 60 MHz clock to the ECP5; 60 MHz
   source-synchronous, length grouping per PHY [B/I].
3. HyperRAM: 8-bit DDR bus with differential clock and RWDS, ~100-166 MHz, length matched [B/I].
4. FPGA power: ECP5 1.1 V core and 2.5/3.3 V I/O rails with decoupling at the BGA [I].
5. VBUS power paths: up to 3 A class at 5 V through switches and current monitor; sense lines Kelvin [I].
6. Mechanics: low front-side heights and enclosure-defined connector and button positions [B].

## 6. Constraints
- Fits an enclosure: component heights, edge clearances and M2 mounting holes as in REQ-4..6 [B].
- Connectors and angled buttons on board edges for case access [B/I].

## 7. Parts
- Required or named by the source: none beyond "FPGA running LUNA" [S].
- Used by the reference board (free to change): Lattice ECP5 (BGA256), 3 × USB3343 ULPI PHY, 2 × FUSB302B,
  ATSAMD11 control MCU, PAC1954 power monitor, DPO2036 switches, HyperRAM, W25Q32 flash, 60 MHz oscillator,
  HRO Type-C receptacles, Kycon USB-A [B].

## 8. Open questions and assumptions
- Maximum VBUS pass-through current [A].
- HyperRAM size and clock rate [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 56.0 × 56.0 mm, 348 footprints, 375 nets; 133 resistors, 77 capacitors, 19 diodes, 11 LEDs,
16 transistors; silk "powered by LUNA" and mechanical notes (heights, keep-outs) [B].
