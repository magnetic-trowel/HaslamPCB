# Sweep2

Board `davidphilipbarr-sweep-sweepv2` from https://github.com/davidphilipbarr/Sweep at `8ba72a256d62`, file `Sweep v2.2/sweepv2.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/davidphilipbarr/Sweep/8ba72a256d627567660ecc0b6f51bb18fa8badb5/Sweep%20v2.2/README.md, https://raw.githubusercontent.com/davidphilipbarr/Sweep/8ba72a256d627567660ecc0b6f51bb18fa8badb5/README.md.

## Description (upstream)

This is the main Choc v1 board we all know and love.

Ordering The PCB:
To order the PCB the following settings are recommended1,2: 

Detail | Value
Gerber file | sweepv2.X_gerber.zip
Base material | FR-4
Layers | 2
Dimension | 216.9mm x 86.9mm
Different design | 2
Delivery format | Panel by customer
PCB thickness | 1.6mm
PCB color | (Personal preference)
Silkscreen | (Personal preference)
Surface finish | (Personal preference)
Outer copper weight | 1oz
Gold Fingers | No
Confirm production file | No
Castellated holes | No
Remove order number | Yes

1: Settings are for JLCPCB, but could work for other manufacturers.

2: Settings are taken from Kyek's video guide.

Project context (repository README):

> Bluetooth Sweep 2 + MBK Legend Keycaps

What is sweep?:
Sweep is a version of the more fabulous Ferris by Pierre Chevalier that uses a daughter board like a promicro, elite-c, bit-c, nice!nano etc. instead of using onboard components.

What are the different types?:
⭐ Sweep 2 - Recommended Choc v1 board with all the features. 
⭕ Sweep Half Swept - Same as Sweep 2, but with a reversible pro-micro footprint. 
⭕ Sweep Bling MX - An MX only Sweep that features Kailh's hotswap sockets and a stacked case. 
⭕ Sweep Bling LP - A Choc v1 only Sweep that features Kailh's hotswap sockets. 
⭕ Sweep High - Same as the Sweep 2, but trades choc spacing for compatibility with more switches and keycaps. 
⭕ Sweep High M - A soldered MX only Sweep, with a reversible PCB design. 
⭕ Sweep Mini - The only version that supports Choc minis. 

Device | On/Off Switch[1] | Reversible PCB[2] | Choc V1 | Choc V2 | Choc Mini | MX & Alps | Choc Spacing[3] | Tenting[4] | Hot Swap
Sweep2.x | ✔ | | ✔ | | | | ✔ | ✔ | Mill-Max (optional)
Sweep Bling LP | ✔ | | ✔ | | | | ✔ | ✔ | Kailh (required)
| Sweep Bling MX | ✔ | ✔ | | | | ⚠
[5] | | ✔ | Kailh (required) |
Sweep High | ✔ | | ✔ | ✔ | | ✔ | | ✔
Sweep High M | ✔ | ✔ | | | | MX | | ✔ | 
Sweep Half Swept | ✔ | ✔ | ✔ | | | | ✔ | ✔ | Mill-Max (optional)
Sweep Mini | | ✔ | | | ✔ | | ✔ | 

> Note: All versions support bluetooth with Nice!Nano

[1] An on/off switch is recommended for bluetooth builds. 
[2] With a reversible PCB it's easier to make mistakes during as

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 216.92 × 86.86 mm; 51 footprints, 45 nets.
- Corpus tags: 2layer, keyboard, partially-routed.
- Parts: ICs: 2× ProMicro-kbd; connectors: 2× AudioJack4dpb [TRRS-PJ-320A]; switches: 34× SW_Push [*].
- Text on the board: Face down.
