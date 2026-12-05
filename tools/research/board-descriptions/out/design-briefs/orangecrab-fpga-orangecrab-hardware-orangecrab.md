# OrangeCrab r0.2.1: Lattice ECP5 FPGA development board with DDR3L in Feather format

Corpus id: `orangecrab-fpga-orangecrab-hardware-orangecrab` · Source: https://github.com/orangecrab-fpga/orangecrab-hardware @ `c511d569fe2a` (CERN-OHL-1.2) · Evidence: rich

## 1. Goal
An open-source-hardware FPGA development board built around a Lattice ECP5, a device fully supported by the open
toolchain, with DDR3L memory to exercise the ECP5's DDR3 support [S]. It follows the Adafruit Feather format so it
plugs into Feather accessories and breadboards, runs from USB-C or a single-cell LiPo, and loads gateware through a
USB bootloader [S]. Success: DDR3L runs reliably at the ECP5's memory rate, USB full speed works directly from FPGA
I/O, the battery charges, and everything fits 22.86 × 50.8 mm with castellated edges [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | USB full speed straight to FPGA pins, VBUS power | 12 Mbit/s; 5 V | USB-C receptacle (USB 2.0) | [S/B] |
| LiPo battery | in | 1-cell battery, charged at 100 mA | 3.7-4.2 V | JST PH 2-pin | [S] |
| Feather headers | bidirectional | 20 user I/O, analog inputs A0-A5, SPI, I2C, power pins | 3.3 V logic | 1×16 + 1×12, 0.1" pitch, castellated | [S/B] |
| JTAG | bidirectional | FPGA JTAG | 3.3 V | 0.1" breakout | [S] |
| microSD | bidirectional | 4-bit SD | 3.3 V, up to ~25-50 MHz | microSD socket | [S] |
| User I/O | in/out | 1 button, 1 RGB LED | — | on board | [S] |

## 3. Power
- Sources: USB VBUS (5 V) or a 1-cell LiPo; BQ24232 power-path charger at 100 mA with charge LED feeds VSYS [S/B].
- Three TLV62569 bucks (~1.5 MHz, up to 2 A each, confirm) make 3.3 V, 1.35 V (DDR3L VDD/VDDQ) and 1.1 V (ECP5 core) [S/B/I].
- NCP115 LDO for 2.5 V (ECP5 auxiliary/PLL) [B].
- DDR3L VREF (ECP5_VREF) as half of 1.35 V [B/I].
- Battery voltage sensing through the analog mux [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Lattice ECP5-25F or -85F, csfBGA285 | [S] |
| REQ-2 | Memory | DDR3L, 128 MB or 512 MB, x16, 1.35 V | [S] |
| REQ-3 | USB | USB-C, full speed, direct to FPGA | [S] |
| REQ-4 | Flash | 128 Mbit QSPI (bootloader, bitstream, user data) | [S] |
| REQ-5 | Storage | microSD, 4-bit | [S] |
| REQ-6 | Clock | 48 MHz oscillator | [S] |
| REQ-7 | Battery | 1-cell LiPo, 100 mA charger, PH connector | [S] |
| REQ-8 | Analog | analog mux + SAR ADC from FPGA comparator and external RC; supply and battery channels | [S] |
| REQ-9 | Form factor | Feather, 22.86 × 50.8 mm, castellated I/O edges | [S] |

## 5. What we care about (in priority order)
1. DDR3L x16 interface: DQ/DM byte lanes matched to their DQS pair, address/command/control matched to CK, 40-50 Ω
   single-ended and ~80-100 Ω differential (CK, DQS), VREF clean and decoupled, ZQ resistor at the DRAM; the ECP5
   runs DDR3 at up to ~400 MHz clock (800 MT/s) [S/I].
2. BGA breakout: csfBGA285 at 0.5 mm pitch needs fine-pitch via-in-pad or microvia-class fan-out and many layers in a
   tiny board [S/B/I].
3. Power integrity: three bucks with switch nodes next to the BGA and DRAM; ECP5 core 1.1 V and DDR 1.35 V decoupling;
   clean 2.5 V for PLLs [I].
4. Analog sense path: analog mux into an RC/comparator ADC; keep it away from buck switch nodes and DDR [S/I].
5. USB full-speed pair (90 Ω, short) and microSD lines [I].

## 6. Constraints
- Adafruit Feather form factor, 22.86 × 50.8 mm, castellated half-holes on the long edges, USB-C on a short edge [S/B].
- Board went through a production run (manufacturable at a contract assembler) [S].

## 7. Parts
- Required or named by the source: Lattice ECP5 (LFE5U-25F/85F csfBGA285), DDR3L x16, 128 Mbit QSPI flash, 48 MHz
  oscillator, microSD socket, USB-C, JST PH battery connector [S].
- Used by the reference board (free to change): MT41K64M16 DDR3L, W25Q128JV flash, 3 × TLV62569, NCP115 LDO,
  BQ24232 charger, 74HC4067 analog mux, KC2520B 48 MHz oscillator, HRO USB-C [B].

## 8. Open questions and assumptions
- DDR3L data rate targeted (gateware dependent) [A].
- Maximum system current from USB vs battery [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 50.8 × 22.86 mm, 163 footprints, 170 nets; 50 resistors, 67 capacitors, 3 inductors, 2 LEDs;
silk "Edge Rail / Plated Half-holes" [B].
