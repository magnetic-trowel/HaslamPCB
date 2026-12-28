# Type 2 car charging post to e-bike charger outlet

Touring cyclists pass car charging posts all day and can't use them. This board goes in a pannier-sized adapter: a short lead with a Type 2 plug fits the post's socket, and an ordinary 230 V outlet takes the bike's own charger. The rider starts and pays through the post's app as any driver would.

The lead brings line, neutral, earth and control pilot. The plug already contains its 13 A coding resistor. Single phase only, 230 V, 10 A maximum through the outlet, continuous.

The awkward part is the order of events. The post holds its mains off until it sees a vehicle asking for charge on the pilot, a ±12 V, 1 kHz signal behind about 1 kΩ, referenced to protective earth. Until then that pilot is the only energy on the board. It gives a few milliamps at most, much less on average once it pulses, and how much you draw is itself the message: the post reads your loading as the vehicle's state. I won't accept a battery the rider has to look after.

Pilot duty cycle says how much current is on offer: 10 % is 6 A, just under 17 % is 10 A, and it can change mid-session. The outlet closes only on a valid offer and opens if the load exceeds the offer or the pilot disappears. The post's breaker may be 32 A, so a shorted charger is this board's problem, not the post's.

Bike chargers are capacitor-input supplies. They draw little once running, but the plug-in surge is what welds contacts. I want a welded contact detected and shown, and never a new session started on one.

One button ends the session: outlet off, then the charge request withdrawn, so the post releases the plug. Two or three LEDs show waiting, live and fault. Button and LEDs are touched by wet hands, so everything on the pilot side needs reinforced separation from mains.

The sealed plastic box lives outdoors, -10 to 40 °C, with condensation and no airflow. Mains wiring lands on screw terminals along one side, pilot and controls on the other. Aim for 100 x 70 mm.

No metering, no radio, no payment functions.
