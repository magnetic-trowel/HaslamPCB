# Four-channel radiosonde receiver for a hilltop with no mains

You've built more RF than I have, so tell me where this goes wrong. Our weather-balloon group has a coverage hole behind a ridge. I can put a box and antenna up there, but there's no power and a visit takes half a day.

I want one board that follows four sondes at once, each on its own frequency between 400 and 406 MHz. The common ones send 4800 bit/s GFSK. My current single-channel receiver uses an SX1278 and an ESP32, and I have working decoder code, so I'd like four SX1278s and an ESP32-S3 module. One antenna, 50 ohms, comes in on an N-type pigtail through 5 m of coax from the mast.

Target is decoding at -115 dBm at the board's input on all four channels, with the charger running. Two things worry me. The channels can be 10 kHz apart, and each receiver's oscillator can leak into the other three. And there's a trunked-radio mast in sight just below the band, plus pagers above it, so piling on gain isn't free. Tuning needs to hold within about 1 kHz from -20 to 50 °C.

Reports go out over Wi-Fi, or through an LTE module plugged into a header: UART, 3.8 V, 2 A peaks. It only needs to send every few seconds, never continuously.

Power is a 10 W "12 V" panel (up to 23 V open circuit) and a 12.8 V, 6 Ah LiFePO4 pack with its own protection. That pack must not be charged below freezing. Launches cluster around 00 and 12 UTC, so it can listen for two four-hour windows and sleep between, waking on time without a network. I'm hoping for under 1 W average while listening and under 1 mA from the battery asleep. It should ride through five days without sun, even in the cold. A long frost may still flatten it, which is acceptable as long as it restarts by itself.

The box is sealed, small and gets no airflow. I'd like USB for flashing, and some way to see battery and panel state remotely. How you split the signal, filter it and lay out the supplies is up to you.
