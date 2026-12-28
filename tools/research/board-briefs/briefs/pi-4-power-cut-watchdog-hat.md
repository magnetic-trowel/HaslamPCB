# Watchdog board that pulls the plug on a hung Raspberry Pi 4

My geography classes have a weather station on a hill, forty minutes' walk from the school gate. Twice a term its Raspberry Pi 4 freezes, and somebody has to climb up just to unplug it and plug it in again. I'd like a board to do that for us.

**How it fits.** It sits on the Pi's 40-pin header. The usual 5.1 V, 3 A USB-C supply plugs into our board instead of the Pi, and the board feeds the Pi through the header. Please follow Raspberry Pi's HAT+ rules for fit, ID memory and only ever sourcing current, since a pupil will one day plug a second supply into the Pi itself. Our sensors must still reach the remaining header pins.

**What it does.** The Pi sends a heartbeat. If that stops for two minutes, the board removes 5 V for ten seconds, then restores it. Booting gets five minutes. After three failed restarts it waits an hour, then longer, but never more than a day, and it never gives up.

**When not to act.** A frozen Pi and one we shut down on purpose look alike from outside, so the Pi must be able to say "I am stopping, leave me alone". A button starts it again after a deliberate stop, and a switch disables the watchdog while we work on the Pi.

**Two things to get right**

- Off must mean off. Our 4G modem has its own supply and leaks up to 50 mA back through its USB lead, enough to leave the Pi half alive. I want the 5 V rail below 0.5 V within two seconds of the cut, and the board's own signals mustn't feed the Pi either.
- The Pi complains of low voltage at around 4.6 V, and the supply's cable has already taken its share. Lose no more than 0.1 V at 3 A between our USB-C socket and the header.

If the watchdog itself dies, I'd rather the Pi stayed on. The box is sealed and sees -10 to 45 °C. A light showing how many times it has had to step in would please the class.
