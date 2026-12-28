# Main board for an over-ear research recorder

Our lab has been nursing six research earpieces along for years. They are out of production and the cells are dying. We study chewing, breathing, pulse and jaw movement, and commercial earbuds won't hand over raw data. I'd like a board we can reorder and alter ourselves.

I need the rigid board that sits in a shell just in front of the ear. It feeds a thin flexible tail that folds into the ear canal, carrying a microphone, a three-colour optical pulse sensor, a skin thermometer, a pressure sensor and a small accelerometer that picks up speech through bone. I'll lay out the tail afterwards to suit you. The two join through a Hirose BM46B 12-way connector, the 0.35 mm type, so twelve contacts have to cover 1.8 V, 3.3 V, ground, I2C, the digital microphone and the two wires for an 8 mm, 16 ohm earphone driver.

On the rigid board:

- nRF5340, since our firmware is Zephyr on that chip, with a 2.4 GHz antenna
- an audio output for the driver: a few milliwatts, quiet enough that nobody hears hiss
- a second PDM microphone facing outwards
- a 9-axis motion sensor
- a microSD socket
- USB-C for charging and copying files (an hour or two per session is fine), one button, one RGB light, and pads for debugging

The cell is a rechargeable lithium-ion coin type, 14 mm across and 5.4 mm thick, about 108 mAh. It can deliver 220 mA continuously. A session lasts five hours with every sensor recording to the card, which leaves an average of about 75 mW. Switched off, it should survive two months on a shelf. Two hours to charge is fine, never while worn. I need a believable battery percentage and a hard cutoff before the cell is harmed.

Synchronisation is the scientific point. Two microphones at 48 kHz, motion at 800 Hz, bone vibration at 3.2 kHz and pulse at 400 Hz must share one timebase, with less than 1 ms of disagreement after five hours. That is only about 230 kB/s, but cards stall now and then for a quarter of a second, and nothing may be lost when one does.

The old units taught me two things. Card writes ticked steadily in the microphone recordings. And the pulse LEDs, 20 mA in flashes of roughly 120 microseconds, 400 times a second, buzzed in everything sharing their supply. Both the flashes and the audio cross that one tiny connector.

The cell, the card and the wearer's head all sit within millimetres of the antenna, and skin detunes it, so a bench match will be wrong in use. Plan for matching it on a head. I need a dependable link to a phone in the wearer's trouser pocket for control and a reduced live view.

The assembled shell can't exceed 35 x 27 x 17 mm with cell, driver and tail inside, so the board needs to fit in roughly 32 x 25 mm. Parts on both sides are fine, but the cell lies against one face. The card slot and USB should reach the bottom edge, away from hair and sweat. The same board must work on either ear.

Chip choices beyond the processor are yours, but they must be stocked for factory assembly; nobody here can solder chip-scale parts. If the size forces finer board features than usual, tell me where, so I can judge the cost.
