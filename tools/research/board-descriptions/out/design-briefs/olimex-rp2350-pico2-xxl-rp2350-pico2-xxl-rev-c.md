# Olimex RP2350-PICO2-XXL: RP2350B development board exposing 48 GPIO

Corpus id: `olimex-rp2350-pico2-xxl-rp2350-pico2-xxl-rev-c` · Source: https://github.com/OLIMEX/RP2350-PICO2-XXL @ `a73c9253e814` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small Pico-style development board for the 80-pin RP2350B, bringing all 48 GPIO to two edge headers for breadboard or
carrier use [S]. It adds QSPI flash, optional PSRAM, a microSD slot (SPI mode by default) and USB [S/B]. Users are
makers and embedded developers. Success: all GPIO reachable on 0.1" pitch, reliable USB boot and flashing, headers on
a pitch that fits a breadboard or carrier [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / power in | USB device (boot, CDC), 5 V VBUS | USB 2.0 full speed | USB-C receptacle (CC pull-downs) | [B] |
| EXT1, EXT2 headers | bidirectional | 48 GPIO, ADC inputs, power (VSYS, 3.3 V, GND), RUN | 3.3 V logic | two rows, 900 mil centre to centre (2x20 header footprints, not fitted by default) | [S/B] |
| SWD | in | debug | 3.3 V | pads/header | [B] |
| JST SH 10-pin and 4-pin | bidirectional | expansion (SPI/UART and I2C class [A]) | 3.3 V | JST SH 1.0 mm vertical | [B] |
| microSD | bidirectional | SD card in SPI mode (1-bit SD option) | 3.3 V | microSD socket | [S/B] |
| BOOTSEL and reset buttons, user LED | in/out | — | — | tactile switches, LED | [S/B] |

## 3. Power
- VBUS from USB or VSYS from the header; a TPS62A02A buck (~2 A class, MHz switching) with a 1.0 µH/4.2 A inductor
  makes +3.3 V (enable 3V3_EN) [S/B/I].
- The RP2350's internal switching regulator makes the 1.1 V core (VREG_AVDD, +1V1); its inductor is a second
  switching loop on the board [B/I].
- Separate ADC_AVDD and ADC_VREF filtering for the ADC [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2350B (QFN-80) | [S] |
| REQ-2 | GPIO exposed | 48 | [S] |
| REQ-3 | Header spacing | 900 mil between the two header rows (centre to centre) | [S] |
| REQ-4 | SD card | SPI mode by default; option for 1-bit SD mode | [S] |

## 5. What we care about (in priority order)
1. RP2350 core regulator loop (VREG_LX inductor and its capacitors) and the 3.3 V buck: both switching at MHz, their
   hot loops are the main noise sources next to the ADC and crystal [B/I].
2. QSPI flash and PSRAM (shared QSPI bus, up to ~133 MHz): short, matched lines, PSRAM on QMI CS1 [B/I].
3. 12 MHz crystal close to the MCU, guarded from switch nodes [B/I].
4. USB full-speed pair (90 Ω nominal) with series resistors near the MCU [I].
5. ADC reference and analog supply filtering [B/I].

## 6. Constraints
- Two GPIO header rows at a 900 mil centre-to-centre spacing; mounting holes and buttons placed by rev C [S].
- Narrow Pico-like outline for breadboard/carrier use [I].

## 7. Parts
- Required or named by the source: RP2350B; 1.0 µH / 4.2 A inductor (L2016 size) for the buck [S].
- Used by the reference board (free to change): TPS62A02A buck, W25Q128JV flash (second footprint not fitted),
  APS6404L PSRAM, 12 MHz crystal, microSD socket, USB-C receptacle, JST SH 10-pin and 4-pin
  connectors, 2 tactile buttons [B].

## 8. Open questions and assumptions
- VSYS input range and current budget for header loads [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 29.0 × 51.0 mm, 91 footprints, 96 nets; 27 resistors, 27 capacitors, 3 inductors, 2 diodes; title
block rev C, OLIMEX LTD. [B].
