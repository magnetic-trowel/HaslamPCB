# Plug-in bias supply for our avalanche photodiode receivers

Four avalanche photodiodes have died in our optics lab in two years, all run from bench supplies and all killed when somebody took a receiver's cover off under the room lights. Each winter I also hear that "the gain has changed", when it's the heating that has changed. I want a small plug-in bias board for our eleven infrared receivers that ends both complaints.

The diodes are 0.2 mm InGaAs types, about 2 pF. Breakdown is anywhere from 50 to 80 V depending on the sample, and it rises by about 0.1 V per °C. We run them near 95 % of breakdown at a gain around 30, where one volt of error is very visible.

What I need from it:

- 20 to 90 V positive, set by a multiturn trimmer, from a 3.3 V or 5 V receiver rail.
- Normal load is under 100 µA, with bursts to 500 µA. The bias should not sag by more than 0.1 V between the two.
- A current ceiling of about 1 mA that it can sit at all weekend. The diode's absolute maximum is 2 mA. When the light goes away it must recover by itself, without overshooting the set voltage.
- Temperature tracking from a 10 kΩ thermistor on a short lead, glued to the diode mount. Slope adjustable from zero to 0.2 V/°C. A broken or shorted thermistor must never push the bias up.
- A logic flag when limiting, a scaled-down monitor point for my handheld meter, and an enable input.

The board lies flat on a pin header (pinout is yours) beside the diode's preamplifier, which has 1 MHz of bandwidth and resolves about a nanoamp. Ripple goes through those 2 pF straight into its input: a millivolt at a few hundred kilohertz is already several nanoamps, so I need any switching tone on the output below 50 µV. Filtering won't cure everything. On a commercial module I tried, the converter's magnetic field reached the preamp with the bias lead unplugged.

Size limit is 40 x 20 mm, 10 mm tall. Room temperature is 15 to 35 °C. No firmware; I repair these with a soldering iron and a meter.
