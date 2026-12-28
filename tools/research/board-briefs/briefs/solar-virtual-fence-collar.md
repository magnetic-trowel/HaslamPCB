# Solar collar that keeps cattle behind a line on a map

You've built more radios than I have, so tell me where I'm being naive. I want to graze forty cows in strips without moving wire. Each cow wears a collar that knows the boundary. As she gets close it plays a rising tone; if she turns, that's the end of it. If she walks on through the whole tone she gets one weak pulse at the neck, and nothing more for a while.

The pulse worries me most. Commercial collars use around 0.2 J at about 3 kV, so I want 0.2 J nominal and a circuit that physically can't deliver more than 0.25 J. Hardware, not my firmware, must also enforce one pulse per warning, at least 10 seconds between pulses, and no more than three in any ten minutes. No tone actually sounding, no pulse. A crashed processor, a shorted transistor or a low battery must mean no pulse. It must also be impossible to fire with the USB service lead plugged in.

The rest:

- GNSS good to a few metres, a fix every five minutes far from the line and every few seconds near it
- LTE-M on European bands with a nano SIM, reporting twice an hour; no 2G
- A sounder giving 80 dB at 1 m through the case
- An accelerometer, so a resting cow costs almost nothing
- Bluetooth for setup at the gate

Power is a 1.5 W panel on top of the neck and one 18650 lithium cell. She may stand under trees for three weeks in December, so the average has to stay near 15 mW. It sees -20 to 50 °C, and the cell mustn't be charged when frozen.

Everything sits in one sealed box, on a board no bigger than 110 x 70 mm, with the two pulse studs coming through the underside against wet hair and a steel buckle nearby. The antennas have to look at the sky while a warm, salty animal sits right behind them. On my breadboard each pulse reset the processor and lost the satellites.

Processor, modem, antennas and pulse circuit are your call. I'll do the server and the strap.
