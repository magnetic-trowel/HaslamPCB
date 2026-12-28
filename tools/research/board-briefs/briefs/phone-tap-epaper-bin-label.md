# Batteryless e-paper bin label, written by phone

**Purpose:** reusable shelf labels for a workshop store room. Hold a phone to it, send a picture, walk away. No battery.

**Display:** 2.13 inch black/white panel, 250 x 122, SSD1680-type controller, 24-way 0.5 mm flex, glass 59.2 x 29.2 mm. It makes its high-voltage rails using parts on our board.

**Radio:** 13.56 MHz, coil printed on the board, ordinary phones. A picture is 4 kB.

**Energy:** expect only 3 to 12 mW harvested, depending on the phone, and less while data is moving. A full refresh takes 2 to 3 s and 30 to 55 mJ.

**Must do:**
- Never start a refresh it cannot finish. If the phone leaves early, the old picture stays; once a refresh starts, removing the phone changes nothing.
- Reach "safe to lift" within 20 s at 6 mW harvested, starting empty, and tell the user.
- Start cleanly from zero, even when the field creeps up or keeps dropping out.

**Trouble spots:** the panel is full of thin metal and sits against or inside the coil, and half the shelves are steel. It must work on wood and on steel; a ferrite sheet behind is acceptable. The panel boost converter pulls sharp pulses from a nearly empty store.

**Mechanical:** 75 x 42 mm maximum, 5 mm thick with panel. 10 to 35 °C indoors.

**Open:** tag chip, controller, storage, coil shape. Phone app is ours.
