# Winterbloom Castor & Pollux

Board `wntrblm-castor-and-pollux-mainboard` from https://github.com/wntrblm/Castor_and_Pollux at `652b28c950ed`, file `hardware/mainboard/mainboard.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/wntrblm/Castor_and_Pollux/652b28c950ed04ca41f0d8aa98d9b1be2f310f76/README.md, https://raw.githubusercontent.com/wntrblm/Castor_and_Pollux/652b28c950ed04ca41f0d8aa98d9b1be2f310f76/BASIC_FLASH_GUIDE.md.

## Description (upstream)

Castor & Pollux is a Roland Juno-inspired oscillator in Eurorack format.

More details available at

Other documents in the repository:

[BASIC_FLASH_GUIDE.md]
This guide is written for someone new to flashing firmware onto hardware, or
needs guidance getting started with Python.

> [!WARNING]
> This guide was not written by a member of the Winterbloom team, but
> was rather contributed by a third-party trying this for the first time. If in
> doubt, CONTRIUBTING.md should be considered
> authoritative.

Assumptions:
 * Access to a computer such that:
 * With Windows installed, and you can use WSL, OR
 * With a flavour of Linux installed, or the ability to install Linux
 * Access to a black magic debug probe
 or similar hardware
 * Access to a bench PSU or similar, and an oscilloscope or tuner to perform
 the calibration.
 * The PSU must be capable of outputting a range of voltages between -0.5V
 and 6.1V accurately
 * The oscilloscope must be capable of indicating the frequency of the
 input.

> [!TIP]
> Consult the designer's tool list for
> the same list of tools used when developing the module. These may be excessive
> for the construction and calibration of a Castor and Pollux module.

Calibrations:
In the same environment as in [#flashing-manually], iterate through the scripts
in the order as listed in alt_scripts.md,
following the instructions for each calibration step.

At this point, you should have a working and calibrated Castor and Pollux unit.

## Measured from the board (withhold for a description-only test)

- 4 copper layers; outline 70.8 × 108.0 mm; 235 footprints, 150 nets.
- Corpus tags: 4layer, audio, mixed-signal, partially-routed, usb2.
- Parts: ICs: 4× TL074, 2× MCP6001-OT, 2× 74LVC2G74, LD1117-3.3, MCP4728, MCP6004, LM4040DBZ-10, ATSAMD21G18A-A, USBLC6-2SC6; connectors: 2× OSC OUT [AudioJack_WQP518MA], CASTOR DUTY [AudioJack_WQP518MA], MIX [AudioJack_WQP518MA], USB ALT [SolderWirePad_1x04_SMD_2x5mm], POLLUX PITCH [AudioJack_WQP518MA], CASTOR PITCH [AudioJack_WQP518MA], POLLUX DUTY [AudioJack_WQP518MA], USB [USB_B_Micro_Receptacle], EXT [Connector_Cortex_Debug_IDC_2x05_P1.27mm_Vertical_Shrouded_SMD], Eurorack Power [Eurorack_Power_2x5_Shrouded]; switches: BUTTON [Tactile_Switch_6mm], RESET [Tactile_Switch_4.2mm]; also 81 resistors, 51 capacitors, 7 diodes, 8 leds, 2 transistors.
- Text on the board: Gemini ${REVISION} ${ISSUE_DATE}.
