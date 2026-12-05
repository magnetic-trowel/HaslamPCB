# pcb

Board `chromalock-opensquib-open-squib-esp-wroom-v2` from https://github.com/chromalock/OpenSquib at `7c120afd8b84`, file `pcb/open_squib_esp_wroom_v2/open_squib_esp_wroom_v2.kicad_pcb`. Licence CC0-1.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/chromalock/OpenSquib/7c120afd8b84a0f41c78a76f107daa4a8611a707/pcb/README.md, https://raw.githubusercontent.com/chromalock/OpenSquib/7c120afd8b84a0f41c78a76f107daa4a8611a707/README.md.

## Description (upstream)

Project context (repository README):

Open-Source implementation of an ESP-WROOM-02 based squib, originally designed by William Osman and his team of crackhead engineers for the Mr. Beast Squid Game video.

I do not claim to be the inventor nor the original designer of this PCB; I have only reverse-engineered
the portrayed functionality, documented the project, and made changes for accessibility and improved stability.

Due to the original schematics not being known, many components have been determined via educated guess, such as the
power MOSFET, boost converter, and passive components.

app contains the code for a client-side application that allows you to remotely detonate a squib.

server contains the server code that communicates with all the squibs on the network.

firmware contains the code that runs on the ESP-WROOM-02D module.

pcb contains schematics and hardware designs for the PCB.

docs contains documentation and tutorials.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 92.0 × 73.05 mm; 37 footprints, 38 nets.
- Corpus tags: 2layer, esp32, kicad9-format, rf.
- Parts: ICs: MCP1642B-33I_MS, ESP-WROOM-02; connectors: 1339345-1 [13393451], Conn_01x03_Pin [PinHeader_1x03_P2.54mm_Vertical], Conn_01x07_Pin [PinHeader_1x07_P2.54mm_Vertical]; switches: PWR [PinHeader_1x03_P2.54mm_Vertical], CONFIG [SW_TS04-66-55-BK-100-SMT], RESET [SW_TS04-66-55-BK-100-SMT], BOOT [SW_TS04-66-55-BK-100-SMT]; also 13 resistors, 5 capacitors, 1 inductors, 5 leds, 3 transistors.
- Text on the board: !!! REVERSED POLARITY !!! / Vin/Off.
