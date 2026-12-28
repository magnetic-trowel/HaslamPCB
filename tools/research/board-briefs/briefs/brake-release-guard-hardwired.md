# Brake release guard for our driverless race car, hardware only

Two spring-applied, air-released brake circuits each have a 24 V solenoid valve. Valve powered means brake off. Your board decides whether the valves may be powered. There must be no microcontroller or programmable logic in that decision: we want the brakes to work when our software doesn't.

## When the brakes may be off
All of these, all the time:
- heartbeat from the autonomy computer, a 5 V square wave at 100 Hz (stuck high, stuck low or absent for 50 ms is a trip)
- the car's 24 V safety loop is closed
- both air tanks above 6 bar, from two 0 to 10 bar sensors (5 V supply from you, 0.5 to 4.5 V back), with an unplugged or shorted sensor counting as low
- the arming switch is on

After a trip the brakes stay on until someone cycles the arming switch.

## Outputs and power
Each valve draws 0.5 A, measures about 0.4 H and sits on up to 3 m of cable. Supply is the car's low-voltage battery, 20 to 30 V. The rules allow 200 ms from loop opening to the car slowing down, and the air needs most of it. Please have valve current below 10 % within 10 ms of the loop opening. A plain diode across the coil is too slow; last year's board taught us that.

## The hard bit
No single fault may keep both brakes released, and I'd like none to hold even one: a shorted transistor, a cracked joint, a lost ground, or a chafed valve wire touching battery positive. A short nobody noticed last week doesn't count as covered, so we need a way to prove each switch can still open before every run.

## Telling us why
Latch and show on LEDs which condition failed first; they often fall within milliseconds of each other. Send the same status to the car computer as plain 5 V logic lines, in such a way that nothing on that cable can affect the brakes.

## Practicalities
Locking connectors, heavy vibration, 0 to 60 °C, sealed box, 100 x 80 mm at most. How you build the logic and the self-test is up to you.
