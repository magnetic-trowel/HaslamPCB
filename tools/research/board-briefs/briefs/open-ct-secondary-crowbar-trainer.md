# Guard module for an opened 5 A current transformer

Never open a live current transformer secondary: the voltage climbs until something breaks. Trainee meter technicians still do it. I want a module on our bench, wired across one 5 A, 50 Hz secondary, that makes the mistake survivable.

With the burden connected it must leak below 100 µA at 5 V. Our bench also injects 100 A for one second to imitate a fault, which puts up to 28 V peak across a healthy burden. That must not trip it.

When a student lifts the wire, it should act on either half-cycle, never let the terminals pass 100 V peak, and short the circuit within 10 µs of reaching its trip level. Then it carries 5 A for as long as nobody notices, and the 100 A second if that comes. When the burden goes back on, it lets go by itself.

There is no supply. A red light shows while it is shorting, run from the fault current. A separate marker must remember the event with everything dead; a latching relay contact would do. I can clip on a 12 V bench supply to reset it.

It lives in a DIN-rail box with finger-safe terminals for 4 mm² wire, in a 35 °C cupboard. A shorting semiconductor makes about 5 W at 5 A. If that part fails, it must fail shorted. No microcontroller.
