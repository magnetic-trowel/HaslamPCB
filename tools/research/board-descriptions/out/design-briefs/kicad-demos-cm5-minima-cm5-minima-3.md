# CM5 Minima: compact carrier board for a Raspberry Pi Compute Module 5

Corpus id: `kicad-demos-cm5-minima-cm5-minima-3` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
The source only names it a CM5 carrier shipped as a KiCad demo [S]. From parts and nets: a small carrier that powers a
Raspberry Pi CM5 from USB-C and breaks out Gigabit Ethernet, HDMI, two USB 3 ports, an M.2 key M slot (PCIe), two
MIPI camera/display lanes sets, a display FFC, and I2C/SPI/fan connectors, with an RTC crystal and an accelerometer
[B/I]. Success: CM5 boots from USB-C power, NVMe enumerates over PCIe, HDMI/USB 3/Ethernet work [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CM5 module | bidirectional | all module I/O, 5 V in | 2x 100-pin board-to-board: GPIO connector and high-speed (HSS) connector | CM5 module connectors | [B] |
| USB-C (power) | power in | 5 V (up to 5 A for CM5 [I]), USB 2.0 data | — | USB-C receptacle | [B] |
| USB 3 | bidirectional | two ports with SuperSpeed TX/RX and USB 2.0 | 5 Gb/s | USB-C receptacles [A] | [B] |
| HDMI | out | TMDS clock + 3 data pairs, DDC, CEC, HPD | up to ~6 Gb/s per lane (HDMI 2.0) [I] | HDMI receptacle | [B] |
| Gigabit Ethernet | bidirectional | 4 MDI pairs from the CM5 PHY | 100 Ω | RJ45 with magnetics | [B] |
| M.2 key M | bidirectional | PCIe x1 (TX, RX, REFCLK, sideband) + 3.3 V | PCIe Gen2/3 | M.2 socket | [B] |
| MIPI D-PHY x2 | bidirectional | 4-lane camera/display ports | ~1.5-2.5 Gb/s per lane [I] | FFC / FPC connectors | [B] |
| Display FFC | out | 22-pin 0.5 mm FPC | — | Hirose FH12 | [B] |
| I2C, SPI, fan, battery | misc | JST SH/SUR headers, fan PWM/tach, RTC battery | 3.3 V | small connectors | [B] |
| Buttons, LEDs | misc | power button, boot, status | — | — | [B] |

## 3. Power
- 5 V from USB-C; AP3441 synchronous buck makes M.2 3.3 V (M2_3V3, LX/FB nets) [B].
- STMPS2151 and AP22653 current-limited switches for USB and HDMI 5 V [B].
- CM5 provides +3V3 and +1V8 [B/I]; RTC backup from +BATT [B].
- ESD: TPD4EUSB30 on USB 3 lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | Raspberry Pi CM5 | [S] |
| REQ-2 | Interfaces | Ethernet, HDMI, 2x USB 3, M.2 M, 2x MIPI, display FFC | [B] |

## 5. What we care about (in priority order)
1. High-speed pairs: HDMI TMDS (100 Ω), USB 3 (90 Ω), PCIe (85 Ω), MIPI (100 Ω); matched within pairs, AC caps on PCIe
   and USB 3 TX, continuous reference planes [B/I].
2. 5 V power distribution from USB-C to the CM5 (several amps) and the M.2 buck's hot loop away from high-speed pairs
   [I].
3. Ethernet MDI pairs to the RJ45, 100 Ω, matched [B/I].

## 6. Constraints
- Compact carrier around the CM5 footprint [B/I].

## 7. Parts
- Used by the reference board: CM5 GPIO and high-speed board-to-board connectors, AP3441 buck, STMPS2151, AP22653, 2x TPD4EUSB30, SN74LVC1G14, LIS3DH accelerometer,
  32.768 kHz crystal, M.2 socket, HDMI receptacle, RJ45 with magnetics, USB-C receptacles [B].

## 8. Open questions and assumptions
- Whether USB-C PD negotiation is used for 5 A [A].
- Which connector carries each MIPI port [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 61.2 × 64.2 mm, 112 footprints, 220 nets; 20 resistors, 19 capacitors, 1 inductor, 6 diodes,
3 LEDs [B].
