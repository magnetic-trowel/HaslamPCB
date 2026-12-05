# ESP-Prog adapter: connects ESP-Prog JTAG/UART to Tag-Connect and SOICbite connector-less footprints

Corpus id: `pcbcorpus-0xjmux-esp-prog-adapter-espprog-adapter` · Source: https://github.com/0xjmux/ESP-PROG-Adapter @ `4a74ef898489` (CERN-OHL-P-2.0) · Evidence: rich

## 1. Goal
A cheap passive adapter that plugs onto Espressif's ESP-Prog debugger and re-maps its JTAG and UART headers to a
Tag-Connect TC2050-IDC cable and SOICbite clip cables, so ESP32 boards can expose debug and programming through
connector-less footprints [S]. It lets beginners add JTAG to their designs cheaply [S]. Extras: swappable UART
TX/RX, a SOICbite loopback footprint to test the UART, separate VDD for JTAG and UART, and an optional reset link [S].
Success: all signals mapped correctly and the board sits mechanically on the ESP-Prog [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| ESP-Prog JTAG | bidirectional | TCK, TDI, TDO, TMS, JTAG_VDD, GND | 3.3 V; JTAG up to ~20 MHz | 2x5 2.54 mm female header | [S/B] |
| ESP-Prog UART | bidirectional | TX, RX, EN (nRST), BOOT, VDD_U | 3.3 V UART | 2x3 2.54 mm female header | [S/B] |
| Tag-Connect | bidirectional | JTAG + reset to target | 3.3 V | TC2050-IDC 2x5 1.27 mm | [S/B] |
| SOICbite JTAG | bidirectional | JTAG to target | 3.3 V | 2x4 2.54 mm IDC | [S/B] |
| SOICbite UART | bidirectional | UART, EN, BOOT to target | 3.3 V | 2x4 2.54 mm IDC | [S/B] |
| UART swap | config | straight or crossed TX/RX | — | 2x3 jumper header or solder jumpers JP5/JP6 | [S] |
| Loopback | test | SOICbite footprint with TX-RX joined | — | SOICbite footprint | [S] |

## 3. Power
- Passive; target supply references JTAG_VDD and VDD_U are passed through and kept separate [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Connect ESP-Prog to TC2050-IDC and SOICbite cables | JTAG and UART | [S] |
| REQ-2 | Reversible UART TX/RX | jumpers, default open | [S] |
| REQ-3 | UART loopback footprint | SOICbite, TX-RX connected | [S] |
| REQ-4 | JTAG and UART VDD independent | yes | [S] |
| REQ-5 | ESP-Prog nRST to target reset on JTAG pinout | via solder jumper | [S] |

## 5. What we care about (in priority order)
1. Mechanical fit on the ESP-Prog: header positions must match the ESP-Prog board layout (dimensions given on the
   board) [S/B].
2. Correct pin mapping and clear silkscreen for assembly and use [S].
3. JTAG clock integrity at up to ~20 MHz through short traces with ground alongside [I].

## 6. Constraints
- Header positions fixed by the ESP-Prog board [S/B]; 2-layer, connectors listed with LCSC part numbers [S].

## 7. Parts
- Required or named by the source: 2x5 and 2x3 2.54 mm female headers (ESP-Prog), 2x5 1.27 mm IDC (TC2050),
  2× 2x4 2.54 mm IDC (SOICbite), 2x3 2.54 mm pin header [S].

## 8. Open questions and assumptions
- "Earth" net: shield or ground of the cable connectors [B/A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 37.82 × 25.09 mm, 11 footprints, 26 nets; silk "ESP-PROG UART", "SOICBite UART Loopback" and ESP-Prog
placement measurements [B].
