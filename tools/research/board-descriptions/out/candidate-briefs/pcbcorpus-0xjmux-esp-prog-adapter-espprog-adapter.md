# ESP32 Firmware Debugging, as Easy as Possible

Board `pcbcorpus-0xjmux-esp-prog-adapter-espprog-adapter` from https://github.com/0xjmux/ESP-PROG-Adapter at `4a74ef898489`, file `PCB/ESPPROG-Adapter.kicad_pcb`. Licence CERN-OHL-P-2.0 (permissive). Text below is the upstream authors' own, quoted from https://raw.githubusercontent.com/0xjmux/ESP-PROG-Adapter/4a74ef898489da83ddcd2ad42852188cf0471b6c/README.md.

## Description (upstream)

* My blog post about this project
* Look ma, I was featured on Hackaday!

One of the things I've noticed in a lot of beginner ESP32 PCBs is a lack of hardware debugging interfaces, which is understandable since setting up JTAG can be a bit confusing when you're first exposed to it. This project's goal is to make using JTAG and connector-less footprints on your PCBs as easy and cheap as possible.

To get started, all you need is::
1. An ESP-Prog, Espressif's cheap and flexible UART and JTAG adapter - Aliexpress, ~$11 US
1. SOIC-8 Clip programming cable for SOICbite - Aliexpress, ~$3
1. My adapter PCB and connectors ordered from your favorite PCB house (Gerbers found under releases) - ~$6 with connectors
1. My Kicad library (found under ESP-EZ-Debug-KicadLib/) to easily include connector-less footprints in your Kicad designs.

Features:
* Easily connect your TC-2050-IDC and SOICbite programming cables to the ESP-Prog for JTAG and UART programming. 
 * This enables you to easily integrate component-less programming footprints with your ESP-based projects (and anything else using UART).
* Includes reversible UART TX/RX so if you mess it up on your board, you can easily change it on the adapter!
* Onboard SOICBite "loopback" footprint with TX-RX pins connected, allowing you to easily confirm your adapter's UART is working. 
* Detailed schematic containing all info you might need about the adapter, and easy to use schematic symbols (see jmux-kicad-things) for using the connectors in your designs. 

> [!NOTE]
> Schematic, Gerbers, and all other files needed for production and assembly can be found attached to the latest release!

SOICBite (left) and Tag-Connect (right) cables connected to target boards using the adapter

SOICBite UART loopback usage (left) and top view of adapter on ESP-Prog (right)

Hardware Setup/Soldering:
The board comes with optional swappable UART jumpers. If this feature is not needed, simply solder the two solderjumpers (JP5 & JP6) that connect UART normally. 

> [!IMPORTANT]
> You must either bridge the solderjumpers or install the pin headers. If you don't do either, the UART interface won't be connected.

Components:
Component | Purpose | LCSC Part # | Link
2x5P 2.54mm Female Header | ESP-Prog JTAG | C18723056 | LCSC
2x3P 2.54mm Female Header | ESP-Prog UART | C18723054 | LCSC
2x5P 1.27mm IDC Header | TC2050 Conector | C2962228 | LCSC
2x4P 2.54mm IDC Header (x2) | SOICBite Connector | C17179451 | LCSC (x2)
2x3P 2.54mm M Pin Header | Reversible UART Jumpers | C2935918 | LCSC

If you found the work I put into this valuable, I'd appreciate if you could buy me a coffee so I can continue devoting time to extensively documenting my projects like this.

V1.4 - Polishing it up:
* All functionality confirmed working.
* PCB updated to clarify assembly and use (text enlarged, dual 1x3 headers for reversible UART changed to single 2x3P using custom symbol).
* Vdd for JTAG and UART disconnected from each other on adapter, allowing different voltage to be used for each.
* Connected nRST line of ESP-PROG (from UART header) to board RESET line on JTAG pinout with solderjumper.
* Default connected solderjumpers changed to default open for Reversible UART, since I anticipate it'll be more used than not.

## Measured from the board (withhold for a description-only test)

- 2 copper layers; outline 37.82 × 25.09 mm; 11 footprints, 26 nets.
- Corpus tags: 2layer.
- Parts: connectors: SOICBite connector UART Loopback [SOIC_clipProgSmall], DebugHeader_Cortex-M_JTAG_10p_TagConnect [TC-2050-IDC-SOCKET], SOICBite IDC UART [IDC-Header_2x04_P2.54mm_Vertical], Conn ESP-Prog UART [PinSocket_2x03_P2.54mm_Vertical], SOICBite IDC JTAG [IDC-Header_2x04_P2.54mm_Vertical], Conn ESP-Prog JTAG [PinSocket_2x05_P2.54mm_Vertical].
- Text on the board: ESP-PROG UART / SOICBite UART Loopback / Measurements for placement of the ESP-PROG header connector relative to the ESP-PROG board layout.
