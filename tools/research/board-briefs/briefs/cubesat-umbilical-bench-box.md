# Umbilical box for our student satellite

Our university club's 2U CubeSat is nearly ready to be closed up, and after that the only way in is one connector behind an access port. At present we talk to it with a bench supply, a charger meant for model aircraft, three USB dongles and a multimeter, and last term a student managed to power the flight computer through its serial pins. I want a single box that replaces the pile, that a second-year can use at eleven at night, and that cannot hurt the satellite.

**The satellite side.** The pack is two lithium-ion cells in series, 6.0 to 8.4 V. We brought the pack positive and the satellite's bus positive out on separate pins, joined only by a plug fitted before flight. While the umbilical is connected, that joint is made inside your box. The connector also carries ground, the pack's midpoint, a 10 k thermistor on the cells, sense wires for pack and bus, the satellite's own 3.3 V as a reference (it can spare 100 µA), and these signals:

- two UARTs, 3.3 V, up to 921 600 baud
- CAN at 1 Mbit/s
- SWD plus reset for the flight computer, 1 MHz is fast enough
- the remove-before-flight switch, a contact to ground, so we can show whether the pin is in

Use a 25-way D-sub on the box. The cable is up to 3 m long, and we make it.

**What the box does with power.** One supply feeds the bus pin, either to run the satellite from the bench or, with the joint closed, to charge the pack through it. It should be adjustable from 6.0 to 8.4 V, with a current limit from 0.1 to 2 A, and hold the charging voltage to 0.5 % at the pack, not at the box. Software can set all this, but software must not be the last defence. If either cell passes 4.3 V, or somebody hits the stop button, the box must disconnect without help from any processor.

**What it measures.** This is the reason to build rather than buy. We need the current in or out of the pack, with sign, through that joint. With the inhibit switches open the satellite ought to draw a few microamps, and one leaky transistor there costs us the mission while we wait months for launch. With the radio transmitting it draws over an amp. I'd like 0.1 µA resolution at the bottom, 2 A at the top, about 1 % of reading (plus 0.2 µA), logged continuously at 1000 samples a second with averaging for the lowest readings.

The satellite jumps from asleep to several hundred milliamps in microseconds, with no warning. If the meter is on a sensitive range when that happens and the bus dips, the flight computer resets and we spend a week chasing a fault that our own instrument made. Measured at the D-sub, the bus must never sit more than 100 mV below the pack, whichever range is in use and while ranges change. Remember also that anything you hang on the pack or bus pins, including the supply when it is off, leaks into a measurement of a few microamps.

**Behaviour when things are off.** A dead satellite must stay dead: no signal pin may push more than 1 µA into it, including the UART lines, which idle high. (The thermistor and pin switch are passive, so sense those as you like.) Equally, if the box loses power the joint opens and the box takes less than 1 µA from the pack. All outputs start disconnected.

**The computer side.** One USB cable to a laptop, carrying the serial ports, CAN, debug access, control and the log. USB full speed will do. Power comes from a 24 V, 60 W desktop adapter. The satellite is often tied to other grounded equipment, such as a vibration table or a radio test set, so its side must be galvanically separate from both the laptop and the adapter. Everything is low voltage, so this is about ground currents, not shock; 500 V is ample. Be careful, though, that an isolated converter does not push its switching noise through the microamp measurement on the way back.

Put the D-sub, stop button and status lamps on the front edge, and USB and 24 V at the rear. Lamps should show, without the laptop: joint closed, supply on, charging, tripped, and pin fitted. It lives in an indoor lab at 15 to 30 °C, handled over anti-static mats by people who sometimes forget the wrist strap. A board up to 160 x 100 mm suits the cases we have. Two or three will be built.

I have no view on processor, converters or how you arrange the ranges. Cell balancing, flight hardware and anything to do with the radio link are outside this job. We will write the laptop software, and students will write the firmware, so please leave a programming header and some clearly named test points.
