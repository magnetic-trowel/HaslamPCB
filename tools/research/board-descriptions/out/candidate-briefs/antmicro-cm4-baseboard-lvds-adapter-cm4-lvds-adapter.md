# CM4 Baseboard LVDS Adapter

Board `antmicro-cm4-baseboard-lvds-adapter-cm4-lvds-adapter` from https://github.com/antmicro/cm4-baseboard-lvds-adapter at `4af945ed558e`, file `cm4-lvds-adapter.kicad_pcb`. Licence Apache-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/antmicro/cm4-baseboard-lvds-adapter/4af945ed558e58e4b8aea6fe909fc33d78b63f6f/README.md.

## Description (upstream)

Overview:
This project contains open hardware design files for an LVDS display adapter which is a bridge between Antmicro CM4 Baseboard and an LCD panel with a touchscreen interface.
This is a reference design that can be customized for different displays.
The PCB design files were prepared in KiCad 9.

Key features:
* Fits into the Antmicro CM4 Baseboard 
* Based on Texas Instruments/SN65DSI84TPAPRQ1 MIPI DSI to LVDS Bridge
* Supports I2C communication for the touchscreen interface
* Integrated power supply for a TFT display (18V, 9.6V, 3.9V, 3.3V)
* Integrated backlight driver

## Measured from the board (withhold for a description-only test)

- 6 copper layers; outline 52.0 × 43.0 mm; 155 footprints, 142 nets.
- Corpus tags: 6plus, diff-pairs, lvds, mipi, pcie.
- Parts: ICs: TLV76701_WSON, TPS65150_HTSSOP, NTS0104_DHVQFN, TLV70018_SC70, MPQ7235GQBE, SN65DSI84; connectors: Plug_Molex_SlimStack_2x20_556500488 [Conn_Plug_Molex_SlimStack_2x20_556500488], JST_SUR_1x10_SM10B-SURS-TF-LF-SN [Conn_JST_SUR_1x10_SM10B-SURS-TF-LF-SN], FFC_Amphenol_1x40_62684-401100AHLF [Conn_FFC_Amphenol_1x40_62684-401100AHLF]; also 52 resistors, 47 capacitors, 2 inductors, 6 diodes, 5 leds, 8 transistors.
- Text on the board: CM4-LVDS ADAPTER / Rev ${REVISION} 03/2025 / PCB SHA ########.
