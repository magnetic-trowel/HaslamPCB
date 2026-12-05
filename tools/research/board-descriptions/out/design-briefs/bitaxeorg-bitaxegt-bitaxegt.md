# Bitaxe Gamma Turbo: dual-BM1370 open-source Bitcoin miner

Corpus id: `bitaxeorg-bitaxegt-bitaxegt` · Source: https://github.com/bitaxeorg/BitaxeGT @ `4202c2533f60` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small stand-alone Bitcoin miner with two BM1370 SHA-256 ASICs, controlled by an ESP32-S3 running esp-miner over
Wi-Fi [S]. Hobbyists run it on a desk from a 12 V supply with a fan-cooled heat sink [S/I]. Success: both ASICs hash
at full rate with high efficiency (J/TH), core voltages regulated tightly under large, fast load steps, temperatures
controlled by the fan loop [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 12 V input | in | main power | 12 V, ~5-10 A [A] | XT30 | [S/B] |
| BAP (Bitaxe accessory port) | bidirectional | 12 V, UART for accessories | 12 V, 3.3 V logic | 1x4 Molex/2.54 mm | [S/B] |
| USB-C | bidirectional | ESP32-S3 USB (programming, console) | USB 2.0 FS, 90 Ω | USB-C | [B] |
| Fan | out/in | PWM, tach | 12 V fan [I] | 4-pin | [B] |
| Display | out | I2C OLED/LCD | 3.3 V | 8-pin 0.5 mm FPC | [B] |
| Tag-Connect | in | programming | 3.3 V | TC2030 | [B] |
| Wi-Fi | RF | pool connection | 2.4 GHz | ESP32-S3-WROOM-1 antenna | [B/I] |
| Buttons | in | boot/user | — | 2 switches | [B] |

## 3. Power
- 12 V in [S]. Two TPS546D24S PMBus buck converters (one per ASIC, up to ~40 A each class, f_sw ~0.5-1 MHz [I]) make
  the ASIC core voltage VDD (~1.1-1.4 V [I]) [S/B]; SW1/SW2 are their switch nodes, VSHARE/SYNC tie them [B].
- Per-ASIC LDOs (MCP1824) make 1.2 V and 0.8 V I/O and PLL rails (1V2_x, 0V8_x) [B]. TPSM861253 module and L78L05
  make 3.3 V and 5 V [B].
- EMC2103 fan controller with two remote-diode temperature channels (TEMP1/2) on the ASICs [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | ASICs | 2× Bitmain BM1370 | [S] |
| REQ-2 | Core regulators | 2× TPS546 class PMBus bucks | [S] |
| REQ-3 | Accessory port | 12 V BAP | [S] |
| REQ-4 | Fan/temperature controller | EMC2103 | [S] |
| REQ-5 | Controller | ESP32-S3, esp-miner firmware | [S/B] |
| REQ-6 | Mounting holes | improved selection (heat sink and case fit) | [S] |

## 5. What we care about (in priority order)
1. ASIC core power delivery: tens of amps at ~1.2 V per ASIC; output copper and planes set I²R loss and droop; the
   reference notes core supply on several layers and return on the inner layers [B/I]; remote-sense the voltage at
   the ASIC [I].
2. Buck hot loops: input caps, FETs inside the TPS546, inductor; switch nodes compact, away from the clock and UART
   lines [I].
3. Heat: ASICs dissipate ~15-25 W each [I] into a heat sink and fan; TPS546 regulators also warm; thermal vias under
   ASIC pads [I].
4. ASIC chain signalling: 25 MHz clock (CLKI), UART (TX/RX/BI/RST) at 1.2 V level-shifted (SN74AVC4T774) from 3.3 V;
   keep clock clean and short [B/I].
5. Temperature sensing: remote-diode pairs (TEMP±/DP/DN) are µV-level, route as differential pairs away from the
   switch nodes [I].
6. RF: ESP32-S3 module antenna keep-out at a board edge [I].

## 6. Constraints
- Heat sink and fan mount over the ASICs; mounting holes compatible with standard Bitaxe heat sinks [S/I].

## 7. Parts
- Required or named by the source: 2× BM1370, 2× TPS546*, EMC2103 [S].
- Used by the reference board (free to change): TPS546D24S, ESP32-S3-WROOM-1, TPSM861253, MCP1824 LDOs (1.2 V, 0.8 V),
  SN74AVC4T774, L78L05, 25 MHz oscillator, XT30, GCT USB4105 USB-C, 8-pin FPC [B].

## 8. Open questions and assumptions
- Core voltage and current per ASIC at the target frequency [A].
- Whether the two ASICs share one core rail in series (stacked) or have independent rails (named nets suggest
  independent 0V8_1/0V8_2, 1V2_1/1V2_2) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 65.0 × 112.0 mm, 187 footprints, 156 nets; 30 resistors, 85 capacitors, 2 inductors; silk note
"ASIC Vcore Supply on F.Cu, In4.Cu, B.Cu; ASIC GND return on In1.Cu, In2.Cu, In3.Cu" [B].
