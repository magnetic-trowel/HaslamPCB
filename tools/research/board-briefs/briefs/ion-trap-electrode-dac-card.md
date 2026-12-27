# Sixteen-channel ±10 V waveform card for ion-trap electrodes

Our trap holds a few ions above a chip of small electrodes, moved by ramping sixteen voltages together. Parked, those voltages must be extremely quiet.

We need a 100 x 160 mm Eurocard for our fan-cooled crate. One 30-way ribbon header, pinned like the open Sinara EEM cards, brings 12 V (keep us under 1 A) and eight LVDS pairs: a clock, six data pairs in, one back, each good to 250 Mb/s, under a metre. An on-board FPGA unpacks samples, interpolates slower streams and refreshes all sixteen 16-bit outputs simultaneously at 2.5 MS/s. We write the gateware.

Outputs leave through one DB-25 at the opposite end, into grounded filters at the vacuum chamber, a few milliamps each. They should power up near 0 V rather than at a rail, and hold their last value if the link dies.

Quiet means under 100 nV/√Hz from 10 kHz to 500 kHz, and, with updates paused, no spur visible above that floor between 100 kHz and 5 MHz (1 kHz bandwidth). The ions respond across that band, which contains our own update rate. While updating, keep crosstalk as low as you can; on an earlier card the worst outputs sat beside the converters and digital lines. Drift below 10 ppm/K.

The crate and the chamber are both earthed, and changing ground straps used to change our spectrum. Tell us how you handled that.
