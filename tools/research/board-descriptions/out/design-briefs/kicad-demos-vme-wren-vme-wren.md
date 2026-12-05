# VME WREN: CERN VME-bus White Rabbit timing node with Zynq UltraScale+, DDR4, SFP and front/patch-panel I/O

Corpus id: `kicad-demos-vme-wren-vme-wren` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
A CERN VME card (KiCad demo project "VME WREN") that, from its parts and nets, is a White Rabbit event/timing
receiver: it recovers sub-ns synchronised time over fibre (SFP), runs an SoC FPGA with DDR4, and drives many
buffered timing outputs to the front panel and a patch-panel connector, controlled over VME and PCIe [S/B/I].
Success: low-jitter recovered clocks and precisely timed output pulses, reliable VME and PCIe access [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SFP ×2 | bidirectional | White Rabbit fibre link (1.25 Gb/s Ethernet) | 100 Ω CML pairs, AC-coupled | SFP cages (one bottom-side) | [B/I] |
| VME bus | bidirectional | VME64x via SN74VMEH22501 transceivers | 5 V/3.3 V TTL-class bus | Harting 160-pin P1/P2 connectors | [B] |
| PCIe | bidirectional | 1 lane PER/PET + REFCLK | Gen2/3 [A], 85-100 Ω | backplane connector [A] | [B] |
| Front-panel I/O | in/out | FP_IO0-31 buffered timing I/O, LEDs | LVTTL via LVTH125 / 1T45 buffers | front connectors, Lemo/U.FL [A] | [B] |
| Patch panel | out | PP_OUT0-31 timing outputs | LVTTL / LVDS (DS90LV027) | high-density connector (Harting / Samtec) | [B] |
| RF / clock | in/out | 10 MHz reference, clock outputs | 50 Ω | 5× U.FL | [B] |
| Management | bidirectional | I2C, PSU SMBus, QSPI flash | 3.3 V | — | [B] |

## 3. Power
Multiple FPGA/DDR4 rails including VTT_DDR4 termination and a VCXO tuning helper (HELPER_VTUNE); a VME/PSU SMBus
supply interface [B]. Rails, currents and converters not in the packet [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor | VME card (6U class, 160 × 233 mm) | [B/I] |
| REQ-2 | Timing link | White Rabbit over SFP | [I] |
| REQ-3 | Memory | DDR4 (2× MT40A512M16, x32 on the PS side) | [B] |

## 5. What we care about (in priority order)
1. Clock and jitter: Si5340 jitter cleaners, LTC6957 clock buffers, 10/25/50 MHz references and VCXO tuning are
   the timing core; isolate from switching supplies and digital buses [B/I].
2. DDR4 x32 interface: byte lanes matched to DQS, fly-by address/command with VTT termination; ~40 Ω/80 Ω targets [B/I].
3. SFP and PCIe high-speed pairs: 100/85 Ω differential, AC-coupled, few vias [B/I].
4. Output buffering: many identical buffered channels with matched delay from FPGA to connectors [I].
5. VME backplane interface per VME64x rules [I].

## 6. Constraints
- VME card dimensions and connector positions per VME64x [B/I].
- Silk: "PROTOTYPE USE ONLY! NOT FOR INSTALLATIONS!" [B].

## 7. Parts
- Used by the reference board (free to change): 2× MT40A512M16 DDR4, 2× Si5340, 2× LTC6957, 6× SN74VMEH22501,
  38× SN74LVTH125, 32× SN74LVC1T45, 13× SN74LXCH8T245, 6× SN74LVCH16T245, 3× DS90LV027, 2× MAX3430, 16× 74LV595
  I/O expanders, 2× SFP cages, 5× U.FL, Harting and Samtec connectors [B].

## 8. Open questions and assumptions
- FPGA/SoC part and power tree are not listed in the packet (PS DDR4 naming implies a Zynq-class SoC) [A].
- Upstream text gives only the name; purpose inferred from parts and nets [A].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 160.13 × 233.47 mm, 1508 footprints, 1800 nets; 591 resistors, 549 capacitors, 18 inductors, 106
diodes, 35 transistors [B].
