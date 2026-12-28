# Storage discharger for a school drone club's LiPo packs

When rain cancels flying, our club goes home with twenty fully charged packs, and they swell if left that way. I want a board a fourteen-year-old can plug a pack into and walk away from.

It takes 2S to 6S lithium-polymer packs, 850 to 5000 mAh, through an XT60 and the usual JST-XH balance plug. It works out the cell count, brings the pack down to 3.82 V per cell and disconnects itself. The pack is its only power source.

I'd like a steady 25 W whatever the pack. A resistor sized for 6S gives barely 3 W on 2S.

No fan; they clog. Nothing a pupil or the table can touch may pass 60 °C in a 25 °C room, so the heatsink may be much bigger than the board. Under a dropped jacket it must back off by itself.

Voltage springs back once the load stops, so don't believe the first reading. After an hour's rest the lowest cell should be within 15 mV of target. Lights should distinguish working, settling, finished and "show a teacher" if one cell is well out of step.

Packs will be forgotten on it for a month. Once finished it may take no more than 20 µA from any cell, and a crashed processor must not flatten a pack. The two plugs will go in and out in either order.
