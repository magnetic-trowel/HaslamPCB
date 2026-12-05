# Abstract Machines S0 SIM7080G module: NB-IoT/LTE-M + GNSS plug-in for the A0 IoT gateway

Corpus id: `absmach-s0-sim7080g` · Source: https://github.com/absmach/s0 @ `9b12dd35dd39` (Apache-2.0) · Evidence: partial

## 1. Goal
A plug-in expansion module that adds an NB-IoT / LTE-M (Cat-M) cellular uplink and GNSS positioning to the A0
modular IoT gateway (ESP32-C6 based) [S]. It plugs into either expansion slot (BUS1/BUS2), takes power from the bus
and talks to the ESP32-C6 over UART [S]. The gateway targets battery-powered deployments in buildings, industry and
city infrastructure [S]. Success: reliable network attach and data with low sleep current, and GNSS fixes [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Expansion bus | both | UART (TX/RX/RTS/CTS/DTR/RI), PWRKEY, status, 3.3 V power | 3.3 V host logic, module 1.8 V logic | 2× 1x08 0.1 in headers | [S/B] |
| Cellular antenna | both | LTE-M/NB-IoT RF | 50 Ω, ~700-2200 MHz [I], up to +23 dBm | U.FL | [B/I] |
| GNSS antenna | in | GNSS L1 | 50 Ω, 1575 MHz | U.FL | [B] |
| Nano SIM | both | SIM interface (CLK, DATA, RST, VDD) | 1.8 V | nano-SIM holder | [B] |
| LEDs | out | NETLIGHT, STATUS | — | 2 LEDs | [B] |

## 3. Power
- +3V3 from the expansion bus feeds the SIM7080G VBAT (range ~2.7-4.8 V [I], peak ~0.5 A at TX [I, confirm from
  datasheet]) through a switch (SIM7080G_PWR, transistor) so the host can cut module power [B/I].
- Module provides +1V8 (VDD_EXT) for the TXB0108 level shifter's low side [B/I].
- Battery-gateway context: off/sleep current matters [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | SIMCom SIM7080G | [S] |
| REQ-2 | Networks | NB-IoT, LTE-M (Cat-M) | [S] |
| REQ-3 | GNSS | GPS, GLONASS, BeiDou, Galileo | [S] |
| REQ-4 | Host link | UART to ESP32-C6 via expansion bus | [S] |
| REQ-5 | Power | from the expansion bus | [S] |
| REQ-6 | Slot | fits A0 BUS1 or BUS2 | [S] |

## 5. What we care about (in priority order)
1. Cellular RF trace: 50 Ω grounded coplanar from module RF pad to U.FL with matching network option, via-stitched
   ground [I].
2. GNSS RF trace: 50 Ω, separate from the cellular path; GNSS is desensed by the cellular TX [I].
3. Supply integrity: bursty TX current (hundreds of mA) on VBAT; bulk capacitance at the module, low-impedance path
   from the bus [I].
4. SIM lines: ESD protection at the holder, short, away from RF [I].
5. UART level shifting 1.8 V to 3.3 V (TXB0108, auto-direction) [B].

## 6. Constraints
- Plug-in module size and header positions fixed by the A0 base board's expansion slot [S/I].

## 7. Parts
- Required or named by the source: SIMCom SIM7080G [S].
- Used by the reference board (free to change): TXB0108 level shifter, nano-SIM holder, 2× Hirose U.FL [B].

## 8. Open questions and assumptions
- Expansion-bus pinout and available current [A].
- Whether an active GNSS antenna bias is required [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 25.4 × 57.15 mm, 57 footprints, 77 nets; 12 resistors, 12 capacitors, 3 diodes, 2 LEDs, 3 transistors [B].
