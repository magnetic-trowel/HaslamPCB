# Thermocouple USB stick with an isolated type K input

Here's the job I mentioned: about twenty of these for our lab and test kitchen.

**What it is.** A stick the size of a thumb drive: USB-A plug at one end, miniature type K socket (the flat two-blade kind) at the other. The laptop sees a serial port that prints the temperature five times a second, no driver needed.

**How good.** Within 1 °C from -40 to 400 °C, not counting the probe's own error, in rooms from 15 to 35 °C. Steps of 0.1 °C (about 4 µV) should mean something. Report a missing probe.

**The difficult bit.** Any error in knowing the socket contacts' temperature goes straight into the reading. Our old stick read 3 °C off after ten minutes because its electronics warmed the socket. Laptop ports also run 10 to 20 °C above the room and push heat in through the plug. Keep that part of the error under 0.3 °C once settled.

**Grounded machines.** Probes get clamped to ovens and motors up to 60 V from the laptop's ground, with plenty of mains hum, so isolate the probe side from USB. Whatever powers that side adds heat and noise beside a microvolt input.

**Size.** Board no more than 60 x 18 mm, socket included, USB plug overhanging. We'll print the case.

The chips are up to you, and we can solder the socket ourselves.

Thanks!
