# Listening stick for EV charging cables

Before opening anything, our technicians need to know if a CCS charger with a car plugged in is dead, signalling or talking. They hold this against the cable and listen on 32 ohm earphones. No conductor is touched.

They should hear:

- Nothing: no signalling.
- Steady 1 kHz tone: the charger is sending its control pilot.
- Even rattle: the charger's powerline modem is idling.
- Clicks and bursts: car and charger are exchanging data.

The modem signal is HomePlug, roughly 2 to 28 MHz; we want the whole band's envelope. Assume 1 mV to 1 V at the pickup, all usable without a volume control. Cap the output near 1 mW per ear. One LED should follow signal level.

Power is one or two AAA cells, used down to 1.0 V each, for 20 hours. If you boost, converter harmonics land in our listening band. It must switch itself off, and a sleeping or flat stick must not pass for a dead charger.

The pickup is part of the board, at one end of a stick at most 25 mm wide, the 3.5 mm jack at the other. It is high impedance, the earphone lead is a good antenna, and a hand wraps around both. The stick must not howl or change character with grip, and 50/60 Hz field from live cables must not drown the sound.

No firmware, please.
