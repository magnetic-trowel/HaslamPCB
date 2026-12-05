# Olimex iMX8MP-SOM-EVB: evaluation carrier for an i.MX 8M Plus system-on-module

Corpus id: `olimex-imx8mp-som-evb-imx8mplus-som-evb-rev-b` · Source: https://github.com/OLIMEX/iMX8MP-SOM-EVB @ `54724b6c9ba7` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A development and evaluation carrier for Olimex's NXP i.MX 8M Plus SOM [S]. It breaks out two Gigabit Ethernet ports,
PCIe, two CAN FD buses, HDMI, USB 3, SD card, audio and a flash-module connector so software and hardware developers
can bring up and evaluate the SOM [S]. Success: every listed interface works at its rated speed, boot modes are
selectable, and the board runs from a single 5 V input [S/B].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| +5 V input | in | board power ("+5V only" on silk) | 5 V, ~2-4 A [A] | DC jack [A] | [B] |
| SOM connectors | bidirectional | all SOM signals | high-density | board-to-board connectors [A] | [S/I] |
| Ethernet ×2 | bidirectional | 1000BASE-T via KSZ9031 PHYs (RGMII from SOC) | 100 Ω MDI pairs | 2× RJ45 gigabit magjacks (TM211Q01FM22) | [S/B] |
| PCIe | bidirectional | PCIe x1 + 100 MHz REFCLK | Gen3, 85 Ω | M.2 M-key slot | [S/B] |
| CAN FD ×2 | bidirectional | CAN1, CAN2 via MCP2562 | up to 5-8 Mbit/s FD, 120 Ω | 2× 3-pin 3.5 mm terminal blocks [I] | [S/B] |
| HDMI | out | TMDS + DDC, CEC, HPD, eARC | 100 Ω pairs, 5 V DDC/HPD | HDMI type A [A] | [S/B] |
| USB 3 ×2 | bidirectional | SuperSpeed + USB 2.0 | 5 Gbit/s, 90 Ω | USB 3.0 Type-A | [S/B] |
| SD card | bidirectional | SDIO | up to 200 MHz SDR104 [I] | microSD [A] | [S] |
| Audio | in/out | ES8388 codec (line/headphone/mic) | analog audio | 3.5 mm jacks [A] | [S/B] |
| Flash module | bidirectional | NAND / eMMC / QSPI boot module | — | connector | [S/B] |
| Camera/LVDS, UEXT-like headers, JTAG, boot switches | — | expansion and debug | 3.3 V | headers incl. a 40-pin and a 26-pin 2.54 mm header | [B] |

## 3. Power
- Single +5 V input [B]; SOM generates its own core rails (PMIC on SOM) [I].
- Carrier makes +3.3 V, analog +3.3VA, +3.3VPCIe and the 1.25 V references for PHYs with buck converters (10 inductors)
  [B/I]. USB VBUS switched by 2× SY6280 current-limited switches [B].
- ESD: RCLAMP0524P and ESD5304D arrays on USB/HDMI/Ethernet [B]. Level shifters SN74LVC2T45 for 1.8/3.3 V I/O [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SOM | Olimex iMX8MP-SOM (NXP i.MX 8M Plus) | [S] |
| REQ-2 | Ethernet | 2× Gigabit | [S] |
| REQ-3 | CAN | 2× CAN FD | [S] |
| REQ-4 | Other interfaces | PCIe, HDMI, USB3, SD, audio, flash module | [S] |
| REQ-5 | Input | +5 V only | [B] |

## 5. What we care about (in priority order)
1. High-speed differential pairs: USB 3 (90 Ω), PCIe and REFCLK (85 Ω), HDMI TMDS (100 Ω), Ethernet MDI (100 Ω);
   intra-pair matched, unbroken reference plane, AC caps on TX per spec [I].
2. RGMII to two KSZ9031 PHYs: 125 MHz DDR, TX and RX groups matched to their clocks; PHY analog rails filtered [B/I].
3. Buck converters: switch nodes and hot loops away from the audio codec and PHY references [I].
4. Audio: ES8388 analog inputs/outputs with quiet analog ground and +3.3VA supply [B/I].
5. SD/eMMC and QSPI buses: length-matched to their clocks at up to 200 MHz [I].
6. ESD protection at every external connector [B].

## 6. Constraints
- SOM connector footprint and position fixed by the SOM [S/I]. Board size and mounting not stated [A].

## 7. Parts
- Required or named by the source: i.MX 8M Plus SOM [S].
- Used by the reference board (free to change): 2× KSZ9031RNX, 2× MCP2562, ES8388 codec, DSC557 PCIe clock generator,
  2× SY6280, SN74LVC2T45, RCLAMP0524P, ESD5304D, 2× 25 MHz crystals, USB3 Type-A, M.2 M-key socket, 2× TM211Q01FM22 RJ45 magjacks, 14× BSS138 level-shift MOSFETs,
  ESDS314 ESD, 2× 3.5 mm 3-pin terminal blocks [B].

## 8. Open questions and assumptions
- Input current budget and the converter list [A].
- Whether CAN FD needs isolation (none apparent) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 154.6 × 101.8 mm, 337 footprints, 429 nets; 118 resistors, 96 capacitors, 10 inductors, 9 diodes;
silk lists boot modes (ecSPI, NAND, USDHC3) and "+5V_Only!!!" [B].
