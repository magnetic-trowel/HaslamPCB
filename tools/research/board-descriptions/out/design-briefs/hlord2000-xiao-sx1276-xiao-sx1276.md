# XIAO-SX1276: LoRa radio add-on for a Seeed XIAO-format board, with dual U.FL antenna switching

Corpus id: `hlord2000-xiao-sx1276-xiao-sx1276` · Source: https://github.com/hlord2000/XIAO-SX1276 @ `0d32d3b1a19d` (CERN-OHL-P-2.0) · Evidence: thin

## 1. Goal
A small LoRa/FSK radio board built from a Seeed XIAO / QT Py template [S], carrying a Semtech SX1276 transceiver
with RF switches and two U.FL antenna ports [B]. It likely adds sub-GHz (and possibly 433 MHz low-band) LoRa to a
XIAO host through a 10-pin FPC [B/I]. Success: matched RF paths at the chosen bands and reliable SPI control [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host link | bidirectional | SPI, DIO interrupts, reset, power | 3.3 V | 10-pin 0.5 mm FPC | [B/I] |
| Antenna ports ×2 | RF | LF (≤ 525 MHz) and HF (862-1020 MHz) paths, or TX/RX split [I] | up to +20 dBm on PA_BOOST, 50 Ω | U.FL ×2 | [B/I] |

## 3. Power
3.3 V from the host; SX1276 draws ~120 mA at +20 dBm TX [I]. Decoupling only; no regulator listed [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Radio | SX1276 | [B] |
| REQ-2 | Footprint family | Seeed XIAO / QT Py size | [S] |

## 5. What we care about (in priority order)
1. RF matching networks (13 inductors, many capacitors) and SPDT switches (BGS12WN6): 50 Ω lines to U.FL, compact
   matching, ground vias, separation of TX (PA_BOOST) and RX paths [B/I].
2. 32 MHz crystal/TCXO: short, guarded; frequency error sets LoRa link margin [B/I].
3. Supply decoupling at the PA [I].

## 6. Constraints
- XIAO-sized outline [S/B]. Fine-pitch QFN and TSNP switch packages [B].

## 7. Parts
- Used by the reference board (free to change): Semtech SX1276, 2× Infineon BGS12WN6 SPDT RF switches, 32 MHz
  crystal, 2× U.FL, 10-pin FPC [B].

## 8. Open questions and assumptions
- Upstream text is the generic template README; purpose, bands and host pinout inferred from parts [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 24.0 × 32.0 mm, 74 footprints, 44 nets; 1 resistor, 35 capacitors, 13 inductors [B].
