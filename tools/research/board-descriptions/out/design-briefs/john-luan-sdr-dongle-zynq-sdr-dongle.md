# Zynq SDR dongle: Zynq-7000 + AD9361 software-defined radio in Arduino MKR size

Corpus id: `john-luan-sdr-dongle-zynq-sdr-dongle` · Source: https://github.com/john-luan/SDR-dongle @ `1861a1b339c4` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A low-cost, compact software-defined radio pairing a Xilinx Zynq-7010/7020 SoC with an Analog Devices AD936x RF
transceiver and DDR3, sized like an Arduino MKR board, for hobbyists and researchers who want PlutoSDR- and
openwifi-compatible hardware [S]. It boots from SD card, connects over USB, and fans out as many I/O pins as possible
[S]. Success: runs the ADALM-Pluto firmware and openwifi, DDR3 at up to 1066, clean RF on two RX and two TX ports,
without HDI or blind vias [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| RF RX0/RX1, TX0/TX1 | in/out | antenna ports via baluns | 70 MHz-6 GHz (AD9361) [I], 50 Ω single-ended at the connector, 100 Ω diff at the chip | U.FL coax (6 incl. clock/sync [A]) | [S/B] |
| USB | bidirectional | USB 2.0 high speed via USB3346 ULPI PHY, host/device (OTG) | 480 Mbps, 90 Ω diff | USB-C or micro-B (both footprints) | [S/B] |
| microSD | bidirectional | boot and storage (SDIO) | 3.3 V | microSD slot | [S/B] |
| Arduino MKR headers | bidirectional | GPIO, analog, PWM, I2C, SPI, UART | 3.3 V | 1x13 and 1x16 headers | [S/B] |
| Board-to-board | bidirectional | further FPGA I/O | — | Molex SlimStack 2x40 0.4 mm | [B] |
| JTAG | in | FPGA debug | 3.3 V | header [A] | [B] |
| External sync/clock | in | EXT_SYNC, reference | — | U.FL [A] | [B] |
| Aux power | in | 5 V auxiliary input | 5 V | JST ACH 3-pin | [B] |

## 3. Power
- 5 V from USB or auxiliary input, selected by a TPS2121 power mux (hot-swap) with current limit [S/B].
- Three TPS62088 bucks (1.0 V core, 1.35 V DDR3L, 1.8 V; power-good nets DCDC_PG_*) and a TPS62867 buck (3.3 V or
  1.3 V) [B]; f_sw ~4 MHz class [I, confirm from datasheet].
- Two MAX38904C low-noise LDOs for the AD9361 analog rails (VDDA_BB, VDDA_RX/TX_LO, VDDA_*_SYNTH, VDDA_RX_TX,
  1.3 V) [B].
- DDR3 VREF from resistor dividers [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SoC | Zynq XC7Z010 or XC7Z020 (CLG400) | [S/B] |
| REQ-2 | Transceiver | AD936x (AD9361) | [S] |
| REQ-3 | Size | Arduino MKR footprint | [S] |
| REQ-4 | USB | USB-C or micro-B; host/device selection on USB-C | [S] |
| REQ-5 | Fab | low cost: no HDI, no blind/buried vias (via-in-pad used) | [S] |
| REQ-6 | DDR3 | clock up to 1066 (MT/s) | [S] |
| REQ-7 | Boot | from SD card | [S] |
| REQ-8 | Software | compatible with ADALM-Pluto firmware and openwifi | [S] |
| REQ-9 | Baluns | LTCC baluns (BLNK2-252R+ 2.4-2.5 GHz, TCO1-462+ 3.3-5.9 GHz) | [S] |

## 5. What we care about (in priority order)
1. RF paths: AD9361 differential RX/TX ports to baluns to U.FL; 100 Ω diff / 50 Ω SE controlled impedance, short,
   ground-via fenced, isolation between TX and RX [S/I].
2. AD9361 analog supplies and clocks: LO and synthesizer rails from the low-noise LDOs, the VCO and reference
   crystal/oscillator inputs (SiT1602 oscillators), RBIAS precision resistor — sensitive to buck switching noise [B/I].
3. DDR3 (16-bit): DQ/DQS byte lanes matched, address/command fly-by with matched clock, ~40-50 Ω SE, 80-100 Ω diff,
   continuous reference (upstream notes traces crossing a split plane as an open problem) [S/I].
4. Transceiver data bus: 12-bit CMOS RX/TX data, frame and data clocks between AD9361 and Zynq, length-matched [B/I].
5. USB ULPI bus (60 MHz, 12 lines) matched within ~10 mm and the HS pair with an adequate reference plane (stated
   weak points) [S].
6. Buck converters: hot loops kept compact and away from the RF and LO sections [I].
7. Heat: Zynq and AD9361 dissipate ~1-3 W in a small board [I].

## 6. Constraints
- Arduino MKR outline and header positions [S].
- No HDI or blind vias for cost; via-in-pad accepted [S].

## 7. Parts
- Required or named by the source: Zynq-7010/7020, AD936x, BLNK2-252R+, TCO1-462+, TPS2121 [S].
- Used by the reference board (free to change): XC7Z020-CLG400, AD9361, DDR3 x16, USB3346 ULPI PHY, TPS62088 (3),
  TPS62867, MAX38904C (2), TXS0206A SD level shifter, SiT1602B oscillators (3), U.FL (6), SlimStack 2x40 [B].

## 8. Open questions and assumptions
- Analog-pin multiplexing of the Arduino header is not met (AD5593R considered for a future version) [S].
- The design is described as unfinished and expected to change [S].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 75.3 × 94.2 mm, 285 footprints, 412 nets; 71 resistors, 148 capacitors, 8 inductors [B].
