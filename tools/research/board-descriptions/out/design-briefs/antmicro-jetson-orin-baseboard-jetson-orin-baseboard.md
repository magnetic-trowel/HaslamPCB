# Antmicro Jetson Orin Baseboard: carrier for Jetson Orin NX/Nano with cameras, display, M.2, PoE Ethernet and expansion

Corpus id: `antmicro-jetson-orin-baseboard-jetson-orin-baseboard` · Source: https://github.com/antmicro/jetson-orin-baseboard @ `34f0e7f5fbca` (Apache-2.0) · Evidence: partial

## 1. Goal
Carry an NVIDIA Jetson Orin NX or Orin Nano system-on-module and break out its usual I/O so the module can be used
as an edge-AI / vision computer [S]. The board adds an expansion connector so external processing modules can attach
over USB, PCIe or low-speed buses [S]. Users are embedded-vision developers integrating cameras, displays, storage and
wireless [I]. Success: the module boots from any of the power inputs, all high-speed links (PCIe, USB 3.x 10 Gbps,
DP/HDMI, MIPI CSI-2, Gigabit Ethernet) train at full rate, and the board fits the compact module-sized footprint [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SoM socket | both | Jetson Orin NX/Nano | 260-pin SO-DIMM style | SO-DIMM socket (TE 2309413) | [S/B] |
| DC input | in | board power | ~12-20 V class [A] | Molex Nano-Fit 1x2 | [S/B] |
| USB-C #1 | both | USB 10 Gbps, USB PD sink, DisplayPort alt mode | USB 3.2 Gen 2 + DP, PD | USB-C receptacle | [S] |
| USB-C #2 | both | USB 10 Gbps | USB 3.2 Gen 2 | USB-C receptacle | [S] |
| USB-C UART | both | debug console + PD power | USB 2.0 FS bridge | USB-C | [S] |
| Micro HDMI | out | display | HDMI TMDS, 5 V DDC/HPD/CEC | HDMI type D | [S/B] |
| 2× camera | in | MIPI CSI-2, configurable lane mapping, I2C, VSYNC, switched 3.3/5 V camera power | up to ~2.5 Gbit/s per lane [I] | 50-pin FFC | [S/B] |
| M.2 key M | both | NVMe SSD | PCIe Gen4 x4 [I] | M.2 socket, 2242/2280 standoffs | [S/B] |
| M.2 key E | both | Wi-Fi/BT card | PCIe x1, USB 2.0, UART, PCM, I2C | M.2 key E socket | [S/B] |
| Ethernet | both | 1000BASE-T with PoE powered device | 100 Ω pairs, 36-57 V PoE | RJ45 with magnetics | [S/B] |
| Expansion | both | PCIe x2 lanes, USB, SPI, I2S, UART, I2C, GPIO, 1V8/3V3/5V rails | PCIe Gen3/4 class [I] | Samtec ERF8 2x40 socket | [S/B] |
| Fan | out | PWM fan | 5 V PWM + tach | header | [B] |
| RTC battery | in | backup | ~3 V coin cell | PicoBlade 1x4 | [S/B] |
| Buttons, switches, LEDs | in/out | power/reset/recovery, boot mode, status | — | tactile switches, slide switch, 20 LEDs | [B] |

## 3. Power
- Inputs: DC jack, two USB PD sink ports and PoE (TPS2372 PD controller feeding an isolated 48 V to 12 V
  module ULS-12.5-D48N) [S/B]; input source ORing/protection by TPS259474 eFuses [B].
- Rails: +5V_SoM and +5V from synchronous buck converters (SiC431, ~10 A class, ~0.5-1 MHz [I]), +3V3, +1V8, camera
  3V3/5V per channel through current-limited load switches (AP22615, ISET pins), 3V3 for M.2 [B].
- Loads: Orin NX up to ~25 W from 5 V (5 A) [I]; NVMe SSD ~2-3 A at 3.3 V [I]; USB-C downstream 5 V at up to
  ~1.5-3 A [A].
- Protection: TPD4E05 ESD arrays on every external high-speed port [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | Jetson Orin NX or Orin Nano | [S] |
| REQ-2 | Power inputs | DC connector, two USB PD ports, PoE | [S] |
| REQ-3 | Cameras | MIPI CSI-2 on 50-pin connectors, configurable lane mapping | [S] |
| REQ-4 | Display | micro HDMI; DP via USB-C | [S] |
| REQ-5 | USB | 2× USB-C 10 Gbps (one with PD + DP), 1× USB-C UART with PD | [S] |
| REQ-6 | Storage / wireless | M.2 key M and M.2 key E | [S] |
| REQ-7 | Network | 1 Gb Ethernet with PoE | [S] |
| REQ-8 | Expansion | custom connector with USB, PCIe and low-speed buses | [S] |
| REQ-9 | RTC | battery backup | [S] |

## 5. What we care about (in priority order)
1. Multi-gigabit differential links: PCIe Gen4 to M.2 M (16 GT/s, 85 Ω), PCIe to M.2 E and expansion, USB 3.2 Gen 2
   10 Gbit/s through the HD3SS3220 mux and TUSB1046 DP/USB redriver/crosspoint (90 Ω), HDMI TMDS (100 Ω, up to
   ~3-6 Gbit/s), CSI-2 D-PHY (100 Ω) [B/I]. Intra-pair skew, length matching per interface, AC coupling caps (C_PCIE*_TX
   nets), continuous reference planes, minimal via stubs [I].
2. Power delivery to the SoM: 5 V at ~5 A+ from bucks; buck hot loops and switch nodes away from CSI and PCIe;
   input-switching eFuses carry full board current [I].
3. PoE isolation: the 48 V PoE side (36-57 V) and the isolated DC/DC primary need creepage from secondary per IEEE
   802.3 (1500 V isolation) [I].
4. Gigabit Ethernet: four 100 Ω pairs from the module's PHY to the RJ45 magnetics, PoE centre-tap pairs PAIR_12/36/78/910
   carry PoE current [B/I].
5. Heat: Orin module dissipates 10-25 W through its own heat sink; buck converters and PoE converter dissipate watts [I].
6. ESD at every external connector (TPD4E05 arrays) ahead of the high-speed lines [B/I].
7. Level translation for 5 V HDMI DDC/HPD/CEC and fan signals (NTS0102, 74LVC2G07) [B].

## 6. Constraints
- Module carrier sized close to the module; connectors on board edges for USB-C, HDMI, RJ45, DC, cameras [I].
- M.2 key M accepts 2242 and 2280 cards (standoffs fitted) [B].
- Many-layer stackup needed for the high-speed density [I].

## 7. Parts
- Required or named by the source: Jetson Orin NX / Orin Nano SoM [S].
- Used by the reference board (free to change): TPS2372-3 PoE PD, ULS-12.5-D48N isolated converter, 2× SiC431 bucks,
  2× TPS259474 eFuses, 2× NCP730 3.3 V LDOs, 7× AP22615 load switches, HD3SS3220 USB-C mux, TUSB1046 redriver,
  12× TPD4E05U06 ESD, 6× NTS0102, W25Q80 flash, 32.768 kHz oscillator, Samtec ERF8 2x40, WE FFC 50-pin, Tag-Connect [B].

## 8. Open questions and assumptions
- DC input voltage range and maximum USB PD contract (V and W) [A].
- Exact PCIe lane widths per slot (M.2 M x4 assumed) and the expansion connector pinout [A].
- How the PD controller(s) are implemented for the two PD ports is not visible from the part list [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 120.0 × 60.0 mm, 681 footprints, 799 nets; 291 resistors, 158 capacitors, 2 inductors, 43 diodes,
20 LEDs, 22 transistors; silk "Jetson Orin Baseboard Rev. … 3/2025" [B].
