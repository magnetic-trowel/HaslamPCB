# Mainboard for a handheld that plays original Game Boy cartridges

Good original Game Boy mainboards are running out; most that reach my repair bench have been eaten by battery acid. So three of us are building our own handheld around a new one. My partner writes the FPGA side, which recreates the old machines in logic. I know shells, buttons and cartridges. We need somebody to design the mainboard.

The customer slides in their own cartridge, from the first grey Game Boy ones through Color to Advance, and it plays as it always did. No emulator box feel: instant on, no hiss, no save lost.

**The logic.** An AMD Artix-7 50T or something of that size. The memory inside the chip has to hold about 160 KB for the Advance core; the rest goes in one 16-bit SDRAM of 32 MB, running at 100 MHz or a little over. Choose a package you can get assembled and still route. A small microcontroller of your choice handles the power button, charging, battery gauge, brightness, menus and loading the FPGA from flash or the microSD card.

**The cartridge slot.** The usual 32-contact replacement slot, 1.5 mm pitch, which we buy and solder ourselves.

- Older cartridges run at 5 V, Advance ones at 3.3 V, supply and signals both. In the original, a little switch in the slot is pushed by the body of an older cartridge and released by an Advance one or an empty slot. We'll use the same switch.
- Those switches get dirty and bouncy after twenty years of pocket fluff. An Advance cartridge must never see 5 V, not even for a moment while someone wiggles it or while the firmware is still starting.
- On Advance cartridges the same contacts carry address and then data, in both directions, with a cartridge clock up to 16.78 MHz.
- Some cartridges have a rumble motor or a tilt sensor inside. Allow 250 mA at either voltage, and shut off a shorted one without taking the console down.
- People will pull a cartridge out while playing. Neither side may be damaged, and a battery-backed save must not get scribbled on as the voltage dies. Some of those saves are older than the player.
- The contacts are open to fingers. Static goes straight in there.

**Screen.** A 3.5 inch, 640 x 480 IPS panel on a flat flex, 24-bit parallel RGB with a pixel clock around 25 MHz, plus a slow serial bus for setup. The backlight is a string of six LEDs, about 19 V at 20 mA, and has to dim smoothly down to bedtime level with no flicker or whine.

**Sound.** One 8 ohm, 1 W speaker, and a headphone jack that mutes it. This is what buyers complain about first. With headphones in and the volume low, I don't want to hear the screen refreshing, the backlight or the memory. No pop at power on or off.

**Buttons.** Direction pad, A, B, Start, Select and a menu button use our rubber membranes, so the contact pads are part of your board. They need a finish that survives years of carbon pills rubbing on it. Two shoulder buttons, power, and volume up and down are ordinary small switches at the edges.

**Battery and charging.** One flat 3.7 V, 3000 mAh lithium pack with its own protection and a thermistor, on a connector. We promise six hours of play at medium brightness, which leaves about 1.65 W for everything, conversion losses already taken off. The FPGA, screen and backlight will eat most of that, so watch the rest. Off means off: a month on a shelf should cost under a tenth of the charge. USB-C charges it at up to 1.5 A from a 5 V supply, and it must play while charging, also with a flat battery. The same port carries USB data for updates; full speed is plenty.

**Fitting it in the shell.** Upright shape, like the originals. The board can be up to 82 x 132 mm. Screen and buttons are on the front. The slot is on the back at the top, opening upward, and the battery lies on the back below it, 5 mm thick, so nothing tall goes under the battery. USB-C and headphones on the bottom edge, shoulder buttons at the top corners, volume on the left side. The player's hands wrap round the lower half, so nothing there may feel warm; stay below about 40 °C on the shell in a 25 °C room. Keep the FPGA and the charger from ending up under the same thumb.

It will be dropped, and cartridges get shoved in crooked, so the slot and the USB socket need to be held by more than their signal pins.

Left to you: the rails and their order, the voltage translation, the audio parts, the microcontroller, the flash. Six layers is fine, more needs a good argument. We don't need the link cable port, Wi-Fi, a TV output or a rumble motor of our own.
