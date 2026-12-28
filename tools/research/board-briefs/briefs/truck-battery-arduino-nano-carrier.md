# Nano carrier that lives on a truck battery

We fit tarp motors, work lights and hopper alarms to farm and gravel trucks. The logic is always a few lines of code on an ordinary Arduino Nano, and the code is never what fails. What fails is the pile of modules around it, or the truck's battery after two weeks parked. We want one carrier board for every job: the Nano plugs into sockets, the truck harness plugs into the edge.

**Supply**
- 12 V and 24 V trucks, same board. Normal range is 9 to 32 V.
- It may reset while the engine cranks, but must come back cleanly by itself.
- It has to survive the leads swapped on either system, a 48 V jump start for a couple of minutes, and the alternator surge when a battery lead falls off. On a 24 V truck with a suppressed alternator, that is about 65 V for a few tenths of a second.
- It makes 5 V at 1 A for the Nano and a few sensors. The sensors share a cable with everything else, so sooner or later that 5 V will be shorted to ground, or to battery.

**Ignition**
- A separate ignition wire turns the board on. The battery wire stays live all the time.
- With ignition off, total draw is under 1 mA, including anything that flows in through the input wires. A stock Nano burns more than that in its power light alone, so sleeping in software won't do.

**Inputs, four**
- 0 to 32 V, each readable as an on/off switch or as a voltage within about 3 % of full scale.
- They often sit at battery voltage while the Nano is unpowered. They must not wake it up or slowly cook it.

**Outputs, four**
- Each switches the ground side of a load, 1 A continuous, all four at once. Typical loads are relay coils, solenoid valves and marker lamps, on up to 8 m of wire.
- Off while the Nano boots, resets or is missing. A shorted load must not take the board with it.

**USB**
- We program and debug in the cab with a laptop on the Nano's own USB socket, sometimes with the ignition off or the harness unplugged. The laptop must not end up powering the truck side, and the truck must not reach the laptop. The socket has to stay accessible with the Nano fitted.

**Mechanics**
- One sealed automotive connector on one short edge, at least 14 ways, a type with crimp contacts our harness shop can buy anywhere. The Nano's USB faces the opposite edge.
- It goes in a sealed plastic box behind the seat: -30 to 70 °C, no airflow, plenty of vibration. The Nano must not walk out of its sockets on a washboard road.
- Keep it under 100 x 70 mm, two layers if possible.

Please bring any unused Nano pins to a plain header; somebody always wants a display. A light for 5 V and one per output would save us a lot of phone calls. Which Nano pins do what is up to you, as long as at least two outputs can be dimmed. No CAN and no radio on this one.

What worries me most is the 1 mA figure and the surge figure together. Everything we've tried that shrugs off the surge is thirsty when parked.
