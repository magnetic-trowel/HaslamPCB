# Controller for a cat feeder that gets itself unstuck

Our two cats are fed by a home-made hopper with a screw auger at the bottom. Kibble wedges in the screw every week or two, and the present controller, a timer and a relay, just cooks the motor. I'd like a proper board for this feeder and a few more for friends.

**The feeder**

- 12 V brushed gearmotor, 0.3 A turning, about 2 A stalled. It takes nearly stall current for roughly 100 ms at every start.
- The auger turns at 10 rpm. One to four full turns make a meal, up to four meals a day.
- A magnet on the shaft passes a sensor once per turn. Sensor type is up to you; it sits on 30 cm of cable that runs beside the motor wires.
- Mains adapter, 12 V 3 A, barrel plug.

**When it jams**

- Notice within a second, stop, back up about half a turn and try again, up to three times.
- If it is still stuck, switch the motor off, sound a buzzer and wait for a person. The gears are plastic, so they shouldn't see stall force longer than necessary.
- Dense kibble makes the current wander up to 0.6 A or so. That isn't a jam.

**What worries me**

The motor is a noisy thing to have next to a sensor whose every false pulse is a short breakfast. Portions are counted from that magnet, never from motor run time, and backing up may carry it past the sensor again. The cat must still get the right amount.

**Power cuts**

A late meal is fine. But the clock must keep going for a few days without mains, and the board must remember how many turns it has already served, so nobody gets breakfast twice.

**Practical**

A small plug-in display module and three buttons face out through the front panel, for setting up. All cables leave at the bottom edge. The clock should stay within two minutes a month. Indoors, 5 to 35 °C, greasy food dust. Pluggable connectors that can't be swapped with each other. No Wi-Fi, no app. I'll write the firmware, so leave me a programming header; the microcontroller, motor driver and board size are your choice.
