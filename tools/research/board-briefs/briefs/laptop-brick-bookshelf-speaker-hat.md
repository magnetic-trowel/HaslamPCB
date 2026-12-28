# Bookshelf speaker HAT fed from an old laptop brick

**Need:** stereo amplifier HAT for a Raspberry Pi 4 playing music from a shelf. One salvaged laptop supply powers everything. One plug, no second adapter, no hum.

**Host:** full-size HAT+ outline with ID EEPROM. The board feeds the Pi through the header, so it counts as a Power HAT+: at least 3 A at 5.1 V, and no harm done if someone also plugs in the Pi's USB-C supply. Must accept 5 V present and 3.3 V off, which is how a Pi 4 can sit after shutdown.

**Input:** 18 to 20 V, 65 W brick, 5.5 x 2.5 mm barrel jack. Bought second-hand, so assume one will turn up with the wrong polarity.

**Output:** two passive speakers, 4 to 8 ohm, on terminals that take bare 1.5 mm² wire. 20 W per channel into 4 ohm is plenty, both driven; 15 W is fine into 8. A 4 ohm pair must not be able to pull the brick into shutdown and take the Pi down with it. A speaker wire shorted to anything should cost silence, not a repair.

**Audio in:** I2S from the Pi. Has to work on stock Raspberry Pi OS with an overlay that already ships with it. No compiling drivers.

**What matters most:** silence. The last build gave a faint chatter in the tweeters whenever the SD card was busy, because the Pi's supply and the amplifier shared an input and little thought. Target is under 150 µV A-weighted at the speaker terminals with the music paused and the Pi copying files. No thump at power-up, at shutdown, or when the brick is pulled from the wall mid-song. The last is the hard one.

**Heat:** the board sits above a warm Pi in a ventilated wooden box, 35 °C inside. Both channels at full power plus a busy Pi means about 6 W lost on the HAT. Music averages far less. No fan. Heatsink is acceptable if it clears the Pi.

**Wires:** speaker leads are 3 m, unshielded, and there is an FM radio on the same shelf.

**Open:** amplifier and converter choice, separate DAC or not, filter, connector positions, header height. Camera and display sockets should stay reachable. Volume is in software.
