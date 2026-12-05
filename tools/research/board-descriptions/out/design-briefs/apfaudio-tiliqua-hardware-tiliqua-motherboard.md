# Tiliqua motherboard: Eurorack FPGA audio module carrier with USB, video and MIDI

Corpus id: `apfaudio-tiliqua-hardware-tiliqua-motherboard` · Source: https://github.com/apfaudio/tiliqua-hardware @ `4ee5878ae821` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The motherboard of Tiliqua, a Eurorack synthesizer module built around an FPGA system-on-module (SoldierCrab) and a
separate audio board (eurorack-pmod) [S/I]. The motherboard carries the SoM socket, takes Eurorack ±12 V power, provides
USB-C ports, a digital video (DVI/HDMI) output, MIDI input, a rotary encoder and LEDs, and connects to the audio board
over a flat cable [S/B/I]. Success: the module powers from the Eurorack bus, the FPGA SoM boots and streams video and
audio, and the board fits the module's narrow front-panel width [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Eurorack power | in | +12 V, -12 V (and +5 V net) | ±12 V, current not stated | 2×5 2.54 mm header | [B/I] |
| SoM socket | bidirectional | SoldierCrab FPGA SoM (ECP5), USB, I2C, video, JTAG | — | M.2-style MicroMod connector | [S/B] |
| USB-C (2) | bidirectional | SoM USB 2.0 (OTG/host with VBUS switch) and RP2040 debug USB | 480 Mbit/s, 90 Ω | 2 × USB-C (USB 2.0) | [B] |
| Video out | out | DVI/HDMI TMDS (GPDI) + DDC + HPD | ~250 Mbit/s-1.5 Gbit/s per pair, 100 Ω | HDMI type A | [B/I] |
| Audio board link | bidirectional | I2S (MCLK/BICK/LRCK/SDIN/SDOUT), I2C, PDN | 3.3 V logic, MHz clocks | 15-pin FFC | [B] |
| MIDI | in | TRS MIDI input | current loop / 3.3 V | 3.5 mm jack | [B/I] |
| Expansion | bidirectional | two expansion headers EX1/EX2 | 3.3 V | 2 × 2×6 sockets | [B] |
| User input | in | rotary encoder with switch, button | — | — | [B] |
| LEDs | out | 14 LEDs via PCA9635 | — | — | [B] |

## 3. Power
- Eurorack bus ±12 V input [B/I]; AP63200 2 A synchronous buck (~500 kHz-1.1 MHz, confirm) for +5 V/+3V3 and a
  TLV62569 buck for another rail [B/I].
- AP2161 current-limited VBUS switch for USB host mode [B].
- ESD on USB (USBLC6) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Product | Tiliqua motherboard + front panel, rev R5.1 | [S] |
| REQ-2 | SoM | SoldierCrab FPGA SoM R3.0 | [S] |
| REQ-3 | Audio board | eurorack-pmod R3.5 | [S] |
| REQ-4 | Form | Eurorack module | [S/I] |

## 5. What we care about (in priority order)
1. TMDS video pairs: 100 Ω differential through the PI3HDX511 redriver/switch to the HDMI connector; skew within pairs
   and between pairs [B/I].
2. Eurorack power entry: reverse-insertion protection and buck noise kept away from the audio I2S/clock lines [I].
3. USB 2.0 pairs (90 Ω) to two USB-C ports with CC handling (TUSB322) [B].
4. Audio clocks over FFC: MCLK/BICK edges must not couple into analog paths on the audio board [I].
5. RP2040 (debug/JTAG bridge for the ECP5) with its 12 MHz crystal and QSPI flash [B/I].

## 6. Constraints
- Eurorack module: narrow tall board behind the front panel (3U height) [S/I].
- Silk note: right-angle USB-C pin depth limits board thickness; 1.2 mm 6-layer stackup [B].

## 7. Parts
- Required or named by the source: SoldierCrab SoM, eurorack-pmod audio board [S].
- Used by the reference board (free to change): RP2040 + W25Q128 flash, AP63200 and TLV62569 bucks, AP2161 VBUS
  switch, TUSB322 CC controller, PI3HDX511E, PCA9306 I2C level shifter, PCA9635 LED driver, USBLC6 ESD, 25 MHz
  oscillator, Bourns encoder, HDMI type A, 2 × USB-C [B].

## 8. Open questions and assumptions
- Current draw from the Eurorack ±12 V rails [A].
- The upstream text here holds no specs; purpose taken from the project name and parts [I].

## 9. Reference board (withhold for a description-only test)
6 copper layers (1.2 mm), 31.73 × 110.02 mm, 171 footprints, 230 nets; 59 resistors, 52 capacitors, 8 inductors,
4 diodes, 14 LEDs [B].
