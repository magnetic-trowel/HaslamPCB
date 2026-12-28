# Wall frame controller for bare 10.3 inch e-paper

Twenty picture frames are going up in the university library, built by students around bare 10.3 inch e-paper panels pulled from e-readers: E Ink ES103TC1 and a close relative with the same pinout. The walls have no sockets, and the exhibition opens in ten weeks, so we get one board revision. Boards plus parts should stay under 35 euros each, not counting the cell.

Each frame wakes once an hour between 07:00 and 23:00, joins Wi-Fi, fetches a picture, redraws, and goes back to sleep. We want a year from one charge of a 5000 mAh single-cell lithium pouch. That allows roughly 0.3 mAh per update and 30 µA asleep, for the entire board. Charging is over USB-C at 1 A or so, and the same port should program it. The cell has a 10k thermistor lead.

We're using an ESP32-S3 module with 8 MB of PSRAM, because the open-source e-paper driver we've tested runs on it. The panel is 1872 x 1404 with a 16-bit parallel data bus clocked at about 11 MHz, on a 40-way, 0.5 mm flex tail.

Besides 3.3 V logic the panel needs:

| Rail | Voltage | Load |
|---|---|---|
| Source drivers | +15 V and -15 V, matched | a few mA for most pictures, up to 200 mA each for the worst patterns |
| Gate high | +25 or +28 V depending on panel batch, chosen at assembly | up to 1 mA |
| Gate low | -20 V | up to 17 mA |
| VCOM | 0 to -5 V, in steps of 20 mV or finer | small, but inrush above 1 A |

They have to come up in order: logic, then -15 V, then +15 V, then VCOM, with gate low before gate high. Going down, gate low has to outlast the rest. The panel must never be left with some rails up, even if the firmware crashes mid-refresh, because a stuck bias slowly ruins it. VCOM is different for every panel and printed on its label. We want to set it once and be able to check the real voltage. Much over a tenth of a volt out, greys shift and old images ghost through.

A power-management chip made for e-paper is fine if it's in stock, but please don't just copy its reference circuit. Another builder's board ran other panels happily, then shut down on one 10.3 inch type because the -15 V rail came up short. A commercial board with the same chip drove it fine. Both 15 V rails at full load are 6 W, which is over 2 A out of a tired cell, right after the radio has been running.

The board goes behind the glass in a shallow wooden frame. Nothing may stand more than 5 mm off it, and it should fit in 100 x 60 mm. The panel flex plugs in along one long edge. The antenna has to see past the panel, which is effectively a sheet of metal film, and USB must be reachable at the bottom of the frame.

We'd also like a battery reading so firmware can refuse a redraw the cell can't finish, a "next picture" button, and a temperature reading near the glass, since the drive waveform depends on it.

Converters, charger, and how sleeping parts are cut off are your decisions. No touch, no frontlight.
