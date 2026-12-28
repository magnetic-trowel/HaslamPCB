# Six-bridge amplifier ring for a robot wrist force sensor

Whenever the wrist motor on our lab's robot arm runs, the force readings go to hash, because the amplifier sits in a box a metre away. We are machining a new sensor with the electronics inside.

The space is a ring: 70 mm outside, 32 mm hole, 8 mm of height for everything. The wrist motor and gripper cables pass through that hole, carrying 48 V PWM at 20 kHz and up to 5 A.

Six full bridges of 350 ohm foil gauges, 2 mV/V at full load, sit evenly spaced around the ring. I solder their fine wires by hand, four per bridge, next to each gauge set. All six must be sampled at the same instant, 1000 times a second. With, say, 3.3 V on the bridges full scale is only 6.6 mV, and I want noise below 1 part in 5000 of that, RMS, with the motor running.

The old one also wandered for half an hour after switch-on. Zero should stay within 0.1 % of full scale over a 5 °C change, and the ring shouldn't warm the flexures unevenly. Include a temperature reading.

Power is the arm's 24 V, which dips to 18 and spikes to about 50 V when the brakes release. Data goes out on CAN FD at 2 Mbit/s, sharing one small locking connector with the power.
