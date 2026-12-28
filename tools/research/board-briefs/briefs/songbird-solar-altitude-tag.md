# One-gram solar radio tag that reports a songbird's altitude

Bird observatories already have receiving stations that listen on 434 MHz and log which tagged bird passed. They now want flight height with every detection, so the tag must send its ID plus air pressure and temperature.

Weight decides everything. The finished tag, without harness, may weigh 1.0 g, which suits birds of about 30 g and up. From that, 0.16 g goes to a lithium-titanate cell holding about 6 J (1.8 to 2.8 V, rated for 16 mA), 0.10 g to a 12 x 18 mm solar cell and roughly 0.2 g to antenna and coating. You have about half a gram for the bare board, parts and solder. We assume 0.4 mm laminate, no connector and no shield can; programming and test are through pads on a jig. The board should be little larger than the solar cell covering one face.

**Radio.** 434.0 MHz FSK, 25 kbit/s, 25 kHz deviation, +10 dBm into the antenna feed, packets around 5 ms long. The antenna is a trailing wire of about 16 cm. The board is its only counterpoise and is far too short to be a good one, and a warm bird sits against it, so the match must be adjustable after we measure real tags.

**Energy.** One beep every 10 seconds, pressure included, through a 14-hour night starting from a half-full cell. These birds migrate in the dark. The solar cell gives about 4 mW in full sun and a small fraction of that at dawn or under feathers.

**Pressure.** Resolution of a metre or better, from sea level to 4000 m, -20 to 45 °C. The sensor has to breathe while everything around it is coated against rain and preening, and many of these sensors shift when light hits them.

Our previous prototype died oddly. Once flat, it sat half awake at about 1.7 V, burning everything the solar cell gave it, and never came back. A tag that has been empty for a week must restart by itself in weak morning light.

Parts cost should stay under $30 at 100 pieces. Radio chip, sensor and harvesting method are your choice. GPS and data logging are not wanted.
