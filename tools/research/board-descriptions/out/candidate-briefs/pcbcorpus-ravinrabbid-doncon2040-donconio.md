# DonConIO - Signal Conditioning for the DonCon2040

Board `pcbcorpus-ravinrabbid-doncon2040-donconio` from https://github.com/ravinrabbid/DonCon2040 at `f6edcc2edcf1`, file `pcb/DonConIO/DonConIO.kicad_pcb`. Licence MIT (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/ravinrabbid/DonCon2040/f6edcc2edcf1ff30bb5ebe515b26a70f7afb1d83/pcb/DonConIO/README.md, https://raw.githubusercontent.com/ravinrabbid/DonCon2040/f6edcc2edcf1ff30bb5ebe515b26a70f7afb1d83/README.md.

## Description (upstream)

NOTICE:
DEPRECATED.

While this board will still work fine, I recommend using the DonConIOmini. It hosts the same circuit using mainly SMD parts, resulting in a smaller footprint and better noise characteristics.

This board hosts a Seeed Studio XIAO RP2040 microcontroller unit and provides signal conditioning for the piezo drum triggers. The conditioning circuit is reverse engineered from the V260 SIF PCB found in the original arcades. This is also the main reason why this board uses mainly through hole parts ... for authenticity.

Sensors:
The arcade drum uses Sensatec GSS-4SD piezo impact sensors. While those are only available as expensive arcade spare parts, the GSS-4SA and GSS-4SC variants used in this build can be readily ordered directly from the manufacturer. My guess here is that the D variant only uses a different cable and connector, but who knows ...

You can also try your luck with any generic piezo, in this case you might have to tune the filters and amplification factor.

Notes:
- If the sensitivity for a pad feels to low you can try to increase the feedback resistor (R3,R13,R21,R30) of the affected pad for more amplification.
- This board does not use the internal ADCs of the RP2040 since those are pretty noisy and have a static offset of around +25mV. You can however still skip the external ADC and level-shifter and connect the signals directly to ADC pins of the XIAO RP2040 if you want to save some cost.

Project context (repository README):

DonCon2040 is a firmware (and by extension a PCB) for DIY Taiko no Tatsujin arcade style drum controllers.

It is pretty much tailored to this specific use case, if you are looking for something universal, ready-to-flash and on-the-fly configurable I'd recommend to have a look at more generic approaches like GP2040-CE. If you however want build something more specialized or custom, feel free to use this project as a base, it is designed to be somewhat modular and should be easy remodel. See DivaCon2040 for an example on how this could look like.
If you have any questions about the project in general or need hints how to build this thing, feel free to open a discussion anytime!

Features:
- Various controller emulations
 - HORI PS4-095 Taiko Drum for Playstation 4 (will work on PS4, see PS4 Authentication for details)
 - HORI NSW-079 Taiko Drum for Switch (compatible with Taiko no Tatsujin Rhythm Festival / Drum'n'Fun on Switch)
 - Bandai NC-110 Taiko Drum for Wii (needs to be connected to Wii Remote, see Wii Support)
 - Namco NPC-107 Taiko Drum for Playstation 2 (needs to be connected to PS2 controller port, see PS2 Support)
 - Dualshock 4 (Only for PC/Steam, will not work on an actual PS4!)
 - Dualshock 3
 - Switch Pro Controller
 - XInput
 - XInput Analog (Compatible with TaikoArcadeLoader analog input)
 - Keyboard (Mapping: 'DFJK' / 'CBN,')
 - MIDI
 - Debug mode (will output current state via USB serial and allow direct flashing)
- Additional buttons via external i2c GPIO 

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 130.81 × 58.42 mm; 106 footprints, 65 nets.
- Corpus tags: 2layer, battery.
- Parts: ICs: 4× TL072, MCP3204, MCP1541-TT, TXB0104D; connectors: MCU2 [PinSocket_1x07_P2.54mm_Vertical], Don Left [JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal], Ka Left [JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal], GPIO/ADC [PinHeader_2x04_P2.54mm_Vertical], MCU1 [PinSocket_1x07_P2.54mm_Vertical], Don Right [JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal], Pad [JST_PH_S5B-PH-K_1x05_P2.00mm_Horizontal], Ka Right [JST_PH_S2B-PH-K_1x02_P2.00mm_Horizontal]; also 33 resistors, 26 capacitors, 24 diodes.
- Title block: title: DonCon2040; rev: 6; company: ravinrabbid.
- Text on the board: DON Right.
