# Marble: dual-FMC Kintex-7 FPGA carrier for particle-accelerator instrumentation

Corpus id: `berkeleylab-marble-marble` · Source: https://github.com/BerkeleyLab/Marble @ `a426777d92c0` (CERN-OHL-1.2) · Evidence: partial

## 1. Goal
A general-purpose digital carrier for accelerator instrumentation (ALS-U, LCLS-II HE): a Kintex-7 FPGA with DDR3
memory hosts two FMC mezzanines carrying analog front ends or other I/O, and talks to the rest of the accelerator over
high-speed serial links and Ethernet as a network-attached device [S]. Users are accelerator controls engineers
deploying hundreds of units in racks [S]. Success: reliable long-term operation, remote reprogramming, a safety
watchdog and self-monitoring (currents, temperatures, fans), at low unit cost [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| FMC1, FMC2 (HPC) | bidirectional | mezzanine I/O: LVDS/LA pairs, GBT clocks and transceiver lanes, I2C, JTAG, 12 V and 3V3 power | multi-Gb/s lanes 100 Ω; 12 V and 3.3 V fused per FMC | 2× FMC HPC connector | [S/B] |
| QSFP ×2 | bidirectional | high-speed serial links (GTX) | up to ~10 Gb/s per lane class, 100 Ω [I] | 2× QSFP cage + connector | [B] |
| Ethernet | bidirectional | 1000BASE-T via 88E1512 (RGMII to FPGA) | 100 Ω MDI pairs; PoE pins present (POE_VC1-4) | RJ45 | [S/B] |
| USB | bidirectional | FT4232H: JTAG, UARTs to FPGA and MCU | USB 2.0 HS, 90 Ω | USB connector | [S] |
| 12 V input | in | main power | +12 V | Molex power connector | [B/I] |
| DDR3 SO-DIMM | bidirectional | 64-bit DDR3 memory | SSTL15, 1.5 V | 204-pin SO-DIMM socket | [S/B] |
| Pmod, test headers | in/out | spare FPGA I/O | 3.3 V | 2.54 mm headers | [B] |
| U.FL ×6 | in/out | clock/RF in and out (e.g. reference, timing) | RF, 50 Ω | U.FL | [B] |
| Fans ×2 | out/in | fan power + tachometer | 12 V class, tach | fan headers | [B] |

## 3. Power
- Input +12 V; distributed to the FMCs (+12V_FMC1/2 via fuses/switches) [B].
- Main regulation: LTM4673 quad-output µModule regulator with built-in power-system management (telemetry, margining,
  sequencing) [S]; generates the FPGA and board rails (+1V0, +1V5, +1V8, +2V5, +3V3) [B/I].
- LDOs: two TPS74401 for low-noise rails (e.g. transceiver MGTAVCC/AVTT or clean 3V3) [B/I]; separate +3V3_CLEAN
  for clocks [B].
- Monitoring: INA219 current/voltage monitors on several rails, LM75 temperature sensors, fan tach supervision
  (FANFAIL) [B].
- Supervisor: STM32F207 MCU does power, watchdog, and housekeeping over I2C; it can reprogram the FPGA flash [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx XC7K160T-FFG676 | [S] |
| REQ-2 | Memory | 204-pin DDR3 SO-DIMM | [S] |
| REQ-3 | Mezzanines | two FMC sites | [S] |
| REQ-4 | Housekeeping MCU | STM32F207VCT6 | [S] |
| REQ-5 | Ethernet PHY | Marvell 88E1512 | [S] |
| REQ-6 | Clocking | TI CDCM61004 generator, 25 MHz VCTCXO (Taitien) | [S] |
| REQ-7 | USB interface | FT4232H-56Q | [S] |
| REQ-8 | Power | ADI LTM4673 quad regulator module | [S] |
| REQ-9 | Remote programmability, watchdog, self-monitoring | yes | [S] |
| REQ-10 | Volume and cost | hundreds of units, cost-effective | [S] |
| REQ-11 | Traceability | QR code on silkscreen linking to release | [S] |

## 5. What we care about (in priority order)
1. Clock quality: accelerator timing needs low-jitter clocks; the VCTCXO (with DAC8550 tuning DACs), CDCM61004 and
   the Si570 programmable oscillator feed the FPGA transceivers and FMCs; keep their supplies (+3V3_CLEAN) quiet and
   away from switching converters [S/B/I].
2. High-speed serial: GTX lanes to the two QSFPs and the FMCs, reference clocks, 100 Ω differential, AC-coupled,
   matched within pairs [I].
3. DDR3 SO-DIMM interface: fly-by address/command, 8 byte lanes with DQS, SSTL15 (~40-50 Ω single-ended), VTT
   termination; length matching per Xilinx UG586 [I].
4. FPGA power integrity: VCCINT 1.0 V at several amps, BGA decoupling, sequencing through the LTM4673 [I].
5. Measurement integrity: INA219 shunt sense lines (mV-level) and the LTM4673 telemetry [B/I].
6. Ethernet MDI pairs (100 Ω) and RGMII timing between PHY and FPGA (~125 MHz DDR) [B/I].
7. Level translation and mux banks (SN74AVC2T245, TXS0108E, PI3DBS16212 switches) between FPGA banks, MCU and FMC/
   QSFP sideband signals [B].
8. Thermal: FPGA and regulator module dissipate several watts; fan-cooled with tach monitoring [B/I].

## 6. Constraints
- Rack deployment in accelerator enclosures; mounting holes (12 plated) and front/rear connector access [B/I].
- Two FMC sites must keep the VITA 57.1 mezzanine keep-out and standoff positions [I].
- Manufacturable by commodity vendors from a released fabrication package [S].

## 7. Parts
- Required or named by the source: XC7K160T-FFG676, DDR3 SO-DIMM socket, STM32F207VCT6, 88E1512, CDCM61004,
  FT4232H-56Q, LTM4673, Taitien 25 MHz VCTCXO [S].
- Used by the reference board (free to change): Si570 oscillator, 2× DAC8550, INA219 ×6, LM75 ×2, PCAL9555 ×2,
  TPS74401 ×2, SN74AVC2T245 ×15, PI3DBS16212 ×6, TXS0108E/TXS0102, Samtec FMC and QSFP connectors, U.FL ×6 [B].

## 8. Open questions and assumptions
- Input power range and total board power [A].
- QSFP lane rates actually used (Kintex-7 GTX up to 12.5 Gb/s) [A].
- Exact rail list and currents from the LTM4673 [A].
- Use of the PoE pins on the Ethernet connector [A].

## 9. Reference board (withhold for a description-only test)
12 copper layers, 180.0 × 150.0 mm, 1006 footprints, 1374 nets; 308 resistors, 432 capacitors, 41 inductors,
16 diodes, 20 transistors; title comment "Marble Dual FMC Carrier" [B].
