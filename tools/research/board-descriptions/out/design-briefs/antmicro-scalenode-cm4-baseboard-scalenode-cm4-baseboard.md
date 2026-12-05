# Scalenode CM4 Baseboard: slim PoE-powered rack-node carrier for a Raspberry Pi Compute Module 4

Corpus id: `antmicro-scalenode-cm4-baseboard-scalenode-cm4-baseboard` · Source: https://github.com/antmicro/scalenode-cm4-baseboard @ `77f5bf281d13` (Apache-2.0) · Evidence: partial

## 1. Goal
A narrow carrier for a CM4-pinout module, built so many nodes can sit side by side in a 1U, 19-inch rack chassis for
distributed computing [S]. Each node is powered and networked through one Gigabit Ethernet cable with PoE, boots from
an NVMe SSD or microSD, and offers expansion connectors for USB peripherals and an HDMI adapter [S/I]. Success: the
node runs from PoE alone, the NVMe link trains, and the board fits the slim 1U outline [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CM4 module | bidirectional | all module I/O and 5 V input | 2x 100-pin 0.4 mm board-to-board | Hirose DF40 sockets | [S/B] |
| Gigabit Ethernet + PoE | bidirectional / power in | 1000BASE-T, 4 pairs; PoE PD | 100 Ω pairs; 37-57 V PoE | RJ45 jack with magnetics | [S/B] |
| M.2 key M | bidirectional | NVMe SSD, PCIe x1 (Gen2 on CM4) | 5 GT/s, 85-100 Ω diff [I] | M.2 M socket | [S/B] |
| Expansion (USB, HDMI, MIPI, GPIO) | bidirectional | USB 2.0, 2x HDMI, CSI/DSI lanes, GPIO, I2C | HDMI TMDS up to ~3.4 Gb/s per lane [I] | 2x30 hermaphroditic high-speed connector (Samtec LSHM) | [S/B] |
| USB console | bidirectional | USB-UART (FT234X) and CM4 USB boot, switched by USB mux | USB 2.0 | micro-USB | [B] |
| microSD | bidirectional | boot/storage for Lite modules | SD | microSD socket | [B] |
| Aux power | in | auxiliary input | — | JST XH 2-pin | [B] |
| Boot switch | in | nRPIBOOT selection | — | slide switch | [B] |

## 3. Power
- Primary source: PoE through the RJ45 (TPS2373-3 PD front end with TPS2378 hot-swap/PD support) feeding an isolated
  48 V-to-5 V DC/DC module (PDQE30-Q48-S5-D, 30 W class) [B]; a 48 V-to-5 V module (URB4805YMD-30WR3) is also fitted,
  possibly as an alternative [B/A].
- 5 V (VCC5V0/VO5V) powers the CM4; the CM4 provides 3.3 V and 1.8 V; a separate buck (AP62301) makes 3V3_SSD for the
  M.2 drive (NVMe draws up to ~2.5 A at 3.3 V peak) [B/I].
- Isolation: PoE input side is isolated from the logic ground (Earth, GNDD nets) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Compute module | Raspberry Pi CM4 pinout-compatible SoM | [S] |
| REQ-2 | Network and power | Gigabit Ethernet with integrated PoE | [S] |
| REQ-3 | Storage | on-board M.2 key M for NVMe | [S] |
| REQ-4 | Form factor | slim outline for a 1U chassis, 19-inch rack nodes | [S] |
| REQ-5 | Expansion | connector for USB peripherals; connector for HDMI adapters | [S] |

## 5. What we care about (in priority order)
1. PCIe x1 to the M.2 slot (TX, RX, 100 MHz REFCLK): 85-100 Ω differential, AC caps on TX, tight intra-pair skew [B/I].
2. HDMI, CSI and DSI lanes to the expansion connector: 100 Ω differential, matched within each port [B/I].
3. PoE front end and isolated converter: up to ~57 V on the primary, 1500 V isolation barrier class between PoE and
   logic sides (confirm from the module) [I].
4. Gigabit Ethernet MDI pairs to the jack: 100 Ω differential, pairs matched [B/I].
5. 3V3_SSD buck: switch node and hot loop away from PCIe and Ethernet pairs [I].
6. USB 2.0 pairs through the TS3USB30 muxes: 90 Ω [B/I].

## 6. Constraints
- Slim outline for 1U rack installation [S]; connectors at the board ends facing the chassis front/back [I].
- Board carries a high-speed signalling note and a recommended prepreg (Isola PR2116 class), i.e. controlled
  impedance [B].

## 7. Parts
- Required or named by the source: CM4-compatible module; M.2 key M socket; PoE circuitry [S].
- Used by the reference board (free to change): TPS2373-3 and TPS2378 PoE PD controllers, PDQE30-Q48-S5-D and
  URB4805YMD-30WR3 isolated DC/DC modules, AP62301 buck, FT234XD USB-UART, 2x TS3USB30E USB switches, Hirose DF40
  sockets, Samtec LSHM expansion connector, Amphenol M.2 socket [B].

## 8. Open questions and assumptions
- Power budget: CM4 up to ~7 W plus NVMe ~5-8 W; is the 30 W converter the only path [A]?
- Role of the second 48 V-to-5 V module [A].
- Exact 1U height limit for components [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 128.5 × 40.0 mm, 146 footprints, 278 nets; 53 resistors, 40 capacitors, 2 inductors, 6 diodes,
3 LEDs; title block rev 1.1.3 [B].
