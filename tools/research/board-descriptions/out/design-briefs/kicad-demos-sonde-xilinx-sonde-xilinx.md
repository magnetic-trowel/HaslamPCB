# Sonde Xilinx: parallel-port JTAG / configuration probe for Xilinx devices (KiCad demo)

Corpus id: `kicad-demos-sonde-xilinx-sonde-xilinx` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A Xilinx JTAG probe [S]: it connects a PC parallel port to a Xilinx FPGA/CPLD for JTAG programming or serial
configuration, buffering the signals with 74LS125 tri-state buffers powered from the target [B/I]. Success: reliable
programming over a short cable at target supply 3.3-5 V [B/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PC parallel port | both | data D0-D4, control, status (DONE, VCC sense/error) | TTL 5 V, slow (≤ ~1 MHz) [I] | DB25 male, edge mount | [B] |
| Target JTAG / config | both | TCK/CCLK, TMS/PROG, TDI/DIN, TDO/DONE, VCC, GND | 3.3-5 V (PWR_3,3-5V) | 1x6 0.1 in header | [B] |
| DB9 | both | alternative target connector [A] | same | DB9 male, edge mount | [B] |

## 3. Power
- Powered from the target's VCC (3.3-5 V) through diodes; no regulator [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | Xilinx JTAG probe | [S] |
| REQ-2 | Buffer | 2× 74LS125 | [B] |

## 5. What we care about (in priority order)
1. Clean TCK edges: series resistors and buffer decoupling to avoid double-clocking on the cable [I].
2. DB25 and DB9 at board edges (edge-mount connectors) [B].

## 6. Constraints
- Edge-mount D-sub connectors [B].

## 7. Parts
- Used by the reference board (free to change): 2× 74LS125, DB25 male, DB9 male, 1x6 header, 13 resistors,
  5 capacitors, 2 diodes [B].

## 8. Open questions and assumptions
- Role of the DB9 (second target cable or alternative pinout) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 80.4 × 43.18 mm, 25 footprints, 42 nets [B].
