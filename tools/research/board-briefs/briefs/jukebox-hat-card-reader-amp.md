# Card reader and amplifier HAT for a child's jukebox

**Goal:** one board replaces the USB card reader and USB sound card in a wooden music box. Child puts a card on the lid, the album plays.

**Host:** Raspberry Pi 3 Model A+, running Phoniebox. HAT outline, holes, 40-pin header and ID EEPROM. Reader chip RC522 or PN532; the software supports both.

**Reader:** 13.56 MHz, ISO 14443A, credit-card-size cards laid flat. Antenna printed on this board. The board sits under a 6 mm plywood lid, 12 mm in total from board to card, so nothing tall on the top face. A card within 10 mm of centre should read every time.

**Problem:** the Pi is a sheet of copper directly underneath. It detunes the loop and eats the field. The last try worked on the bench and not at all once stacked. I need to be able to adjust the tuning on the finished stack. Spacer height is negotiable up to 16 mm.

**Audio:** digital from the Pi, mono, about 1 W into one 8 ohm speaker on 300 mm leads, small plug. The reader polls while music plays. No ticking or buzzing audible at bedtime volume.

**Power:** everything from the Pi's header. The Pi has its usual 2.5 A supply.

Buttons, battery and volume limit are not this board's job.
