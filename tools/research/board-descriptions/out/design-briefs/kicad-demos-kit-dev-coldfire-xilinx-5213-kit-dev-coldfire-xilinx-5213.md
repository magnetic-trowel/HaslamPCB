# KiCad demo ColdFire + Xilinx dev kit: MCF5213 microcontroller with a CoolRunner-II CPLD, RS-232 and CAN

Corpus id: `kicad-demos-kit-dev-coldfire-xilinx-5213-kit-dev-coldfire-xilinx-5213` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A development kit pairing a Freescale ColdFire MCF5213 microcontroller with a Xilinx XCR3256 CPLD, for learning and
prototyping embedded systems with programmable logic [S/B]. It offers three RS-232 ports, a CAN bus port, analog
inputs, BDM debug for the MCU and JTAG for the CPLD, and brings CPLD I/O to a 40-pin header [B/I]. It ships as a KiCad
demo [S]. Success: MCU and CPLD both programmable and all ports usable [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power jack | in | DC supply | voltage [A] (~5-9 V) | barrel jack | [B] |
| RS-232 ×3 | bidirectional | UART0-2 with RTS/CTS through MAX202 | ±5-10 V RS-232, up to 115 kbit/s | headers [A] | [B] |
| CAN | bidirectional | CAN_H/CAN_L via PCA82C251 | up to 1 Mbit/s, 120 Ω | header (shared with UART2 option) | [B] |
| Analog inputs | in | AN0-AN7 to the MCU ADC (VCCA, GNDA) | 0-3.3 V | header [A] | [B] |
| BDM debug | bidirectional | DSCLK, DSI, DSO, BKPT, PST0-3, DDAT0-3 | 3.3 V | header [A] | [B] |
| CPLD JTAG | in | TCK, TDI, TDO, TMS | 3.3 V | 1×6 header | [B] |
| CPLD I/O | bidirectional | XIL_D0-D36 | 3.3 V | 2×20 header | [B] |
| Buttons, LEDs | in/out | reset/IRQ buttons, 2 test LEDs | — | — | [B] |

## 3. Power
- DC jack → regulator → +3.3V for MCU and CPLD; separate analog supply VCCA/GNDA and filtered VDDPLL for the MCU [B/I].
- 74AHC1G14 and supervisor-type reset circuitry [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ColdFire MCF5213 (LQFP100) | [S/B] |
| REQ-2 | Programmable logic | Xilinx XCR3256 CPLD (TQ144) | [S/B] |
| REQ-3 | Serial | 3 × RS-232 | [B] |
| REQ-4 | Field bus | CAN | [B] |

## 5. What we care about (in priority order)
1. Analog accuracy of the ADC inputs: VCCA/GNDA kept separate from digital return, VDDPLL filtered [B/I].
2. Clock: 8 MHz crystal near the MCU with short traces [B].
3. MCU-CPLD bus and CPLD I/O to the header: 3.3 V CMOS, moderate speed [I].
4. RS-232 charge-pump capacitors next to each MAX202 [I].
5. CAN pair to its connector at 120 Ω [I].

## 6. Constraints
- None stated; a KiCad demo project [S].

## 7. Parts
- Used by the reference board (free to change): MCF5213 (LQFP100), XCR3256 (TQ144), MAX202 ×3, PCA82C251, 74HC125,
  74AHC1G14, 8 MHz crystal [B].

## 8. Open questions and assumptions
- Input voltage and regulator part [A]. The upstream text is only the manifest note.

## 9. Reference board (withhold for a description-only test)
4 copper layers, 157.48 × 91.44 mm, 160 footprints, 278 nets; 45 resistors, 51 capacitors [B].
