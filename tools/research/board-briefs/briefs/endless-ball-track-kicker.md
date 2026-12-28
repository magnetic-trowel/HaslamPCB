# Kicker board for an endless rolling-ball exhibit

A steel ball drops through a hole, runs down a rail, and a hidden electromagnet flings it back to the top: a table-top "perpetual motion" toy for our university open day. We have four weeks, one order, and €20 per board for five boards. Two layers.

**What happens**
- The ball is 12.7 mm steel, 8.4 g, on an acrylic rail that holds its underside 3 mm above the board. It arrives at 1 to 1.5 m/s, about every 2.5 s.
- The board senses it, waits a moment, then pulses the electromagnet just ahead. It must let go before the ball reaches the middle, or it drags it back.
- We'd like the sensor to be a coil printed on this board. Ready-made ones are bulky and want 12 V. Expect the ball to change the coil's inductance by about a percent, possibly less.

**Electromagnet**
- Ours is 8 ohms and 20 mH and works well at 24 V, 3 A. It sits on a bracket, centred 45 mm along the rail from the sensing point.
- Pulses last 5 to 15 ms. After switch-off the current has to be gone within 1 ms. With a plain diode it hung on for several, and the ball stalled.
- For the same arrival speed, timing should repeat within 0.5 ms; other speeds need allowing for.

**Power**
- Four AA alkaline cells, 6.4 V fresh down to 3.8 V. They can't supply the pulse directly, and recharging between shots mustn't make tired cells collapse.
- One set should last a 16-hour open weekend.
- A button starts it. After 30 s without a ball it goes to sleep below 20 µA.

**Controls**
A knob for throw strength, reachable from the edge, whose setting holds as the batteries sag. Any cheap microcontroller we can program with free tools.

**Watch out**
An iron core and a 3 A pulse sit right beside a coil looking for a one-percent change, and one false trigger ends the show. A crashed program also mustn't leave the magnet on.

The board hides under the rail: 120 x 35 mm at most, nothing on top above 2 mm where the ball passes. Tall parts can hang underneath.
