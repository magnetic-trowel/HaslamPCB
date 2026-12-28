# Drop-in network jack with a serial server I can reflash

A dozen old instruments here reach the network through a jack-sized serial-to-Ethernet module, the Lantronix XPort. When a module dies I'd like to fit something whose firmware I can change: RJ45 at the front, all the electronics behind and beneath it, soldered into the old part's holes.

The hole pattern is fixed. Eight 0.9 mm holes stand in two staggered rows, 17.20 and 19.74 mm back from the front face. Odd pins are in the rear row, even pins in the front. Looking into the jack, pin 1 is 3.58 mm in from the right-hand shield tab, and each following pin sits 1.27 mm further left.

| Pin | Function |
|---|---|
| 1, 2 | Ground, 3.3 V |
| 3 | Reset in, active low |
| 4, 5 | Serial out, serial in |
| 6, 7, 8 | RTS, DTR, CTS |

Two shield tabs go into 1.6 mm holes, 16.05 mm apart and 22.75 mm from the front.

The old part measured 34 x 16.3 mm. I can't go wider, but I have room to run 42 mm back and 18 mm up from the host board. I'll recut the panel.

Ethernet is 10/100 with link and activity lights visible from the front. The serial side is 3.3 V, must tolerate 5 V, and runs from 300 to 921,600 baud. Firmware needs 128 KB of RAM, plus flash for two 512 KB images so a failed network update can't brick it. Blank boards need a programming connection.

The hosts give me 3.3 V within 5 %. The original drew about 225 mA, so please stay under 250 mA average.

These boxes are closed plastic and reach 60 °C inside. Most of a watt has few ways out except the pins and shield tabs. People also plug in cables that have been dragged across carpet: it should ride through 8 kV contact discharge to the jack shell without resetting, crystal and processor only millimetres away. The cable side still needs the normal 1500 V isolation.

Jack, magnetics, processor and layer count are up to you. Parts on both sides are fine.
