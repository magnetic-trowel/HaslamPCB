# Antmicro baseboard for Jetson AGX Thor: open carrier for the NVIDIA T5000 module with cameras, SFP, M.2, FMC+ and USB-C PD

Corpus id: `antmicro-jetson-agx-thor-baseboard-jetson-agx-thor-baseboard` · Source: https://github.com/antmicro/jetson-agx-thor-baseboard @ `d966e9ca4049` (Apache-2.0) · Evidence: rich

## 1. Goal
An open-hardware carrier board for the NVIDIA Jetson AGX Thor (T5000) system-on-module that breaks out common
interfaces for desktop development and serves as a starting point for embedded products [S]. It exposes 16 MIPI CSI
lanes for cameras, an SFP port, NVMe and wireless M.2 slots, a USB 3.2 hub, USB-C ports with 100 W PD, and an FMC+
expansion connector [S]. Success: all interfaces work at their native rates, the module and accessories are powered
from a 24 V source, and the board fits its enclosure [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | main power | 24 V DC, >130 W | Molex Mini-Fit 2x3 locking | [S/B] |
| Camera FFC × 2 | in | 4 × 4-lane MIPI CSI (2 ports per FFC), per-port I2C, switched 3.3 V/5 V camera power, VSYNC | D-PHY/C-PHY up to ~2.5 Gbps/lane [I], 100 Ω diff | 2 × 50-pin FFC | [S/B] |
| SFP | bidirectional | XFI 10 Gb Ethernet for fiber or copper modules | 10.3125 Gb/s, 100 Ω diff | SFP28 cage + connector | [S/B] |
| M.2 key-M | bidirectional | NVMe storage | PCIe (x4 [A]), 85 Ω diff | M.2 2280 | [S/B] |
| M.2 key-E | bidirectional | wireless adapter | PCIe + USB | M.2 2242 [B] | [S/B] |
| FMC+ | bidirectional | PCIe x2, PCIe x1, DisplayPort, CAN, UART, SPI, I2S, power (+12V_FMC, +3V3_FMC, VADJ) | mixed | FMC+ connector | [S/B] |
| USB hub ports | bidirectional | 2 downstream USB 3.2 ports from on-board hub | 5/10 Gb/s, 90 Ω diff | USB-C | [S] |
| Recovery USB-C | bidirectional | flashing BSP images | USB 2.0/3.x | USB-C | [S] |
| Generic USB-C | bidirectional | USB with DisplayPort alt mode (TUSB1046 redriver/mux), 100 W PD sink/source | 20 V up to 5 A | USB-C | [S/B] |
| Debug USB-C | bidirectional | debug console, 100 W PD sink/source | 20 V up to 5 A | USB-C | [S] |
| Fan | out | fan with PWM/tach | 12 V/5 V [A] | fan connector (J15) | [S/B] |
| Buttons, LEDs | in/out | 2 user buttons, power button, 2 user LEDs, SFP LEDs | — | — | [S/B] |

## 3. Power
- Input 24 V DC, >130 W, through LTC4412 ideal-diode ORing with USB-C PD inputs [S/B].
- Six SiC437 synchronous buck regulators (24 V in, up to ~12 A each [I, confirm]) make +20V and +16V (USB PD source
  rails, 100 W), +12V, +5V, +5V_AON and +3V3; two TPS564247 bucks make +1V8 and +1V15 [B/I]. Switching frequency
  set by MODE pins, ~0.5-1 MHz class [I].
- The module input (+5V_SOM and the module's own supply) comes from these rails; the Thor module can draw on the
  order of 100 W at peak [I/A].
- AP22615 current-limited load switches on camera and USB port power (11×); INA219 monitors on rails (5×) [B].
- TPD4E05 ESD arrays on every external interface (19×) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | NVIDIA Jetson AGX Thor T5000 | [S] |
| REQ-2 | Cameras | 2 × 50-pin FFC, 4 × 4-lane CSI, independent I2C per port | [S] |
| REQ-3 | Network | SFP port on Thor XFI | [S] |
| REQ-4 | Storage / wireless | M.2 key-M (NVMe), M.2 key-E | [S] |
| REQ-5 | Expansion | FMC+ with PCIe x2, PCIe x1, DP, CAN, UART, SPI, I2S | [S] |
| REQ-6 | USB | USB 3.2 hub with 2 USB-C downstream ports; recovery USB-C; generic USB-C with DP alt mode and 100 W PD; debug USB-C with 100 W PD | [S] |
| REQ-7 | Security / ID | 8 KB EEPROM, Infineon SLB9673 TPM | [S] |
| REQ-8 | Power | 24 V DC, >130 W via Mini-Fit | [S] |
| REQ-9 | Outline | 100 × 180 mm; fits the CNC-milled enclosure | [S] |
| REQ-10 | Accessory compatibility | Antmicro GMSL deserializer, SDI-MIPI, HDMI-MIPI, composite-MIPI boards on the FFCs | [S] |

## 5. What we care about (in priority order)
1. High-speed differential pairs: 10G SFP (XFI), PCIe lanes to M.2 and FMC+ (85 Ω), USB 3.2 (90 Ω), DisplayPort
   (100 Ω), MIPI CSI (100 Ω, lane-to-clock matched); minimal vias, AC caps on TX, continuous reference [S/B/I].
2. Power conversion: six SiC437 bucks from 24 V at tens of amps total; each hot loop (input caps, switch, inductor)
   compact, switch nodes away from cameras and high-speed lanes; heat in inductors and regulators [B/I].
3. Module power delivery: high current to the module connector with low droop [I].
4. USB-C PD 20 V paths at 5 A to two ports, with current limiting and ESD [S/I].
5. Clocks: 156.25 MHz (XFI), 100 MHz (PCIe), 25 MHz and 32.768 kHz oscillators, with quiet supplies [B/I].
6. Camera power switching and I2C muxing per port [B].
7. Thermal: module heat sink and fan; regulators spread so heat is shared [I].

## 6. Constraints
- 100 × 180 mm outline; enclosure design exists, so connector and mounting positions are fixed by it [S].
- Module mounts on a Molex hermaphroditic connector at 8 mm stack height [B].
- External connectors along the board edges [I].

## 7. Parts
- Required or named by the source: Jetson AGX Thor T5000, Infineon SLB9673 TPM, 8 KB EEPROM, FMC+ connector,
  SFP cage, M.2 key-M and key-E, USB 3.2 hub, Mini-Fit power connector [S].
- Used by the reference board (free to change): SiC437 (6), TPS564247 (2), LTC4412 (4), AP22615 (11), INA219 (5),
  TUSB1046, PCAL6408A, NTS0102/NTS0104, SN74AXC8T245, AT24CS01, Kycon USB-C (5), Amphenol SFP28 cage, WE 50-pin FFC [B].

## 8. Open questions and assumptions
- USB PD controller and hub part are not named in the packet [A].
- Per-rail current budgets and module peak power [A].

## 9. Reference board (withhold for a description-only test)
10 copper layers, 180.0 × 100.0 mm, 1172 footprints, 1399 nets; 413 resistors, 377 capacitors, 8 inductors,
29 diodes, 36 LEDs, 40 transistors; silk labels for DBG USB-C, PD/HUB, power button, FAN (J15), SFP+ (J12) [B].
