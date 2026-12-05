# STARSHIPRAIDER MAXWELL main board: FPGA logic-analyzer mainboard with probe pods, trigger and reference clock I/O

Corpus id: `azonenberg-starshipraider-maxwell-main` · Source: https://github.com/azonenberg/starshipraider @ `93b2d0d19ce3` (BSD-3-Clause) · Evidence: thin

## 1. Goal
MAXWELL is one instrument of the STARSHIPRAIDER test-and-measurement family; the upstream text describes the shared
platform (1U rack instruments, FPGA datapath, MCU control plane, fast network links, front-panel probe ports, rear
10 MHz reference) but not this board [S]. From its parts and nets the board is a multi-channel logic analyzer main
board: six probe pods, each with 8 differential data lines, feed a Kintex-7 FPGA that captures samples and ships
them over a QSFP+ link [I]. Success: every pod channel is captured with matched timing against a common sample clock,
triggers and reference clocks work, and data streams to the host [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Probe pods 0-5 | in (data), out (12 V power, UART, enable) | 8 differential data pairs per pod (POD*_D0-7), switched 12 V, present/enable, UART | LVDS-class, up to ~1 Gbps per pair [I] | SFF-8087 (mini-SAS) cable connectors | [B/I] |
| QSFP+ | bidirectional | primary data/control network link | 4 × 10 Gbps class (GTX) [I] | QSFP+ cage and connector | [B] |
| 1 GbE | bidirectional | fallback management network | 1000BASE-T | RJ45 with magnetics (Bel 0826) | [S/B] |
| Reference in/out | in/out | 10 MHz reference clock in, reference out | sine/square, level TBD | edge SMA | [S/B] |
| Trigger in/out, PPS in, external triggers | in/out | trigger and timing signals; inputs attenuated then sliced by fast comparators | ns-scale edges | edge SMA | [S/B] |
| Display | out | front-panel status TFT LCD with touch (MOP-TFT480116-38G module, footprint on the board) | 40-pin 0.5 mm FFC | FFC connector | [B] |
| Fans | out | cooling: four 40 mm 12 V fans (Delta EFB0412 class, mounted on the board) | 12 V PWM fans | 4 × 4-pin KK headers | [B] |
| JTAG | in | FPGA and MCU programming | 3.3 V | Xilinx JTAG headers, STM32 JTAG | [B] |
| DC power | in | main supply | 48 V DC on the platform [S]; this board uses 12 V input (12V0 net) [B] | Mini-Fit Jr header | [S/B] |

## 3. Power
- Input: platform spec is 48 V into an intermediate bus converter giving 12 V [S]; this board's main input net is
  12V0 via a Mini-Fit Jr connector [B].
- Point-of-load: six OKL-T/3-W12 3 A non-isolated buck modules from 12 V, plus RT9088 regulators, make 0V5, 1V0
  (two), 1V2, 1V5, 1V8, 2V0, 2V5, 3V3, 5V0 and a -5 V rail (5V0_N), and standby rails 3V3_SB/5V0_SB [B/I].
- Per-pod switched 12 V: NCP45525 load switches per port (P0-P5_12V0), with INA233 power monitors on rails and ports [B].
- GTX analog rails GTX_1V0/1V2/1V8 separately supplied and filtered [B].
- ESD: RCLAMP0542T on external high-speed lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Platform form factor | 1U rackmount instrument | [S] |
| REQ-2 | Main datapath | Xilinx 7-series FPGA (XC7K160T on this board) | [S/B] |
| REQ-3 | Fallback network | KSZ9031 10/100/1000 Ethernet | [S] |
| REQ-4 | Primary network | SFP+/QSFP class high-speed link | [S/B] |
| REQ-5 | Rear reference | 10 MHz reference input on SMA | [S] |
| REQ-6 | Probe channels | six pods × 8 differential channels | [B/I] |

## 5. What we care about (in priority order)
1. Probe data timing: 48 differential pairs from the SFF-8087 connectors to the FPGA, 100 Ω differential, length
   matched within each pod and to the sample clock (LA_REFCLK) so the capture skew is small [B/I].
2. Clocking and jitter: OCXO/VCXO reference, PLLs (VCC_PLL1/2 and per-output VCC_CLK supply filters), clock fan-out
   (SY56017 buffers) to the FPGA, GTX reference clocks and SYNC outputs; the PLL and clock supplies must be quiet and
   isolated from switching converters [B/I].
3. Multi-gigabit links: QSFP+ lanes (100 Ω, AC-coupled, minimal vias); silk notes the QSFP and SMA footprints still
   need impedance tuning [B].
4. Trigger front ends: inputs attenuated then sliced by ADCMP582/LMH7322 comparators (ps-scale jitter) on ±5 V rails;
   SMA launch impedance matters [B/I].
5. Power integrity: many rails from 12 V point-of-load modules; FPGA core and GTX rails need low noise; the POL
   modules are the noise sources [I].
6. Pod power: switched 12 V per port at up to a few amps, with current sensing on each [B/I].
7. Heat: FPGA and power modules; fans available [B/I].

## 6. Constraints
- Platform: 1U rackmount, front-panel probe ports, rear-panel power, reference and network [S]; connectors on edges
  accordingly [I].
- Edge-launch SMA connectors at the board edge [B].

## 7. Parts
- Required or named by the source: KSZ9031 Ethernet PHY, STM32H7 MCU, STM32L0 supervisor, Xilinx 7-series FPGA
  (platform-level) [S].
- Used by the reference board (free to change): XC7K160T-2FFG676C, OKL-T/3-W12 modules (6), INA233 (24), NCP45525
  (12), SY56017R clock buffers, ADCMP582, LMH7322, RT9088A, AT30TS74 temperature sensors, S25FL128L flash, Si565
  100 MHz oscillator, SFF-8087 connectors (12), TE QSFP+ cage, Amphenol edge SMA (7), MOP-TFT480116-38G touch TFT LCD, 4× Delta EFB0412VHD 40 mm fans [B].

## 8. Open questions and assumptions
- This board's purpose is inferred; the upstream README does not describe MAXWELL [A].
- Pod channel data rate and logic standard [A].
- Why 12 SFF-8087 connectors for six pods (two cables per pod, or more ports than pods) [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 280.0 × 195.0 mm, 997 footprints, 918 nets; 252 resistors, 443 capacitors, 4 inductors, 31 diodes,
4 LEDs, 6 transistors; silk "MAXWELL v0.1 Antikernel Labs 2020-08-04" and TODO notes on QSFP and SMA impedance [B].
