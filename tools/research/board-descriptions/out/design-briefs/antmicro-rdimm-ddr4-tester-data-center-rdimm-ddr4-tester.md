# Data Center RDIMM DDR4 Tester: Kintex-7 FPGA platform that drives one DDR4 RDIMM for Rowhammer research

Corpus id: `antmicro-rdimm-ddr4-tester-data-center-rdimm-ddr4-tester` · Source: https://github.com/antmicro/rdimm-ddr4-tester @ `e7c85ebc9eb3` (Apache-2.0) · Evidence: partial

## 1. Goal
An experimental test platform on which a Kintex-7 FPGA talks directly to a data-centre DDR4 registered DIMM, so
security researchers can run (and study mitigations for) Rowhammer attacks with an open memory controller [S]. It sits
on a lab bench, is controlled from a PC over Ethernet and a USB debug link, and lets modules be swapped without
powering the board down (hot-swap DIMM socket) [S]. Success: the FPGA runs the DDR4 interface reliably at its target
rate on a full 72-bit RDIMM, the module can be inserted and removed safely, and the host can load bitstreams and read
results [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DDR4 RDIMM socket | bidirectional | 64 data + 8 ECC bits (DQ, CB), DQS, CA bus, CK0/CK1 diff clocks | DDR4, SSTL/POD 1.2 V, up to ~1600-2400 MT/s class (FPGA-limited) [I] | 288-pin DDR4 DIMM socket, hot-swap | [S/B] |
| Ethernet | bidirectional | host link | 10/100/1000BASE-T, 100 Ω MDI pairs | RJ45 with magnetics | [S/B] |
| PoE | in | PoE++ (802.3bt) power over the Ethernet pairs | ~37-57 V on the data/spare pairs | same RJ45 | [S/B] |
| DC input | in | external supply | 7-12 V DC | barrel jack | [S/B] |
| USB-C debug | bidirectional | FT4232H: JTAG + UART consoles | USB 2.0 high speed, 90 Ω | USB-C receptacle | [S/B] |
| JTAG | bidirectional | FPGA programming / debug | 3.3 V | 2x7 2 mm header | [S/B] |
| HDMI | out | video out from FPGA (TMDS) | 3 data + clock pairs, 100 Ω, up to ~1.65 Gb/s per lane class [I] | HDMI-A receptacle | [S/B] |
| microSD | bidirectional | storage | SD 3.3 V | microSD slot | [S] |
| FMC HPC (optional) | bidirectional | expansion: GTX transceivers, LVDS | multi-Gb/s serial lanes, 100 Ω | FMC HPC connector | [S/B] |
| User I/O | in/out | 5 LEDs, buttons, config-mode DIP switch | — | on board | [S/B] |

## 3. Power
- Sources: 7-12 V DC barrel jack, or PoE++ via a powered-device front end (classification nets CLSA/CLSB, MPS, PoE
  active indication) and a CUI PDQE30-Q48 isolated 30 W DC-DC module (18-75 V in) feeding the same 12 V class
  input rail (12P0V) [S/B].
- Bucks: TPS54561-Q1 (up to 60 V in, 5 A, adjustable f_sw) on the input side, four AP62301 synchronous bucks
  (~3 A each) generating 1V0_SYS (FPGA VCCINT), 1V8_SYS (VCCAUX), 3V3_SYS and 5V0_SYS [B/I]. Confirm f_sw from
  datasheets (AP62301 class ~0.5-2 MHz) [I].
- DDR4 memory rails: TPS65295 provides VPP (2.5 V), VDDQ (1.2 V, several amps for a full RDIMM) and VTT (0.6 V
  sink/source tracking LDO) plus VTTREF [B/I].
- Sequencing: LM3881 sequencer with enables for VCCINT, VCCAUX, VCCIO, power-good chain [B].
- Monitoring: two PAC1954 4-channel power monitors on shunts for 1V0, 1V8, 3V3, 5V0, 1V2 (VDDQ), VPP and VTT
  (Kelvin sense pairs *_SEN_+/-) [S/B].
- Protection: hot-swap of the DIMM power (status LED), HDMI ESD (TPD8S009) [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx Kintex-7 XC7K160T-FFG676 | [S] |
| REQ-2 | Memory under test | one DDR4 RDIMM, hot-swappable, 72-bit with ECC | [S/B] |
| REQ-3 | Ethernet | 1 GbE (KSZ9031 PHY), RJ45 | [S] |
| REQ-4 | Power input | 7-12 V DC, or PoE++ | [S] |
| REQ-5 | Debug | USB-C with FT4232H, plus JTAG header | [S] |
| REQ-6 | Storage | 16 MB QSPI flash S25FL128S, S27KL0641 HyperRAM, microSD | [S] |
| REQ-7 | Video | HDMI output | [S] |
| REQ-8 | Power monitoring | per-rail current/voltage measurement | [S] |
| REQ-9 | Expansion | optional FMC HPC connector | [S] |
| REQ-10 | User indication | 5 user LEDs | [S] |

## 5. What we care about (in priority order)
1. DDR4 interface signal integrity: fly-by CA/CK bus and 9 byte lanes (DQ/DQS/DM, plus CB ECC byte) from the FPGA
   to the DIMM socket; single-ended ~40 Ω, differential clocks/strobes ~80 Ω; length matching within a byte lane to
   its DQS and of the CA bus to CK (Xilinx UG586 rules) [I]. CA terminated to VTT [I].
2. Power integrity of the FPGA and DDR rails: VCCINT 1.0 V and VDDQ 1.2 V carry several amps with tight tolerance
   (~±3-5 %); BGA fan-out needs dense decoupling and low-inductance planes [I]. VTT must source and sink and stay
   at VDDQ/2 [I].
3. High-speed differential pairs: GTX transceiver lanes and reference clocks to the FMC (AC-coupled, 100 Ω,
   multi-Gb/s), HDMI TMDS (100 Ω), Ethernet MDI (100 Ω), USB 2.0 HS (90 Ω) [B/I].
4. Switching converters: input buck at up to the PoE/12 V input and the four point-of-load bucks are the main noise
   sources; keep their switch nodes away from the DDR, clock oscillators (12, 25, 100 MHz) and the shunt sense
   lines [I].
5. Power-measurement accuracy: shunt sense pairs into the PAC1954 are low-millivolt Kelvin signals [I].
6. PoE isolation: the PoE front end, the input side of the isolated PDQE30 converter and the Ethernet line side (Bob
   Smith termination, magnetics) need isolation spacing to the board ground per 802.3 (1500 V rms test); no copper
   crosses the converter's barrier [B/I].
7. Hot-swap of the DIMM: inrush limiting and sequencing of VPP/VDDQ/VTT so a module can be inserted live [S/I].

## 6. Constraints
- Lab bench board, no stated form factor; connectors (DC, RJ45, HDMI, USB-C, FMC) on board edges [I].
- FFG676 BGA at 1.0 mm pitch and a DDR4 DIMM socket need a high-layer-count stackup with impedance control [I].
- RDIMM socket must allow module insertion/removal with clearance for the latches [I].

## 7. Parts
- Required or named by the source: XC7K160T-FFG676, FT4232HQ, S25FL128S QSPI flash, S27KL0641 HyperRAM, 1 GbE PHY,
  DDR4 RDIMM connector, HDMI connector, FMC HPC connector [S].
- Used by the reference board (free to change): KSZ9031RNX PHY, TPS54561-Q1, 4× AP62301, TPS65295 DDR4 power, LM3881
  sequencer, 2× PAC1954, TPD8S009 HDMI ESD, 12/25/100 MHz oscillators, Würth HDMI/microSD/RJ45, GCT USB4105 USB-C,
  Samtec ASP-134486-01 FMC, CUI PDQE30-Q48-S12 isolated DC-DC (PoE to 12 V) [B].

## 8. Open questions and assumptions
- Target DDR4 data rate for this FPGA speed grade (Kintex-7 HP banks max ~1600-1866 MT/s) [A].
- PoE++ power class and the PD interface controller part (the isolated converter is identified, the controller is
  not); a 30 W converter caps the PoE input well below the 802.3bt maximum [A].
- Total power budget and current per FPGA rail [A].
- Whether the FMC is populated by default ("optional") [S].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 152.89 × 90.0 mm, 691 footprints, 919 nets; 222 resistors, 318 capacitors, 7 inductors, 10 diodes,
9 LEDs, 12 transistors; title "Data Center RDIMM DDR4 Tester" rev 1.2.4; silk labels for JTAG J1, HDMI J6, USB-C
J9, DC J3, config-mode selector, programming button, DONE and HOT SWAP LEDs [B].
