# Antmicro DC-SCM carrier for OSM-L SoMs: BMC reference card to the OCP DC-SCM 2.1 standard

Corpus id: `antmicro-dc-scm-osm-l-carrier-card-bmc-reference-carrier-board` · Source: https://github.com/antmicro/dc-scm-osm-l-carrier-card @ `9872a27b7ea9` (Apache-2.0) · Evidence: rich

## 1. Goal
A Datacenter-ready Secure Control Module (DC-SCM) card that plugs into a server host processor module (HPM) and
carries an OSM-L size System on Module (Lattice FPGA plus NXP i.MX943 application processor) acting as the
baseboard management controller [S]. It is a development platform for BMC firmware work on security, reliability,
commissioning and benchmarking, so beyond the standard interface it adds breakout headers, jumpers, debug USB and
expansion [S]. Success: mechanically and electrically compliant with DC-SCM 2.1 (edge connector and outline), the
SoM boots, and the host-side buses (PCIe, LTPI, eSPI, I2C/I3C, NC-SI, QSPI BIOS) reach the SoM [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC-SCM edge connector to HPM | bidirectional | 12 V aux power, PCIe/SGMII lanes, 100 MHz refclocks, LTPI LVDS, eSPI, QSPI, SPI, I2C/I3C (~19 buses), NC-SI RMII, JTAG, UART, USB 2.0, PECI, presence/standby signals | PCIe Gen-class serial (8 Gb/s class [A]); LTPI LVDS; 12 V | 2x84 card-edge per DC-SCM 2.1 | [S/B] |
| OSM-L landing pad | bidirectional | SoM power and all SoM I/O | SoM rails 1.8/3.3 V | solder-down LGA land pattern | [S/B] |
| Gigabit Ethernet | bidirectional | management LAN via RTL8211FDI PHY (RGMII to SoM) | 1000BASE-T, 4 MDI pairs 100 Ω | RJ45 with magnetics | [S/B] |
| Mini DisplayPort | out | display from SoM LVDS through IT6251 bridge | DP lanes 100 Ω | mini-DP receptacle | [S/B] |
| USB-C debug | bidirectional | FT4232H: SoM UARTs and JTAG | USB 2.0 HS, 90 Ω | USB-C | [S/B] |
| USB-C to SoM | bidirectional | SoM USB port (via hub USB2422 [B]) | USB 2.0 | USB-C | [S/B] |
| USB-C to HPM | bidirectional | host-side USB | USB 2.0 | USB-C | [S/B] |
| M.2 key-M | bidirectional | NVMe/expansion attached to the HPM PCIe | PCIe x4 | M.2 socket | [S/B] |
| BIOS memory slot | bidirectional | removable SPI/QSPI flash for the host | QSPI | socket/2x7 2 mm header [B] | [S/B] |
| TPM connector | bidirectional | optional TPM on SPI | SPI | header | [S] |
| Debug/config | in | buttons (5), DIP switch, Tag-Connect JTAG, JST-SH I2C | 1.8/3.3 V | — | [B] |

## 3. Power
- Source: 12 V auxiliary from the HPM through the edge connector (DC_SCM_12V_AUX) [B]; the card must support an
  always-on standby domain (STBY_EN/STBY_RDY handshake) [B/I].
- Rails: +5V/+5V_AON, +3V3/+3V3_AON, +1V8/+1V8_AON, +1V0 for the Ethernet PHY (AVDD/DVDD 1V0, 3V3) [B].
- Converters: AP62301 synchronous bucks (2×, ~3 A class, ~2.2 MHz class, confirm from datasheet) from 12 V [B/I];
  TPS22976 load switches for switched domains [B]; AP22615 current-limited USB power switches for USB-C VBUS [B].
- Protection: TPD4E05U06 ESD arrays (8×) on external ports; FUSB303B CC controllers on USB-C [B].
- Total load: SoM plus PHY plus peripherals, roughly 10-25 W [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Form factor and interface | OCP DC-SCM revision 2.1 outline and card-edge connector | [S] |
| REQ-2 | Module | OSM-L landing pad (SGET OSM standard) | [S] |
| REQ-3 | Ethernet | Realtek RTL8211FDI-CG 1 Gb PHY | [S] |
| REQ-4 | Display | ITE IT6251 LVDS to DisplayPort bridge | [S] |
| REQ-5 | Debug | USB-C with FTDI FT4232H to SoM | [S] |
| REQ-6 | USB | USB-C to SoM pads; USB-C to HPM | [S] |
| REQ-7 | Storage expansion | M.2 key-M slot connected to HPM | [S] |
| REQ-8 | BIOS | slot for removable BIOS memories wired to HPM | [S] |
| REQ-9 | TPM | optional on-board TPM connector | [S] |
| REQ-10 | Level translation between 1.8 V SoM I/O and 3.3 V host signals | NTS0104/NTB0104 translators | [B] |

## 5. What we care about (in priority order)
1. High-speed serial lanes: PCIe/SGMII TX/RX pairs (4 lanes + 1 + 1), 100 MHz HCSL refclocks, LTPI LVDS pairs and
   M.2 PCIe lanes pass between the card edge, SoM and M.2 — 85-100 Ω differential, AC coupling caps on TX, tight
   intra-pair skew, continuous reference planes, minimal via stubs (10-layer stack needed for breakout) [B/I].
2. Ethernet: RGMII (125 MHz DDR, 2 ns clock-data skew budget, confirm whether PHY adds delay) from SoM to PHY, and
   4 MDI pairs (100 Ω) from PHY to RJ45 magnetics, isolated from digital noise; 25 MHz PHY crystal [B/I].
3. OSM-L land pattern breakout: a large solder-down LGA with hundreds of pads needs fan-out on inner layers and
   continuous ground; SoM decoupling at its supply pads [I].
4. Switching regulators from 12 V: buck hot loops are the main noise source near high-speed lanes and clocks
   (27/27.12/25/12 MHz references and 32.768 kHz RTC) [B/I].
5. USB 2.0 pairs (90 Ω) from three USB-C ports through ESD to hub/FTDI/SoM/HPM; DP lanes from IT6251 (100 Ω) [B/I].
6. Many I2C/I3C, eSPI (up to 66 MHz), QSPI and SPI buses between edge connector, translators and SoM; eSPI/QSPI need
   length control and series termination [I].
7. Always-on vs switched domains (AON rails) must stay separated per standby sequencing [B/I].

## 6. Constraints
- Outline and card-edge connector per DC-SCM 2.1 (fixed width, edge-finger pinout, keep-outs) [S].
- Card-edge fingers need hard gold and bevel [I]; silk mentions an insulator attachment [B].
- Designed in KiCad 9 [S].

## 7. Parts
- Required or named by the source: OSM-L SoM (Lattice FPGA + NXP i.MX943), RTL8211FDI-CG, IT6251, FT4232H [S].
- Used by the reference board (free to change): USB2422 hub, FUSB303B, AP22615, AP62301, TPS22976, TS3A27518E
  mux, NTS0104/NTB0104, 74LVC06, 74AUP2G132, TPD4E05U06, Kycon USB-C, Amphenol M.2 key-M, Pulse mini-DP, Würth RJ45,
  Tag-Connect TC2050 [B].

## 8. Open questions and assumptions
- PCIe generation on the DC-SCM lanes (Gen3/Gen4) sets loss budget and via-stub limits [A].
- Total 12 V aux current budget from the HPM [A].
- Whether RGMII delays are added by PHY or SoM [A].

## 9. Reference board (withhold for a description-only test)
10 copper layers, 120.4 × 90.0 mm, 568 footprints, 1072 nets; 264 resistors, 168 capacitors, 3 inductors, 8 diodes,
13 LEDs, 6 transistors; silk "DC-SCM Carrier Board", "Rev. ${REVISION} 09/2025", "Insulator attachement" [B].
