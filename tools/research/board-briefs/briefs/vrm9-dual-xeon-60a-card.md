# Replacement VRM 9.0 module for dual-Xeon servers

The plug-in processor regulators in our early-2000s dual-Xeon servers are dying, browned at the fingers. I need new ones for the same 62-contact socket, using parts still made.

Input is 12 V, +5/-8 %. Output is up to 60 A continuous. Five VID lines set the ceiling: 11111 is off, 11110 is 1.100 V, and each code below adds 25 mV. Output may sag with load, but at 1.70 V not under 1.609 V, even through 50 A/µs steps. The motherboard adds up to 20,000 µF; stay stable however little survives.

Contacts, 2.54 mm pitch (1 backs onto 62, 31 onto 32; facing the 1-31 side, fingers down, 1 is rightmost):

- 1-4: 12 V; 59-62: its return
- 14-30 even, 33-49 odd, 50: output
- 13-31 odd, 32-48 even: output return
- 55, 8, 56, 7, 57: VID0-VID4, open or grounded
- 52, 11: remote sense +, -
- 10: power good, open collector
- 53: enable, on when high or open
- 54: current-share wire
- 58: grounded; others unused

The card is 96.5 x 58.4 mm, 1.57 mm thick, including a centred finger tongue 80.9 x 7.6 mm with a 1.07 mm slot between 11 and 12. Parts can stand 6.35 mm each side.

Two of these feed one plane, sharing within 6 A. Air is 45 °C at 2 m/s. The socket is rated 90 °C.

A failed module must never take a processor with it: 2.1 V kills them.
