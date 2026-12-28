# Classroom air monitor HAT that doesn't take the Pi's temperature

We have a Raspberry Pi 4 on the wall in each of thirty classrooms, and I've been asked to make them show carbon dioxide, temperature and humidity. I tried a ready-made sensor board first. It read 27 °C in a 21 °C room, and the maker's example program corrects that with a number you tune by hand from the processor temperature. It was wrong again as soon as a class used the Pi. I'd like a board that is simply in the room's air.

**The box.** A vented plastic case, no fan. The Pi hangs with its memory card end down and the USB and network sockets at the top. Below the card end there are 40 mm of empty space across the full width of the Pi, with slots in the bottom and front of the case. Your board plugs on the 40-pin header as a HAT+, sits 16 mm above the Pi, and may reach down into that space in whatever shape suits. The card must still come out with the board fitted. Whatever sticks out has to survive a caretaker pushing the board onto the header.

**The readings.**

- Temperature within 0.5 °C of the room between 16 and 30 °C, with the Pi idling at about 3 W or flat out at 6.5 W, and no correction taken from the processor.
- Humidity within 5 %.
- Carbon dioxide within about 100 ppm at 1000 ppm. A true optical sensor please, not one that guesses from other gases.

A new reading every minute is plenty. Mind that the carbon dioxide sensor is a small heater as well: the common ones draw short pulses of up to 200 mA from 3.3 V, dislike a wobbly supply, and most have a built-in thermometer that isn't good enough for this.

Everything runs from the Pi's header and should follow the HAT+ rules, including the identification memory and staying harmless when the Pi is shut down with 5 V still present. No display, and no lights near the sensors.

Which sensors, and what shape the board takes, I leave to you. Two layers if it can be done.
