# Olimex AgonLight2 rev B: eZ80 retro home computer with ESP32 video/sound/keyboard coprocessor

Corpus id: `olimex-agonlight2-agonlight2-rev-b` · Source: https://github.com/OLIMEX/AgonLight2 @ `b7f2a21c2828` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A single-board 8-bit retro computer built around a Zilog eZ80 CPU with 512 KB SRAM, using an ESP32-PICO-D4 as the
video, sound and keyboard terminal, for hobbyists who want a modern-built Z80-family machine [S/I]. Rev B is Olimex's
KiCad re-capture of Bernardo Kastrup's AgonLight with USB-C power, a switching regulator, Li-Po battery backup,
USB-A keyboard port, a boxed 34-pin expansion header and a UEXT connector [S]. Success: the eZ80 runs its BASIC/MOS
firmware from SRAM, the ESP32 outputs VGA and sound, and the board runs from USB-C or a battery [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | in/bidirectional | 5 V power; CH340 USB-serial for programming/console | USB 2.0 full speed, 90 Ω diff | USB-C receptacle | [S/B] |
| USB-A | in | USB keyboard (in PS/2 mode: KCLK/KDAT) | 5 V, PS/2 open-drain | USB-A receptacle | [S/B] |
| VGA | out | video from ESP32 (resistor DAC, HS/VS) | analog RGB 0.7 V into 75 Ω [I] | VGA connector [A] | [B/I] |
| Audio | out | sound (SOUND net), buzzer | line level | 3.5 mm jack [A] | [B] |
| microSD | bidirectional | storage (SPI) | 3.3 V | microSD slot | [B] |
| Expansion | bidirectional | eZ80 GPIO ports, I2C, power incl. Vbat and Vin | 3.3 V logic | boxed 34-pin header | [S] |
| UEXT | bidirectional | I2C, SPI, UART, 3.3 V | 3.3 V | 10-pin boxed UEXT | [S] |
| Battery | in/out | Li-Po cell | 3.7 V nominal, 4.2 V charge | battery connector | [S/B] |

## 3. Power
- Input 5 V from USB-C [S]. SY8089 buck (2 A, ~1 MHz [I]) makes +3.3V; upstream states up to 2 A [S/B].
- BL4054B linear Li-Po charger (4.2 V) and MT3608 boost (~1.2 MHz [I]) keep +5 V up from the battery when USB is
  removed [S/B].
- USBLC6-2 ESD protection on USB lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | CPU | eZ80F92 (LQFP100) at 18.432 MHz | [B] |
| REQ-2 | SRAM | AS7C34096A 512 KB, 10 ns; address/data routed as 40 Ω lines per the datasheet | [S] |
| REQ-3 | Coprocessor | ESP32-PICO-D4 with PSRAM (APS6404L) | [S/B] |
| REQ-4 | Power | USB-C input, DC-DC up to 2 A, Li-Po charger + boost | [S] |
| REQ-5 | Keyboard | USB-A port for PS/2-capable USB keyboards | [S] |
| REQ-6 | Expansion | boxed 34-pin header (original 32-pin layout + Vbat, Vin), UEXT | [S] |
| REQ-7 | Mounting | four 3.3 mm holes with GND sleeve plus the original 2.5 mm holes | [S] |
| REQ-8 | Credits | silkscreen credits to Bernardo Kastrup and Dean Belfield retained | [S] |

## 5. What we care about (in priority order)
1. SRAM bus: 19 address and 8 data lines plus RD/WR/CS between eZ80 and SRAM; stated 40 Ω trace impedance; 10 ns
   SRAM so edges are fast — keep the bus short with a solid reference plane [S/I].
2. Switching converters: SY8089 buck and MT3608 boost loops (input cap, switch, diode/inductor) kept compact and away
   from the VGA DAC and audio [I].
3. ESP32 RF: the PICO-D4 has an on-chip antenna feed; antenna area needs copper keep-out at a board edge [I].
4. VGA DAC and audio: resistor-ladder outputs and the sound filter are noise-sensitive analog [I].
5. Clocks: 18.432 MHz oscillator for the eZ80 and 12 MHz crystal for CH340 [B].
6. USB pairs (USB-C to CH340, USB-A keyboard) 90 Ω [I].

## 6. Constraints
- Mounting holes: four 3.3 mm GND-sleeved holes plus original 2.5 mm holes; header layouts compatible with the
  original AgonLight [S].
- Edge connectors (USB-C, USB-A, VGA, audio) along board edges [I].

## 7. Parts
- Required or named by the source: eZ80 (EZ80F92), AS7C34096A-10TCTR SRAM, ESP32-PICO-D4, USB-C, USB-A, UEXT,
  34-pin boxed header [S].
- Used by the reference board (free to change): SY8089, MT3608, BL4054B, CH340T, APS6404L PSRAM, USBLC6-2P6,
  VDA2710 [B].

## 8. Open questions and assumptions
- Battery capacity and charge current [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 106.05 × 64.87 mm, 248 footprints, 211 nets; 63 resistors, 63 capacitors, 6 inductors, 7 diodes,
3 transistors [B].
