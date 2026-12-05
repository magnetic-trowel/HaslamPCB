# Capable Jetson carrier: compact robot carrier board for an NVIDIA Jetson Nano-class module

Corpus id: `capablerobot-capable-jetson-carrier-capable-jetson-carrier` · Source: https://github.com/CapableRobot/capable_jetson_carrier @ `3ce7187e1324` (Apache-2.0) · Evidence: thin

## 1. Goal
A carrier board for a Jetson Nano-class SO-DIMM module aimed at robots: it brings out up to five MIPI CSI cameras
with switched camera power, Gigabit Ethernet, an M.2 E-key slot (Wi-Fi/BT) with PCIe, CAN, an IMU, a fan, and a
small companion MCU (ESP32-family) and iCE40 FPGA for real-time I/O [B/I]. The only stated text is "Jetson
carrier" [S]; everything else is inferred from parts and nets [I]. Success: the module boots, cameras stream, and the
board powers itself from a robot battery input [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Jetson module | bidirectional | SoM | 260-pin SO-DIMM | Jetson connector | [B] |
| Power input | in | main supply | robot battery, ~7-24 V class [A] | Micro-Fit 3.0 2x2 | [B] |
| Cameras CSI0-CSI3 | in | MIPI CSI-2, 2 lanes each, I2C, MCLK/RST/TRIG | ~1.5 Gb/s per lane, 100 Ω diff [I] | 0.5 mm FPC (FH12-32) and others | [B] |
| Camera CSI4 | in | MIPI CSI-2, 4 lanes | same | FPC | [B] |
| Camera power | out | 3V3_CAM, 5V0_CAM switched with current limit | ~1-2 A [A] | in camera connectors | [B] |
| Ethernet | bidirectional | 1000BASE-T from module | 100 Ω MDI | MDT580M01001 (connector/magnetics) | [B] |
| M.2 E-key | bidirectional | PCIe x1, USB, Wi-Fi/BT card | PCIe Gen2 5 Gb/s, 85-100 Ω | TE M.2 socket | [B] |
| PCIe x4 (C_PCIE0_TX0-3) | out | to NVMe or expansion | PCIe, AC-coupled | — | [B] |
| CAN | bidirectional | CANH/CANL | 120 Ω diff | Pico-Lock | [B] |
| I2C, UART, GPIO, fan | in/out | expansion | 3.3/5 V | Pico-Lock, PicoBlade, JST SH | [B] |
| U.FL | RF | antenna for the on-board MCU | 2.4 GHz | U.FL | [B] |
| Debug | bidirectional | MCU/FPGA programming | — | DebugEdge 2x3, 2x3 header | [B] |

## 3. Power
- Two SiC437 synchronous bucks (~10-12 A class, up to ~24 V in) generate 5V0_SYS (Jetson needs ~5 V at up to 4 A)
  and 3V3_SYS [B/I]. Confirm f_sw (SiC437 selectable ~300 kHz-1 MHz) [I].
- TPS7A05 LDO 1.8 V; 1.2 V and 2.5 V for the iCE40 FPGA [B/I].
- Three AP22652 current-limited load switches for camera 3.3 V / 5 V power and USB VBUS with fault flags [B].
- ESD: TPD4E05U06 on high-speed lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host module | Jetson Nano-class SO-DIMM | [B] |
| REQ-2 | Cameras | 5 MIPI CSI ports (four 2-lane, one 4-lane) with switched power | [B] |
| REQ-3 | Connectivity | GbE, M.2 E-key, CAN | [B] |
| REQ-4 | Sensors | IMU (IIM-42652) | [B] |
| REQ-5 | Fan control | PWM + tach | [B] |

## 5. What we care about (in priority order)
1. MIPI CSI-2 and PCIe differential pairs: 100 Ω (CSI) and 85-100 Ω (PCIe), intra-pair matched, lane-to-clock
   matched for CSI, AC caps on PCIe TX [I].
2. Buck converters: two high-current bucks at robot-battery input; hot loops and switch nodes (3V_SW, 5V_SW) are
   the main noise sources near the camera lanes and the IMU [B/I].
3. Ethernet MDI pairs, 100 Ω [B/I].
4. RF: MCU antenna via U.FL (50 Ω feed) [B].
5. IMU: mechanical stress and heat from the bucks bias it [I].

## 6. Constraints
- Jetson Nano carrier: the module's mounting holes and SO-DIMM latch define the board area under the module [I].
- No stated enclosure or form factor [A].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): Jetson module connector, 2× SiC437, 3× AP22652, TPS7A0518, TXU0304
  ×2, PCA9547 I2C mux, AT24CS01, IIM-42652 IMU, iCE40-class FPGA (QFN-48), ESP32-family MCU (40 MHz crystal),
  SN74LXC1T45, TE M.2 E-key socket, Hirose FH12 FPC ×2, Molex Pico-Lock/PicoBlade/Micro-Fit [B].

## 8. Open questions and assumptions
- Input voltage range and total power (Jetson Nano draws 5-10 W, cameras extra) [A].
- Which Jetson module family (Nano / Xavier NX / Orin Nano share the footprint) [A].
- Role of the FPGA and MCU (inferred: real-time I/O, camera triggering) [I].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 100.0 × 55.0 mm, 392 footprints, 476 nets; 167 resistors, 90 capacitors, 7 inductors, 6 diodes,
2 LEDs, 11 transistors [B].
